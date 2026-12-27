"""
Unit tests of the packages of the toolchain cases, tests/packages.py: their content hashes,
their placeholders and the git repositories that the runner builds, and of the git commands
of tests/git_commands.py.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path, PurePosixPath
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))

import commands  # noqa: E402
import git_commands  # noqa: E402
import packages  # noqa: E402


class GitSettingTests(unittest.TestCase):
    """No git setting of the user, the system or the environment reaches the git commands of the suite or of the compiler."""

    # One user's configuration for each way in which git lets it change what a commit holds or whether it is made.
    CONFIGURATIONS = {
        "a hook that refuses every commit": "[core]\n\thooksPath = {hooks}\n",
        "ignored files": "[core]\n\texcludesFile = {ignore}\n",
        "attributes with a filter": '[core]\n\tattributesFile = {attributes}\n[filter "upper"]\n\tclean = tr a-z A-Z\n',
        "converted line endings": "[core]\n\tautocrlf = input\n",
        "signed commits and tags": "[commit]\n\tgpgSign = true\n[tag]\n\tgpgSign = true\n[gpg]\n\tprogram = false\n",
        "new repositories with a hook": "[init]\n\ttemplateDir = {template}\n",
    }

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.paths = {name: self.root / name for name in ("hooks", "ignore", "attributes", "template")}
        for hooks in (self.paths["hooks"], self.paths["template"] / "hooks"):
            hooks.mkdir(parents=True)
            (hooks / "pre-commit").write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
            (hooks / "pre-commit").chmod(0o755)
        self.paths["ignore"].write_text("*.huros\n", encoding="utf-8")
        self.paths["attributes"].write_text("*.huros filter=upper\n", encoding="utf-8")

    def built(self, name: str, **variables: str) -> tuple[int, dict[str, str]]:
        """The length of the commit and the content hash that a release gets under these variables, in a home folder of its own."""
        work = self.root / name
        release = work / "repositories" / "alpha" / "1.0.0"
        (release / "source").mkdir(parents=True)
        (release / "huros.toml").write_text('[package]\nname = "alpha"\nversion = "1.0.0"\n', encoding="utf-8")
        (release / "source" / "library.huros").write_bytes(b"export function f()\r\n    pass\r\n")
        kept = {key: value for key, value in os.environ.items() if not key.startswith(("GIT_", "XDG_"))}
        with mock.patch.dict(os.environ, {**kept, "HOME": str(self.root / "empty"), **variables}, clear=True):
            commits, contents = packages.build_repositories(work, packages.SpecialFiles(set(), set(), set()))
        return len(commits["alpha@1.0.0"]), contents

    def test_nothing_of_the_machine_changes_the_commits_of_a_release(self):
        expected = self.built("plain")
        self.assertEqual(expected[0], 40)
        environments = {}
        for name, text in self.CONFIGURATIONS.items():
            home = self.root / name.replace(" ", "-")
            home.mkdir()
            (home / ".gitconfig").write_text(text.format(**self.paths), encoding="utf-8")
            environments[f"{name}, of the user"] = {"HOME": str(home)}
            environments[f"{name}, of the system"] = {"GIT_CONFIG_SYSTEM": str(home / ".gitconfig")}
        for name, text in (("ignore", "*.huros\n"), ("attributes", "*.huros text eol=lf\n")):
            home = self.root / f"home-{name}"
            (home / ".config" / "git").mkdir(parents=True)
            (home / ".config" / "git" / name).write_text(text, encoding="utf-8")
            environments[f"the file {name} that git reads without a setting"] = {"HOME": str(home)}
        environments |= {
            "a setting of the environment": {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "core.hooksPath", "GIT_CONFIG_VALUE_0": str(self.paths["hooks"])},
            "another repository": {"GIT_DIR": str(self.root / "elsewhere")},
            "another hash function": {"GIT_DEFAULT_HASH": "sha256"},
            "another template": {"GIT_TEMPLATE_DIR": str(self.paths["template"])},
        }
        for index, (name, variables) in enumerate(environments.items()):
            with self.subTest(environment=name):
                self.assertEqual(self.built(f"work-{index}", **variables), expected)

    def test_a_git_command_that_fails_fails_its_case(self):
        with self.assertRaisesRegex(commands.CaseFailure, "git rev-parse ended with exit status 128, expected exit status 0"):
            git_commands.git(["rev-parse", "missing"], self.root)

    def test_an_environment_of_git_has_the_settings_given_and_no_other(self):
        given = {"PATH": "/bin", "GIT_DIR": "/elsewhere", "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.proxy", "GIT_CONFIG_VALUE_0": "proxy.invalid"}
        self.assertEqual(git_commands.git_environment(given, {"core.autocrlf": "true"}), {
            "PATH": "/bin", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_SYSTEM": os.devnull, "GIT_ATTR_NOSYSTEM": "1", "GIT_TEMPLATE_DIR": "",
            "GIT_CONFIG_COUNT": "3", "GIT_CONFIG_KEY_0": "core.excludesFile", "GIT_CONFIG_VALUE_0": os.devnull,
            "GIT_CONFIG_KEY_1": "core.attributesFile", "GIT_CONFIG_VALUE_1": os.devnull,
            "GIT_CONFIG_KEY_2": "core.autocrlf", "GIT_CONFIG_VALUE_2": "true",
        })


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

    def test_the_files_of_a_package_on_disk_are_those_that_its_content_hash_covers(self):
        with tempfile.TemporaryDirectory() as folder:
            for path in ("huros.toml", "source/main.huros", "compiled/debug/hello", "source/.gitattributes"):
                (Path(folder) / path).parent.mkdir(parents=True, exist_ok=True)
                (Path(folder) / path).write_bytes(path.encode("utf-8"))
            expected = {path: path.encode("utf-8") for path in ("huros.toml", "source/main.huros")}
            self.assertEqual(packages.package_files(Path(folder)), expected)


class RepositoryTests(unittest.TestCase):
    """The git repositories that the runner builds from the releases of a fetch case."""

    MANIFEST = '[package]\nname = "alpha"\nversion = "{version}"\n'

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.work = Path(folder.name)

    def release(self, version: str, files: dict[str, str]) -> Path:
        directory = self.work / "repositories" / "alpha" / version
        for path, content in {"huros.toml": self.MANIFEST.format(version=version), **files}.items():
            (directory / path).parent.mkdir(parents=True, exist_ok=True)
            (directory / path).write_text(content, encoding="utf-8")
        return directory

    def tree(self, revision: str) -> list[str]:
        """The mode and the path of every file of a commit, with the bytes of the path that are not UTF-8 written as Python does."""
        listing = git_commands.git_bytes(["ls-tree", "-r", "-z", revision], self.work / "git" / "alpha")
        entries = [entry.decode("utf-8", errors="backslashreplace").split("\t") for entry in listing.split(b"\0")[:-1]]
        return [f"{description.split(' ')[0]} {path}" for description, path in entries]

    def test_each_release_is_a_tagged_commit_of_its_own_files_in_the_order_of_the_versions(self):
        self.release("1.10.0", {"source/library.huros": "", "codecs/huros.toml": self.MANIFEST.format(version="1.0.0")})
        self.release("1.2.0", {"source/library.huros": "", "source/shapes.huros": "", "removed/inner/old.huros": "", "notes": ""})
        commits, contents = packages.build_repositories(self.work, packages.SpecialFiles(set(), set(), set()))
        repository = self.work / "git" / "alpha"
        self.assertEqual(commits, {
            f"alpha@{version}": git_commands.git(["rev-parse", f"v{version}"], repository) for version in ("1.2.0", "1.10.0")
        })
        self.assertEqual(git_commands.git(["rev-parse", "v1.10.0^"], repository), commits["alpha@1.2.0"])
        first = ("huros.toml", "notes", "removed/inner/old.huros", "source/library.huros", "source/shapes.huros")
        self.assertEqual(self.tree("v1.2.0"), [f"100644 {path}" for path in first])
        self.assertEqual(self.tree("v1.10.0"), [f"100644 {path}" for path in ("codecs/huros.toml", "huros.toml", "source/library.huros")])
        self.assertEqual(set(contents), {"alpha@1.2.0", "alpha@1.10.0", "alpha@1.10.0/codecs"})
        self.assertEqual(
            contents["alpha@1.10.0/codecs"], packages.content_hash({"huros.toml": self.MANIFEST.format(version="1.0.0").encode("utf-8")}),
        )

    def test_a_case_without_repositories_has_no_commits(self):
        self.assertEqual(packages.build_repositories(self.work, packages.SpecialFiles(set(), set(), set())), ({}, {}))

    def test_a_commit_holds_a_manifest_with_its_placeholders_replaced_and_every_other_file_as_it_is(self):
        content = b"\xff{repository:beta}\r\n"
        release = self.release("1.0.0", {"codecs/huros.toml": 'git = "{repository:beta}"\n'})
        (release / "table").write_bytes(content)
        packages.build_repositories(self.work, packages.SpecialFiles(set(), set(), set()))
        repository = self.work / "git" / "alpha"
        self.assertEqual(git_commands.git_bytes(["cat-file", "blob", "v1.0.0:table"], repository), content)
        self.assertEqual(git_commands.git(["cat-file", "blob", "v1.0.0:codecs/huros.toml"], repository), f'git = "file://{self.work}/git/beta"')

    def test_the_commit_holds_special_files_as_their_case_names_them(self):
        release = self.release("1.0.0", {"link": "notes\n", "named": "text", "script": "#!/bin/sh\n", "notes": ""})
        self.release("1.1.0", {})
        special = packages.SpecialFiles(links={release / "link"}, undecodable={release / "named"}, executables={release / "script"})
        _, contents = packages.build_repositories(self.work, special)
        self.assertEqual(self.tree("v1.0.0"), ["100644 huros.toml", "120000 link", r"100644 named\xff", "100644 notes", "100755 script"])
        self.assertEqual(git_commands.git(["cat-file", "blob", "v1.0.0:link"], self.work / "git" / "alpha"), "notes")
        self.assertEqual(self.tree("v1.1.0"), ["100644 huros.toml"])
        self.assertEqual(set(contents), {"alpha@1.1.0"}, "a package with a link or a path that is not UTF-8 has no content hash")

    def test_an_executable_file_alone_leaves_a_release_its_content_hash(self):
        release = self.release("1.0.0", {"script": "#!/bin/sh\n"})
        _, contents = packages.build_repositories(self.work, packages.SpecialFiles(set(), set(), {release / "script"}))
        files = {"huros.toml": self.MANIFEST.format(version="1.0.0").encode("utf-8"), "script": b"#!/bin/sh\n"}
        self.assertEqual(contents, {"alpha@1.0.0": packages.content_hash(files)})

    def test_placeholders_name_the_repositories_commits_and_content_hashes_of_a_case(self):
        commits, contents = {"alpha@1.0.0": "0123456789abcdef"}, {"alpha@1.0.0": "sha256:00", "alpha@1.0.0/codecs": "sha256:11"}
        text = "{repository:alpha} {commit:alpha@1.0.0} {shortcommit:alpha@1.0.0} {content:alpha@1.0.0} {content:alpha@1.0.0/codecs}"
        self.assertEqual(
            packages.substitute(text, Path("/work"), commits, contents), "file:///work/git/alpha 0123456789abcdef 0123456789ab sha256:00 sha256:11",
        )
        for unknown in ("commit:alpha@2.0.0", "content:beta@1.0.0", "content:alpha@1.0.0/other"):
            with self.subTest(unknown=unknown), self.assertRaisesRegex(commands.CaseFailure, "which its repositories do not hold"):
                packages.substitute(f"{{{unknown}}}", Path("/work"), commits, contents)

    def test_releases_are_ordered_by_the_numbers_of_their_versions(self):
        releases = [Path("alpha/1.10.0"), Path("alpha/1.2.0"), Path("alpha/0.9.0")]
        self.assertEqual([release.name for release in sorted(releases, key=packages.release_order)], ["0.9.0", "1.2.0", "1.10.0"])


if __name__ == "__main__":
    unittest.main()
