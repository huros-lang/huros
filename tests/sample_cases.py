"""
The cases of the chapters' code samples (decision 0008): what the blocks after a sample expect
of it, the file it stands in, and the target, the capabilities and the milestone it needs.
"""

from __future__ import annotations

import re

from capabilities import library_modules_used, requirements
from cases import FREESTANDING_TARGET, GenerationError, Milestone, TestCase, program_milestone, reject_milestone
from specification import SAMPLE_LANGUAGES, Block, HurosSyntaxError, highlight, parse_source, parse_statements

CHAPTER_CATEGORY = {
    "01": "semantics", "02": "lexical", "03": "syntax", "04": "types", "05": "safety",
    "06": "semantics", "07": "semantics", "08": "toolchain", "09": "library", "12": "syntax",
}
EXPECTATION_LANGUAGES = ("output", "stderr", "diagnostic")
"""The languages of the blocks that say what the sample before them prints, or how it is rejected."""
DIAGNOSTIC_HEAD = re.compile(r"^error (H[0-9]{4}) in (\S+\.huros) at line [0-9]+, column [0-9]+$")
TRAP_HEAD = re.compile(r"^trap (T[0-9]{4}) in (\S+\.huros) at line ")
UNNAMED_SOURCE = "sample.huros"


def parse_sample(language: str, code: str):
    """Parses a sample with the reference validator, as the PDF build does."""
    parse = parse_statements if language.endswith("fragment") else parse_source
    try:
        return parse(code)
    except HurosSyntaxError as error:
        raise GenerationError(f"a sample does not parse: {error}\n{code}") from error


def wrap_statements(code: str) -> str:
    """Huros statements become the body of main (Section 1.3)."""
    body = "\n".join("    " + line if line.strip() else line for line in code.rstrip("\n").split("\n"))
    return f"function main()\n{body}\n"


def sample_requirements(code: str) -> tuple[str, list[str]]:
    """The target a chapter sample needs, and the capabilities it needs beyond a hosted target."""
    if re.search(r"^pragma entry\b|^pragma callingconvention interrupt\b", code, re.MULTILINE):
        return FREESTANDING_TARGET, []
    if re.search(r"\btarget\.architecture == x64\b", code):
        return "", ["x64"]
    return "", []


def expectations(blocks: list[Block], index: int) -> dict[str, str]:
    """The texts of the blocks of EXPECTATION_LANGUAGES that directly follow a sample in its chapter, by their languages."""
    texts = {}
    for following in blocks[index + 1:]:
        if following.chapter != blocks[index].chapter or following.language not in EXPECTATION_LANGUAGES:
            break
        texts[following.language] = following.code
    return texts


def origin(block: Block) -> str:
    return f"documentation/specification/source/chapters/{block.chapter}:{block.line}"


def sample_case(block: Block, kind: str, milestone: int, source: str) -> TestCase:
    """The case of a sample in the file source, before what the sample expects."""
    is_statements = block.language.endswith("fragment")
    return TestCase(
        identifier=f"{block.heading}-{block.ordinal}",
        category=CHAPTER_CATEGORY[block.chapter[:2]],
        kind=kind,
        milestone=milestone,
        title=block.title,
        origin=origin(block),
        section=block.section,
        source=source,
        files={source: wrap_statements(block.code) if is_statements else block.code},
    )


def rejected_case(block: Block, diagnostic: str | None, uses_library: bool) -> TestCase:
    """The case of a rejected sample, whose Compiler diagnostic block names its code and its file."""
    if diagnostic is None:
        raise GenerationError(f"{origin(block)}: a rejected sample has no diagnostic")
    if not diagnostic.endswith("\n") or diagnostic.endswith("\n\n"):
        raise GenerationError(f"{origin(block)}: the diagnostic does not end its last line with one line feed")
    match = DIAGNOSTIC_HEAD.match(diagnostic.partition("\n")[0])
    if not match:
        raise GenerationError(f"{origin(block)}: the diagnostic does not start with the format of Section 8.13")
    code, source = match.groups()
    case = sample_case(block, "reject", reject_milestone(code, uses_library), source)
    case.code = code
    case.diagnostic = diagnostic
    return case


def accepted_case(block: Block, texts: dict[str, str], source: str, parser, catalog: dict) -> TestCase:
    """
    The case of an accepted sample. A program with an Output or a Standard error block runs or
    traps, and any other sample is only checked. A trap report names the sample's file itself.
    """
    if "diagnostic" in texts:
        raise GenerationError(f"{origin(block)}: an accepted sample has a diagnostic")
    output, error = texts.get("output"), texts.get("stderr")
    trap = TRAP_HEAD.match(error) if error is not None else None
    if not texts:
        kind = "check"
    elif block.language == "huros-fragment" or highlight.PROGRAM_ENTRY.search(block.code):
        kind = "trap" if trap else "run"
    else:
        raise GenerationError(f"{origin(block)}: a module fragment has an output block")
    uses_library = bool(library_modules_used(parser, catalog))
    category = CHAPTER_CATEGORY[block.chapter[:2]]
    case = sample_case(block, kind, program_milestone(kind, category, uses_library), trap.group(2) if trap else source)
    if kind != "check":
        case.stdout = output or ""
        case.stderr = error or ""
        # Erratum E22: a Standard error block shows a trap report without its backtrace.
        case.stderr_mode = ("prefix" if trap else "exact") if error is not None else "empty"
        case.code = trap.group(1) if trap else ""
    case.target, stated = sample_requirements(block.code)
    if case.target:
        case.milestone = Milestone.TARGETS
    else:
        case.requires = sorted({*stated, *requirements(parser, block.code, catalog, kind, case.code)})
    return case


def chapter_cases(blocks: list[Block], catalog: dict) -> list[TestCase]:
    """
    The case of every sample of the chapters. A sample that follows a rejected one, with no
    other block between them, is its correction and stands in the same file.
    """
    cases: list[TestCase] = []
    rejected_source = ""
    for index, block in enumerate(blocks):
        if block.language in EXPECTATION_LANGUAGES:
            continue
        if block.language not in SAMPLE_LANGUAGES:
            rejected_source = ""
            continue
        texts = expectations(blocks, index)
        parser = parse_sample(block.language, block.code)
        if block.language.startswith("huros-reject"):
            case = rejected_case(block, texts.get("diagnostic"), bool(library_modules_used(parser, catalog)))
            rejected_source = case.source
        else:
            case = accepted_case(block, texts, rejected_source or UNNAMED_SOURCE, parser, catalog)
            rejected_source = ""
        cases.append(case)
    return cases
