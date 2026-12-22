#!/usr/bin/env python3
"""
Runs the conformance suite against a Huros compiler.

Usage:
    python3 tests/run.py --compiler PATH [--milestone N] [--target IDENTIFIER]
                         [--filter TEXT] [--jobs N] [--log FILE] [--keep DIRECTORY]

A case is in scope when its milestone is at most --milestone. A case in scope is
skipped, and reported with the reason, when it needs a target or a capability that the
target configuration in tests/targets does not provide, or when its procedure is one that
the generator checks instead of the runner. Every other case in scope must pass; the exit
status is 1 when any fails (decision 0008).

Programs are compiled into the default output folder of Section 8.2, compiled in the
source root, and the compiler's standard error must hold exactly the warnings that the
case lists in compiler-warnings. Toolchain cases run the procedure that their test.toml
names, with HUROS_CACHE set to an empty folder of the case's own and with a git
configuration that converts line endings.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import os
import shutil
import signal
import sys
import tempfile
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

from commands import COMPILE_TIMEOUT_SECONDS, RUN_TIMEOUT_SECONDS, CaseFailure, decode, describe_status, execute
from expectations import compare_output, expect_accepted, expect_first_error, read_text, text_diff
from procedures import GENERATOR_PROCEDURES, run_toolchain

TESTS = Path(__file__).resolve().parent
CATEGORIES = ("lexical", "syntax", "types", "safety", "semantics", "library", "toolchain")
EXPECTED_FILES = ("test.toml", "expected.stdout", "expected.stderr", "expected.diagnostic", "expected.lock")
OUTPUT_FOLDER = "compiled"
DEFAULT_PROFILE = "debug"


@dataclass
class Outcome:
    case: str
    status: str  # "pass", "fail" or "skip"
    reason: str = ""
    details: str = ""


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


def compiler_command(compiler: str, verb: str, source: Path, case: dict) -> list[str]:
    command = [compiler, verb, str(source), "--color", "never"]
    if case.get("target"):
        command += ["--target", case["target"]]
    return command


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
    elif run.returncode != case.get("exit-status", 0):
        raise CaseFailure(f"the program ended with {describe_status(run.returncode)}, expected exit status {case.get('exit-status', 0)}", stderr)
    compare_output(case, directory, stdout, stderr)


def check_rejected(compiler: str, case: dict, directory: Path, work: Path) -> None:
    source = work / case["source"]
    verb = case.get("command", "check")
    result = execute(compiler_command(compiler, verb, source, case), work, COMPILE_TIMEOUT_SECONDS)
    stderr = decode(result.stderr, "compiler standard error")
    if result.returncode != 1:
        raise CaseFailure(f"huros {verb} ended with {describe_status(result.returncode)}, expected exit status 1", stderr)
    if case["kind"] == "reject":
        expected = read_text(directory / "expected.diagnostic")
        if stderr != expected:
            raise CaseFailure("the diagnostic differs", text_diff(expected, stderr, "diagnostic"))
        return
    expect_first_error(stderr, case["code"], case.get("file", Path(case["source"]).name))


def remove_work_directory(work: Path) -> None:
    """Removes a case's work directory; a failure is reported on standard error and does not fail the case."""
    try:
        shutil.rmtree(work)
    except OSError as error:
        print(f"warning: cannot remove the work directory {work}: {error}", file=sys.stderr)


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
        elif kind == "toolchain":
            run_toolchain(compiler, case, directory, work)
        else:
            raise CaseFailure(f"the runner has no procedure for cases of kind {kind!r}")
    finally:
        if keep is not None:
            shutil.copytree(work, keep / directory.relative_to(TESTS), dirs_exist_ok=True)
        remove_work_directory(work)


def selection(directory: Path, milestone: int, configuration: dict, filter_text: str) -> tuple[bool, str]:
    """Whether a case is in scope, and the reason to skip it if it cannot run here."""
    name = str(directory.relative_to(TESTS))
    if filter_text and filter_text not in name:
        return False, ""
    with (directory / "test.toml").open("rb") as stream:
        case = tomllib.load(stream)
    if case["milestone"] > milestone:
        return False, ""
    if case.get("procedure") in GENERATOR_PROCEDURES:
        return True, GENERATOR_PROCEDURES[case["procedure"]]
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
