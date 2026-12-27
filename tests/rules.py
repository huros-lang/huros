"""
The rules of the specification and its errata. For each that names a diagnostic or trap code,
and for those without one that a case shows, tests/rules.toml says which cases of the suite
show it or why none can, and it gives the programs of the rules that no other case shows
(decision 0008).
"""

from __future__ import annotations

import html
import re
from collections.abc import Iterator
from pathlib import Path

from cases import GenerationError, TestCase, refuse_unread_fields
from program_cases import PROGRAM_FIELDS, RESULT_FIELDS, cited_section, written_case
from sample_cases import CHAPTER_CATEGORY
from specification import CHAPTERS, HEADING, SPECIFICATION, build

CODE = re.compile(r"\b[HTW][0-9]{4}\b")
NEGATION = re.compile(r"\b(?:no|not|never)\b")
"""A word with which a rule says that a code is not reported."""
CROSS_REFERENCE = re.compile(r"\[[^][]*\]\(#([^()]+)\)\{\.xref\}")
INDEX_ENTRY = re.compile(r"\[([^][]+)\]\{\.ix\}")
ERRATA = SPECIFICATION / "errata.md"
RESOLUTION = re.compile(r"^## (E[0-9]+)\. .*?^- \*\*Resolution\*\*: (.*?)^- \*\*Goal\*\*", re.MULTILINE | re.DOTALL)
GRAMMAR_LANGUAGE = "ebnf"
"""The language of the fenced blocks that hold rules, the productions of the grammar, and not samples."""
GRAMMAR_CHAPTER = "12"
"""The chapter of Appendix A, the only appendix with programs."""
RULE_TABLES = ("reported", "accepted", "untested")
"""
The tables of a rule. Each maps passages of the rule's text: those of the first to the cases
that report one of its codes for what they say, those of the second to the cases that show
what they allow, and those of the third to the reason that no case can show them.
"""
REJECTED_KINDS = ("reject", "reject-code")
CONTEXT_BEFORE_A_CODE = 80
CONTEXT_AFTER_A_CODE = 20
"""How many characters of its text a message shows before and after a code that no rule quotes."""
PROCEDURE_CODES = {"manifest-reads": "H1006", "audit": "H0807"}
"""The code that every case of a procedure expects from huros, beside the one that a case may give."""
VENDORED_FILE_CODE = "H1005"
"""The code that a fetch case with vendored packages expects once one of their files has changed (Section 8.11)."""


def reference(number: str) -> str:
    """How the PDF refers to the chapter, the appendix or the section with a number."""
    if "." in number:
        return f"Section {number}"
    return f"Chapter {number}" if number.isdigit() else f"Appendix {number}"


def reader_text(source: str, sections: dict[str, str]) -> str:
    """A text of the sources on one line as the PDF shows it: its cross-references have their numbers, and its index entries no marks."""
    text = CROSS_REFERENCE.sub(lambda match: reference(sections[match.group(1)]), source)
    return " ".join(html.unescape(INDEX_ENTRY.sub(r"\1", text)).split())


def without_samples(source: str) -> str:
    """The source of a chapter with the productions of its grammar as text and without its samples."""
    return build.FENCE.sub(lambda fence: fence.group(2) if fence.group(1) == GRAMMAR_LANGUAGE else "", source)


def chapter_places(sections: dict[str, str]) -> Iterator[tuple[str, str]]:
    """The source of every section of the chapters outside its samples, without what tools/build.py generates from the data."""
    for chapter in sorted(CHAPTERS.glob("*.md")):
        source = without_samples(chapter.read_text(encoding="utf-8"))
        headings = list(HEADING.finditer(source))
        ends = [heading.start() for heading in headings[1:]] + [len(source)]
        for heading, end in zip(headings, ends):
            yield reference(sections[heading.group(3)]), source[heading.end():end]


def data_places(value: object, place: str) -> Iterator[tuple[str, str]]:
    """Every text of the specification's data, at the entry that holds it, such as strings.split for the function split of strings."""
    if isinstance(value, str):
        yield place, value
    elif isinstance(value, list):
        for item in value:
            yield from data_places(item, place)
    elif isinstance(value, dict):
        name = value.get("name") or value.get("signature")
        inner = ".".join(part for part in (place, name) if part)
        for item in value.values():
            yield from data_places(item, inner)


def rule_places(data: dict, sections: dict[str, str]) -> dict[str, list[str]]:
    """The texts that hold the rules, by the section, the erratum or the entry of the data where they stand."""
    errata = [(f"Erratum {number}", text) for number, text in RESOLUTION.findall(ERRATA.read_text(encoding="utf-8"))]
    places: dict[str, list[str]] = {}
    for place, text in (*chapter_places(sections), *data_places(data, ""), *errata):
        places.setdefault(place, []).append(reader_text(text, sections))
    return places


def expected_codes(case: TestCase) -> set[str]:
    """The codes that a case expects of the compiler or of its program."""
    codes = {case.code, *(warning.partition(" ")[0] for warning in case.compiler_warnings)}
    codes.add(PROCEDURE_CODES.get(case.extra.get("procedure", ""), ""))
    if "vendored" in case.extra:
        codes.add(VENDORED_FILE_CODE)
    return codes - {""}


def check_reported(owner: str, passage: str, codes: set[str], case: TestCase) -> set[str]:
    """The codes of the rule that a case reports, of which there must be one. A rule that names no code is shown by any."""
    reported = codes & expected_codes(case) if codes else expected_codes(case)
    if not reported:
        raise GenerationError(f"{owner} names {case.directory()} for {passage!r}, which expects {', '.join(sorted(codes)) or 'no code'}")
    return reported


def check_accepted(owner: str, passage: str, codes: set[str], case: TestCase) -> set[str]:
    """
    The codes that the passage says are not reported. A case that shows what a rule allows is
    none of a rejected program, and reports no code of the rule.
    """
    if case.kind in REJECTED_KINDS or codes & expected_codes(case):
        raise GenerationError(f"{owner} names {case.directory()} for {passage!r}, whose program is not accepted without one of its codes")
    absent = set(CODE.findall(passage))
    if absent and not NEGATION.search(passage):
        raise GenerationError(f"{owner} gives {passage!r} as accepted, which says that {', '.join(sorted(absent))} is reported")
    return absent


def check_rule(rule: dict, places: dict[str, list[str]], cases: dict[str, TestCase]) -> None:
    """A rule quotes its place, its passages stand in it, its cases show them, and none of its codes is left out."""
    owner = f"the rule {rule['text']!r} of {rule['place']}"
    refuse_unread_fields(owner, rule, {"place", "text", *RULE_TABLES}, "tests/rules.toml")
    text = rule["text"]
    if not any(text in held for held in places.get(rule["place"], [])):
        raise GenerationError(f"{owner} does not stand there")
    for passage in (passage for table in RULE_TABLES for passage in rule.get(table, {})):
        if passage not in text:
            raise GenerationError(f"{owner} does not say {passage!r}")
    codes = set(CODE.findall(text))
    shown = {code for passage in rule.get("untested", {}) for code in CODE.findall(passage)}
    for table, check in (("reported", check_reported), ("accepted", check_accepted)):
        for passage, names in rule.get(table, {}).items():
            unknown = sorted(set(names) - cases.keys())
            if unknown or not names:
                raise GenerationError(f"{owner} names {', '.join(unknown) or 'no case'} for {passage!r}, which the suite does not have")
            shown = shown.union(*(check(owner, passage, codes, cases[name]) for name in names))
    if codes - shown:
        raise GenerationError(f"{owner} has no case and no reason for {', '.join(sorted(codes - shown))}")


def unquoted_codes(rules: list[dict], places: dict[str, list[str]]) -> Iterator[str]:
    """Every code that the specification or an erratum names outside the texts that the rules quote, with the words around it."""
    for place, texts in places.items():
        quotations = [re.compile(re.escape(rule["text"])) for rule in rules if rule["place"] == place]
        for text in texts:
            quoted = [match.span() for quotation in quotations for match in quotation.finditer(text)]
            for code in CODE.finditer(text):
                if not any(start <= code.start() and code.end() <= end for start, end in quoted):
                    context = text[max(code.start() - CONTEXT_BEFORE_A_CODE, 0):code.end() + CONTEXT_AFTER_A_CODE]
                    yield f"{code.group()} of {place} in {context!r}"


def check_rules(rules: list[dict], programs: list[dict], places: dict[str, list[str]], cases: list[TestCase]) -> None:
    """
    Every rule of tests/rules.toml stands at its place and is shown by its cases, none that
    names a code is missing there, and every program there shows a rule.
    """
    by_directory = {case.directory(): case for case in cases}
    for rule in rules:
        check_rule(rule, places, by_directory)
    unquoted = list(unquoted_codes(rules, places))
    if unquoted:
        raise GenerationError("no rule of tests/rules.toml quotes\n" + "\n".join(unquoted))
    named = {name for rule in rules for table in ("reported", "accepted") for names in rule.get(table, {}).values() for name in names}
    unnamed = sorted({entry["id"] for entry in programs} - {Path(name).name for name in named})
    if unnamed:
        raise GenerationError(f"no rule of tests/rules.toml names {', '.join(unnamed)}")


def rule_program_case(entry: dict, catalog: dict) -> TestCase:
    """The case of a program that tests/rules.toml gives, in the category of the chapter that its rule cites."""
    owner = f"program {entry['id']}"
    disposition = entry["disposition"]
    if disposition not in RESULT_FIELDS:
        raise GenerationError(f"{owner} has an unknown disposition {disposition}")
    refuse_unread_fields(owner, entry, {"id", "disposition"} | PROGRAM_FIELDS | RESULT_FIELDS[disposition], f"the disposition {disposition}")
    chapter = cited_section(owner, entry["rule"]).partition(".")[0]
    category = CHAPTER_CATEGORY[chapter.zfill(2) if chapter.isdigit() else GRAMMAR_CHAPTER]
    return written_case(entry, owner, catalog, identifier=entry["id"], category=category, title=entry["rule"], origin=f"tests/rules.toml, {owner}")
