"""
Unit tests of the conformance suite's scripts: the generator tests/generate.py, and the
runner tests/run.py with its modules tests/commands.py and tests/packages.py.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_scripts.py"

The runner's tests use a stand-in compiler, a Python script written into a temporary
folder, so they need no Huros compiler. For the procedures that fetch dependencies, the
stand-in is tests/stand_in_resolver.py.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import tomllib
import unittest
from pathlib import Path, PurePosixPath
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))

import generate  # noqa: E402
import packages  # noqa: E402
import run  # noqa: E402

RESOLVER = TESTS / "stand_in_resolver.py"
HOST = "x86_64-unknown-linux-gnu"
NEGATION_REPORT = "trap T0002 in negation.huros at line 2, column {column}, in function flip"


def completed(returncode: int = 0, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], returncode, stdout.encode(), stderr.encode())


def write_test_toml(directory: Path, fields: dict) -> None:
    lines = []
    for key, value in fields.items():
        if isinstance(value, list):
            rendered = "[" + ", ".join(generate.toml_string(item) for item in value) + "]"
        elif isinstance(value, str):
            rendered = generate.toml_string(value)
        else:
            rendered = str(value)
        lines.append(f"{key} = {rendered}")
    (directory / "test.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_executable(folder: Path, script: str) -> Path:
    """A stand-in compiler: an executable Python script."""
    path = folder / "stand-in-huros"
    path.write_text(f"#!{sys.executable}\n{script}", encoding="utf-8")
    path.chmod(0o755)
    return path


def write_stand_in(folder: Path, body: str) -> Path:
    """A stand-in compiler with this body, which finds the modules os and sys imported."""
    return write_executable(folder, "import os, sys\n" + textwrap.dedent(body))


class TrapReportPatternTests(unittest.TestCase):
    def test_the_pattern_matches_the_report_that_the_template_describes(self):
        pattern = generate.trap_report_pattern(NEGATION_REPORT, "negation.huros", "T0002")
        self.assertRegex("trap T0002 in negation.huros at line 2, column 12, in function flip", pattern)

    def test_the_dot_of_the_file_name_is_literal(self):
        pattern = generate.trap_report_pattern(NEGATION_REPORT, "negation.huros", "T0002")
        self.assertNotRegex("trap T0002 in negationXhuros at line 2, column 12, in function flip", pattern)
        self.assertNotRegex("trap T0002 in negation\\.huros at line 2, column 12, in function flip", pattern)

    def test_the_fixed_parts_are_pinned(self):
        pattern = generate.trap_report_pattern(NEGATION_REPORT, "negation.huros", "T0002")
        self.assertNotRegex("trap T0002 in negation.huros at line 3, column 12, in function flip", pattern)
        self.assertNotRegex("trap T0002 in negation.huros at line 2, column 12, in function main", pattern)
        self.assertNotRegex("trap T0002 in negation.huros at line 2, column 12, in function flip extra", pattern)

    def test_every_field_stands_for_its_kind_of_value(self):
        template = "trap T0006 in stack.huros at line {line}, column {column}, in function {function}"
        pattern = generate.trap_report_pattern(template, "stack.huros", "T0006")
        self.assertRegex("trap T0006 in stack.huros at line 2, column 11, in function depth", pattern)
        self.assertNotRegex("trap T0006 in stack.huros at line two, column 11, in function depth", pattern)

    def test_a_report_with_another_code_or_file_is_refused(self):
        with self.assertRaises(generate.GenerationError):
            generate.trap_report_pattern(NEGATION_REPORT, "negation.huros", "T0003")
        with self.assertRaises(generate.GenerationError):
            generate.trap_report_pattern(NEGATION_REPORT, "other.huros", "T0002")
        with self.assertRaises(generate.GenerationError):
            generate.trap_report_pattern("error H0201 in negation.huros", "negation.huros", "T0002")

    def test_every_curated_template_gives_a_pattern_that_matches_its_report(self):
        curated = tomllib.loads(generate.CURATED.read_text(encoding="utf-8"))
        entries = [entry for entry in curated["case"] + curated["counterexample"] if "trap-report" in entry]
        self.assertGreaterEqual(len(entries), 12)
        sample = {"{line}": "7", "{column}": "3", "{function}": "main"}
        for entry in entries:
            report = entry["trap-report"]
            pattern = generate.trap_report_pattern(report, Path(entry["source"]).name, entry["code"])
            line = re.sub(r"\{line\}|\{column\}|\{function\}", lambda field: sample[field.group(0)], report)
            with self.subTest(report=report):
                self.assertRegex(line, pattern)


class TomlWritingTests(unittest.TestCase):
    def test_strings_round_trip_through_a_toml_parser(self):
        for value in ["plain", 'quote " and backslash \\', "line\nfeed\ttab", "control \x01 and \x7f", "\u00e9\uFFFD"]:
            with self.subTest(value=value):
                self.assertEqual(tomllib.loads(f"key = {generate.toml_string(value)}")["key"], value)

    def test_a_table_and_a_list_of_a_case_round_trip(self):
        case = generate.TestCase(
            identifier="example", category="toolchain", kind="toolchain", milestone=8, title="A title", origin="here",
            source="package", extra={"procedure": "fetch", "vendored": {"alpha-{shortcommit:alpha@1.0.0}": "alpha@1.0.0"}, "symbolic-links": ["a/b"]},
        )
        fields = tomllib.loads(generate.test_toml(case))
        self.assertEqual(fields["vendored"], {"alpha-{shortcommit:alpha@1.0.0}": "alpha@1.0.0"})
        self.assertEqual(fields["symbolic-links"], ["a/b"])

    def test_a_case_round_trips_through_its_test_toml(self):
        case = generate.TestCase(
            identifier="example", category="safety", kind="trap", milestone=6, title="A title", origin="here",
            section="6.13", source="example.huros", code="T0007", requires=["hosted"],
            stderr_mode="pattern", stderr_pattern="^trap T0007 ", extra={"rule": "Section 6.13"},
        )
        fields = tomllib.loads(generate.test_toml(case))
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
            with mock.patch.object(generate, "REVIEW_LOG", log):
                findings = generate.review_log_findings()
        self.assertEqual(list(findings), [(1, 1), (1, 2), (2, 1)])
        self.assertEqual(findings[(1, 2)], generate.Finding("Non-blocking", "2.2", "Two.", "Fixed."))

    def test_a_log_without_findings_or_with_a_row_of_other_cells_is_refused(self):
        for text in ("# Review log\n", "## Cycle 1\n\n| 1 | Blocking | 2.1 | One. | Two. | Fixed. |\n"):
            with self.subTest(text=text), tempfile.TemporaryDirectory() as folder:
                log = Path(folder) / "review-log.md"
                log.write_text(text, encoding="utf-8")
                with mock.patch.object(generate, "REVIEW_LOG", log), self.assertRaises(generate.GenerationError):
                    generate.review_log_findings()

    def test_the_coverage_page_quotes_every_finding_and_lists_its_entries(self):
        findings = {
            (1, 1): generate.Finding("Blocking", "2.1", "One and two.", "Both fixed."),
            (1, 2): generate.Finding("Non-blocking", "2.2", "Three.", "Fixed."),
        }
        entries = [
            {"cycle": 1, "finding": 1, "part": "a", "summary": "One.", "disposition": "program", "code": "H0301"},
            {"cycle": 1, "finding": 1, "part": "b", "summary": "Two.", "disposition": "none", "reason": "No program shows it."},
            {"cycle": 1, "finding": 2, "summary": "Three.", "disposition": "sample", "covered_by": ["types/a", "types/b"]},
        ]
        case = generate.TestCase(identifier="review-log/c01-f01a", category="safety", kind="reject-code", milestone=4, title="One.", origin="here")
        page = generate.coverage_page(findings, entries, {"c01-f01a": case})
        self.assertEqual(page.removeprefix(generate.COVERAGE_INTRODUCTION), textwrap.dedent("""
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
        findings = {(1, 1): generate.Finding("Blocking", "2.1", "One.", "Fixed."), (1, 2): generate.Finding("Blocking", "2.2", "Two.", "Fixed.")}
        first, second = ({"cycle": 1, "finding": finding, "disposition": "none"} for finding in (1, 2))
        generate.check_counterexample_entries([first, second], findings)
        refused = {
            "is listed twice": [first, first, second],
            "names a finding that the review log does not have": [first, second, {**first, "finding": 3}],
            "has an unknown disposition": [first, {**second, "disposition": "skipped"}],
            "without a disposition in tests/curated.toml: cycle 1 finding 2": [first],
        }
        for reason, entries in refused.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(generate.GenerationError, reason):
                generate.check_counterexample_entries(entries, findings)

    def test_identifiers_name_the_cycle_the_finding_and_the_part(self):
        self.assertEqual(generate.counterexample_identifier({"cycle": 4, "finding": 12, "part": "b"}), "c04-f12b")
        self.assertEqual(generate.counterexample_identifier({"cycle": 21, "finding": 1}), "c21-f01")


class RequirementTests(unittest.TestCase):
    def parse(self, program: str):
        return generate.parse_source(program)

    def test_a_program_that_runs_needs_a_hosted_target(self):
        program = 'function main()\n    print("hello")\n'
        self.assertEqual(generate.requirements(self.parse(program), program, {}, "run"), ["hosted"])
        self.assertEqual(generate.requirements(self.parse(program), program, {}, "check"), [])

    def test_a_program_without_a_parse_needs_only_what_its_kind_needs(self):
        self.assertEqual(generate.requirements(None, "", {}, "trap"), ["hosted"])

    def test_functions_are_found_through_their_module_an_alias_or_a_direct_import(self):
        qualified = "import process\n\nfunction main()\n    print(\"{process.identifier()}\")\n"
        aliased = "import process as system\n\nfunction main()\n    print(\"{system.identifier()}\")\n"
        direct = "from filesystem import setmode\n\nfunction main()\n    pass\n"
        self.assertEqual(generate.functions_used(self.parse(qualified), qualified), {("process", "identifier")})
        self.assertEqual(generate.functions_used(self.parse(aliased), aliased), {("process", "identifier")})
        self.assertEqual(generate.functions_used(self.parse(direct), direct), {("filesystem", "setmode")})

    def test_the_specification_still_has_the_availability_lines_that_requirements_rest_on(self):
        generate.check_availability(generate.build.load_data())

    def test_a_changed_availability_line_is_refused(self):
        data = {"stdlib": {"modules": [{"name": name, "availability": ""} for name in generate.MODULE_REQUIREMENTS]}}
        with self.assertRaises(generate.GenerationError):
            generate.check_availability(data)


class DeclarationWarningTests(unittest.TestCase):
    """The warnings that errata E19 and E23 require, which the generator checks for every accepted program."""

    @classmethod
    def setUpClass(cls):
        data = generate.build.load_data()
        blocks, _ = generate.chapter_blocks(data)
        cls.hidden = generate.hidden_prelude_names(data, blocks)

    def case(self, program: str, warnings: list[str]) -> generate.TestCase:
        return generate.TestCase(
            identifier="case", category="safety", kind="check", milestone=5, title="", origin="",
            source="sample.huros", files={"sample.huros": program}, compiler_warnings=warnings,
        )

    def test_a_module_level_declaration_of_a_builtin_name_needs_w0205(self):
        program = "function replace(edit T place, take T value) where T is type\n    place = move value\n"
        with self.assertRaises(generate.GenerationError):
            generate.check_declaration_warnings(self.case(program, []), self.hidden)
        generate.check_declaration_warnings(self.case(program, ["W0205 in sample.huros at line 1, column 10"]), self.hidden)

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
        self.assertEqual(generate.declaration_warnings(program, "sample.huros", self.hidden)[0], expected)

    def test_a_name_declared_in_a_body_needs_a_warning_at_one_of_its_places(self):
        program = "function main()\n    constant int1 = 1\n    print(\"{int1}\")\n"
        with self.assertRaises(generate.GenerationError):
            generate.check_declaration_warnings(self.case(program, []), self.hidden)
        with self.assertRaises(generate.GenerationError):
            generate.check_declaration_warnings(self.case(program, ["W0102 in sample.huros at line 2, column 5"]), self.hidden)
        generate.check_declaration_warnings(self.case(program, ["W0102 in sample.huros at line 2, column 14"]), self.hidden)

    def test_warnings_are_listed_in_the_order_of_their_positions(self):
        program = "function trap()\n    pass\n\nfunction assert()\n    pass\n"
        ordered = ["W0205 in sample.huros at line 1, column 10", "W0205 in sample.huros at line 4, column 10"]
        generate.check_declaration_warnings(self.case(program, ordered), self.hidden)
        with self.assertRaises(generate.GenerationError):
            generate.check_declaration_warnings(self.case(program, ordered[::-1]), self.hidden)


class CuratedInputTests(unittest.TestCase):
    def test_paths_must_stay_inside_the_case(self):
        self.assertEqual(generate.checked_relative_path("case", "package/source/main.huros"), "package/source/main.huros")
        for path in ("../outside.huros", "/absolute.huros", "", "package/../../outside"):
            with self.subTest(path=path), self.assertRaises(generate.GenerationError):
                generate.checked_relative_path("case", path)

    def test_overrides_set_warnings_and_nothing_else(self):
        case = generate.TestCase(identifier="sample-1", category="library", kind="check", milestone=5, title="", origin="")
        override = {"case": "library/sample-1", "reason": "an erratum", "compiler-warnings": ["W0205 in a.huros at line 1, column 1"]}
        generate.apply_overrides({"override": [override]}, [case])
        self.assertEqual(case.compiler_warnings, ["W0205 in a.huros at line 1, column 1"])
        with self.assertRaises(generate.GenerationError):
            generate.apply_overrides({"override": [{**override, "case": "library/missing"}]}, [case])
        with self.assertRaises(generate.GenerationError):
            generate.apply_overrides({"override": [{**override, "stdout": "x"}]}, [case])

    def test_the_content_hash_of_the_vector_of_section_8_11(self):
        files = {
            "huros.toml": b'[package]\nname = "hello"\nversion = "1.0.0"\n',
            "source/main.huros": b'function main()\n    print("hello")\n',
        }
        self.assertEqual(
            run.content_hash(files),
            "sha256:8f46a10da0417f288605f7d9b22dd26adb55fe21d0f121adac2dcb060bbcb44f",
        )


    def test_a_content_hash_leaves_out_what_section_8_11_and_erratum_e35_name(self):
        covered = ("huros.toml", "source/compiled/table.huros", "source/vendor/list.huros", "compiled", "data/gitattributes")
        left_out = (".git/config", "source/.git/config", "compiled/debug/hello", "vendor/alpha-1.0.0/huros.toml", ".gitattributes", "source/.gitattributes")
        for path in covered + left_out:
            with self.subTest(path=path):
                self.assertEqual(packages.is_hashed(PurePosixPath(path)), path in covered)


class RefusedEntryTests(unittest.TestCase):
    """The curated entries that the generator refuses, since the runner could not check what they state."""

    LOCK = 'content = "{content:alpha@1.0.0}"\ncontent = "{content:beta@2.0.0}"\n'
    RELEASES = {"alpha": {"1.0.0"}, "beta": {"2.0.0"}}
    PACKAGES = {"alpha@1.0.0", "beta@2.0.0"}

    def vendored(self, folders: dict[str, str]) -> dict[str, str]:
        return generate.vendored_folders({"id": "case", "vendored": folders}, self.LOCK, self.RELEASES, self.PACKAGES)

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
            with self.subTest(folders=folders), self.assertRaises(generate.GenerationError):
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
        self.assertEqual(generate.fetched_unchecked_lines({"id": "case", "unchecked": [item]}, lock, files), [expected])
        selected = lock.replace('commit = "', 'selected = "1.0.0"\ncommit = "')
        self.assertIn("alpha\t1.0.0\t", generate.fetched_unchecked_lines({"id": "case", "unchecked": [item]}, selected, files)[0])
        for change in ({"package": "beta@1.0.0"}, {"file": "source/main.huros"}, {"line": 1}, {"line": 0}, {"line": 9}):
            with self.subTest(change=change), self.assertRaises(generate.GenerationError):
                generate.fetched_unchecked_lines({"id": "case", "unchecked": [{**item, **change}]}, lock, files)

    def test_a_path_that_cannot_be_hashed_is_a_file_of_a_release_and_no_manifest(self):
        files = {"package/notes": "", "repositories/alpha/1.0.0/notes": "", "repositories/alpha/1.0.0/huros.toml": ""}
        entry = {"id": "case", "symbolic-links": ["repositories/alpha/1.0.0/notes"]}
        self.assertEqual(generate.unhashable_paths(entry, files), {"symbolic-links": ["repositories/alpha/1.0.0/notes"]})
        for field in generate.UNHASHABLE_PATH_FIELDS:
            for path in ("package/notes", "repositories/alpha/1.0.0/missing", "repositories/alpha/1.0.0/huros.toml"):
                with self.subTest(field=field, path=path), self.assertRaises(generate.GenerationError):
                    generate.unhashable_paths({"id": "case", field: [path]}, files)

    def test_only_a_program_that_runs_has_an_output_and_an_exit_status(self):
        entry = {
            "cycle": 1, "finding": 1, "summary": "A summary.", "rule": "Section 6.3: a rule.", "source": "main.huros",
            "program": "function main()\n    pass\n",
        }
        result = {"stdout": "line\n", "stdout-repeat": 3, "exit-status": 1, "stderr": "error: no input\n"}
        case = generate.counterexample_case({**entry, **result, "disposition": "run"}, "c01-f01", "here", {})
        self.assertEqual((case.stdout, case.extra["exit-status"], case.stderr_mode, case.stderr), ("line\nline\nline\n", 1, "exact", "error: no input\n"))
        self.assertEqual(set(result), set(generate.RUN_FIELDS))
        for name, value in result.items():
            with self.subTest(field=name), self.assertRaisesRegex(generate.GenerationError, "only a run case gives"):
                generate.counterexample_case({**entry, name: value, "disposition": "accepted"}, "c01-f01", "here", {})

    def test_the_manifest_of_section_8_9_is_not_given_by_its_case(self):
        block = generate.Block(
            language="toml", code="[package]\n", chapter="08-toolchain.md", line=1, section="8.9", heading="", title="", ordinal=1,
        )
        entry = {
            "id": "manifest-every-field", "category": "toolchain", "kind": "toolchain", "milestone": 8, "title": "A title",
            "origin": "here", "section": "8.9", "procedure": "manifest-reads", "files": {"package/huros.toml": "[package]\n"},
        }
        with self.assertRaisesRegex(generate.GenerationError, "gives the manifest that Section 8.9 gives"):
            generate.manifest_case(entry, [block])
        case = generate.manifest_case({**entry, "files": {"package/source/main.huros": "function main()\n    pass\n"}}, [block])
        self.assertEqual(case.files["package/huros.toml"], "[package]\n")


class GitSettingTests(unittest.TestCase):
    def test_the_line_ending_setting_follows_the_settings_that_the_environment_gives(self):
        alone = run.converting_line_endings({"PATH": "/bin"})
        self.assertEqual(alone, {"PATH": "/bin", "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.autocrlf", "GIT_CONFIG_VALUE_0": "true"})
        given = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.proxy", "GIT_CONFIG_VALUE_0": "proxy.invalid"}
        both = run.converting_line_endings(given)
        self.assertEqual({**both, "GIT_CONFIG_COUNT": "1"}, {**given, "GIT_CONFIG_KEY_1": "core.autocrlf", "GIT_CONFIG_VALUE_1": "true"})
        self.assertEqual(both["GIT_CONFIG_COUNT"], "2")

    def test_releases_are_ordered_by_the_numbers_of_their_versions(self):
        releases = [Path("alpha/1.10.0"), Path("alpha/1.2.0"), Path("alpha/0.9.0")]
        self.assertEqual([release.name for release in sorted(releases, key=packages.release_order)], ["0.9.0", "1.2.0", "1.10.0"])


class DiagnosticCheckTests(unittest.TestCase):
    WARNING = "warning W0205 in a.huros at line 1, column 10"

    def test_headers_details_and_blank_lines_are_diagnostics(self):
        stderr = f"{self.WARNING}\n  hides a prelude function\n\n     1 | function trap()\n"
        self.assertEqual(run.diagnostic_headers(stderr), [self.WARNING])
        self.assertEqual(run.diagnostic_headers(""), [])

    def test_any_other_line_is_not(self):
        self.assertIsNone(run.diagnostic_headers(f"{self.WARNING}\nstray text\n"))
        self.assertIsNone(run.diagnostic_headers(f"  indented first\n{self.WARNING}\n"))

    def test_accepted_programs_print_exactly_the_warnings_listed(self):
        case = {"compiler-warnings": ["W0205 in a.huros at line 1, column 10"]}
        run.expect_accepted(completed(stderr=f"{self.WARNING}\n  detail\n"), "huros check", case)
        with self.assertRaises(run.CaseFailure):
            run.expect_accepted(completed(stderr=f"{self.WARNING}\nnot a diagnostic\n"), "huros check", case)
        with self.assertRaises(run.CaseFailure):
            run.expect_accepted(completed(stderr=""), "huros check", case)
        with self.assertRaises(run.CaseFailure):
            run.expect_accepted(completed(returncode=1, stderr=f"{self.WARNING}\n"), "huros check", case)

    def test_the_first_error_names_the_code_and_the_file(self):
        stderr = "warning W0205 in a.huros at line 1, column 1\nerror H0206 in huros.toml at line 2, column 8\n"
        run.expect_first_error(stderr, "H0206", "huros.toml")
        with self.assertRaises(run.CaseFailure):
            run.expect_first_error(stderr, "H0206", "main.huros")


class OutputComparisonTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.directory = Path(self.folder.name)
        (self.directory / "expected.stdout").write_text("hello\n", encoding="utf-8")
        (self.directory / "expected.stderr").write_text("trap T0002 in a.huros at line 1, column 1, in function main\n", encoding="utf-8")

    def tearDown(self):
        self.folder.cleanup()

    def test_exact_standard_output(self):
        case = {"stdout": "exact", "stderr": "empty"}
        run.compare_output(case, self.directory, "hello\n", "")
        with self.assertRaises(run.CaseFailure):
            run.compare_output(case, self.directory, "hello", "")
        with self.assertRaises(run.CaseFailure):
            run.compare_output(case, self.directory, "hello\n", "noise\n")

    def test_a_prefix_of_standard_error(self):
        case = {"stdout": "any", "stderr": "prefix"}
        report = "trap T0002 in a.huros at line 1, column 1, in function main\n"
        run.compare_output(case, self.directory, "", report + "  backtrace\n")
        with self.assertRaises(run.CaseFailure):
            run.compare_output(case, self.directory, "", "trap T0003\n")

    def test_a_pattern_for_the_first_line_of_standard_error(self):
        case = {"stdout": "any", "stderr": "pattern", "stderr-pattern": generate.trap_report_pattern(NEGATION_REPORT, "negation.huros", "T0002")}
        run.compare_output(case, self.directory, "", "trap T0002 in negation.huros at line 2, column 5, in function flip\n  message\n")
        with self.assertRaises(run.CaseFailure):
            run.compare_output(case, self.directory, "", "trap T0002 in other.huros at line 2, column 5, in function flip\n")


class SelectionTests(unittest.TestCase):
    CONFIGURATION = {"targets": ["x86_64-unknown-linux-gnu"], "capabilities": ["hosted"]}

    def select(self, fields: dict, milestone: int = 10) -> tuple[bool, str]:
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder) / "toolchain" / "case"
            directory.mkdir(parents=True)
            write_test_toml(directory, fields)
            with mock.patch.object(run, "TESTS", Path(folder)):
                return run.selection(directory, milestone, self.CONFIGURATION, "")

    def test_cases_of_later_milestones_are_out_of_scope(self):
        self.assertEqual(self.select({"kind": "run", "milestone": 7}, milestone=6), (False, ""))

    def test_missing_targets_and_capabilities_skip_a_case(self):
        self.assertEqual(self.select({"kind": "run", "milestone": 1, "target": "thumbv7em-none-eabihf"}),
                         (True, "needs the target thumbv7em-none-eabihf"))
        self.assertEqual(self.select({"kind": "run", "milestone": 1, "requires": ["hosted", "threads"]}), (True, "needs threads"))

    def test_procedures_of_the_generator_skip_a_case_with_their_reason(self):
        in_scope, reason = self.select({"kind": "toolchain", "milestone": 8, "procedure": "lockfile-canonical"})
        self.assertTrue(in_scope)
        self.assertEqual(reason, run.GENERATOR_PROCEDURES["lockfile-canonical"])

    def test_a_case_that_can_run_has_no_reason(self):
        self.assertEqual(self.select({"kind": "run", "milestone": 1}), (True, ""))


class GeneratedSuiteTests(unittest.TestCase):
    def test_every_procedure_of_the_runner_has_a_package_to_work_on(self):
        cases = [test for test in (TESTS / "toolchain").rglob("test.toml")]
        procedures = 0
        for test in cases:
            case = tomllib.loads(test.read_text(encoding="utf-8"))
            if case.get("procedure") not in run.PROCEDURES:
                continue
            procedures += 1
            with self.subTest(case=str(test.parent.relative_to(TESTS))):
                self.assertEqual(case["source"], "package")
                self.assertTrue((test.parent / "package" / "huros.toml").is_file())
        self.assertGreater(procedures, 0)

    def test_every_procedure_named_by_a_case_is_known(self):
        for test in (TESTS / "toolchain").rglob("test.toml"):
            procedure = tomllib.loads(test.read_text(encoding="utf-8")).get("procedure")
            if procedure is not None:
                with self.subTest(case=str(test.parent.relative_to(TESTS))):
                    self.assertIn(procedure, {**run.PROCEDURES, **run.GENERATOR_PROCEDURES})


AUDIT_STAND_IN = """
    import hashlib, re, struct, tomllib

    manifest = tomllib.load(open("huros.toml", "rb"))
    (name, dependency), = manifest["dependencies"].items()
    root = os.path.normpath(dependency["path"])
    files = {}
    for folder, _, names in os.walk(root):
        for file in names:
            path = os.path.join(folder, file)
            files[os.path.relpath(path, root).replace(os.sep, "/")] = open(path, "rb").read()
    digest = hashlib.sha256()
    for path in sorted(files, key=str.encode):
        digest.update(path.encode() + b"\\0" + struct.pack("<Q", len(files[path])) + files[path])
    lines = []
    for path in sorted(files):
        for number, text in enumerate(files[path].decode().split("\\n"), 1):
            found = re.match(r' *unchecked "(.*)"$', text)
            if found:
                lines.append("\\t".join([name, "1.0.0", path, str(number), "unchecked block", "sha256:" + digest.hexdigest(), found.group(1)]))
    if sys.argv[1:4] == ["check", "--report", "unchecked"]:
        print("\\n".join(lines))
        sys.exit(0)
    assert sys.argv[1] == "compile", sys.argv
    audit = "sha256:" + hashlib.sha256("".join(line + "\\n" for line in lines).encode()).hexdigest()
    if dependency.get("audit", audit) != audit and not os.environ.get("IGNORE_AUDIT"):
        sys.stderr.write("error H0807 in huros.toml at line 6, column 9\\n")
        sys.exit(3)
"""


class StandInCompilerTests(unittest.TestCase):
    """The runner's procedures against a stand-in compiler."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def case_directory(self, fields: dict, files: dict[str, str]) -> Path:
        directory = self.root / "case"
        directory.mkdir()
        write_test_toml(directory, fields)
        for relative, content in files.items():
            (directory / relative).parent.mkdir(parents=True, exist_ok=True)
            (directory / relative).write_text(content, encoding="utf-8")
        return directory

    def compile_into_output_folder(self, program_body: str) -> Path:
        """A stand-in whose compile writes an executable Python script where Section 8.2 puts it."""
        return write_stand_in(self.root, f"""
            source = os.path.abspath(sys.argv[2])
            stem = os.path.basename(source)[:-len(".huros")]
            folder = os.path.join(os.path.dirname(source), "compiled", "x86_64-unknown-linux-gnu", "debug")
            os.makedirs(folder, exist_ok=True)
            executable = os.path.join(folder, stem)
            with open(executable, "w") as stream:
                stream.write("#!{sys.executable}\\n" + {program_body!r})
            os.chmod(executable, 0o755)
            """)

    def test_a_program_that_prints_the_expected_output_passes(self):
        compiler = self.compile_into_output_folder('print("hello")\n')
        directory = self.case_directory(
            {"kind": "run", "milestone": 1, "source": "main.huros", "stdout": "exact", "stderr": "empty"},
            {"main.huros": "function main()\n    print(\"hello\")\n", "expected.stdout": "hello\n"},
        )
        run.run_case(str(compiler), directory, HOST, None)

    def test_a_program_that_fails_gives_its_exit_status_and_its_line_exactly(self):
        directory = self.case_directory(
            {"kind": "run", "milestone": 6, "source": "main.huros", "stdout": "exact", "stderr": "exact", "exit-status": 1},
            {"main.huros": "function main()\n    pass\n", "expected.stdout": "", "expected.stderr": "error: no input\n"},
        )
        failing = 'import sys\nsys.stderr.write("error: no input\\n")\nsys.exit({status})\n'
        run.run_case(str(self.compile_into_output_folder(failing.format(status=1))), directory, HOST, None)
        with self.assertRaisesRegex(run.CaseFailure, "ended with exit status 0, expected exit status 1"):
            run.run_case(str(self.compile_into_output_folder(failing.format(status=0))), directory, HOST, None)
        (directory / "expected.stderr").write_text("error: no input", encoding="utf-8")
        with self.assertRaisesRegex(run.CaseFailure, "standard error differs"):
            run.run_case(str(self.compile_into_output_folder(failing.format(status=1))), directory, HOST, None)

    def test_a_trap_case_needs_the_abort_signal(self):
        aborting = self.compile_into_output_folder(
            'import os, sys\nsys.stderr.write("trap T0007 in a.huros at line 1, column 1, in function main\\n")\nsys.stderr.flush()\nos.abort()\n')
        directory = self.case_directory(
            {"kind": "trap", "milestone": 6, "source": "a.huros", "stdout": "any", "stderr": "pattern", "stderr-pattern": "^trap T0007 "},
            {"a.huros": "function main()\n    assert(false)\n"},
        )
        run.run_case(str(aborting), directory, HOST, None)
        exiting = self.compile_into_output_folder('import sys\nsys.exit(0)\n')
        with self.assertRaises(run.CaseFailure):
            run.run_case(str(exiting), directory, HOST, None)

    def test_report_checks_compares_the_report_and_allows_no_other_text(self):
        case = TESTS / "toolchain" / "report-checks"
        report = (case / "expected.stdout").read_text(encoding="utf-8")
        body = 'assert sys.argv[1:4] == ["check", "--report", "checks"], sys.argv\nsys.stdout.write({report!r})\nsys.stderr.write({noise!r})\n'
        run.run_case(str(write_stand_in(self.root, body.format(report=report, noise=""))), case, HOST, None)
        for changed, noise in ((report + "\n", ""), (report, "a note\n")):
            with self.subTest(changed=changed, noise=noise), self.assertRaises(run.CaseFailure):
                run.run_case(str(write_stand_in(self.root, body.format(report=changed, noise=noise))), case, HOST, None)

    def test_manifest_reads_leaves_only_the_dependencies_that_cannot_be_fetched(self):
        """A stand-in that looks for every file the manifest needs, before it looks for a dependency from git, finds them all."""
        body = """
            import tomllib
            assert sys.argv[1:3] == ["check", "--offline"], sys.argv
            with open("huros.toml", "rb") as stream:
                manifest = tomllib.load(stream)
            local = [dependency["path"] for dependency in manifest["dependencies"].values() if "path" in dependency]
            needed = ["source/main.huros", manifest["build"]["linkerscript"], *(os.path.join(path, "huros.toml") for path in local)]
            if not all(os.path.isfile(path) for path in needed):
                sys.stderr.write("error H1002 in huros.toml at line 1, column 1\\n")
                sys.exit(1)
            sys.stderr.write("error H1006 in huros.toml at line 1, column 1\\n")
            sys.exit({status})
            """
        case = TESTS / "toolchain" / "manifest-every-field"
        run.run_case(str(write_stand_in(self.root, body.replace("{status}", "3"))), case, HOST, None)
        with self.assertRaisesRegex(run.CaseFailure, "huros check --offline ended with exit status 1"):
            run.run_case(str(write_stand_in(self.root, body.replace("{status}", "1"))), case, HOST, None)

    def test_test_passes_needs_every_test_to_pass(self):
        case = TESTS / "toolchain" / "documentation-example-scope"
        body = 'assert sys.argv[1] == "test", sys.argv\nsys.exit({status})\n'
        run.run_case(str(write_stand_in(self.root, body.format(status=0))), case, HOST, None)
        with self.assertRaisesRegex(run.CaseFailure, "huros test ended with exit status 1"):
            run.run_case(str(write_stand_in(self.root, body.format(status=1))), case, HOST, None)

    def test_package_run_compares_the_output_of_huros_run(self):
        compiler = write_stand_in(self.root, """
            assert sys.argv[1:4] == ["run", "--profile", "custom"], sys.argv
            assert os.environ["HUROS_CACHE"].endswith("cache")
            print("checked 0")
            """)
        directory = self.case_directory(
            {"kind": "toolchain", "milestone": 8, "source": "package", "stdout": "exact", "procedure": "package-run", "profile": "custom"},
            {"package/huros.toml": "[package]\n", "expected.stdout": "checked 0\n"},
        )
        run.run_case(str(compiler), directory, HOST, None)
        (directory / "expected.stdout").write_text("checked 1\n", encoding="utf-8")
        with self.assertRaises(run.CaseFailure):
            run.run_case(str(compiler), directory, HOST, None)

    def resolver(self, *replacements: tuple[str, str]) -> str:
        """The stand-in resolver, with parts of its text replaced for a test that needs a wrong one."""
        script = RESOLVER.read_text(encoding="utf-8")
        for old, new in replacements:
            self.assertEqual(script.count(old), 1, old)
            script = script.replace(old, new)
        return str(write_executable(self.root, script))

    def test_the_content_hash_procedure_reads_the_hash_from_the_lockfile(self):
        case = TESTS / "toolchain" / "content-hash-vector"
        run.run_case(self.resolver(), case, HOST, None)
        with self.assertRaisesRegex(run.CaseFailure, "the lockfile records the content hashes"):
            run.run_case(self.resolver(("struct.pack(\"<Q\"", "struct.pack(\">Q\"")), case, HOST, None)

    def test_a_rejected_sample_passes_only_with_its_diagnostic_exactly(self):
        """The compiler's standard error must equal the Compiler diagnostic block, and nothing more."""
        case = next(
            test.parent for test in sorted((TESTS / "safety").glob("*/test.toml"))
            if tomllib.loads(test.read_text(encoding="utf-8"))["kind"] == "reject"
        )
        block = case / "expected.diagnostic"
        exact = write_stand_in(self.root, f"""
            sys.stderr.write(open({str(block)!r}, encoding="utf-8").read())
            sys.exit(1)
            """)
        run.run_case(str(exact), case, HOST, None)
        with_empty_line = write_stand_in(self.root, f"""
            sys.stderr.write(open({str(block)!r}, encoding="utf-8").read() + "\\n")
            sys.exit(1)
            """)
        with self.assertRaises(run.CaseFailure):
            run.run_case(str(with_empty_line), case, HOST, None)

    def test_every_fetch_case_passes_with_the_second_reading_of_the_rules(self):
        """The resolver, which shares no code with the runner, gives each case its lockfile, vendor folder and first error."""
        cases = [
            test.parent for test in sorted((TESTS / "toolchain").rglob("test.toml"))
            if tomllib.loads(test.read_text(encoding="utf-8")).get("procedure") == "fetch"
        ]
        self.assertGreaterEqual(len(cases), 6)
        for case in cases:
            with self.subTest(case=case.name):
                run.run_case(self.resolver(), case, HOST, None)

    def test_the_resolver_leaves_nothing_in_the_temporary_directory(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, {"TMPDIR": folder}):
            run.run_case(self.resolver(), TESTS / "toolchain" / "fetch-vendor", HOST, None)
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_the_fetch_procedure_refuses_another_selection(self):
        """Expecting gamma 1.0.0, which the rule that erratum E7 rules out selects, fails against a resolver of E7."""
        case = self.root / "selection"
        shutil.copytree(TESTS / "toolchain" / "fetch-selection-keeps-requests", case)
        lock = case / "expected.lock"
        text = lock.read_text(encoding="utf-8")
        forgetting = text.replace(
            'requested = "1.2"\nselected = "1.2.0"\ncommit = "{commit:gamma@1.2.0}"\ncontent = "{content:gamma@1.2.0}"',
            'requested = "1.0"\nselected = "1.0.0"\ncommit = "{commit:gamma@1.0.0}"\ncontent = "{content:gamma@1.0.0}"',
        )
        self.assertNotEqual(forgetting, text)
        lock.write_text(forgetting, encoding="utf-8")
        with self.assertRaisesRegex(run.CaseFailure, "the lockfile is not expected.lock"):
            run.run_case(self.resolver(), case, HOST, None)

    def test_the_fetch_procedure_checks_the_status_and_the_first_error(self):
        accepting = write_stand_in(self.root, "open('huros.lock', 'w').write('version = 1\\n')\n")
        for case in ("fetch-path-dependency-outside-repository", "fetch-symbolic-link", "fetch-undecodable-path"):
            with self.subTest(case=case), self.assertRaisesRegex(run.CaseFailure, "huros fetch ended with exit status 0"):
                run.run_case(str(accepting), TESTS / "toolchain" / case, HOST, None)
        refusal = 'if description.startswith(SYMBOLIC_LINK_MODE):\n                fail("{code}")'
        another_code = self.resolver((refusal.format(code="H1008"), refusal.format(code="H1003")))
        with self.assertRaisesRegex(run.CaseFailure, "the first error is not H1008"):
            run.run_case(another_code, TESTS / "toolchain" / "fetch-symbolic-link", HOST, None)

    def test_the_fetch_procedure_finds_each_fault_in_a_vendor_folder(self):
        case = TESTS / "toolchain" / "fetch-vendor"
        attributes = '(VENDOR / ".gitattributes").write_bytes(b"* -text -filter -ident -working-tree-encoding\\n")'
        faults = {
            "files with the line endings of a checkout": (
                ('"cat-file", "blob"', '"cat-file", "--filters"'), "the lockfile is not expected.lock"),
            "the attributes files of packages in their hashes": (
                ('name != ".gitattributes" and ', ""), "the lockfile is not expected.lock"),
            "the attributes files of packages beside its own": (
                (attributes, attributes + '\n    (VENDOR / "tagged-v2.0.0" / ".gitattributes").write_bytes(b"* text=auto\\n")'),
                "holds the attributes files .gitattributes, tagged-v2.0.0/.gitattributes"),
            "no attributes file": ((attributes, "pass"), "the vendor folder holds branched-"),
            "an attributes file that leaves filters on": (("* -text -filter ", "* -text "), "does not hold the line of Section 8.11"),
            "a folder named by the branch": (('lock.get("tag") or', 'lock.get("tag") or lock.get("branch") or'), "the vendor folder holds .*branched-main"),
            "files other than the package's": (("destination.write_bytes(content)", 'destination.write_bytes(content + b"\\n")'), "have the content hash"),
            "a build that verifies nothing": (('fail("H1005")', "pass"), "huros compile after a vendored file changed ended with exit status 0"),
            "a build that needs the repositories": (
                ("        verify_vendor_folder()\n", "        fetch(vendor=False)\n"), "huros compile from the vendor folder ended with exit status 1"),
        }
        for fault, (replacement, reason) in faults.items():
            with self.subTest(fault=fault), self.assertRaisesRegex(run.CaseFailure, reason):
                run.run_case(self.resolver(replacement), case, HOST, None)

    def test_the_fetch_procedure_finds_each_fault_in_the_unchecked_report(self):
        case = TESTS / "toolchain" / "fetch-unchecked-versions"
        line = 'print("\\t".join((name, version, path, str(line), "unchecked block", content, reason)))'
        faults = {
            "the version of the manifest for a commit": (
                ('.get("selected", package.lock["commit"])', '.get("selected", package.manifest["package"]["version"])'), "has another version"),
            "the commit of a selected release": (('package.lock.get("selected", package.lock["commit"])', 'package.lock["commit"]'), "has another version"),
            "a hash other than the lockfile's": ((line, line.replace("content, ", '"sha256:" + 64 * "0", ')), "has another content hash"),
            "a line without its kind": ((line, line.replace('"unchecked block", ', "")), "has 6 fields"),
            "another order": (("in sorted(items):", "in sorted(items, reverse=True):"), "has another package"),
            "no items": (("in sorted(items):", "in []:"), "has 1 lines, expected 4"),
        }
        for fault, (replacement, reason) in faults.items():
            with self.subTest(fault=fault), self.assertRaisesRegex(run.CaseFailure, reason):
                run.run_case(self.resolver(replacement), case, HOST, None)

    def test_the_audit_procedure_needs_h0807_after_the_dependency_changes(self):
        case = TESTS / "toolchain" / "audit-covers-the-whole-package"
        run.run_case(str(write_stand_in(self.root, AUDIT_STAND_IN)), case, HOST, None)
        with mock.patch.dict(os.environ, {"IGNORE_AUDIT": "1"}):
            with self.assertRaises(run.CaseFailure):
                run.run_case(str(write_stand_in(self.root, AUDIT_STAND_IN)), case, HOST, None)
        unescaped = AUDIT_STAND_IN.replace("found.group(1)]", "found.group(1).replace('\\\\t', '\\t')]")
        self.assertNotEqual(unescaped, AUDIT_STAND_IN)
        with self.assertRaises(run.CaseFailure):
            run.run_case(str(write_stand_in(self.root, unescaped)), case, HOST, None)

    def test_an_unknown_procedure_fails(self):
        directory = self.case_directory({"kind": "toolchain", "milestone": 8, "source": "package", "procedure": "unknown"},
                                        {"package/huros.toml": "[package]\n"})
        with self.assertRaises(run.CaseFailure):
            run.run_case(str(write_stand_in(self.root, "pass\n")), directory, HOST, None)


if __name__ == "__main__":
    unittest.main()
