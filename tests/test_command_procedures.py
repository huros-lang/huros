"""
Unit tests of the toolchain procedures that check the commands of huros on one package,
against stand-in compilers, and of tests/object_files.py, which reads the files that huros
compile writes.

Run from the repository root:
    python3 -m unittest discover -s tests -p "test_*.py"
"""

from __future__ import annotations

import struct
import subprocess
import sys
import tomllib
import unittest
from pathlib import Path
from unittest import mock

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS))

import object_files  # noqa: E402
import run  # noqa: E402
from commands import CaseFailure  # noqa: E402
from packages import content_hash, package_files  # noqa: E402
from procedures import C_COMPILER_COMMAND  # noqa: E402
from stand_in_compiler import HOST, StandInCompilerCase, write_stand_in, write_test_toml  # noqa: E402

TOOLCHAIN = TESTS / "toolchain"
MACHINE_X64 = 0x8664
EXECUTABLE_ELF, SHARED_ELF, OBJECT_ELF = 2, 3, 1
MACHINE_AARCH64 = 183
# What follows the names of an import: a function of the module's first type, and a memory of at least one page.
FUNCTION_IMPORT = b"\0\0"
MEMORY_IMPORT = b"\2\0\1"


def suite_case(name: str) -> dict:
    return tomllib.loads((TOOLCHAIN / name / "test.toml").read_text(encoding="utf-8"))


def static_archive(symbols: list[str]) -> bytes:
    """A static archive whose only member is the index of these symbols, in the format of System V."""
    names = b"".join(symbol.encode() + b"\0" for symbol in symbols)
    index = struct.pack(">I", len(symbols)) + bytes(4 * len(symbols)) + names
    return b"!<arch>\n" + f"{'/':<16}{0:<12}{0:<6}{0:<6}{0:<8}{len(index):<10}`\n".encode() + index


def windows_executable(sections: dict[str, bytes]) -> bytes:
    """
    A Windows executable with these sections and one symbol. A section's name of more than
    eight bytes lies in the string table after the symbols, as linkers write it.
    """
    optional_header, symbol = bytes(16), bytes(18)
    headers, strings = b"", b""
    start = 64 + 24 + len(optional_header) + 40 * len(sections)
    for name, content in sections.items():
        field = name.encode()
        if len(field) > 8:
            field = f"/{4 + len(strings)}".encode()
            strings += name.encode() + b"\0"
        headers += struct.pack("<8sIIIIIIHHI", field, len(content), 0, len(content), start, 0, 0, 0, 0, 0)
        start += len(content)
    dos_header = b"MZ" + bytes(58) + struct.pack("<I", 64)
    file_header = b"PE\0\0" + struct.pack("<HHIIIHH", MACHINE_X64, len(sections), 0, start, 1, len(optional_header), 0)
    contents = b"".join(sections.values())
    return dos_header + file_header + optional_header + headers + contents + symbol + struct.pack("<I", 4 + len(strings)) + strings


def debugged_executable(version: int) -> bytes:
    """A Windows executable whose debug information is the header of one unit in this version of DWARF."""
    return windows_executable({".text": b"\xc3", ".debug_abbrev": b"\0", ".debug_info": struct.pack("<IH", 2, version)})


def elf_file(kind: int, machine: int) -> bytes:
    """The first fields of the header of a 64-bit little-endian ELF file."""
    return b"\x7fELF\x02\x01\x01" + bytes(9) + struct.pack("<HHI", kind, machine, 1)


def variable_length(number: int) -> bytes:
    """A number as a WebAssembly module writes its counts and lengths: seven bits in each byte, the lowest first."""
    encoded = bytearray()
    while number > 0x7F:
        encoded.append(number & 0x7F | 0x80)
        number >>= 7
    return bytes([*encoded, number])


def webassembly_section(number: int, content: bytes) -> bytes:
    return bytes([number]) + variable_length(len(content)) + content


def webassembly_module(functions: list[str], memories: tuple[str, ...] = ()) -> bytes:
    """A WebAssembly module that exports these functions and memories in its last section, after one that names its producer."""
    entries = [
        variable_length(len(name.encode())) + name.encode() + kind + variable_length(index)
        for kind, names in ((b"\0", functions), (b"\2", memories)) for index, name in enumerate(names)
    ]
    exports = variable_length(len(entries)) + b"".join(entries)
    return b"\0asm\x01\0\0\0" + webassembly_section(0, b"\tproducers") + webassembly_section(7, exports)


def importing_module(host: str, name: str, kind: bytes) -> bytes:
    """A WebAssembly module whose only import has this name in this host module, and this kind with what follows it."""
    names = b"".join(variable_length(len(part)) + part.encode() for part in (host, name))
    return b"\0asm\x01\0\0\0" + webassembly_section(0, b"\tproducers") + webassembly_section(2, variable_length(1) + names + kind)


class ObjectFileTests(unittest.TestCase):
    def test_the_symbols_of_an_archive_are_those_of_its_index(self):
        for symbols in ([], ["entry"], ["_H16second", "entry"]):
            with self.subTest(symbols=symbols):
                self.assertEqual(object_files.archive_symbols(static_archive(symbols)), symbols)

    def test_the_dwarf_version_is_that_of_the_first_unit(self):
        for version in (4, 5):
            with self.subTest(version=version):
                self.assertEqual(object_files.dwarf_version(debugged_executable(version)), version)

    def test_the_functions_of_a_module_are_those_of_its_exports(self):
        """A name or a section of more than 127 bytes has a length of two bytes, whose first is 0x80 for a name of 128."""
        for functions in ([], ["scaled"], ["touch", "scaled"], ["a" * 200, "caf\u00e9"], ["b" * 128]):
            for memories in ((), ("memory",)):
                with self.subTest(functions=functions, memories=memories):
                    self.assertEqual(object_files.exported_functions(webassembly_module(functions, memories)), functions)

    def test_a_file_cut_off_anywhere_fails_its_case(self):
        """The reason is then what the file lacks, and not an error that the runner did not expect."""
        files = (
            (object_files.archive_symbols, static_archive(["entry", "second"])),
            (object_files.dwarf_version, debugged_executable(5)),
            (object_files.exported_functions, webassembly_module(["scaled", "touch"], ("memory",))),
        )
        for read, whole in files:
            for length in range(len(whole)):
                with self.subTest(read=read.__name__, length=length), self.assertRaises(CaseFailure):
                    read(whole[:length])

    def test_a_file_of_another_kind_fails_with_what_it_lacks(self):
        archive, module = static_archive(["entry"]), webassembly_module(["entry"])
        faults = (
            (object_files.archive_symbols, archive.replace(b"!<arch>", b"!<thin>"), "is not a static archive that begins with an index"),
            (object_files.archive_symbols, archive.replace(b"/ ", b"a ", 1), "is not a static archive that begins with an index"),
            (object_files.archive_symbols, archive.replace(b"entry", b"entr\xff"), "cannot be read"),
            (object_files.dwarf_version, windows_executable({".text": b"\xc3"}), "has no section .debug_info"),
            (object_files.dwarf_version, windows_executable({".text": b"\xc3"}).replace(b"PE\0\0", b"NE\0\0"), "is not a Windows executable"),
            (object_files.exported_functions, archive, "is not a WebAssembly module"),
            (object_files.exported_functions, module[:8] + webassembly_section(0, b"\tproducers"), "exports nothing"),
            (object_files.exported_functions, module.replace(b"entry", b"entr\xff"), "cannot be read"),
        )
        for read, content, reason in faults:
            with self.subTest(reason=reason), self.assertRaisesRegex(CaseFailure, reason):
                read(content)


class CommandProcedureTests(StandInCompilerCase):
    """The procedures of the suite's own cases, against stand-in compilers that behave and against ones that do not."""

    def test_command_statuses_runs_each_line_in_its_order_and_for_the_target_of_the_case(self):
        log = self.root / "log"
        compiler = write_stand_in(self.root, f"""
            with open({str(log)!r}, "a") as lines:
                lines.write(repr(sys.argv[1:]) + "\\n")
            sys.exit(2 if sys.argv[1] == "new" else 0)
            """)
        directory = self.case_directory(
            {"kind": "toolchain", "milestone": 10, "source": "package", "target": "wasm32-unknown-unknown", "procedure": "command-statuses",
             "command-statuses": {"test --filter returns": 0, "new": 2}},
            {"package/huros.toml": "[package]\n"},
        )
        run.run_case(str(compiler), directory, HOST, None)
        options = ["--color", "never", "--target", "wasm32-unknown-unknown"]
        self.assertEqual(log.read_text(encoding="utf-8").splitlines(), [repr(["test", *options, "--filter", "returns"]), repr(["new", *options])])

    def test_command_statuses_gives_every_line_the_standard_input_of_the_case(self):
        log = self.root / "log"
        compiler = write_stand_in(self.root, f"""
            with open({str(log)!r}, "a") as inputs:
                inputs.write(repr(sys.stdin.buffer.read()) + "\\n")
            """)
        fields = {"kind": "toolchain", "milestone": 8, "source": "package", "procedure": "command-statuses", "command-statuses": {"test": 0, "run": 0}}
        directory = self.case_directory({**fields, "standard-input": "caf\u00e9\n"}, {"package/huros.toml": "[package]\n"})
        run.run_case(str(compiler), directory, HOST, None)
        write_test_toml(directory, fields)
        run.run_case(str(compiler), directory, HOST, None)
        self.assertEqual(log.read_text(encoding="utf-8").splitlines(), [repr("caf\u00e9\n".encode("utf-8"))] * 2 + [repr(b"")] * 2)

    def test_command_statuses_fails_at_the_first_line_with_another_status(self):
        case = TOOLCHAIN / "documentation-example-scope"
        body = 'assert sys.argv[1] == "test", sys.argv\nsys.exit({status})\n'
        run.run_case(str(write_stand_in(self.root, body.format(status=0))), case, HOST, None)
        with self.assertRaisesRegex(CaseFailure, "huros test ended with exit status 1, expected exit status 0"):
            run.run_case(str(write_stand_in(self.root, body.format(status=1))), case, HOST, None)
        with self.assertRaisesRegex(CaseFailure, "huros build ended with exit status 0, expected exit status 2"):
            run.run_case(str(write_stand_in(self.root, "pass\n")), TOOLCHAIN / "command-arguments", HOST, None)

    def compiling(self, case: dict, written: bytes, *more: str) -> str:
        """A stand-in for huros compile that writes these bytes to the output of a case, and then runs the further lines."""
        content = self.root / "content"
        content.write_bytes(written)
        expected = ["compile", "--target", case["target"], *(["--profile", case["profile"]] if "profile" in case else []), "--color", "never"]
        lines = [
            "import shutil",
            f"assert sys.argv[1:] == {expected!r}, sys.argv",
            f"os.makedirs(os.path.dirname({case['output']!r}))",
            f"shutil.copyfile({str(content)!r}, {case['output']!r})",
            *more,
        ]
        return str(write_stand_in(self.root, "\n".join(lines) + "\n"))

    def test_compile_output_tells_what_each_case_expects_from_what_it_does_not(self):
        symbols = suite_case("compile-library")["archive-symbols"]
        library = (static_archive(symbols[::-1]), [static_archive(symbols[:1]), static_archive([*symbols, "decorated"]), b"\x7fELF"])
        debugged = (debugged_executable(5), [debugged_executable(4), windows_executable({".text": b"\xc3"})])
        kernel = b"//\n// Generated by LLVM\n//\n\n.version 7.8\n.target sm_70\n\n.visible .entry scale(\n"
        entries = suite_case("compile-webassembly-module")["exported-functions"]
        outputs = {
            "compile-library": library,
            "compile-library-windows": library,
            "compile-kernel-module": (kernel, [kernel.replace(b".entry", b".func"), b"target triple\n" + kernel, b""]),
            "compile-freestanding-executable": (
                elf_file(EXECUTABLE_ELF, MACHINE_AARCH64),
                [elf_file(OBJECT_ELF, MACHINE_AARCH64), elf_file(SHARED_ELF, MACHINE_X64), debugged_executable(5)],
            ),
            "compile-webassembly-imports": (
                importing_module("display", "show", FUNCTION_IMPORT),
                [importing_module("env", "show", FUNCTION_IMPORT), importing_module("display", "show", MEMORY_IMPORT), webassembly_module(["show"])],
            ),
            "compile-webassembly-module": (
                webassembly_module([*entries, "start"], ("memory",)),
                [webassembly_module(entries[1:]), webassembly_module(entries[1:], (entries[0],)), elf_file(EXECUTABLE_ELF, MACHINE_X64)],
            ),
            "debug-information-windows-gnu": debugged,
            "debug-information-cygwin": debugged,
        }
        names = {test.parent.name for test in TOOLCHAIN.glob("*/test.toml")}
        self.assertEqual(set(outputs), {name for name in names if suite_case(name).get("procedure") == "compile-output"})
        for name, (right, wrong) in outputs.items():
            with self.subTest(case=name):
                run.run_case(self.compiling(suite_case(name), right), TOOLCHAIN / name, HOST, None)
            for content in wrong:
                with self.subTest(case=name, content=content), self.assertRaises(CaseFailure):
                    run.run_case(self.compiling(suite_case(name), content), TOOLCHAIN / name, HOST, None)

    def test_a_module_that_exports_just_the_functions_of_its_case_passes(self):
        name = "compile-webassembly-module"
        case = suite_case(name)
        run.run_case(self.compiling(case, webassembly_module(case["exported-functions"][::-1])), TOOLCHAIN / name, HOST, None)

    def test_compile_output_needs_a_compiler_that_accepts_the_package_and_writes_the_file(self):
        name = "compile-library"
        case = suite_case(name)
        archive = static_archive(case["archive-symbols"])
        faults = {
            "huros compile ended with exit status 1": "sys.exit(1)",
            "huros compile printed text that is not a diagnostic": 'sys.stderr.write("a note\\n")',
            f"huros compile succeeded but {case['output']} cannot be read": f"os.remove({case['output']!r})",
        }
        for reason, line in faults.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(CaseFailure, reason):
                run.run_case(self.compiling(case, archive, line), TOOLCHAIN / name, HOST, None)

    def test_reproducible_output_fails_where_the_output_depends_on_the_build(self):
        name = "compile-reproducible"
        output = suite_case(name)["output"]
        writing = """
            import time
            assert sys.argv[1:4] == ["compile", "--target", "x86_64-unknown-linux-gnu"], sys.argv
            os.makedirs(os.path.dirname({output!r}))
            open({output!r}, "w").write({content})
            """
        run.run_case(str(write_stand_in(self.root, writing.format(output=output, content='"built"'))), TOOLCHAIN / name, HOST, None)
        differs = f"{output} depends on the folder, the time, the user or the number of jobs of its build"
        with self.assertRaisesRegex(CaseFailure, differs):
            run.run_case(str(write_stand_in(self.root, writing.format(output=output, content="str(int(time.time()))"))), TOOLCHAIN / name, HOST, None)
        faults = {
            "os.getcwd()": differs, 'os.environ.get("USER", "")': differs, 'os.environ.get("LOGNAME", "")': differs,
            'sys.argv[sys.argv.index("--jobs") + 1]': differs, '"built"); os.remove(' + repr(output): f"huros compile succeeded but {output} cannot be read",
        }
        for content, reason in faults.items():
            compiler = write_stand_in(self.root, writing.format(output=output, content=content))
            with self.subTest(content=content), mock.patch("procedures.CLOCK_STEP_SECONDS", 0), self.assertRaisesRegex(CaseFailure, reason):
                run.run_case(str(compiler), TOOLCHAIN / name, HOST, None)

    def c_library(self, statements: str, declarations: str = "") -> bytes:
        """
        A library whose function counting_difference holds these statements: an object file,
        which a linker recognizes by its content, so it may stand where an archive is expected.
        """
        source, built = self.root / "library.c", self.root / "library.o"
        function = f"int counting_difference(int first, int second)\n{{\n    {statements}\n}}\n"
        source.write_text(f"#include <signal.h>\n#include <stdlib.h>\n{declarations}\n{function}", encoding="utf-8")
        subprocess.run([C_COMPILER_COMMAND, "-c", "-o", str(built), str(source)], check=True)
        return built.read_bytes()

    def test_foreign_program_tells_a_library_that_leaves_the_signals_alone_from_others(self):
        name = "foreign-program-links-a-library"
        case = suite_case(name)
        difference, ignoring = "return first - second;", "signal(SIGPIPE, SIG_IGN);"
        run.run_case(self.compiling(case, self.c_library(difference)), TOOLCHAIN / name, HOST, None)
        initializer = f"__attribute__((constructor)) static void initialize(void) {{ {ignoring} }}"
        faults = {
            "another result": ("standard output differs", self.c_library("return second - first;"), ""),
            "a function that ignores the signal": ("standard output differs", self.c_library(ignoring + difference), ""),
            "an initializer that ignores the signal": ("standard output differs", self.c_library(difference, initializer), ""),
            "a function that ends the program": ("the foreign program ended with exit status 3", self.c_library("exit(3);"), ""),
            "no library": (f"{C_COMPILER_COMMAND} ended with exit status 1", self.c_library(difference), f"os.remove({case['output']!r})"),
            "a refused package": ("huros compile ended with exit status 1", self.c_library(difference), "sys.exit(1)"),
        }
        for fault, (reason, library, line) in faults.items():
            with self.subTest(fault=fault), self.assertRaisesRegex(CaseFailure, reason):
                run.run_case(self.compiling(case, library, line), TOOLCHAIN / name, HOST, None)

    def test_targets_list_needs_one_line_for_each_target_and_its_kind(self):
        case = suite_case("targets-list")
        self.assertEqual((len(case["hosted-targets"]), len(case["freestanding-targets"])), (92, 26))
        lines = [f"{target}  {kind}  not installed" for kind in ("hosted", "freestanding") for target in case[f"{kind}-targets"]]
        first, *others = lines
        self.list_targets(lines)
        self.list_targets([f"| {line.replace('  ', ' | ')} |" for line in reversed(lines)])
        target = first.split()[0]
        for reason, listed in ((rf"leaves out \['{target}'\] and repeats \[\]", others), (rf"leaves out \[\] and repeats \['{target}'\]", [first, *lines])):
            with self.subTest(reason=reason), self.assertRaisesRegex(CaseFailure, reason):
                self.list_targets(listed)
        unreadable = (
            first.replace("hosted", "freestanding"), first.replace("hosted", "supported"), first.replace(target, f"{target}-extra"),
            f"{first}  {others[0]}", f"{first}  {others[0].split()[0]}", "TARGET  SYSTEM  SUPPORT PACKAGE", "",
        )
        for line in unreadable:
            with self.subTest(line=line), self.assertRaisesRegex(CaseFailure, "a line of huros targets does not give one target"):
                self.list_targets([line, *others])
        with self.assertRaisesRegex(CaseFailure, "huros targets ended with exit status 1, expected exit status 0"):
            self.list_targets(lines, status=1)

    def list_targets(self, lines: list[str], status: int = 0) -> None:
        """Runs the case targets-list against a stand-in whose huros targets prints these lines and ends with this status."""
        body = f'assert sys.argv[1] == "targets", sys.argv\nprint({chr(10).join(lines)!r})\nsys.exit({status})\n'
        run.run_case(str(write_stand_in(self.root, body)), TOOLCHAIN / "targets-list", HOST, None)

    def test_unchecked_report_compares_the_fields_that_section_8_5_fixes(self):
        script, startup = TOOLCHAIN / "unchecked-linker-script", TOOLCHAIN / "unchecked-startup-code"
        content = content_hash(package_files(script / "package"))
        line = f"board\t1.0.0\tboards/board.ld\t1\tlinker script\t{content}\treplaces the script of the support package"
        self.report(script, line)
        self.report(startup, line.replace("boards/board.ld", "huros.toml").replace(content, content_hash(package_files(startup / "package"))))
        faults = {
            "has another file": line.replace("boards/", ""),
            "has another content hash": line.replace(content, "sha256:" + "0" * 64),
            "has another package": line.replace("board\t", "other\t", 1),
            "has 6 fields": line.replace("\tlinker script", ""),
            "has 2 lines, expected 1": f"{line}\n{line}",
        }
        for reason, report in faults.items():
            with self.subTest(reason=reason), self.assertRaisesRegex(CaseFailure, reason):
                self.report(script, report)
        with self.assertRaisesRegex(CaseFailure, "huros check --report unchecked ended with exit status 1, expected exit status 0"):
            self.report(script, line, status=1)

    def report(self, case: Path, report: str, status: int = 0) -> None:
        """Runs a case against a stand-in whose huros check writes this unchecked report and ends with this status."""
        expected = ["check", "--report", "unchecked", "--target", suite_case(case.name)["target"], "--color", "never"]
        body = f"assert sys.argv[1:] == {expected!r}, sys.argv\nprint({report!r})\nsys.exit({status})\n"
        run.run_case(str(write_stand_in(self.root, body)), case, HOST, None)


if __name__ == "__main__":
    unittest.main()
