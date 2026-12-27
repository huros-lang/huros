"""
The procedures of the toolchain cases (decision 0008). Each runs the compiler in the case's
package, with HUROS_CACHE set to an empty folder of the case's own and with a git
configuration of its own that converts line endings.
"""

from __future__ import annotations

import os
import re
import shutil
import time
from pathlib import Path

from commands import (
    COMPILE_TIMEOUT_SECONDS, DEPENDENCY_FAILURE_STATUS, RUN_TIMEOUT_SECONDS, CaseFailure, decode, execute, expect_status, target_options,
)
from dependency_procedures import procedure_audit, procedure_content_hash, procedure_fetch
from expectations import compare_stdout, expect_accepted, expect_first_error
from git_commands import git_environment
from object_files import archive_symbols, dwarf_version, exported_functions
from packages import content_hash, package_files
from unchecked_reports import PACKAGE_CONTENT, check_unchecked_lines, unchecked_report

GENERATOR_PROCEDURES = {
    "lockfile-canonical": "the generator checks the canonical order of the lockfile; the lockfile writer's tests compare their output with it",
}
"""
Procedures that the generator performs on the case's data when it writes the case, so the
runner reports the case as skipped with this reason (decision 0008).
"""
LINE_ENDING_CONVERSION = {"core.autocrlf": "true"}
"""
The setting that the compiler's own git commands have in every toolchain case: it converts
line endings in a checkout, which changes neither a content hash nor a vendored file, since
both are made of the bytes that git stores (Section 8.11).
"""
# A target identifier of Section 8.10, or a word, in a line of huros targets, whatever punctuation stands around it.
LISTED_WORD = re.compile(r"[A-Za-z0-9_]+(?:[.-][A-Za-z0-9_]+)*")
SHOWN_OUTPUT_BYTES = 200
C_COMPILER_COMMAND = "cc"
"""The command that builds C programs for the target on a machine with the capability c-compiler."""
FOREIGN_EXECUTABLE = "foreign-program"
CLOCK_STEP_SECONDS = 1
"""How much later the second build of a reproducible-output case starts, so that a time stamp in seconds differs."""
OTHER_USER = {"USER": "another", "LOGNAME": "another"}


def profile_options(case: dict) -> list[str]:
    """The options that give a command the profile of a case, when the case names one."""
    return ["--profile", case["profile"]] if "profile" in case else []


def procedure_report_checks(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """huros check --report checks accepts the package and writes the expected report."""
    result = execute([compiler, "check", "--report", "checks", "--color", "never"], package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_accepted(result, "huros check --report checks", case)
    compare_stdout(case, directory, decode(result.stdout, "standard output"))


def procedure_manifest_reads(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """
    huros check --offline reads every field of the manifest and, with an empty cache, stops at
    the first dependency it cannot fetch: exit status 3 and H1006 in huros.toml.
    """
    result = execute([compiler, "check", "--offline", "--color", "never"], package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_status(result, "huros check --offline", DEPENDENCY_FAILURE_STATUS)
    expect_first_error(decode(result.stderr, "compiler standard error"), "H1006", "huros.toml")


def procedure_command_statuses(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """
    Each command line of the case's command-statuses, split at its spaces, ends with the exit
    status given for it (Section 8.8). They run in the order of the case, for its target, and
    each gets the case's standard input, which is empty when the case gives none.
    """
    standard_input = case.get("standard-input", "").encode("utf-8")
    for line, status in case["command-statuses"].items():
        command, *arguments = line.split(" ")
        full = [compiler, command, "--color", "never", *target_options(case), *arguments]
        result = execute(full, package, COMPILE_TIMEOUT_SECONDS + RUN_TIMEOUT_SECONDS, environment, standard_input)
        expect_status(result, f"huros {line}", status)


def procedure_package_run(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """huros run, with the profile that the case names, runs the package and prints the expected output."""
    command = [compiler, "run", *profile_options(case), "--color", "never"]
    result = execute(command, package, COMPILE_TIMEOUT_SECONDS + RUN_TIMEOUT_SECONDS, environment)
    expect_status(result, "huros run", 0)
    compare_stdout(case, directory, decode(result.stdout, "standard output"))


def check_output(case: dict, written: bytes) -> None:
    """The bytes of the file that huros compile wrote have what the case gives of them."""
    if "output-pattern" in case and not re.match(case["output-pattern"].encode("utf-8"), written):
        raise CaseFailure(f"{case['output']} does not begin as {case['output-pattern']}", repr(written[:SHOWN_OUTPUT_BYTES]))
    if "archive-symbols" in case:
        symbols = sorted(archive_symbols(written))
        if symbols != sorted(case["archive-symbols"]):
            raise CaseFailure(f"the index of {case['output']} has the symbols {symbols}, expected {sorted(case['archive-symbols'])}")
    if "dwarf-version" in case:
        version = dwarf_version(written)
        if version != case["dwarf-version"]:
            raise CaseFailure(f"the debug information of {case['output']} has the DWARF version {version}, expected {case['dwarf-version']}")
    if "exported-functions" in case:
        exported = exported_functions(written)
        if not set(case["exported-functions"]) <= set(exported):
            raise CaseFailure(f"{case['output']} exports the functions {exported}, expected {case['exported-functions']} among them")


def compile_package(compiler: str, case: dict, package: Path, environment: dict[str, str], *options: str) -> None:
    """huros compile, for the case's target, with its profile and with further options, accepts the package."""
    command = [compiler, "compile", *target_options(case), *profile_options(case), *options, "--color", "never"]
    expect_accepted(execute(command, package, COMPILE_TIMEOUT_SECONDS, environment), "huros compile", case)


def written_output(case: dict, package: Path) -> bytes:
    """The bytes of the file output that huros compile wrote for the package."""
    try:
        return (package / case["output"]).read_bytes()
    except OSError as error:
        raise CaseFailure(f"huros compile succeeded but {case['output']} cannot be read: {error}") from error


def procedure_compile_output(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """
    huros compile accepts the package and writes the file output (Section 8.2), which begins
    as output-pattern describes, is a static archive with the archive-symbols, is a Windows
    executable with the dwarf-version, or is a WebAssembly module with the
    exported-functions.
    """
    compile_package(compiler, case, package, environment)
    check_output(case, written_output(case, package))


def procedure_reproducible_output(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """
    huros compile writes the file output with the same bytes for the package and for a copy
    of it in a folder of another path, which another user builds later and with another
    number of jobs (Section 7.12).
    """
    copy = package.parent / "elsewhere" / "copy"
    shutil.copytree(package, copy)
    compile_package(compiler, case, package, environment, "--jobs", "1")
    time.sleep(CLOCK_STEP_SECONDS)
    compile_package(compiler, case, copy, {**environment, **OTHER_USER}, "--jobs", "4")
    if written_output(case, package) != written_output(case, copy):
        raise CaseFailure(f"{case['output']} depends on the folder, the time, the user or the number of jobs of its build")


def procedure_foreign_program(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """
    huros compile writes the library output (Section 8.2), and the C compiler builds the
    case's foreign-program, a file beside the package, with it. The program ends with exit
    status 0 and prints the expected output (Section 6.10).
    """
    compile_package(compiler, case, package, environment)
    work = package.parent
    executable = str(work / FOREIGN_EXECUTABLE)
    command = [C_COMPILER_COMMAND, "-o", executable, str(work / case["foreign-program"]), str(package / case["output"])]
    expect_status(execute(command, work, COMPILE_TIMEOUT_SECONDS, environment), C_COMPILER_COMMAND, 0)
    result = execute([executable], work, RUN_TIMEOUT_SECONDS, environment)
    expect_status(result, "the foreign program", 0)
    compare_stdout(case, directory, decode(result.stdout, "standard output"))


def procedure_targets_list(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """
    huros targets prints one line for each target of the case, with its identifier and the
    word hosted or freestanding (Sections 8.7 and 8.10), and no other line.
    """
    result = execute([compiler, "targets", "--color", "never"], package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_status(result, "huros targets", 0)
    systems = {target: system for system in ("hosted", "freestanding") for target in case[f"{system}-targets"]}
    listed = []
    for line in decode(result.stdout, "standard output").splitlines():
        words = LISTED_WORD.findall(line)
        targets = [word for word in words if word in systems]
        if len(targets) != 1 or [word for word in words if word in systems.values()] != [systems[targets[0]]]:
            raise CaseFailure("a line of huros targets does not give one target of Section 8.10 and whether it is hosted or freestanding", line)
        listed += targets
    if sorted(listed) != sorted(systems):
        missing = sorted(systems.keys() - set(listed))
        repeated = sorted({target for target in listed if listed.count(target) > 1})
        raise CaseFailure(f"huros targets leaves out {missing} and repeats {repeated}")


def procedure_unchecked_report(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """huros check --report unchecked, for the case's target, writes the case's unchecked-lines, with the content hash of the package."""
    content = content_hash(package_files(package))
    lines = unchecked_report(compiler, package, environment, *target_options(case))
    check_unchecked_lines(lines, [line.replace(PACKAGE_CONTENT, content) for line in case["unchecked-lines"]])


PROCEDURES = {
    "report-checks": procedure_report_checks,
    "manifest-reads": procedure_manifest_reads,
    "command-statuses": procedure_command_statuses,
    "package-run": procedure_package_run,
    "compile-output": procedure_compile_output,
    "reproducible-output": procedure_reproducible_output,
    "foreign-program": procedure_foreign_program,
    "targets-list": procedure_targets_list,
    "unchecked-report": procedure_unchecked_report,
    "content-hash": procedure_content_hash,
    "fetch": procedure_fetch,
    "audit": procedure_audit,
}


def run_toolchain(compiler: str, case: dict, directory: Path, work: Path) -> None:
    procedure = PROCEDURES.get(case.get("procedure", ""))
    if procedure is None:
        raise CaseFailure(f"the runner has no procedure {case.get('procedure')!r}")
    cache = work / "cache"
    cache.mkdir()
    environment = git_environment({**os.environ, "HUROS_CACHE": str(cache)}, LINE_ENDING_CONVERSION)
    procedure(compiler, case, directory, work / case["source"], environment)
