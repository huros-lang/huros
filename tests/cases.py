"""
A case of the conformance suite (decision 0008): its fields, the milestone it belongs to, the
pattern of its trap report, and the files that its directory holds.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

NON_HOST_MILESTONE = 10
TRAP_REPORT = re.compile(r"^trap (T[0-9]{4}) in (\S+) at line ")
TRAP_REPORT_FIELDS = {"{line}": "[0-9]+", "{column}": "[0-9]+", "{function}": "[A-Za-z_][A-Za-z0-9_]*"}


class GenerationError(Exception):
    """A defect in the inputs that would make the suite wrong."""


@dataclass
class TestCase:
    """One test case: the files of its directory and the fields of its test.toml."""

    identifier: str
    category: str
    kind: str
    milestone: int
    title: str
    origin: str
    files: dict[str, str] = field(default_factory=dict)
    section: str = ""
    source: str = ""
    target: str = ""
    command: str = ""
    requires: list[str] = field(default_factory=list)
    code: str = ""
    stdout: str | None = None
    stderr: str | None = None
    stderr_mode: str = "any"
    stderr_pattern: str = ""
    diagnostic: str | None = None
    compiler_warnings: list[str] = field(default_factory=list)
    extra: dict[str, str | int | list[str]] = field(default_factory=dict)

    def directory(self) -> str:
        return f"{self.category}/{self.identifier}"


def curated_base(entry: dict) -> TestCase:
    return TestCase(
        identifier=entry["id"],
        category=entry["category"],
        kind=entry["kind"],
        milestone=entry["milestone"],
        title=entry["title"],
        origin=entry["origin"],
        section=entry["section"],
    )


def checked_relative_path(identifier: str, relative: str) -> str:
    """A path of a case's file, which must stay inside the case's directory."""
    parts = Path(relative).parts
    if Path(relative).is_absolute() or not parts or ".." in parts:
        raise GenerationError(f"curated case {identifier} names the file {relative!r}, outside its directory")
    return relative


def trap_report_pattern(report: str, source: str, code: str) -> str:
    """
    The regular expression for the first line of a trap report, from a template in which
    {line}, {column} and {function} stand for any value. The report must name the trap code
    and the source file of its case.
    """
    match = TRAP_REPORT.match(report)
    if not match or match.group(1) != code or match.group(2) != source:
        raise GenerationError(f"the trap report {report!r} does not name {code} in {source}")
    parts = re.split(r"(\{line\}|\{column\}|\{function\})", report)
    return "^" + "".join(TRAP_REPORT_FIELDS.get(part, re.escape(part)) for part in parts) + "$"


def reject_milestone(code: str, uses_library: bool) -> int:
    """
    The milestone whose phase reports a code (decision 0008): lexical codes in 2, syntax
    codes in 3, name and type codes in 4, flow codes in 5, manifest codes in 8. A program
    that needs the declarations of the standard library is never earlier than 5.
    """
    group = int(code[1:]) // 100
    milestone = {0: 2, 1: 3, 2: 4, 3: 4, 4: 5, 5: 5, 6: 5, 7: 5, 8: 5, 9: 4, 10: 8}[group]
    if code == "H0328":
        milestone = 5  # reported by the first flow analysis (Section 7.4)
    if uses_library:
        milestone = max(milestone, 5)
    return milestone


def program_milestone(kind: str, category: str, uses_library: bool) -> int:
    if kind == "check":
        return 7 if uses_library else 5
    return 7 if uses_library or category == "library" else 6


def toml_string(value: str) -> str:
    escaped = []
    for character in value:
        if character == "\\":
            escaped.append("\\\\")
        elif character == '"':
            escaped.append('\\"')
        elif character == "\n":
            escaped.append("\\n")
        elif character == "\t":
            escaped.append("\\t")
        elif ord(character) < 0x20 or ord(character) == 0x7F:
            escaped.append(f"\\u{ord(character):04X}")
        else:
            escaped.append(character)
    return '"' + "".join(escaped) + '"'


def test_toml(case: TestCase) -> str:
    fields: list[tuple[str, object]] = [
        ("kind", case.kind),
        ("milestone", case.milestone),
        ("title", case.title),
        ("origin", case.origin),
    ]
    optional = [
        ("section", case.section),
        ("source", case.source),
        ("target", case.target),
        ("command", case.command if case.kind == "reject-code" else ""),
        ("code", case.code),
    ]
    fields.extend((key, value) for key, value in optional if value)
    fields.append(("requires", case.requires))
    if case.kind in ("check", "run", "trap"):
        fields.append(("compiler-warnings", case.compiler_warnings))
    if case.kind in ("run", "trap"):
        fields.append(("stdout", "exact" if case.stdout is not None else "any"))
        fields.append(("stderr", case.stderr_mode))
        if case.stderr_mode == "pattern":
            fields.append(("stderr-pattern", case.stderr_pattern))
    elif case.stdout is not None:
        fields.append(("stdout", "exact"))
    for key in sorted(case.extra):
        fields.append((key, case.extra[key]))
    lines = []
    for key, value in fields:
        if isinstance(value, int):
            rendered = str(value)
        elif isinstance(value, list):
            rendered = "[" + ", ".join(toml_string(item) for item in value) + "]"
        elif isinstance(value, dict):
            rendered = "{ " + ", ".join(f"{toml_string(name)} = {toml_string(item)}" for name, item in value.items()) + " }"
        else:
            rendered = toml_string(value)
        lines.append(f"{key} = {rendered}")
    return "\n".join(lines) + "\n"


def write_case(case: TestCase, root: Path) -> None:
    directory = root / case.directory()
    if directory.exists():
        raise GenerationError(f"two cases share the directory {case.directory()}")
    directory.mkdir(parents=True)
    (directory / "test.toml").write_text(test_toml(case), encoding="utf-8", newline="\n")
    for relative, content in case.files.items():
        path = directory / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    expected = {"expected.stdout": case.stdout, "expected.stderr": case.stderr, "expected.diagnostic": case.diagnostic}
    for name, content in expected.items():
        if content is not None and (name != "expected.stderr" or case.stderr_mode in ("exact", "prefix")):
            (directory / name).write_text(content, encoding="utf-8", newline="\n")
