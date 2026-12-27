#!/usr/bin/env python3
"""
Generates the conformance suite of Section 10.1 from the specification's sources.

Usage:
    python3 tests/generate.py           rewrite every generated test case
    python3 tests/generate.py --check   exit with status 1 if the committed cases differ
                                        from a fresh generation

The cases come from six places (decision 0008):

- the code samples of the chapters, found with the fence pattern of tools/build.py after
  tools/build.py has expanded the generated sections, so that section numbers match the PDF;
- the library examples of Chapter 9, built into programs by tools/generators.py exactly as
  the PDF build validates them, with the requirements of their availability lines;
- the freestanding harness of Section 9.5, from tools/generators.py;
- the toolchain test vectors of Sections 8.5, 8.9, 8.10, 8.11 and 8.12;
- tests/curated.toml: the walking skeleton, the trap tests, the packages of the toolchain
  cases, overrides of generated cases, and a disposition for every finding of the
  specification's review log, whose programs the log describes only in prose; the
  generator reads the findings tables of the log and fails unless each has one;
- tests/rules.toml: the rules of the specification and its errata that name a code, and those
  without one that a case shows, each with these cases, and the programs of the rules that
  no other case shows; the generator fails unless every code that they name stands in one.

The generator owns the directories lexical, syntax, types, safety, semantics, library and
toolchain of tests/, and rewrites them completely. tests/targets and the files directly in
tests/ are written by hand.
"""

from __future__ import annotations

import argparse
import filecmp
import shutil
import sys
import tempfile
import tomllib
from collections import Counter
from pathlib import Path

from capabilities import CAPABILITIES, check_availability, requirements
from cases import CURATED_BASE_FIELDS, GenerationError, TestCase, curated_base, expected_trap_pattern, refuse_unread_fields, write_case
from command_cases import accepted_targets
from counterexamples import counterexample_cases
from declaration_warnings import check_declaration_warnings, hidden_prelude_names
from library_cases import harness_case, library_cases
from result_regions import check_result_region
from rules import check_rules, rule_places, rule_program_case
from sample_cases import chapter_cases
from specification import Block, build, chapter_blocks, generators, parse_program
from toolchain_cases import content_hash_case, curated_package_case, lockfile_case, manifest_case, report_checks_case, targets_list_case

TESTS = Path(__file__).resolve().parent
CURATED = TESTS / "curated.toml"
RULES = TESTS / "rules.toml"
GENERATED_CATEGORIES = ("lexical", "syntax", "types", "safety", "semantics", "library", "toolchain")
COVERAGE_PAGE = "safety/review-log/coverage.md"
MISSING_FILE_CODE = "H0316"
"""The code that a program gets which embeds a file that its package does not have (Section 9.2)."""
CURATED_PROGRAM_FIELDS = {"run": {"stdout"}, "trap": {"code", "trap-report"}}
"""The fields that the entry of a curated program may give for each kind, beside those of every entry, source and program."""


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
    case.requires = requirements(parser, program, catalog, case.kind, entry.get("code", ""))
    if case.kind == "run":
        case.stdout = entry["stdout"]
        case.stderr_mode = "empty"
    else:
        case.code = entry["code"]
        case.stdout = ""
        case.stderr_mode = "pattern"
        case.stderr_pattern = expected_trap_pattern(f"curated case {entry['id']}", entry)
    return case


def curated_case(entry: dict, data: dict, blocks: list[Block], catalog: dict, samples: list[TestCase]) -> TestCase:
    """The case of a [[case]] entry: a vector of the specification, a package that a procedure checks, or a program."""
    if entry["id"] == "content-hash-vector":
        return content_hash_case(entry)
    if entry["id"] == "report-checks":
        return report_checks_case(entry, blocks, samples)
    if entry["id"] == "manifest-every-field":
        return manifest_case(entry, blocks)
    if entry["id"] == "targets-list":
        return targets_list_case(entry, data)
    if "procedure" in entry:
        return curated_package_case(entry)
    return curated_program_case(entry, catalog)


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


def check_case(case: TestCase, targets: list[str], hidden: frozenset[str]) -> None:
    """
    Refuses a case that every configuration would skip, since its target is none of the matrix
    or it requires a capability that none has, one whose programs embed a file that it does
    not have or create a string without a result region, and one without its declaration
    warnings.
    """
    if case.target and case.target not in targets:
        raise GenerationError(f"{case.directory()} names the target {case.target}, which Section 8.10 does not accept")
    unknown = sorted(set(case.requires) - CAPABILITIES)
    if unknown:
        raise GenerationError(f"{case.directory()} requires {', '.join(unknown)}, which decision 0008 does not define")
    missing = case.missing_embedded_files()
    if missing and case.code != MISSING_FILE_CODE:
        raise GenerationError(f"{case.directory()} embeds {', '.join(missing)}, which it neither holds nor builds")
    check_result_region(case)
    check_declaration_warnings(case, hidden)


def generate(root: Path) -> dict[str, int]:
    """Writes the suite below the root, and counts its cases by their kinds."""
    data = build.load_data()
    check_availability(data)
    catalog = generators.library_catalog(data)
    blocks, sections = chapter_blocks(data)
    curated, rules = (tomllib.loads(path.read_text(encoding="utf-8")) for path in (CURATED, RULES))
    samples = chapter_cases(blocks, catalog)
    cases = [*samples, *library_cases(data, catalog, sections), harness_case(sections), lockfile_case(blocks)]
    cases += [curated_case(entry, data, blocks, catalog, samples) for entry in curated["case"]]
    counterexamples, coverage = counterexample_cases(curated, catalog, {case.directory() for case in cases})
    cases += counterexamples
    cases += [rule_program_case(entry, catalog) for entry in rules["program"]]
    apply_overrides(curated, cases)
    check_rules(rules["rule"], rules["program"], rule_places(data, sections), cases)
    targets, hidden = accepted_targets(data), hidden_prelude_names(data, blocks)
    for case in cases:
        check_case(case, targets, hidden)
        write_case(case, root)
    (root / COVERAGE_PAGE).write_text(coverage, encoding="utf-8", newline="\n")
    return Counter(case.kind for case in cases)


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
