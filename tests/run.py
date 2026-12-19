#!/usr/bin/env python3
"""
Runs the conformance suite against a Huros compiler.

Usage:
    python3 tests/run.py --compiler PATH [--milestone N] [--target IDENTIFIER]
                         [--filter TEXT] [--jobs N] [--log FILE] [--keep DIRECTORY]

A case is in scope when its milestone is at most --milestone. A case in scope is
skipped, and reported with the reason, when it needs a target or a capability that the
target configuration in tests/targets does not provide. Every other case in scope must
pass; the exit status is 1 when any fails (decision 0008).

Programs are compiled into the default output folder of Section 8.2, compiled in the
source root, and the compiler's standard error must hold exactly the warnings that the
case lists in compiler-warnings.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import difflib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

TESTS = Path(__file__).resolve().parent
CATEGORIES = ("lexical", "syntax", "types", "safety", "semantics", "library", "toolchain")
COMPILE_TIMEOUT_SECONDS = 300
RUN_TIMEOUT_SECONDS = 60
EXPECTED_FILES = ("test.toml", "expected.stdout", "expected.stderr", "expected.diagnostic")
OUTPUT_FOLDER = "compiled"
DEFAULT_PROFILE = "debug"
DIAGNOSTIC_HEADER = re.compile(r"^(?:error|warning) [HW][0-9]{4} in .+ at line [0-9]+, column [0-9]+$")


@dataclass
class Outcome:
    case: str
    status: str  # "pass", "fail" or "skip"
    reason: str = ""
    details: str = ""


class CaseFailure(Exception):
    """A case did not behave as its expectations state."""

    def __init__(self, reason: str, details: str = ""):
        super().__init__(reason)
        self.reason = reason
        self.details = details


def load_target(identifier: str) -> dict:
    path = TESTS / "targets" / f"{identifier}.toml"
    if not path.is_file():
        raise SystemExit(f"no target configuration {path}")
    with path.open("rb") as stream:
        configuration = tomllib.load(stream)
    if configuration.get("target") != identifier:
        raise SystemExit(f"{path} names the target {configuration.get('target')!r}")
    return configuration


def discover() -> list[Path]:
    return sorted(path.parent for category in CATEGORIES for path in (TESTS / category).rglob("test.toml"))


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def text_diff(expected: str, actual: str, label: str) -> str:
    lines = difflib.unified_diff(
        expected.splitlines(keepends=True), actual.splitlines(keepends=True),
        fromfile=f"expected {label}", tofile=f"actual {label}",
    )
    return "".join(lines)


def describe_status(returncode: int) -> str:
    if returncode < 0:
        try:
            return f"signal {signal.Signals(-returncode).name}"
        except ValueError:
            return f"signal {-returncode}"
    return f"exit status {returncode}"


def execute(command: list[str], cwd: Path, timeout: int) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            command, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise CaseFailure(f"timed out after {timeout} s: {' '.join(command)}") from error


def decode(data: bytes, label: str) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise CaseFailure(f"{label} is not valid UTF-8") from error


def compiler_command(compiler: str, verb: str, source: Path, case: dict) -> list[str]:
    command = [compiler, verb, str(source), "--color", "never"]
    if case.get("target"):
        command += ["--target", case["target"]]
    return command


def expect_accepted(result: subprocess.CompletedProcess, what: str, case: dict) -> None:
    """
    The compiler accepted the program, and its standard error holds exactly the warnings that
    the case lists, each a header of Section 8.13 without its severity word, in order.
    """
    stderr = decode(result.stderr, "compiler standard error")
    if result.returncode != 0:
        raise CaseFailure(f"{what} ended with {describe_status(result.returncode)}, expected exit status 0", stderr)
    expected = [f"warning {warning}" for warning in case.get("compiler-warnings", [])]
    lines = stderr.splitlines()
    if lines and not DIAGNOSTIC_HEADER.match(lines[0]):
        raise CaseFailure(f"{what} printed text that is not a diagnostic", stderr)
    headers = [line for line in lines if DIAGNOSTIC_HEADER.match(line)]
    if headers != expected:
        raise CaseFailure(f"{what} printed the diagnostics {headers}, expected {expected}", stderr)


def compare_output(case: dict, directory: Path, stdout: str, stderr: str) -> None:
    if case.get("stdout") == "exact":
        expected = read_text(directory / "expected.stdout")
        if stdout != expected:
            raise CaseFailure("standard output differs", text_diff(expected, stdout, "standard output"))
    mode = case.get("stderr", "any")
    if mode == "exact":
        expected = read_text(directory / "expected.stderr")
        if stderr != expected:
            raise CaseFailure("standard error differs", text_diff(expected, stderr, "standard error"))
    elif mode == "prefix":
        expected = read_text(directory / "expected.stderr")
        if not stderr.startswith(expected):
            raise CaseFailure("standard error does not begin with the expected lines", text_diff(expected, stderr, "standard error"))
    elif mode == "empty" and stderr:
        raise CaseFailure("standard error is not empty", stderr)
    elif mode == "pattern":
        first = stderr.split("\n", 1)[0]
        if not re.search(case["stderr-pattern"], first):
            raise CaseFailure(f"the first line of standard error does not match {case['stderr-pattern']}", stderr)


def executable_name(source: Path) -> str:
    if source.is_dir():
        with (source / "huros.toml").open("rb") as stream:
            return tomllib.load(stream)["package"]["name"]
    return source.stem


def compile_and_run(compiler: str, case: dict, directory: Path, work: Path, target: str) -> None:
    source = work / case["source"]
    source_root = source if source.is_dir() else source.parent
    result = execute(compiler_command(compiler, "compile", source, case), work, COMPILE_TIMEOUT_SECONDS)
    expect_accepted(result, "huros compile", case)
    executable = source_root / OUTPUT_FOLDER / target / DEFAULT_PROFILE / executable_name(source)
    if not executable.is_file():
        raise CaseFailure(f"huros compile succeeded but wrote no executable at {executable.relative_to(work)}")
    run = execute([str(executable)], work, RUN_TIMEOUT_SECONDS)
    stdout = decode(run.stdout, "standard output")
    stderr = decode(run.stderr, "standard error")
    if case["kind"] == "trap":
        if run.returncode != -signal.SIGABRT:
            raise CaseFailure(f"the program ended with {describe_status(run.returncode)}, expected the abort signal", stderr)
    elif run.returncode != 0:
        raise CaseFailure(f"the program ended with {describe_status(run.returncode)}, expected exit status 0", stderr)
    compare_output(case, directory, stdout, stderr)


def check_rejected(compiler: str, case: dict, directory: Path, work: Path) -> None:
    source = work / case["source"]
    verb = case.get("command", "check")
    result = execute(compiler_command(compiler, verb, source, case), work, COMPILE_TIMEOUT_SECONDS)
    stderr = decode(result.stderr, "compiler standard error")
    if result.returncode != 1:
        raise CaseFailure(f"huros {verb} ended with {describe_status(result.returncode)}, expected exit status 1", stderr)
    if case["kind"] == "reject":
        expected = read_text(directory / "expected.diagnostic") + "\n"
        if stderr != expected:
            raise CaseFailure("the diagnostic differs", text_diff(expected, stderr, "diagnostic"))
        return
    file = case.get("file", Path(case["source"]).name)
    pattern = re.compile(rf"^error {case['code']} in {re.escape(file)} at line [0-9]+, column [0-9]+$")
    first_error = next((line for line in stderr.split("\n") if line.startswith("error ")), "")
    if not pattern.match(first_error):
        raise CaseFailure(f"the first error is not {case['code']} in {file}", stderr)


def run_case(compiler: str, directory: Path, target: str, keep: Path | None) -> None:
    with (directory / "test.toml").open("rb") as stream:
        case = tomllib.load(stream)
    work = Path(tempfile.mkdtemp(prefix="huros-case-"))
    try:
        for path in directory.rglob("*"):
            if path.is_file() and path.parent == directory and path.name in EXPECTED_FILES:
                continue
            destination = work / path.relative_to(directory)
            if path.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, destination)
        kind = case["kind"]
        if kind == "check":
            result = execute(compiler_command(compiler, "check", work / case["source"], case), work, COMPILE_TIMEOUT_SECONDS)
            expect_accepted(result, "huros check", case)
        elif kind in ("run", "trap"):
            compile_and_run(compiler, case, directory, work, target)
        elif kind in ("reject", "reject-code"):
            check_rejected(compiler, case, directory, work)
        else:
            raise CaseFailure(f"the runner has no procedure for cases of kind {kind!r}")
    finally:
        if keep is not None:
            shutil.copytree(work, keep / directory.relative_to(TESTS), dirs_exist_ok=True)
        shutil.rmtree(work, ignore_errors=True)


def selection(directory: Path, milestone: int, configuration: dict, filter_text: str) -> tuple[bool, str]:
    """Whether a case is in scope, and the reason to skip it if it cannot run here."""
    name = str(directory.relative_to(TESTS))
    if filter_text and filter_text not in name:
        return False, ""
    with (directory / "test.toml").open("rb") as stream:
        case = tomllib.load(stream)
    if case["milestone"] > milestone:
        return False, ""
    if case.get("target") and case["target"] not in configuration.get("targets", []):
        return True, f"needs the target {case['target']}"
    missing = [item for item in case.get("requires", []) if item not in configuration.get("capabilities", [])]
    if missing:
        return True, f"needs {', '.join(missing)}"
    return True, ""


def main() -> int:
    arguments = argparse.ArgumentParser(description=__doc__.split("\n\n")[0].strip())
    arguments.add_argument("--compiler", required=True, help="path of the huros executable under test")
    arguments.add_argument("--milestone", type=int, default=10, help="run the cases of this milestone and every earlier one")
    arguments.add_argument("--target", default="x86_64-unknown-linux-gnu", help="target configuration in tests/targets")
    arguments.add_argument("--filter", default="", help="run only cases whose path contains this text")
    arguments.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    arguments.add_argument("--log", type=Path, help="write the full log, with the details of failures, to this file")
    arguments.add_argument("--keep", type=Path, help="keep the work directory of every case under this directory")
    options = arguments.parse_args()
    compiler = shutil.which(options.compiler) or options.compiler
    if not Path(compiler).is_file():
        print(f"no compiler at {options.compiler}", file=sys.stderr)
        return 2
    compiler = str(Path(compiler).resolve())
    configuration = load_target(options.target)
    outcomes: list[Outcome] = []
    selected: list[Path] = []
    for directory in discover():
        in_scope, skip_reason = selection(directory, options.milestone, configuration, options.filter)
        if not in_scope:
            continue
        name = str(directory.relative_to(TESTS))
        if skip_reason:
            outcomes.append(Outcome(name, "skip", skip_reason))
        else:
            selected.append(directory)
    started = time.monotonic()

    def attempt(directory: Path) -> Outcome:
        name = str(directory.relative_to(TESTS))
        try:
            run_case(compiler, directory, options.target, options.keep)
        except CaseFailure as failure:
            return Outcome(name, "fail", failure.reason, failure.details)
        return Outcome(name, "pass")

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(options.jobs, 1)) as pool:
        outcomes.extend(pool.map(attempt, selected))
    outcomes.sort(key=lambda outcome: outcome.case)
    counts = {status: sum(1 for outcome in outcomes if outcome.status == status) for status in ("pass", "fail", "skip")}
    lines = []
    for outcome in outcomes:
        line = f"{outcome.status.upper()} {outcome.case}" + (f": {outcome.reason}" if outcome.reason else "")
        lines.append(line)
        if outcome.status != "pass":
            print(line)
    summary = (
        f"milestone {options.milestone}, target {options.target}: {counts['pass']} passed, {counts['fail']} failed, "
        f"{counts['skip']} skipped, of {len(outcomes)} cases in scope ({time.monotonic() - started:.1f} s)"
    )
    print(summary)
    if options.log:
        details = [f"--- {outcome.case}\n{outcome.details}" for outcome in outcomes if outcome.status == "fail" and outcome.details]
        options.log.write_text("\n".join(lines + [summary, ""] + details) + "\n", encoding="utf-8")
    return 1 if counts["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
