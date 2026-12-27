#!/usr/bin/env python3
"""
Runs the conformance suite against a Huros compiler.

Usage:
    python3 tests/run.py --compiler PATH [--milestone N] [--target IDENTIFIER]
                         [--filter TEXT] [--jobs N] [--log FILE] [--keep DIRECTORY]

A case is in scope when its milestone is at most --milestone. A case in scope is
skipped, and reported with the reason, when it needs a target or a capability that the
target configuration in tests/targets does not provide, or when its procedure is one that
the generator checks instead of the runner. Every other case in scope must pass. The exit
status is 0 when every one does, 1 when any fails or the log cannot be written at the end,
and 2 when the command line is invalid or leaves no case in scope (decision 0008).

Programs are compiled into the default output folder of Section 8.2, compiled in the
source root, and the compiler's standard error must hold exactly the warnings that the
case lists in compiler-warnings. A file of GPU kernels that a program embeds is compiled
first, for nvptx64-nvidia-cuda. Toolchain cases run the procedure that their test.toml
names, with HUROS_CACHE set to an empty folder of the case's own and with a git
configuration of its own that converts line endings.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import functools
import os
import shutil
import signal
import sys
import tempfile
import time
import tomllib
import traceback
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from commands import (
    COMPILE_TIMEOUT_SECONDS, DEFAULT_PROFILE, KERNEL_SUFFIX, KERNEL_TARGET, OUTPUT_FOLDER, RUN_TIMEOUT_SECONDS, CaseFailure, decode,
    describe_status, execute, target_options,
)
from expectations import compare_output, expect_accepted, expect_first_error, read_text, text_diff
from procedures import GENERATOR_PROCEDURES, run_toolchain

TESTS = Path(__file__).resolve().parent
CATEGORIES = ("lexical", "syntax", "types", "safety", "semantics", "library", "toolchain")
MILESTONES = range(1, 11)
INVALID_COMMAND_LINE_STATUS = 2
UNFINISHED_LOG = "The run has not ended.\n"
"""What a log holds until its run ends; it is written before any case runs, so a log that takes no text stops the runner then."""
EXPECTED_FILES = ("test.toml", "expected.stdout", "expected.stderr", "expected.diagnostic", "expected.lock")


@dataclass
class Outcome:
    case: str
    status: str  # "pass", "fail" or "skip"
    reason: str = ""
    details: str = ""

    def __str__(self) -> str:
        return f"{self.status.upper()} {self.case}" + (f": {self.reason}" if self.reason else "")


def load_target(identifier: str) -> dict:
    """The configuration of a target; one that is missing or is not a configuration of the target is a ValueError."""
    path = TESTS / "targets" / f"{identifier}.toml"
    if not path.is_file():
        raise ValueError(f"no target configuration {path}")
    with path.open("rb") as stream:
        configuration = tomllib.load(stream)
    if configuration.get("target") != identifier:
        raise ValueError(f"{path} names the target {configuration.get('target')!r}")
    return configuration


def discover() -> list[Path]:
    return sorted(path.parent for category in CATEGORIES for path in (TESTS / category).rglob("test.toml"))


def case_name(directory: Path) -> str:
    return str(directory.relative_to(TESTS))


def compiler_command(compiler: str, verb: str, source: Path, case: dict) -> list[str]:
    return [compiler, verb, str(source), "--color", "never", *target_options(case)]


def executable_name(source: Path) -> str:
    if source.is_dir():
        with (source / "huros.toml").open("rb") as stream:
            return tomllib.load(stream)["package"]["name"]
    return source.stem


def build_kernels(compiler: str, case: dict, work: Path) -> None:
    """Compiles the kernels that the program of a case loads, and puts their PTX text beside them, where it embeds the file (Section 9.20)."""
    kernels = work / case["kernels"]
    result = execute(compiler_command(compiler, "compile", kernels, {"target": KERNEL_TARGET}), work, COMPILE_TIMEOUT_SECONDS)
    expect_accepted(result, "huros compile of the kernels", {})
    embedded = kernels.with_suffix(KERNEL_SUFFIX)
    written = kernels.parent / OUTPUT_FOLDER / KERNEL_TARGET / DEFAULT_PROFILE / embedded.name
    if not written.is_file():
        raise CaseFailure(f"huros compile of the kernels succeeded but wrote no file at {written.relative_to(work)}")
    shutil.copyfile(written, embedded)


def compile_and_run(compiler: str, case: dict, directory: Path, work: Path, target: str) -> None:
    if "kernels" in case:
        build_kernels(compiler, case, work)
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
    expect_first_error(stderr, case["code"], case.get("file", Path(case["source"]).name), case.get("position"))


def keep_work_directory(work: Path, destination: Path) -> None:
    """Copies a case's work directory; a failure is reported on standard error and does not fail the case."""
    try:
        shutil.copytree(work, destination, symlinks=True)
    except OSError as error:
        print(f"warning: cannot keep the work directory {work}: {error}", file=sys.stderr)


def remove_work_directory(work: Path) -> None:
    """Removes a case's work directory; a failure is reported on standard error and does not fail the case."""
    try:
        shutil.rmtree(work)
    except OSError as error:
        print(f"warning: cannot remove the work directory {work}: {error}", file=sys.stderr)


def copy_sources(directory: Path, work: Path) -> None:
    """Copies the files of a case that the compiler may see: all but the case's own description and expectations."""
    for path in directory.rglob("*"):
        if path.is_dir() or (path.parent == directory and path.name in EXPECTED_FILES):
            continue
        destination = work / path.relative_to(directory)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, destination)


def check_case(compiler: str, case: dict, directory: Path, work: Path, target: str) -> None:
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


def run_case(compiler: str, directory: Path, target: str, keep: Path | None) -> None:
    with (directory / "test.toml").open("rb") as stream:
        case = tomllib.load(stream)
    work = Path(tempfile.mkdtemp(prefix="huros-case-"))
    try:
        copy_sources(directory, work)
        check_case(compiler, case, directory, work, target)
    finally:
        if keep is not None:
            keep_work_directory(work, keep / directory.relative_to(TESTS))
        remove_work_directory(work)


def selection(directory: Path, milestone: int, configuration: dict, filter_text: str) -> tuple[bool, str]:
    """Whether a case is in scope, and the reason to skip it if it cannot run here."""
    if filter_text not in case_name(directory):
        return False, ""
    with (directory / "test.toml").open("rb") as stream:
        case = tomllib.load(stream)
    if case["milestone"] > milestone:
        return False, ""
    if case.get("procedure") in GENERATOR_PROCEDURES:
        return True, GENERATOR_PROCEDURES[case["procedure"]]
    if "target" in case and case["target"] not in configuration.get("targets", []):
        return True, f"needs the target {case['target']}"
    missing = [item for item in case.get("requires", []) if item not in configuration.get("capabilities", [])]
    if missing:
        return True, f"needs {', '.join(missing)}"
    return True, ""


def job_count(text: str) -> int:
    if not text.isdecimal() or int(text) < 1:
        raise argparse.ArgumentTypeError(f"needs a whole number from 1, not {text}")
    return int(text)


def executable_path(name: str) -> str:
    """The resolved path of a compiler given by its path, or by its name on the PATH."""
    path = Path(shutil.which(name) or name)
    if not path.is_file() or not os.access(path, os.X_OK):
        raise ValueError(f"no compiler that can be run at {name}")
    return str(path.resolve())


def start_log(path: Path) -> None:
    try:
        path.write_text(UNFINISHED_LOG, encoding="utf-8")
    except OSError as error:
        raise ValueError(f"cannot write the log {path}: {error}") from error


def prepare_kept_directory(path: Path) -> None:
    """Creates the folder of --keep and tries whether it takes a directory. It must be empty, so that it never mixes two runs."""
    try:
        path.mkdir(parents=True, exist_ok=True)
        tempfile.TemporaryDirectory(dir=path).cleanup()
        empty = not any(path.iterdir())
    except OSError as error:
        raise ValueError(f"cannot keep work directories in {path}: {error}") from error
    if not empty:
        raise ValueError(f"cannot keep work directories in {path}, which is not empty")


def parse_options(words: list[str]) -> argparse.Namespace:
    """
    The options of the command line, with the resolved path of the compiler and the
    configuration of the target, once the log and the folder of --keep can be written. An
    invalid option ends the runner with exit status 2 before any case runs.
    """
    arguments = argparse.ArgumentParser(description=__doc__.split("\n\n")[0].strip())
    arguments.add_argument("--compiler", required=True, help="path of the huros executable under test")
    arguments.add_argument("--milestone", type=int, choices=MILESTONES, default=MILESTONES[-1],
                           help="run the cases of this milestone and every earlier one")
    arguments.add_argument("--target", default="x86_64-unknown-linux-gnu", help="target configuration in tests/targets")
    arguments.add_argument("--filter", default="", help="run only cases whose path below tests contains this text")
    arguments.add_argument("--jobs", type=job_count, default=os.cpu_count() or 1)
    arguments.add_argument("--log", type=Path, help="write the full log, with the details of failures, to this file")
    arguments.add_argument("--keep", type=Path, help="keep the work directory of every case under this directory, which must be new or empty")
    options = arguments.parse_args(words)
    try:
        options.compiler = executable_path(options.compiler)
        options.configuration = load_target(options.target)
        if options.keep:
            prepare_kept_directory(options.keep)
        if options.log:
            start_log(options.log)
    except ValueError as error:
        arguments.error(str(error))
    return options


def select_cases(options: argparse.Namespace) -> tuple[list[Path], list[Outcome]]:
    """The cases in scope that the target's configuration can run, and the outcomes of those that it cannot."""
    selected: list[Path] = []
    skipped: list[Outcome] = []
    for directory in discover():
        in_scope, skip_reason = selection(directory, options.milestone, options.configuration, options.filter)
        if not in_scope:
            continue
        if skip_reason:
            skipped.append(Outcome(case_name(directory), "skip", skip_reason))
        else:
            selected.append(directory)
    return selected, skipped


def attempt(options: argparse.Namespace, directory: Path) -> Outcome:
    """The outcome of a case. One that the runner cannot finish, whatever stops it, fails alone, and the others still run."""
    try:
        run_case(options.compiler, directory, options.target, options.keep)
    except CaseFailure as failure:
        return Outcome(case_name(directory), "fail", failure.reason, failure.details)
    except Exception as error:
        reason = f"the runner cannot finish the case: {type(error).__name__}: {error}"
        return Outcome(case_name(directory), "fail", reason, traceback.format_exc())
    return Outcome(case_name(directory), "pass")


def summary_line(options: argparse.Namespace, outcomes: list[Outcome], seconds: float) -> str:
    counts = Counter(outcome.status for outcome in outcomes)
    return (
        f"milestone {options.milestone}, target {options.target}: {counts['pass']} passed, {counts['fail']} failed, "
        f"{counts['skip']} skipped, of {len(outcomes)} cases in scope ({seconds:.1f} s)"
    )


def write_log(path: Path, outcomes: list[Outcome], summary: str) -> None:
    details = [f"--- {outcome.case}\n{outcome.details}" for outcome in outcomes if outcome.details]
    path.write_text("\n".join([*map(str, outcomes), summary, "", *details]) + "\n", encoding="utf-8")


def main() -> int:
    options = parse_options(sys.argv[1:])
    selected, outcomes = select_cases(options)
    if not selected and not outcomes:
        print(f"error: no case up to milestone {options.milestone} has {options.filter!r} in its path below tests", file=sys.stderr)
        return INVALID_COMMAND_LINE_STATUS
    started = time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=options.jobs) as pool:
        outcomes.extend(pool.map(functools.partial(attempt, options), selected))
    summary = summary_line(options, outcomes, time.monotonic() - started)
    outcomes.sort(key=lambda outcome: outcome.case)
    for outcome in outcomes:
        if outcome.status != "pass":
            print(outcome)
    print(summary)
    if options.log:
        try:
            write_log(options.log, outcomes, summary)
        except OSError as error:
            print(f"error: cannot write the log {options.log}: {error}", file=sys.stderr)
            return 1
    return 1 if any(outcome.status == "fail" for outcome in outcomes) else 0


if __name__ == "__main__":
    sys.exit(main())
