"""
Unit tests of the generator of the conformance suite, tests/generate.py and its modules.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import hashlib
import re
import sys
import tempfile
import textwrap
import tomllib
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import capabilities  # noqa: E402
import cases  # noqa: E402
import command_cases  # noqa: E402
import declaration_warnings  # noqa: E402
import dependency_cases  # noqa: E402
import generate  # noqa: E402
import review_log  # noqa: E402
import specification  # noqa: E402
import toolchain_cases  # noqa: E402

NEGATION_REPORT = "trap T0002 in negation.huros at line 2, column {column}, in function flip"


class TrapReportPatternTests(unittest.TestCase):
    def test_the_pattern_matches_the_report_that_the_template_describes(self):
        pattern = cases.trap_report_pattern(NEGATION_REPORT, "negation.huros", "T0002")
        self.assertRegex("trap T0002 in negation.huros at line 2, column 12, in function flip", pattern)

    def test_the_dot_of_the_file_name_is_literal(self):
        pattern = cases.trap_report_pattern(NEGATION_REPORT, "negation.huros", "T0002")
        self.assertNotRegex("trap T0002 in negationXhuros at line 2, column 12, in function flip", pattern)
        self.assertNotRegex("trap T0002 in negation\\.huros at line 2, column 12, in function flip", pattern)

    def test_the_fixed_parts_are_pinned(self):
        pattern = cases.trap_report_pattern(NEGATION_REPORT, "negation.huros", "T0002")
        self.assertNotRegex("trap T0002 in negation.huros at line 3, column 12, in function flip", pattern)
        self.assertNotRegex("trap T0002 in negation.huros at line 2, column 12, in function main", pattern)
        self.assertNotRegex("trap T0002 in negation.huros at line 2, column 12, in function flip extra", pattern)

    def test_every_field_stands_for_its_kind_of_value(self):
        template = "trap T0006 in stack.huros at line {line}, column {column}, in function {function}"
        pattern = cases.trap_report_pattern(template, "stack.huros", "T0006")
        self.assertRegex("trap T0006 in stack.huros at line 2, column 11, in function depth", pattern)
        self.assertNotRegex("trap T0006 in stack.huros at line two, column 11, in function depth", pattern)

    def test_a_report_with_another_code_or_file_is_refused(self):
        with self.assertRaises(cases.GenerationError):
            cases.trap_report_pattern(NEGATION_REPORT, "negation.huros", "T0003")
        with self.assertRaises(cases.GenerationError):
            cases.trap_report_pattern(NEGATION_REPORT, "other.huros", "T0002")
        with self.assertRaises(cases.GenerationError):
            cases.trap_report_pattern("error H0201 in negation.huros", "negation.huros", "T0002")

    def test_every_curated_template_gives_a_pattern_that_matches_its_report(self):
        curated = tomllib.loads(generate.CURATED.read_text(encoding="utf-8"))
        entries = [entry for entry in curated["case"] + curated["counterexample"] if "trap-report" in entry]
        self.assertGreaterEqual(len(entries), 12)
        sample = {"{line}": "7", "{column}": "3", "{function}": "main"}
        for entry in entries:
            report = entry["trap-report"]
            pattern = cases.trap_report_pattern(report, Path(entry["source"]).name, entry["code"])
            line = re.sub(r"\{line\}|\{column\}|\{function\}", lambda field: sample[field.group(0)], report)
            with self.subTest(report=report):
                self.assertRegex(line, pattern)


class TomlWritingTests(unittest.TestCase):
    def test_strings_round_trip_through_a_toml_parser(self):
        for value in ["plain", 'quote " and backslash \\', "line\nfeed\ttab", "control \x01 and \x7f", "\u00e9\uFFFD"]:
            with self.subTest(value=value):
                self.assertEqual(tomllib.loads(f"key = {cases.toml_string(value)}")["key"], value)

    def test_tables_lists_and_numbers_of_a_case_round_trip(self):
        extra = {
            "vendored": {"alpha-{shortcommit:alpha@1.0.0}": "alpha@1.0.0"},
            "command-statuses": {"new": 2, 'run -- "a"': 0},
            "symbolic-links": ["a/b", 'c "d"'],
            "dwarf-version": 5,
            "procedure": "fetch",
        }
        case = cases.TestCase(
            identifier="example", category="toolchain", kind="toolchain", milestone=8, title="A title", origin="here", source="package", extra=extra,
        )
        fields = tomllib.loads(cases.test_toml(case))
        self.assertEqual({name: fields[name] for name in extra}, extra)
        self.assertEqual((fields["source"], fields["requires"]), ("package", []))

    def test_a_case_round_trips_through_its_test_toml(self):
        case = cases.TestCase(
            identifier="example", category="safety", kind="trap", milestone=6, title="A title", origin="here",
            section="6.13", source="example.huros", code="T0007", requires=["hosted"],
            stderr_mode="pattern", stderr_pattern="^trap T0007 ", extra={"rule": "Section 6.13"},
        )
        fields = tomllib.loads(cases.test_toml(case))
        self.assertEqual(fields["kind"], "trap")
        self.assertEqual(fields["code"], "T0007")
        self.assertEqual(fields["requires"], ["hosted"])
        self.assertEqual(fields["stdout"], "any")
        self.assertEqual(fields["stderr-pattern"], "^trap T0007 ")
        self.assertEqual(fields["rule"], "Section 6.13")


class ReviewLogTests(unittest.TestCase):
    LOG = textwrap.dedent("""\
        # Review log

        ## Cycle 1

        | # | Severity | Section | Finding | Resolution |
        |---|---|---|---|---|
        | 1 | Blocking | 2.1 | One. | Fixed. |
        | 2 | Non-blocking | 2.2 | Two. | Fixed. |

        ## Summary

        | 9 | Blocking | 9.9 | Not a finding of a cycle. | None. |

        ## Cycle 2

        | 1 | Blocking | 3.1 | Three. | Fixed. |
        """)

    def test_the_findings_of_every_cycle_table_are_read(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "review-log.md"
            log.write_text(self.LOG, encoding="utf-8")
            with mock.patch.object(review_log, "REVIEW_LOG", log):
                findings = review_log.review_log_findings()
        self.assertEqual(list(findings), [(1, 1), (1, 2), (2, 1)])
        self.assertEqual(findings[(1, 2)], review_log.Finding("Non-blocking", "2.2", "Two.", "Fixed."))

    def test_a_log_without_findings_or_with_a_row_of_other_cells_is_refused(self):
        for text in ("# Review log\n", "## Cycle 1\n\n| 1 | Blocking | 2.1 | One. | Two. | Fixed. |\n"):
            with self.subTest(text=text), tempfile.TemporaryDirectory() as folder:
                log = Path(folder) / "review-log.md"
                log.write_text(text, encoding="utf-8")
                with mock.patch.object(review_log, "REVIEW_LOG", log), self.assertRaises(cases.GenerationError):
                    review_log.review_log_findings()

    def test_the_coverage_page_quotes_every_finding_and_lists_its_entries(self):
        findings = {
            (1, 1): review_log.Finding("Blocking", "2.1", "One and two.", "Both fixed."),
            (1, 2): review_log.Finding("Non-blocking", "2.2", "Three.", "Fixed."),
        }
        entries = [
            {"cycle": 1, "finding": 1, "part": "a", "summary": "One.", "disposition": "program", "code": "H0301"},
            {"cycle": 1, "finding": 1, "part": "b", "summary": "Two.", "disposition": "none", "reason": "No program shows it."},
            {"cycle": 1, "finding": 2, "summary": "Three.", "disposition": "sample", "covered_by": ["types/a", "types/b"]},
        ]
        case = cases.TestCase(identifier="review-log/c01-f01a", category="safety", kind="reject-code", milestone=4, title="One.", origin="here")
        page = review_log.coverage_page(findings, entries, {"c01-f01a": case})
        self.assertEqual(page.removeprefix(review_log.COVERAGE_INTRODUCTION), textwrap.dedent("""
            ## Cycle 1, finding 1

            Blocking, 2.1. One and two.

            Resolution: Both fixed.

            - `safety/review-log/c01-f01a` is rejected with H0301: One.
            - No program: Two. No program shows it.

            ## Cycle 1, finding 2

            Non-blocking, 2.2. Three.

            Resolution: Fixed.

            - Covered by `types/a`, `types/b`: Three.
            """))

    def test_entries_have_distinct_identifiers_known_dispositions_and_cover_every_finding(self):
        findings = {(1, 1): review_log.Finding("Blocking", "2.1", "One.", "Fixed."), (1, 2): review_log.Finding("Blocking", "2.2", "Two.", "Fixed.")}
        first, second = ({"cycle": 1, "finding": finding, "disposition": "none"} for finding in (1, 2))
        review_log.check_counterexample_entries([first, second], findings)
        refused = {
            "is listed twice": [first, first, second],
            "names a finding that the review log does not have": [first, second, {**first, "finding": 3}],
            "has an unknown disposition": [first, {**second, "disposition": "skipped"}],
            "gives covered_by, which the disposition none does not read": [first, {**second, "covered_by": ["types/a"]}],
            "without a disposition in tests/curated.toml: cycle 1 finding 2": [first],
        }
        for reason, entries in refused.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(cases.GenerationError, reason):
                review_log.check_counterexample_entries(entries, findings)

    def test_identifiers_name_the_cycle_the_finding_and_the_part(self):
        self.assertEqual(review_log.counterexample_identifier({"cycle": 4, "finding": 12, "part": "b"}), "c04-f12b")
        self.assertEqual(review_log.counterexample_identifier({"cycle": 21, "finding": 1}), "c21-f01")


class RequirementTests(unittest.TestCase):
    def parse(self, program: str):
        return specification.parse_source(program)

    def test_a_program_that_runs_needs_a_hosted_target(self):
        program = 'function main()\n    print("hello")\n'
        self.assertEqual(capabilities.requirements(self.parse(program), program, {}, "run"), ["hosted"])
        self.assertEqual(capabilities.requirements(self.parse(program), program, {}, "check"), [])

    def test_a_program_without_a_parse_needs_only_what_its_kind_needs(self):
        self.assertEqual(capabilities.requirements(None, "", {}, "trap"), ["hosted"])

    def test_functions_are_found_through_their_module_an_alias_or_a_direct_import(self):
        qualified = "import process\n\nfunction main()\n    print(\"{process.identifier()}\")\n"
        aliased = "import process as system\n\nfunction main()\n    print(\"{system.identifier()}\")\n"
        direct = "from filesystem import setmode\n\nfunction main()\n    pass\n"
        self.assertEqual(capabilities.functions_used(self.parse(qualified), qualified), {("process", "identifier")})
        self.assertEqual(capabilities.functions_used(self.parse(aliased), aliased), {("process", "identifier")})
        self.assertEqual(capabilities.functions_used(self.parse(direct), direct), {("filesystem", "setmode")})

    def test_the_specification_still_has_the_availability_lines_that_requirements_rest_on(self):
        capabilities.check_availability(specification.build.load_data())

    def test_a_changed_availability_line_is_refused(self):
        data = {"stdlib": {"modules": [{"name": name, "availability": ""} for name in capabilities.MODULE_REQUIREMENTS]}}
        with self.assertRaises(cases.GenerationError):
            capabilities.check_availability(data)


class DeclarationWarningTests(unittest.TestCase):
    """The warnings that errata E19 and E23 require, which the generator checks for every accepted program."""

    @classmethod
    def setUpClass(cls):
        data = specification.build.load_data()
        blocks, _ = specification.chapter_blocks(data)
        cls.hidden = declaration_warnings.hidden_prelude_names(data, blocks)

    def case(self, program: str, warnings: list[str]) -> cases.TestCase:
        return cases.TestCase(
            identifier="case", category="safety", kind="check", milestone=5, title="", origin="",
            source="sample.huros", files={"sample.huros": program}, compiler_warnings=warnings,
        )

    def test_a_module_level_declaration_of_a_builtin_name_needs_w0205(self):
        program = "function replace(edit T place, take T value) where T is type\n    place = move value\n"
        with self.assertRaises(cases.GenerationError):
            declaration_warnings.check_declaration_warnings(self.case(program, []), self.hidden)
        declaration_warnings.check_declaration_warnings(self.case(program, ["W0205 in sample.huros at line 1, column 10"]), self.hidden)

    def test_every_kind_of_module_level_declaration_is_found(self):
        program = (
            "export structure order\n    integer rank\n\n"
            "constant array of (unsignedinteger8, 2) trap = [1, 2]\n\n"
            "constant (less, greater) = (1, 2)\n\n"
            "function Match()\n    pass\n"
        )
        expected = [
            "W0205 in sample.huros at line 1, column 18",
            "W0205 in sample.huros at line 4, column 41",
            "W0205 in sample.huros at line 6, column 11",
            "W0205 in sample.huros at line 6, column 17",
            "W0101 in sample.huros at line 8, column 10",
        ]
        self.assertEqual(declaration_warnings.declaration_warnings(program, "sample.huros", self.hidden)[0], expected)

    def test_a_name_declared_in_a_body_needs_a_warning_at_one_of_its_places(self):
        program = "function main()\n    constant int1 = 1\n    print(\"{int1}\")\n"
        with self.assertRaises(cases.GenerationError):
            declaration_warnings.check_declaration_warnings(self.case(program, []), self.hidden)
        with self.assertRaises(cases.GenerationError):
            declaration_warnings.check_declaration_warnings(self.case(program, ["W0102 in sample.huros at line 2, column 5"]), self.hidden)
        declaration_warnings.check_declaration_warnings(self.case(program, ["W0102 in sample.huros at line 2, column 14"]), self.hidden)

    def test_warnings_are_listed_in_the_order_of_their_positions(self):
        program = "function trap()\n    pass\n\nfunction assert()\n    pass\n"
        ordered = ["W0205 in sample.huros at line 1, column 10", "W0205 in sample.huros at line 4, column 10"]
        declaration_warnings.check_declaration_warnings(self.case(program, ordered), self.hidden)
        with self.assertRaises(cases.GenerationError):
            declaration_warnings.check_declaration_warnings(self.case(program, ordered[::-1]), self.hidden)


class CuratedInputTests(unittest.TestCase):
    def test_paths_must_stay_inside_the_case(self):
        self.assertEqual(cases.checked_relative_path("case", "package/source/main.huros"), "package/source/main.huros")
        for path in ("../outside.huros", "/absolute.huros", "", "package/../../outside"):
            with self.subTest(path=path), self.assertRaises(cases.GenerationError):
                cases.checked_relative_path("case", path)

    def test_overrides_set_warnings_and_nothing_else(self):
        case = cases.TestCase(identifier="sample-1", category="library", kind="check", milestone=5, title="", origin="")
        override = {"case": "library/sample-1", "reason": "an erratum", "compiler-warnings": ["W0205 in a.huros at line 1, column 1"]}
        generate.apply_overrides({"override": [override]}, [case])
        self.assertEqual(case.compiler_warnings, ["W0205 in a.huros at line 1, column 1"])
        with self.assertRaises(cases.GenerationError):
            generate.apply_overrides({"override": [{**override, "case": "library/missing"}]}, [case])
        with self.assertRaises(cases.GenerationError):
            generate.apply_overrides({"override": [{**override, "stdout": "x"}]}, [case])

    def test_a_curated_program_runs_or_traps_and_gives_only_the_fields_of_its_kind(self):
        entry = {
            "id": "example", "category": "semantics", "milestone": 6, "title": "A title", "origin": "here", "section": "6.13",
            "source": "main.huros", "program": "function main()\n    pass\n",
        }
        ran = generate.curated_program_case({**entry, "kind": "run", "stdout": "line\n"}, {})
        self.assertEqual((ran.stdout, ran.stderr_mode, ran.requires), ("line\n", "empty", ["hosted"]))
        trapped = generate.curated_program_case({**entry, "kind": "trap", "code": "T0007"}, {})
        self.assertEqual((trapped.stdout, trapped.stderr_mode, trapped.stderr_pattern), ("", "pattern", "^trap T0007 "))
        refused = {
            "gives trap-report, which a program of the kind run does not read": {"kind": "run", "stdout": "", "trap-report": "trap"},
            "gives stdout, which a program of the kind trap does not read": {"kind": "trap", "code": "T0007", "stdout": ""},
            "gives target, which a program of the kind run does not read": {"kind": "run", "stdout": "", "target": "wasm32-wasip1"},
            "is of the kind check, and a curated program runs or traps": {"kind": "check"},
        }
        for reason, fields in refused.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(cases.GenerationError, reason):
                generate.curated_program_case({**entry, **fields}, {})


class RefusedEntryTests(unittest.TestCase):
    """The curated entries that the generator refuses, since the runner could not check what they state."""

    LOCK = 'content = "{content:alpha@1.0.0}"\ncontent = "{content:beta@2.0.0}"\n'
    RELEASES = {"alpha": {"1.0.0"}, "beta": {"2.0.0"}}
    PACKAGES = {"alpha@1.0.0", "beta@2.0.0"}

    def vendored(self, folders: dict[str, str]) -> dict[str, str]:
        return dependency_cases.vendored_folders({"id": "case", "vendored": folders}, self.LOCK, self.RELEASES, self.PACKAGES)

    def test_vendor_folders_are_those_of_the_packages_with_a_content_hash(self):
        folders = {"alpha-1.0.0": "alpha@1.0.0", "beta-{shortcommit:beta@2.0.0}": "beta@2.0.0"}
        self.assertEqual(self.vendored(folders), folders)
        refused = (
            {"alpha-1.0.0": "alpha@1.0.0"},
            {**folders, "gamma-1.0.0": "gamma@1.0.0"},
            {"alpha-1.0.0": "alpha@1.0.0", "beta-{shortcommit:beta@3.0.0}": "beta@2.0.0"},
            {"alpha-1.0.0": "alpha@1.0.0", "beta-{commit:beta@2.0.0}": "beta@2.0.0"},
        )
        for folders in refused:
            with self.subTest(folders=folders), self.assertRaises(cases.GenerationError):
                self.vendored(folders)

    def test_an_item_of_an_unchecked_report_is_an_unchecked_block_of_a_locked_package(self):
        files = {"repositories/alpha/1.0.0/source/library.huros": 'function first()\n    unchecked "a\\ttab"\n        pass\n'}
        lock = textwrap.dedent("""
            [[package]]
            name = "alpha"
            commit = "{commit:alpha@1.0.0}"
            content = "{content:alpha@1.0.0}"
            """)
        item = {"package": "alpha@1.0.0", "file": "source/library.huros", "line": 2}
        expected = "alpha\t{commit:alpha@1.0.0}\tsource/library.huros\t2\t{any}\t{content:alpha@1.0.0}\ta\\ttab"
        self.assertEqual(dependency_cases.fetched_unchecked_lines({"id": "case", "unchecked": [item]}, lock, files), [expected])
        selected = lock.replace('commit = "', 'selected = "1.0.0"\ncommit = "')
        self.assertIn("alpha\t1.0.0\t", dependency_cases.fetched_unchecked_lines({"id": "case", "unchecked": [item]}, selected, files)[0])
        for change in ({"package": "beta@1.0.0"}, {"file": "source/main.huros"}, {"line": 1}, {"line": 0}, {"line": 9}):
            with self.subTest(change=change), self.assertRaises(cases.GenerationError):
                dependency_cases.fetched_unchecked_lines({"id": "case", "unchecked": [{**item, **change}]}, lock, files)

    def test_a_file_that_a_commit_holds_in_a_way_of_its_own_is_one_of_a_release_and_no_manifest(self):
        files = {"package/notes": "", "repositories/alpha/1.0.0/notes": "", "repositories/alpha/1.0.0/huros.toml": ""}
        entry = {"id": "case", "symbolic-links": ["repositories/alpha/1.0.0/notes"]}
        self.assertEqual(dependency_cases.special_files(entry, files), {"symbolic-links": ["repositories/alpha/1.0.0/notes"]})
        for field in dependency_cases.SPECIAL_FILE_FIELDS:
            for path in ("package/notes", "repositories/alpha/1.0.0/missing", "repositories/alpha/1.0.0/huros.toml"):
                with self.subTest(field=field, path=path), self.assertRaises(cases.GenerationError):
                    dependency_cases.special_files({"id": "case", field: [path]}, files)

    def test_only_a_program_that_runs_has_an_output_and_an_exit_status(self):
        findings = {(1, 1): review_log.Finding("Blocking", "6.3", "A finding.", "Fixed.")}
        entry = {
            "cycle": 1, "finding": 1, "summary": "A summary.", "rule": "Section 6.3: a rule.", "source": "main.huros",
            "program": "function main()\n    pass\n",
        }
        result = {"stdout": "line\n", "stdout-repeat": 3, "exit-status": 1, "stderr": "error: no input\n"}
        ran = {**entry, **result, "disposition": "run"}
        review_log.check_counterexample_entries([ran], findings)
        case = review_log.counterexample_case(ran, "c01-f01", "here", {})
        self.assertEqual((case.stdout, case.extra["exit-status"], case.stderr_mode, case.stderr), ("line\nline\nline\n", 1, "exact", "error: no input\n"))
        for name, value in result.items():
            for disposition in ("program", "accepted", "trap"):
                reason = f"gives {name}, which the disposition {disposition} does not read"
                with self.subTest(field=name, disposition=disposition), self.assertRaisesRegex(cases.GenerationError, reason):
                    review_log.check_counterexample_entries([{**entry, name: value, "disposition": disposition}], findings)

    def test_a_program_for_a_target_needs_only_the_capabilities_that_its_entry_gives(self):
        entry = {
            "cycle": 1, "finding": 1, "summary": "A summary.", "rule": "Section 9.11: a rule.", "source": "main.huros", "disposition": "accepted",
            "program": "import atomics\n\nvariable atomics.atomic of integer64 total = atomics.atomic of integer64 (0)\n",
        }
        catalog = {"atomics": {}}
        self.assertEqual(review_log.counterexample_case(entry, "c01-f01", "here", catalog).requires, ["atomics64"])
        board = {**entry, "target": "thumbv7em-none-eabihf"}
        self.assertEqual(review_log.counterexample_case(board, "c01-f01", "here", catalog).requires, [])
        self.assertEqual(review_log.counterexample_case({**board, "requires": ["posix"]}, "c01-f01", "here", catalog).requires, ["posix"])

    def test_a_program_that_requires_wasi_does_not_need_what_wasi_lacks(self):
        entry = {
            "cycle": 1, "finding": 1, "summary": "A summary.", "rule": "Section 9.26: a rule.", "source": "main.huros", "disposition": "run",
            "program": 'import process\n\nfunction main()\n    ignore(process.spawn("ls", []))\n', "stdout": "",
        }
        for stated, expected in (([], ["hosted", "processes"]), (["posix"], ["hosted", "posix", "processes"]), (["wasi"], ["hosted", "wasi"])):
            with self.subTest(stated=stated):
                case = review_log.counterexample_case({**entry, "requires": stated}, "c01-f01", "here", {"process": {}})
                self.assertEqual(case.requires, expected)

    def test_every_case_requires_known_capabilities(self):
        fields = {"identifier": "example", "category": "toolchain", "kind": "toolchain", "milestone": 10, "title": "A title", "origin": "here"}
        generate.check_requirements([cases.TestCase(**fields), cases.TestCase(**fields, requires=["hosted", "wasi"])])
        with self.assertRaisesRegex(cases.GenerationError, "toolchain/example requires wasip1, which decision 0008 does not define"):
            generate.check_requirements([cases.TestCase(**fields, requires=["hosted", "wasip1"])])

    def test_the_known_capabilities_are_those_of_decision_0008_and_include_those_of_every_configuration(self):
        decision = (generate.TESTS.parent / "documentation" / "decisions" / "0008-conformance-suite.md").read_text(encoding="utf-8")
        rows = decision.split("| Capability | Meaning |\n", 1)[1].split("\n\n", 1)[0].splitlines()[1:]
        self.assertEqual({name for row in rows for name in re.findall(r"`([^`]+)`", row.split(" | ")[0])}, capabilities.CAPABILITIES)
        for path in sorted((generate.TESTS / "targets").glob("*.toml")):
            with self.subTest(configuration=path.name):
                self.assertLessEqual(set(tomllib.loads(path.read_text(encoding="utf-8"))["capabilities"]), capabilities.CAPABILITIES)

    def test_every_case_names_a_target_of_the_matrix_or_none(self):
        targets = command_cases.accepted_targets(specification.build.load_data())
        fields = {"identifier": "example", "category": "toolchain", "kind": "toolchain", "milestone": 10, "title": "A title", "origin": "here"}
        generate.check_targets([cases.TestCase(**fields), cases.TestCase(**fields, target="wasm32-unknown-unknown")], targets)
        with self.assertRaisesRegex(cases.GenerationError, "names the target wasm32-unknown, which Section 8.10 does not accept"):
            generate.check_targets([cases.TestCase(**fields, target="wasm32-unknown")], targets)

    def test_the_manifest_of_section_8_9_is_not_given_by_its_case(self):
        block = specification.Block(
            language="toml", code="[package]\n", chapter="08-toolchain.md", line=1, section="8.9", heading="", title="", ordinal=1,
        )
        entry = {
            "id": "manifest-every-field", "category": "toolchain", "kind": "toolchain", "milestone": 8, "title": "A title",
            "origin": "here", "section": "8.9", "procedure": "manifest-reads", "files": {"package/huros.toml": "[package]\n"},
        }
        with self.assertRaisesRegex(cases.GenerationError, "gives the manifest that Section 8.9 gives"):
            toolchain_cases.manifest_case(entry, [block])
        case = toolchain_cases.manifest_case({**entry, "files": {"package/source/main.huros": "function main()\n    pass\n"}}, [block])
        self.assertEqual(case.files["package/huros.toml"], "[package]\n")


class ToolchainEntryTests(unittest.TestCase):
    """What the generator takes from the entry of a toolchain case, and what it refuses."""

    ENTRY = {
        "id": "example", "category": "toolchain", "kind": "toolchain", "milestone": 8, "title": "A title", "origin": "here", "section": "8.1",
        "files": {"package/huros.toml": "[package]\n"},
    }

    def case(self, **fields) -> cases.TestCase:
        return toolchain_cases.curated_package_case({**self.ENTRY, **fields})

    def assert_refused(self, reason: str, **fields) -> None:
        with self.subTest(reason=reason, fields=fields), self.assertRaisesRegex(cases.GenerationError, reason):
            self.case(**fields)

    def test_a_field_that_no_procedure_reads_is_refused(self):
        self.assertEqual(self.case(procedure="package-run", profile="small", stdout="line\n").extra, {"procedure": "package-run", "profile": "small"})
        self.assert_refused("names the procedure test-passes, which decision 0008 does not have", procedure="test-passes")
        self.assert_refused("gives profile, stdout, which the procedure command-statuses does not read",
                            procedure="command-statuses", **{"command-statuses": {"test": 0}}, profile="small", stdout="line\n")
        self.assert_refused("gives fetch_status, which the procedure fetch does not read", procedure="fetch", fetch_status=3)

    def test_a_vector_of_the_specification_refuses_what_it_does_not_read_or_gives_itself(self):
        curated = tomllib.loads(generate.CURATED.read_text(encoding="utf-8"))
        entries = {entry["id"]: entry for entry in curated["case"]}
        with self.assertRaisesRegex(cases.GenerationError, "gives profile, which the vector of Section 8.11 does not read"):
            toolchain_cases.content_hash_case({**entries["content-hash-vector"], "profile": "small"})
        with self.assertRaisesRegex(cases.GenerationError, "gives stdout, which the report of Section 8.5 does not read"):
            toolchain_cases.report_checks_case({**entries["report-checks"], "stdout": ""}, [], [])
        data = specification.build.load_data()
        self.assertEqual(len(toolchain_cases.targets_list_case(entries["targets-list"], data).extra["hosted-targets"]), 92)
        with self.assertRaisesRegex(cases.GenerationError, "gives the target identifiers that Section 8.10 gives"):
            toolchain_cases.targets_list_case({**entries["targets-list"], "targets": ["wasm32-wasip1"]}, data)

    def test_a_command_line_has_words_and_an_exit_status_of_section_8_8(self):
        statuses = {"new": 2, "run -- --port 8080": 0}
        self.assertEqual(self.case(procedure="command-statuses", **{"command-statuses": statuses}).extra["command-statuses"], statuses)
        self.assert_refused("gives no command line", procedure="command-statuses", **{"command-statuses": {}})
        for line, status in (("", 0), (" new", 2), ("new  greeter", 0), ("new ", 2), ("new\tgreeter", 0), ("new", 5), ("new", -6)):
            self.assert_refused("is not a command line and a status of Section 8.8", procedure="command-statuses", **{"command-statuses": {line: status}})

    def test_an_output_is_a_file_of_its_target_and_profile_with_one_property(self):
        fields = {"procedure": "compile-output", "target": "aarch64-unknown-none", "output": "compiled/aarch64-unknown-none/debug/example.elf"}
        case = self.case(**fields, **{"output-pattern": "\\x7fELF"})
        self.assertEqual((case.target, case.extra["output"], case.extra["output-pattern"]), (fields["target"], fields["output"], "\\x7fELF"))
        release = {**fields, "profile": "release", "output": "compiled/aarch64-unknown-none/release/example.elf"}
        self.assertEqual(self.case(**release, **{"dwarf-version": 5}).extra["dwarf-version"], 5)
        changes = (
            {"profile": "release"}, {"target": "x86_64-unknown-none"}, {"target": "", "output": "compiled//debug/example.elf"},
            {"output": "compiled/aarch64-unknown-none/example.elf"}, {"output": "example.elf"},
        )
        for change in changes:
            self.assert_refused("is not a file below the folder of the case's target and profile", **{**fields, **change, "dwarf-version": 5})
        self.assert_refused("outside its directory", **{**fields, "output": "compiled/aarch64-unknown-none/debug/../../../../secret", "dwarf-version": 5})
        for properties in ({}, {"dwarf-version": 5, "archive-symbols": ["entry"]}):
            self.assert_refused("does not give one of output-pattern, archive-symbols, dwarf-version", **fields, **properties)

    def test_a_line_of_an_unchecked_report_has_the_fields_of_section_8_5(self):
        line = "board\t{any}\tboards/board.ld\t{any}\t{any}\t{content}\t{any}"
        self.assertEqual(self.case(procedure="unchecked-report", **{"unchecked-lines": [line]}).extra["unchecked-lines"], [line])
        for wrong in (line.removesuffix("\t{any}"), line + "\t", ""):
            self.assert_refused("has not the 7 fields of Section 8.5", procedure="unchecked-report", **{"unchecked-lines": [line, wrong]})

    def test_every_target_of_the_matrix_is_hosted_or_freestanding(self):
        """The freestanding targets are those that Section 8.10 lists, and the rule refuses an identifier that fits both kinds or neither."""
        targets = command_cases.accepted_targets(specification.build.load_data())
        self.assertEqual((len(targets), len(set(targets))), (118, 118))
        listed = re.compile(r"-none(?:-|$)|-uefi$|-cuda$|^(?:wasm32|wasm64)-unknown-unknown$")
        freestanding = [target for target in targets if not command_cases.is_hosted(target)]
        self.assertEqual(freestanding, [target for target in targets if listed.search(target)])
        for target in ("x86_64", "x86_64-unknown", "riscv64gc-unknown-plan9", "x86_64-linux-none"):
            with self.subTest(target=target), self.assertRaises(cases.GenerationError):
                command_cases.is_hosted(target)

    def test_the_symbols_of_a_library_begin_with_the_hash_of_its_package_identity(self):
        """Errata E11 and E13, for a root package of version 1: its source, its directory and its compatibility line."""
        digits = hashlib.sha256(b"path+.\n\n1\n").hexdigest()[:16]
        module, name = "greeter.library", "greet"
        expected = f"_H16{digits}{len(module)}{module}{len(name)}{name}"
        curated = tomllib.loads(generate.CURATED.read_text(encoding="utf-8"))
        libraries = [entry for entry in curated["case"] if "archive-symbols" in entry]
        self.assertEqual({entry["id"] for entry in libraries}, {"compile-library", "compile-library-windows"})
        for entry in libraries:
            with self.subTest(case=entry["id"]):
                self.assertEqual(entry["archive-symbols"], [expected, "greeter_version"])

    def test_every_command_line_of_chapter_8_is_a_case_or_needs_what_a_package_alone_lacks(self):
        data = specification.build.load_data()
        blocks, _ = specification.chapter_blocks(data)
        shown = [
            line.removeprefix("huros ") for block in blocks if block.language == "console" and block.chapter.startswith("08-")
            for line in block.code.splitlines()
        ]
        lacking = {
            "compile --target aarch64-unknown-linux-musl --profile release", "check --target aarch64-unknown-none --report unchecked --report layout",
            "compile --target thumbv7em-none-eabihf --profile small --emit executable --emit assembly",
            "test --target thumbv7em-none-eabihf --profile small", "fetch --update textformat", "languageserver",
        }
        curated = tomllib.loads(generate.CURATED.read_text(encoding="utf-8"))
        (examples,) = (entry["command-statuses"] for entry in curated["case"] if entry["id"] == "command-examples")
        self.assertEqual(sorted(shown), sorted([*examples, *lacking]))
        self.assertEqual(set(examples.values()), {0})


if __name__ == "__main__":
    unittest.main()
