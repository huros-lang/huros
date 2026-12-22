"""
The commands that the conformance suite runs, for the compiler, its programs and git, and
the failure that ends a case.
"""

from __future__ import annotations

import signal
import subprocess
from pathlib import Path

COMPILE_TIMEOUT_SECONDS = 300
RUN_TIMEOUT_SECONDS = 60
DEPENDENCY_FAILURE_STATUS = 3


class CaseFailure(Exception):
    """A case did not behave as its expectations state."""

    def __init__(self, reason: str, details: str = ""):
        super().__init__(reason)
        self.reason = reason
        self.details = details


def describe_status(returncode: int) -> str:
    if returncode < 0:
        try:
            return f"signal {signal.Signals(-returncode).name}"
        except ValueError:
            return f"signal {-returncode}"
    return f"exit status {returncode}"


def execute(
    command: list[str], cwd: Path, timeout: int, environment: dict[str, str] | None = None, standard_input: bytes | None = None,
) -> subprocess.CompletedProcess:
    """Runs a command to its end; without standard_input, its standard input is empty."""
    source = {"stdin": subprocess.DEVNULL} if standard_input is None else {"input": standard_input}
    try:
        return subprocess.run(command, cwd=cwd, capture_output=True, timeout=timeout, check=False, env=environment, **source)
    except subprocess.TimeoutExpired as error:
        raise CaseFailure(f"timed out after {timeout} s: {' '.join(command)}") from error
    except OSError as error:
        raise CaseFailure(f"cannot run {command[0]}: {error}") from error


def decode(data: bytes, label: str) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise CaseFailure(f"{label} is not valid UTF-8") from error


def expect_status(result: subprocess.CompletedProcess, what: str, status: int) -> None:
    if result.returncode != status:
        stderr = result.stderr.decode("utf-8", errors="replace")
        raise CaseFailure(f"{what} ended with {describe_status(result.returncode)}, expected exit status {status}", stderr)
