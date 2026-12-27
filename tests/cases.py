"""
A case of the conformance suite (decision 0008): its fields, the milestone it belongs to, the
pattern of its trap report, and the files that its directory holds.
"""

from __future__ import annotations

import posixpath
import re
from dataclasses import dataclass, field
from enum import IntEnum
from pathlib import Path

from commands import KERNEL_SUFFIX


class Milestone(IntEnum):
    """The milestones whose phases decide the generated cases (decision 0008)."""

    LEXER = 2
    PARSER = 3
    TYPES = 4
    SAFETY = 5
    PROGRAMS = 6
    LIBRARY = 7
    TOOLCHAIN = 8
    TARGETS = 10


CODE_MILESTONES = {
    0: Milestone.LEXER, 1: Milestone.PARSER, 2: Milestone.TYPES, 3: Milestone.TYPES, 4: Milestone.SAFETY, 5: Milestone.SAFETY, 6: Milestone.SAFETY,
    7: Milestone.SAFETY, 8: Milestone.SAFETY, 9: Milestone.TYPES, 10: Milestone.TOOLCHAIN,
}
"""The milestone that reports the codes of each hundred, so 4 stands for H0400 to H0499 (Section 8.13)."""
LATER_CODES = {"H0020": Milestone.TYPES, "H0024": Milestone.TYPES, "H0328": Milestone.SAFETY}
"""
The codes that a later phase reports than the others of their hundred: the first two compare a
documentation text with the declaration after it, and the first flow analysis finds the last
(Section 7.4).
"""
FREESTANDING_TARGET = "thumbv7em-none-eabihf"
"""The target of the reference board, on which the freestanding programs of the specification run (Section 9.5)."""
TRAP_REPORT = re.compile(r"^trap (T[0-9]{4}) in (\S+) at line ")
TRAP_REPORT_FIELDS = {"{line}": "[0-9]+", "{column}": "[0-9]+", "{function}": "[A-Za-z_][A-Za-z0-9_]*"}
CONTROL_CHARACTERS = (*range(0x20), 0x7F)
TOML_ESCAPES = str.maketrans({
    **{code: f"\\u{code:04X}" for code in CONTROL_CHARACTERS}, "\\": "\\\\", '"': '\\"', "\n": "\\n", "\t": "\\t",
})
"""The escapes of the characters that a basic string of TOML cannot hold as they are."""
EMBEDDED_FILE = re.compile(r'\bembedfile\("([^"]*)"\)')
"""A call of embedfile with the path as a literal, relative to the file of the module (Section 9.2)."""
PROGRAM_SUFFIX = ".huros"
PACKAGE = "package"
"""The folder of a case that holds the package it works on, if it works on one."""
CURATED_BASE_FIELDS = {"id", "category", "kind", "milestone", "title", "origin", "section"}
"""The fields that every [[case]] entry of tests/curated.toml gives."""
FieldValue = str | int | list[str] | dict[str, str | int]
"""What a field of a test.toml holds: a text, a number, a list of texts, or a table of texts and numbers."""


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
    kernels: str = ""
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
    extra: dict[str, FieldValue] = field(default_factory=dict)

    def directory(self) -> str:
        return f"{self.category}/{self.identifier}"

    def hold_package(self, files: dict[str, str]) -> None:
        """Makes these files, whose paths are relative to its folder, the package that the case works on."""
        self.source = PACKAGE
        self.files = {f"{PACKAGE}/{path}": content for path, content in files.items()}

    def missing_embedded_files(self) -> list[str]:
        """The files that the programs of the case embed and that it neither holds nor has built from its kernels."""
        present = set(self.files)
        if self.kernels:
            present.add(self.kernels.removesuffix(PROGRAM_SUFFIX) + KERNEL_SUFFIX)
        embedded = {
            posixpath.normpath(posixpath.join(posixpath.dirname(path), name))
            for path, program in self.files.items() if path.endswith(PROGRAM_SUFFIX) for name in EMBEDDED_FILE.findall(program)
        }
        return sorted(embedded - present)


def refuse_unread_fields(owner: str, entry: dict, read: set[str], reader: str) -> None:
    """Refuses an entry of tests/curated.toml with a field that nothing reads, since its case would check less than the entry says."""
    unread = sorted(entry.keys() - read)
    if unread:
        raise GenerationError(f"{owner} gives {', '.join(unread)}, which {reader} does not read")


def curated_base(entry: dict) -> TestCase:
    """The case of an entry with its CURATED_BASE_FIELDS."""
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
        raise GenerationError(f"case {identifier} names the file {relative!r}, outside its directory")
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


def expected_trap_pattern(owner: str, entry: dict) -> str:
    """
    The regular expression for the first line of the trap report of an entry's program. Without
    a template, as for a trap inside a library function, only the code is pinned.
    """
    if "trap-report" not in entry:
        return f"^trap {entry['code']} "
    try:
        return trap_report_pattern(entry["trap-report"], Path(entry["source"]).name, entry["code"])
    except GenerationError as error:
        raise GenerationError(f"{owner}: {error}") from error


def reject_milestone(code: str, uses_library: bool) -> int:
    """
    The milestone whose phase reports a code (decision 0008). A program that needs the
    declarations of the standard library is never earlier than the safety rules, whose worked
    examples need them.
    """
    milestone = LATER_CODES.get(code, CODE_MILESTONES[int(code[1:]) // 100])
    return max(milestone, Milestone.SAFETY) if uses_library else milestone


def program_milestone(kind: str, category: str, uses_library: bool) -> int:
    """The milestone that first accepts a program, or runs it."""
    if uses_library or (kind != "check" and category == "library"):
        return Milestone.LIBRARY
    return Milestone.SAFETY if kind == "check" else Milestone.PROGRAMS


def toml_string(value: str) -> str:
    return '"' + value.translate(TOML_ESCAPES) + '"'


def toml_value(value: str | int | list[str]) -> str:
    if isinstance(value, int):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(toml_string(item) for item in value) + "]"
    return toml_string(value)


def toml_document(fields: dict[str, FieldValue]) -> str:
    """The TOML text of these fields, in their order, except that each field that holds a table follows those that hold none."""
    lines = [f"{key} = {toml_value(value)}" for key, value in fields.items() if not isinstance(value, dict)]
    for key, table in fields.items():
        if isinstance(table, dict):
            lines += ["", f"[{key}]"]
            lines += [f"{toml_string(name)} = {toml_value(value)}" for name, value in table.items()]
    return "\n".join(lines) + "\n"


def test_toml(case: TestCase) -> str:
    fields: dict[str, FieldValue] = {"kind": case.kind, "milestone": case.milestone, "title": case.title, "origin": case.origin}
    optional = {
        "section": case.section,
        "source": case.source,
        "kernels": case.kernels,
        "target": case.target,
        "command": case.command if case.kind == "reject-code" else "",
        "code": case.code,
    }
    fields.update({key: value for key, value in optional.items() if value})
    fields["requires"] = case.requires
    if case.kind in ("check", "run", "trap"):
        fields["compiler-warnings"] = case.compiler_warnings
    if case.kind in ("run", "trap"):
        fields["stdout"] = "exact" if case.stdout is not None else "any"
        fields["stderr"] = case.stderr_mode
        if case.stderr_mode == "pattern":
            fields["stderr-pattern"] = case.stderr_pattern
    elif case.stdout is not None:
        fields["stdout"] = "exact"
    fields.update(sorted(case.extra.items()))
    return toml_document(fields)


def write_case(case: TestCase, root: Path) -> None:
    directory = root / case.directory()
    if directory.exists():
        raise GenerationError(f"two cases share the directory {case.directory()}")
    directory.mkdir(parents=True)
    (directory / "test.toml").write_text(test_toml(case), encoding="utf-8", newline="\n")
    for relative, content in case.files.items():
        path = directory / checked_relative_path(case.directory(), relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", errors="surrogateescape", newline="\n")
    expected = {"expected.stdout": case.stdout, "expected.stderr": case.stderr, "expected.diagnostic": case.diagnostic}
    for name, content in expected.items():
        if content is not None and (name != "expected.stderr" or case.stderr_mode in ("exact", "prefix")):
            (directory / name).write_text(content, encoding="utf-8", newline="\n")
