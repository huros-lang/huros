"""
Builds the Huros specification PDF from the sources in ../source.

Usage:
    python3 build.py [--output PATH] [--html PATH]

Steps: expand generated sections from the data files, validate every code sample
against the reference grammar, convert the chapters with pandoc (smart typography
disabled, so no dash ligatures are produced), number headings, build the table of
contents, glossary and index, lay the document out twice with WeasyPrint so the
index lists real page numbers, and finally lint the extracted text.
"""

from __future__ import annotations

import argparse
import html
import re
import subprocess
import sys
import tomllib
from pathlib import Path

import yaml
from bs4 import BeautifulSoup

import diagrams
import generators
import highlight
import lint
from errors import BuildError
from hurosparse import HurosSyntaxError, parse_source, parse_statements

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "source"
CHAPTERS = SOURCE / "chapters"
DATA = SOURCE / "data"
ASSETS = ROOT / "assets"
DEFAULT_OUTPUT = ROOT / "huros-specification-v0.1.pdf"

FENCE = re.compile(r"^```([A-Za-z0-9-]*)[ \t]*\n(.*?)^```[ \t]*$", re.MULTILINE | re.DOTALL)
GENERATE = re.compile(r"^<!-- generate: ([a-z0-9-]+) -->$", re.MULTILINE)
VALIDATED_LANGUAGES = {
    "huros": ("module", True),
    "huros-fragment": ("statements", True),
    "huros-reject": ("module", True),
    "huros-reject-fragment": ("statements", True),
    "huros-invalid": ("module", False),
}


def load_data() -> dict:
    """Loads every data file; files named stdlib-*.yaml each hold one library module."""
    data: dict = {"stdlib": {"modules": []}}
    for path in sorted(DATA.glob("*.yaml")):
        with path.open(encoding="utf-8") as stream:
            content = yaml.safe_load(stream)
        if path.stem.startswith("stdlib-"):
            data["stdlib"]["modules"].append(content)
        else:
            data[path.stem] = content
    return data


def validate_sample(language: str, code: str, origin: str, catalog: dict, known: set[str]) -> None:
    mode, must_parse = VALIDATED_LANGUAGES[language]
    parse = parse_source if mode == "module" else parse_statements
    try:
        parser = parse(code)
    except HurosSyntaxError as error:
        if must_parse:
            raise BuildError(f"{origin}: sample does not conform to the grammar: {error}\n{code}") from error
        return
    if not must_parse:
        raise BuildError(f"{origin}: sample marked huros-invalid parses successfully\n{code}")
    generators.check_library_references(parser, catalog, origin, code)
    generators.check_member_calls(parser, known, origin, code)


def extract_code_blocks(text: str, origin: str, catalog: dict, known: set[str], blocks: list[str]) -> str:
    def replace(match: re.Match) -> str:
        language = match.group(1) or "text"
        code = match.group(2)
        if code.endswith("\n"):
            code = code[:-1]
        if language in VALIDATED_LANGUAGES:
            validate_sample(language, code + "\n", origin, catalog, known)
        if language in ("toml", "lock"):
            try:
                tomllib.loads(code)
            except tomllib.TOMLDecodeError as error:
                raise BuildError(f"{origin}: TOML sample is invalid: {error}") from error
        blocks.append(highlight.render_block(language, code))
        return f"\n\nCODEBLOCKPLACEHOLDER{len(blocks) - 1:05d}\n\n"

    return FENCE.sub(replace, text)


def expand_generated(text: str, data: dict) -> str:
    def replace(match: re.Match) -> str:
        name = match.group(1)
        producer = generators.PRODUCERS.get(name) or diagrams.PRODUCERS.get(name)
        if producer is None:
            raise BuildError(f"unknown generated section '{name}'")
        return producer(data)

    return GENERATE.sub(replace, text)


def markdown_to_html(markdown: str) -> str:
    result = subprocess.run(
        [
            "pandoc",
            "--from=markdown-smart+pipe_tables+bracketed_spans+fenced_divs+raw_html",
            "--to=html5",
            "--wrap=none",
            "--no-highlight",
        ],
        input=markdown,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise BuildError(f"pandoc failed: {result.stderr}")
    return result.stdout


def substitute(body_html: str, marker: str, fragments: list[str]) -> str:
    for number, fragment in enumerate(fragments):
        placeholder = f"<p>{marker}{number:05d}</p>"
        if body_html.count(placeholder) != 1:
            raise BuildError(f"placeholder {marker}{number:05d} was not preserved exactly once by pandoc")
        body_html = body_html.replace(placeholder, fragment)
    return body_html


def prose_text(soup: BeautifulSoup, glossary: str) -> str:
    """Text of the document without code, used for vocabulary checks."""
    prose = BeautifulSoup(str(soup) + glossary, "html.parser")
    for element in prose.find_all(["pre", "code"]):
        element.decompose()
    for element in prose.find_all(class_=["api-signature", "code-block"]):
        element.decompose()
    return prose.get_text(" ")


def number_headings(soup: BeautifulSoup) -> list[dict]:
    """Numbers chapters, sections and appendices; returns the table-of-contents entries."""
    entries = []
    chapter = 0
    appendix = 0
    counters = [0, 0, 0]
    label = ""
    for heading in soup.find_all(["h1", "h2", "h3", "h4"]):
        level = int(heading.name[1])
        classes = heading.get("class", [])
        if not heading.get("id"):
            raise BuildError(f"heading without an identifier: {heading.get_text()}")
        if level == 1:
            counters = [0, 0, 0]
            if "unnumbered" in classes:
                label = ""
            elif "appendix" in classes:
                appendix += 1
                label = chr(ord("A") + appendix - 1)
            else:
                chapter += 1
                label = str(chapter)
            number = label
        elif "unnumbered" in classes or not label:
            number = ""
        else:
            counters[level - 2] += 1
            for deeper in range(level - 1, 3):
                counters[deeper] = 0
            number = ".".join([label] + [str(value) for value in counters[: level - 1]])
        title = heading.get_text().strip()
        heading["data-number"] = number
        heading["data-title"] = title
        heading.clear()
        if number:
            prefix = soup.new_tag("span", attrs={"class": "heading-number"})
            prefix.string = ("Appendix " + number if level == 1 and "appendix" in classes else number)
            heading.append(prefix)
            heading.append(" ")
        heading.append(title)
        if level == 1:
            heading["data-running"] = (("Appendix " + number + ". ") if "appendix" in classes else (number + ". " if number else "")) + title
        if level <= 2:
            entries.append({"level": level, "id": heading["id"], "number": number, "title": title, "appendix": "appendix" in classes})
    return entries


def resolve_cross_references(soup: BeautifulSoup, draft: bool) -> None:
    targets = {}
    for heading in soup.find_all(["h1", "h2", "h3", "h4"]):
        number = heading.get("data-number", "")
        if heading.name == "h1" and "appendix" in heading.get("class", []):
            targets[heading["id"]] = f"Appendix {number}"
        elif heading.name == "h1":
            targets[heading["id"]] = f"Chapter {number}" if number else heading["data-title"]
        else:
            targets[heading["id"]] = f"Section {number}"
    for link in soup.find_all("a", class_="xref"):
        target = link.get("href", "")[1:]
        if target not in targets:
            if not draft:
                raise BuildError(f"cross-reference to unknown identifier '{target}'")
            print(f"draft: unresolved cross-reference '{target}'", file=sys.stderr)
            link.string = "Section ??"
            continue
        link.string = targets[target]


TABLE_INDEX_FORMS = {
    "Keyword": "{} (keyword)",
    "Pragma": "pragma {}",
    "Code": "{}",
    "Command": "{} (command)",
    "Option": "{} (option)",
    "Field": "{} (manifest field)",
    "Documentation field": "{} (documentation field)",
    "Alias": "{} (alias)",
    "Form": "{}",
    "Signature": "{} (builtin)",
    "Failure class": "{}",
    "Check": "{} check",
    "Rule": "rule {}",
    "Report": "{} report",
    "Module": "{} module",
    "Type": "{} (type)",
    "Target": "{} (target)",
    "Runner label": "{} (runner label)",
    "Layout": "{} layout",
    "Mode": "{} mode",
    "Profile": "{} profile",
    "Directory": "{} (directory)",
    "Member": "{}",
    "Status": "{}",
    "Exit status": "exit status {}",
}

# Tables whose first column has a generic header are indexed by the section that holds them.
SECTION_HEADERS = {
    ("documentation", "Field"): "Documentation field",
    ("exit-status", "Status"): "Exit status",
}


def index_term_from_cell(header: str, cell) -> str | None:
    text = cell.get_text(" ", strip=True)
    if not text:
        return None
    if header == "Signature":
        match = re.search(r"([a-z]+)\(", text)
        text = match.group(1) if match else text.split()[0]
    elif header in ("Target", "Runner label", "Code", "Keyword", "Alias", "Pragma", "Option", "Field", "Documentation field", "Command"):
        text = text.split(" supplied as ")[0].split()[0] if header in ("Target", "Runner label") else text
    return TABLE_INDEX_FORMS[header].format(text)


def index_tables(soup: BeautifulSoup) -> None:
    """Adds index anchors to the first cell of every row of reference tables."""
    for table in soup.find_all("table"):
        header_row = table.find("thead")
        if header_row is None:
            continue
        headers = [cell.get_text(" ", strip=True) for cell in header_row.find_all("th")]
        if not headers:
            continue
        section = table.find_previous(["h2", "h3"])
        section_id = section.get("id", "") if section is not None else ""
        headers[0] = SECTION_HEADERS.get((section_id, headers[0]), headers[0])
        if headers[0] not in TABLE_INDEX_FORMS:
            continue
        body = table.find("tbody") or table
        for row in body.find_all("tr", recursive=False):
            cells = row.find_all("td", recursive=False)
            if not cells:
                continue
            term = index_term_from_cell(headers[0], cells[0])
            if term:
                marker = soup.new_tag("span", attrs={"class": "ix", "data-term": term})
                cells[0].insert(0, marker)


def collect_index(soup: BeautifulSoup) -> dict[str, list[str]]:
    index: dict[str, list[str]] = {}
    for number, span in enumerate(soup.find_all("span", class_="ix")):
        term = span.get("data-term") or span.get_text().strip()
        anchor = f"ix{number:05d}"
        span["id"] = anchor
        index.setdefault(term, []).append(anchor)
    return index


def table_of_contents(entries: list[dict]) -> str:
    rows = []
    for entry in entries:
        number = entry["number"]
        if entry["level"] == 1 and entry["appendix"]:
            number = f"Appendix {number}"
        css = "toc-chapter" if entry["level"] == 1 else "toc-section"
        rows.append(
            f'<a class="{css}" href="#{entry["id"]}"><span class="toc-number">{html.escape(number)}</span>'
            f'<span class="toc-title">{html.escape(entry["title"])}</span></a>'
        )
    return '<nav class="toc" id="contents"><h1 class="toc-heading" id="contents-heading">Contents</h1>' + "".join(rows) + "</nav>"


def index_section(index: dict[str, list[str]], anchor_pages: dict[str, int] | None) -> str:
    groups: dict[str, list[str]] = {}
    for term in sorted(index, key=lambda value: (value.lower(), value)):
        initial = term[0].upper() if term[0].isalpha() else "Symbols"
        anchors = index[term]
        if anchor_pages is None:
            references = ", ".join(f'<a class="ix-page" href="#{anchor}"></a>' for anchor in anchors)
        else:
            seen = []
            for anchor in anchors:
                page = anchor_pages.get(anchor)
                if page is not None and page not in [existing for existing, _ in seen]:
                    seen.append((page, anchor))
            references = ", ".join(f'<a class="ix-number" href="#{anchor}">{page}</a>' for page, anchor in sorted(seen))
        groups.setdefault(initial, []).append(
            f'<div class="ix-entry"><span class="ix-term">{html.escape(term)}</span> <span class="ix-refs">{references}</span></div>'
        )
    body = "".join(
        f'<div class="ix-group"><h3 class="ix-letter" id="index-{html.escape(letter.lower())}">{html.escape(letter)}</h3>{"".join(items)}</div>'
        for letter, items in groups.items()
    )
    return f'<section class="index"><h1 id="index" class="unnumbered back">Index</h1><div class="ix-columns">{body}</div></section>'


def cover_page() -> str:
    icon = (ASSETS / "huros-icon.svg").read_text(encoding="utf-8")
    icon = re.sub(r"<title[^>]*>.*?</title>", "", icon, flags=re.DOTALL)
    icon = icon.replace('width="256" height="256"', 'class="cover-logo"')
    return (
        '<section class="cover">'
        f"{icon}"
        '<div class="cover-name">Huros</div>'
        '<div class="cover-title">Language Specification</div>'
        '<div class="cover-version">Version 0.1</div>'
        '<div class="cover-date">November 2026</div>'
        "</section>"
    )


def assemble(body: str, toc: str, glossary: str, index_html: str) -> str:
    css = (SOURCE / "style.css").read_text(encoding="utf-8")
    return (
        "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\">"
        "<title>Huros Language Specification, Version 0.1</title>"
        '<meta name="description" content="Specification of the Huros programming language, toolchain and standard library">'
        f"<style>{css}</style></head><body>"
        f"{cover_page()}{toc}<main>{body}</main>{glossary}{index_html}</body></html>"
    )


def anchor_page_numbers(document) -> dict[str, int]:
    pages = {}
    for number, page in enumerate(document.pages, start=1):
        for anchor in page.anchors:
            pages.setdefault(anchor, number)
    return pages


def check_printed_signatures(soup: BeautifulSoup) -> None:
    """Every signature box shows exactly the text that was validated, indentation included."""
    boxes = soup.find_all(class_="api-signature")
    if not boxes:
        raise BuildError("no signature boxes found")
    for box in boxes:
        if box.name != "pre" or box.get_text() not in generators.PRINTED_SIGNATURES:
            raise BuildError(f"a signature box differs from its validated text:\n{box.get_text()}")


STRING_DELIMITERS = {'"', "{", "}"}


def check_symbol_table(soup: BeautifulSoup) -> None:
    """The symbol tokens listed in Section 2.10 must be exactly the terminals of the symbol production of Appendix A."""
    for code in soup.find_all("code"):
        if "\\|" in code.get_text():
            raise BuildError(f"a code span shows an escaped bar: {code.get_text()}")
    heading = soup.find(id="operator-tokens")
    table = heading.find_next("table") if heading is not None else None
    grammar = next((pre.get_text() for pre in soup.find_all("pre") if "symbol            =" in pre.get_text()), None)
    if table is None or grammar is None:
        raise BuildError("cannot find the symbol table of Section 2.10 or the symbol production of Appendix A")
    listed = {code.get_text() for code in table.find_all("code")} - STRING_DELIMITERS
    production = grammar[grammar.index("symbol            ="):]
    production = production[: production.index(";", production.index('","')) + 1]
    terminals = set(re.findall(r'"([^"]+)"', production))
    if listed != terminals:
        raise BuildError(f"symbol table and grammar differ: only in the table {sorted(listed - terminals)}, only in the grammar {sorted(terminals - listed)}")


def build(output: Path, html_output: Path | None, draft: bool) -> None:
    import weasyprint

    data = load_data()
    catalog = generators.library_catalog(data)
    known = generators.known_function_names(data)
    blocks: list[str] = []
    parts = []
    for chapter in sorted(CHAPTERS.glob("*.md")):
        text = chapter.read_text(encoding="utf-8")
        text = expand_generated(text, data)
        text = extract_code_blocks(text, chapter.name, catalog, known, blocks)
        parts.append(text)
    body_html = markdown_to_html("\n\n".join(parts))
    body_html = substitute(body_html, "CODEBLOCKPLACEHOLDER", blocks)
    body_html = substitute(body_html, "RAWHTMLPLACEHOLDER", generators.RAW_BLOCKS)
    soup = BeautifulSoup(body_html, "html.parser")
    check_printed_signatures(soup)
    check_symbol_table(soup)
    entries = number_headings(soup)
    resolve_cross_references(soup, draft)
    index_tables(soup)
    glossary = generators.glossary_section(data)
    glossary_soup = BeautifulSoup(glossary, "html.parser")
    for term in glossary_soup.find_all("dt"):
        term.insert(0, glossary_soup.new_tag("span", attrs={"class": "ix", "data-term": term.get_text(strip=True)}))
    soup.append(glossary_soup)
    index = collect_index(soup)
    glossary_section = soup.find("section", class_="glossary").extract()
    glossary = str(glossary_section)
    entries.append({"level": 1, "id": "glossary", "number": "", "title": "Glossary", "appendix": False})
    entries.append({"level": 1, "id": "index", "number": "", "title": "Index", "appendix": False})
    toc = table_of_contents(entries)
    first = assemble(str(soup), toc, glossary, index_section(index, None))
    document = weasyprint.HTML(string=first, base_url=str(ROOT)).render()
    pages = anchor_page_numbers(document)
    final_html = assemble(str(soup), toc, glossary, index_section(index, pages))
    if html_output:
        html_output.write_text(final_html, encoding="utf-8")
    final = weasyprint.HTML(string=final_html, base_url=str(ROOT)).render()
    final.write_pdf(str(output))
    problems = lint.check_pdf(output, prose_text(soup, glossary))
    if problems and not draft:
        raise BuildError("lint failed:\n" + "\n".join(problems))
    for problem in problems:
        print(f"draft: lint: {problem}", file=sys.stderr)
    print(f"wrote {output} ({len(final.pages)} pages, {len(blocks)} code blocks validated)")


def main() -> int:
    arguments = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    arguments.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    arguments.add_argument("--html", type=Path, default=None)
    arguments.add_argument("--draft", action="store_true", help="report unresolved references and lint findings without failing")
    options = arguments.parse_args()
    try:
        build(options.output, options.html, options.draft)
    except BuildError as error:
        print(f"build failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
