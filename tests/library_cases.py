"""
The cases of the standard library's examples and of the harness that runs the freestanding
ones, built into programs by the specification's own tools (decision 0008).
"""

from __future__ import annotations

import re

from capabilities import requirements, with_stated_requirements
from cases import FREESTANDING_TARGET, GenerationError, Milestone, TestCase
from commands import KERNEL_TARGET
from specification import generators, parse_program

EXAMPLE_SOURCE = "example.huros"
HARNESS_MANIFEST = """\
[package]
name = "harness"
version = "1.0.0"

[build]
resultregion = 4096
"""
"""What Section 9.5 compiles the freestanding harness with: such a target has no result region of its own (Section 5.7)."""
KERNELS_ENTRY, KERNELS_SOURCE = "mine", "kernels.huros"
"""
The entry of the gpu module whose example holds the kernel that the examples of its host
functions load, and the file of it whose PTX text they embed as kernels.ptx (Section 9.20).
"""
GPU = "nvptx"
"""The capability of a machine that launches kernels (decision 0008)."""
KERNEL = re.compile(r"^pragma callingconvention ptxkernel\nexport function (?P<name>\w+)\((?P<parameters>.+)\)$", re.MULTILINE)
KERNEL_BUFFER = re.compile(r"(?:take gpu\.outputview|view) of (?P<element>\w+) (?P<name>\w+)")
LAUNCH_SOURCE, LAUNCHED_THREADS = "launch.huros", 32
LAUNCH_PROGRAM = """\
import gpu

function main()
    constant card = must gpu.opendevice(0)
    constant code = must card.loadmodule(embedfile("kernels.ptx"))
{buffers}
    constant arguments = [{arguments}]
    unchecked "the arguments match the parameters of {kernel}, and no buffer overlaps another"
        constant addresses = [
            {addresses}]
        must code.launch("{kernel}", [1, 1, 1], [{threads}, 1, 1], addresses)
    must card.synchronize()
"""


def put_in_harness_package(case: TestCase, program: str) -> None:
    """Gives a case the harness, with an example in it or without, as the package that Section 9.5 compiles for the board."""
    case.target = FREESTANDING_TARGET
    case.hold_package({"huros.toml": HARNESS_MANIFEST, "source/main.huros": program})


def section_of(sections: dict[str, str], heading: str, what: str) -> str:
    section = sections.get(heading)
    if not section:
        raise GenerationError(f"the PDF has no section for {what}")
    return section


def example_entries(module: dict) -> list[dict]:
    """The entries of a module that have an example: its constants, which share one, and its functions and types."""
    constants = []
    if module.get("constants"):
        constants.append({
            "name": "constants",
            "example": module["constants_example"],
            "imports": module.get("constants_imports", []),
            "output": module.get("constants_output"),
        })
    return constants + (module.get("functions") or [])


def set_expected_output(case: TestCase, entry: dict) -> None:
    """An entry that states an output or a standard error fixes both, and one that states neither leaves both open."""
    for key in ("output", "stderr"):
        if entry.get(key) is not None and not entry[key].endswith("\n"):
            raise GenerationError(f"library {case.title}: {key} does not end with a line feed")
    if entry.get("output") is None and entry.get("stderr") is None:
        return
    case.stdout = entry.get("output") or ""
    case.stderr = entry.get("stderr") or ""
    case.stderr_mode = "exact" if entry.get("stderr") else "empty"


def library_case(module: dict, entry: dict, number: int, section: str, catalog: dict) -> TestCase:
    """The case of the example of an entry, the number-th of its name in the module."""
    name, title = module["name"], f"{module['name']}.{entry['name']}"
    program = generators.example_program(module, entry)
    parser = parse_program(f"library {title}: example", program)
    case = TestCase(
        identifier=f"{name}/{entry['name']}" + (f"-{number}" if number > 1 else ""),
        category="library",
        kind="run",
        milestone=Milestone.LIBRARY,
        title=title,
        origin=f"documentation/specification/source/data, module {name}, entry {entry['name']} #{number}",
        section=section,
        source=EXAMPLE_SOURCE,
        files={EXAMPLE_SOURCE: program},
    )
    set_expected_output(case, entry)
    if entry.get("harness") == "freestanding":
        put_in_harness_package(case, program)
    elif not entry.get("example"):
        case.kind = "check"
        case.target = KERNEL_TARGET if name == "gpu" else FREESTANDING_TARGET
    if case.target:
        case.milestone = Milestone.TARGETS
        return case
    case.requires = requirements(parser, program, catalog, case.kind)
    if name == "gpu" and "embedfile(" in program:
        kernels = next(entry for entry in example_entries(module) if entry["name"] == KERNELS_ENTRY)
        case.files[KERNELS_SOURCE] = generators.example_program(module, kernels)
        case.kernels = KERNELS_SOURCE
        case.milestone = Milestone.TARGETS
    return case


def launching_program(what: str, kernels: str) -> str:
    """
    The host program that Section 9.5 describes for an example that declares a kernel: it
    launches the kernel with one block of 32 threads, gives each view and outputview
    parameter a zero-filled buffer of 32 elements, and traps if the launch or the kernel fails.
    """
    kernel = KERNEL.search(kernels)
    buffers = [KERNEL_BUFFER.fullmatch(parameter) for parameter in kernel["parameters"].split(", ")] if kernel else []
    if not buffers or None in buffers:
        raise GenerationError(f"{what} declares no kernel whose parameters are views and outputviews")
    return LAUNCH_PROGRAM.format(
        kernel=kernel["name"],
        threads=LAUNCHED_THREADS,
        buffers="\n".join(
            f"    constant {buffer['name']}buffer = must card.allocatebuffer of {buffer['element']} ({LAUNCHED_THREADS})" for buffer in buffers
        ),
        arguments=", ".join(f"{buffer['name']}buffer.asargument()" for buffer in buffers),
        addresses=",\n            ".join(
            f"pointer of unsignedinteger8.fromaddress(addressof(arguments[{index}]).address)" for index in range(len(buffers))
        ),
    )


def launch_case(example: TestCase, catalog: dict) -> TestCase:
    """The case that launches the kernel of an example, as huros test does on a machine with a GPU (Section 9.5)."""
    kernels = example.files[EXAMPLE_SOURCE]
    program = launching_program(f"library {example.title}: the example", kernels)
    parser = parse_program(f"library {example.title}: the program that launches its kernel", program)
    return TestCase(
        identifier=f"{example.identifier}-launch",
        category="library",
        kind="run",
        milestone=Milestone.TARGETS,
        title=f"{example.title}, whose kernel is launched as huros test launches it",
        origin=example.origin,
        section=example.section,
        source=LAUNCH_SOURCE,
        kernels=KERNELS_SOURCE,
        files={LAUNCH_SOURCE: program, KERNELS_SOURCE: kernels},
        requires=with_stated_requirements(requirements(parser, program, catalog, "run"), [GPU]),
        stdout="",
        stderr="",
        stderr_mode="empty",
    )


def library_cases(data: dict, catalog: dict, sections: dict[str, str]) -> list[TestCase]:
    cases: list[TestCase] = []
    for module in data["stdlib"]["modules"]:
        section = section_of(sections, f"library-{module['name']}", f"the {module['name']} module")
        numbers: dict[str, int] = {}
        for entry in example_entries(module):
            number = numbers[entry["name"]] = numbers.get(entry["name"], 0) + 1
            case = library_case(module, entry, number, section, catalog)
            cases.append(case)
            if case.target == KERNEL_TARGET:
                cases.append(launch_case(case, catalog))
    return cases


def harness_case(sections: dict[str, str]) -> TestCase:
    """The freestanding harness program of Section 9.5, which the PDF renders from generators.py."""
    program = generators.FREESTANDING_HARNESS
    parse_program("the freestanding harness", program)
    case = TestCase(
        identifier="freestanding-harness",
        category="library",
        kind="check",
        milestone=Milestone.TARGETS,
        title="The harness that runs freestanding examples on the reference board",
        origin="documentation/specification/tools/generators.py, FREESTANDING_HARNESS",
        section=section_of(sections, "library-conventions", "the conventions of the reference"),
    )
    put_in_harness_package(case, program)
    return case
