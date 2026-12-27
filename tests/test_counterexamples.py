"""
Unit tests of the generator's part about the counterexamples of the specification's review
log, tests/counterexamples.py: the entries of its findings, what the cases of their programs
take from them, and the coverage page.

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

    def test_a_case_has_the_words_of_its_entry(self):
        case = counterexamples.counterexample_case({**self.ENTRY, "disposition": "accepted"}, "c01-f01", "cycle 1, finding 1", {})
        self.assertEqual((case.directory(), case.kind, case.title), ("safety/review-log/c01-f01", "check", "A summary."))
        self.assertEqual((case.origin, case.extra), ("documentation/specification/review-log.md, cycle 1, finding 1", {"rule": "Section 6.3: a rule."}))
        with self.assertRaisesRegex(cases.GenerationError, "^counterexample c01-f01 has a rule that cites no section$"):
            counterexamples.counterexample_case({**self.ENTRY, "disposition": "accepted", "rule": "A rule."}, "c01-f01", "cycle 1, finding 1", {})

    def test_an_entry_gives_only_the_fields_that_its_disposition_reads(self):
        refused = {
            ("program", "accepted"): {"stdout": ""},
            ("program", "accepted", "trap"): {"stdout-repeat": 3, "exit-status": 1, "stderr": "error\n", "kernels": "kernels.huros"},
            ("accepted", "run", "trap"): {
                "command": "compile", "file": "main.huros", "position": "line 1, column 1", "validator-code": "H0101", "invalid-byte": True,
            },
            ("program", "accepted", "run"): {"trap-report": "trap T0007", "trap-text": "too many"},
        }
        for dispositions, fields in refused.items():
            for disposition in dispositions:
                for name, value in fields.items():
                    entry = {**self.ENTRY, "disposition": disposition, name: value}
                    reason = f"^counterexample c01-f01 gives {name}, which the disposition {disposition} does not read$"
                    with self.subTest(field=name, disposition=disposition), self.assertRaisesRegex(cases.GenerationError, reason):
                        counterexamples.check_counterexample_entries([entry], self.FINDINGS)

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
