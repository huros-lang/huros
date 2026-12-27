"""
Unit tests of what the generator's modules share: a case and its files, tests/cases.py, the
requirements of a program, tests/capabilities.py, and the warnings at its declarations,
tests/declaration_warnings.py.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import re
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import capabilities  # noqa: E402
import cases  # noqa: E402
import declaration_warnings  # noqa: E402
import generate  # noqa: E402
import specification  # noqa: E402

NEGATION_REPORT = "trap T0002 in negation.huros at line 2, column {column}, in function flip"


class MilestoneTests(unittest.TestCase):
    """The milestone that a case belongs to (decision 0008)."""

    def test_a_rejected_program_belongs_to_the_milestone_whose_phase_reports_its_code(self):
        milestones = {
            "H0001": 2, "H0019": 2, "H0020": 4, "H0021": 2, "H0024": 4, "H0101": 3, "H0201": 4, "H0301": 4, "H0328": 5, "H0401": 5, "H0501": 5,
            "H0601": 5, "H0701": 5, "H0801": 5, "H0901": 4, "H1001": 8,
        }
        for code, milestone in milestones.items():
            with self.subTest(code=code):
                self.assertEqual(cases.reject_milestone(code, uses_library=False), milestone)
                self.assertEqual(cases.reject_milestone(code, uses_library=True), max(milestone, 5))

    def test_an_accepted_program_belongs_to_the_milestone_that_checks_or_runs_it(self):
        milestones = {
            ("check", "safety"): 5, ("check", "library"): 5, ("run", "safety"): 6, ("trap", "semantics"): 6, ("run", "library"): 7,
            ("trap", "library"): 7,
        }
        for (kind, category), milestone in milestones.items():
            with self.subTest(kind=kind, category=category):
                self.assertEqual(cases.program_milestone(kind, category, uses_library=False), milestone)
                self.assertEqual(cases.program_milestone(kind, category, uses_library=True), 7)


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

    def test_an_entry_without_a_template_pins_only_its_code(self):
        entry = {"code": "T0002", "source": "source/negation.huros"}
        self.assertEqual(cases.expected_trap_pattern("the entry", entry), "^trap T0002 ")
        with_template = {**entry, "trap-report": NEGATION_REPORT}
        self.assertEqual(
            cases.expected_trap_pattern("the entry", with_template), cases.trap_report_pattern(NEGATION_REPORT, "negation.huros", "T0002"),
        )
        with self.assertRaisesRegex(cases.GenerationError, "^the entry: the trap report '.*' does not name T0003 in negation.huros$"):
            cases.expected_trap_pattern("the entry", {**with_template, "code": "T0003"})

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
        for value in ['quote " and backslash \\', "\u00e9\uFFFD", *(f"character {chr(code)}" for code in range(0x80))]:
            with self.subTest(value=value):
                self.assertEqual(tomllib.loads(f"key = {cases.toml_string(value)}")["key"], value)
        self.assertEqual(cases.toml_string("a\nb\tc\x01"), r'"a\nb\tc\u0001"')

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

    def test_a_case_gives_the_fields_that_its_kind_has(self):
        base = {"milestone": 6, "title": "A title", "origin": "here"}
        kinds = {
            "check": {"compiler-warnings": []},
            "reject": {},
            "reject-code": {"command": "compile"},
            "run": {"compiler-warnings": [], "stdout": "any", "stderr": "any"},
            "trap": {"compiler-warnings": [], "stdout": "any", "stderr": "any"},
            "toolchain": {},
        }
        for kind, fields in kinds.items():
            with self.subTest(kind=kind):
                case = cases.TestCase(identifier="example", category="safety", kind=kind, command="compile", **base)
                self.assertEqual(tomllib.loads(cases.test_toml(case)), {**base, "kind": kind, "requires": [], **fields})
        report = cases.TestCase(identifier="example", category="toolchain", kind="toolchain", stdout="line\n", **base)
        self.assertEqual(tomllib.loads(cases.test_toml(report)), {**base, "kind": "toolchain", "requires": [], "stdout": "exact"})


class FileTests(unittest.TestCase):
    """The directory that the generator writes for a case."""

    def write(self, *descriptions: dict) -> dict[str, str]:
        base = {"identifier": "example", "category": "safety", "kind": "run", "milestone": 6, "title": "A title", "origin": "here"}
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for fields in descriptions:
                cases.write_case(cases.TestCase(**{**base, **fields}), root)
            return {path.relative_to(root).as_posix(): path.read_bytes().decode("utf-8", "surrogateescape") for path in root.rglob("*") if path.is_file()}

    def test_a_file_keeps_its_line_ends_and_a_byte_that_is_not_valid_utf_8(self):
        files = {"main.huros": "function main()\r\n    pass\n", "bytes.huros": "comment caf\u00e9\udcff\n"}
        written = self.write({"files": files})
        self.assertEqual({path: written[f"safety/example/{path}"] for path in files}, files)

    def test_a_directory_holds_the_files_of_its_case_and_what_the_case_expects(self):
        files = {"package/huros.toml": "[package]\n", "package/source/main.huros": "function main()\n    pass\n"}
        written = self.write({"files": files})
        self.assertEqual({path: written[f"safety/example/{path}"] for path in files}, files)
        self.assertEqual(written.keys(), {"safety/example/test.toml", *(f"safety/example/{path}" for path in files)})
        expected = {
            ("expected.stdout",): {"stdout": "", "stderr": "", "stderr_mode": "empty"},
            ("expected.stdout", "expected.stderr"): {"stdout": "line\n", "stderr": "error\n", "stderr_mode": "exact"},
            ("expected.stderr",): {"stderr": "trap\n", "stderr_mode": "prefix"},
            (): {"stderr_mode": "pattern", "stderr_pattern": "^trap T0007 "},
            ("expected.diagnostic",): {"kind": "reject", "diagnostic": "error H0301\n"},
        }
        for names, fields in expected.items():
            with self.subTest(fields=fields):
                texts = {f"safety/example/{name}": fields[name.removeprefix("expected.")] for name in names}
                written = self.write(fields)
                self.assertIn("kind = ", written.pop("safety/example/test.toml"))
                self.assertEqual(written, texts)

    def test_two_cases_do_not_share_a_directory_and_a_file_stays_inside_its_own(self):
        with self.assertRaisesRegex(cases.GenerationError, "^two cases share the directory safety/example$"):
            self.write({}, {"kind": "check"})
        with self.assertRaisesRegex(cases.GenerationError, "^case safety/example names the file '../main.huros', outside its directory$"):
            self.write({"files": {"../main.huros": ""}})

    def test_the_files_that_programs_embed_lie_beside_them_or_come_from_the_kernels(self):
        program = 'constant image = embedfile("{}")\n'
        base = {"identifier": "example", "category": "safety", "kind": "check", "milestone": 10, "title": "A title", "origin": "here"}
        missing = {
            ("data/table.bin",): {"files": {"main.huros": program.format("data/table.bin")}},
            ("package/huros.lock",): {"files": {"package/source/main.huros": program.format("../huros.lock"), "huros.lock": ""}},
            ("a.ptx", "b.ptx"): {"files": {"a.huros": program.format("b.ptx"), "b.huros": program.format("a.ptx")}},
            (".ptx",): {"files": {"main.huros": program.format(".ptx")}},
            (): {"files": {"main.huros": program.format("data/table.bin"), "data/table.bin": "", "notes.txt": program.format("other.bin")}},
        }
        for expected, fields in missing.items():
            with self.subTest(fields=fields):
                self.assertEqual(cases.TestCase(**base, **fields).missing_embedded_files(), list(expected))
        loading = {"main.huros": program.format("kernels.ptx"), "kernels.huros": ""}
        self.assertEqual(cases.TestCase(**base, files=loading).missing_embedded_files(), ["kernels.ptx"])
        self.assertEqual(cases.TestCase(**base, files=loading, kernels="kernels.huros").missing_embedded_files(), [])

    def test_paths_must_stay_inside_the_case(self):
        self.assertEqual(cases.checked_relative_path("case", "package/source/main.huros"), "package/source/main.huros")
        for path in ("../outside.huros", "/absolute.huros", "", "package/../../outside"):
            with self.subTest(path=path), self.assertRaises(cases.GenerationError):
                cases.checked_relative_path("case", path)


class RequirementTests(unittest.TestCase):
    def parse(self, program: str):
        return specification.parse_source(program)

    def test_a_program_that_runs_needs_a_hosted_target(self):
        program = 'function main()\n    print("hello")\n'
        self.assertEqual(capabilities.requirements(self.parse(program), program, {}, "run"), ["hosted"])
        self.assertEqual(capabilities.requirements(self.parse(program), program, {}, "check"), [])

    def test_a_program_that_exhausts_its_stack_needs_a_system_that_reports_it(self):
        program = 'function main()\n    print("hello")\n'
        self.assertEqual(capabilities.requirements(self.parse(program), program, {}, "trap", "T0006"), ["hosted", "stackreports"])
        self.assertEqual(capabilities.requirements(self.parse(program), program, {}, "trap", "T0007"), ["hosted"])

    def test_a_program_without_a_parse_needs_only_what_its_kind_needs(self):
        self.assertEqual(capabilities.requirements(None, "", {}, "trap"), ["hosted"])

    def test_functions_are_found_through_their_module_an_alias_or_a_direct_import(self):
        qualified = "import process\n\nfunction main()\n    print(\"{process.identifier()}\")\n"
        aliased = "import process as system\n\nfunction main()\n    print(\"{system.identifier()}\")\n"
        direct = "from filesystem import setmode\n\nfunction main()\n    pass\n"
        self.assertEqual(capabilities.functions_used(self.parse(qualified), qualified), {("process", "identifier")})
        self.assertEqual(capabilities.functions_used(self.parse(aliased), aliased), {("process", "identifier")})
        self.assertEqual(capabilities.functions_used(self.parse(direct), direct), {("filesystem", "setmode")})

    def test_a_changed_availability_line_is_refused(self):
        lines = {module["name"]: module.get("availability", "") for module in specification.build.load_data()["stdlib"]["modules"]}

        def check(changed: dict[str, str]) -> None:
            modules = [{"name": name, "availability": line} for name, line in {**lines, **changed}.items()]
            capabilities.check_availability({"stdlib": {"modules": modules}})

        check({})
        for name in capabilities.MODULE_REQUIREMENTS:
            with self.subTest(module=name), self.assertRaisesRegex(cases.GenerationError, f"the availability line of {name} changed"):
                check({name: f"not {lines[name]}"})
        for (name, function), (phrase, _) in capabilities.FUNCTION_REQUIREMENTS.items():
            reason = f"the availability line of {name} no longer singles out "
            with self.subTest(function=function), self.assertRaisesRegex(cases.GenerationError, reason):
                check({name: lines[name].replace(phrase, "")})


class DeclarationWarningTests(unittest.TestCase):
    """The warnings that errata E19 and E23 require, which the generator checks for every program that a case has the compiler accept."""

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
            "import text\n\n"
            "export structure order\n    integer rank\n\n"
            "constant array of (unsignedinteger8, 2) trap = [1, 2]\n\n"
            "constant (less, greater) = (1, 2)\n\n"
            "documentation constant\nfunction Match()\n    pass\n\n"
            "function array of (integer, 2) pair(integer value = scaled(2))\n    return [value, value]\n\n"
            "enumeration state\n    on\n    off\n\n"
            "interface shape of T\n    function integer area(T value)\n\n"
            "type distance = integer\n\n"
            "variable integer count = 0\n\n"
            "foreign variable integer32 errno\n"
        )
        specification.parse_source(program)
        declared = [token.value for token in declaration_warnings.module_declarations(specification.tokenize(program))]
        self.assertEqual(declared, ["order", "trap", "less", "greater", "Match", "pair", "state", "shape", "distance", "count", "errno"])
        self.assertEqual(declaration_warnings.declaration_warnings(program, "sample.huros", self.hidden)[0], [
            "W0205 in sample.huros at line 3, column 18",
            "W0205 in sample.huros at line 6, column 41",
            "W0205 in sample.huros at line 8, column 11",
            "W0205 in sample.huros at line 8, column 17",
            "W0101 in sample.huros at line 11, column 10",
        ])

    def test_the_name_of_a_function_follows_its_result_type(self):
        """Appendix A.3, rule 1: a result type may end with a name and a parenthesis, as a function's own name does."""
        program = (
            "structure Holder\n    integer x\n\n"
            "function function Holder (integer) view(integer amount)\n    pass\n\n"
            "function function (Holder) fails function Holder () swap()\n    pass\n\n"
            "function function shapes.Holder (tuple of (Holder, function (Holder))) assert(Holder first)\n    pass\n\n"
            "function read optional of Holder range(read Holder first)\n    pass\n\n"
            "function edit array of (Holder, 2) trap(edit Holder first)\n    pass\n\n"
            "function minimum(F action) where F is function Holder (integer)\n    pass\n\n"
            "function function () maximum(Holder first)\n    pass\n\n"
            "function shapes.Ring of ((1 + 1) * 2, integer) ignore(Holder first)\n    pass\n"
        )
        specification.parse_source(program)
        declared = [token.value for token in declaration_warnings.module_declarations(specification.tokenize(program))]
        self.assertEqual(declared, ["Holder", "view", "swap", "assert", "range", "trap", "minimum", "maximum", "ignore"])
        self.assertEqual(declaration_warnings.declaration_warnings(program, "sample.huros", self.hidden)[0], [
            "W0205 in sample.huros at line 4, column 36",
            "W0205 in sample.huros at line 7, column 53",
            "W0205 in sample.huros at line 10, column 72",
            "W0205 in sample.huros at line 13, column 34",
            "W0205 in sample.huros at line 16, column 36",
            "W0205 in sample.huros at line 19, column 10",
            "W0205 in sample.huros at line 22, column 22",
            "W0205 in sample.huros at line 25, column 48",
        ])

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
        program = "function main()\n    constant int1 = 1\n    print(\"{int1}\")\n\nfunction trap()\n    pass\n"
        ordered = ["W0102 in sample.huros at line 2, column 14", "W0205 in sample.huros at line 5, column 10"]
        declaration_warnings.check_declaration_warnings(self.case(program, ordered), self.hidden)
        with self.assertRaisesRegex(cases.GenerationError, "errata E19 and E23 require the order of their positions$"):
            declaration_warnings.check_declaration_warnings(self.case(program, ordered[::-1]), self.hidden)

    def test_a_use_of_a_module_level_name_and_a_warning_of_another_kind_need_nothing(self):
        program = "function Match()\n    pass\n\nfunction main()\n    Match()\n"
        listed = ["W0101 in sample.huros at line 1, column 10", "W0302 in sample.huros at line 5, column 5"]
        declaration_warnings.check_declaration_warnings(self.case(program, listed), self.hidden)

    def test_a_listed_warning_has_the_form_of_a_header(self):
        with self.assertRaisesRegex(cases.GenerationError, "'W0101 at line 1' is not a warning header of Section 8.13"):
            declaration_warnings.check_declaration_warnings(self.case("function main()\n    pass\n", ["W0101 at line 1"]), self.hidden)

    def test_a_further_program_of_a_case_must_need_no_warning(self):
        plain = "function main()\n    pass\n"
        hiding = "function trap()\n    pass\n"
        resembling = "function greet()\n    constant Match = 1\n    print(\"{Match}\")\n"
        for kind, source, further in [
            ("run", "sample.huros", "kernels.huros"),
            ("check", "package", "package/source/main.huros"),
            ("toolchain", "package", "dependency/source/library.huros"),
        ]:
            for program in (hiding, resembling):
                case = cases.TestCase(
                    identifier="case", category="safety", kind=kind, milestone=5, title="", origin="",
                    source=source, files={"sample.huros": plain, further: program, "package/huros.toml": "trap"},
                )
                refusal = f"lists the warnings .* for {further}; "
                with self.subTest(kind=kind, program=program), self.assertRaisesRegex(cases.GenerationError, refusal):
                    declaration_warnings.check_declaration_warnings(case, self.hidden)
                case.files[further] = plain
                declaration_warnings.check_declaration_warnings(case, self.hidden)

    def test_the_listed_warnings_are_those_of_the_source_alone(self):
        case = self.case("function trap()\n    pass\n", ["W0205 in sample.huros at line 1, column 10"])
        case.files["kernels.huros"] = "function greet()\n    pass\n"
        declaration_warnings.check_declaration_warnings(case, self.hidden)

    def test_a_case_of_a_package_lists_no_declaration_warning(self):
        case = self.case("function trap()\n    pass\n", ["W0205 in sample.huros at line 1, column 10"])
        case.hold_package(case.files)
        with self.assertRaisesRegex(cases.GenerationError, "the generator compares those of a single file only"):
            declaration_warnings.check_declaration_warnings(case, self.hidden)

    def test_a_rejected_program_lists_no_warning(self):
        case = self.case("function trap()\n    pass\n", [])
        case.kind = "reject-code"
        declaration_warnings.check_declaration_warnings(case, self.hidden)

    def test_the_hidden_names_come_from_the_table_of_builtins_and_the_sample_of_the_interfaces(self):
        def block(language: str, heading: str, *interfaces: str) -> specification.Block:
            code = "".join(f"export interface {name}\n    function nothing act(self)\n" for name in interfaces)
            return specification.Block(language=language, code=code, chapter="", line=1, section="9.4", heading=heading, title="", ordinal=1)

        interfaces = declaration_warnings.DECLARED_INTERFACES
        blocks = [
            block("huros", "other", "drawable"), block("huros", "standard-interfaces", *interfaces[:3]),
            block("text", "standard-interfaces", "drawable"), block("huros", "standard-interfaces", *interfaces[3:]),
        ]
        data = {"builtins": {"functions": [{"signature": "nothing print(string text)"}]}}
        hidden = declaration_warnings.hidden_prelude_names(data, blocks)
        self.assertLessEqual({"print", "view", "copyable", "ordered", "numeric", "less"}, hidden)
        self.assertTrue(hidden.isdisjoint({"nothing", "drawable"}))
        with self.assertRaisesRegex(cases.GenerationError, "the sample of Section 9.4 declares the interfaces"):
            declaration_warnings.hidden_prelude_names(data, blocks[:3])
        with self.assertRaisesRegex(cases.GenerationError, "no name in the builtin signature 'print'"):
            declaration_warnings.hidden_prelude_names({"builtins": {"functions": [{"signature": "print"}]}}, blocks)


if __name__ == "__main__":
    unittest.main()
