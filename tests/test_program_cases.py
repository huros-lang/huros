"""
Unit tests of the cases of the programs that are written by hand for a rule of the
specification, tests/program_cases.py.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cases  # noqa: E402
import program_cases  # noqa: E402


class WrittenCaseTests(unittest.TestCase):
    PROGRAM = "function main()\n    pass\n"
    ENTRY = {"rule": "Section 6.3: a rule.", "source": "main.huros", "program": "\n" + PROGRAM}
    IDENTITY = {"identifier": "example", "category": "safety", "title": "A title.", "origin": "here"}

    def case(self, disposition: str, catalog: dict | None = None, **fields) -> cases.TestCase:
        return program_cases.written_case({**self.ENTRY, "disposition": disposition, **fields}, "program example", catalog or {}, **self.IDENTITY)

    def test_a_case_has_the_kind_of_its_disposition_and_the_identity_given_to_it(self):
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
                self.assertEqual((case.directory(), case.title, case.origin, case.section), ("safety/example", "A title.", "here", "6.3"))
                self.assertEqual((case.source, case.files), ("main.huros", {"main.huros": self.PROGRAM}))
                self.assertEqual((case.extra, case.compiler_warnings), ({}, fields.get("compiler-warnings", [])))

    def test_the_case_of_a_program_that_runs_has_its_output_and_its_exit_status(self):
        case = self.case("run", stdout="line\n", stderr="error: no input\n", **{"stdout-repeat": 3, "exit-status": 1})
        self.assertEqual((case.stdout, case.extra["exit-status"]), ("line\nline\nline\n", 1))
        self.assertEqual((case.stderr_mode, case.stderr), ("exact", "error: no input\n"))

    def test_a_program_that_loads_kernels_belongs_to_the_last_milestone(self):
        loading = {"kernels": "kernels.huros", "files": {"kernels.huros": self.PROGRAM}}
        case = self.case("run", stdout="", **loading)
        self.assertEqual((case.source, case.kernels, case.milestone, case.target), ("main.huros", "kernels.huros", 10, ""))
        self.assertEqual(case.files, {"main.huros": self.PROGRAM, "kernels.huros": self.PROGRAM})
        self.assertEqual(self.case("run", stdout="").kernels, "")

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
        with self.assertRaisesRegex(cases.GenerationError, "^program example gives a trap report, .* ends with T0006 writes none "):
            self.case("trap", code="T0006", requires=["wasi"], **report)

    def test_a_trap_report_names_the_code_and_the_file_of_its_entry(self):
        report = "trap T0007 in main.huros at line 2, column {column}, in function main"
        case = self.case("trap", code="T0007", **{"trap-report": report})
        self.assertRegex("trap T0007 in main.huros at line 2, column 5, in function main", case.stderr_pattern)
        with self.assertRaisesRegex(cases.GenerationError, "^program example: the trap report .* does not name T0002 in main.huros$"):
            self.case("trap", code="T0002", **{"trap-report": report})

    def test_a_trap_may_state_the_earlier_output_and_the_message_of_the_report(self):
        case = self.case("trap", code="T0009", stdout="before\n", **{"trap-text": "stopped on purpose"})
        self.assertEqual((case.stdout, case.extra), ("before\n", {"stderr-text": "stopped on purpose"}))
        self.assertIsNone(self.case("trap", code="T0009").stdout)
        with self.assertRaisesRegex(cases.GenerationError, "^program example gives a trap report, .* ends with T0006 writes none "):
            self.case("trap", code="T0006", requires=["wasi"], **{"trap-text": "too deep"})

    def test_the_section_of_a_case_is_the_first_that_its_rule_cites(self):
        rules = {"Section 5.10.1: widening.": "5.10.1", "Sections 5.7 and 5.8.": "5.7", "Appendix A.3, rule 5.": "A.3", "Appendix A.": "A"}
        for rule, section in rules.items():
            with self.subTest(rule=rule):
                self.assertEqual(self.case("accepted", rule=rule).section, section)
        for rule in ("Rule R1.", "Subsection 5.7.", "Section R1."):
            with self.subTest(rule=rule), self.assertRaisesRegex(cases.GenerationError, "program example has a rule that cites no section"):
                self.case("accepted", rule=rule)

    def test_the_reference_validator_rejects_only_a_program_with_its_own_code(self):
        nameless = "function function\n"
        case = self.case("program", program=nameless, code="H0101")
        self.assertEqual((case.milestone, case.requires, case.files), (3, [], {"main.huros": nameless}))
        for disposition, fields in (("program", {"code": "H0201"}), ("program", {"code": "H0102"}), ("accepted", {}), ("run", {"stdout": ""})):
            with self.subTest(fields=fields), self.assertRaisesRegex(cases.GenerationError, "^program example does not parse: error H0101 "):
                self.case(disposition, program=nameless, **fields)
        files = {"files": {"shapes.huros": "\n" + nameless, "notes.txt": nameless}}
        self.assertEqual(self.case("program", code="H0101", **files).files["shapes.huros"], nameless)
        with self.assertRaisesRegex(cases.GenerationError, "^program example, file shapes.huros, does not parse: error H0101 "):
            self.case("accepted", **files)

    def test_a_case_belongs_to_the_latest_milestone_that_it_needs(self):
        library = {"program": "import text\n\n" + self.PROGRAM}
        manifest = {"manifest": "[package]\n", "source": "source/main.huros"}
        milestones = {
            5: {},
            6: {"milestone": 6},
            8: manifest,
            10: {**manifest, "target": "wasm32-wasip1"},
        }
        for milestone, fields in milestones.items():
            with self.subTest(fields=fields):
                self.assertEqual(self.case("accepted", **fields).milestone, milestone)
        self.assertEqual(self.case("accepted", {"text": {}}, **library).milestone, 7)
        self.assertEqual(self.case("program", {"text": {}}, code="H0301", **library).milestone, 5)

    def test_an_entry_gives_only_a_milestone_that_its_program_does_not_need_already(self):
        for needed, fields in ((5, {"milestone": 5}), (5, {"milestone": 1}), (8, {"milestone": 7, "manifest": "[package]\n", "source": "source/main.huros"})):
            with self.subTest(fields=fields), self.assertRaisesRegex(cases.GenerationError, f"but its program needs milestone {needed} without that$"):
                self.case("accepted", **fields)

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

    def test_the_entry_of_a_known_divergence_names_the_code_of_the_reference_validator(self):
        tabbed = "function main()\t\n    pass\n"
        case = self.case("program", program=tabbed, code="H0011", **{"validator-code": "H0002"})
        self.assertEqual((case.code, case.files["main.huros"]), ("H0011", tabbed))
        with self.assertRaisesRegex(cases.GenerationError, "^program example does not parse: error H0002 "):
            self.case("program", program=tabbed, code="H0011")
        with self.assertRaisesRegex(cases.GenerationError, "^program example does not parse: error H0002 "):
            self.case("program", program=tabbed, code="H0011", **{"validator-code": "H0101"})
        with self.assertRaisesRegex(cases.GenerationError, "^program example parses, .* the reference validator reports H0002$"):
            self.case("program", code="H0011", **{"validator-code": "H0002"})

    def test_the_position_of_an_error_is_a_character_of_the_program_or_the_end_of_a_line(self):
        self.assertNotIn("position", self.case("program", code="H0301").extra)
        for position in ("line 1, column 1", "line 2, column 9", "line 3, column 1"):
            with self.subTest(position=position):
                self.assertEqual(self.case("program", code="H0301", position=position).extra["position"], position)
        for position in ("line 2, column 10", "line 4, column 1"):
            with self.subTest(position=position), self.assertRaisesRegex(cases.GenerationError, "which its program does not have$"):
                self.case("program", code="H0301", position=position)
        for position in ("line 0, column 1", "line 1, column 0", "line 1", "1:1", "at line 1, column 1", "line 1, column 1, in main"):
            with self.subTest(position=position), self.assertRaisesRegex(cases.GenerationError, "which is not of the form line L, column C$"):
                self.case("program", code="H0301", position=position)

    def test_an_invalid_byte_stands_at_the_position_of_its_error(self):
        case = self.case("program", code="H0011", position="line 2, column 7", **{"invalid-byte": True})
        self.assertEqual(case.files["main.huros"].encode("utf-8", errors="surrogateescape"), b"function main()\n    pa\xffss\n")
        self.assertEqual(self.case("program", code="H0011", position="line 2, column 7", **{"invalid-byte": False}).files["main.huros"], self.PROGRAM)
        with self.assertRaisesRegex(cases.GenerationError, "^program example gives an invalid byte and no position for it$"):
            self.case("program", code="H0011", **{"invalid-byte": True})


if __name__ == "__main__":
    unittest.main()
