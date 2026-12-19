#!/usr/bin/env python3
"""
Generates the conformance suite of Section 10.1 from the specification's sources.

Usage:
    python3 tests/generate.py           rewrite every generated test case
    python3 tests/generate.py --check   exit with status 1 if the committed cases differ
                                        from a fresh generation

The cases come from four places (decision 0008):

- the code samples of the chapters, found with the fence pattern of tools/build.py after
  tools/build.py has expanded the generated sections, so that section numbers match the PDF;
- the library examples of Chapter 9, built into programs by tools/generators.py exactly as
  the PDF build validates them;
- the toolchain test vectors of Sections 8.5, 8.9, 8.11 and 8.12;
- tests/curated.toml: the walking skeleton, the trap tests, and a disposition for every
  finding of the specification's review log, whose programs the log describes only in prose;
  the generator reads the findings tables of the log and fails unless each has one.

The generator owns the directories lexical, syntax, types, safety, semantics, library and
toolchain of tests/, and rewrites them completely. tests/targets and the files directly in
tests/ are written by hand.
"""

from __future__ import annotations

import argparse
import filecmp
import hashlib
import re
import shutil
import struct
import sys
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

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
from hurosparse import HurosSyntaxError, parse_source, parse_statements  # noqa: E402

GENERATED_CATEGORIES = ("lexical", "syntax", "types", "safety", "semantics", "library", "toolchain")
CHAPTER_CATEGORY = {
    "01": "semantics", "02": "lexical", "03": "syntax", "04": "types", "05": "safety",
    "06": "semantics", "07": "semantics", "08": "toolchain", "09": "library", "12": "syntax",
}
SAMPLE_LANGUAGES = ("huros", "huros-fragment", "huros-reject", "huros-reject-fragment")
ATTACHED_LANGUAGES = ("output", "stderr", "diagnostic")
HEADING = re.compile(r"^(#{1,4}) (.+?) \{#([a-z0-9-]+)((?: \.[a-z-]+)*)\}[ \t]*$")
DIAGNOSTIC_HEAD = re.compile(r"^error (H[0-9]{4}) in (\S+\.huros) at line [0-9]+, column [0-9]+$")
TRAP_HEAD = re.compile(r"^trap T[0-9]{4} in (\S+\.huros) at line ")
FREESTANDING_HARNESS_TARGET = "thumbv7em-none-eabihf"
GPU_TARGET = "nvptx64-nvidia-cuda"
NON_HOST_MILESTONE = 10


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
    extra: dict[str, str] = field(default_factory=dict)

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


def reject_milestone(code: str, uses_library: bool) -> int:
    """
        The milestone whose phase reports a code (decision 0008): lexical codes in 2,
        syntax codes in 3, name and type codes in 4, flow codes in 5, manifest codes in 8.
        A program that needs the declarations of the standard library is never earlier than 5.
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
            case.source = trap.group(1) if trap else (previous_file or "sample.huros")
        else:
            if output or error:
                raise GenerationError(f"{origin}: a module fragment has an output block")
            case.kind = "check"
            case.source = previous_file or "sample.huros"
        case.milestone = program_milestone(case.kind, category, uses_library)
        if case.target:
            case.milestone = NON_HOST_MILESTONE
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
            if name == "gpu" and not case.target:
                case.requires = ["gpu-host"]
                if "embedfile(" in program:
                    case.requires.append("nvptx")
            if case.target or "nvptx" in case.requires:
                case.milestone = NON_HOST_MILESTONE
            cases.append(case)
    return cases


# Toolchain vectors (Chapter 8)


def content_hash(files: dict[str, bytes]) -> str:
    """The content hash of Section 8.11."""
    digest = hashlib.sha256()
    for path in sorted(files, key=lambda name: name.encode("utf-8")):
        content = files[path]
        digest.update(path.encode("utf-8") + b"\x00" + struct.pack("<Q", len(content)) + content)
    return "sha256:" + digest.hexdigest()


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


def manifest_case(blocks: list[Block]) -> TestCase:
    manifest = [block for block in blocks if block.language == "toml"]
    if len(manifest) != 1:
        raise GenerationError(f"expected one manifest sample, found {len(manifest)}")
    return TestCase(
        identifier="manifest-every-field",
        category="toolchain",
        kind="toolchain",
        milestone=8,
        title="The annotated manifest of Section 8.9, which sets every field",
        origin=f"documentation/specification/source/chapters/{manifest[0].chapter}:{manifest[0].line}",
        section=manifest[0].section,
        files={"huros.toml": manifest[0].code},
        source="huros.toml",
        extra={"procedure": "manifest-reads"},
    )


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


def curated_program_case(entry: dict) -> TestCase:
    program = entry["program"].lstrip("\n")
    try:
        parse_source(program)
    except HurosSyntaxError as error:
        raise GenerationError(f"curated case {entry['id']} does not parse: {error}") from error
    case = curated_base(entry)
    case.source = entry["source"]
    case.files[case.source] = program
    if "stdout" in entry:
        case.stdout = entry["stdout"]
        case.stderr = ""
        case.stderr_mode = "empty"
    if "stderr-pattern" in entry:
        case.stdout = ""
        case.stderr_mode = "pattern"
        case.stderr_pattern = entry["stderr-pattern"]
        re.compile(case.stderr_pattern)
    return case


def counterexample_identifier(entry: dict) -> str:
    return f"c{entry['cycle']:02d}-f{entry['finding']:02d}{entry.get('part', '')}"


REVIEW_ROW = re.compile(r"^\| ([0-9]+) \| ")
RULE_SECTION = re.compile(r"\b(?:Sections?|Appendix) ((?:[0-9]+|A)(?:\.[0-9]+)*)")
CYCLE_HEADING = re.compile(r"^## Cycle ([0-9]+)$")
LEXICAL_OR_SYNTAX = re.compile(r"^H0[01][0-9]{2}$")


def review_log_findings() -> set[tuple[int, int]]:
    """The cycle and number of every finding in the findings tables of the review log."""
    findings: set[tuple[int, int]] = set()
    cycle = None
    for line in REVIEW_LOG.read_text(encoding="utf-8").splitlines():
        heading = CYCLE_HEADING.match(line)
        if heading:
            cycle = int(heading.group(1))
        elif line.startswith("## "):
            cycle = None
        elif cycle is not None and (row := REVIEW_ROW.match(line)):
            findings.add((cycle, int(row.group(1))))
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
        requires=list(entry.get("requires", [])),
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
    if disposition == "run":
        case.stdout = entry["stdout"]
        case.stderr = ""
        case.stderr_mode = "empty"
    elif disposition == "trap":
        case.stdout = None
        case.stderr_mode = "pattern"
        case.stderr_pattern = f"^trap {entry['code']} "
        case.code = entry["code"]
    if "manifest" in entry:
        case.files["package/huros.toml"] = entry["manifest"].lstrip("\n")
        case.files[f"package/{entry['source']}"] = program
        case.source = "package"
        case.extra["file"] = Path(entry["source"]).name
        case.milestone = max(case.milestone, 8)
    else:
        case.source = entry["source"]
        case.files[case.source] = program
    if case.target:
        case.milestone = NON_HOST_MILESTONE
    return case


def counterexample_cases(curated: dict, catalog: dict, directories: set[str]) -> tuple[list[TestCase], str]:
    cases: list[TestCase] = []
    rows = []
    seen: set[str] = set()
    findings = review_log_findings()
    entries = sorted(curated["counterexample"], key=lambda item: (item["cycle"], item["finding"], item.get("part", "")))
    for entry in entries:
        identifier = counterexample_identifier(entry)
        if identifier in seen:
            raise GenerationError(f"counterexample {identifier} is listed twice")
        seen.add(identifier)
        if (entry["cycle"], entry["finding"]) not in findings:
            raise GenerationError(f"counterexample {identifier} names a finding that the review log does not have")
        disposition = entry["disposition"]
        location = f"cycle {entry['cycle']}, finding {entry['finding']}{entry.get('part', '')}"
        if disposition == "sample":
            for covered in entry["covered_by"]:
                if covered not in directories and not covered.startswith("safety/review-log/"):
                    raise GenerationError(f"counterexample {identifier} names {covered}, which no generated case has")
            rows.append((location, entry["summary"], "covered", ", ".join(f"`{covered}`" for covered in entry["covered_by"])))
            continue
        if disposition == "none":
            rows.append((location, entry["summary"], "no program", entry["reason"]))
            continue
        if disposition not in ("program", "accepted", "run", "trap"):
            raise GenerationError(f"counterexample {identifier} has an unknown disposition {disposition}")
        case = counterexample_case(entry, identifier, location, catalog)
        cases.append(case)
        outcome = {"program": f"rejected, {entry.get('code', '')}", "accepted": "accepted", "run": "runs",
                   "trap": f"traps, {entry.get('code', '')}"}[disposition]
        rows.append((location, entry["summary"], outcome, f"`{case.directory()}`"))
    review_cases = {case.directory() for case in cases}
    for entry in entries:
        for covered in entry.get("covered_by", []):
            if covered.startswith("safety/review-log/") and covered not in review_cases:
                raise GenerationError(f"counterexample {counterexample_identifier(entry)} names {covered}, which no case has")
    unaccounted = sorted(findings - {(entry["cycle"], entry["finding"]) for entry in entries})
    if unaccounted:
        listed = ", ".join(f"cycle {cycle} finding {finding}" for cycle, finding in unaccounted)
        raise GenerationError(f"review-log findings without a disposition in tests/curated.toml: {listed}")
    lines = [
        "# Dispositions of the specification's review log",
        "",
        "Generated by `tests/generate.py` from `tests/curated.toml`. Each row is a finding of",
        "`documentation/specification/review-log.md`, with the test that shows its program, the",
        "generated cases that cover it, or the reason no program shows it. The generator fails",
        "unless every finding of the log has a row.",
        "",
        "| Finding | Summary | Disposition | Test, coverage or reason |",
        "|---|---|---|---|",
    ]
    lines.extend(f"| {location} | {summary} | {disposition} | {test} |" for location, summary, disposition, test in rows)
    return cases, "\n".join(lines) + "\n"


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
    catalog = generators.library_catalog(data)
    blocks, sections = chapter_blocks(data)
    cases = chapter_cases(blocks, catalog)
    cases.extend(library_cases(data, catalog, sections))
    curated = tomllib.loads(CURATED.read_text(encoding="utf-8"))
    for entry in curated["case"]:
        if entry["id"] == "content-hash-vector":
            cases.append(content_hash_case(entry))
        elif entry["id"] == "report-checks":
            cases.append(report_checks_case(entry, blocks, cases))
        else:
            cases.append(curated_program_case(entry))
    cases.append(lockfile_case(blocks))
    cases.append(manifest_case(blocks))
    directories = {case.directory() for case in cases}
    counterexamples, coverage = counterexample_cases(curated, catalog, directories)
    cases.extend(counterexamples)
    for case in cases:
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
            shutil.rmtree(TESTS / category, ignore_errors=True)
            source = fresh / category
            if source.exists():
                shutil.copytree(source, TESTS / category)
            else:
                (TESTS / category).mkdir()
        print(f"wrote {sum(counts.values())} cases ({summary})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
