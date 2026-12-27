"""
The result region that a program needs to create a string. A freestanding target has none
until the manifest gives it a size, and GPU kernel modules and BPF programs never have one
(Sections 5.7 and 6.12), so such a program is H0408 there at the string, whatever its case is
about.
"""

from __future__ import annotations

import tomllib

from cases import PACKAGE, PROGRAM_SUFFIX, GenerationError, TestCase
from command_cases import is_hosted
from specification import HurosSyntaxError, tokenize

REGION_CODE = "H0408"
"""The code of a value that no result region can hold (Section 5.7)."""
TARGETS_WITHOUT_REGION = ("nvptx64-", "bpf")
"""How the identifiers of the targets begin that have no result region, whatever the manifest says (Section 6.12)."""


def creates_strings(program: str) -> bool:
    """
    Whether a program for a freestanding target interpolates. The functions that write such a
    text without creating the string need a system (Section 2.9.5). A program that has no
    tokens creates nothing.
    """
    try:
        tokens = tokenize(program)
    except HurosSyntaxError:
        return False
    return any(part.text is None for token in tokens if token.kind == "string" for part in token.value)


def check_result_region(case: TestCase) -> None:
    """
    Refuses a case whose program creates a string on a freestanding target where it has no
    result region, unless the case expects the error for it.
    """
    if not case.target or is_hosted(case.target) or case.code == REGION_CODE:
        return
    if not any(creates_strings(program) for path, program in case.files.items() if path.endswith(PROGRAM_SUFFIX)):
        return
    if case.target.startswith(TARGETS_WITHOUT_REGION):
        raise GenerationError(f"{case.directory()} creates a string for {case.target}, which has no result region ({REGION_CODE})")
    manifest = tomllib.loads(case.files.get(f"{PACKAGE}/huros.toml", ""))
    if "resultregion" not in manifest.get("build", {}):
        raise GenerationError(f"{case.directory()} creates a string for {case.target}, and no manifest sets build.resultregion ({REGION_CODE})")
