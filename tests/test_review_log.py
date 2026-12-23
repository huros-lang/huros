"""
Unit tests of the generator's reading of the specification's review log, tests/review_log.py:
the findings of its tables, and what it refines in their resolutions after a table.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import sys
import tempfile
import textwrap
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cases  # noqa: E402
import review_log  # noqa: E402

T = TypeVar("T")


class LogCase(unittest.TestCase):
    """A test on a review log of its own."""

    def read(self, text: str, reading: Callable[..., T], *arguments) -> T:
        """What a function of the module gives while the review log holds the text."""
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "review-log.md"
            log.write_text(text, encoding="utf-8")
            with mock.patch.object(review_log, "REVIEW_LOG", log):
                return reading(*arguments)


class FindingTests(LogCase):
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
        findings = self.read(self.LOG, review_log.review_log_findings)
        self.assertEqual(list(findings), [(1, 1), (1, 2), (2, 1)])
        self.assertEqual(findings[(1, 2)], review_log.Finding("Non-blocking", "2.2", "Two.", "Fixed."))

    def test_a_log_without_findings_or_with_a_row_of_other_cells_is_refused(self):
        for reason, text in {
            "has no findings tables": "# Review log\n",
            "finding 1 of cycle 1 of the review log has 5 cells": "## Cycle 1\n\n| 1 | Blocking | 2.1 | One. | Two. | Fixed. |\n",
        }.items():
            with self.subTest(text=text), self.assertRaisesRegex(cases.GenerationError, reason):
                self.read(text, review_log.review_log_findings)


class RefinementTests(LogCase):
    """What the log says after the table of a cycle about the resolutions in it."""

    LOG = textwrap.dedent("""\
        ## Cycle 1

        | 1 | Blocking | 2.1 | One. | Fixed. |
        | 2 | Blocking | 2.2 | Two. | Fixed. |
        | 3 | Blocking | 2.3 | Three. | Fixed. |

        Afterwards the third rule was narrowed to places.

        Later, the resolutions of findings 1 and 2 were refined:
        - the second rule covers parameters;
        - the first rule covers calls.

        ## Summary

        A resolution was withdrawn.

        ## Cycle 2

        | 1 | Blocking | 3.1 | Four. | Fixed. |

        The rebuild passed.
        - no list of refinements
        """)
    ENTRIES = (
        {"cycle": 1, "finding": 1, "text": "the first rule covers calls"},
        {"cycle": 1, "finding": 2, "text": "the second rule covers parameters"},
        {"cycle": 1, "finding": 3, "text": "the third rule was narrowed to places"},
    )

    def check(self, *entries: dict) -> None:
        findings = self.read(self.LOG, review_log.review_log_findings)
        self.read(self.LOG, review_log.check_refinements, list(entries), findings)

    def test_every_refinement_quotes_the_log_and_every_listed_one_is_quoted(self):
        first, second, third = self.ENTRIES
        of_another_cycle = {"cycle": 2, "finding": 1, "text": "The rebuild passed"}
        self.check(first, second, third, of_another_cycle)
        self.check(first, second)
        refused = {
            "quotes 'the first rule covers all', which the review log does not say of its cycle": [{**first, "text": "the first rule covers all"}, second],
            "quotes 'the first rule covers calls', which the review log does not say": [first, second, {**first, "cycle": 2}],
            "quotes 'One.', which the review log does not say": [first, second, {**first, "text": "One."}],
            "quotes 'A resolution was withdrawn', which the review log does not say": [first, second, {**first, "text": "A resolution was withdrawn"}],
            "refinement of cycle 1 finding 4 names a finding that the review log does not have": [first, second, {**first, "finding": 4}],
            "gives reason, which a refinement does not read": [{**first, "reason": "why"}, second],
            "what cycle 1 of the review log refines: - the first rule covers calls.; finding 1$": [second, third, of_another_cycle],
            "what cycle 1 of the review log refines: finding 2$": [first, {**second, "finding": 1}],
            "what cycle 1 of the review log refines: - the second rule covers parameters;; finding 2$": [first, {**second, "finding": 3}],
        }
        for reason, entries in refused.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(cases.GenerationError, reason):
                self.check(*entries)


if __name__ == "__main__":
    unittest.main()
