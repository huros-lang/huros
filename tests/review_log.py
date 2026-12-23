"""
The findings of the specification's review log, with the resolution that each has in the
tables of the log and what the log changes in it after the table (decision 0008).
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import takewhile

from cases import GenerationError, refuse_unread_fields
from specification import SPECIFICATION

REVIEW_LOG = SPECIFICATION / "review-log.md"
CYCLE_HEADING = re.compile(r"^## Cycle ([0-9]+)$")
REVIEW_ROW = re.compile(r"^\| ([0-9]+) \| (.*) \|$")
# The cells of a finding after its number: severity, sections, problem and resolution.
FINDING_CELLS = 4
REFINED_FINDINGS = re.compile(r"the resolutions of findings ([0-9]+(?:, [0-9]+)* and [0-9]+) were refined:$")
"""The end of the line before a list that changes resolutions of the table above it."""
LIST_ITEM = "- "
REFINEMENT_FIELDS = {"cycle", "finding", "text"}


@dataclass(frozen=True)
class Finding:
    """A row of the findings tables of the review log."""

    severity: str
    sections: str
    problem: str
    resolution: str


def cycle_lines() -> Iterator[tuple[int, str]]:
    """Every line of the review log in the section of a cycle, with the number of the cycle."""
    cycle = None
    for line in REVIEW_LOG.read_text(encoding="utf-8").splitlines():
        if line.startswith("## "):
            heading = CYCLE_HEADING.match(line)
            cycle = int(heading.group(1)) if heading else None
        elif cycle is not None:
            yield cycle, line


def review_log_findings() -> dict[tuple[int, int], Finding]:
    """Every finding in the findings tables of the review log, by its cycle and number."""
    findings: dict[tuple[int, int], Finding] = {}
    for cycle, line in cycle_lines():
        row = REVIEW_ROW.match(line)
        if not row:
            continue
        number, cells = int(row.group(1)), row.group(2).split(" | ")
        if len(cells) != FINDING_CELLS:
            raise GenerationError(f"finding {number} of cycle {cycle} of the review log has {len(cells)} cells after its number")
        findings[(cycle, number)] = Finding(*cells)
    if not findings:
        raise GenerationError(f"{REVIEW_LOG} has no findings tables")
    return findings


def review_log_prose() -> dict[int, list[str]]:
    """The lines of each cycle of the review log outside its tables."""
    prose: dict[int, list[str]] = {}
    for cycle, line in cycle_lines():
        if not line.startswith("|"):
            prose.setdefault(cycle, []).append(line)
    return prose


def check_refinement_list(cycle: int, named: set[int], items: list[str], refinements: list[dict]) -> None:
    """The refinements of a cycle quote every item of a list that refines the named findings, and give each of these findings one."""
    quoted = [entry for entry in refinements if entry["cycle"] == cycle and entry["finding"] in named]
    missing = [item for item in items if not any(entry["text"] in item for entry in quoted)]
    missing += [f"finding {number}" for number in sorted(named - {entry["finding"] for entry in quoted})]
    if missing:
        raise GenerationError(f"no refinement of tests/curated.toml quotes what cycle {cycle} of the review log refines: {'; '.join(missing)}")


def check_refinements(refinements: list[dict], findings: dict[tuple[int, int], Finding]) -> None:
    """
    Every [[refinement]] entry of tests/curated.toml quotes what the log says about a finding
    after the table of its cycle, and none is missing for a list that the log introduces as
    refining the resolutions of its findings.
    """
    prose = review_log_prose()
    for entry in refinements:
        owner = f"the refinement of cycle {entry['cycle']} finding {entry['finding']}"
        refuse_unread_fields(owner, entry, REFINEMENT_FIELDS, "a refinement")
        if (entry["cycle"], entry["finding"]) not in findings:
            raise GenerationError(f"{owner} names a finding that the review log does not have")
        if not any(entry["text"] in line for line in prose[entry["cycle"]]):
            raise GenerationError(f"{owner} quotes {entry['text']!r}, which the review log does not say of its cycle")
    for cycle, lines in prose.items():
        for index, line in enumerate(lines):
            if refined := REFINED_FINDINGS.search(line):
                named = {int(number) for number in re.findall("[0-9]+", refined.group(1))}
                items = list(takewhile(lambda item: item.startswith(LIST_ITEM), lines[index + 1:]))
                check_refinement_list(cycle, named, items, refinements)
