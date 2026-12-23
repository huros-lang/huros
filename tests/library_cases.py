"""
The cases of the standard library's examples and of the harness that runs the freestanding
ones, built into programs by the specification's own tools (decision 0008).
"""

from __future__ import annotations

from capabilities import requirements
from cases import FREESTANDING_TARGET, GenerationError, Milestone, TestCase
from commands import KERNEL_TARGET
from specification import generators, parse_program

EXAMPLE_SOURCE = "example.huros"
KERNELS_ENTRY, KERNELS_SOURCE = "mine", "kernels.huros"
"""
The entry of the gpu module whose example holds the kernel that the examples of its host
functions load, and the file of it whose PTX text they embed as kernels.ptx (Section 9.20).
"""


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
        case.target = FREESTANDING_TARGET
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


def library_cases(data: dict, catalog: dict, sections: dict[str, str]) -> list[TestCase]:
    cases: list[TestCase] = []
    for module in data["stdlib"]["modules"]:
        section = section_of(sections, f"library-{module['name']}", f"the {module['name']} module")
        numbers: dict[str, int] = {}
        for entry in example_entries(module):
            number = numbers[entry["name"]] = numbers.get(entry["name"], 0) + 1
            cases.append(library_case(module, entry, number, section, catalog))
    return cases


def harness_case(sections: dict[str, str]) -> TestCase:
    """The freestanding harness program of Section 9.5, which the PDF renders from generators.py."""
    program = generators.FREESTANDING_HARNESS
    parse_program("the freestanding harness", program)
    return TestCase(
        identifier="freestanding-harness",
        category="library",
        kind="check",
        milestone=Milestone.TARGETS,
        title="The harness that runs freestanding examples on the reference board",
        origin="documentation/specification/tools/generators.py, FREESTANDING_HARNESS",
        section=section_of(sections, "library-conventions", "the conventions of the reference"),
        source="harness.huros",
        target=FREESTANDING_TARGET,
        files={"harness.huros": program},
    )
