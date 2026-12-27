"""
What the runner expects of the text that a compiler or a program writes: exactly the warnings
that a case lists, a first error with its code, or the streams that the case gives (decision
0008).
"""

from __future__ import annotations

import difflib
import re
import subprocess
from pathlib import Path

from commands import CaseFailure, decode, describe_status

DIAGNOSTIC_HEADER = re.compile(r"^(?:error|warning) [HW][0-9]{4} in .+ at line [0-9]+, column [0-9]+$")
DIAGNOSTIC_DETAIL_INDENT = " "


def read_text(path: Path) -> str:
    """The text of a file of a case, with the line ends that it holds."""
    return path.read_bytes().decode("utf-8")


def text_diff(expected: str, actual: str, label: str) -> str:
    lines = difflib.unified_diff(
        expected.splitlines(keepends=True), actual.splitlines(keepends=True),
        fromfile=f"expected {label}", tofile=f"actual {label}",
    )
    return "".join(lines)


def diagnostic_headers(stderr: str) -> list[str] | None:
    """
    The headers of the diagnostics that a compiler's standard error holds, in order, or None
    when it holds anything else: every line must be a header of Section 8.13, an indented
    line of the diagnostic above it, or empty, and the first line must be a header.
    """
    lines = stderr.splitlines()
    if lines and not DIAGNOSTIC_HEADER.match(lines[0]):
        return None
    headers = []
    for line in lines:
        if DIAGNOSTIC_HEADER.match(line):
            headers.append(line)
        elif line and not line.startswith(DIAGNOSTIC_DETAIL_INDENT):
            return None
    return headers


def expect_accepted(result: subprocess.CompletedProcess, what: str, case: dict) -> None:
    """
    The compiler accepted the program, and its standard error holds exactly the warnings that
    the case lists, each a header of Section 8.13 without its severity word, in order, and
    nothing else.
    """
    stderr = decode(result.stderr, "compiler standard error")
    if result.returncode != 0:
        raise CaseFailure(f"{what} ended with {describe_status(result.returncode)}, expected exit status 0", stderr)
    expected = [f"warning {warning}" for warning in case.get("compiler-warnings", [])]
    headers = diagnostic_headers(stderr)
    if headers is None:
        raise CaseFailure(f"{what} printed text that is not a diagnostic", stderr)
    if headers != expected:
        raise CaseFailure(f"{what} printed the diagnostics {headers}, expected {expected}", stderr)


def expect_first_error(stderr: str, code: str, file: str | None, position: str | None = None) -> None:
    """
    The first error of standard error has the code, and is in the file and at the position when
    they are given. A file in the cache, such as a dependency's manifest, has no name that the
    specification fixes, and most rules fix no position.
    """
    where = ".+" if file is None else re.escape(file)
    place = "line [0-9]+, column [0-9]+" if position is None else re.escape(position)
    pattern = re.compile(rf"^error {code} in {where} at {place}$")
    first_error = next((line for line in stderr.split("\n") if line.startswith("error ")), "")
    if not pattern.match(first_error):
        expected = code + ("" if file is None else f" in {file}") + ("" if position is None else f" at {position}")
        raise CaseFailure(f"the first error is not {expected}", stderr)


def compare_stdout(case: dict, directory: Path, stdout: str) -> None:
    if case.get("stdout") == "exact":
        expected = read_text(directory / "expected.stdout")
        if stdout != expected:
            raise CaseFailure("standard output differs", text_diff(expected, stdout, "standard output"))


def compare_output(case: dict, directory: Path, stdout: str, stderr: str) -> None:
    compare_stdout(case, directory, stdout)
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
        first, _, rest = stderr.partition("\n")
        if not re.search(case["stderr-pattern"], first):
            raise CaseFailure(f"the first line of standard error does not match {case['stderr-pattern']}", stderr)
        if case.get("stderr-text", "") not in rest:
            raise CaseFailure(f"the lines of standard error after the first do not hold {case['stderr-text']!r}", stderr)
