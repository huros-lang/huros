"""
Unit tests of the toolchain procedures of the conformance suite's runner,
tests/procedures.py and tests/packages.py, against stand-in compilers. For the procedures
that fetch dependencies, the stand-in is tests/stand_in_resolver.py.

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
from pathlib import Path, PurePosixPath
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))

import commands  # noqa: E402
import packages  # noqa: E402
import procedures  # noqa: E402
import run  # noqa: E402
from stand_in_compiler import HOST, StandInCompilerCase, write_executable, write_stand_in  # noqa: E402

RESOLVER = TESTS / "stand_in_resolver.py"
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


class GitSettingTests(unittest.TestCase):
    def test_the_line_ending_setting_follows_the_settings_that_the_environment_gives(self):
        alone = procedures.converting_line_endings({"PATH": "/bin"})
        self.assertEqual(alone, {"PATH": "/bin", "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.autocrlf", "GIT_CONFIG_VALUE_0": "true"})
        given = {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.proxy", "GIT_CONFIG_VALUE_0": "proxy.invalid"}
        both = procedures.converting_line_endings(given)
        self.assertEqual({**both, "GIT_CONFIG_COUNT": "1"}, {**given, "GIT_CONFIG_KEY_1": "core.autocrlf", "GIT_CONFIG_VALUE_1": "true"})
        self.assertEqual(both["GIT_CONFIG_COUNT"], "2")

    def test_releases_are_ordered_by_the_numbers_of_their_versions(self):
        releases = [Path("alpha/1.10.0"), Path("alpha/1.2.0"), Path("alpha/0.9.0")]
        self.assertEqual([release.name for release in sorted(releases, key=packages.release_order)], ["0.9.0", "1.2.0", "1.10.0"])


class ContentHashTests(unittest.TestCase):
    def test_the_content_hash_of_the_vector_of_section_8_11(self):
        files = {
            "huros.toml": b'[package]\nname = "hello"\nversion = "1.0.0"\n',
            "source/main.huros": b'function main()\n    print("hello")\n',
        }
        self.assertEqual(
            packages.content_hash(files),
            "sha256:8f46a10da0417f288605f7d9b22dd26adb55fe21d0f121adac2dcb060bbcb44f",
        )

    def test_a_content_hash_leaves_out_what_section_8_11_and_erratum_e35_name(self):
        covered = ("huros.toml", "source/compiled/table.huros", "source/vendor/list.huros", "compiled", "data/gitattributes")
        left_out = (".git/config", "source/.git/config", "compiled/debug/hello", "vendor/alpha-1.0.0/huros.toml", ".gitattributes", "source/.gitattributes")
        for path in covered + left_out:
            with self.subTest(path=path):
                self.assertEqual(packages.is_hashed(PurePosixPath(path)), path in covered)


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
        run.run_case(str(write_stand_in(self.root, body.replace("{status}", "3"))), case, HOST, None)
        with self.assertRaisesRegex(commands.CaseFailure, "huros check --offline ended with exit status 1"):
            run.run_case(str(write_stand_in(self.root, body.replace("{status}", "1"))), case, HOST, None)

    def test_test_passes_needs_every_test_to_pass(self):
        case = TESTS / "toolchain" / "documentation-example-scope"
        body = 'assert sys.argv[1] == "test", sys.argv\nsys.exit({status})\n'
        run.run_case(str(write_stand_in(self.root, body.format(status=0))), case, HOST, None)
        with self.assertRaisesRegex(commands.CaseFailure, "huros test ended with exit status 1"):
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
        with self.assertRaises(commands.CaseFailure):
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
        with self.assertRaisesRegex(commands.CaseFailure, "the lockfile records the content hashes"):
            run.run_case(self.resolver(("struct.pack(\"<Q\"", "struct.pack(\">Q\"")), case, HOST, None)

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
        for case in ("fetch-path-dependency-outside-repository", "fetch-symbolic-link", "fetch-undecodable-path"):
            with self.subTest(case=case), self.assertRaisesRegex(commands.CaseFailure, "huros fetch ended with exit status 0"):
                run.run_case(str(accepting), TESTS / "toolchain" / case, HOST, None)
        refusal = 'if description.startswith(SYMBOLIC_LINK_MODE):\n                fail("{code}")'
        another_code = self.resolver((refusal.format(code="H1008"), refusal.format(code="H1003")))
        with self.assertRaisesRegex(commands.CaseFailure, "the first error is not H1008"):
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
            with self.subTest(fault=fault), self.assertRaisesRegex(commands.CaseFailure, reason):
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
            with self.subTest(fault=fault), self.assertRaisesRegex(commands.CaseFailure, reason):
                run.run_case(self.resolver(replacement), case, HOST, None)

    def test_the_audit_procedure_needs_h0807_after_the_dependency_changes(self):
        case = TESTS / "toolchain" / "audit-covers-the-whole-package"
        run.run_case(str(write_stand_in(self.root, AUDIT_STAND_IN)), case, HOST, None)
        with mock.patch.dict(os.environ, {"IGNORE_AUDIT": "1"}):
            with self.assertRaises(commands.CaseFailure):
                run.run_case(str(write_stand_in(self.root, AUDIT_STAND_IN)), case, HOST, None)
        unescaped = AUDIT_STAND_IN.replace("found.group(1)]", "found.group(1).replace('\\\\t', '\\t')]")
        self.assertNotEqual(unescaped, AUDIT_STAND_IN)
        with self.assertRaises(commands.CaseFailure):
            run.run_case(str(write_stand_in(self.root, unescaped)), case, HOST, None)

    def test_an_unknown_procedure_fails(self):
        directory = self.case_directory({"kind": "toolchain", "milestone": 8, "source": "package", "procedure": "unknown"},
                                        {"package/huros.toml": "[package]\n"})
        with self.assertRaises(commands.CaseFailure):
            run.run_case(str(write_stand_in(self.root, "pass\n")), directory, HOST, None)


if __name__ == "__main__":
    unittest.main()
