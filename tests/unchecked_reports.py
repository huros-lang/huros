"""
The unchecked report of Section 8.5, which huros check writes: the fields of a line, and how
the toolchain cases give the lines that they expect.
"""

from __future__ import annotations

from pathlib import Path

from commands import COMPILE_TIMEOUT_SECONDS, CaseFailure, decode, execute, expect_status

# The fields of a line, which tabs separate (Section 8.5).
FIELDS = ("package", "version", "file", "line", "kind", "content hash", "reason")
UNSPECIFIED_FIELD = "{any}"
"""
Stands in an expected line for a field that Section 8.5 leaves open: the spelling of the kind
of an item, the version of the root package or of a path dependency, the line of an item that
takes several lines, the last field of an item that has neither a reason nor a safety text,
and every field of the line for a replaced linker script or start-up code but its package, its
content hash and the path of the script.
"""
PACKAGE_CONTENT = "{content}"
"""
Stands in an expected line of an audit or unchecked-report case for the content hash of the
package whose lines the case gives, which the runner computes from the package's files.
"""


def unchecked_report(compiler: str, package: Path, environment: dict[str, str], *options: str) -> list[str]:
    """The lines that huros check --report unchecked writes for a package, with these further options."""
    command = [compiler, "check", "--report", "unchecked", *options, "--color", "never"]
    result = execute(command, package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_status(result, "huros check --report unchecked", 0)
    return decode(result.stdout, "standard output").removesuffix("\n").split("\n")


def check_unchecked_lines(lines: list[str], expected: list[str]) -> None:
    """The lines of an unchecked report have the fields of the expected lines, in order, and any text for UNSPECIFIED_FIELD."""
    if len(lines) != len(expected):
        raise CaseFailure(f"the unchecked report has {len(lines)} lines, expected {len(expected)}", "\n".join(lines))
    for line, expected_line in zip(lines, expected):
        fields = line.split("\t")
        if len(fields) != len(FIELDS):
            raise CaseFailure(f"a line of the unchecked report has {len(fields)} fields, Section 8.5 gives {len(FIELDS)}", line)
        wrong = [
            name for name, field, expected_field in zip(FIELDS, fields, expected_line.split("\t"))
            if expected_field not in (field, UNSPECIFIED_FIELD)
        ]
        if wrong:
            raise CaseFailure(f"a line of the unchecked report has another {' and '.join(wrong)}", f"expected {expected_line!r}\nactual   {line!r}")
