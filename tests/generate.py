#!/usr/bin/env python3
"""
Generates the conformance suite of Section 10.1 from the specification's sources.

Usage:
    python3 tests/generate.py           rewrite every generated test case
    python3 tests/generate.py --check   exit with status 1 if the committed cases differ
                                        from a fresh generation

The cases come from five places (decision 0008):

- the code samples of the chapters, found with the fence pattern of tools/build.py after
  tools/build.py has expanded the generated sections, so that section numbers match the PDF;
- the library examples of Chapter 9, built into programs by tools/generators.py exactly as
  the PDF build validates them, with the requirements of their availability lines;
- the freestanding harness of Section 9.5, from tools/generators.py;
- the toolchain test vectors of Sections 8.5, 8.9, 8.11 and 8.12;
- tests/curated.toml: the walking skeleton, the trap tests, the packages of the toolchain
  cases, overrides of generated cases, and a disposition for every finding of the
  specification's review log, whose programs the log describes only in prose; the
  generator reads the findings tables of the log and fails unless each has one.

The generator owns the directories lexical, syntax, types, safety, semantics, library and
toolchain of tests/, and rewrites them completely. tests/targets and the files directly in
tests/ are written by hand.
"""

from __future__ import annotations

import argparse
import filecmp
import re
import shutil
import sys
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from commands import DEPENDENCY_FAILURE_STATUS
from packages import DEPENDENCY_CONTENT, PLACEHOLDER, UNSPECIFIED_FIELD, content_hash

REPOSITORY = Path(__file__).resolve().parent.parent
TESTS = REPOSITORY / "tests"
SPECIFICATION = REPOSITORY / "documentation" / "specification"
TOOLS = SPECIFICATION / "tools"
CHAPTERS = SPECIFICATION / "source" / "chapters"
CURATED = TESTS / "curated.toml"
REVIEW_LOG = SPECIFICATION / "review-log.md"

sys.path.insert(0, str(TOOLS))
import build  # noqa: E402  (the specification's own build script)
import generators  # noqa: E402
import highlight  # noqa: E402
from hurosparse import HurosSyntaxError, classify_word, parse_source, parse_statements, tokenize  # noqa: E402

GENERATED_CATEGORIES = ("lexical", "syntax", "types", "safety", "semantics", "library", "toolchain")
CHAPTER_CATEGORY = {
    "01": "semantics", "02": "lexical", "03": "syntax", "04": "types", "05": "safety",
    "06": "semantics", "07": "semantics", "08": "toolchain", "09": "library", "12": "syntax",
}
SAMPLE_LANGUAGES = ("huros", "huros-fragment", "huros-reject", "huros-reject-fragment")
ATTACHED_LANGUAGES = ("output", "stderr", "diagnostic")
HEADING = re.compile(r"^(#{1,4}) (.+?) \{#([a-z0-9-]+)((?: \.[a-z-]+)*)\}[ \t]*$")
DIAGNOSTIC_HEAD = re.compile(r"^error (H[0-9]{4}) in (\S+\.huros) at line [0-9]+, column [0-9]+$")
TRAP_HEAD = re.compile(r"^trap (T[0-9]{4}) in (\S+\.huros) at line ")
FREESTANDING_HARNESS_TARGET = "thumbv7em-none-eabihf"
HOSTED = "hosted"
TRAP_REPORT = re.compile(r"^trap (T[0-9]{4}) in (\S+) at line ")
TRAP_REPORT_FIELDS = {"{line}": "[0-9]+", "{column}": "[0-9]+", "{function}": "[A-Za-z_][A-Za-z0-9_]*"}
MODULE_REQUIREMENTS = {
    "atomics": ("every target that provides atomic operations up to 64 bits", ["atomics64"]),
    "gpu": ("device functions on `nvptx64-nvidia-cuda`; host functions on hosted Linux and Windows", ["gpu-host"]),
    "time": ("hosted targets", [HOSTED]),
    "io": ("hosted targets", [HOSTED]),
    "filesystem": ("hosted targets with a file system", [HOSTED, "filesystem"]),
    "network": ("hosted targets with sockets", [HOSTED, "sockets"]),
    "process": ("hosted targets", [HOSTED]),
    "threads": ("hosted targets with threads", [HOSTED, "threads"]),
    "sync": ("hosted targets with threads", [HOSTED, "threads"]),
}
"""
The capabilities that a program needs for each standard library module it imports, from the
module's availability line (Section 9.5): the start of the line that each one rests on, which
the generator compares with the specification's data so that a changed line is read again,
and the capabilities, which tests/targets lists for each target configuration.
"""
SPAWNING = "`spawn`, `spawnwith` and `currentdirectory` compile on WASI and Emscripten but report `unsupported` there"
PERMISSIONS = "`setreadonly` and `setmode` compile on WASI but report `unsupported` there"
FUNCTION_REQUIREMENTS = {
    ("process", "spawn"): (SPAWNING, ["processes"]),
    ("process", "spawnwith"): (SPAWNING, ["processes"]),
    ("process", "currentdirectory"): (SPAWNING, ["processes"]),
    ("process", "identifier"): ("`identifier`, which cannot fail, is not available there", ["processes"]),
    ("filesystem", "setreadonly"): (PERMISSIONS, ["permissions"]),
    ("filesystem", "setmode"): (PERMISSIONS, ["permissions"]),
    ("diagnostics", "backtrace"): ("on WebAssembly targets, which cannot walk their own stack, `backtrace` returns empty text", ["backtraces"]),
}
"""
The capabilities that a program needs for the functions whose availability lines single them
out, keyed by module and function: a phrase of the line, which must still be in it, and the
capabilities. processes: the system creates child processes and gives process identifiers,
unlike WASI and Emscripten; permissions: the file system has permissions, unlike WASI;
backtraces: a hosted target that can walk its own stack, unlike WebAssembly.
"""
PRELUDE_TYPES = (
    "view", "editview", "array", "tuple", "optional", "outcome", "pointer", "vector", "dynamic",
    "editdynamic", "foreignfunction", "range", "order", "formatter",
)
"""
The composite type constructors, order and formatter. With the prelude interfaces of Section
9.4 and the variants of order below, they are the names of the prelude that warning W0205
covers besides the builtins of Table 4, which come from the specification's data (erratum E23).
"""
# The prelude interfaces of Section 9.4: derived, declared in its sample, and closed.
DERIVED_INTERFACES = ("copyable", "sendable", "shareable", "unanchored", "plain")
DECLARED_INTERFACES = (
    "equatable", "ordered", "printable", "iterable", "editable", "consumable", "addable",
    "subtractable", "multipliable", "divisible", "negatable",
)
CLOSED_INTERFACES = ("integral", "byteintegral", "floatingpoint", "numeric")
# The variants of order, which act as the prelude's constants.
ORDER_VARIANTS = ("less", "equal", "greater")
STANDARD_INTERFACES_HEADING = "standard-interfaces"
BUILTIN_NAME = re.compile(r"([a-z][a-z0-9]*)\(")
SIZED_TYPE_FORM = re.compile(r"(?:unsignedinteger|integer|uint|int)[0-9]+")
DECLARATION_WARNINGS = ("W0101", "W0102", "W0205")
DECLARATION_MODIFIERS = ("export", "unchecked", "foreign")
GPU_TARGET = "nvptx64-nvidia-cuda"
NON_HOST_MILESTONE = 10
REPOSITORY_NAME = re.compile(r"^[a-z][a-z0-9]*$")
RELEASE_VERSION = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
PLACEHOLDER_PREFIXES = ("{repository:", "{commit:", "{shortcommit:", "{content:")
UNHASHABLE_PATH_FIELDS = ("symbolic-links", "undecodable-paths")
UNCHECKED_REASON = re.compile(r'^ *unchecked "((?:[^"\\]|\\.)*)"$')
# The escapes of one character of Section 2.9.4, which the reasons of audit cases may use.
STRING_ESCAPES = {"\\": "\\", '"': '"', "n": "\n", "r": "\r", "t": "\t", "0": "\0", "{": "{", "}": "}"}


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


# Specification samples


@dataclass
class Block:
    language: str
    code: str
    chapter: str
    line: int
    section: str
    heading: str
    title: str
    ordinal: int


class HeadingNumbers:
    """Numbers headings exactly as tools/build.py numbers them in the PDF."""

    def __init__(self) -> None:
        self.chapter = 0
        self.appendix = 0
        self.label = ""
        self.counters = [0, 0, 0]

    def number(self, level: int, classes: str) -> str:
        if level == 1:
            self.counters = [0, 0, 0]
            if ".unnumbered" in classes:
                self.label = ""
            elif ".appendix" in classes:
                self.appendix += 1
                self.label = chr(ord("A") + self.appendix - 1)
            else:
                self.chapter += 1
                self.label = str(self.chapter)
            return self.label
        if ".unnumbered" in classes or not self.label:
            return ""
        self.counters[level - 2] += 1
        for deeper in range(level - 1, 3):
            self.counters[deeper] = 0
        return ".".join([self.label] + [str(value) for value in self.counters[: level - 1]])


def chapter_blocks(data: dict) -> tuple[list[Block], dict[str, str]]:
    """
        Every fenced block of every chapter, with the number of the section that holds it,
        and the number of every heading by its identifier.
    """
    numbers = HeadingNumbers()
    blocks: list[Block] = []
    sections: dict[str, str] = {}
    for chapter in sorted(CHAPTERS.glob("*.md")):
        raw = chapter.read_text(encoding="utf-8")
        expanded = build.expand_generated(raw, data)
        raw_fences = list(build.FENCE.finditer(raw))
        expanded_fences = list(build.FENCE.finditer(expanded))
        if len(raw_fences) != len(expanded_fences):
            raise GenerationError(f"{chapter.name}: generated sections added or removed fenced blocks")
        fence_spans = [(match.start(), match.end()) for match in expanded_fences]
        section, heading, title, ordinal = "", "", "", 0
        fence_index = 0
        offset = 0
        for line in expanded.splitlines(keepends=True):
            start = offset
            offset += len(line)
            inside = any(low <= start < high for low, high in fence_spans)
            match = HEADING.match(line.rstrip("\n"))
            if match and not inside:
                section = numbers.number(len(match.group(1)), match.group(4))
                heading, title, ordinal = match.group(3), match.group(2), 0
                sections[heading] = section
                continue
            while fence_index < len(expanded_fences) and expanded_fences[fence_index].start() == start:
                fence = expanded_fences[fence_index]
                original = raw_fences[fence_index]
                ordinal += 1
                blocks.append(Block(
                    language=fence.group(1) or "text",
                    code=fence.group(2),
                    chapter=chapter.name,
                    line=raw[: original.start()].count("\n") + 1,
                    section=section,
                    heading=heading,
                    title=title,
                    ordinal=ordinal,
                ))
                fence_index += 1
        if fence_index != len(expanded_fences):
            raise GenerationError(f"{chapter.name}: {len(expanded_fences) - fence_index} fenced blocks were not placed")
    return blocks, sections


def parse_sample(language: str, code: str):
    """Parses a sample with the reference validator, as the PDF build does."""
    parse = parse_statements if language.endswith("fragment") else parse_source
    try:
        return parse(code)
    except HurosSyntaxError as error:
        raise GenerationError(f"a sample does not parse: {error}\n{code}") from error


def library_modules_used(parser, catalog: dict) -> list[str]:
    paths = set(parser.imports.values()) | {path for path, _, _ in parser.imported_names}
    return sorted(path.split(".")[0] for path in paths if path.split(".")[0] in catalog)


def check_availability(data: dict) -> None:
    """Fails when an availability line no longer holds the text that the requirements rest on."""
    lines = {module["name"]: module.get("availability", "") for module in data["stdlib"]["modules"]}
    for name, (start, _) in MODULE_REQUIREMENTS.items():
        if not lines.get(name, "").startswith(start):
            raise GenerationError(f"the availability line of {name} changed; read it again: {lines.get(name)!r}")
    for (name, function), (phrase, _) in FUNCTION_REQUIREMENTS.items():
        if phrase not in lines.get(name, ""):
            raise GenerationError(f"the availability line of {name} no longer singles out {function}; read it again")


def functions_used(parser, program: str) -> set[tuple[str, str]]:
    """
    The functions with requirements of their own that a program names: imported by name, or
    written after a name that an import gives their module.
    """
    named = {(path, name) for path, name, _ in parser.imported_names}
    used = set()
    for module, function in FUNCTION_REQUIREMENTS:
        aliases = [alias for alias, path in parser.imports.items() if path == module]
        qualified = any(re.search(rf"\b{re.escape(alias)}\.{function}\b", program) for alias in aliases)
        if qualified or (module, function) in named:
            used.add((module, function))
    return used


def requirements(parser, program: str, catalog: dict, kind: str) -> list[str]:
    """
    The capabilities a case on the host needs: those of the modules it imports and of the
    functions it names that have requirements of their own (Section 9.5), and a hosted target
    for a program that runs, since print needs standard output (Section 9.2). A program that
    the reference validator rejects has no parse, and needs only what its kind needs.
    """
    needed = set()
    if parser is not None:
        for module in library_modules_used(parser, catalog):
            needed.update(MODULE_REQUIREMENTS.get(module, ("", []))[1])
        for key in functions_used(parser, program):
            needed.update(FUNCTION_REQUIREMENTS[key][1])
    if kind in ("run", "trap"):
        needed.add(HOSTED)
    return sorted(needed)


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


def hidden_prelude_names(data: dict, blocks: list[Block]) -> frozenset[str]:
    """
    The names that W0205 covers (erratum E23). The builtins are read from the data of Table
    4, and the interfaces that the sample of Section 9.4 declares are compared with it.
    """
    builtins = set()
    for entry in data["builtins"]["functions"]:
        match = BUILTIN_NAME.search(entry["signature"])
        if not match:
            raise GenerationError(f"no name in the builtin signature {entry['signature']!r}")
        builtins.add(match.group(1))
    samples = [block.code for block in blocks if block.heading == STANDARD_INTERFACES_HEADING and block.language in SAMPLE_LANGUAGES]
    declared = tuple(re.findall(r"^export interface ([a-z]+)", "\n".join(samples), re.M))
    if declared != DECLARED_INTERFACES:
        raise GenerationError(f"the sample of Section 9.4 declares the interfaces {declared}; read erratum E23 again")
    return frozenset(builtins).union(PRELUDE_TYPES, DERIVED_INTERFACES, DECLARED_INTERFACES, CLOSED_INTERFACES, ORDER_VARIANTS)


def warning_candidate(word: str) -> str:
    """
    The warning that a declaration named `word` gets (erratum E19): W0101 when it differs
    from a reserved word only in letter case, W0102 when it has the form of a sized type name
    with an invalid width, and nothing otherwise.
    """
    lowered = word.lower()
    if lowered != word and classify_word(lowered, 1, 1).kind != "name":
        return "W0101"
    if SIZED_TYPE_FORM.fullmatch(word) and classify_word(word, 1, 1).kind == "name":
        return "W0102"
    return ""


def is_op(token, symbol: str) -> bool:
    return token.kind == "op" and token.value == symbol


def declared_names(line: list) -> list:
    """The name tokens that one module-level logical line declares (Section 3.2)."""
    words = [token for token in line if not (token.kind == "keyword" and token.value in DECLARATION_MODIFIERS)]
    if not words or words[0].kind != "keyword":
        return []
    keyword, rest = words[0].value, words[1:]
    if keyword == "function":
        return [token for token, after in zip(rest, rest[1:]) if token.kind == "name" and is_op(after, "(")][:1]
    if keyword in ("structure", "enumeration", "interface", "type"):
        return rest[:1] if rest and rest[0].kind == "name" else []
    if keyword not in ("constant", "variable"):
        return []
    if rest and is_op(rest[0], "("):
        closing = next((index for index, token in enumerate(rest) if is_op(token, ")")), len(rest))
        return [token for token in rest[1:closing] if token.kind == "name"]
    target = rest[:next((index for index, token in enumerate(rest) if is_op(token, "=")), len(rest))]
    return [token for token in target if token.kind == "name"][-1:]


def module_declarations(tokens: list) -> list:
    """The name tokens that the module-level declarations of a program introduce, in order."""
    names = []
    depth = 0
    line: list = []
    for token in tokens:
        if token.kind in ("indent", "dedent"):
            depth += 1 if token.kind == "indent" else -1
        elif depth > 0:
            continue
        elif token.kind in ("newline", "eof"):
            names.extend(declared_names(line))
            line = []
        else:
            line.append(token)
    return names


HEADER_POSITION = re.compile(r"^(W[0-9]{4}) in \S+ at line ([0-9]+), column ([0-9]+)$")


def declaration_warnings(program: str, file: str, hidden: frozenset[str]) -> tuple[list[str], dict]:
    """
    The headers of the warnings that errata E19 and E23 require at the names of a program's
    module-level declarations, in the order of their positions, and the positions of every
    other name that could give W0101 or W0102 where a body declares it, with that code.
    """
    tokens = tokenize(program)
    declared = module_declarations(tokens)
    headers = []
    for token in declared:
        for code in (warning_candidate(token.value), "W0205" if token.value in hidden else ""):
            if code:
                headers.append(f"{code} in {file} at line {token.line}, column {token.column}")
    names = {token.value for token in declared}
    elsewhere: dict[str, list[tuple[str, int, int]]] = {}
    for token in tokens:
        if token.kind == "name" and token.value not in names and warning_candidate(token.value):
            elsewhere.setdefault(token.value, []).append((warning_candidate(token.value), token.line, token.column))
    return headers, elsewhere


def header_position(header: str) -> tuple[str, int, int]:
    match = HEADER_POSITION.match(header)
    if not match:
        raise GenerationError(f"{header!r} is not a warning header of Section 8.13 without its severity word")
    return match.group(1), int(match.group(2)), int(match.group(3))


def check_declaration_warnings(case: TestCase, hidden: frozenset[str]) -> None:
    """
    Fails when an accepted program does not list, in the order of their positions, exactly
    the declaration warnings that errata E19 and E23 require: those of its module-level
    declarations, which are computed, and one at a declaration of each other name that could
    give W0101 or W0102, which the case must list at one of that name's places, since the
    generator does not find declarations inside bodies.
    """
    if case.kind not in ("check", "run", "trap") or case.source not in case.files:
        return
    module_level, elsewhere = declaration_warnings(case.files[case.source], Path(case.source).name, hidden)
    listed = [warning for warning in case.compiler_warnings if warning.split(" ", 1)[0] in DECLARATION_WARNINGS]
    places = {place: name for name, found in elsewhere.items() for place in found}
    others = [warning for warning in listed if warning not in module_level]
    covered = {places.get(header_position(warning)) for warning in others}
    problems = []
    if [warning for warning in listed if warning in module_level] != module_level:
        problems.append(f"the warnings {module_level} of its module-level declarations")
    if None in covered or covered != set(elsewhere):
        problems.append(f"one warning at a place of each of {sorted(elsewhere)}")
    if sorted(listed, key=lambda warning: header_position(warning)[1:]) != listed:
        problems.append("the order of their positions")
    if problems:
        raise GenerationError(f"{case.directory()} lists the warnings {listed}; errata E19 and E23 require {'; '.join(problems)}")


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


def wrap_statements(code: str) -> str:
    """Huros statements become the body of main (Section 1.3)."""
    body = "\n".join("    " + line if line.strip() else line for line in code.rstrip("\n").split("\n"))
    return f"function main()\n{body}\n"


def sample_requirements(code: str) -> tuple[str, list[str]]:
    """The target a chapter sample needs, and the capabilities it needs beyond a hosted target."""
    if re.search(r"^pragma entry\b|^pragma callingconvention interrupt\b", code, re.MULTILINE):
        return FREESTANDING_HARNESS_TARGET, []
    if re.search(r"\btarget\.architecture == x64\b", code):
        return "", ["x64"]
    return "", []


def chapter_cases(blocks: list[Block], catalog: dict) -> list[TestCase]:
    cases: list[TestCase] = []
    previous_file = ""
    for index, block in enumerate(blocks):
        if block.language not in SAMPLE_LANGUAGES:
            if block.language not in ATTACHED_LANGUAGES:
                previous_file = ""
            continue
        attached: dict[str, Block] = {}
        for following in blocks[index + 1:]:
            if following.chapter != block.chapter or following.language not in ATTACHED_LANGUAGES:
                break
            attached[following.language] = following
        category = CHAPTER_CATEGORY[block.chapter[:2]]
        parser = parse_sample(block.language, block.code)
        uses_library = bool(library_modules_used(parser, catalog))
        origin = f"documentation/specification/source/chapters/{block.chapter}:{block.line}"
        identifier = f"{block.heading}-{block.ordinal}"
        case = TestCase(
            identifier=identifier,
            category=category,
            kind="",
            milestone=0,
            title=block.title,
            origin=origin,
            section=block.section,
        )
        if block.language.startswith("huros-reject"):
            if "diagnostic" not in attached:
                raise GenerationError(f"{origin}: a rejected sample has no diagnostic")
            diagnostic = attached["diagnostic"].code
            if not diagnostic.endswith("\n") or diagnostic.endswith("\n\n"):
                raise GenerationError(f"{origin}: the diagnostic does not end its last line with one line feed")
            match = DIAGNOSTIC_HEAD.match(diagnostic.split("\n", 1)[0])
            if not match:
                raise GenerationError(f"{origin}: the diagnostic does not start with the format of Section 8.13")
            case.kind = "reject"
            case.code = match.group(1)
            case.source = match.group(2)
            case.diagnostic = diagnostic
            case.milestone = reject_milestone(case.code, uses_library)
            program = block.code if block.language == "huros-reject" else wrap_statements(block.code)
            case.files[case.source] = program
            previous_file = case.source
            cases.append(case)
            continue
        program = block.code if block.language == "huros" else wrap_statements(block.code)
        is_program = block.language == "huros-fragment" or bool(highlight.PROGRAM_ENTRY.search(block.code))
        case.target, case.requires = sample_requirements(block.code)
        output = attached.get("output")
        error = attached.get("stderr")
        if is_program and (output or error):
            trap = error is not None and TRAP_HEAD.match(error.code)
            case.kind = "trap" if trap else "run"
            case.stdout = output.code if output else ""
            case.stderr = error.code if error else ""
            # Erratum E22: a Standard error block shows a trap report without its backtrace.
            case.stderr_mode = ("prefix" if trap else "exact") if error else "empty"
            case.source = trap.group(2) if trap else (previous_file or "sample.huros")
            if trap:
                case.code = trap.group(1)
        else:
            if output or error:
                raise GenerationError(f"{origin}: a module fragment has an output block")
            case.kind = "check"
            case.source = previous_file or "sample.huros"
        case.milestone = program_milestone(case.kind, category, uses_library)
        if case.target:
            case.milestone = NON_HOST_MILESTONE
        else:
            needed = requirements(parser, block.code, catalog, case.kind)
            case.requires = sorted(set(case.requires) | set(needed))
        case.files[case.source] = program
        previous_file = ""
        cases.append(case)
    return cases


# Library examples (Chapter 9)


def library_cases(data: dict, catalog: dict, sections: dict[str, str]) -> list[TestCase]:
    cases: list[TestCase] = []
    for module in data["stdlib"]["modules"]:
        name = module["name"]
        section = sections.get(f"library-{name}")
        if not section:
            raise GenerationError(f"the PDF has no section for the {name} module")
        seen: dict[str, int] = {}
        entries = []
        if module.get("constants"):
            entries.append({
                "name": "constants",
                "example": module["constants_example"],
                "imports": module.get("constants_imports", []),
                "output": module.get("constants_output"),
            })
        entries.extend(module.get("functions") or [])
        for entry in entries:
            seen[entry["name"]] = seen.get(entry["name"], 0) + 1
            identifier = entry["name"] if seen[entry["name"]] == 1 else f"{entry['name']}-{seen[entry['name']]}"
            program = generators.example_program(module, entry)
            try:
                parse_source(program)
            except HurosSyntaxError as error:
                raise GenerationError(f"library {name}.{entry['name']}: example does not parse: {error}") from error
            case = TestCase(
                identifier=f"{name}/{identifier}",
                category="library",
                kind="run",
                milestone=7,
                title=f"{name}.{entry['name']}",
                origin=f"documentation/specification/source/data, module {name}, entry {entry['name']} #{seen[entry['name']]}",
                section=section,
                source="example.huros",
            )
            case.files[case.source] = program
            for key in ("output", "stderr"):
                value = entry.get(key)
                if value is not None and not value.endswith("\n"):
                    raise GenerationError(f"library {name}.{entry['name']}: {key} does not end with a line feed")
            if entry.get("output") is not None or entry.get("stderr") is not None:
                case.stdout = entry.get("output") or ""
                case.stderr = entry.get("stderr") or ""
                case.stderr_mode = "exact" if entry.get("stderr") else "empty"
            if entry.get("harness") == "freestanding":
                case.target = FREESTANDING_HARNESS_TARGET
            elif not entry.get("example"):
                case.kind = "check"
                case.target = GPU_TARGET if name == "gpu" else FREESTANDING_HARNESS_TARGET
            if not case.target:
                case.requires = requirements(parse_source(program), program, catalog, case.kind)
                if name == "gpu" and "embedfile(" in program:
                    case.requires.append("nvptx")
            if case.target or "nvptx" in case.requires:
                case.milestone = NON_HOST_MILESTONE
            cases.append(case)
    return cases


# Toolchain vectors (Chapter 8)


def content_hash_case(entry: dict) -> TestCase:
    manifest = '[package]\nname = "hello"\nversion = "1.0.0"\n'
    main = 'function main()\n    print("hello")\n'
    files = {"huros.toml": manifest.encode(), "source/main.huros": main.encode()}
    sizes = [len(content) for content in files.values()]
    if sizes != [43, 35]:
        raise GenerationError(f"the content-hash vector files are {sizes} bytes long, Section 8.11 says 43 and 35")
    computed = content_hash(files)
    if computed != entry["content-hash"]:
        raise GenerationError(f"the content hash of the vector is {computed}, Section 8.11 says {entry['content-hash']}")
    case = curated_base(entry)
    case.files = {f"package/{path}": content.decode() for path, content in files.items()}
    case.source = "package"
    case.extra["content-hash"] = computed
    case.extra["procedure"] = "content-hash"
    return case


def lockfile_case(blocks: list[Block]) -> TestCase:
    lock = [block for block in blocks if block.language == "lock"]
    if len(lock) != 1:
        raise GenerationError(f"expected one lockfile sample, found {len(lock)}")
    text = lock[0].code
    entries = tomllib.loads(text)["package"]
    keys = [(entry["source"], entry.get("directory") is not None, entry.get("directory", ""), entry["line"]) for entry in entries]
    if keys != sorted(keys, key=lambda key: (key[0].encode(), key[1], key[2].encode(), key[3].encode())):
        raise GenerationError("the lockfile sample of Section 8.12 is not in the canonical order")
    return TestCase(
        identifier="lockfile-canonical",
        category="toolchain",
        kind="toolchain",
        milestone=8,
        title="The canonical text of the lockfile of Section 8.12",
        origin=f"documentation/specification/source/chapters/{lock[0].chapter}:{lock[0].line}",
        section=lock[0].section,
        files={"huros.lock": text},
        source="huros.lock",
        extra={"procedure": "lockfile-canonical"},
    )


def manifest_case(entry: dict, blocks: list[Block]) -> TestCase:
    """The package whose manifest is the annotated one of Section 8.9, with the files of the entry that this manifest needs."""
    manifest = [block for block in blocks if block.language == "toml"]
    if len(manifest) != 1:
        raise GenerationError(f"expected one manifest sample, found {len(manifest)}")
    files = {"package/huros.toml": manifest[0].code, **entry["files"]}
    if len(files) != len(entry["files"]) + 1:
        raise GenerationError(f"curated case {entry['id']} gives the manifest that Section 8.9 gives")
    return curated_package_case({**entry, "files": files})


def report_checks_case(entry: dict, blocks: list[Block], cases: list[TestCase]) -> TestCase:
    forbid = next((case for case in cases if case.identifier == "example-forbid-1"), None)
    if forbid is None:
        raise GenerationError("the rejected sample of Section 5.12 that report-checks uses is missing")
    increases = forbid.files[forbid.source]
    first, rest = increases.split("\n", 1)
    if first != "pragma checks forbid bounds":
        raise GenerationError("the sample of example-forbid no longer starts with its pragma line")
    outputs = [
        following for index, block in enumerate(blocks) if block.language == "console" and "--report checks" in block.code
        for following in blocks[index + 1:index + 2] if following.language == "output"
    ]
    if len(outputs) != 1:
        raise GenerationError("expected one output block after the huros check --report checks command")
    parse = entry["parse"]
    parse_lines = parse.split("\n")
    if len(parse_lines) < 41 or parse_lines[40].find("count + width") != 19:
        raise GenerationError("parse.huros must have count + width at line 41, column 20")
    for name, text in (("increases.huros", rest), ("parse.huros", parse), ("library.huros", entry["library"])):
        try:
            parse_source(text)
        except HurosSyntaxError as error:
            raise GenerationError(f"report-checks: {name} does not parse: {error}") from error
    case = curated_base(entry)
    case.files = {
        "package/huros.toml": entry["manifest"].lstrip("\n"),
        "package/source/library.huros": entry["library"].lstrip("\n"),
        "package/source/increases.huros": rest,
        "package/source/parse.huros": parse.lstrip("\n"),
    }
    case.source = "package"
    case.stdout = outputs[0].code
    case.extra["procedure"] = "report-checks"
    return case


# Hand-written inputs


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


def parse_curated(identifier: str, program: str):
    try:
        return parse_source(program)
    except HurosSyntaxError as error:
        raise GenerationError(f"curated case {identifier} does not parse: {error}") from error


def curated_program_case(entry: dict, catalog: dict) -> TestCase:
    program = entry["program"].lstrip("\n")
    parser = parse_curated(entry["id"], program)
    case = curated_base(entry)
    case.source = entry["source"]
    case.files[case.source] = program
    case.requires = requirements(parser, program, catalog, case.kind)
    if "stdout" in entry:
        case.stdout = entry["stdout"]
        case.stderr = ""
        case.stderr_mode = "empty"
    if case.kind == "trap":
        case.code = entry["code"]
        case.stdout = ""
        case.stderr_mode = "pattern"
        # Without a report template, as for a trap inside a library function, only the code is pinned.
        case.stderr_pattern = f"^trap {case.code} "
        if "trap-report" in entry:
            try:
                case.stderr_pattern = trap_report_pattern(entry["trap-report"], case.source, case.code)
            except GenerationError as error:
                raise GenerationError(f"curated case {entry['id']}: {error}") from error
    return case


def checked_relative_path(identifier: str, relative: str) -> str:
    """A path of a case's file, which must stay inside the case's directory."""
    parts = Path(relative).parts
    if Path(relative).is_absolute() or not parts or ".." in parts:
        raise GenerationError(f"curated case {identifier} names the file {relative!r}, outside its directory")
    return relative


def curated_package_case(entry: dict) -> TestCase:
    """
    A toolchain case of packages whose files the entry gives, under the case's directory,
    checked by a procedure of decision 0008 on the package in the folder package.
    """
    case = curated_base(entry)
    case.source = "package"
    if "package/huros.toml" not in entry["files"]:
        raise GenerationError(f"curated case {entry['id']} has no manifest package/huros.toml")
    for relative, content in entry["files"].items():
        content = content.lstrip("\n")
        if relative.endswith(".huros"):
            parse_curated(entry["id"], content)
        case.files[checked_relative_path(entry["id"], relative)] = content
    case.extra["procedure"] = entry["procedure"]
    if "profile" in entry:
        case.extra["profile"] = entry["profile"]
    if "stdout" in entry:
        case.stdout = entry["stdout"]
    if entry["procedure"] == "fetch":
        fetch_expectations(entry, case)
    elif entry["procedure"] == "audit":
        audit_expectations(entry, case)
    return case


def fetch_releases(identifier: str, files: dict[str, str]) -> tuple[dict[str, set[str]], set[str]]:
    """
    The releases of a fetch case, which lie in repositories/NAME/RELEASE, and its packages,
    named NAME@RELEASE or NAME@RELEASE/DIRECTORY. Every manifest of a release states the
    release as its version.
    """
    releases: dict[str, set[str]] = {}
    packages: set[str] = set()
    for relative, content in files.items():
        parts = Path(relative).parts
        if parts[0] != "repositories":
            continue
        if len(parts) < 4 or not REPOSITORY_NAME.match(parts[1]) or not RELEASE_VERSION.match(parts[2]):
            raise GenerationError(f"fetch case {identifier}: {relative} is not a file of repositories/NAME/RELEASE")
        releases.setdefault(parts[1], set()).add(parts[2])
        if parts[-1] != "huros.toml":
            continue
        version = tomllib.loads(content)["package"]["version"]
        if version != parts[2]:
            raise GenerationError(f"fetch case {identifier}: {relative} states the version {version}")
        folder = "/".join(parts[3:-1])
        packages.add(f"{parts[1]}@{parts[2]}" + (f"/{folder}" if folder else ""))
    if not releases:
        raise GenerationError(f"fetch case {identifier} has no repositories")
    return releases, packages


def check_placeholders(identifier: str, where: str, text: str, kinds: set[str], releases: dict[str, set[str]], packages: set[str]) -> None:
    """Every placeholder of the text is well formed, of a kind allowed there, and names what the case holds."""
    matches = list(PLACEHOLDER.finditer(text))
    if sum(text.count(prefix) for prefix in PLACEHOLDER_PREFIXES) != len(matches):
        raise GenerationError(f"fetch case {identifier}: {where} holds a malformed placeholder")
    for match in matches:
        kind, name, release, folder = match.groups()
        valid = (
            kind in kinds
            and name in releases
            and (release is None) == (kind == "repository")
            and (release is None or release in releases[name])
            and (folder is None or kind == "content")
            and (kind != "content" or match.group(0)[len("{content:"):-1] in packages)
        )
        if not valid:
            raise GenerationError(f"fetch case {identifier}: {where} may not hold {match.group(0)}")


def unhashable_paths(entry: dict, files: dict[str, str]) -> dict[str, list[str]]:
    """The fields of a fetch case that list files whose commit no content hash covers, each file one of a release and no manifest."""
    fields = {name: entry[name] for name in UNHASHABLE_PATH_FIELDS if name in entry}
    for path in (path for paths in fields.values() for path in paths):
        if path not in files or not path.startswith("repositories/") or Path(path).name == "huros.toml":
            raise GenerationError(f"fetch case {entry['id']}: {path} is not a file of a release other than a manifest")
    return fields


def vendored_folders(entry: dict, lock: str, releases: dict[str, set[str]], packages: set[str]) -> dict[str, str]:
    """
    The vendor folders of a fetch case, each with the package whose files it holds: one for
    every package of the expected lockfile that has a content hash, since huros fetch --vendor
    copies every dependency but those in local directories (Section 8.11).
    """
    identifier = entry["id"]
    folders = entry["vendored"]
    for folder in folders:
        check_placeholders(identifier, "the name of a vendor folder", folder, {"shortcommit"}, releases, packages)
    hashed = [match.group(0)[len("{content:"):-1] for match in PLACEHOLDER.finditer(lock) if match.group(1) == "content"]
    if sorted(folders.values()) != sorted(hashed):
        raise GenerationError(f"fetch case {identifier}: its vendor folders are not those of the packages with a content hash in its lockfile")
    return folders


def fetch_expectations(entry: dict, case: TestCase) -> None:
    """
    Checks the repositories and placeholders of a fetch case and sets its outcome (decision
    0008). Placeholders stand only in manifests, where those of a release name repositories
    only, in the expected lockfile and in the names of vendor folders. The case gives either
    that lockfile, which huros fetch writes with exit status 0, or the code of its first error
    and its exit status.
    """
    identifier = entry["id"]
    releases, packages = fetch_releases(identifier, case.files)
    case.extra.update(unhashable_paths(entry, case.files))
    for relative, content in case.files.items():
        if Path(relative).name == "huros.toml":
            kinds = {"repository"} if relative.startswith("repositories/") else {"repository", "commit"}
            check_placeholders(identifier, relative, content, kinds, releases, packages)
        elif any(prefix in content for prefix in PLACEHOLDER_PREFIXES):
            raise GenerationError(f"fetch case {identifier}: {relative} holds a placeholder, which only manifests may hold")
    if "lock" in entry:
        if "code" in entry or entry.get("fetch-status", 0) != 0:
            raise GenerationError(f"fetch case {identifier} gives a lockfile, so huros fetch succeeds")
        lock = entry["lock"].lstrip("\n")
        check_placeholders(identifier, "its lockfile", lock, {"repository", "commit", "content"}, releases, packages)
        case.files["expected.lock"] = lock
        case.extra["fetch-status"] = 0
        if "vendored" in entry:
            case.extra["vendored"] = vendored_folders(entry, lock, releases, packages)
        if "unchecked" in entry:
            case.extra["unchecked-lines"] = fetched_unchecked_lines(entry, lock, case.files)
        return
    if "vendored" in entry or "unchecked" in entry:
        raise GenerationError(f"fetch case {identifier} has vendor folders or an unchecked report but no lockfile")
    if "code" not in entry or entry.get("fetch-status", 0) == 0:
        raise GenerationError(f"fetch case {identifier} needs a lockfile, or a code and an exit status other than 0")
    case.code = entry["code"]
    case.extra["fetch-status"] = entry["fetch-status"]


def plain_string_value(text: str) -> str:
    """
    The value of the text between the quotation marks of a string literal without
    interpolation that uses only the escapes of one character of Section 2.9.4.
    """
    value = []
    index = 0
    while index < len(text):
        character = text[index]
        if character in "{}":
            raise GenerationError(f"the string {text!r} has interpolation")
        if character != "\\":
            value.append(character)
            index += 1
            continue
        escape = text[index + 1:index + 2]
        if escape not in STRING_ESCAPES:
            raise GenerationError(f"the string {text!r} has an escape that is not one of one character")
        value.append(STRING_ESCAPES[escape])
        index += 2
    return "".join(value)


def report_field(value: str) -> str:
    r"""A field of the unchecked report: a backslash is written \\, a tab \t and a line feed \n (Section 8.5)."""
    return value.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n")


def unchecked_line(identifier: str, files: dict[str, str], folder: str, item: dict, package: str, version: str, content: str) -> str:
    """
    The line of the unchecked report for an unchecked block of the package in a folder of the
    case (Section 8.5), with the reason that its line of the source gives.
    """
    source = files.get(f"{folder}/{item['file']}", "").split("\n")
    match = UNCHECKED_REASON.match(source[item["line"] - 1]) if 0 < item["line"] <= len(source) else None
    if match is None:
        raise GenerationError(f"case {identifier}: line {item['line']} of {folder}/{item['file']} is not an unchecked block with its reason")
    reason = report_field(plain_string_value(match.group(1)))
    return "\t".join((package, version, item["file"], str(item["line"]), UNSPECIFIED_FIELD, content, reason))


def fetched_unchecked_lines(entry: dict, lock: str, files: dict[str, str]) -> list[str]:
    """
    The unchecked report of a fetch case, whose items belong to packages of the expected
    lockfile. The version of a package is its selected release, or its commit where a tag, a
    branch or a commit selects it.
    """
    locked = {table["content"]: table for table in tomllib.loads(lock)["package"] if "content" in table}
    lines = []
    for item in entry["unchecked"]:
        content = "{content:" + item["package"] + "}"
        if content not in locked:
            raise GenerationError(f"fetch case {entry['id']}: its lockfile has no package {item['package']}")
        table = locked[content]
        folder = "repositories/" + item["package"].replace("@", "/", 1)
        lines.append(unchecked_line(entry["id"], files, folder, item, table["name"], table.get("selected", table["commit"]), content))
    return lines


def audit_expectations(entry: dict, case: TestCase) -> None:
    """
    Checks the packages of an audit case and sets its expectations (decision 0008). The last
    table of the package's manifest is [dependencies.NAME], the path ../dependency, so the
    runner can append the audit value to it, and every file of change replaces a file of the
    dependency. Section 8.5 gives no version for a path dependency.
    """
    identifier = entry["id"]
    name = entry["dependency"]
    manifest = case.files["package/huros.toml"]
    tables = [line for line in manifest.split("\n") if line.startswith("[")]
    if tables[-1:] != [f"[dependencies.{name}]"] or tomllib.loads(manifest)["dependencies"][name] != {"path": "../dependency"}:
        raise GenerationError(f"audit case {identifier}: the manifest does not end with [dependencies.{name}], the path ../dependency")
    for relative in case.files:
        if relative.startswith("change/") and "dependency/" + relative.removeprefix("change/") not in case.files:
            raise GenerationError(f"audit case {identifier}: {relative} replaces no file of the dependency")
    case.extra["dependency"] = name
    case.extra["unchecked-lines"] = [
        unchecked_line(identifier, case.files, "dependency", item, name, UNSPECIFIED_FIELD, DEPENDENCY_CONTENT) for item in entry["unchecked"]
    ]
    # Erratum E32: H0807 ends the command with exit status 3.
    case.extra["audit-status"] = DEPENDENCY_FAILURE_STATUS


def harness_case(sections: dict[str, str]) -> TestCase:
    """The freestanding harness program of Section 9.5, which the PDF renders from generators.py."""
    program = generators.FREESTANDING_HARNESS
    parse_curated("freestanding-harness", program)
    section = sections.get("library-conventions")
    if not section:
        raise GenerationError("the PDF has no section for the conventions of the reference")
    case = TestCase(
        identifier="freestanding-harness",
        category="library",
        kind="check",
        milestone=NON_HOST_MILESTONE,
        title="The harness that runs freestanding examples on the reference board",
        origin="documentation/specification/tools/generators.py, FREESTANDING_HARNESS",
        section=section,
        source="harness.huros",
        target=FREESTANDING_HARNESS_TARGET,
    )
    case.files[case.source] = program
    return case


def apply_overrides(curated: dict, cases: list[TestCase]) -> None:
    """Expectations that the specification's blocks cannot carry, such as warnings, set by curated overrides."""
    by_directory = {case.directory(): case for case in cases}
    for entry in curated.get("override", []):
        case = by_directory.get(entry["case"])
        if case is None:
            raise GenerationError(f"an override names {entry['case']}, which no generated case has")
        if set(entry) != {"case", "compiler-warnings", "reason"}:
            raise GenerationError(f"the override of {entry['case']} must give exactly case, compiler-warnings and reason")
        case.compiler_warnings = list(entry["compiler-warnings"])


def counterexample_identifier(entry: dict) -> str:
    return f"c{entry['cycle']:02d}-f{entry['finding']:02d}{entry.get('part', '')}"


REVIEW_ROW = re.compile(r"^\| ([0-9]+) \| (.*) \|$")
# The cells of a finding after its number: severity, sections, problem and resolution.
FINDING_CELLS = 4
RULE_SECTION = re.compile(r"\b(?:Sections?|Appendix) ((?:[0-9]+|A)(?:\.[0-9]+)*)")
CYCLE_HEADING = re.compile(r"^## Cycle ([0-9]+)$")
LEXICAL_OR_SYNTAX = re.compile(r"^H0[01][0-9]{2}$")
CASE_DISPOSITIONS = {"program": "is rejected with ", "accepted": "is accepted", "run": "runs", "trap": "traps with "}
"""
The dispositions of the entries whose program is a case of its own, each with what the
coverage page says of the program, before its code.
"""
# The fields of an entry that only a run disposition may give; stdout-repeat is how many times the output repeats stdout.
RUN_FIELDS = ("stdout", "stdout-repeat", "stderr", "exit-status")
COVERAGE_INTRODUCTION = """\
# Dispositions of the specification's review log

Generated by `tests/generate.py` from `tests/curated.toml`. Each finding of
`documentation/specification/review-log.md` stands here in the log's own words, with its
resolution, followed by what the suite has for it: the tests of its programs, the generated
cases that cover it, or the reason no program shows it. The generator fails unless every
finding of the log has an entry.
"""


@dataclass(frozen=True)
class Finding:
    """A row of the findings tables of the review log."""

    severity: str
    sections: str
    problem: str
    resolution: str


def review_log_findings() -> dict[tuple[int, int], Finding]:
    """Every finding in the findings tables of the review log, by its cycle and number."""
    findings: dict[tuple[int, int], Finding] = {}
    cycle = None
    for line in REVIEW_LOG.read_text(encoding="utf-8").splitlines():
        heading = CYCLE_HEADING.match(line)
        if heading:
            cycle = int(heading.group(1))
        elif line.startswith("## "):
            cycle = None
        elif cycle is not None and (row := REVIEW_ROW.match(line)):
            number, cells = int(row.group(1)), row.group(2).split(" | ")
            if len(cells) != FINDING_CELLS:
                raise GenerationError(f"finding {number} of cycle {cycle} of the review log has {len(cells)} cells after its number")
            findings[(cycle, number)] = Finding(*cells)
    if not findings:
        raise GenerationError(f"{REVIEW_LOG} has no findings tables")
    return findings


def check_program(identifier: str, program: str, code: str = "") -> object | None:
    """
    Parses a counterexample program with the reference validator. A program rejected with a
    lexical or syntax code may be rejected by the validator, but only with that code.
    """
    try:
        return parse_source(program)
    except HurosSyntaxError as error:
        if LEXICAL_OR_SYNTAX.match(code) and error.code == code:
            return None
        raise GenerationError(f"counterexample {identifier} does not parse: {error}") from error


def counterexample_case(entry: dict, identifier: str, location: str, catalog: dict) -> TestCase:
    """The test case of a counterexample with a program: rejected, accepted, run or trapping."""
    disposition = entry["disposition"]
    program = entry["program"].lstrip("\n")
    parser = check_program(identifier, program, entry.get("code", ""))
    uses_library = parser is not None and bool(library_modules_used(parser, catalog))
    case = TestCase(
        identifier=f"review-log/{identifier}",
        category="safety",
        kind={"program": "reject-code", "accepted": "check", "run": "run", "trap": "trap"}[disposition],
        milestone=0,
        title=entry["summary"],
        origin=f"documentation/specification/review-log.md, {location}",
        target=entry.get("target", ""),
        compiler_warnings=list(entry.get("compiler-warnings", [])),
        extra={"rule": entry["rule"]},
    )
    cited = RULE_SECTION.search(entry["rule"])
    if not cited:
        raise GenerationError(f"counterexample {identifier} has a rule that cites no section")
    case.section = cited.group(1)
    if disposition == "program":
        case.code = entry["code"]
        case.command = entry.get("command", "check")
        case.milestone = reject_milestone(case.code, uses_library)
    else:
        case.milestone = program_milestone(case.kind, "safety", uses_library)
    if disposition != "run" and any(name in entry for name in RUN_FIELDS):
        raise GenerationError(f"counterexample {identifier}: only a run case gives {', '.join(RUN_FIELDS)}")
    if disposition == "run":
        case.stdout = entry["stdout"] * entry.get("stdout-repeat", 1)
        case.stderr = entry.get("stderr", "")
        case.stderr_mode = "exact" if case.stderr else "empty"
        if "exit-status" in entry:
            case.extra["exit-status"] = entry["exit-status"]
    elif disposition == "trap":
        # Without a report template, as for a trap inside a library function, only the code is pinned.
        case.stdout = None
        case.stderr_mode = "pattern"
        case.stderr_pattern = f"^trap {entry['code']} "
        case.code = entry["code"]
        if "trap-report" in entry:
            try:
                case.stderr_pattern = trap_report_pattern(entry["trap-report"], Path(entry["source"]).name, case.code)
            except GenerationError as error:
                raise GenerationError(f"counterexample {identifier}: {error}") from error
    case.requires = sorted(set(requirements(parser, program, catalog, case.kind)) | set(entry.get("requires", [])))
    if "manifest" in entry:
        case.files["package/huros.toml"] = entry["manifest"].lstrip("\n")
        case.files[f"package/{entry['source']}"] = program
        case.source = "package"
        case.extra["file"] = entry.get("file", Path(entry["source"]).name)
        case.milestone = max(case.milestone, 8)
    else:
        case.source = entry["source"]
        case.files[case.source] = program
    base = "package/" if "manifest" in entry else ""
    for relative, content in entry.get("files", {}).items():
        case.files[f"{base}{checked_relative_path(identifier, relative)}"] = content.lstrip("\n")
    if case.target:
        case.milestone = NON_HOST_MILESTONE
    case.milestone = max(case.milestone, entry.get("milestone", 0))
    return case


def check_counterexample_entries(entries: list[dict], findings: dict[tuple[int, int], Finding]) -> None:
    """Every entry has an identifier and a known disposition of its own, and every finding of the log has an entry."""
    seen: set[str] = set()
    for entry in entries:
        identifier = counterexample_identifier(entry)
        if identifier in seen:
            raise GenerationError(f"counterexample {identifier} is listed twice")
        seen.add(identifier)
        if (entry["cycle"], entry["finding"]) not in findings:
            raise GenerationError(f"counterexample {identifier} names a finding that the review log does not have")
        if entry["disposition"] not in (*CASE_DISPOSITIONS, "sample", "none"):
            raise GenerationError(f"counterexample {identifier} has an unknown disposition {entry['disposition']}")
    unaccounted = sorted(findings.keys() - {(entry["cycle"], entry["finding"]) for entry in entries})
    if unaccounted:
        listed = ", ".join(f"cycle {cycle} finding {finding}" for cycle, finding in unaccounted)
        raise GenerationError(f"review-log findings without a disposition in tests/curated.toml: {listed}")


def coverage_line(entry: dict, case: TestCase | None) -> str:
    """What the suite has for an entry: the case of its program, the cases that cover it, or the reason it has none."""
    if case is not None:
        return f"- `{case.directory()}` {CASE_DISPOSITIONS[entry['disposition']]}{entry.get('code', '')}: {entry['summary']}"
    if entry["disposition"] == "sample":
        return f"- Covered by {', '.join(f'`{covered}`' for covered in entry['covered_by'])}: {entry['summary']}"
    return f"- No program: {entry['summary']} {entry['reason']}"


def coverage_page(findings: dict[tuple[int, int], Finding], entries: list[dict], cases: dict[str, TestCase]) -> str:
    """The page that quotes every finding of the review log and lists what the suite has for it."""
    lines = [COVERAGE_INTRODUCTION]
    for (cycle, number), finding in sorted(findings.items()):
        lines += [
            f"## Cycle {cycle}, finding {number}", "",
            f"{finding.severity}, {finding.sections}. {finding.problem}", "",
            f"Resolution: {finding.resolution}", "",
        ]
        own = [entry for entry in entries if (entry["cycle"], entry["finding"]) == (cycle, number)]
        lines += [coverage_line(entry, cases.get(counterexample_identifier(entry))) for entry in own]
        lines.append("")
    return "\n".join(lines)


def counterexample_cases(curated: dict, catalog: dict, directories: set[str]) -> tuple[list[TestCase], str]:
    """The cases of the review log's counterexamples, and the page that shows what covers each finding."""
    findings = review_log_findings()
    entries = sorted(curated["counterexample"], key=lambda item: (item["cycle"], item["finding"], item.get("part", "")))
    check_counterexample_entries(entries, findings)
    cases = {}
    for entry in entries:
        if entry["disposition"] in CASE_DISPOSITIONS:
            identifier = counterexample_identifier(entry)
            location = f"cycle {entry['cycle']}, finding {entry['finding']}{entry.get('part', '')}"
            cases[identifier] = counterexample_case(entry, identifier, location, catalog)
    covering = directories | {case.directory() for case in cases.values()}
    for entry in entries:
        for covered in entry.get("covered_by", []):
            if covered not in covering:
                raise GenerationError(f"counterexample {counterexample_identifier(entry)} names {covered}, which no case has")
    return list(cases.values()), coverage_page(findings, entries, cases)


# Writing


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


def generate(root: Path) -> dict[str, int]:
    data = build.load_data()
    check_availability(data)
    catalog = generators.library_catalog(data)
    blocks, sections = chapter_blocks(data)
    cases = chapter_cases(blocks, catalog)
    cases.extend(library_cases(data, catalog, sections))
    cases.append(harness_case(sections))
    curated = tomllib.loads(CURATED.read_text(encoding="utf-8"))
    for entry in curated["case"]:
        if entry["id"] == "content-hash-vector":
            cases.append(content_hash_case(entry))
        elif entry["id"] == "report-checks":
            cases.append(report_checks_case(entry, blocks, cases))
        elif entry["id"] == "manifest-every-field":
            cases.append(manifest_case(entry, blocks))
        elif "procedure" in entry:
            cases.append(curated_package_case(entry))
        else:
            cases.append(curated_program_case(entry, catalog))
    cases.append(lockfile_case(blocks))
    directories = {case.directory() for case in cases}
    counterexamples, coverage = counterexample_cases(curated, catalog, directories)
    cases.extend(counterexamples)
    apply_overrides(curated, cases)
    hidden = hidden_prelude_names(data, blocks)
    for case in cases:
        check_declaration_warnings(case, hidden)
        write_case(case, root)
    (root / "safety" / "review-log").mkdir(parents=True, exist_ok=True)
    (root / "safety" / "review-log" / "coverage.md").write_text(coverage, encoding="utf-8", newline="\n")
    counts: dict[str, int] = {}
    for case in cases:
        counts[case.kind] = counts.get(case.kind, 0) + 1
    return counts


def tree_files(root: Path) -> set[Path]:
    return {path.relative_to(root) for category in GENERATED_CATEGORIES for path in (root / category).rglob("*") if path.is_file()}


def differences(expected_root: Path, actual_root: Path) -> list[str]:
    expected = tree_files(expected_root)
    actual = tree_files(actual_root)
    problems = [f"missing: tests/{path}" for path in sorted(expected - actual)]
    problems += [f"not generated: tests/{path}" for path in sorted(actual - expected)]
    problems += [
        f"differs: tests/{path}" for path in sorted(expected & actual)
        if not filecmp.cmp(expected_root / path, actual_root / path, shallow=False)
    ]
    return problems


def replace_category(fresh: Path, category: str) -> None:
    """Replaces a generated category of tests/ with its fresh generation; only a missing one is not an error."""
    target = TESTS / category
    try:
        shutil.rmtree(target)
    except FileNotFoundError:
        pass
    source = fresh / category
    if source.exists():
        shutil.copytree(source, target)
    else:
        target.mkdir()


def main() -> int:
    arguments = argparse.ArgumentParser(description=__doc__.split("\n\n")[0].strip())
    arguments.add_argument("--check", action="store_true", help="compare a fresh generation with tests/ instead of writing it")
    options = arguments.parse_args()
    with tempfile.TemporaryDirectory() as scratch:
        fresh = Path(scratch)
        try:
            counts = generate(fresh)
        except (GenerationError, build.BuildError) as error:
            print(f"generation failed: {error}", file=sys.stderr)
            return 1
        summary = ", ".join(f"{count} {kind}" for kind, count in sorted(counts.items()))
        if options.check:
            problems = differences(fresh, TESTS)
            for problem in problems:
                print(problem, file=sys.stderr)
            if problems:
                print(f"tests/ differs from a fresh generation in {len(problems)} files; run python3 tests/generate.py", file=sys.stderr)
                return 1
            print(f"tests/ matches a fresh generation ({summary})")
            return 0
        for category in GENERATED_CATEGORIES:
            try:
                replace_category(fresh, category)
            except OSError as error:
                print(f"cannot replace tests/{category}: {error}", file=sys.stderr)
                return 1
        print(f"wrote {sum(counts.values())} cases ({summary})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
