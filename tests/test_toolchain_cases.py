"""
Unit tests of the toolchain cases that the generator writes, tests/toolchain_cases.py,
tests/command_cases.py and tests/dependency_cases.py: what they take from the entries of
tests/curated.toml and from the specification, and what they refuse.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import hashlib
import re
import sys
import textwrap
import tomllib
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import cases  # noqa: E402
import command_cases  # noqa: E402
import dependency_cases  # noqa: E402
import generate  # noqa: E402
import specification  # noqa: E402
import toolchain_cases  # noqa: E402


class ToolchainEntryTests(unittest.TestCase):
    """What the generator takes from the entry of a toolchain case, and what it refuses."""

    ENTRY = {
        "id": "example", "category": "toolchain", "kind": "toolchain", "milestone": 8, "title": "A title", "origin": "here", "section": "8.1",
        "files": {"package/huros.toml": "[package]\n"},
    }

    def case(self, **fields) -> cases.TestCase:
        return toolchain_cases.curated_package_case({**self.ENTRY, **fields})

    def assert_refused(self, reason: str, **fields) -> None:
        with self.subTest(reason=reason, fields=fields), self.assertRaisesRegex(cases.GenerationError, reason):
            self.case(**fields)

    def test_a_field_that_no_procedure_reads_is_refused(self):
        self.assertEqual(self.case(procedure="package-run", profile="small", stdout="line\n").extra, {"procedure": "package-run", "profile": "small"})
        self.assert_refused("names the procedure test-passes, which decision 0008 does not have", procedure="test-passes")
        self.assert_refused("gives profile, stdout, which the procedure command-statuses does not read",
                            procedure="command-statuses", **{"command-statuses": {"test": 0}}, profile="small", stdout="line\n")
        self.assert_refused("gives fetch_status, which the procedure fetch does not read", procedure="fetch", fetch_status=3)

    def test_a_package_has_a_manifest_and_sources_that_parse(self):
        files = {"package/huros.toml": "\n[package]\n", "package/source/main.huros": "\nfunction main()\n    pass\n"}
        case = self.case(procedure="package-run", stdout="", files=files)
        self.assertEqual((case.source, case.files), ("package", {path: content.removeprefix("\n") for path, content in files.items()}))
        self.assert_refused("curated case example has no manifest package/huros.toml", procedure="package-run", files={"huros.toml": "[package]\n"})
        broken = {**files, "package/source/main.huros": "function function\n"}
        self.assert_refused("curated case example does not parse: error H0101", procedure="package-run", files=broken)

    def test_a_vector_of_the_specification_refuses_what_it_does_not_read_or_gives_itself(self):
        curated = tomllib.loads(generate.CURATED.read_text(encoding="utf-8"))
        entries = {entry["id"]: entry for entry in curated["case"]}
        with self.assertRaisesRegex(cases.GenerationError, "gives profile, which the vector of Section 8.11 does not read"):
            toolchain_cases.content_hash_case({**entries["content-hash-vector"], "profile": "small"})
        with self.assertRaisesRegex(cases.GenerationError, "gives stdout, which the report of Section 8.5 does not read"):
            toolchain_cases.report_checks_case({**entries["report-checks"], "stdout": ""}, [], [])
        data = specification.build.load_data()
        self.assertEqual(len(toolchain_cases.targets_list_case(entries["targets-list"], data).extra["hosted-targets"]), 92)
        with self.assertRaisesRegex(cases.GenerationError, "gives the target identifiers that Section 8.10 gives"):
            toolchain_cases.targets_list_case({**entries["targets-list"], "targets": ["wasm32-wasip1"]}, data)

    def test_a_command_line_has_words_and_an_exit_status_of_section_8_8(self):
        statuses = {"new": 2, "run -- --port 8080": 0}
        self.assertEqual(self.case(procedure="command-statuses", **{"command-statuses": statuses}).extra["command-statuses"], statuses)
        self.assert_refused("gives no command line", procedure="command-statuses", **{"command-statuses": {}})
        for line, status in (("", 0), (" new", 2), ("new  greeter", 0), ("new ", 2), ("new\tgreeter", 0), ("new", 5), ("new", -6)):
            self.assert_refused("is not a command line and a status of Section 8.8", procedure="command-statuses", **{"command-statuses": {line: status}})

    def test_command_lines_may_get_a_standard_input_that_is_not_empty(self):
        fields = {"procedure": "command-statuses", "command-statuses": {"test": 0}}
        self.assertNotIn("standard-input", self.case(**fields).extra)
        self.assertEqual(self.case(**fields, **{"standard-input": "a line\n"}).extra["standard-input"], "a line\n")
        self.assert_refused("gives an empty standard input", **fields, **{"standard-input": ""})

    def test_an_output_is_a_file_of_its_target_and_profile_with_one_property(self):
        fields = {"procedure": "compile-output", "target": "aarch64-unknown-none", "output": "compiled/aarch64-unknown-none/debug/example.elf"}
        case = self.case(**fields, **{"output-pattern": "\\x7fELF"})
        self.assertEqual((case.target, case.extra["output"], case.extra["output-pattern"]), (fields["target"], fields["output"], "\\x7fELF"))
        release = {**fields, "profile": "release", "output": "compiled/aarch64-unknown-none/release/example.elf"}
        self.assertEqual(self.case(**release, **{"dwarf-version": 5}).extra["dwarf-version"], 5)
        changes = (
            {"profile": "release"}, {"target": "x86_64-unknown-none"}, {"target": "", "output": "compiled//debug/example.elf"},
            {"output": "compiled/aarch64-unknown-none/example.elf"}, {"output": "example.elf"},
        )
        for change in changes:
            self.assert_refused("is not a file below the folder of the case's target and profile", **{**fields, **change, "dwarf-version": 5})
        self.assert_refused("outside its directory", **{**fields, "output": "compiled/aarch64-unknown-none/debug/../../../../secret", "dwarf-version": 5})
        for properties in ({}, {"dwarf-version": 5, "archive-symbols": ["entry"]}):
            self.assert_refused("does not give one of output-pattern, archive-symbols, dwarf-version, exported-functions", **fields, **properties)

    def test_a_foreign_program_is_a_file_of_its_case_and_needs_a_c_compiler(self):
        target = "x86_64-unknown-linux-gnu"
        fields = {"procedure": "foreign-program", "target": target, "output": f"compiled/{target}/debug/libexample.a", "stdout": "line\n"}
        files = {**self.ENTRY["files"], "foreign/main.c": "int main(void) { return 0; }\n"}
        case = self.case(**fields, files=files, **{"foreign-program": "foreign/main.c"})
        self.assertEqual((case.requires, case.stdout), (["c-compiler"], "line\n"))
        self.assertEqual(case.extra, {"procedure": "foreign-program", "output": fields["output"], "foreign-program": "foreign/main.c"})
        self.assert_refused("does not hold its foreign program main.c", **fields, files=files, **{"foreign-program": "main.c"})
        self.assert_refused("is not a file below the folder of the case's target and profile",
                            **{**fields, "output": "libexample.a"}, files=files, **{"foreign-program": "foreign/main.c"})

    def test_a_line_of_an_unchecked_report_has_the_fields_of_section_8_5(self):
        line = "board\t{any}\tboards/board.ld\t{any}\t{any}\t{content}\t{any}"
        self.assertEqual(self.case(procedure="unchecked-report", **{"unchecked-lines": [line]}).extra["unchecked-lines"], [line])
        for wrong in (line.removesuffix("\t{any}"), line + "\t", ""):
            self.assert_refused("has not the 7 fields of Section 8.5", procedure="unchecked-report", **{"unchecked-lines": [line, wrong]})

    def test_every_target_of_the_matrix_is_hosted_or_freestanding(self):
        """The freestanding targets are those that Section 8.10 lists, and the rule refuses an identifier that fits both kinds or neither."""
        targets = command_cases.accepted_targets(specification.build.load_data())
        self.assertEqual((len(targets), len(set(targets))), (118, 118))
        listed = re.compile(r"-none(?:-|$)|-uefi$|-cuda$|^(?:wasm32|wasm64)-unknown-unknown$")
        freestanding = [target for target in targets if not command_cases.is_hosted(target)]
        self.assertEqual(freestanding, [target for target in targets if listed.search(target)])
        for target in ("x86_64", "x86_64-unknown", "riscv64gc-unknown-plan9", "x86_64-linux-none"):
            with self.subTest(target=target), self.assertRaises(cases.GenerationError):
                command_cases.is_hosted(target)

    def test_the_symbols_of_a_library_begin_with_the_hash_of_its_package_identity(self):
        """Errata E11 and E13, for a root package of version 1: its source, its directory and its compatibility line."""
        digits = hashlib.sha256(b"path+.\n\n1\n").hexdigest()[:16]
        module, name = "greeter.library", "greet"
        expected = f"_H16{digits}{len(module)}{module}{len(name)}{name}"
        curated = tomllib.loads(generate.CURATED.read_text(encoding="utf-8"))
        libraries = [entry for entry in curated["case"] if "archive-symbols" in entry]
        self.assertEqual({entry["id"] for entry in libraries}, {"compile-library", "compile-library-windows"})
        for entry in libraries:
            with self.subTest(case=entry["id"]):
                self.assertEqual(entry["archive-symbols"], [expected, "greeter_version"])

    def test_every_command_line_of_chapter_8_is_a_case_or_needs_what_a_package_alone_lacks(self):
        data = specification.build.load_data()
        blocks, _ = specification.chapter_blocks(data)
        shown = [
            line.removeprefix("huros ") for block in blocks if block.language == "console" and block.chapter.startswith("08-")
            for line in block.code.splitlines()
        ]
        lacking = {
            "compile --target aarch64-unknown-linux-musl --profile release", "check --target aarch64-unknown-none --report unchecked --report layout",
            "compile --target thumbv7em-none-eabihf --profile small --emit executable --emit assembly",
            "test --target thumbv7em-none-eabihf --profile small", "fetch --update textformat", "languageserver",
        }
        curated = tomllib.loads(generate.CURATED.read_text(encoding="utf-8"))
        (examples,) = (entry["command-statuses"] for entry in curated["case"] if entry["id"] == "command-examples")
        self.assertEqual(sorted(shown), sorted([*examples, *lacking]))
        self.assertEqual(set(examples.values()), {0})


class SpecificationVectorTests(unittest.TestCase):
    """The toolchain cases whose texts the specification gives, not the entries of tests/curated.toml."""

    @classmethod
    def setUpClass(cls):
        curated = tomllib.loads(generate.CURATED.read_text(encoding="utf-8"))
        cls.entries = {entry["id"]: entry for entry in curated["case"]}

    def block(self, language: str, code: str) -> specification.Block:
        return specification.Block(
            language=language, code=code, chapter="08-toolchain.md", line=9, section="8.12", heading="", title="", ordinal=1,
        )

    def test_the_content_hash_of_section_8_11_is_that_of_its_two_files(self):
        entry = self.entries["content-hash-vector"]
        case = toolchain_cases.content_hash_case(entry)
        self.assertEqual({path: len(content) for path, content in case.files.items()}, {"package/huros.toml": 43, "package/source/main.huros": 35})
        self.assertEqual((case.source, case.extra), ("package", {"content-hash": entry["content-hash"], "procedure": "content-hash"}))
        with self.assertRaisesRegex(cases.GenerationError, f"is {entry['content-hash']}, Section 8.11 says sha256:0"):
            toolchain_cases.content_hash_case({**entry, "content-hash": "sha256:0"})

    def test_the_lockfile_of_section_8_12_is_one_text_in_the_canonical_order(self):
        def lockfile(packages: list[dict[str, str]]) -> str:
            return "".join("[[package]]\n" + "".join(f'{key} = "{value}"\n' for key, value in package.items()) for package in packages)

        ordered = [
            {"source": "a", "line": "1"}, {"source": "a", "line": "2"}, {"source": "a", "directory": "b", "line": "1"},
            {"source": "a", "directory": "c", "line": "1"}, {"source": "b", "line": "1"},
        ]
        text = lockfile(ordered)
        case = toolchain_cases.lockfile_case([self.block("text", "[[package]]\n"), self.block("lock", text)])
        self.assertEqual((case.directory(), case.kind, case.milestone, case.section), ("toolchain/lockfile-canonical", "toolchain", 8, "8.12"))
        self.assertEqual((case.source, case.files, case.extra), ("huros.lock", {"huros.lock": text}, {"procedure": "lockfile-canonical"}))
        self.assertEqual(case.origin, "documentation/specification/source/chapters/08-toolchain.md:9")
        for first in range(len(ordered) - 1):
            swapped = [*ordered[:first], ordered[first + 1], ordered[first], *ordered[first + 2:]]
            with self.subTest(swapped=swapped), self.assertRaisesRegex(cases.GenerationError, "is not in the canonical order"):
                toolchain_cases.lockfile_case([self.block("lock", lockfile(swapped))])
        for blocks in ([], [self.block("lock", text)] * 2):
            with self.assertRaisesRegex(cases.GenerationError, f"expected one lockfile sample, found {len(blocks)}"):
                toolchain_cases.lockfile_case(blocks)

    def test_the_manifest_of_section_8_9_is_not_given_by_its_case(self):
        entry = {**self.entries["manifest-every-field"], "files": {"package/source/main.huros": "function main()\n    pass\n"}}
        manifest = self.block("toml", "[package]\n")
        case = toolchain_cases.manifest_case(entry, [self.block("text", ""), manifest])
        self.assertEqual(case.files, {"package/huros.toml": "[package]\n", **entry["files"]})
        with self.assertRaisesRegex(cases.GenerationError, "gives the manifest that Section 8.9 gives"):
            toolchain_cases.manifest_case({**entry, "files": {"package/huros.toml": "[package]\n"}}, [manifest])
        for blocks in ([], [manifest, manifest]):
            with self.assertRaisesRegex(cases.GenerationError, f"expected one manifest sample, found {len(blocks)}"):
                toolchain_cases.manifest_case(entry, blocks)

    SAMPLE = "pragma checks forbid bounds\nfunction f()\n    pass\n"

    def report_checks(self, sample: str = SAMPLE, blocks: list | None = None, **fields) -> cases.TestCase:
        fixed = {"category": "safety", "kind": "reject", "milestone": 5, "title": "", "origin": "", "source": "f.huros"}
        forbid = cases.TestCase(identifier="example-forbid-1", files={"f.huros": sample}, **fixed)
        report = [self.block("console", "huros check --report checks\n"), self.block("output", "a report\n")]
        return toolchain_cases.report_checks_case({**self.entries["report-checks"], **fields}, report if blocks is None else blocks, [forbid])

    def test_the_report_of_section_8_5_is_that_of_the_sample_without_its_pragma(self):
        case = self.report_checks()
        self.assertEqual((case.source, case.stdout, case.extra), ("package", "a report\n", {"procedure": "report-checks"}))
        self.assertEqual(case.files["package/source/increases.huros"], "function f()\n    pass\n")
        self.assertEqual(case.files["package/source/parse.huros"].split("\n")[40][19:32], "count + width")
        self.assertEqual(case.files.keys(), {"package/huros.toml", *(f"package/source/{name}.huros" for name in ("library", "increases", "parse"))})
        self.assertFalse(any(content.startswith("\n") for content in case.files.values()))

    def test_a_report_of_checks_whose_sources_changed_is_refused(self):
        output = self.block("output", "a report\n")
        command = self.block("console", "huros check --report checks\n")
        parse = self.entries["report-checks"]["parse"]
        refused = {
            "no longer starts with its pragma line": {"sample": "function f()\n    pass\n"},
            "expected one output block after the huros check --report checks command": {"blocks": [command, command, output, command, output]},
            "parse.huros must have count [+] width at line 41, column 20": {"parse": "\n" + parse},
            "report-checks: increases.huros": {"sample": "pragma checks forbid bounds\nfunction function\n"},
            "report-checks: library.huros": {"library": "function function\n"},
        }
        for reason, fields in refused.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(cases.GenerationError, reason):
                self.report_checks(**fields)
        others = self.block("console", "huros check\n"), self.block("text", command.code)
        for blocks in ([command], [output], *([other, output] for other in others), [command, self.block("text", ""), output]):
            with self.subTest(blocks=blocks), self.assertRaisesRegex(cases.GenerationError, "expected one output block"):
                self.report_checks(blocks=blocks)
        for text in ("\n".join(parse.split("\n")[:40]), parse.replace("count + width", " count + width")):
            with self.subTest(text=text[-40:]), self.assertRaisesRegex(cases.GenerationError, "parse.huros must have"):
                self.report_checks(parse=text)
        with self.assertRaisesRegex(cases.GenerationError, "the rejected sample of Section 5.12 that report-checks uses is missing"):
            toolchain_cases.report_checks_case(self.entries["report-checks"], [command, output], [])


class FetchEntryTests(unittest.TestCase):
    """What the generator takes from the entry of a fetch case."""

    RELEASE = "repositories/alpha/1.0.0"
    MANIFEST = '[dependencies.alpha]\nrepository = "{repository:alpha}"\ncommit = "{commit:alpha@1.0.0}"\n'
    FILES = {
        "package/huros.toml": MANIFEST,
        f"{RELEASE}/huros.toml": '[package]\nname = "alpha"\nversion = "1.0.0"\n',
        f"{RELEASE}/source/library.huros": 'function f()\n    unchecked "a reason"\n        pass\n',
    }
    LOCK = '[[package]]\nname = "alpha"\ncommit = "{commit:alpha@1.0.0}"\ncontent = "{content:alpha@1.0.0}"\n'

    def expect(self, files: dict[str, str] | None = None, **fields) -> cases.TestCase:
        case = cases.TestCase(identifier="example", category="toolchain", kind="toolchain", milestone=8, title="", origin="")
        case.files = {**self.FILES, **(files or {})}
        dependency_cases.fetch_expectations({"id": "example", **fields}, case)
        return case

    def test_a_case_with_a_lockfile_expects_that_huros_fetch_succeeds(self):
        case = self.expect(lock="\n" + self.LOCK)
        self.assertEqual((case.files, case.extra, case.code), ({**self.FILES, "expected.lock": self.LOCK}, {"fetch-status": 0}, ""))
        item = {"package": "alpha@1.0.0", "file": "source/library.huros", "line": 2}
        links = [f"{self.RELEASE}/source/library.huros"]
        case = self.expect(lock=self.LOCK, vendored={"alpha-1.0.0": "alpha@1.0.0"}, unchecked=[item], **{"symbolic-links": links})
        self.assertEqual(case.extra, {
            "fetch-status": 0, "vendored": {"alpha-1.0.0": "alpha@1.0.0"}, "symbolic-links": links,
            "unchecked-lines": ["alpha\t{commit:alpha@1.0.0}\tsource/library.huros\t2\t{any}\t{content:alpha@1.0.0}\ta reason"],
        })
        for fields in ({"code": "H1101"}, {"fetch-status": 0}, {"fetch-status": 3}):
            with self.subTest(fields=fields), self.assertRaisesRegex(cases.GenerationError, "gives a lockfile, so huros fetch succeeds"):
                self.expect(lock=self.LOCK, **fields)
        with self.assertRaisesRegex(cases.GenerationError, "its lockfile may not hold {shortcommit:alpha@1.0.0}"):
            self.expect(lock='commit = "{shortcommit:alpha@1.0.0}"\n')

    def test_a_case_without_a_lockfile_gives_the_code_and_the_exit_status_of_a_failure(self):
        case = self.expect(code="H1101", **{"fetch-status": 3})
        self.assertEqual((case.files, case.code, case.extra), (self.FILES, "H1101", {"fetch-status": 3}))
        incomplete = "needs a lockfile, or a code and an exit status other than 0"
        for fields in ({}, {"code": "H1101"}, {"fetch-status": 3}, {"code": "H1101", "fetch-status": 0}):
            with self.subTest(fields=fields), self.assertRaisesRegex(cases.GenerationError, incomplete):
                self.expect(**fields)
        for fields in ({"vendored": {}}, {"unchecked": []}):
            with self.subTest(fields=fields), self.assertRaisesRegex(cases.GenerationError, "an unchecked report but no lockfile"):
                self.expect(code="H1101", **{"fetch-status": 3, **fields})

    def test_a_case_may_give_options_and_the_lockfile_that_its_package_has(self):
        case = self.expect({"package/huros.lock": self.LOCK}, lock=self.LOCK, **{"fetch-options": ["--locked"]})
        self.assertEqual(case.extra, {"fetch-status": 0, "fetch-options": ["--locked"]})
        self.assertEqual(case.files["package/huros.lock"], self.LOCK)
        for options in ([], ["--vendor"], ["--locked", "--quiet"]):
            with self.subTest(options=options), self.assertRaisesRegex(cases.GenerationError, "gives the options .*, which are not options of"):
                self.expect(lock=self.LOCK, **{"fetch-options": options})

    def test_placeholders_stand_in_manifests_and_lockfiles_and_those_of_a_release_name_repositories(self):
        reasons = {
            "package/huros.lock may not hold {shortcommit:alpha@1.0.0}": {"package/huros.lock": 'commit = "{shortcommit:alpha@1.0.0}"\n'},
            "alpha/huros.lock holds a placeholder": {"alpha/huros.lock": self.LOCK},
            f"{self.RELEASE}/huros.toml may not hold {{commit:alpha@1.0.0}}": {
                f"{self.RELEASE}/huros.toml": self.FILES[f"{self.RELEASE}/huros.toml"] + "# {repository:alpha} {commit:alpha@1.0.0}\n",
            },
            "package/huros.toml may not hold {content:alpha@1.0.0}": {"package/huros.toml": self.MANIFEST + "# {content:alpha@1.0.0}\n"},
            "package/source/main.huros holds a placeholder": {"package/source/main.huros": "# {repository:alpha}\n"},
        }
        for reason, files in reasons.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(cases.GenerationError, re.escape(reason)):
                self.expect(files, lock=self.LOCK)

    def test_the_releases_and_the_packages_of_a_case_are_those_of_its_repositories(self):
        manifest = '[package]\nname = "a"\nversion = "1.2.0"\n'
        files = {
            **self.FILES, "repositories/alpha/1.2.0/huros.toml": manifest, "repositories/alpha/1.2.0/tools/lint/huros.toml": manifest,
            "repositories/beta/2.0.0/notes": "",
        }
        self.assertEqual(dependency_cases.fetch_releases("case", files), (
            {"alpha": {"1.0.0", "1.2.0"}, "beta": {"2.0.0"}}, {"alpha@1.0.0", "alpha@1.2.0", "alpha@1.2.0/tools/lint"},
        ))
        for path in ("repositories/alpha/huros.toml", "repositories/alpha/1.0.0", "repositories/Alpha/1.0.0/notes", "repositories/alpha/1.0/notes"):
            with self.subTest(path=path), self.assertRaisesRegex(cases.GenerationError, f"{path} is not a file of repositories/NAME/RELEASE"):
                dependency_cases.fetch_releases("case", {path: manifest})
        with self.assertRaisesRegex(cases.GenerationError, "repositories/alpha/1.0.0/huros.toml states the version 1.2.0"):
            dependency_cases.fetch_releases("case", {"repositories/alpha/1.0.0/huros.toml": manifest})
        local = {"package/huros.toml": manifest, "package/alpha/huros.toml": manifest}
        self.assertEqual(dependency_cases.fetch_releases("case", local), ({}, set()))
        with self.assertRaisesRegex(cases.GenerationError, "fetch case case has no package that its root package could depend on"):
            dependency_cases.fetch_releases("case", {"package/huros.toml": manifest, "package/source/main.huros": ""})

    def test_a_placeholder_is_well_formed_and_names_what_the_case_holds(self):
        def check(text: str, kinds: set[str]) -> None:
            dependency_cases.check_placeholders("case", "its text", text, kinds, {"alpha": {"1.0.0"}}, {"alpha@1.0.0", "alpha@1.0.0/tools"})

        kinds = {"repository", "commit", "shortcommit", "content"}
        valid = (
            "{repository:alpha}", "{commit:alpha@1.0.0}", "{shortcommit:alpha@1.0.0}", "{content:alpha@1.0.0}", "{content:alpha@1.0.0/tools}",
        )
        check("".join(valid), kinds)
        for placeholder in valid:
            kind = placeholder[1:].split(":")[0]
            with self.subTest(placeholder=placeholder), self.assertRaisesRegex(cases.GenerationError, f"its text may not hold {placeholder}"):
                check("text " + placeholder, kinds - {kind})
        for placeholder in (
            "{repository:beta}", "{repository:alpha@1.0.0}", "{commit:alpha}", "{commit:alpha@2.0.0}", "{commit:alpha@1.0.0/tools}",
            "{content:alpha}", "{content:alpha@1.0.0/missing}", "{content:beta@1.0.0}",
        ):
            with self.subTest(placeholder=placeholder), self.assertRaisesRegex(cases.GenerationError, f"its text may not hold {placeholder}"):
                check(placeholder, kinds)
        for text in ("{repository:alpha", "{commit:Alpha@1.0.0}", "{content:alpha@1.0}", "{repository:alpha} {shortcommit:}"):
            with self.subTest(text=text), self.assertRaisesRegex(cases.GenerationError, "its text holds a malformed placeholder"):
                check(text, kinds)


class UncheckedLineTests(unittest.TestCase):
    """The lines of the unchecked report, which the generator writes from the reasons in the sources (Section 8.5)."""

    def test_a_reason_has_the_escapes_of_one_character(self):
        self.assertEqual(dependency_cases.plain_string_value(r"a \\ \" \n \r \t \0 \{ \} b"), "a \\ \" \n \r \t \0 { } b")
        for text in ("{value}", "a } b"):
            with self.subTest(text=text), self.assertRaisesRegex(cases.GenerationError, "has interpolation"):
                dependency_cases.plain_string_value(text)
        for text in (r"\u{41}", r"\x", "a\\"):
            with self.subTest(text=text), self.assertRaisesRegex(cases.GenerationError, "has an escape that is not one of one character"):
                dependency_cases.plain_string_value(text)

    def test_a_field_writes_a_backslash_a_tab_and_a_line_feed_as_escapes(self):
        self.assertEqual(dependency_cases.report_field("a\\b\tc\nd"), r"a\\b\tc\nd")


class AuditEntryTests(unittest.TestCase):
    """What the generator takes from the entry of an audit case."""

    MANIFEST = '[package]\nname = "app"\n\n[dependencies.guarded]\npath = "../dependency"\n'
    FILES = {
        "package/huros.toml": MANIFEST, "dependency/source/library.huros": 'function f()\n    unchecked "a reason"\n        pass\n',
        "change/source/library.huros": "",
    }

    def expect(self, **files: str) -> cases.TestCase:
        case = cases.TestCase(identifier="example", category="toolchain", kind="toolchain", milestone=8, title="", origin="")
        case.files = {**self.FILES, **files}
        entry = {"id": "example", "dependency": "guarded", "unchecked": [{"file": "source/library.huros", "line": 2}]}
        dependency_cases.audit_expectations(entry, case)
        return case

    def test_a_case_expects_the_lines_of_its_dependency_and_a_dependency_failure(self):
        self.assertEqual(self.expect().extra, {
            "dependency": "guarded", "audit-status": 3, "unchecked-lines": ["guarded\t{any}\tsource/library.huros\t2\t{any}\t{content}\ta reason"],
        })

    def test_the_manifest_ends_with_the_dependency_whose_files_the_change_replaces(self):
        manifests = (
            self.MANIFEST + "[build]\n", self.MANIFEST.replace("../dependency", "../other"), self.MANIFEST + "audit = \"0\"\n",
            self.MANIFEST.replace("guarded", "other"), "",
        )
        for manifest in manifests:
            with self.subTest(manifest=manifest), self.assertRaisesRegex(cases.GenerationError, r"does not end with \[dependencies.guarded\]"):
                self.expect(**{"package/huros.toml": manifest})
        with self.assertRaisesRegex(cases.GenerationError, "change/source/main.huros replaces no file of the dependency"):
            self.expect(**{"change/source/main.huros": ""})


class RefusedDependencyItemTests(unittest.TestCase):
    """The items of fetch cases that the generator refuses, since the runner could not check what they state."""

    LOCK = 'content = "{content:alpha@1.0.0}"\ncontent = "{content:beta@2.0.0}"\n'
    RELEASES = {"alpha": {"1.0.0"}, "beta": {"2.0.0"}}
    PACKAGES = {"alpha@1.0.0", "beta@2.0.0"}

    def vendored(self, folders: dict[str, str]) -> dict[str, str]:
        return dependency_cases.vendored_folders({"id": "case", "vendored": folders}, self.LOCK, self.RELEASES, self.PACKAGES)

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
            with self.subTest(folders=folders), self.assertRaises(cases.GenerationError):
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
        self.assertEqual(dependency_cases.fetched_unchecked_lines({"id": "case", "unchecked": [item]}, lock, files), [expected])
        selected = lock.replace('commit = "', 'selected = "1.0.0"\ncommit = "')
        self.assertIn("alpha\t1.0.0\t", dependency_cases.fetched_unchecked_lines({"id": "case", "unchecked": [item]}, selected, files)[0])
        by_path = '[[package]]\nname = "local"\nsource = "path+../local"\n'
        self.assertEqual(dependency_cases.fetched_unchecked_lines({"id": "case", "unchecked": [item]}, by_path + lock, files), [expected])
        for change in ({"package": "beta@1.0.0"}, {"file": "source/main.huros"}, {"line": 1}, {"line": 0}, {"line": 9}):
            with self.subTest(change=change), self.assertRaises(cases.GenerationError):
                dependency_cases.fetched_unchecked_lines({"id": "case", "unchecked": [{**item, **change}]}, lock, files)

    def test_a_file_that_a_commit_holds_in_a_way_of_its_own_is_one_of_a_release_and_no_manifest(self):
        files = {"package/notes": "", "repositories/alpha/1.0.0/notes": "", "repositories/alpha/1.0.0/huros.toml": ""}
        entry = {"id": "case", "symbolic-links": ["repositories/alpha/1.0.0/notes"]}
        self.assertEqual(dependency_cases.special_files(entry, files), {"symbolic-links": ["repositories/alpha/1.0.0/notes"]})
        for field in dependency_cases.SPECIAL_FILE_FIELDS:
            for path in ("package/notes", "repositories/alpha/1.0.0/missing", "repositories/alpha/1.0.0/huros.toml"):
                with self.subTest(field=field, path=path), self.assertRaises(cases.GenerationError):
                    dependency_cases.special_files({"id": "case", field: [path]}, files)


if __name__ == "__main__":
    unittest.main()
