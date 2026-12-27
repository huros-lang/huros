"""
Unit tests of the toolchain procedures of the runner of the conformance suite,
tests/procedures.py and tests/dependency_procedures.py, against stand-in compilers. For the
procedures that fetch dependencies, the stand-in is tests/stand_in_resolver.py.
tests/test_command_procedures.py tests the procedures that check the commands of huros, and
tests/test_packages.py the packages that they work on.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))

import commands  # noqa: E402
import procedures  # noqa: E402
import run  # noqa: E402
from stand_in_compiler import HOST, StandInCompilerCase, write_executable, write_stand_in  # noqa: E402

RESOLVER = TESTS / "stand_in_resolver.py"
AUDIT_STAND_IN = """
    import hashlib, re, struct, tomllib

    def report(name, root):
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
        return lines

    manifest = tomllib.load(open("huros.toml", "rb"))
    (name, dependency), = manifest["dependencies"].items()
    own = report(manifest["package"]["name"], ".")
    lines = report(name, os.path.normpath(dependency["path"]))
    if sys.argv[1:4] == ["check", "--report", "unchecked"]:
        print("\\n".join(own + lines))
        sys.exit(0)
    assert sys.argv[1] == "compile", sys.argv
    audit = "sha256:" + hashlib.sha256("".join(line + "\\n" for line in lines).encode()).hexdigest()
    if dependency.get("audit", audit) != audit:
        sys.stderr.write("error H0807 in huros.toml at line 6, column 9\\n")
        sys.exit(3)
"""


class GeneratedSuiteTests(unittest.TestCase):
    def test_every_procedure_of_the_runner_has_a_package_to_work_on(self):
        checked = 0
        for test in (TESTS / "toolchain").rglob("test.toml"):
            case = tomllib.loads(test.read_text(encoding="utf-8"))
            if case.get("procedure") not in procedures.PROCEDURES:
                continue
            checked += 1
            with self.subTest(case=str(test.parent.relative_to(TESTS))):
                self.assertEqual(case["source"], "package")
                self.assertTrue((test.parent / "package" / "huros.toml").is_file())
        self.assertGreater(checked, 0)

    def test_every_procedure_named_by_a_case_is_known(self):
        for test in (TESTS / "toolchain").rglob("test.toml"):
            procedure = tomllib.loads(test.read_text(encoding="utf-8")).get("procedure")
            if procedure is not None:
                with self.subTest(case=str(test.parent.relative_to(TESTS))):
                    self.assertIn(procedure, {**procedures.PROCEDURES, **procedures.GENERATOR_PROCEDURES})


class ProcedureTests(StandInCompilerCase):
    """Every procedure against a stand-in compiler that behaves and against ones that do not."""

    def test_report_checks_compares_the_report_and_allows_no_other_text(self):
        case = TESTS / "toolchain" / "report-checks"
        report = (case / "expected.stdout").read_text(encoding="utf-8")
        body = 'assert sys.argv[1:4] == ["check", "--report", "checks"], sys.argv\nsys.stdout.write({report!r})\nsys.stderr.write({noise!r})\n'
        run.run_case(str(write_stand_in(self.root, body.format(report=report, noise=""))), case, HOST, None)
        for changed, noise in ((report + "\n", ""), (report, "a note\n")):
            with self.subTest(changed=changed, noise=noise), self.assertRaises(commands.CaseFailure):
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
        body = body.replace("{status}", "3")
        run.run_case(str(write_stand_in(self.root, body)), case, HOST, None)
        faults = {
            "huros check --offline ended with exit status 1": ("sys.exit(3)", "sys.exit(1)"),
            "the first error is not H1006 in huros.toml": ("error H1006 in huros.toml", "error H1007 in huros.toml"),
            "is not H1006 in huros.toml": ("error H1006 in huros.toml", "error H1006 in shared/huros.toml"),
        }
        for reason, (old, new) in faults.items():
            self.assertEqual(body.count(old), 1)
            with self.subTest(fault=new), self.assertRaisesRegex(commands.CaseFailure, reason):
                run.run_case(str(write_stand_in(self.root, body.replace(old, new))), case, HOST, None)

    def test_package_run_compares_the_output_and_the_status_of_huros_run(self):
        body = """
            assert sys.argv[1:4] == ["run", "--profile", "custom"], sys.argv
            print("checked 0")
            """
        compiler = write_stand_in(self.root, body)
        directory = self.case_directory(
            {"kind": "toolchain", "milestone": 8, "source": "package", "stdout": "exact", "procedure": "package-run", "profile": "custom"},
            {"package/huros.toml": "[package]\n", "expected.stdout": "checked 0\n"},
        )
        run.run_case(str(compiler), directory, HOST, None)
        with self.assertRaisesRegex(commands.CaseFailure, "huros run ended with exit status 3, expected exit status 0"):
            run.run_case(str(write_stand_in(self.root, body + "sys.exit(3)\n")), directory, HOST, None)
        (directory / "expected.stdout").write_text("checked 1\n", encoding="utf-8")
        with self.assertRaisesRegex(commands.CaseFailure, "standard output differs"):
            run.run_case(str(write_stand_in(self.root, body)), directory, HOST, None)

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
        faults = {
            r"\['sha256:[0-9a-f]{64}'\] for hello": ('struct.pack("<Q"', 'struct.pack(">Q"'),
            r"\[\] for hello": ('"name": manifest["package"]["name"], "source": f"git+', '"name": "other", "source": f"git+'),
        }
        for reason, replacement in faults.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(commands.CaseFailure, f"the lockfile records the content hashes {reason}"):
                run.run_case(self.resolver(replacement), case, HOST, None)

    def test_a_fetch_that_fails_or_leaves_no_readable_lockfile_fails_its_case(self):
        write = 'Path(LOCKFILE).write_text(text, encoding="utf-8", newline="\\n")'
        unreadable = "huros fetch wrote no lockfile that can be read: "
        faults = {
            f'{write}\n    fail("H1006")': "huros fetch ended with exit status 3, expected exit status 0",
            "pass": f"{unreadable}.*No such file",
            'Path("huros.lock").write_bytes(b"\\xff")': f"{unreadable}'utf-8' codec",
        }
        for name in ("content-hash-vector", "fetch-selection-keeps-requests"):
            for wrong, reason in faults.items():
                with self.subTest(case=name, reason=reason), self.assertRaisesRegex(commands.CaseFailure, reason):
                    run.run_case(self.resolver((write, wrong)), TESTS / "toolchain" / name, HOST, None)
        for text in ("[", "", "package = 1", "[[package]]\\nversion = '1.0.0'", "[[package]]\\nname = 'hello'"):
            with self.subTest(lockfile=text), self.assertRaisesRegex(commands.CaseFailure, unreadable):
                run.run_case(self.resolver((write, f'Path("huros.lock").write_text("{text}")')), TESTS / "toolchain" / "content-hash-vector", HOST, None)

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
        with self.assertRaisesRegex(commands.CaseFailure, "the lockfile is not expected.lock"):
            run.run_case(self.resolver(), case, HOST, None)

    def test_the_fetch_procedure_checks_the_status_and_the_first_error(self):
        accepting = write_stand_in(self.root, "open('huros.lock', 'w').write('version = 1\\n')\n")
        failing = (
            "fetch-content-other-than-the-lockfile-records", "fetch-cycle-through-git", "fetch-cycle-through-paths",
            "fetch-dependency-whose-manifest-is-not-toml", "fetch-dependency-with-an-invalid-value", "fetch-dependency-with-an-unknown-field",
            "fetch-locked-after-a-dependency-was-added", "fetch-locked-without-a-lockfile", "fetch-lockfile-that-is-not-toml",
            "fetch-path-dependency-outside-repository", "fetch-pin-beside-another-request", "fetch-symbolic-link", "fetch-undecodable-path",
        )
        for case in failing:
            with self.subTest(case=case), self.assertRaisesRegex(commands.CaseFailure, "huros fetch ended with exit status 0"):
                run.run_case(str(accepting), TESTS / "toolchain" / case, HOST, None)
        refusal = 'if description.startswith(SYMBOLIC_LINK_MODE):\n                fail("{code}")'
        another_code = self.resolver((refusal.format(code="H1008"), refusal.format(code="H1003")))
        with self.assertRaisesRegex(commands.CaseFailure, "the first error is not H1008"):
            run.run_case(another_code, TESTS / "toolchain" / "fetch-symbolic-link", HOST, None)

    def test_the_fetch_procedure_gives_the_package_its_lockfile_and_the_command_its_options(self):
        faults = {
            "a branch that moves": (
                "fetch-with-its-lockfile", ('pin.kind == "branch" and ', "False and "), "huros fetch ended with exit status 1, expected exit status 0"),
            "a lockfile that is not read": (
                "fetch-content-other-than-the-lockfile-records", ("if not Path(LOCKFILE).exists():", "if True:"), "huros fetch ended with exit status 0"),
            "an option without effect": (
                "fetch-locked-after-a-dependency-was-added", ('locked="--locked" in sys.argv', "locked=False"), "huros fetch ended with exit status 0"),
        }
        for fault, (case, replacement, reason) in faults.items():
            with self.subTest(fault=fault), self.assertRaisesRegex(commands.CaseFailure, reason):
                run.run_case(self.resolver(replacement), TESTS / "toolchain" / case, HOST, None)

    def test_the_fetch_procedure_finds_each_fault_in_a_vendor_folder(self):
        case = TESTS / "toolchain" / "fetch-vendor"
        attributes = '(VENDOR / ".gitattributes").write_bytes(b"* -text -filter -ident -working-tree-encoding\\n")'
        verification = 'if is_covered(path)}) != lock["content"]:\n            fail("{code}")'
        faults = {
            "files with the line endings of a checkout": (
                ('"cat-file", "blob"', '"cat-file", "--filters"'), "the lockfile is not expected.lock"),
            "the mode of an executable in its package's hash": (
                ('self.git("cat-file", "blob"', '(b"100755" if description.startswith(b"100755") else b"") + self.git("cat-file", "blob"'),
                "the lockfile is not expected.lock"),
            "the attributes files of packages in their hashes": (
                ('name != ".gitattributes" and ', ""), "the lockfile is not expected.lock"),
            "the attributes files of packages beside its own": (
                (attributes, attributes + '\n    (VENDOR / "tagged-v2.0.0" / ".gitattributes").write_bytes(b"* text=auto\\n")'),
                "holds the attributes files .gitattributes, tagged-v2.0.0/.gitattributes"),
            "no folder": (('vendor="--vendor" in sys.argv', "vendor=False"), "the vendor folder holds nothing, expected .gitattributes and "),
            "no attributes file": ((attributes, "pass"), "the vendor folder holds branched-"),
            "an attributes file that leaves filters on": (("* -text -filter ", "* -text "), "does not hold the line of Section 8.11"),
            "a folder named by the branch": (('lock.get("tag") or', 'lock.get("tag") or lock.get("branch") or'), "the vendor folder holds .*branched-main"),
            "files other than the package's": (("destination.write_bytes(content)", 'destination.write_bytes(content + b"\\n")'), "have the content hash"),
            "a build that verifies nothing": (
                ("        verify_vendor_folder()\n", "        pass\n"), "huros compile after a vendored file changed ended with exit status 0"),
            "another code for a changed file": (
                (verification.replace("{code}", "H1005"), verification.replace("{code}", "H1006")), "the first error is not H1005"),
            "a build that needs the repositories": (
                ("        verify_vendor_folder()\n", "        fetch(vendor=False, locked=False)\n"),
                "huros compile from the vendor folder ended with exit status 1"),
        }
        for fault, (replacement, reason) in faults.items():
            with self.subTest(fault=fault), self.assertRaisesRegex(commands.CaseFailure, reason):
                run.run_case(self.resolver(replacement), case, HOST, None)

    def test_a_fetch_without_vendor_leaves_no_vendor_folder(self):
        vendoring = self.resolver(('vendor="--vendor" in sys.argv', "vendor=True"))
        with self.assertRaisesRegex(commands.CaseFailure, "huros fetch wrote a vendor folder without --vendor"):
            run.run_case(vendoring, TESTS / "toolchain" / "fetch-selection-keeps-requests", HOST, None)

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
            with self.subTest(fault=fault), self.assertRaisesRegex(commands.CaseFailure, reason):
                run.run_case(self.resolver(replacement), case, HOST, None)

    def test_the_audit_procedure_needs_h0807_after_the_dependency_changes(self):
        case = TESTS / "toolchain" / "audit-covers-the-whole-package"
        run.run_case(str(write_stand_in(self.root, AUDIT_STAND_IN)), case, HOST, None)
        verification = 'dependency.get("audit", audit) != audit'
        refused = "huros compile with the audit value of the report ended with exit status 3"
        faults = {
            "a build that verifies nothing": (verification, "False", "huros compile after the dependency changed ended with exit status 0"),
            "a build that accepts no audit value": (verification, '"audit" in dependency', refused),
            "an audit value of every package's lines": ("for line in lines)", "for line in own + lines)", refused),
            "another code": ("error H0807 in", "error H0808 in", "the first error is not H0807"),
            "a tab in a field": ("found.group(1)]", "found.group(1).replace('\\\\t', '\\t')]", "has 8 fields"),
        }
        for fault, (old, new, reason) in faults.items():
            self.assertEqual(AUDIT_STAND_IN.count(old), 1)
            with self.subTest(fault=fault), self.assertRaisesRegex(commands.CaseFailure, reason):
                run.run_case(str(write_stand_in(self.root, AUDIT_STAND_IN.replace(old, new))), case, HOST, None)

    def test_the_compiler_has_an_empty_cache_and_only_the_git_settings_of_the_suite(self):
        settings = ["core.excludesfile=/dev/null", "core.attributesfile=/dev/null", "core.autocrlf=true"]
        compiler = write_stand_in(self.root, f"""
            import subprocess
            assert os.listdir(os.environ["HUROS_CACHE"]) == [], os.environ["HUROS_CACHE"]
            assert os.path.dirname(os.environ["HUROS_CACHE"]) == os.path.dirname(os.getcwd()), os.getcwd()
            settings = subprocess.run(["git", "config", "--list"], capture_output=True, check=True, text=True).stdout
            assert settings.splitlines() == {settings!r}, settings
            """)
        directory = self.case_directory({"kind": "toolchain", "milestone": 8, "source": "package", "procedure": "package-run"},
                                        {"package/huros.toml": "[package]\n"})
        home = self.root / "home"
        home.mkdir()
        (home / ".gitconfig").write_text("[http]\n\tproxy = proxy.invalid\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"HOME": str(home), "HUROS_CACHE": str(self.root)}):
            run.run_case(str(compiler), directory, HOST, None)

    def test_an_unknown_procedure_fails(self):
        directory = self.case_directory({"kind": "toolchain", "milestone": 8, "source": "package", "procedure": "unknown"},
                                        {"package/huros.toml": "[package]\n"})
        with self.assertRaises(commands.CaseFailure):
            run.run_case(str(write_stand_in(self.root, "pass\n")), directory, HOST, None)


if __name__ == "__main__":
    unittest.main()
