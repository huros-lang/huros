"""
Unit tests of the conformance suite's scripts, tests/generate.py and tests/run.py.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_scripts.py"

The runner's tests use a stand-in compiler, a Python script written into a temporary
folder, so they need no Huros compiler.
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
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))

import generate  # noqa: E402
import run  # noqa: E402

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


def write_stand_in(folder: Path, body: str) -> Path:
    """A stand-in compiler: an executable Python script whose body receives sys.argv."""
    path = folder / "stand-in-huros"
    path.write_text(f"#!{sys.executable}\nimport os, sys\n" + textwrap.dedent(body), encoding="utf-8")
    path.chmod(0o755)
    return path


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
                self.assertEqual(generate.review_log_findings(), {(1, 1), (1, 2), (2, 1)})

    def test_a_log_without_findings_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / "review-log.md"
            log.write_text("# Review log\n", encoding="utf-8")
            with mock.patch.object(generate, "REVIEW_LOG", log), self.assertRaises(generate.GenerationError):
                generate.review_log_findings()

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


FETCH_STAND_IN = """
    import hashlib, struct, subprocess, tempfile, tomllib

    def git(*arguments):
        return subprocess.run(["git", *arguments], capture_output=True, check=True, text=True).stdout

    def version(text):
        numbers = [int(part) for part in text.split(".")]
        return tuple(numbers + [0] * (3 - len(numbers)))

    def line(numbers):
        return ".".join(str(number) for number in (numbers[:1] if numbers[0] else numbers[:2]))

    def releases(url):
        found = {}
        for listed in git("ls-remote", "--tags", url).splitlines():
            commit, reference = listed.split("\\t")
            found[version(reference.removeprefix("refs/tags/v"))] = commit
        return found

    checkouts = {}

    def checkout(url, commit):
        if (url, commit) not in checkouts:
            folder = tempfile.mkdtemp()
            git("clone", "--quiet", url, folder)
            git("-C", folder, "checkout", "--quiet", commit)
            checkouts[(url, commit)] = folder
        return checkouts[(url, commit)]

    def content(folder, directory):
        digest = hashlib.sha256()
        prefix = directory + "/" if directory else ""
        listed = git("-C", folder, "ls-files", "-z").split("\\0")
        for path in sorted((item for item in listed if item and item.startswith(prefix)), key=str.encode):
            data = open(os.path.join(folder, path), "rb").read()
            relative = path[len(prefix):].encode()
            digest.update(relative + b"\\0" + struct.pack("<Q", len(data)) + data)
        return "sha256:" + digest.hexdigest()

    def manifest(folder, directory):
        with open(os.path.join(folder, directory, "huros.toml"), "rb") as stream:
            return tomllib.load(stream)

    # Erratum E7: the least fixed point of the requests, which keep counting once made.
    minimums, entries, pending = {}, {}, [("", tomllib.load(open("huros.toml", "rb")))]
    while pending:
        url, read = pending.pop()
        for request in read.get("dependencies", {}).values():
            if "git" not in request:
                continue
            key = (request["git"], request.get("directory", ""))
            requested = (version(request["version"]), request["version"])
            minimums[key] = max(minimums.get(key, requested), requested)
        for (url, directory), (minimum, requested) in list(minimums.items()):
            chosen = min(number for number in releases(url) if number >= minimum and line(number) == line(minimum))
            commit = releases(url)[chosen]
            if entries.get((url, directory), {}).get("commit") == commit:
                continue
            folder = checkout(url, commit)
            found = manifest(folder, directory)
            entries[(url, directory)] = {
                "name": found["package"]["name"], "source": "git+" + url, "directory": directory,
                "line": line(version(found["package"]["version"])), "requested": requested,
                "selected": ".".join(map(str, chosen)), "commit": commit, "content": content(folder, directory),
            }
            pending.append((url, found))
            # Erratum E8: a path dependency names a directory of the same repository at the same commit.
            for dependency in found.get("dependencies", {}).values():
                if "path" not in dependency:
                    continue
                inner = os.path.normpath(os.path.join(directory, dependency["path"]))
                if inner.startswith(".."):
                    sys.stderr.write("error H1003 in huros.toml at line 6, column 10\\n")
                    sys.exit(3)
                inner_manifest = manifest(folder, inner)
                entries[(url, inner)] = {
                    "name": inner_manifest["package"]["name"], "source": "git+" + url, "directory": inner,
                    "line": line(version(inner_manifest["package"]["version"])), "commit": commit,
                    "content": content(folder, inner),
                }
    order = sorted(entries.values(), key=lambda entry: (entry["source"].encode(), bool(entry["directory"]), entry["directory"].encode(), entry["line"].encode()))
    text = "# Written by huros fetch. Edit the manifest instead of this file.\\nversion = 1\\n"
    for entry in order:
        text += "\\n[[package]]\\n"
        for field in ("name", "source", "directory", "line", "requested", "selected", "commit", "content"):
            if entry.get(field):
                text += f'{field} = "{entry[field]}"\\n'
    open("huros.lock", "w").write(text)
"""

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
        run.run_case(str(compiler), directory, "x86_64-unknown-linux-gnu", None)

    def test_a_trap_case_needs_the_abort_signal(self):
        aborting = self.compile_into_output_folder(
            'import os, sys\nsys.stderr.write("trap T0007 in a.huros at line 1, column 1, in function main\\n")\nsys.stderr.flush()\nos.abort()\n')
        directory = self.case_directory(
            {"kind": "trap", "milestone": 6, "source": "a.huros", "stdout": "any", "stderr": "pattern", "stderr-pattern": "^trap T0007 "},
            {"a.huros": "function main()\n    assert(false)\n"},
        )
        run.run_case(str(aborting), directory, "x86_64-unknown-linux-gnu", None)
        exiting = self.compile_into_output_folder('import sys\nsys.exit(0)\n')
        with self.assertRaises(run.CaseFailure):
            run.run_case(str(exiting), directory, "x86_64-unknown-linux-gnu", None)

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
        run.run_case(str(compiler), directory, "x86_64-unknown-linux-gnu", None)
        (directory / "expected.stdout").write_text("checked 1\n", encoding="utf-8")
        with self.assertRaises(run.CaseFailure):
            run.run_case(str(compiler), directory, "x86_64-unknown-linux-gnu", None)

    def test_the_content_hash_procedure_reads_the_hash_from_the_lockfile(self):
        """A stand-in fetch clones the dependency at its commit and hashes it as Section 8.11 states."""
        compiler = write_stand_in(self.root, """
            import hashlib, struct, subprocess, tempfile, tomllib
            assert sys.argv[1] == "fetch", sys.argv
            with open("huros.toml", "rb") as stream:
                (name, dependency), = tomllib.load(stream)["dependencies"].items()
            with tempfile.TemporaryDirectory() as folder:
                subprocess.run(["git", "clone", "--quiet", dependency["git"], folder], check=True)
                subprocess.run(["git", "-C", folder, "checkout", "--quiet", dependency["commit"]], check=True)
                listed = subprocess.run(["git", "-C", folder, "ls-files", "-z"], capture_output=True, check=True).stdout
                digest = hashlib.sha256()
                for path in sorted(item for item in listed.split(b"\\0") if item):
                    with open(os.path.join(folder, path.decode()), "rb") as stream:
                        content = stream.read()
                    digest.update(path + b"\\0" + struct.pack("<Q", len(content)) + content)
            with open("huros.lock", "w") as stream:
                stream.write(f'version = 1\\n\\n[[package]]\\nname = "{name}"\\ncontent = "sha256:{digest.hexdigest()}"\\n')
            """)
        case = TESTS / "toolchain" / "content-hash-vector"
        run.run_case(str(compiler), case, "x86_64-unknown-linux-gnu", None)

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
        run.run_case(str(exact), case, "x86_64-unknown-linux-gnu", None)
        with_empty_line = write_stand_in(self.root, f"""
            sys.stderr.write(open({str(block)!r}, encoding="utf-8").read() + "\\n")
            sys.exit(1)
            """)
        with self.assertRaises(run.CaseFailure):
            run.run_case(str(with_empty_line), case, "x86_64-unknown-linux-gnu", None)

    def test_the_fetch_procedure_compares_the_lockfile_byte_for_byte(self):
        """A stand-in that resolves as errata E7 and E8 state writes exactly the expected lockfiles."""
        compiler = write_stand_in(self.root, FETCH_STAND_IN)
        for case in ("fetch-selection-keeps-requests", "fetch-path-dependency-in-repository"):
            with self.subTest(case=case):
                run.run_case(str(compiler), TESTS / "toolchain" / case, "x86_64-unknown-linux-gnu", None)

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
        with self.assertRaises(run.CaseFailure):
            run.run_case(str(write_stand_in(self.root, FETCH_STAND_IN)), case, "x86_64-unknown-linux-gnu", None)

    def test_the_fetch_procedure_checks_the_status_and_the_first_error(self):
        compiler = write_stand_in(self.root, FETCH_STAND_IN)
        run.run_case(str(compiler), TESTS / "toolchain" / "fetch-path-dependency-outside-repository", "x86_64-unknown-linux-gnu", None)
        accepting = write_stand_in(self.root, "open('huros.lock', 'w').write('version = 1\\n')\n")
        with self.assertRaises(run.CaseFailure):
            run.run_case(str(accepting), TESTS / "toolchain" / "fetch-path-dependency-outside-repository", "x86_64-unknown-linux-gnu", None)

    def test_the_audit_procedure_needs_h0807_after_the_dependency_changes(self):
        case = TESTS / "toolchain" / "audit-covers-the-whole-package"
        run.run_case(str(write_stand_in(self.root, AUDIT_STAND_IN)), case, "x86_64-unknown-linux-gnu", None)
        with mock.patch.dict(os.environ, {"IGNORE_AUDIT": "1"}):
            with self.assertRaises(run.CaseFailure):
                run.run_case(str(write_stand_in(self.root, AUDIT_STAND_IN)), case, "x86_64-unknown-linux-gnu", None)
        unescaped = AUDIT_STAND_IN.replace("found.group(1)]", "found.group(1).replace('\\\\t', '\\t')]")
        self.assertNotEqual(unescaped, AUDIT_STAND_IN)
        with self.assertRaises(run.CaseFailure):
            run.run_case(str(write_stand_in(self.root, unescaped)), case, "x86_64-unknown-linux-gnu", None)

    def test_an_unknown_procedure_fails(self):
        directory = self.case_directory({"kind": "toolchain", "milestone": 8, "source": "package", "procedure": "unknown"},
                                        {"package/huros.toml": "[package]\n"})
        with self.assertRaises(run.CaseFailure):
            run.run_case(str(write_stand_in(self.root, "pass\n")), directory, "x86_64-unknown-linux-gnu", None)


if __name__ == "__main__":
    unittest.main()
