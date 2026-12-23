"""
Unit tests of the generator's part about the counterexamples of the specification's review
log, tests/counterexamples.py: the entries of its findings, the cases of their programs, and
the coverage page.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import sys
import textwrap
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cases  # noqa: E402
import counterexamples  # noqa: E402
import review_log  # noqa: E402


class CoverageTests(unittest.TestCase):
    """The entries of the findings, and the page that lists them."""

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
        refinements = [{"cycle": 1, "finding": 1, "text": "one is wider"}, {"cycle": 1, "finding": 1, "text": "two is narrower"}]
        page = counterexamples.coverage_page(findings, refinements, entries, {"c01-f01a": case})
        self.assertEqual(page.removeprefix(counterexamples.COVERAGE_INTRODUCTION), textwrap.dedent("""
            ## Cycle 1, finding 1

            Blocking, 2.1. One and two.

            Resolution: Both fixed.

            Refined after the table: one is wider.

            Refined after the table: two is narrower.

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
        counterexamples.check_counterexample_entries([first, second], findings)
        refused = {
            "is listed twice": [first, first, second],
            "names a finding that the review log does not have": [first, second, {**first, "finding": 3}],
            "has an unknown disposition": [first, {**second, "disposition": "skipped"}],
            "gives covered_by, which the disposition none does not read": [first, {**second, "covered_by": ["types/a"]}],
            "without a disposition in tests/curated.toml: cycle 1 finding 2": [first],
        }
        for reason, entries in refused.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(cases.GenerationError, reason):
                counterexamples.check_counterexample_entries(entries, findings)

    def test_identifiers_name_the_cycle_the_finding_and_the_part(self):
        self.assertEqual(counterexamples.counterexample_identifier({"cycle": 4, "finding": 12, "part": "b"}), "c04-f12b")
        self.assertEqual(counterexamples.counterexample_identifier({"cycle": 21, "finding": 1}), "c21-f01")


class CounterexampleTests(unittest.TestCase):
    """The cases of the programs that the entries of the review log's findings give."""

    FINDINGS = {(1, 1): review_log.Finding("Blocking", "6.3", "A finding.", "Fixed.")}
    PROGRAM = "function main()\n    pass\n"
    ENTRY = {"cycle": 1, "finding": 1, "summary": "A summary.", "rule": "Section 6.3: a rule.", "source": "main.huros", "program": "\n" + PROGRAM}

    def case(self, disposition: str, catalog: dict | None = None, **fields) -> cases.TestCase:
        entry = {**self.ENTRY, "disposition": disposition, **fields}
        counterexamples.check_counterexample_entries([entry], self.FINDINGS)
        return counterexamples.counterexample_case(entry, "c01-f01", "cycle 1, finding 1", catalog or {})

    def test_a_case_has_the_kind_of_its_disposition_and_the_words_of_its_entry(self):
        expected = {
            ("program", "reject-code", 4, "check", None, "any", ""): {"code": "H0301"},
            ("program", "reject-code", 6, "compile", None, "any", ""): {"code": "H0812", "command": "compile"},
            ("accepted", "check", 5, "", None, "any", ""): {"compiler-warnings": ["W0101 in main.huros at line 1, column 1"]},
            ("run", "run", 6, "", "line\n", "empty", ""): {"stdout": "line\n"},
            ("trap", "trap", 6, "", None, "pattern", "^trap T0007 "): {"code": "T0007"},
        }
        for (disposition, kind, milestone, command, stdout, mode, pattern), fields in expected.items():
            with self.subTest(fields=fields):
                case = self.case(disposition, **fields)
                self.assertEqual((case.kind, case.milestone, case.command, case.code), (kind, milestone, command, fields.get("code", "")))
                self.assertEqual((case.stdout, case.stderr_mode, case.stderr_pattern), (stdout, mode, pattern))
                self.assertEqual((case.directory(), case.title, case.section), ("safety/review-log/c01-f01", "A summary.", "6.3"))
                self.assertEqual(case.origin, "documentation/specification/review-log.md, cycle 1, finding 1")
                self.assertEqual((case.source, case.files), ("main.huros", {"main.huros": self.PROGRAM}))
                self.assertEqual((case.extra, case.compiler_warnings), ({"rule": "Section 6.3: a rule."}, fields.get("compiler-warnings", [])))

    def test_only_a_program_that_runs_has_an_output_and_an_exit_status(self):
        result = {"stdout": "line\n", "stdout-repeat": 3, "exit-status": 1, "stderr": "error: no input\n"}
        case = self.case("run", **result)
        self.assertEqual((case.stdout, case.extra["exit-status"]), ("line\nline\nline\n", 1))
        self.assertEqual((case.stderr_mode, case.stderr), ("exact", "error: no input\n"))
        for name, value in result.items():
            for disposition in ("program", "accepted", "trap"):
                reason = f"gives {name}, which the disposition {disposition} does not read"
                with self.subTest(field=name, disposition=disposition), self.assertRaisesRegex(cases.GenerationError, reason):
                    self.case(disposition, **{name: value})

    def test_only_a_program_that_runs_loads_kernels_and_it_belongs_to_the_last_milestone(self):
        loading = {"kernels": "kernels.huros", "files": {"kernels.huros": self.PROGRAM}}
        case = self.case("run", stdout="", **loading)
        self.assertEqual((case.source, case.kernels, case.milestone, case.target), ("main.huros", "kernels.huros", 10, ""))
        self.assertEqual(case.files, {"main.huros": self.PROGRAM, "kernels.huros": self.PROGRAM})
        self.assertEqual(self.case("run", stdout="").kernels, "")
        with self.assertRaisesRegex(cases.GenerationError, "gives kernels, which the disposition accepted does not read"):
            self.case("accepted", **loading)

    def test_a_stack_overflow_on_the_host_needs_a_system_that_reports_it(self):
        for expected, fields in ((["hosted", "stackreports"], {}), (["hosted", "wasi"], {"requires": ["wasi"]}), ([], {"target": "wasm32-wasip1"})):
            with self.subTest(fields=fields):
                self.assertEqual(self.case("trap", code="T0006", **fields).requires, expected)

    def test_a_stack_overflow_on_wasi_writes_no_report(self):
        report = {"trap-report": "trap T0006 in main.huros at line 1, column {column}, in function main"}
        for expected, fields in (
            (("empty", ""), {"code": "T0006", "requires": ["wasi"]}),
            (("pattern", "^trap T0006 "), {"code": "T0006"}),
            (("pattern", "^trap T0006 "), {"code": "T0006", "requires": ["posix"]}),
            (("pattern", "^trap T0005 "), {"code": "T0005", "requires": ["wasi"]}),
        ):
            with self.subTest(fields=fields):
                case = self.case("trap", **fields)
                self.assertEqual((case.stderr_mode, case.stderr_pattern), expected)
        self.assertEqual(self.case("trap", code="T0006", **report).stderr_mode, "pattern")
        with self.assertRaisesRegex(cases.GenerationError, "^counterexample c01-f01 gives a trap report, .* ends with T0006 writes none "):
            self.case("trap", code="T0006", requires=["wasi"], **report)

    def test_a_trap_report_names_the_code_and_the_file_of_its_entry(self):
        report = "trap T0007 in main.huros at line 2, column {column}, in function main"
        case = self.case("trap", code="T0007", **{"trap-report": report})
        self.assertRegex("trap T0007 in main.huros at line 2, column 5, in function main", case.stderr_pattern)
        with self.assertRaisesRegex(cases.GenerationError, "^counterexample c01-f01: the trap report .* does not name T0002 in main.huros$"):
            self.case("trap", code="T0002", **{"trap-report": report})

    def test_the_section_of_a_case_is_the_first_that_its_rule_cites(self):
        rules = {"Section 5.10.1: widening.": "5.10.1", "Sections 5.7 and 5.8.": "5.7", "Appendix A.3, rule 5.": "A.3", "Appendix A.": "A"}
        for rule, section in rules.items():
            with self.subTest(rule=rule):
                self.assertEqual(self.case("accepted", rule=rule).section, section)
        for rule in ("Rule R1.", "Subsection 5.7.", "Section R1."):
            with self.subTest(rule=rule), self.assertRaisesRegex(cases.GenerationError, "counterexample c01-f01 has a rule that cites no section"):
                self.case("accepted", rule=rule)

    def test_the_reference_validator_rejects_only_a_program_with_its_own_code(self):
        nameless = "function function\n"
        case = self.case("program", program=nameless, code="H0101")
        self.assertEqual((case.milestone, case.requires, case.files), (3, [], {"main.huros": nameless}))
        for disposition, fields in (("program", {"code": "H0201"}), ("program", {"code": "H0102"}), ("accepted", {}), ("run", {"stdout": ""})):
            with self.subTest(fields=fields), self.assertRaisesRegex(cases.GenerationError, "^counterexample c01-f01 does not parse: error H0101 "):
                self.case(disposition, program=nameless, **fields)
        files = {"files": {"shapes.huros": "\n" + nameless, "notes.txt": nameless}}
        self.assertEqual(self.case("program", code="H0101", **files).files["shapes.huros"], nameless)
        with self.assertRaisesRegex(cases.GenerationError, "^counterexample c01-f01, file shapes.huros, does not parse: error H0101 "):
            self.case("accepted", **files)

    def test_a_case_belongs_to_the_latest_milestone_that_it_needs(self):
        library = {"program": "import text\n\n" + self.PROGRAM}
        manifest = {"manifest": "[package]\n", "source": "source/main.huros"}
        milestones = {
            5: {"milestone": 4},
            7: {"milestone": 7},
            8: manifest,
            10: {**manifest, "target": "wasm32-wasip1"},
        }
        for milestone, fields in milestones.items():
            with self.subTest(fields=fields):
                self.assertEqual(self.case("accepted", **fields).milestone, milestone)
        self.assertEqual(self.case("accepted", {"text": {}}, **library).milestone, 7)
        self.assertEqual(self.case("program", {"text": {}}, code="H0301", **library).milestone, 5)

    def test_the_files_of_a_package_lie_in_its_folder(self):
        files = {"files": {"source/shapes.huros": "\nfunction area()\n    pass\n"}}
        case = self.case("program", code="H0301", manifest="\n[package]\n", **{**files, "source": "source/main.huros"})
        self.assertEqual((case.source, case.extra["file"]), ("package", "main.huros"))
        self.assertEqual(case.files, {
            "package/huros.toml": "[package]\n", "package/source/main.huros": self.PROGRAM,
            "package/source/shapes.huros": "function area()\n    pass\n",
        })
        self.assertEqual(self.case("program", code="H0301", manifest="[package]\n", file="shapes.huros").extra["file"], "shapes.huros")
        self.assertNotIn("file", self.case("accepted", manifest="[package]\n").extra)
        self.assertEqual(self.case("accepted", files={"data.txt": "\ntext"}).files, {"main.huros": self.PROGRAM, "data.txt": "text"})

    def test_a_program_for_a_target_needs_only_the_capabilities_that_its_entry_gives(self):
        program = "import atomics\n\nvariable atomics.atomic of integer64 total = atomics.atomic of integer64 (0)\n"
        for expected, fields in (
            (["atomics64"], {}), ([], {"target": "thumbv7em-none-eabihf"}), (["posix"], {"target": "thumbv7em-none-eabihf", "requires": ["posix"]}),
        ):
            with self.subTest(fields=fields):
                case = self.case("accepted", {"atomics": {}}, program=program, **fields)
                self.assertEqual((case.requires, case.target), (expected, fields.get("target", "")))

    def test_a_program_that_requires_wasi_does_not_need_what_wasi_lacks(self):
        program = 'import process\n\nfunction main()\n    ignore(process.spawn("ls", []))\n'
        for stated, expected in (([], ["hosted", "processes"]), (["posix"], ["hosted", "posix", "processes"]), (["wasi"], ["hosted", "wasi"])):
            with self.subTest(stated=stated):
                self.assertEqual(self.case("run", {"process": {}}, program=program, stdout="", requires=stated).requires, expected)

    def test_every_entry_with_a_program_has_a_case_and_every_covering_case_exists(self):
        findings = {**self.FINDINGS, (1, 2): review_log.Finding("Blocking", "6.4", "Another.", "Fixed.")}
        accepted = {**self.ENTRY, "disposition": "accepted"}
        covering = ["safety/review-log/c01-f01b", "types/a-1"]
        covered = {"cycle": 1, "finding": 2, "summary": "Another.", "disposition": "sample", "covered_by": covering}
        curated = {"refinement": [], "counterexample": [covered, {**accepted, "part": "b"}, {**accepted, "part": "a"}]}
        with (
            mock.patch.object(counterexamples, "review_log_findings", return_value=findings),
            mock.patch.object(counterexamples, "check_refinements") as check_refinements,
        ):
            found, page = counterexamples.counterexample_cases(curated, {}, {"types/a-1"})
            check_refinements.assert_called_once_with([], findings)
            self.assertEqual([case.identifier for case in found], ["review-log/c01-f01a", "review-log/c01-f01b"])
            self.assertTrue(found[0].origin.endswith("review-log.md, cycle 1, finding 1a"))
            lines = [line for line in page.splitlines() if line.startswith("- ")]
            self.assertEqual(lines, [
                "- `safety/review-log/c01-f01a` is accepted: A summary.", "- `safety/review-log/c01-f01b` is accepted: A summary.",
                "- Covered by `safety/review-log/c01-f01b`, `types/a-1`: Another.",
            ])
            with self.assertRaisesRegex(cases.GenerationError, "^counterexample c01-f02 names types/a-1, which no case has$"):
                counterexamples.counterexample_cases(curated, {}, set())
            with self.assertRaisesRegex(cases.GenerationError, "without a disposition in tests/curated.toml: cycle 1 finding 2$"):
                counterexamples.counterexample_cases({"refinement": [], "counterexample": [accepted]}, {}, set())


if __name__ == "__main__":
    unittest.main()
