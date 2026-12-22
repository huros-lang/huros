"""
Unit tests of the runner of the conformance suite, tests/run.py: the checks of what a
compiler and a program write, the selection of cases, and the cases of programs, against a
stand-in compiler. tests/test_procedures.py tests the toolchain procedures.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))

import commands  # noqa: E402
import expectations  # noqa: E402
import procedures  # noqa: E402
import run  # noqa: E402
from stand_in_compiler import HOST, StandInCompilerCase, write_stand_in, write_test_toml  # noqa: E402


def completed(returncode: int = 0, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], returncode, stdout.encode(), stderr.encode())


class DiagnosticCheckTests(unittest.TestCase):
    WARNING = "warning W0205 in a.huros at line 1, column 10"

    def test_headers_details_and_blank_lines_are_diagnostics(self):
        stderr = f"{self.WARNING}\n  hides a prelude function\n\n     1 | function trap()\n"
        self.assertEqual(expectations.diagnostic_headers(stderr), [self.WARNING])
        self.assertEqual(expectations.diagnostic_headers(""), [])

    def test_any_other_line_is_not(self):
        self.assertIsNone(expectations.diagnostic_headers(f"{self.WARNING}\nstray text\n"))
        self.assertIsNone(expectations.diagnostic_headers(f"  indented first\n{self.WARNING}\n"))

    def test_accepted_programs_print_exactly_the_warnings_listed(self):
        case = {"compiler-warnings": ["W0205 in a.huros at line 1, column 10"]}
        expectations.expect_accepted(completed(stderr=f"{self.WARNING}\n  detail\n"), "huros check", case)
        with self.assertRaises(commands.CaseFailure):
            expectations.expect_accepted(completed(stderr=f"{self.WARNING}\nnot a diagnostic\n"), "huros check", case)
        with self.assertRaises(commands.CaseFailure):
            expectations.expect_accepted(completed(stderr=""), "huros check", case)
        with self.assertRaises(commands.CaseFailure):
            expectations.expect_accepted(completed(returncode=1, stderr=f"{self.WARNING}\n"), "huros check", case)

    def test_the_first_error_names_the_code_and_the_file(self):
        stderr = "warning W0205 in a.huros at line 1, column 1\nerror H0206 in huros.toml at line 2, column 8\n"
        expectations.expect_first_error(stderr, "H0206", "huros.toml")
        with self.assertRaises(commands.CaseFailure):
            expectations.expect_first_error(stderr, "H0206", "main.huros")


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
        expectations.compare_output(case, self.directory, "hello\n", "")
        with self.assertRaises(commands.CaseFailure):
            expectations.compare_output(case, self.directory, "hello", "")
        with self.assertRaises(commands.CaseFailure):
            expectations.compare_output(case, self.directory, "hello\n", "noise\n")

    def test_a_prefix_of_standard_error(self):
        case = {"stdout": "any", "stderr": "prefix"}
        report = "trap T0002 in a.huros at line 1, column 1, in function main\n"
        expectations.compare_output(case, self.directory, "", report + "  backtrace\n")
        with self.assertRaises(commands.CaseFailure):
            expectations.compare_output(case, self.directory, "", "trap T0003\n")

    def test_a_pattern_for_the_first_line_of_standard_error(self):
        case = {"stdout": "any", "stderr": "pattern", "stderr-pattern": r"^trap T0002 in negation\.huros at line 2, column [0-9]+, in function flip$"}
        expectations.compare_output(case, self.directory, "", "trap T0002 in negation.huros at line 2, column 5, in function flip\n  message\n")
        with self.assertRaises(commands.CaseFailure):
            expectations.compare_output(case, self.directory, "", "trap T0002 in other.huros at line 2, column 5, in function flip\n")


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
        self.assertEqual(reason, procedures.GENERATOR_PROCEDURES["lockfile-canonical"])

    def test_a_case_that_can_run_has_no_reason(self):
        self.assertEqual(self.select({"kind": "run", "milestone": 1}), (True, ""))


class ProgramTests(StandInCompilerCase):
    """The cases of programs, which the runner compiles and runs, or expects the compiler to reject."""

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
        with self.assertRaisesRegex(commands.CaseFailure, "ended with exit status 0, expected exit status 1"):
            run.run_case(str(self.compile_into_output_folder(failing.format(status=0))), directory, HOST, None)
        (directory / "expected.stderr").write_text("error: no input", encoding="utf-8")
        with self.assertRaisesRegex(commands.CaseFailure, "standard error differs"):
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
        with self.assertRaises(commands.CaseFailure):
            run.run_case(str(exiting), directory, HOST, None)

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
        with self.assertRaises(commands.CaseFailure):
            run.run_case(str(with_empty_line), case, HOST, None)


if __name__ == "__main__":
    unittest.main()
