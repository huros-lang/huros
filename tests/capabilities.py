"""
The capabilities that a program needs from its target (decision 0008), found from the names
that the program imports and uses and from the availability lines of the standard library
(Section 9.5).
"""

from __future__ import annotations

import re

from cases import GenerationError

HOSTED = "hosted"
C_COMPILER = "c-compiler"
CAPABILITIES = {
    HOSTED, "threads", "filesystem", "sockets", "processes", "permissions", "backtraces", "stackreports", "atomics64", "gpu-host", "nvptx", "x64",
    "posix", "bytefilenames", "windows", "wasi", C_COMPILER,
}
"""Every capability that a case may require and a target configuration may have, as decision 0008 defines them."""
LACKED_CAPABILITIES = {"wasi": {"processes", "permissions", "backtraces", "stackreports"}}
"""
The capabilities that a system never has. A program that requires the system shows what the
functions behind them do there, so it does not need them.
"""
MODULE_REQUIREMENTS = {
    "atomics": ("every target that provides atomic operations up to 64 bits", ["atomics64"]),
    "gpu": ("device functions on `nvptx64-nvidia-cuda`; host functions on hosted Linux and Windows", ["gpu-host"]),
    "time": ("hosted targets", [HOSTED]),
    "io": ("hosted targets", [HOSTED]),
    "filesystem": ("hosted targets with a file system", [HOSTED, "filesystem"]),
    "network": ("hosted targets with sockets", [HOSTED, "sockets"]),
    "process": ("hosted targets", [HOSTED]),
    "threads": ("hosted targets with threads", [HOSTED, "threads"]),
    "sync": ("hosted targets with threads", [HOSTED, "threads"]),
}
"""
The capabilities that a program needs for each standard library module it imports, from the
module's availability line (Section 9.5): the start of the line that each one rests on, which
the generator compares with the specification's data so that a changed line is read again,
and the capabilities, which tests/targets lists for each target configuration.
"""
SPAWNING = "`spawn`, `spawnwith` and `currentdirectory` compile on WASI and Emscripten but report `unsupported` there"
PERMISSIONS = "`setreadonly` and `setmode` compile on WASI but report `unsupported` there"
FUNCTION_REQUIREMENTS = {
    ("process", "spawn"): (SPAWNING, ["processes"]),
    ("process", "spawnwith"): (SPAWNING, ["processes"]),
    ("process", "currentdirectory"): (SPAWNING, ["processes"]),
    ("process", "identifier"): ("`identifier`, which cannot fail, is not available there", ["processes"]),
    ("filesystem", "setreadonly"): (PERMISSIONS, ["permissions"]),
    ("filesystem", "setmode"): (PERMISSIONS, ["permissions"]),
    ("diagnostics", "backtrace"): ("on WebAssembly targets, which cannot walk their own stack, `backtrace` returns empty text", ["backtraces"]),
}
"""
The capabilities that a program needs for the functions whose availability lines single them
out, keyed by module and function: a phrase of the line, which must still be in it, and the
capabilities. processes: the system creates child processes and gives process identifiers,
unlike WASI and Emscripten; permissions: the file system has permissions, unlike WASI;
backtraces: a hosted target that can walk its own stack, unlike WebAssembly.
"""
TRAP_REQUIREMENTS = {"T0006": ["stackreports"]}
"""
The capabilities that the report of a trap needs from the system, by the code of the trap
(Section 6.13). stackreports: a stack overflow writes a report, unlike on WebAssembly, whose
trap path for it is the unreachable instruction.
"""


def library_modules_used(parser, catalog: dict) -> list[str]:
    paths = set(parser.imports.values()) | {path for path, _, _ in parser.imported_names}
    return sorted(path.split(".")[0] for path in paths if path.split(".")[0] in catalog)


def check_availability(data: dict) -> None:
    """Fails when an availability line no longer holds the text that the requirements rest on."""
    lines = {module["name"]: module.get("availability", "") for module in data["stdlib"]["modules"]}
    for name, (start, _) in MODULE_REQUIREMENTS.items():
        if not lines.get(name, "").startswith(start):
            raise GenerationError(f"the availability line of {name} changed; read it again: {lines.get(name)!r}")
    for (name, function), (phrase, _) in FUNCTION_REQUIREMENTS.items():
        if phrase not in lines.get(name, ""):
            raise GenerationError(f"the availability line of {name} no longer singles out {function}; read it again")


def functions_used(parser, program: str) -> set[tuple[str, str]]:
    """
    The functions with requirements of their own that a program names: imported by name, or
    written after a name that an import gives their module.
    """
    named = {(path, name) for path, name, _ in parser.imported_names}
    used = set()
    for module, function in FUNCTION_REQUIREMENTS:
        aliases = [alias for alias, path in parser.imports.items() if path == module]
        qualified = any(re.search(rf"\b{re.escape(alias)}\.{function}\b", program) for alias in aliases)
        if qualified or (module, function) in named:
            used.add((module, function))
    return used


def lacked_capabilities(stated: list[str]) -> set[str]:
    """The capabilities that the systems among the stated ones never have."""
    return {capability for system in stated for capability in LACKED_CAPABILITIES.get(system, ())}


def with_stated_requirements(needed: list[str], stated: list[str]) -> list[str]:
    """The capabilities of a case whose program needs some and whose entry states others, without those that a stated system lacks."""
    return sorted((set(needed) - lacked_capabilities(stated)) | set(stated))


def writes_trap_report(code: str, stated: list[str]) -> bool:
    """Whether a program that ends with a trap of this code writes a report, given the capabilities that its entry states."""
    return lacked_capabilities(stated).isdisjoint(TRAP_REQUIREMENTS.get(code, []))


def requirements(parser, program: str, catalog: dict, kind: str, code: str = "") -> list[str]:
    """
    The capabilities a case on the host needs: those of the modules it imports and of the
    functions it names that have requirements of their own (Section 9.5), those of the report
    of the trap code it ends with, and a hosted target for a program that runs, since print
    needs standard output (Section 9.2). A program that the reference validator rejects has
    no parse, and needs only what its kind needs.
    """
    needed = set(TRAP_REQUIREMENTS.get(code, []))
    if parser is not None:
        for module in library_modules_used(parser, catalog):
            needed.update(MODULE_REQUIREMENTS.get(module, ("", []))[1])
        for key in functions_used(parser, program):
            needed.update(FUNCTION_REQUIREMENTS[key][1])
    if kind in ("run", "trap"):
        needed.add(HOSTED)
    return sorted(needed)
