"""Produces tables and library reference sections from the data files in ../source/data."""

from __future__ import annotations

import html
import re

import highlight
from errors import BuildError
from hurosparse import ALIASES, KEYWORDS, HurosSyntaxError, parse_source

RAW_BLOCKS: list[str] = []
PRINTED_SIGNATURES: set[str] = set()
INLINE_CODE = re.compile(r"`([^`]+)`")
XREF = re.compile(r"\[([^\]]*)\]\(#([a-z0-9-]+)\)\{\.xref\}")
STATUS_LABELS = {
    "native": "Builds and runs tests natively",
    "emulated": "Builds and tests under emulation or VM",
    "link": "Cross-compile and link only",
    "infeasible": "Not currently feasible",
}


def raw(fragment: str) -> str:
    """Registers an HTML fragment and returns the placeholder paragraph that build.py replaces."""
    RAW_BLOCKS.append(fragment)
    return f"\n\nRAWHTMLPLACEHOLDER{len(RAW_BLOCKS) - 1:05d}\n\n"


def signature_box(text: str) -> str:
    """
        A box of one or more signatures. It is a pre element, because the HTML
        parser of the build keeps whitespace exactly only inside pre elements,
        and build.py checks that the box shows exactly the text registered here.
    """
    PRINTED_SIGNATURES.add(text)
    return f'<pre class="api-signature">{highlight.highlight_huros(text)}</pre>'


def inline(text: str) -> str:
    """Escapes prose, turns `code` spans into code elements and cross-references into links."""
    parts = []
    last = 0
    for match in INLINE_CODE.finditer(text):
        parts.append(html.escape(text[last:match.start()]))
        parts.append(f"<code>{html.escape(match.group(1))}</code>")
        last = match.end()
    parts.append(html.escape(text[last:]))
    joined = "".join(parts)
    return XREF.sub(lambda match: f'<a class="xref" href="#{match.group(2)}">{match.group(1)}</a>', joined)


def table(headers: list[str], rows: list[list[str]], css: str, caption: str | None = None) -> str:
    head = "".join(f"<th>{html.escape(header)}</th>" for header in headers)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    caption_html = f"<caption>{html.escape(caption)}</caption>" if caption else ""
    return f'<table class="{css}">{caption_html}<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


# Language surface tables


def keyword_table(data: dict) -> str:
    entries = data["keywords"]["keywords"]
    words = {entry["word"] for entry in entries}
    if words != set(KEYWORDS):
        raise BuildError(f"keyword data disagrees with the grammar: {sorted(words ^ set(KEYWORDS))}")
    rows = [
        [f"<code>{entry['word']}</code>", inline(entry["category"]), inline(entry["origin"]), inline(entry["justification"])]
        for entry in entries
    ]
    return raw(table(["Keyword", "Category", "Decision", "Justification"], rows, "keywords", "Keywords"))




def alias_table(data: dict) -> str:
    rows = []
    for alias, canonical in ALIASES.items():
        rows.append([f"<code>{alias}</code>", f"<code>{canonical}</code>", "keyword" if canonical in KEYWORDS else "reserved type name"])
    rows.append(["<code>int</code><i>N</i>", "<code>integer</code><i>N</i>", "reserved type name, 2 &#8804; N &#8804; 128"])
    rows.append(["<code>uint</code><i>N</i>", "<code>unsignedinteger</code><i>N</i>", "reserved type name, 1 &#8804; N &#8804; 128"])
    return raw(table(["Alias", "Canonical form", "Category"], rows, "aliases", "Official aliases"))


def builtins_table(data: dict) -> str:
    rows = []
    for entry in data["builtins"]["functions"]:
        rows.append([
            f"<code>{html.escape(entry['signature'])}</code>",
            inline(entry["semantics"]),
            inline(entry["allocation"]),
            inline(entry["failure"]),
            inline(entry["complexity"]),
            inline(entry["compiletime"]),
            inline(entry["safety"]),
        ])
    return raw(table(["Signature", "Semantics", "Allocation", "Failure modes", "Cost", "Compile time", "Safety"], rows, "builtins", "Builtin functions and forms"))


def type_property_table(data: dict) -> str:
    rows = [
        [
            f"<code>{html.escape(entry['form'])}</code>",
            inline(entry["applies"]),
            inline(entry["result"]),
            inline(entry["semantics"]),
            inline(entry["failure"]),
            inline(entry["safety"]),
        ]
        for entry in data["builtins"]["properties"]
    ]
    return raw(table(["Form", "Applies to", "Result", "Semantics", "Failure modes", "Safety"], rows, "properties", "Type properties"))


# Standard library


def library_catalog(data: dict) -> dict[str, set[str]]:
    catalog: dict[str, set[str]] = {}
    for module in data["stdlib"]["modules"]:
        members = set(module.get("types", {}) or {})
        members |= {entry["name"] for entry in module.get("constants", []) or []}
        for entry in module.get("functions", []) or []:
            members.add(entry["name"])
            members |= {related_name(item) for item in entry.get("related", []) or []}
        members |= set(module.get("submodules", []) or [])
        catalog[module["name"]] = members
    return catalog


PRELUDE_MEMBERS = {
    "first", "last", "splitat", "editsplitat", "swapelements", "fill", "copyfrom", "contains", "find",
    "sortelements", "takevalue", "load", "store", "volatileload", "volatilestore", "offset",
    "convert", "truncate", "saturate", "nearest", "fromaddress", "fromparts",
    "equals", "compare", "format", "debugformat", "writecharacter", "writevalue", "begin", "next", "beginedit", "nextedit", "consume",
    "nextowned", "add", "subtract", "multiply", "divide", "remainder", "negate",
}


def known_function_names(data: dict) -> set[str]:
    names = set(PRELUDE_MEMBERS)
    for module in data["stdlib"]["modules"]:
        names |= set(module.get("types", {}) or {})
        names |= {entry["name"] for entry in module.get("constants", []) or []}
        for entry in module.get("functions", []) or []:
            names.add(entry["name"])
            names |= {related_name(item) for item in entry.get("related", []) or []}
    for entry in data["builtins"]["functions"]:
        match = re.search(r"([a-z]+)\(", entry["signature"])
        if match:
            names.add(match.group(1))
    return names


def check_member_calls(parser, known: set[str], origin: str, code: str) -> None:
    for name, line in parser.member_calls:
        if name not in known and name not in parser.declared_functions and name not in parser.declared_variants:
            raise BuildError(f"{origin}: line {line} calls {name}, which neither the sample nor the library declares\n{code}")


# The core layer's target module is usable without an import (Section 9.1).
IMPLICIT_MODULES = {"target"}


def check_library_references(parser, catalog: dict[str, set[str]], origin: str, code: str) -> None:
    for alias, member, line in parser.module_references:
        imported = alias in parser.imports or alias in IMPLICIT_MODULES
        if alias in catalog and not imported and alias not in parser.local_names:
            raise BuildError(f"{origin}: line {line} uses the module {alias}, which the sample does not import\n{code}")
    aliases = {alias: path for alias, path in parser.imports.items() if path in catalog}
    for alias, member, line in parser.module_references:
        if alias in aliases and member not in catalog[aliases[alias]]:
            raise BuildError(f"{origin}: line {line} refers to {aliases[alias]}.{member}, which the library does not define\n{code}")
    for path, name, line in parser.imported_names:
        if path in catalog and name not in catalog[path]:
            raise BuildError(f"{origin}: line {line} imports {path}.{name}, which the library does not define\n{code}")


def related_name(item) -> str:
    return item if isinstance(item, str) else item["name"]


def related_signatures(entry: dict, origin: str) -> list[str]:
    """Signatures of functions documented by an entry because they have the same form."""
    signatures = []
    for item in entry.get("related", []) or []:
        if isinstance(item, str):
            signature = re.sub(r"\b" + re.escape(entry["name"]) + r"\(", item + "(", entry["signature"], count=1)
        else:
            signature = item["signature"]
        signatures.append(layout_signature(signature, f"{origin}, related {related_name(item)}", related_name(item)))
    return signatures


def needs_body(signature: str) -> bool:
    """A one-line declaration of a function or type is documented without its body."""
    words = signature.split()
    declares = any(word in ("function", "structure", "enumeration", "interface") for word in words[:3])
    return declares and "\n" not in signature.strip()


def validate_signature(signature: str, origin: str, expected_name: str | None = None, append_body: bool | None = None) -> None:
    if append_body is None:
        append_body = needs_body(signature)
    text = signature + "\n    pass\n" if append_body else signature
    try:
        parser = parse_source(text.rstrip("\n") + "\n")
        if expected_name is not None and parser.declared_functions != {expected_name}:
            raise BuildError(f"{origin}: signature declares {sorted(parser.declared_functions)}, expected {expected_name}")
    except HurosSyntaxError as error:
        raise BuildError(f"{origin}: signature does not conform to the grammar: {error}\n{signature}") from error


# The program in which examples of freestanding-only functions run (Section 9.5).
FREESTANDING_HARNESS = """import diagnostics
import hardware

function sendbyte(unsignedinteger8 byte)
    unchecked "0x40004004 and 0x40004000 are the state and data registers of UART0"
        constant stateaddress = pointer of unsignedinteger32.fromaddress(0x40004004)
        constant dataaddress = pointer of unsignedinteger32.fromaddress(0x40004000)
        constant state = hardware.register of unsignedinteger32 (stateaddress)
        variable data = hardware.register of unsignedinteger32 (dataaddress)
        while (state.load() & 1) != 0
            pass
        data.store(unsignedinteger32(byte))

function report(string text)
    for byte in text.bytes
        sendbyte(byte)
    sendbyte(10)

function example()
    pass

pragma entry
function never start()
    unchecked "0x40004008 is the control register of UART0"
        constant controladdress = pointer of unsignedinteger32.fromaddress(0x40004008)
        variable control = hardware.register of unsignedinteger32 (controladdress)
        control.store(1)
    example()
    while true
        hardware.waitforinterrupt()

pragma traphandler
function never stop(diagnostics.trapinfo information)
    report(information.message)
    while true
        hardware.waitforinterrupt()
"""


def freestanding_harness(data: dict) -> str:
    try:
        parse_source(FREESTANDING_HARNESS)
    except HurosSyntaxError as error:
        raise BuildError(f"the freestanding harness does not parse: {error}") from error
    return raw(highlight.render_block("huros", FREESTANDING_HARNESS.rstrip("\n")))


def example_program(module: dict, entry: dict) -> str:
    """
        The complete source an example stands for: the imports, any module-level
        declarations, and the statements of the example as the body of main.
    """
    imports = [module["name"]] + list(entry.get("imports", []) or [])
    parts = ["".join(f"import {name}\n" for name in dict.fromkeys(imports))]
    if entry.get("declarations"):
        parts.append(entry["declarations"].rstrip("\n") + "\n")
    if entry.get("example"):
        body = "\n".join("    " + line if line.strip() else line for line in entry["example"].rstrip("\n").split("\n"))
        if entry.get("harness") == "freestanding":
            return FREESTANDING_HARNESS.replace("function example()\n    pass\n", f"function example()\n{body}\n")
        parts.append(f"function main()\n{body}\n")
    if len(parts) == 1:
        raise BuildError(f"stdlib {module['name']}.{entry['name']}: entry has neither an example nor declarations")
    return "\n".join(parts)


BREAK_WORDS = {"and", "or"}
SIGNATURE_TOKEN = re.compile(r'"(?:\\.|[^"\\])*"|[A-Za-z_][A-Za-z0-9_]*|\s+|.')


def break_points(text: str) -> list[int]:
    """
        Offsets just after each comma, opening parenthesis and the words and and
        or, outside string literals and outside the type-argument lists that
        follow the word of, so that a type such as list of (T, A) is never split.
    """
    points = []
    position = 0
    type_arguments = []
    previous_word = ""
    for token in SIGNATURE_TOKEN.findall(text):
        position += len(token)
        inside_type_arguments = any(type_arguments)
        if token == "(":
            type_arguments.append(previous_word == "of")
            if not any(type_arguments):
                points.append(position)
        elif token == ")":
            if type_arguments:
                type_arguments.pop()
        elif (token == "," or token in BREAK_WORDS) and not inside_type_arguments:
            points.append(position)
        if token.strip():
            previous_word = token
    return points


def break_long_line(line: str, origin: str) -> list[str]:
    """
        Splits a line longer than the code box at legal continuation points. A
        line may continue after a comma, after an opening parenthesis and after
        the words and and or; continuation lines are indented eight spaces more
        than the line, which the rules of Section 2.2.1 allow inside and outside
        brackets.
    """
    limit = highlight.CODE_LINE_LIMIT
    if len(line) <= limit:
        return [line]
    indent = len(line) - len(line.lstrip(" "))
    body = line.strip()
    cuts = [0] + break_points(body) + [len(body)]
    segments = [body[start:end] for start, end in zip(cuts, cuts[1:]) if body[start:end]]
    lines = []
    current = " " * indent
    continuation = " " * (indent + 8)
    for segment in segments:
        candidate = current + (segment if current.strip() else segment.lstrip())
        if len(candidate.rstrip()) <= limit or not current.strip():
            current = candidate
            continue
        lines.append(current.rstrip())
        current = continuation + segment.lstrip()
    lines.append(current.rstrip())
    for text in lines:
        if len(text) > limit:
            raise BuildError(f"{origin}: cannot break this line to fit {limit} characters:\n{text}")
    return lines


def layout_signature(signature: str, origin: str, expected_name: str | None = None) -> str:
    """Validates a signature, breaks its long lines, and validates the text as it will be printed."""
    validate_signature(signature, origin, expected_name)
    original = signature.rstrip("\n")
    printed = "\n".join(part for line in original.split("\n") for part in break_long_line(line, origin))
    if printed != original:
        validate_signature(printed, f"{origin} (as printed)", expected_name, append_body=needs_body(signature))
    return printed


# Operator functions may be exercised through their operators instead of by name.
OPERATOR_USES = {
    "add": [r"\+"], "subtract": [r" - "], "multiply": [r"\*"], "divide": [r" / "], "remainder": [r" % "],
    "negate": [r"-[a-z(]"], "equals": [r"==", r"!="], "compare": [r" < ", r" > ", r" <= ", r" >= "],
    "format": [r"\{[a-z][a-z0-9.]*\}"],
}


def check_example_coverage(module: dict, entry: dict) -> None:
    """Every function an entry documents, other than create, is called by the entry's example."""
    code = (entry.get("example") or "") + (entry.get("declarations") or "")
    names = [entry["name"]] + [related_name(item) for item in entry.get("related", []) or []]
    for name in dict.fromkeys(names):
        if name == "create" or re.search(rf"\b{name}\s*\(|\b{name} of\b", code):
            continue
        if name == "length" and re.search(r"\.length\b", code):
            continue
        if any(re.search(pattern, code) for pattern in OPERATOR_USES.get(name, [])):
            continue
        raise BuildError(f"stdlib {module['name']}.{entry['name']}: the example does not call {name}")


def validate_example(module: dict, entry: dict, catalog: dict, known: set[str]) -> str:
    program = example_program(module, entry)
    try:
        parser = parse_source(program)
    except HurosSyntaxError as error:
        raise BuildError(f"stdlib {module['name']}.{entry['name']}: example does not parse: {error}\n{program}") from error
    check_library_references(parser, catalog, f"stdlib {module['name']}.{entry['name']}", program)
    check_member_calls(parser, known, f"stdlib {module['name']}.{entry['name']}", program)
    return program


def module_overview_table(data: dict) -> str:
    rows = []
    for module in data["stdlib"]["modules"]:
        rows.append([
            f"<code>{module['name']}</code>",
            inline(module["layer"]),
            inline(module["summary"]),
            ", ".join(f"<code>{name}</code>" for name in module.get("depends", []) or []) or "none",
        ])
    return raw(table(["Module", "Layer", "Purpose", "Depends on"], rows, "modules", "Standard library modules"))


def render_type_entries(module: dict) -> str:
    items = []
    for name, entry in (module.get("types") or {}).items():
        declaration = layout_signature(entry["declaration"], f"stdlib {module['name']}.{name}")
        items.append(
            '<div class="api api-type">'
            f'<span class="ix" data-term="{html.escape(name)} ({module["name"]} type)"></span>'
            f"{signature_box(declaration)}"
            f'<p>{inline(entry["semantics"])}</p></div>'
        )
    for entry in module.get("constants") or []:
        declaration = layout_signature(entry["declaration"], f"stdlib {module['name']}.{entry['name']}")
        items.append(
            '<div class="api api-type">'
            f'<span class="ix" data-term="{html.escape(entry["name"])} ({module["name"]} constant)"></span>'
            f"{signature_box(declaration)}"
            f'<p>{inline(entry["semantics"])}</p></div>'
        )
    return "".join(items)


def render_constants_example(module: dict, catalog: dict, known: set[str]) -> str:
    """One validated example that uses every constant of the module, as Section 9.5 requires."""
    constants = module.get("constants") or []
    if not constants:
        return ""
    example = module.get("constants_example")
    if not example:
        raise BuildError(f"stdlib {module['name']}: constants have no constants_example")
    entry = {"name": "constants", "example": example, "imports": module.get("constants_imports", [])}
    validate_example(module, entry, catalog, known)
    for constant in constants:
        if not re.search(rf"\b{module['name']}\.{constant['name']}\b", example):
            raise BuildError(f"stdlib {module['name']}: the constants example does not use {constant['name']}")
    extra = [name for name in dict.fromkeys(entry["imports"] or []) if name != module["name"]]
    label = "Huros statements using the constants" + (f"; also imports {', '.join(extra)}" if extra else "")
    block = highlight.render_block("huros-fragment", example.rstrip("\n"), label)
    if module.get("constants_output"):
        block += highlight.render_block("output", module["constants_output"].rstrip("\n"))
    return f'<div class="api"><div class="api-example">{block}</div></div>'


def render_function_entry(module: dict, entry: dict, catalog: dict, known: set[str]) -> str:
    signature = layout_signature(entry["signature"], f"stdlib {module['name']}.{entry['name']}", entry["name"])
    validate_example(module, entry, catalog, known)
    check_example_coverage(module, entry)
    facts = [
        ("Errors", entry["errors"]),
        ("Complexity", entry["complexity"]),
        ("Allocation", entry["allocation"]),
        ("Safety", entry["safety"]),
    ]
    facts_html = "".join(f"<tr><th>{label}</th><td>{inline(value)}</td></tr>" for label, value in facts)
    if entry.get("declarations"):
        example = highlight.render_block("huros", example_program(module, entry).rstrip("\n"))
    else:
        extra = [name for name in dict.fromkeys(entry.get("imports", []) or []) if name != module["name"]]
        label = "Huros statements" + (f"; also imports {', '.join(extra)}" if extra else "")
        if entry.get("harness") == "freestanding":
            label = "Huros statements, run in the freestanding harness"
        example = highlight.render_block("huros-fragment", entry["example"].rstrip("\n"), label)
    output = ""
    if entry.get("output"):
        output = highlight.render_block("output", entry["output"].rstrip("\n"))
    if entry.get("stderr"):
        output += highlight.render_block("stderr", entry["stderr"].rstrip("\n"))
    related = related_signatures(entry, f"stdlib {module['name']}.{entry['name']}")
    related_html = ""
    if related:
        related_html = (
            '<p class="api-related">The following functions have the same documentation, apart from their names and types:</p>'
            + signature_box("\n".join(related))
        )
    markers = "".join(
        f'<span class="ix" data-term="{html.escape(name)} ({module["name"]})"></span>'
        for name in [entry["name"]] + [related_name(item) for item in entry.get("related", []) or []]
    )
    return (
        '<div class="api">'
        f"{markers}"
        f"{signature_box(signature)}"
        f'<p class="api-semantics">{inline(entry["semantics"])}</p>'
        f"{related_html}"
        f'<table class="api-facts">{facts_html}</table>'
        f'<div class="api-example">{example}{output}</div>'
        "</div>"
    )


def library_reference(data: dict) -> str:
    catalog = library_catalog(data)
    known = known_function_names(data)
    sections = []
    for module in data["stdlib"]["modules"]:
        heading = f"\n\n## The {module['name']} module {{#library-{module['name']}}}\n\n"
        intro = module["description"].strip() + "\n\n"
        availability = f"Layer: {module['layer']}. Availability: {module['availability']}.\n\n"
        body = render_type_entries(module)
        body += render_constants_example(module, catalog, known)
        body += "".join(render_function_entry(module, entry, catalog, known) for entry in module.get("functions") or [])
        sections.append(heading + intro + availability + raw(f'<div class="api-list">{body}</div>'))
    return "".join(sections)


# Glossary


def glossary_section(data: dict) -> str:
    items = "".join(
        f'<dt id="glossary-{re.sub(r"[^a-z0-9]+", "-", entry["term"].lower())}">{html.escape(entry["term"])}</dt><dd>{inline(entry["definition"])}</dd>'
        for entry in sorted(data["glossary"]["terms"], key=lambda item: item["term"].lower())
    )
    return f'<section class="glossary"><h1 id="glossary" class="unnumbered back">Glossary</h1><dl>{items}</dl></section>'


# Continuous integration


def runner_table(data: dict) -> str:
    rows = [
        [f"<code>{html.escape(entry['label'])}</code>", inline(entry["image"]), inline(entry["architecture"]), inline(entry["note"])]
        for entry in data["targets"]["runners"]
    ]
    return raw(table(["Runner label", "Image", "Architecture", "Verified status, November 2026"], rows, "runners", "Runner labels named in the supplied matrix"))


def matrix_verbatim(data: dict) -> str:
    return raw(highlight.render_block("matrix", data["targets"]["matrix_as_included"].rstrip("\n")))


def target_status_tables(data: dict) -> str:
    output = []
    for group in data["targets"]["groups"]:
        rows = []
        for entry in group["entries"]:
            identifier = f"<code>{html.escape(entry['id'])}</code>"
            if entry.get("supplied"):
                identifier += f'<br><span class="small">supplied as <code>{html.escape(entry["supplied"])}</code></span>'
            rows.append([
                identifier,
                STATUS_LABELS[entry["status"]],
                inline(entry["how"]),
                inline(entry["basis"]),
            ])
        output.append(f"\n\n### {group['title']} {{#ci-{group['key']}}}\n\n{group['intro'].strip()}\n\n")
        output.append(raw(table(["Target", "Status", "How it is built and tested", "Basis"], rows, "targets")))
    return "".join(output)


def target_assumptions(data: dict) -> str:
    """Every target status whose basis rests on an assumption, with "as above" resolved within its group."""
    rows = []
    for group in data["targets"]["groups"]:
        previous = None
        for entry in group["entries"]:
            basis = entry.get("basis", "").strip()
            if "ssum" not in basis:
                previous = None if not basis.lower().startswith("as above") else previous
                continue
            if basis.lower().startswith("assumed, as above") and previous:
                basis = previous
            else:
                previous = basis
            rows.append([f"<code>{html.escape(entry['id'])}</code>", STATUS_LABELS[entry["status"]], inline(basis)])
    return raw(table(["Target", "Status", "Assumption and fallback"], rows, "targets", "Target statuses that rest on an assumption"))


def status_summary(data: dict) -> str:
    counts = {key: 0 for key in STATUS_LABELS}
    total = 0
    for group in data["targets"]["groups"]:
        for entry in group["entries"]:
            counts[entry["status"]] += 1
            total += 1
    rows = [[label, str(counts[key])] for key, label in STATUS_LABELS.items()]
    rows.append(["Total targets", str(total)])
    return raw(table(["Status", "Targets"], rows, "summary", "Status totals across the matrix"))


PRODUCERS = {
    "keyword-table": keyword_table,
    "alias-table": alias_table,
    "builtins-table": builtins_table,
    "type-property-table": type_property_table,
    "module-overview-table": module_overview_table,
    "library-reference": library_reference,
    "target-assumptions": target_assumptions,
    "freestanding-harness": freestanding_harness,
    "runner-table": runner_table,
    "matrix-verbatim": matrix_verbatim,
    "target-status-tables": target_status_tables,
    "target-status-summary": status_summary,
}
