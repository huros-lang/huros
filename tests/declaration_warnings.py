"""
The warnings that errata E19 and E23 require at the declarations of an accepted program,
which every accepted case must list (decision 0008).
"""

from __future__ import annotations

import re
from pathlib import Path

from cases import GenerationError, TestCase
from specification import SAMPLE_LANGUAGES, Block, classify_word, tokenize

PRELUDE_TYPES = (
    "view", "editview", "array", "tuple", "optional", "outcome", "pointer", "vector", "dynamic",
    "editdynamic", "foreignfunction", "range", "order", "formatter",
)
"""
The composite type constructors, order and formatter. With the prelude interfaces of Section
9.4 and the variants of order below, they are the names of the prelude that warning W0205
covers besides the builtins of Table 4, which come from the specification's data (erratum E23).
"""
# The prelude interfaces of Section 9.4: derived, declared in its sample, and closed.
DERIVED_INTERFACES = ("copyable", "sendable", "shareable", "unanchored", "plain")
DECLARED_INTERFACES = (
    "equatable", "ordered", "printable", "iterable", "editable", "consumable", "addable",
    "subtractable", "multipliable", "divisible", "negatable",
)
CLOSED_INTERFACES = ("integral", "byteintegral", "floatingpoint", "numeric")
# The variants of order, which act as the prelude's constants.
ORDER_VARIANTS = ("less", "equal", "greater")
STANDARD_INTERFACES_HEADING = "standard-interfaces"
BUILTIN_NAME = re.compile(r"([a-z][a-z0-9]*)\(")
SIZED_TYPE_FORM = re.compile(r"(?:unsignedinteger|integer|uint|int)[0-9]+")
DECLARATION_WARNINGS = ("W0101", "W0102", "W0205")
DECLARATION_MODIFIERS = ("export", "unchecked", "foreign")
HEADER_POSITION = re.compile(r"^(W[0-9]{4}) in \S+ at line ([0-9]+), column ([0-9]+)$")


def hidden_prelude_names(data: dict, blocks: list[Block]) -> frozenset[str]:
    """
    The names that W0205 covers (erratum E23). The builtins are read from the data of Table
    4, and the interfaces that the sample of Section 9.4 declares are compared with it.
    """
    builtins = set()
    for entry in data["builtins"]["functions"]:
        match = BUILTIN_NAME.search(entry["signature"])
        if not match:
            raise GenerationError(f"no name in the builtin signature {entry['signature']!r}")
        builtins.add(match.group(1))
    samples = [block.code for block in blocks if block.heading == STANDARD_INTERFACES_HEADING and block.language in SAMPLE_LANGUAGES]
    declared = tuple(re.findall(r"^export interface ([a-z]+)", "\n".join(samples), re.M))
    if declared != DECLARED_INTERFACES:
        raise GenerationError(f"the sample of Section 9.4 declares the interfaces {declared}; read erratum E23 again")
    return frozenset(builtins).union(PRELUDE_TYPES, DERIVED_INTERFACES, DECLARED_INTERFACES, CLOSED_INTERFACES, ORDER_VARIANTS)


def warning_candidate(word: str) -> str:
    """
    The warning that a declaration named `word` gets (erratum E19): W0101 when it differs
    from a reserved word only in letter case, W0102 when it has the form of a sized type name
    with an invalid width, and nothing otherwise.
    """
    lowered = word.lower()
    if lowered != word and classify_word(lowered, 1, 1).kind != "name":
        return "W0101"
    if SIZED_TYPE_FORM.fullmatch(word) and classify_word(word, 1, 1).kind == "name":
        return "W0102"
    return ""


def is_op(token, symbol: str) -> bool:
    return token.kind == "op" and token.value == symbol


def declared_names(line: list) -> list:
    """The name tokens that one module-level logical line declares (Section 3.2)."""
    words = [token for token in line if not (token.kind == "keyword" and token.value in DECLARATION_MODIFIERS)]
    if not words or words[0].kind != "keyword":
        return []
    keyword, rest = words[0].value, words[1:]
    if keyword == "function":
        return [token for token, after in zip(rest, rest[1:]) if token.kind == "name" and is_op(after, "(")][:1]
    if keyword in ("structure", "enumeration", "interface", "type"):
        return rest[:1] if rest and rest[0].kind == "name" else []
    if keyword not in ("constant", "variable"):
        return []
    if rest and is_op(rest[0], "("):
        closing = next((index for index, token in enumerate(rest) if is_op(token, ")")), len(rest))
        return [token for token in rest[1:closing] if token.kind == "name"]
    target = rest[:next((index for index, token in enumerate(rest) if is_op(token, "=")), len(rest))]
    return [token for token in target if token.kind == "name"][-1:]


def module_declarations(tokens: list) -> list:
    """The name tokens that the module-level declarations of a program introduce, in order."""
    names = []
    depth = 0
    line: list = []
    for token in tokens:
        if token.kind in ("indent", "dedent"):
            depth += 1 if token.kind == "indent" else -1
        elif depth > 0:
            continue
        elif token.kind in ("newline", "eof"):
            names.extend(declared_names(line))
            line = []
        else:
            line.append(token)
    return names


def declaration_warnings(program: str, file: str, hidden: frozenset[str]) -> tuple[list[str], dict]:
    """
    The headers of the warnings that errata E19 and E23 require at the names of a program's
    module-level declarations, in the order of their positions, and the positions of every
    other name that could give W0101 or W0102 where a body declares it, with that code.
    """
    tokens = tokenize(program)
    declared = module_declarations(tokens)
    headers = []
    for token in declared:
        for code in (warning_candidate(token.value), "W0205" if token.value in hidden else ""):
            if code:
                headers.append(f"{code} in {file} at line {token.line}, column {token.column}")
    names = {token.value for token in declared}
    elsewhere: dict[str, list[tuple[str, int, int]]] = {}
    for token in tokens:
        if token.kind == "name" and token.value not in names and warning_candidate(token.value):
            elsewhere.setdefault(token.value, []).append((warning_candidate(token.value), token.line, token.column))
    return headers, elsewhere


def header_position(header: str) -> tuple[str, int, int]:
    match = HEADER_POSITION.match(header)
    if not match:
        raise GenerationError(f"{header!r} is not a warning header of Section 8.13 without its severity word")
    return match.group(1), int(match.group(2)), int(match.group(3))


def check_declaration_warnings(case: TestCase, hidden: frozenset[str]) -> None:
    """
    Fails when an accepted program does not list, in the order of their positions, exactly
    the declaration warnings that errata E19 and E23 require: those of its module-level
    declarations, which are computed, and one at a declaration of each other name that could
    give W0101 or W0102, which the case must list at one of that name's places, since the
    generator does not find declarations inside bodies.
    """
    if case.kind not in ("check", "run", "trap") or case.source not in case.files:
        return
    module_level, elsewhere = declaration_warnings(case.files[case.source], Path(case.source).name, hidden)
    listed = [warning for warning in case.compiler_warnings if warning.split(" ", 1)[0] in DECLARATION_WARNINGS]
    places = {place: name for name, found in elsewhere.items() for place in found}
    others = [warning for warning in listed if warning not in module_level]
    covered = {places.get(header_position(warning)) for warning in others}
    problems = []
    if [warning for warning in listed if warning in module_level] != module_level:
        problems.append(f"the warnings {module_level} of its module-level declarations")
    if None in covered or covered != set(elsewhere):
        problems.append(f"one warning at a place of each of {sorted(elsewhere)}")
    if sorted(listed, key=lambda warning: header_position(warning)[1:]) != listed:
        problems.append("the order of their positions")
    if problems:
        raise GenerationError(f"{case.directory()} lists the warnings {listed}; errata E19 and E23 require {'; '.join(problems)}")
