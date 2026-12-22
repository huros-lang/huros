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
HEADING = re.compile(r"^(#{1,4}) (.+?) \{#([a-z0-9-]+)((?: \.[a-z-]+)*)\}[ \t]*$")


@dataclass
class Block:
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
        self.counters = [0, 0, 0]

    def number(self, level: int, classes: str) -> str:
        if level == 1:
            self.counters = [0, 0, 0]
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
        self.counters[level - 2] += 1
        for deeper in range(level - 1, 3):
            self.counters[deeper] = 0
        return ".".join([self.label] + [str(value) for value in self.counters[: level - 1]])


def chapter_blocks(data: dict) -> tuple[list[Block], dict[str, str]]:
    """
        Every fenced block of every chapter, with the number of the section that holds it,
        and the number of every heading by its identifier.
    """
    numbers = HeadingNumbers()
    blocks: list[Block] = []
    sections: dict[str, str] = {}
    for chapter in sorted(CHAPTERS.glob("*.md")):
        raw = chapter.read_text(encoding="utf-8")
        expanded = build.expand_generated(raw, data)
        raw_fences = list(build.FENCE.finditer(raw))
        expanded_fences = list(build.FENCE.finditer(expanded))
        if len(raw_fences) != len(expanded_fences):
            raise GenerationError(f"{chapter.name}: generated sections added or removed fenced blocks")
        fence_spans = [(match.start(), match.end()) for match in expanded_fences]
        section, heading, title, ordinal = "", "", "", 0
        fence_index = 0
        offset = 0
        for line in expanded.splitlines(keepends=True):
            start = offset
            offset += len(line)
            inside = any(low <= start < high for low, high in fence_spans)
            match = HEADING.match(line.rstrip("\n"))
            if match and not inside:
                section = numbers.number(len(match.group(1)), match.group(4))
                heading, title, ordinal = match.group(3), match.group(2), 0
                sections[heading] = section
                continue
            while fence_index < len(expanded_fences) and expanded_fences[fence_index].start() == start:
                fence = expanded_fences[fence_index]
                original = raw_fences[fence_index]
                ordinal += 1
                blocks.append(Block(
                    language=fence.group(1) or "text",
                    code=fence.group(2),
                    chapter=chapter.name,
                    line=raw[: original.start()].count("\n") + 1,
                    section=section,
                    heading=heading,
                    title=title,
                    ordinal=ordinal,
                ))
                fence_index += 1
        if fence_index != len(expanded_fences):
            raise GenerationError(f"{chapter.name}: {len(expanded_fences) - fence_index} fenced blocks were not placed")
    return blocks, sections


def parse_program(what: str, program: str):
    """Parses a program, which `what` names in the error, with the reference grammar validator."""
    try:
        return parse_source(program)
    except HurosSyntaxError as error:
        raise GenerationError(f"{what} does not parse: {error}") from error
