"""
Unit tests of the generator of the conformance suite, tests/generate.py, and of the programs
it takes from the specification, tests/specification.py, tests/sample_cases.py and
tests/library_cases.py. tests/test_cases.py, tests/test_review_log.py,
tests/test_counterexamples.py and tests/test_toolchain_cases.py test its other modules.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import contextlib
import io
import os
import re
import sys
import tempfile
import textwrap
import tomllib
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import capabilities  # noqa: E402
import cases  # noqa: E402
import command_cases  # noqa: E402
import generate  # noqa: E402
import library_cases  # noqa: E402
import sample_cases  # noqa: E402
import specification  # noqa: E402


class SuiteWritingTests(unittest.TestCase):
    """What the generator writes into tests/, and how it compares a fresh generation with it."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.tests = Path(folder.name)
        self.generated = {"safety/first/test.toml": "first", "types/second/test.toml": "second"}

    def write(self, path: Path, content: str) -> None:
        """Writes a file with a fixed time, so that only its content can tell it from another of its size."""
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        os.utime(path, (0, 0))

    def generation(self, root: Path) -> dict[str, int]:
        for path, content in self.generated.items():
            self.write(root / path, content)
        return {"run": 1, "check": len(self.generated) - 1}

    def run_generator(self, *words: str) -> tuple[int, str, str]:
        output, errors = io.StringIO(), io.StringIO()
        with (
            mock.patch.object(generate, "TESTS", self.tests), mock.patch.object(generate, "generate", self.generation),
            mock.patch.object(sys, "argv", ["generate.py", *words]), contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors),
        ):
            status = generate.main()
        return status, output.getvalue(), errors.getvalue()

    def files(self) -> dict[str, str]:
        return {path.relative_to(self.tests).as_posix(): path.read_text(encoding="utf-8") for path in self.tests.rglob("*") if path.is_file()}

    def test_a_generation_replaces_the_generated_directories_and_no_other(self):
        written_by_hand = {"targets/host.toml": "host", "curated.toml": "curated"}
        for path, content in {**written_by_hand, "safety/stale/test.toml": "stale", "library/stale.toml": "stale"}.items():
            self.write(self.tests / path, content)
        self.assertEqual(self.run_generator(), (0, "wrote 2 cases (1 check, 1 run)\n", ""))
        self.assertEqual(self.files(), {**self.generated, **written_by_hand})
        self.assertEqual({path.name for path in self.tests.iterdir() if path.is_dir()}, {*generate.GENERATED_CATEGORIES, "targets"})

    def test_a_check_names_every_difference_and_writes_nothing(self):
        self.run_generator()
        self.assertEqual(self.run_generator("--check"), (0, "tests/ matches a fresh generation (1 check, 1 run)\n", ""))
        self.write(self.tests / "types/second/test.toml", "SECOND")
        self.write(self.tests / "types/stale.toml", "stale")
        self.generated["lexical/third/test.toml"] = "third"
        before = self.files()
        self.assertEqual(self.run_generator("--check"), (1, "", textwrap.dedent("""\
            missing: tests/lexical/third/test.toml
            not generated: tests/types/stale.toml
            differs: tests/types/second/test.toml
            tests/ differs from a fresh generation in 3 files; run python3 tests/generate.py
            """)))
        self.assertEqual(self.files(), before)

    def test_a_generation_that_fails_or_cannot_be_written_gives_status_1(self):
        for error in (cases.GenerationError("a reason"), specification.build.BuildError("a reason")):
            with self.subTest(error=type(error).__name__), mock.patch.object(self, "generation", side_effect=error):
                self.assertEqual(self.run_generator(), (1, "", "generation failed: a reason\n"))
        self.write(self.tests / "lexical", "a file where a directory belongs")
        status, output, errors = self.run_generator()
        self.assertEqual((status, output), (1, ""))
        self.assertRegex(errors, "^cannot replace tests/lexical: .*Not a directory")


class ChapterTests(unittest.TestCase):
    """The fenced blocks and the section numbers of the chapters, tests/specification.py."""

    CHAPTERS = {
        "00-preface.md": "# Preface {#preface .unnumbered}\n\n## Use {#use}\n",
        "01-first.md": textwrap.dedent("""\
            # First {#first}

            ```huros
            function main()
            # Not a heading {#none}
            ```

            ## Rules {#rules}

            <!-- generate: table -->

            ### Values {#values}

            ```
            plain
            ```

            ```output
            line
            ```

            ### Places {#places}

            ## Notes {#notes .unnumbered}

            ## Limits {#limits}

            #### Skipping {#skipping}

            ### Sizes {#sizes}
            """),
        "02-second.md": "# Second {#second}\n\n#### Deep {#deep}\n\n## Rules {#second-rules}\n",
        "91-grammar.md": "# Grammar {#grammar .appendix}\n\n## Tokens {#tokens}\n",
        "92-index.md": "# Index {#index .appendix}\n",
    }

    def read(self, generated: str) -> tuple[list[specification.Block], dict[str, str]]:
        with tempfile.TemporaryDirectory() as folder:
            for name, text in self.CHAPTERS.items():
                (Path(folder) / name).write_text(text, encoding="utf-8")
            producers = {"table": lambda data: generated}
            with mock.patch.object(specification, "CHAPTERS", Path(folder)), mock.patch.dict(specification.generators.PRODUCERS, producers):
                return specification.chapter_blocks({})

    def test_headings_are_numbered_as_in_the_pdf(self):
        _, sections = self.read("a table\n")
        self.assertEqual(sections, {
            "preface": "", "use": "", "first": "1", "rules": "1.1", "values": "1.1.1", "places": "1.1.2", "notes": "", "limits": "1.2",
            "skipping": "1.2.0.1", "sizes": "1.2.1", "second": "2", "deep": "2.0.0.1", "second-rules": "2.1", "grammar": "A", "tokens": "A.1",
            "index": "B",
        })

    def test_a_block_has_its_line_in_the_source_and_its_place_below_its_heading(self):
        blocks, _ = self.read("a table\nof three\nlines\n")
        first = {"chapter": "01-first.md", "section": "1", "heading": "first", "title": "First"}
        values = {"chapter": "01-first.md", "section": "1.1.1", "heading": "values", "title": "Values"}
        self.assertEqual(blocks, [
            specification.Block("huros", "function main()\n# Not a heading {#none}\n", line=3, ordinal=1, **first),
            specification.Block("text", "plain\n", line=14, ordinal=1, **values),
            specification.Block("output", "line\n", line=18, ordinal=2, **values),
        ])

    def test_a_generated_section_adds_no_block(self):
        with self.assertRaisesRegex(cases.GenerationError, "01-first.md: generated sections added or removed fenced blocks"):
            self.read("```\nadded\n```\n")


class SampleTests(unittest.TestCase):
    """The cases of the chapters' samples, tests/sample_cases.py."""

    PROGRAM = "function main()\n    pass\n"
    MODULE = "function f()\n    pass\n"
    DIAGNOSTIC = "error H0401 in moved.huros at line 3, column 11\n  a message\n"
    TRAP = "trap T0003 in division.huros at line 2, column 12, in function main\n"

    def block(self, language: str, code: str, **place) -> specification.Block:
        fields = {"chapter": "05-safety.md", "line": 7, "section": "5.4", "heading": "moves", "title": "Moves", "ordinal": 1, **place}
        return specification.Block(language=language, code=code, **fields)

    def sample(self, language: str, code: str, **expected: str) -> cases.TestCase:
        blocks = [self.block(language, code), *(self.block(name, text) for name, text in expected.items())]
        (case,) = sample_cases.chapter_cases(blocks, {})
        return case

    def test_a_rejected_sample_has_the_code_the_file_and_the_text_of_its_diagnostic(self):
        case = self.sample("huros-reject", self.PROGRAM, diagnostic=self.DIAGNOSTIC)
        self.assertEqual((case.kind, case.code, case.diagnostic, case.milestone), ("reject", "H0401", self.DIAGNOSTIC, 5))
        self.assertEqual((case.source, case.files), ("moved.huros", {"moved.huros": self.PROGRAM}))
        self.assertEqual((case.directory(), case.section, case.title), ("safety/moves-1", "5.4", "Moves"))
        self.assertEqual(case.origin, "documentation/specification/source/chapters/05-safety.md:7")
        statements = self.sample("huros-reject-fragment", "pass\n", diagnostic=self.DIAGNOSTIC)
        self.assertEqual(statements.files, {"moved.huros": self.PROGRAM})

    def test_a_rejected_sample_without_a_diagnostic_of_section_8_13_is_refused(self):
        refused = {
            "a rejected sample has no diagnostic": {},
            "does not end its last line with one line feed": {"diagnostic": self.DIAGNOSTIC.rstrip("\n")},
            "does not start with the format of Section 8.13": {"diagnostic": "error H0401 at line 3\n"},
        }
        for reason, expected in refused.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(cases.GenerationError, f"05-safety.md:7: .*{reason}"):
                self.sample("huros-reject", self.PROGRAM, **expected)
        with self.assertRaisesRegex(cases.GenerationError, "does not end its last line with one line feed"):
            self.sample("huros-reject", self.PROGRAM, diagnostic=self.DIAGNOSTIC + "\n")

    def test_an_accepted_sample_is_checked_runs_or_traps_as_its_blocks_say(self):
        failure = "error: no input\n"
        kinds = {
            ("check", "any", None, None, 5): {},
            ("run", "empty", "line\n", "", 6): {"output": "line\n"},
            ("run", "exact", "", failure, 6): {"stderr": failure},
            ("run", "exact", "line\n", failure, 6): {"output": "line\n", "stderr": failure},
            ("trap", "prefix", "line\n", self.TRAP, 6): {"output": "line\n", "stderr": self.TRAP},
        }
        for expected, blocks in kinds.items():
            for language, code in (("huros", self.PROGRAM), ("huros-fragment", "pass\n")):
                with self.subTest(blocks=blocks, language=language):
                    case = self.sample(language, code, **blocks)
                    self.assertEqual((case.kind, case.stderr_mode, case.stdout, case.stderr, case.milestone), expected)
                    source, code = ("division.huros", "T0003") if case.kind == "trap" else ("sample.huros", "")
                    self.assertEqual((case.source, case.files, case.code), (source, {source: self.PROGRAM}, code))
        with self.assertRaisesRegex(cases.GenerationError, "05-safety.md:7: a module fragment has an output block"):
            self.sample("huros", self.MODULE, output="line\n")
        with self.assertRaisesRegex(cases.GenerationError, "05-safety.md:7: an accepted sample has a diagnostic"):
            self.sample("huros", self.PROGRAM, diagnostic=self.DIAGNOSTIC)

    def test_the_correction_of_a_rejected_sample_stands_in_its_file(self):
        rejected = [self.block("huros-reject", self.PROGRAM), self.block("diagnostic", self.DIAGNOSTIC)]
        correction = self.block("huros", self.MODULE, ordinal=2)
        for between, source in (([], "moved.huros"), ([self.block("console", "huros check\n")], "sample.huros"), ([correction], "sample.huros")):
            with self.subTest(between=between):
                self.assertEqual(sample_cases.chapter_cases([*rejected, *between, correction], {})[-1].source, source)

    def test_a_block_says_what_the_sample_directly_before_it_does(self):
        output = self.block("output", "line\n")
        program = self.block("huros", self.PROGRAM)
        for between in (self.block("text", "a table\n"), self.block("huros", self.PROGRAM, ordinal=2), None):
            following = [between, output] if between else [self.block("output", "line\n", chapter="06-semantics.md")]
            with self.subTest(between=between):
                self.assertEqual(sample_cases.chapter_cases([program, *following], {})[0].kind, "check")

    def test_a_sample_that_does_not_parse_is_refused(self):
        for language in ("huros", "huros-fragment"):
            with self.subTest(language=language), self.assertRaisesRegex(cases.GenerationError, "a sample does not parse: "):
                self.sample(language, "function function\n")

    def test_statements_become_the_body_of_main(self):
        self.assertEqual(sample_cases.wrap_statements("pass\n\nif true\n    pass\n"), "function main()\n    pass\n\n    if true\n        pass\n")

    def test_a_sample_says_which_target_or_architecture_it_needs(self):
        entry = "pragma entry\nfunction never reset()\n    while true\n        pass\n"
        handler = "pragma callingconvention interrupt\nfunction tick()\n    pass\n"
        for code in (entry, handler):
            with self.subTest(code=code):
                case = self.sample("huros", code)
                self.assertEqual((case.target, case.requires, case.milestone), ("thumbv7em-none-eabihf", [], 10))
        condition = "function main()\n    if target.architecture == x64\n        pass\n"
        case = self.sample("huros", condition, output="")
        self.assertEqual((case.target, case.requires, case.milestone), ("", ["hosted", "x64"], 6))


class LibraryExampleTests(unittest.TestCase):
    """The cases of the examples of Chapter 9, tests/library_cases.py."""

    ENTRY = {"name": "area", "example": "pass\n", "output": "area\n"}
    KERNEL = {
        "name": "mine",
        "declarations": (
            "pragma callingconvention ptxkernel\n"
            "export function copy(view of float32 input, take gpu.outputview of integer output)\n"
            "    pass\n"
        ),
    }

    def cases(self, *entries: dict, name: str = "mathematics", **fields) -> list[cases.TestCase]:
        module = {"name": name, "functions": list(entries), **fields}
        return library_cases.library_cases({"stdlib": {"modules": [module]}}, {}, {f"library-{name}": "9.6"})

    def test_an_entry_runs_its_example_and_a_second_one_of_its_name_has_a_number(self):
        first, second = self.cases(self.ENTRY, {**self.ENTRY, "output": "line\n"})
        self.assertEqual((first.directory(), second.directory()), ("library/mathematics/area", "library/mathematics/area-2"))
        self.assertEqual((first.kind, first.milestone, first.section, first.title), ("run", 7, "9.6", "mathematics.area"))
        self.assertEqual(first.files, {"example.huros": "import mathematics\n\nfunction main()\n    pass\n"})
        self.assertEqual(second.origin, "documentation/specification/source/data, module mathematics, entry area #2")

    def test_the_constants_of_a_module_share_one_example(self):
        constants = {"constants": [{"name": "pi"}], "constants_example": "pass\n", "constants_imports": ["text"], "constants_output": "line\n"}
        case, _ = self.cases(self.ENTRY, **constants)
        self.assertEqual([case.identifier for case in self.cases(**constants)], ["mathematics/constants"])
        self.assertEqual((case.directory(), case.stdout), ("library/mathematics/constants", "line\n"))
        self.assertEqual(case.files, {"example.huros": "import mathematics\nimport text\n\nfunction main()\n    pass\n"})

    def test_an_entry_fixes_both_streams_or_leaves_both_open(self):
        modes = {
            ("any", None, None): {"output": None},
            ("empty", "line\n", ""): {"output": "line\n"},
            ("exact", "", "error\n"): {"output": None, "stderr": "error\n"},
        }
        for expected, fields in modes.items():
            with self.subTest(fields=fields):
                (case,) = self.cases({**self.ENTRY, **fields})
                self.assertEqual((case.stderr_mode, case.stdout, case.stderr), expected)
        for key in ("output", "stderr"):
            refusal = f"library mathematics.area: {key} does not end with a line feed"
            with self.subTest(key=key), self.assertRaisesRegex(cases.GenerationError, refusal):
                self.cases({**self.ENTRY, key: "line"})

    def test_an_example_for_another_target_belongs_to_the_last_milestone(self):
        declaration = {"name": "area", "declarations": "function f()\n    pass\n"}
        targets = {
            ("run", "thumbv7em-none-eabihf"): self.cases({**self.ENTRY, "harness": "freestanding"}),
            ("check", "thumbv7em-none-eabihf"): self.cases(declaration),
            ("check", "nvptx64-nvidia-cuda"): self.cases(self.KERNEL, name="gpu"),
        }
        for expected, (case, *_) in targets.items():
            with self.subTest(expected=expected):
                self.assertEqual((case.kind, case.target, case.milestone, case.requires), (*expected, 10, []))

    def test_an_example_in_the_harness_is_a_package_with_the_result_region_of_section_9_5(self):
        """Without a manifest that gives it a region, an example that creates a string is H0408 on the board (Section 5.7)."""
        (example,) = self.cases({**self.ENTRY, "harness": "freestanding", "example": 'report("{1}")\n'})
        harness = library_cases.harness_case({"library-conventions": "9.5"})
        for case, body in ((example, '    report("{1}")\n'), (harness, "    pass\n")):
            with self.subTest(case=case.directory()):
                self.assertEqual((case.source, sorted(case.files)), ("package", ["package/huros.toml", "package/source/main.huros"]))
                self.assertEqual(tomllib.loads(case.files["package/huros.toml"])["build"], {"resultregion": 4096})
                self.assertIn(f"function example()\n{body}", case.files["package/source/main.huros"])

    def test_an_example_that_loads_kernels_has_those_of_the_mine_example(self):
        loading = {**self.ENTRY, "example": 'print("{embedfile("kernels.ptx").length}")\n'}
        case, *_ = self.cases(loading, self.KERNEL, name="gpu")
        self.assertEqual((case.kind, case.target, case.requires, case.milestone), ("run", "", ["hosted"], 10))
        self.assertEqual((case.source, case.kernels), ("example.huros", "kernels.huros"))
        self.assertEqual(case.files["kernels.huros"], f"import gpu\n\n{self.KERNEL['declarations']}")
        self.assertEqual(tomllib.loads(cases.test_toml(case))["kernels"], "kernels.huros")
        for name, entry in (("gpu", self.ENTRY), ("mathematics", loading)):
            with self.subTest(module=name):
                (case,) = self.cases(entry, name=name)
                self.assertEqual((case.kernels, list(case.files), case.milestone), ("", ["example.huros"], 7))
                self.assertNotIn("kernels", tomllib.loads(cases.test_toml(case)))

    def test_the_kernel_of_an_example_is_checked_and_launched(self):
        """Section 9.5: one block of 32 threads, and a buffer of 32 elements for each view and outputview."""
        checked, launched = self.cases(self.KERNEL, name="gpu")
        self.assertEqual((checked.directory(), checked.kind, checked.kernels), ("library/gpu/mine", "check", ""))
        self.assertEqual((launched.directory(), launched.kind, launched.target), ("library/gpu/mine-launch", "run", ""))
        self.assertEqual((launched.requires, launched.milestone, launched.section), (["hosted", "nvptx"], 10, "9.6"))
        self.assertEqual((launched.stdout, launched.stderr, launched.stderr_mode), ("", "", "empty"))
        self.assertEqual((launched.source, launched.kernels), ("launch.huros", "kernels.huros"))
        self.assertEqual(launched.files["kernels.huros"], checked.files["example.huros"])
        self.assertEqual(launched.missing_embedded_files(), [])
        for line in (
            "    constant inputbuffer = must card.allocatebuffer of float32 (32)\n",
            "    constant outputbuffer = must card.allocatebuffer of integer (32)\n",
            "    constant arguments = [inputbuffer.asargument(), outputbuffer.asargument()]\n",
            "            pointer of unsignedinteger8.fromaddress(addressof(arguments[0]).address),\n",
            "            pointer of unsignedinteger8.fromaddress(addressof(arguments[1]).address)]\n",
            '        must code.launch("copy", [1, 1, 1], [32, 1, 1], addresses)\n    must card.synchronize()\n',
        ):
            self.assertEqual(launched.files["launch.huros"].count(line), 1, line)

    def test_a_kernel_that_no_generated_program_can_launch_is_refused(self):
        kernel = self.KERNEL["declarations"]
        refused = {
            "no kernel": kernel.replace("pragma callingconvention ptxkernel\n", ""),
            "no parameter": kernel.replace("view of float32 input, take gpu.outputview of integer output", ""),
            "a parameter that is no buffer": kernel.replace("view of float32 input", "integer count"),
        }
        for reason, declarations in refused.items():
            message = "library gpu.mine: the example declares no kernel whose parameters are views and outputviews"
            with self.subTest(reason=reason), self.assertRaisesRegex(cases.GenerationError, message):
                self.cases({**self.KERNEL, "declarations": declarations}, name="gpu")

    def test_a_module_without_entries_has_no_case(self):
        self.assertEqual(library_cases.library_cases({"stdlib": {"modules": [{"name": "text"}]}}, {}, {"library-text": "9.7"}), [])

    def test_the_harness_is_a_program_that_the_reference_board_accepts(self):
        case = library_cases.harness_case({"library-conventions": "9.5"})
        self.assertEqual((case.directory(), case.kind, case.target), ("library/freestanding-harness", "check", "thumbv7em-none-eabihf"))
        self.assertEqual((case.milestone, case.section), (10, "9.5"))
        self.assertEqual(case.files["package/source/main.huros"], specification.generators.FREESTANDING_HARNESS)
        with (
            mock.patch.object(specification.generators, "FREESTANDING_HARNESS", "function function\n"),
            self.assertRaisesRegex(cases.GenerationError, "the freestanding harness"),
        ):
            library_cases.harness_case({"library-conventions": "9.5"})

    def test_a_module_or_harness_without_a_section_is_refused(self):
        with self.assertRaisesRegex(cases.GenerationError, "the PDF has no section for the text module"):
            library_cases.library_cases({"stdlib": {"modules": [{"name": "text"}]}}, {}, {"library-mathematics": "9.6"})
        with self.assertRaisesRegex(cases.GenerationError, "the PDF has no section for the conventions of the reference"):
            library_cases.harness_case({})

class CuratedInputTests(unittest.TestCase):
    def test_overrides_set_warnings_and_nothing_else(self):
        case = cases.TestCase(identifier="sample-1", category="library", kind="check", milestone=5, title="", origin="")
        override = {"case": "library/sample-1", "reason": "an erratum", "compiler-warnings": ["W0205 in a.huros at line 1, column 1"]}
        generate.apply_overrides({"override": [override]}, [case])
        self.assertEqual(case.compiler_warnings, ["W0205 in a.huros at line 1, column 1"])
        with self.assertRaises(cases.GenerationError):
            generate.apply_overrides({"override": [{**override, "case": "library/missing"}]}, [case])
        with self.assertRaises(cases.GenerationError):
            generate.apply_overrides({"override": [{**override, "stdout": "x"}]}, [case])

    def test_a_curated_program_runs_or_traps_and_gives_only_the_fields_of_its_kind(self):
        entry = {
            "id": "example", "category": "semantics", "milestone": 6, "title": "A title", "origin": "here", "section": "6.13",
            "source": "main.huros", "program": "function main()\n    pass\n",
        }
        ran = generate.curated_program_case({**entry, "kind": "run", "stdout": "line\n"}, {})
        self.assertEqual((ran.stdout, ran.stderr_mode, ran.requires), ("line\n", "empty", ["hosted"]))
        trapped = generate.curated_program_case({**entry, "kind": "trap", "code": "T0007"}, {})
        self.assertEqual((trapped.stdout, trapped.stderr_mode, trapped.stderr_pattern), ("", "pattern", "^trap T0007 "))
        refused = {
            "gives trap-report, which a program of the kind run does not read": {"kind": "run", "stdout": "", "trap-report": "trap"},
            "gives stdout, which a program of the kind trap does not read": {"kind": "trap", "code": "T0007", "stdout": ""},
            "gives target, which a program of the kind run does not read": {"kind": "run", "stdout": "", "target": "wasm32-wasip1"},
            "is of the kind check, and a curated program runs or traps": {"kind": "check"},
        }
        for reason, fields in refused.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(cases.GenerationError, reason):
                generate.curated_program_case({**entry, **fields}, {})

    def test_the_known_capabilities_are_those_of_decision_0008_and_include_those_of_every_configuration(self):
        decision = (generate.TESTS.parent / "documentation" / "decisions" / "0008-conformance-suite.md").read_text(encoding="utf-8")
        rows = decision.split("| Capability | Meaning |\n", 1)[1].split("\n\n", 1)[0].splitlines()[1:]
        self.assertEqual({name for row in rows for name in re.findall(r"`([^`]+)`", row.split(" | ")[0])}, capabilities.CAPABILITIES)
        for path in sorted((generate.TESTS / "targets").glob("*.toml")):
            with self.subTest(configuration=path.name):
                self.assertLessEqual(set(tomllib.loads(path.read_text(encoding="utf-8"))["capabilities"]), capabilities.CAPABILITIES)


class CaseCheckTests(unittest.TestCase):
    """What the generator refuses in any case, so that no configuration skips it and it lists its warnings."""

    FIELDS = {"identifier": "example", "category": "safety", "kind": "check", "milestone": 10, "title": "A title", "origin": "here"}

    def test_a_case_needs_a_target_of_the_matrix_known_capabilities_its_files_and_its_warnings(self):
        targets = command_cases.accepted_targets(specification.build.load_data())
        embedding = {"source": "a.huros", "files": {"a.huros": 'constant image = embedfile("b.ptx")\n'}}
        for fields in ({}, {"target": "wasm32-unknown-unknown"}, {"requires": ["hosted", "wasi"]}, {**embedding, "code": "H0316"}):
            with self.subTest(fields=fields):
                generate.check_case(cases.TestCase(**self.FIELDS, **fields), targets, frozenset())
        refused = {
            "safety/example names the target wasm32-unknown, which Section 8.10 does not accept": {"target": "wasm32-unknown"},
            "safety/example requires gpu, wasip1, which decision 0008 does not define": {"requires": ["wasip1", "hosted", "gpu"]},
            "safety/example embeds b.ptx, which it neither holds nor builds": embedding,
            "safety/example lists the warnings": {"source": "a.huros", "files": {"a.huros": "function trap()\n    pass\n"}},
        }
        for reason, fields in refused.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(cases.GenerationError, f"^{reason}"):
                generate.check_case(cases.TestCase(**self.FIELDS, **fields), targets, frozenset({"trap"}))

    def test_a_program_that_creates_a_string_on_a_freestanding_target_says_what_region_it_has(self):
        """Sections 5.7 and 6.12: the manifest gives a board its region, and nothing gives one to kernels and BPF programs."""
        creating, other = 'function string label(integer count)\n    return "tick {count}"\n', 'constant label = "tick \\{count\\}"\n'
        manifest = "[package]\n\n[build]\nresultregion = 0\n"
        board, kernel = "thumbv7em-none-eabihf", "nvptx64-nvidia-cuda"

        def check(target: str, code: str, files: dict[str, str]) -> None:
            fields = {**self.FIELDS, "kind": "reject-code" if code else "check", "code": code}
            generate.check_case(cases.TestCase(**fields, target=target, files=files), [target], frozenset())

        accepted = [
            ("", "", {"a.huros": creating}),
            ("wasm32-wasip1", "", {"a.huros": creating}),
            (board, "", {"a.huros": other, "a.txt": creating}),
            (board, "H0013", {"a.huros": 'constant label = "{"\n'}),
            (board, "", {"package/huros.toml": manifest, "package/source/a.huros": creating}),
            (kernel, "", {"a.huros": other}),
            (kernel, "H0408", {"a.huros": creating}),
        ]
        for target, code, files in accepted:
            with self.subTest(target=target, code=code, files=files):
                check(target, code, files)
        without = {"package/huros.toml": "[package]\n", "package/source/a.huros": creating}
        refused = [
            (board, "", without, "no manifest sets build.resultregion"),
            (board, "H0408", {"a.huros": creating}, "no manifest sets build.resultregion"),
            ("wasm32-unknown-unknown", "", {"a.huros": creating}, "no manifest sets build.resultregion"),
            (kernel, "", {"package/huros.toml": manifest, "package/source/a.huros": creating}, "which has no result region"),
            ("bpfel-unknown-none", "H0812", {"a.huros": creating}, "which has no result region"),
        ]
        for target, code, files, reason in refused:
            message = f"^safety/example creates a string for {target}, .*{reason} \\(H0408\\)$"
            with self.subTest(target=target, code=code, files=files), self.assertRaisesRegex(cases.GenerationError, message):
                check(target, code, files)

    def test_a_generation_checks_the_availability_lines_and_every_case(self):
        with tempfile.TemporaryDirectory() as folder:
            counterexample = cases.TestCase(**self.FIELDS, target="wasm32-unknown")
            with (
                mock.patch.object(generate, "library_cases", return_value=[]),
                mock.patch.object(generate, "counterexample_cases", return_value=([counterexample], "")),
                self.assertRaisesRegex(cases.GenerationError, "safety/example names the target wasm32-unknown"),
            ):
                generate.generate(Path(folder))
            with (
                mock.patch.object(specification.build, "load_data", return_value={"stdlib": {"modules": []}}),
                self.assertRaisesRegex(cases.GenerationError, "the availability line of atomics changed"),
            ):
                generate.generate(Path(folder))


if __name__ == "__main__":
    unittest.main()
