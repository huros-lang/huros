"""
Unit tests of the runner of the conformance suite, tests/run.py: the checks of what a
compiler and a program write, the selection of cases, and the cases of programs and the
command line of the runner, against a stand-in compiler. tests/test_procedures.py and
tests/test_command_procedures.py test the toolchain procedures.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import contextlib
import io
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

    def test_a_case_for_a_target_of_the_configuration_can_run(self):
        self.assertEqual(self.select({"kind": "run", "milestone": 1, "target": "x86_64-unknown-linux-gnu", "requires": ["hosted"]}), (True, ""))

    def test_procedures_of_the_generator_skip_a_case_with_their_reason(self):
        in_scope, reason = self.select({"kind": "toolchain", "milestone": 8, "procedure": "lockfile-canonical"})
        self.assertTrue(in_scope)
        self.assertEqual(reason, procedures.GENERATOR_PROCEDURES["lockfile-canonical"])

    def test_a_case_that_can_run_has_no_reason(self):
        self.assertEqual(self.select({"kind": "run", "milestone": 1}), (True, ""))


class ProgramTests(StandInCompilerCase):
    """The cases of programs, which the runner compiles and runs, or expects the compiler to reject."""

    def compile_into_output_folder(self, program_body: str) -> Path:
        """
        A stand-in whose compile writes an executable Python script where Section 8.2 puts it: in
        the folder of a source file, or in a package's own, under the name of the file or package.
        """
        return write_stand_in(self.root, f"""
            import tomllib
            source = os.path.abspath(sys.argv[2])
            if os.path.isdir(source):
                with open(os.path.join(source, "huros.toml"), "rb") as stream:
                    source_root, name = source, tomllib.load(stream)["package"]["name"]
            else:
                source_root, name = os.path.dirname(source), os.path.basename(source)[:-len(".huros")]
            folder = os.path.join(source_root, "compiled", "x86_64-unknown-linux-gnu", "debug")
            os.makedirs(folder, exist_ok=True)
            executable = os.path.join(folder, name)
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

    def test_the_program_of_a_package_has_the_name_of_the_package(self):
        directory = self.case_directory(
            {"kind": "run", "milestone": 7, "source": "package", "stdout": "exact", "stderr": "empty"},
            {"package/huros.toml": '[package]\nname = "greeter"\n', "package/source/main.huros": "", "expected.stdout": "hello\n"},
        )
        run.run_case(str(self.compile_into_output_folder('print("hello")\n')), directory, HOST, None)

    def test_an_accepted_program_needs_a_compiler_that_succeeds_and_prints_only_the_listed_warnings(self):
        directory = self.case_directory({"kind": "check", "milestone": 1, "source": "main.huros"}, {"main.huros": ""})
        for kind, command in (("check", "check"), ("run", "compile"), ("trap", "compile")):
            write_test_toml(directory, {"kind": kind, "milestone": 1, "source": "main.huros"})
            for body, reason in (
                ("sys.exit(1)", f"huros {command} ended with exit status 1, expected exit status 0"),
                ("sys.stderr.write('warning W0901 in main.huros at line 1, column 1\\n')", f"huros {command} printed the diagnostics .*W0901"),
            ):
                with self.subTest(kind=kind, reason=reason), self.assertRaisesRegex(commands.CaseFailure, reason):
                    run.run_case(str(write_stand_in(self.root, body)), directory, HOST, None)

    def test_a_program_without_a_stated_exit_status_ends_with_status_0(self):
        directory = self.case_directory({"kind": "run", "milestone": 6, "source": "main.huros"}, {"main.huros": ""})
        with self.assertRaisesRegex(commands.CaseFailure, "the program ended with exit status 3, expected exit status 0"):
            run.run_case(str(self.compile_into_output_folder("import sys\nsys.exit(3)\n")), directory, HOST, None)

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
        report = 'import os, signal, sys\nsys.stderr.write("trap T0007 in a.huros at line 1, column 1, in function main\\n")\nsys.stderr.flush()\n'
        for ending, status in (("sys.exit(0)", "exit status 0"), ("sys.exit(134)", "exit status 134"),
                               ("os.kill(os.getpid(), signal.SIGTERM)", "signal SIGTERM")):
            with self.subTest(status=status), self.assertRaisesRegex(commands.CaseFailure, f"ended with {status}, expected the abort signal"):
                run.run_case(str(self.compile_into_output_folder(f"{report}{ending}\n")), directory, HOST, None)

    def test_a_program_needs_an_executable_where_section_8_2_puts_it(self):
        directory = self.case_directory({"kind": "run", "milestone": 1, "source": "main.huros"}, {"main.huros": ""})
        with self.assertRaisesRegex(commands.CaseFailure, "wrote no executable at compiled/x86_64-unknown-linux-gnu/debug/main"):
            run.run_case(str(write_stand_in(self.root, "sys.exit(0)\n")), directory, HOST, None)

    def rejecting(self, command: str, header: str) -> str:
        """A stand-in that accepts every command but one, which it ends with this error."""
        return str(write_stand_in(self.root, f"""
            if sys.argv[1] == {command!r}:
                sys.stderr.write("error {header}\\n  the message\\n")
                sys.exit(1)
            """))

    def test_a_rejected_program_is_given_to_the_command_that_its_case_names(self):
        directory = self.case_directory({"kind": "reject-code", "milestone": 5, "source": "main.huros", "code": "H0812"}, {"main.huros": ""})
        header = "H0812 in main.huros at line 1, column 1"
        run.run_case(self.rejecting("check", header), directory, HOST, None)
        with self.assertRaisesRegex(commands.CaseFailure, "huros check ended with exit status 0, expected exit status 1"):
            run.run_case(self.rejecting("compile", header), directory, HOST, None)
        write_test_toml(directory, {"kind": "reject-code", "milestone": 5, "source": "main.huros", "code": "H0812", "command": "compile"})
        run.run_case(self.rejecting("compile", header), directory, HOST, None)
        with self.assertRaisesRegex(commands.CaseFailure, "huros compile ended with exit status 0, expected exit status 1"):
            run.run_case(self.rejecting("check", header), directory, HOST, None)

    def test_the_error_of_a_package_is_in_the_file_that_its_case_names(self):
        fields = {"kind": "reject-code", "milestone": 8, "source": "package", "code": "H0302", "file": "library.huros"}
        directory = self.case_directory(fields, {"package/huros.toml": "", "package/source/library.huros": ""})
        run.run_case(self.rejecting("check", "H0302 in library.huros at line 1, column 1"), directory, HOST, None)
        for header in ("H0302 in main.huros at line 1, column 1", "H0301 in library.huros at line 1, column 1"):
            with self.subTest(header=header), self.assertRaisesRegex(commands.CaseFailure, "the first error is not H0302 in library.huros"):
                run.run_case(self.rejecting("check", header), directory, HOST, None)

    def test_a_case_of_an_unknown_kind_fails(self):
        directory = self.case_directory({"kind": "unknown", "milestone": 1, "source": "main.huros"}, {"main.huros": ""})
        with self.assertRaisesRegex(commands.CaseFailure, "no procedure for cases of kind 'unknown'"):
            run.run_case(str(write_stand_in(self.root, "sys.exit(0)\n")), directory, HOST, None)

    def test_the_work_directory_of_a_case_holds_its_sources_and_is_removed_or_kept(self):
        """The compiler sees the sources without the expectations, and what it leaves is kept only on request."""
        listing = self.root / "listing"
        compiler = str(write_stand_in(self.root, f"""
            with open({str(listing)!r}, "w") as stream:
                stream.write(" ".join([os.getcwd(), *sorted(os.listdir("."))]))
            open("written", "w").close()
            os.symlink("nowhere", "dangling")
            """))
        files = {"main.huros": "", "expected.stdout": "", "data/deep/expected.stdout": "", "data/test.toml": ""}
        directory = self.case_directory({"kind": "check", "milestone": 1, "source": "main.huros"}, files)
        kept = self.root / "kept"
        with mock.patch.object(run, "TESTS", self.root):
            for keep in (None, kept):
                run.run_case(compiler, directory, HOST, keep)
                work, *seen = listing.read_text(encoding="utf-8").split(" ")
                self.assertEqual(seen, ["data", "main.huros"])
                self.assertFalse(Path(work).exists())
        left = sorted(str(path.relative_to(kept / "case")) for path in (kept / "case").rglob("*") if not path.is_dir())
        self.assertEqual(left, ["dangling", "data/deep/expected.stdout", "data/test.toml", "main.huros", "written"])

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


class CommandLineTests(StandInCompilerCase):
    """The runner on a suite of its own: a case that passes, one that fails, one that cannot run here and one of a later milestone."""

    def setUp(self):
        super().setUp()
        suite = self.root / "suite"
        cases = {
            "lexical/accepted": {"kind": "check", "milestone": 1, "source": "main.huros", "compiler-warnings": []},
            "lexical/rejected": {"kind": "reject-code", "milestone": 1, "source": "main.huros", "code": "H0001"},
            "types/elsewhere": {"kind": "check", "milestone": 1, "source": "main.huros", "target": "wasm32-wasip1"},
            "types/later": {"kind": "check", "milestone": 9, "source": "main.huros"},
        }
        for name, fields in cases.items():
            (suite / name).mkdir(parents=True)
            write_test_toml(suite / name, fields)
            (suite / name / "main.huros").write_text("", encoding="utf-8")
        (suite / "targets").mkdir()
        for name in (HOST, "renamed"):
            (suite / "targets" / f"{name}.toml").write_text(f'target = "{HOST}"\ntargets = ["{HOST}"]\n', encoding="utf-8")
        self.enterContext(mock.patch.object(run, "TESTS", suite))
        self.compiler_runs = self.root / "compiler-runs"
        self.compiler = str(write_stand_in(self.root, f"open({str(self.compiler_runs)!r}, 'a').write('run\\n')\n"))

    def runner(self, *options: str) -> tuple[int, str, str]:
        """The exit status, the standard output and the standard error of the runner with these options."""
        output, errors = io.StringIO(), io.StringIO()
        with mock.patch.object(sys, "argv", ["run.py", *options]), contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            try:
                status = run.main()
            except SystemExit as stop:
                status = stop.code
        return status, output.getvalue(), errors.getvalue()

    def test_a_failure_gives_exit_status_1_and_its_details_in_the_log(self):
        log = self.root / "suite.log"
        status, output, _ = self.runner("--compiler", self.compiler, "--milestone", "1", "--log", str(log))
        failed = "FAIL lexical/rejected: huros check ended with exit status 0, expected exit status 1"
        skipped = "SKIP types/elsewhere: needs the target wasm32-wasip1"
        self.assertEqual(status, 1)
        *lines, summary = output.splitlines()
        self.assertEqual(lines, [failed, skipped])
        self.assertRegex(summary, f"^milestone 1, target {HOST}: 1 passed, 1 failed, 1 skipped, of 3 cases in scope ")
        self.assertEqual(log.read_text(encoding="utf-8").splitlines(), ["PASS lexical/accepted", failed, skipped, summary, ""])

    def test_a_run_without_failures_gives_exit_status_0(self):
        status, output, _ = self.runner("--compiler", self.compiler, "--filter", "lexical/accepted")
        self.assertEqual((status, len(output.splitlines())), (0, 1))
        self.assertEqual(self.compiler_runs.read_text(encoding="utf-8"), "run\n")

    def test_a_case_whose_files_cannot_be_used_fails_alone(self):
        with mock.patch.object(run.shutil, "copyfile", side_effect=OSError("no space left")):
            status, output, _ = self.runner("--compiler", self.compiler, "--milestone", "1", "--jobs", "1")
        self.assertEqual(status, 1)
        self.assertEqual(output.count("the runner cannot use the files of the case: no space left"), 2)

    def test_a_kept_directory_that_fails_later_is_a_warning(self):
        with mock.patch.object(run.shutil, "copytree", side_effect=OSError("no space left")):
            status, _, errors = self.runner("--compiler", self.compiler, "--filter", "lexical/accepted", "--keep", str(self.root / "kept"))
        self.assertEqual(status, 0)
        self.assertRegex(errors, "^warning: cannot keep the work directory .*: no space left\n$")

    def test_a_work_directory_that_cannot_be_removed_is_a_warning(self):
        work = self.root / "work"
        work.mkdir()
        with mock.patch.object(run.tempfile, "mkdtemp", return_value=str(work)), \
                mock.patch.object(run.shutil, "rmtree", side_effect=OSError("a file is in use")):
            status, _, errors = self.runner("--compiler", self.compiler, "--filter", "lexical/accepted")
        self.assertEqual((status, errors), (0, f"warning: cannot remove the work directory {work}: a file is in use\n"))

    def test_a_log_that_cannot_be_written_at_the_end_fails_the_run(self):
        with mock.patch.object(run, "write_log", side_effect=OSError("no space left")):
            status, _, errors = self.runner("--compiler", self.compiler, "--filter", "lexical/accepted", "--log", str(self.root / "suite.log"))
        self.assertEqual(status, 1)
        self.assertRegex(errors, "^error: cannot write the log .*suite.log: no space left\n$")
        self.assertEqual((self.root / "suite.log").read_text(encoding="utf-8"), run.UNFINISHED_LOG)

    def test_an_invalid_command_line_stops_the_runner_before_any_case(self):
        missing = str(self.root / "missing" / "file")
        plain = self.root / "plain"
        plain.write_text("text", encoding="utf-8")
        for options, reason in (
            ((), "--compiler"),
            (("--compiler", missing), f"no compiler that can be run at {missing}"),
            (("--compiler", str(plain)), f"no compiler that can be run at {plain}"),
            (("--compiler", str(self.root)), f"no compiler that can be run at {self.root}"),
            (("--compiler", self.compiler, "--target", "missing"), "no target configuration .*missing.toml"),
            (("--compiler", self.compiler, "--target", "renamed"), f"renamed.toml names the target '{HOST}'"),
            (("--compiler", self.compiler, "--log", missing), "cannot write the log .*missing/file: "),
            (("--compiler", self.compiler, "--log", str(self.root)), f"cannot write the log {self.root}: "),
            (("--compiler", self.compiler, "--keep", str(plain / "kept")), f"cannot keep work directories in {plain}/kept: "),
            (("--compiler", self.compiler, "--keep", str(plain)), f"cannot keep work directories in {plain}: "),
            (("--compiler", self.compiler, "--keep", str(self.root)), f"cannot keep work directories in {self.root}, which is not empty"),
            (("--compiler", self.compiler, "--jobs", "0"), "--jobs: needs a whole number from 1, not 0"),
            (("--compiler", self.compiler, "--jobs", "-3"), "--jobs: needs a whole number from 1, not -3"),
            (("--compiler", self.compiler, "--jobs", "many"), "--jobs: needs a whole number from 1, not many"),
            (("--compiler", self.compiler, "--milestone", "0"), "--milestone: invalid choice: '?0"),
            (("--compiler", self.compiler, "--milestone", "11"), "--milestone: invalid choice: '?11"),
            (("--compiler", self.compiler, "--milestone", "1", "--filter", "types/later"), "no case up to milestone 1 has 'types/later' in its path"),
        ):
            with self.subTest(options=options):
                status, output, errors = self.runner(*options)
                self.assertEqual((status, output), (2, ""))
                self.assertRegex(errors, reason)
                self.assertFalse(self.compiler_runs.exists())

    @unittest.skipUnless(Path("/dev/full").exists(), "needs a file that takes no text, /dev/full")
    def test_a_log_that_takes_no_text_stops_the_runner_before_any_case(self):
        status, output, errors = self.runner("--compiler", self.compiler, "--log", "/dev/full")
        self.assertEqual((status, output), (2, ""))
        self.assertRegex(errors, "cannot write the log /dev/full: ")
        self.assertFalse(self.compiler_runs.exists())


if __name__ == "__main__":
    unittest.main()
