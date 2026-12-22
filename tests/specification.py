"""
The specification's sources, read with the specification's own tools: the fenced blocks of
the chapters with the section numbers that the PDF prints, and the programs that the
reference grammar validator parses. The other modules of the generator take the tools from
this one, which puts their directory on the module path.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from pathlib import Path

from cases import GenerationError

SPECIFICATION = Path(__file__).resolve().parent.parent / "documentation" / "specification"
TOOLS = SPECIFICATION / "tools"
CHAPTERS = SPECIFICATION / "source" / "chapters"

sys.path.insert(0, str(TOOLS))
import build  # noqa: E402
import generators  # noqa: E402
import highlight  # noqa: E402
from hurosparse import HurosSyntaxError, classify_word, parse_source, parse_statements, tokenize  # noqa: E402

__all__ = [
    "Block", "HurosSyntaxError", "SAMPLE_LANGUAGES", "SPECIFICATION", "build", "chapter_blocks", "classify_word", "generators",
    "highlight", "parse_program", "parse_source", "parse_statements", "tokenize",
]

SAMPLE_LANGUAGES = ("huros", "huros-fragment", "huros-reject", "huros-reject-fragment")
HEADING = re.compile(r"^(#{1,4}) (.+?) \{#([a-z0-9-]+)((?: \.[a-z-]+)*)\}[ \t]*$", re.MULTILINE)


@dataclass
class Block:
    """A fenced block of a chapter, the ordinal-th below its heading."""

    language: str
    code: str
    chapter: str
    line: int
    section: str
    heading: str
    title: str
    ordinal: int


class HeadingNumbers:
    """Numbers headings exactly as tools/build.py numbers them in the PDF."""

    def __init__(self) -> None:
        self.chapter = 0
        self.appendix = 0
        self.label = ""
        self.counters: list[int] = []

    def number(self, level: int, classes: str) -> str:
        """The number of the next heading, which is empty for one that the PDF prints without a number."""
        if level == 1:
            self.counters = []
            if ".unnumbered" in classes:
                self.label = ""
            elif ".appendix" in classes:
                self.appendix += 1
                self.label = chr(ord("A") + self.appendix - 1)
            else:
                self.chapter += 1
                self.label = str(self.chapter)
            return self.label
        if ".unnumbered" in classes or not self.label:
            return ""
        # A heading may skip levels, whose counters are then zero.
        *outer, last = [*self.counters, 0, 0, 0][:level - 1]
        self.counters = [*outer, last + 1]
        return ".".join([self.label, *map(str, self.counters)])


def chapter_blocks(data: dict) -> tuple[list[Block], dict[str, str]]:
    """
    Every fenced block of every chapter, with its line in the chapter's source and the number
    of the section that holds it, and the number of every heading by its identifier.
    """
    numbers = HeadingNumbers()
    blocks: list[Block] = []
    sections: dict[str, str] = {}
    for chapter in sorted(CHAPTERS.glob("*.md")):
        source = chapter.read_text(encoding="utf-8")
        expanded = build.expand_generated(source, data)
        fences = list(build.FENCE.finditer(expanded))
        lines = [source[:fence.start()].count("\n") + 1 for fence in build.FENCE.finditer(source)]
        if len(lines) != len(fences):
            raise GenerationError(f"{chapter.name}: generated sections added or removed fenced blocks")
        headings = [
            heading for heading in HEADING.finditer(expanded) if not any(fence.start() < heading.start() < fence.end() for fence in fences)
        ]
        section, identifier, title, ordinal = "", "", "", 0
        for match in sorted([*headings, *fences], key=lambda match: match.start()):
            if match.re is HEADING:
                section = numbers.number(len(match.group(1)), match.group(4))
                identifier, title, ordinal = match.group(3), match.group(2), 0
                sections[identifier] = section
                continue
            ordinal += 1
            blocks.append(Block(
                language=match.group(1) or "text",
                code=match.group(2),
                chapter=chapter.name,
                line=lines.pop(0),
                section=section,
                heading=identifier,
                title=title,
                ordinal=ordinal,
            ))
    return blocks, sections


def parse_program(what: str, program: str):
    """Parses a program, which `what` names in the error, with the reference grammar validator."""
    try:
        return parse_source(program)
    except HurosSyntaxError as error:
        raise GenerationError(f"{what} does not parse: {error}") from error
