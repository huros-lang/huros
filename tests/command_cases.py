"""
What the toolchain cases about the commands of huros expect (decision 0008): the exit
statuses of command lines, the file that huros compile writes and a C program linked with
it, the list of targets, and the unchecked report of a package.
"""

from __future__ import annotations

import re

from capabilities import C_COMPILER
from cases import GenerationError, TestCase, checked_relative_path
from commands import DEFAULT_PROFILE, OUTPUT_FOLDER
from unchecked_reports import FIELDS

COMMAND_LINE = re.compile(r"\S+(?: \S+)*")
# The exit statuses that Section 8.8 defines.
EXIT_STATUSES = range(5)
OUTPUT_PROPERTIES = ("output-pattern", "archive-symbols", "dwarf-version", "exported-functions")
"""The fields of a compile-output case that say what the file it names holds, of which the case gives one."""
HOSTED_COMPONENTS = {
    "linux", "windows", "apple", "freebsd", "netbsd", "openbsd", "dragonfly", "illumos", "solaris", "cygwin", "wasip1", "wasip2", "wasip3",
    "emscripten",
}
"""The components of the identifiers that Section 8.10 calls hosted; an Android target has the component linux."""
FREESTANDING_COMPONENTS = {"none", "uefi", "cuda"}
# The end of the identifiers of the WebAssembly targets without a system, which Section 8.10 calls freestanding.
WITHOUT_SYSTEM = "-unknown-unknown"


def command_status_expectations(entry: dict, case: TestCase) -> None:
    """
    Sets the command lines of a case, whose words single spaces separate, each with an exit
    status of Section 8.8, and the standard input that all of them get, if the entry gives one.
    """
    statuses = entry["command-statuses"]
    if not statuses:
        raise GenerationError(f"curated case {entry['id']} gives no command line")
    for line, status in statuses.items():
        if not COMMAND_LINE.fullmatch(line) or status not in EXIT_STATUSES:
            raise GenerationError(f"curated case {entry['id']}: {line!r} with the exit status {status!r} is not a command line and a status of Section 8.8")
    case.extra["command-statuses"] = statuses
    if "standard-input" in entry:
        if not entry["standard-input"]:
            raise GenerationError(f"curated case {entry['id']} gives an empty standard input, which a command line has without the field")
        case.extra["standard-input"] = entry["standard-input"]


def checked_output(entry: dict, case: TestCase) -> str:
    """The file that huros compile writes for an entry, below the folder of the case's target and profile (Section 8.2)."""
    folder = f"{OUTPUT_FOLDER}/{case.target}/{entry.get('profile', DEFAULT_PROFILE)}/"
    output = checked_relative_path(entry["id"], entry["output"])
    if not case.target or not output.startswith(folder):
        raise GenerationError(f"curated case {entry['id']}: {output} is not a file below the folder of the case's target and profile")
    return output


def compile_output_expectations(entry: dict, case: TestCase) -> None:
    """Sets the file that huros compile writes, and what it holds."""
    output = checked_output(entry, case)
    properties = {name: entry[name] for name in OUTPUT_PROPERTIES if name in entry}
    if len(properties) != 1:
        raise GenerationError(f"curated case {entry['id']} does not give one of {', '.join(OUTPUT_PROPERTIES)}")
    case.extra.update(output=output, **properties)


def reproducible_output_expectations(entry: dict, case: TestCase) -> None:
    """Sets the file that every build of the package writes with the same bytes (Section 7.12)."""
    case.extra["output"] = checked_output(entry, case)


def foreign_program_expectations(entry: dict, case: TestCase) -> None:
    """Sets the library that huros compile writes and the C program that is built with it, which needs a C compiler."""
    program = entry["foreign-program"]
    if program not in entry["files"]:
        raise GenerationError(f"curated case {entry['id']} does not hold its foreign program {program}")
    case.extra.update({"output": checked_output(entry, case), "foreign-program": program})
    case.requires = [C_COMPILER]


def unchecked_report_expectations(entry: dict, case: TestCase) -> None:
    """Sets the lines of the unchecked report of a case's package, each with the fields of Section 8.5."""
    for line in entry["unchecked-lines"]:
        if line.count("\t") != len(FIELDS) - 1:
            raise GenerationError(f"curated case {entry['id']}: the line {line!r} has not the {len(FIELDS)} fields of Section 8.5")
    case.extra["unchecked-lines"] = entry["unchecked-lines"]


def is_hosted(target: str) -> bool:
    """Whether a target is hosted rather than freestanding, by the rule of Section 8.10 on the components of its identifier."""
    components = set(target.split("-")[1:])
    hosted = not components.isdisjoint(HOSTED_COMPONENTS)
    freestanding = not components.isdisjoint(FREESTANDING_COMPONENTS) or target.endswith(WITHOUT_SYSTEM)
    if hosted == freestanding:
        raise GenerationError(f"the rule of Section 8.10 does not say whether {target} is hosted or freestanding")
    return hosted


def accepted_targets(data: dict) -> list[str]:
    """Every target identifier of the matrix, which are those that --target accepts (Section 8.10)."""
    return sorted(entry["id"] for group in data["targets"]["groups"] for entry in group["entries"])


def targets_list_expectations(entry: dict, case: TestCase) -> None:
    """Sets the targets that huros targets lists, those that are hosted and those that are freestanding."""
    targets = entry["targets"]
    case.extra["hosted-targets"] = [target for target in targets if is_hosted(target)]
    case.extra["freestanding-targets"] = [target for target in targets if not is_hosted(target)]
