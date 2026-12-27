"""
Unit tests of the list of the specification's rules, tests/rules.py: where a rule stands,
which cases show it, and the cases of the programs that the list gives.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cases  # noqa: E402
import rules  # noqa: E402

SECTIONS = {"lexical": "2", "lines": "2.2", "grammar": "A", "ambiguities": "A.3"}


class PlaceTests(unittest.TestCase):
    """The texts of the specification and the errata, and what they are called."""

    def test_a_text_reads_as_in_the_pdf(self):
        texts = {
            "See [Section 9.9](#lines){.xref} and\n[Appendix B](#ambiguities){.xref}.": "See Section 2.2 and Section A.3.",
            "In [Chapter 7](#lexical){.xref} and [the grammar](#grammar){.xref}": "In Chapter 2 and Appendix A",
            "The **[indentation]{.ix}** of  a line": "The **indentation** of a line",
            "`a`<code>&#124;</code> [x] (#lines)": "`a`<code>|</code> [x] (#lines)",
        }
        for source, text in texts.items():
            with self.subTest(source=source):
                self.assertEqual(rules.reader_text(source, SECTIONS), text)

    def test_a_section_holds_its_text_up_to_the_next_heading_without_its_samples(self):
        source = """
            # Lexical structure {#lexical}

            An introduction.

            ## Lines {#lines}

            A tab is
            `H0002`.

            ```huros
            print("H0002")
            ```

            ```ebnf
            line = { token }
                   NEWLINE ;
            ```

            It ends here.
            """
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "02-lexical.md").write_text("\n".join(line.removeprefix(" " * 12) for line in source.splitlines()), encoding="utf-8")
            with mock.patch.object(rules, "CHAPTERS", Path(folder)), mock.patch.object(rules, "ERRATA", Path(folder, "errata.md")) as errata:
                errata.write_text(
                    "## E1. A title\n\n- **Problem**: `H0001`.\n- **Resolution**: It is\n  H0002.\n- **Goal**: G3.\n\n"
                    "## E2. Another\n\n- **Resolution**: None.\n- **Goal**: G1.\n", encoding="utf-8",
                )
                places = rules.rule_places({}, SECTIONS)
        self.assertEqual(places, {
            "Chapter 2": ["An introduction."], "Section 2.2": ["A tab is `H0002`. line = { token } NEWLINE ; It ends here."],
            "Erratum E1": ["It is H0002."], "Erratum E2": ["None."],
        })

    def test_an_entry_of_the_data_holds_its_texts(self):
        data = {
            "stdlib": {"modules": [{"name": "text", "entries": [{"name": "split", "failure": "trap", "notes": ["one", "two"], "since": 1}]}]},
            "functions": [{"signature": "function trap(string message)", "failure": "`T0009`"}],
        }
        self.assertEqual(list(rules.data_places(data, "")), [
            ("text", "text"), ("text.split", "split"), ("text.split", "trap"), ("text.split", "one"), ("text.split", "two"),
            ("function trap(string message)", "function trap(string message)"), ("function trap(string message)", "`T0009`"),
        ])


class RuleTests(unittest.TestCase):
    """What an entry of a rule must say, and what its cases must show."""

    TEXT = "A tab is error `H0002`, and a space at the end of a line is ignored."
    PLACES = {"Section 2.2": ["The first text.", f"Some words. {TEXT} More words."], "Section 2.3": ["A comment may hold a tab."]}

    def case(self, name: str, **fields) -> cases.TestCase:
        return cases.TestCase(**{"identifier": name, "category": "lexical", "kind": "reject-code", "milestone": 2, "title": name, "origin": "here", **fields})

    def suite(self) -> list[cases.TestCase]:
        return [
            self.case("tab", code="H0002"), self.case("letter", code="H0011"), self.case("space", kind="run"),
            self.case("warned", kind="check", compiler_warnings=["W0101 in a.huros at line 1, column 1"]),
        ]

    def check(self, programs: list[dict] | None = None, **fields) -> None:
        """Checks an entry beside the one that quotes the only code of the places."""
        rule = {"place": "Section 2.2", "text": self.TEXT, "reported": {"A tab": ["lexical/tab"]}}
        rules.check_rules([{**rule, **fields}, rule], programs or [], self.PLACES, self.suite())

    def test_a_rule_is_shown_by_cases_that_report_it_and_by_cases_of_what_it_allows(self):
        self.check()
        self.check(accepted={"a space at the end of a line": ["lexical/space", "lexical/warned"]})
        self.check(reported={}, untested={"A tab is error `H0002`": "No file can hold one."})
        self.check(place="Section 2.3", text="A comment may hold a tab.", reported={"a tab": ["lexical/warned"]})

    def test_an_entry_that_its_place_or_the_suite_does_not_bear_out_is_refused(self):
        refused = {
            "does not stand there$": {"place": "Section 2.3"},
            "of Section 2.9 does not stand there$": {"place": "Section 2.9"},
            "does not say 'a comma'$": {"accepted": {"a comma": ["lexical/space"]}},
            "names lexical/none for 'A tab', which the suite does not have$": {"reported": {"A tab": ["lexical/tab", "lexical/none"]}},
            "names no case for 'A tab', which the suite does not have$": {"reported": {"A tab": []}},
            "names lexical/letter for 'A tab', which expects H0002$": {"reported": {"A tab": ["lexical/letter"]}},
            "names lexical/tab for 'a space', whose program is not accepted": {"accepted": {"a space": ["lexical/tab"]}},
            "names lexical/letter for 'a space', whose program is not accepted": {"accepted": {"a space": ["lexical/letter"]}},
            "has no case and no reason for H0002$": {"reported": {}},
            "gives shown, which tests/rules.toml does not read$": {"shown": {}},
        }
        for reason, fields in refused.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(cases.GenerationError, reason):
                self.check(**fields)
        with self.assertRaisesRegex(cases.GenerationError, "names lexical/space for 'a tab', which expects no code$"):
            self.check(place="Section 2.3", text="A comment may hold a tab.", reported={"a tab": ["lexical/space"]})

    def test_a_case_that_reports_a_code_as_a_warning_does_not_show_what_its_rule_allows(self):
        places = {"Section 2.5": ["Match is a name, with warning `W0101`."]}
        rule = {"place": "Section 2.5", "text": "Match is a name, with warning `W0101`.", "reported": {"with warning": ["lexical/warned"]}}
        rules.check_rules([rule], [], places, self.suite())
        with self.assertRaisesRegex(cases.GenerationError, "names lexical/warned for 'Match is a name', whose program is not accepted"):
            rules.check_rules([{**rule, "accepted": {"Match is a name": ["lexical/warned"]}}], [], places, self.suite())

    def test_an_accepted_program_shows_that_a_code_is_not_reported(self):
        for words in ("so H0205 is never reported for two of them", "which is not error H0205", "and gives no error H0205"):
            text = f"Two functions may be named create, {words}."
            rule = {"place": "Erratum E41", "text": text, "accepted": {words: ["lexical/space"]}}
            with self.subTest(words=words):
                rules.check_rules([rule], [], {"Erratum E41": [text]}, self.suite())
        with self.assertRaisesRegex(cases.GenerationError, "gives 'A tab is error `H0002`' as accepted, which says that H0002 is reported$"):
            self.check(accepted={"A tab is error `H0002`": ["lexical/space"]})

    def test_every_code_stands_in_the_text_of_a_rule_of_its_place(self):
        quoted = "Tabs are H0002"
        rule = {"place": "Section 2.2", "text": quoted, "reported": {"Tabs": ["lexical/tab"]}}
        rules.check_rules([rule], [], {"Section 2.2": [f"{quoted}. It says so twice: {quoted}"]}, self.suite())
        places = {
            "Section 2.2": [f"{'<' * 90}H0011{'>' * 30} {quoted}.", f"{quoted}, and others are H0011.", "A tab is H0002."],
            "text.split": [f"{quoted}."],
        }
        with self.assertRaises(cases.GenerationError) as refusal:
            rules.check_rules([rule], [], places, self.suite())
        self.assertEqual(str(refusal.exception).splitlines(), [
            "no rule of tests/rules.toml quotes",
            f"H0011 of Section 2.2 in '{'<' * 80}H0011{'>' * 20}'",
            "H0011 of Section 2.2 in 'Tabs are H0002, and others are H0011.'",
            "H0002 of Section 2.2 in 'A tab is H0002.'",
            "H0002 of text.split in 'Tabs are H0002.'",
        ])

    def test_every_program_shows_a_rule(self):
        self.check(programs=[{"id": "tab"}])
        with self.assertRaisesRegex(cases.GenerationError, "^no rule of tests/rules.toml names letter, space$"):
            self.check(programs=[{"id": "tab"}, {"id": "space"}, {"id": "letter"}])

    def test_the_codes_of_a_case_are_its_own_those_of_its_warnings_and_those_of_its_procedure(self):
        expected = [
            ({"code": "T0003", "kind": "trap", "compiler_warnings": ["W0314 in a.huros at line 2, column 5"]}, {"T0003", "W0314"}),
            ({"kind": "run"}, set()),
            ({"kind": "toolchain", "extra": {"procedure": "audit"}}, {"H0807"}),
            ({"kind": "toolchain", "extra": {"procedure": "manifest-reads"}}, {"H1006"}),
            ({"kind": "toolchain", "code": "H1001", "extra": {"procedure": "fetch"}}, {"H1001"}),
            ({"kind": "toolchain", "extra": {"procedure": "fetch", "vendored": {}}}, {"H1005"}),
        ]
        for fields, codes in expected:
            with self.subTest(fields=fields):
                self.assertEqual(rules.expected_codes(self.case("example", **fields)), codes)


class RuleProgramTests(unittest.TestCase):
    ENTRY = {
        "id": "tab-in-a-name", "disposition": "program", "code": "H0011", "position": "line 1, column 10",
        "rule": "Section 2.1: a tab is H0011.", "source": "tabs.huros", "program": "\nfunction\tmain()\n    pass\n", "validator-code": "H0002",
    }

    def test_a_program_stands_in_the_category_of_the_chapter_that_its_rule_cites(self):
        case = rules.rule_program_case(self.ENTRY, {})
        self.assertEqual((case.directory(), case.kind, case.code), ("lexical/tab-in-a-name", "reject-code", "H0011"))
        self.assertEqual((case.title, case.origin), ("Section 2.1: a tab is H0011.", "tests/rules.toml, program tab-in-a-name"))
        self.assertEqual((case.section, case.extra), ("2.1", {"position": "line 1, column 10"}))
        for rule, category in {"Section 5.4.": "safety", "Appendix A.3, rule 1.": "syntax", "Section 9.4.": "library", "Section 7.12.": "semantics"}.items():
            with self.subTest(rule=rule):
                self.assertEqual(rules.rule_program_case({**self.ENTRY, "rule": rule}, {}).category, category)

    def test_an_entry_gives_only_the_fields_that_its_disposition_reads(self):
        refused = {
            "^program tab-in-a-name has an unknown disposition sample$": {"disposition": "sample"},
            "^program tab-in-a-name gives stdout, which the disposition program does not read$": {"stdout": ""},
            "^program tab-in-a-name gives summary, which the disposition program does not read$": {"summary": "A tab."},
            "^program tab-in-a-name has a rule that cites no section$": {"rule": "A tab is H0011."},
        }
        for reason, fields in refused.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(cases.GenerationError, reason):
                rules.rule_program_case({**self.ENTRY, **fields}, {})


if __name__ == "__main__":
    unittest.main()
