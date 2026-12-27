"""
Unit tests that compare the two records of the suite, tests/README.md and decision 0008, with
its scripts and its cases, so that a change of one shows where the other has fallen behind.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import re
import sys
import tomllib
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))

import capabilities  # noqa: E402
import procedures  # noqa: E402

DECISION = TESTS.parent / "documentation" / "decisions" / "0008-conformance-suite.md"


def described_names(header: str) -> set[str]:
    """The names in the first column of the table of decision 0008 whose header line starts with the text given."""
    table = DECISION.read_text(encoding="utf-8").split(f"\n{header}", 1)[1].split("\n\n", 1)[0]
    rows = table.splitlines()[2:]
    return {name for row in rows for name in re.findall(r"`([^`]+)`", row.split(" | ")[0])}


class RecordTests(unittest.TestCase):
    def test_both_records_name_every_script_and_no_other(self):
        scripts = {path.name for path in TESTS.glob("*.py")}
        for record in (TESTS / "README.md", DECISION):
            with self.subTest(record=record.name):
                self.assertEqual(set(re.findall(r"`(\w+\.py)`", record.read_text(encoding="utf-8"))), scripts)

    def test_the_fields_of_the_cases_are_those_of_decision_0008(self):
        cases = [tomllib.loads(path.read_text(encoding="utf-8")) for path in TESTS.rglob("test.toml")]
        self.assertEqual({field for case in cases for field in case}, described_names("| Field |"))

    def test_the_procedures_are_those_of_decision_0008(self):
        self.assertEqual({*procedures.PROCEDURES, *procedures.GENERATOR_PROCEDURES}, described_names("| Procedure |"))

    def test_the_known_capabilities_are_those_of_decision_0008_and_include_those_of_every_configuration(self):
        self.assertEqual(capabilities.CAPABILITIES, described_names("| Capability |"))
        for path in sorted((TESTS / "targets").glob("*.toml")):
            with self.subTest(configuration=path.name):
                self.assertLessEqual(set(tomllib.loads(path.read_text(encoding="utf-8"))["capabilities"]), capabilities.CAPABILITIES)


if __name__ == "__main__":
    unittest.main()
