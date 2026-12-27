"""
The warnings that errata E19 and E23 require at the declarations of the programs of a case
that the compiler accepts, which the case must list (decision 0008).
"""

from __future__ import annotations

import re
from itertools import takewhile
from pathlib import Path

from cases import PROGRAM_SUFFIX, GenerationError, TestCase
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
ACCEPTED_KINDS = ("check", "run", "trap", "toolchain")
"""The kinds of the cases whose programs the runner has compiled without any warning that the case does not list."""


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
    The warning that a declaration of the name `word`, which is no reserved word itself, gets
    (erratum E19): W0101 when it differs from a reserved word only in letter case, W0102 when
    it has the form of a sized type name, whose width is then invalid, and nothing otherwise.
    """
    if classify_word(word.lower(), 1, 1).kind != "name":
        return "W0101"
    return "W0102" if SIZED_TYPE_FORM.fullmatch(word) else ""


def group_end(tokens: list, start: int) -> int:
    """The index after the parenthesized group that starts at an index of a logical line of a valid program."""
    at, depth = start + 1, 1
    while depth > 0:
        depth += (tokens[at].value == "(") - (tokens[at].value == ")")
        at += 1
    return at


def type_end(tokens: list, start: int) -> int:
    """The index after the type that starts at an index of a logical line of a valid program (Appendix A.2)."""
    at = start + 1 if tokens[start].value in ("read", "edit") else start
    if tokens[at].value == "function":
        parameters = at + 1 if tokens[at + 1].value == "(" else type_end(tokens, at + 1)
        end = group_end(tokens, parameters)
        return type_end(tokens, end + 1) if tokens[end].value == "fails" else end
    at += 1
    while tokens[at].value == ".":
        at += 2
    if tokens[at].value != "of":
        return at
    return group_end(tokens, at + 1) if tokens[at + 1].value == "(" else type_end(tokens, at + 1)


def declared_names(line: list) -> list:
    """The name tokens that one module-level logical line of a valid program declares (Section 3.2)."""
    keyword, *rest = (token for token in line if token.value not in DECLARATION_MODIFIERS)
    if keyword.kind == "doc":
        return []
    if keyword.value == "function":
        has_result_type = rest[0].kind != "name" or rest[1].value != "("
        return [rest[type_end(rest, 0)] if has_result_type else rest[0]]
    if keyword.value in ("structure", "enumeration", "interface", "type"):
        return rest[:1]
    if keyword.value not in ("constant", "variable"):
        return []
    target = list(takewhile(lambda token: token.value != "=", rest))
    names = [token for token in target if token.kind == "name"]
    return names if target[0].value == "(" else names[-1:]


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
        elif token.kind == "newline":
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


def check_program_warnings(case: TestCase, path: str, listed: list[str], hidden: frozenset[str]) -> None:
    """
    Fails when these listed warnings are not, in the order of their positions, exactly the
    declaration warnings that errata E19 and E23 require for one program of a case: those of
    its module-level declarations, which are computed, and one at a declaration of each other
    name that could give W0101 or W0102, which must stand at one of that name's places, since
    the generator does not find declarations inside bodies.
    """
    module_level, elsewhere = declaration_warnings(case.files[path], Path(path).name, hidden)
    places = {place: name for name, found in elsewhere.items() for place in found}
    others = [warning for warning in listed if warning not in module_level]
    covered = {places.get(header_position(warning)) for warning in others}
    problems = []
    if [warning for warning in listed if warning in module_level] != module_level:
        problems.append(f"the warnings {module_level} of its module-level declarations")
    if covered != set(elsewhere):
        problems.append(f"one warning at a place of each of {sorted(elsewhere)}")
    if sorted(listed, key=lambda warning: header_position(warning)[1:]) != listed:
        problems.append("the order of their positions")
    if problems:
        required = "; ".join(problems)
        raise GenerationError(f"{case.directory()} lists the warnings {listed} for {path}; errata E19 and E23 require {required}")


def check_declaration_warnings(case: TestCase, hidden: frozenset[str]) -> None:
    """
    Checks the declaration warnings of every program that a case has the compiler accept. The
    warnings that the case lists are those of its source. The modules of a package and the
    kernels that a program embeds must need none, since no case lists warnings for them.
    """
    if case.kind not in ACCEPTED_KINDS:
        return
    listed = [warning for warning in case.compiler_warnings if warning.partition(" ")[0] in DECLARATION_WARNINGS]
    if listed and case.source not in case.files:
        raise GenerationError(f"{case.directory()} lists the warnings {listed}, and the generator compares those of a single file only")
    for path in case.files:
        if path.endswith(PROGRAM_SUFFIX):
            check_program_warnings(case, path, listed if path == case.source else [], hidden)
