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
from pathlib import Path

from capabilities import CAPABILITIES, check_availability, library_modules_used, requirements
from cases import (
    CURATED_BASE_FIELDS, NON_HOST_MILESTONE, GenerationError, TestCase, curated_base, program_milestone, refuse_unread_fields, reject_milestone,
    trap_report_pattern, write_case,
)
from command_cases import accepted_targets
from declaration_warnings import check_declaration_warnings, hidden_prelude_names
from review_log import counterexample_cases
from specification import (
    SAMPLE_LANGUAGES, Block, HurosSyntaxError, build, chapter_blocks, generators, highlight, parse_program, parse_source, parse_statements,
)
from toolchain_cases import content_hash_case, curated_package_case, lockfile_case, manifest_case, report_checks_case, targets_list_case

TESTS = Path(__file__).resolve().parent
CURATED = TESTS / "curated.toml"
GENERATED_CATEGORIES = ("lexical", "syntax", "types", "safety", "semantics", "library", "toolchain")
CHAPTER_CATEGORY = {
    "01": "semantics", "02": "lexical", "03": "syntax", "04": "types", "05": "safety",
    "06": "semantics", "07": "semantics", "08": "toolchain", "09": "library", "12": "syntax",
}
ATTACHED_LANGUAGES = ("output", "stderr", "diagnostic")
DIAGNOSTIC_HEAD = re.compile(r"^error (H[0-9]{4}) in (\S+\.huros) at line [0-9]+, column [0-9]+$")
TRAP_HEAD = re.compile(r"^trap (T[0-9]{4}) in (\S+\.huros) at line ")
FREESTANDING_HARNESS_TARGET = "thumbv7em-none-eabihf"
GPU_TARGET = "nvptx64-nvidia-cuda"
CURATED_PROGRAM_FIELDS = {"run": {"stdout"}, "trap": {"code", "trap-report"}}
"""The fields that the entry of a curated program may give for each kind, beside those of every entry, source and program."""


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
            parser = parse_program(f"library {name}.{entry['name']}: example", program)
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
                case.requires = requirements(parser, program, catalog, case.kind)
                if name == "gpu" and "embedfile(" in program:
                    case.requires.append("nvptx")
            if case.target or "nvptx" in case.requires:
                case.milestone = NON_HOST_MILESTONE
            cases.append(case)
    return cases


def curated_program_case(entry: dict, catalog: dict) -> TestCase:
    """A program that prints its stdout and nothing else, or that traps."""
    program = entry["program"].lstrip("\n")
    parser = parse_program(f"curated case {entry['id']}", program)
    case = curated_base(entry)
    if case.kind not in CURATED_PROGRAM_FIELDS:
        raise GenerationError(f"curated case {entry['id']} is of the kind {case.kind}, and a curated program runs or traps")
    fields = {*CURATED_BASE_FIELDS, "source", "program"} | CURATED_PROGRAM_FIELDS[case.kind]
    refuse_unread_fields(f"curated case {entry['id']}", entry, fields, f"a program of the kind {case.kind}")
    case.source = entry["source"]
    case.files[case.source] = program
    case.requires = requirements(parser, program, catalog, case.kind)
    if case.kind == "run":
        case.stdout = entry["stdout"]
        case.stderr_mode = "empty"
    else:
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


def harness_case(sections: dict[str, str]) -> TestCase:
    """The freestanding harness program of Section 9.5, which the PDF renders from generators.py."""
    program = generators.FREESTANDING_HARNESS
    parse_program("the freestanding harness", program)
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


def check_targets(cases: list[TestCase], targets: list[str]) -> None:
    """Every target that a case names is one of the matrix, since a case for any other would be skipped on every configuration."""
    for case in cases:
        if case.target and case.target not in targets:
            raise GenerationError(f"{case.directory()} names the target {case.target}, which Section 8.10 does not accept")


def check_requirements(cases: list[TestCase]) -> None:
    """Every capability that a case requires is a known one, since a case for any other would be skipped on every configuration."""
    for case in cases:
        unknown = sorted(set(case.requires) - CAPABILITIES)
        if unknown:
            raise GenerationError(f"{case.directory()} requires {', '.join(unknown)}, which decision 0008 does not define")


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
        elif entry["id"] == "targets-list":
            cases.append(targets_list_case(entry, data))
        elif "procedure" in entry:
            cases.append(curated_package_case(entry))
        else:
            cases.append(curated_program_case(entry, catalog))
    cases.append(lockfile_case(blocks))
    directories = {case.directory() for case in cases}
    counterexamples, coverage = counterexample_cases(curated, catalog, directories)
    cases.extend(counterexamples)
    apply_overrides(curated, cases)
    check_targets(cases, accepted_targets(data))
    check_requirements(cases)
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
