"""
Unit tests of the commands that the runner of the conformance suite runs, tests/commands.py,
and of what it expects of the text they write, tests/expectations.py.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))

import commands  # noqa: E402
import expectations  # noqa: E402


def completed(returncode: int = 0, stdout: str = "", stderr: str = "") -> subprocess.CompletedProcess:
    return subprocess.CompletedProcess([], returncode, stdout.encode(), stderr.encode())


class CommandTests(unittest.TestCase):
    ECHO = "import sys; sys.stdout.write(sys.stdin.read())"

    def test_a_command_that_does_not_end_in_time_or_cannot_be_run_fails_its_case(self):
        waiting = [sys.executable, "-c", "import time; time.sleep(600)"]
        with self.assertRaisesRegex(commands.CaseFailure, f"^timed out after 0 s: {sys.executable} -c import time"):
            commands.execute(waiting, TESTS, 0)
        with self.assertRaisesRegex(commands.CaseFailure, "^cannot run /missing/huros: .*No such file"):
            commands.execute(["/missing/huros", "check"], TESTS, commands.RUN_TIMEOUT_SECONDS)

    def test_a_command_reads_the_input_given_to_it_and_never_that_of_the_runner(self):
        given = commands.execute([sys.executable, "-c", self.ECHO], TESTS, commands.RUN_TIMEOUT_SECONDS, standard_input=b"given")
        self.assertEqual(given.stdout, b"given")
        script = f"""
import pathlib, sys, commands
echo = commands.execute([sys.executable, "-c", {self.ECHO!r}], pathlib.Path(), commands.RUN_TIMEOUT_SECONDS)
sys.stdout.write(f"read {{len(echo.stdout)}} bytes")
"""
        runner = subprocess.run([sys.executable, "-c", script], cwd=TESTS, input=b"typed", capture_output=True, check=True)
        self.assertEqual(runner.stdout, b"read 0 bytes")

    def test_a_status_is_an_exit_status_or_a_signal_with_its_name_or_number(self):
        for status, description in ((0, "exit status 0"), (134, "exit status 134"), (-6, "signal SIGABRT"), (-200, "signal 200")):
            with self.subTest(status=status):
                self.assertEqual(commands.describe_status(status), description)

    def test_another_status_fails_the_case_with_standard_error_in_its_details(self):
        commands.expect_status(completed(returncode=3), "huros fetch", 3)
        with self.assertRaises(commands.CaseFailure) as failed:
            commands.expect_status(completed(returncode=1, stderr="error H1006\n"), "huros fetch", 3)
        self.assertEqual(str(failed.exception), "huros fetch ended with exit status 1, expected exit status 3")
        self.assertEqual(failed.exception.details, "error H1006\n")

    def test_output_that_is_not_utf_8_fails_its_case(self):
        self.assertEqual(commands.decode("é".encode("utf-8"), "standard output"), "é")
        with self.assertRaisesRegex(commands.CaseFailure, "^standard output is not valid UTF-8$"):
            commands.decode(b"\xff", "standard output")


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
        with self.assertRaisesRegex(commands.CaseFailure, "^the first error is not H0206 in main.huros$"):
            expectations.expect_first_error(stderr, "H0206", "main.huros")

    def test_the_first_error_is_at_the_position_that_the_errata_give(self):
        stderr = "error H0002 in a.huros at line 2, column 1\nerror H0002 in a.huros at line 2, column 11\n"
        expectations.expect_first_error(stderr, "H0002", "a.huros", "line 2, column 1")
        for position in ("line 2, column 11", "line 2, column 2", "line 3, column 1"):
            message = f"^the first error is not H0002 in a.huros at {position}$"
            with self.subTest(position=position), self.assertRaisesRegex(commands.CaseFailure, message):
                expectations.expect_first_error(stderr, "H0002", "a.huros", position)

    def test_the_first_error_may_be_in_a_file_without_a_name_of_its_own(self):
        stderr = "error H1008 in /cache/3f/huros.toml at line 2, column 8\nerror H1005 in huros.toml at line 1, column 1\n"
        expectations.expect_first_error(stderr, "H1008", None)
        with self.assertRaisesRegex(commands.CaseFailure, "^the first error is not H1005$"):
            expectations.expect_first_error(stderr, "H1005", None)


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

    def test_the_details_of_a_difference_are_its_lines(self):
        with self.assertRaises(commands.CaseFailure) as failed:
            expectations.compare_output({"stdout": "exact"}, self.directory, "hello\nworld\n", "")
        difference = "--- expected standard output\n+++ actual standard output\n@@ -1 +1,2 @@\n hello\n+world\n"
        self.assertEqual(failed.exception.details, difference)

    def test_the_line_ends_of_an_expected_text_count(self):
        (self.directory / "expected.stdout").write_bytes(b"hello\r\n")
        expectations.compare_output({"stdout": "exact"}, self.directory, "hello\r\n", "")
        with self.assertRaises(commands.CaseFailure):
            expectations.compare_output({"stdout": "exact"}, self.directory, "hello\n", "")

    def test_a_missing_expected_text_is_an_error_and_not_an_empty_one(self):
        (self.directory / "expected.stdout").unlink()
        with self.assertRaises(FileNotFoundError):
            expectations.compare_output({"stdout": "exact"}, self.directory, "", "")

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

    def test_a_text_in_the_lines_after_the_first_of_standard_error(self):
        case = {"stdout": "any", "stderr": "pattern", "stderr-pattern": "^trap T0009 ", "stderr-text": "stopped"}
        expectations.compare_output(case, self.directory, "", "trap T0009 in a.huros\n  stopped on purpose\n")
        for report in ("trap T0009 stopped\n", "trap T0009 in a.huros\n  message\n", "trap T0009 in a.huros"):
            with self.subTest(report=report), self.assertRaisesRegex(commands.CaseFailure, "after the first do not hold 'stopped'$"):
                expectations.compare_output(case, self.directory, "", report)


if __name__ == "__main__":
    unittest.main()
