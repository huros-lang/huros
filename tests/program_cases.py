"""
The cases of the programs that are written by hand for a rule of the specification: those of
the findings of its review log in tests/curated.toml, and those of tests/rules.toml (decision
0008). An entry gives its program, the rule that decides it, and what the rule says of it.
"""

from __future__ import annotations

import re
from pathlib import Path

from capabilities import library_modules_used, requirements, with_stated_requirements, writes_trap_report
from cases import PROGRAM_SUFFIX, GenerationError, Milestone, TestCase, expected_trap_pattern, program_milestone, reject_milestone
from specification import HurosSyntaxError, parse_source

RULE_SECTION = re.compile(r"\b(?:Sections?|Appendix) ((?:[0-9]+|A)(?:\.[0-9]+)*)")
POSITION = re.compile(r"line ([1-9][0-9]*), column ([1-9][0-9]*)")
CASE_KINDS = {"program": "reject-code", "accepted": "check", "run": "run", "trap": "trap"}
"""The dispositions of the entries whose program is a case of its own, each with the kind of the case."""
PROGRAM_FIELDS = {"rule", "source", "program", "manifest", "files", "target", "requires", "milestone"}
RESULT_FIELDS = {
    "program": {"code", "command", "file", "position", "validator-code", "invalid-byte"},
    "accepted": {"compiler-warnings"},
    "run": {"compiler-warnings", "stdout", "stdout-repeat", "stderr", "exit-status", "kernels"},
    "trap": {"compiler-warnings", "code", "trap-report", "trap-text", "stdout"},
}
"""The fields that an entry with a program may give for each disposition, beside those of PROGRAM_FIELDS."""
INVALID_BYTE = "\udcff"
"""The byte 0xFF, which UTF-8 does not have, as Python's surrogateescape handler writes it in a text."""


def check_program(owner: str, program: str, code: str = "", validator_code: str = "") -> object | None:
    """
    Parses a program with the reference validator, which reports only lexical and syntax
    codes. It may reject a program whose entry gives the same code, which then has no parse.
    Where it is known to report another code (decision 0013), it must report that one.
    """
    try:
        parser = parse_source(program)
    except HurosSyntaxError as error:
        if error.code == (validator_code or code):
            return None
        raise GenerationError(f"{owner} does not parse: {error}") from error
    if validator_code:
        raise GenerationError(f"{owner} parses, and its entry says that the reference validator reports {validator_code}")
    return parser


def cited_section(owner: str, rule: str) -> str:
    """The first section that the rule of an entry cites."""
    cited = RULE_SECTION.search(rule)
    if not cited:
        raise GenerationError(f"{owner} has a rule that cites no section")
    return cited.group(1)


def written_milestone(owner: str, entry: dict, kind: str, category: str, uses_library: bool) -> int:
    """
    The milestone whose phase decides the case, or the later one that its package or its target
    needs or that the entry gives. An error that only huros compile reports comes after code
    generation.
    """
    decides = reject_milestone(entry["code"], uses_library) if kind == "reject-code" else program_milestone(kind, category, uses_library)
    generation = Milestone.PROGRAMS if entry.get("command") == "compile" else 0
    package = Milestone.TOOLCHAIN if "manifest" in entry else 0
    target = Milestone.TARGETS if "target" in entry or "kernels" in entry else 0
    needed = max(decides, generation, package, target)
    if "milestone" not in entry:
        return needed
    if entry["milestone"] <= needed:
        raise GenerationError(f"{owner} gives milestone {entry['milestone']}, but its program needs milestone {needed} without that")
    return entry["milestone"]


def checked_position(owner: str, position: str, program: str) -> str:
    """The position of an error, which must be one of the program: a character of a line, or the end of the line."""
    match = POSITION.fullmatch(position)
    if not match:
        raise GenerationError(f"{owner} gives the position {position!r}, which is not of the form line L, column C")
    line, column = int(match.group(1)), int(match.group(2))
    lines = program.split("\n")
    if line > len(lines) or column > len(lines[line - 1]) + 1:
        raise GenerationError(f"{owner} gives the position {position!r}, which its program does not have")
    return position


def with_invalid_byte(program: str, position: str) -> str:
    """The program with a byte that is not valid UTF-8 at a position."""
    line, column = map(int, POSITION.fullmatch(position).groups())
    lines = program.split("\n")
    lines[line - 1] = lines[line - 1][:column - 1] + INVALID_BYTE + lines[line - 1][column - 1:]
    return "\n".join(lines)


def set_rejection(case: TestCase, entry: dict, owner: str, program: str) -> None:
    """The command that rejects the program, and where the errata fix it, the position of the error."""
    case.command = entry.get("command", "check")
    if "position" in entry:
        case.extra["position"] = checked_position(owner, entry["position"], program)
    if entry.get("invalid-byte"):
        if "position" not in entry:
            raise GenerationError(f"{owner} gives an invalid byte and no position for it")
        case.files[case.source] = with_invalid_byte(program, entry["position"])


def set_output(case: TestCase, entry: dict) -> None:
    """What the program of a case that runs writes, and how it ends."""
    case.stdout = entry["stdout"] * entry.get("stdout-repeat", 1)
    case.stderr = entry.get("stderr", "")
    case.stderr_mode = "exact" if case.stderr else "empty"
    case.kernels = entry.get("kernels", "")
    if "exit-status" in entry:
        case.extra["exit-status"] = entry["exit-status"]


def set_trap_report(case: TestCase, entry: dict, owner: str) -> None:
    """
    What a program that ends with a trap writes to standard error: the report, or nothing on a
    system where the trap has none. An entry may also give what the program printed before it.
    """
    case.stdout = entry.get("stdout")
    if writes_trap_report(case.code, entry.get("requires", [])):
        case.stderr_mode = "pattern"
        case.stderr_pattern = expected_trap_pattern(owner, entry)
        if "trap-text" in entry:
            case.extra["stderr-text"] = entry["trap-text"]
    elif "trap-report" in entry or "trap-text" in entry:
        raise GenerationError(f"{owner} gives a trap report, and a program that ends with {case.code} writes none on the system it requires")
    else:
        case.stderr_mode = "empty"


def set_files(case: TestCase, entry: dict, program: str) -> None:
    """
    The program and the further files of an entry, which lie in the folder package when the
    entry gives a manifest, and then the file that the error of a rejected program names.
    """
    files = {entry["source"]: program, **{path: content.lstrip("\n") for path, content in entry.get("files", {}).items()}}
    if "manifest" not in entry:
        case.source = entry["source"]
        case.files = files
        return
    case.hold_package({"huros.toml": entry["manifest"].lstrip("\n"), **files})
    if case.kind == "reject-code":
        case.extra["file"] = entry.get("file", Path(entry["source"]).name)


def written_case(entry: dict, owner: str, catalog: dict, **identity: str) -> TestCase:
    """
    The case of an entry with a program, which is rejected, is accepted, runs or traps. Its
    identity is the identifier, the category, the title and the origin that the case gets.
    """
    program = entry["program"].lstrip("\n")
    parser = check_program(owner, program, entry.get("code", ""), entry.get("validator-code", ""))
    for path, content in entry.get("files", {}).items():
        if path.endswith(PROGRAM_SUFFIX):
            check_program(f"{owner}, file {path},", content.lstrip("\n"), entry.get("code", ""))
    kind = CASE_KINDS[entry["disposition"]]
    uses_library = parser is not None and bool(library_modules_used(parser, catalog))
    case = TestCase(
        **identity,
        kind=kind,
        milestone=written_milestone(owner, entry, kind, identity["category"], uses_library),
        section=cited_section(owner, entry["rule"]),
        target=entry.get("target", ""),
        code=entry.get("code", ""),
        compiler_warnings=list(entry.get("compiler-warnings", [])),
    )
    needed = [] if case.target else requirements(parser, program, catalog, kind, case.code)
    case.requires = with_stated_requirements(needed, entry.get("requires", []))
    set_files(case, entry, program)
    if kind == "reject-code":
        set_rejection(case, entry, owner, program)
    elif kind == "run":
        set_output(case, entry)
    elif kind == "trap":
        set_trap_report(case, entry, owner)
    return case
