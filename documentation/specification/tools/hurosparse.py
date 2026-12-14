"""
Reference lexer and parser for the Huros grammar in Appendix A of the specification.

The build uses this module to reject any code sample that does not conform to the
grammar. It mirrors the EBNF productions one to one; it performs no type checking.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

KEYWORDS = frozenset(
    """
    function return if elseif else for in while repeat until break continue match case
    pass defer to structure enumeration interface type constant variable foreign unchecked
    import export from as fails fail try must read edit take move and or not is of where
    true false none comment documentation pragma
    """.split()
)

ALIASES = {
    "int": "integer",
    "uint": "unsignedinteger",
    "bool": "boolean",
    "char": "character",
    "const": "constant",
    "var": "variable",
    "struct": "structure",
    "enum": "enumeration",
    "float": "float64",
}

FIXED_TYPES = frozenset(
    """
    boolean character string integer unsignedinteger float16 bfloat16 float32
    float64 float128 nothing never
    """.split()
)

SIZED_TYPE = re.compile(r"^(integer|unsignedinteger|int|uint)([0-9]+)$")

ASSIGNMENT_OPERATORS = frozenset("= += -= *= /= %= &= |= ^= <<= >>=".split())
COMPARISON_OPERATORS = frozenset("== != < <= > >=".split())
ADDITIVE_OPERATORS = frozenset("+ -".split())
MULTIPLICATIVE_OPERATORS = frozenset("* / %".split())
BITWISE_CHAIN_OPERATORS = frozenset("& | ^".split())
SHIFT_OPERATORS = frozenset("<< >>".split())
SYMBOL_OPERATORS = sorted(
    "<<= >>= == != <= >= << >> += -= *= /= %= &= |= ^= + - * / % = < > & | ^ ~ ( ) [ ] . ,".split(),
    key=len,
    reverse=True,
)
CONTINUATION_SYMBOLS = (
    ASSIGNMENT_OPERATORS
    | COMPARISON_OPERATORS
    | ADDITIVE_OPERATORS
    | MULTIPLICATIVE_OPERATORS
    | BITWISE_CHAIN_OPERATORS
    | SHIFT_OPERATORS
    | {","}
)
CONTINUATION_WORDS = frozenset("and or to until else is".split())
INDENT_WIDTH = 4


class HurosSyntaxError(Exception):
    """A violation of the lexical or syntactic grammar, with a diagnostic code."""

    def __init__(self, code: str, message: str, line: int, column: int):
        super().__init__(f"error {code} at line {line}, column {column}: {message}")
        self.code = code
        self.line = line
        self.column = column


@dataclass
class Token:
    kind: str
    value: object
    line: int
    column: int
    spelling: str = ""

    def is_op(self, *symbols: str) -> bool:
        return self.kind == "op" and self.value in symbols

    def is_keyword(self, *words: str) -> bool:
        return self.kind == "keyword" and self.value in words


@dataclass
class StringPart:
    """A literal segment (text) or an interpolation hole (tokens plus format words)."""

    text: str | None = None
    tokens: list[Token] = field(default_factory=list)
    spec: list[Token] = field(default_factory=list)


def classify_word(word: str, line: int, column: int) -> Token:
    if word in KEYWORDS:
        return Token("keyword", word, line, column, word)
    if word in ALIASES:
        canonical = ALIASES[word]
        kind = "type" if canonical in FIXED_TYPES else "keyword"
        return Token(kind, canonical, line, column, word)
    if word in FIXED_TYPES:
        return Token("type", word, line, column, word)
    sized = SIZED_TYPE.match(word)
    if sized:
        base = {"int": "integer", "uint": "unsignedinteger"}.get(sized.group(1), sized.group(1))
        width = int(sized.group(2))
        lowest = 2 if base == "integer" else 1
        if not sized.group(2).startswith("0") and lowest <= width <= 128:
            return Token("type", f"{base}{width}", line, column, word)
    return Token("name", word, line, column, word)


class LineScanner:
    """Tokenizes the content of one physical line; strings may hold nested interpolation."""

    def __init__(self, text: str, line: int, offset: int):
        self.text = text
        self.line = line
        self.offset = offset
        self.pos = 0

    def error(self, code: str, message: str) -> HurosSyntaxError:
        return HurosSyntaxError(code, message, self.line, self.offset + self.pos + 1)

    def peek(self, distance: int = 0) -> str:
        index = self.pos + distance
        return self.text[index] if index < len(self.text) else ""

    def scan(self, previous: Token | None, stop_at_brace: bool = False) -> tuple[list[Token], str | None]:
        """
        Returns the tokens of the line and the trailing comment text, if any.
        When stop_at_brace is set, scanning ends at the brace that closes an interpolation hole.
        """
        tokens: list[Token] = []
        depth = 0
        while self.pos < len(self.text):
            char = self.peek()
            if char == " ":
                self.pos += 1
                continue
            if char == "\t":
                raise self.error("H0002", "tab characters may appear only inside comments and documentation")
            column = self.offset + self.pos + 1
            last = tokens[-1] if tokens else previous
            if stop_at_brace and char == "}" and depth == 0:
                return tokens, None
            if char.isalpha() or char == "_":
                match = re.match(r"[A-Za-z0-9_]+", self.text[self.pos:])
                word = match.group(0)
                self.pos += len(word)
                if word == "comment" and not stop_at_brace:
                    remainder = self.text[self.pos:].strip(" ")
                    return tokens, remainder
                if word == "documentation" and not stop_at_brace:
                    remainder = self.text[self.pos:].strip(" ")
                    tokens.append(Token("docmarker", remainder, self.line, column, word))
                    self.pos = len(self.text)
                    return tokens, None
                if stop_at_brace and word == "as" and depth == 0:
                    tokens.append(Token("keyword", "as", self.line, column, word))
                    continue
                tokens.append(classify_word(word, self.line, column))
                continue
            if char.isdigit():
                tokens.append(self.scan_number(last))
                continue
            if char == '"':
                tokens.append(self.scan_string())
                continue
            if char == "{" or char == "}":
                raise self.error("H0011", f"unexpected character '{char}' outside a string literal")
            for symbol in SYMBOL_OPERATORS:
                if self.text.startswith(symbol, self.pos):
                    if symbol in ("(", "["):
                        depth += 1
                    elif symbol in (")", "]"):
                        depth -= 1
                    tokens.append(Token("op", symbol, self.line, column, symbol))
                    self.pos += len(symbol)
                    break
            else:
                raise self.error("H0011", f"unexpected character '{char}'")
        if stop_at_brace:
            raise self.error("H0013", "interpolation hole is not closed on this line")
        return tokens, None

    def scan_number(self, last: Token | None) -> Token:
        column = self.offset + self.pos + 1
        rest = self.text[self.pos:]
        if last is not None and last.is_op("."):
            match = re.match(r"[0-9]+", rest)
            self.pos += len(match.group(0))
            return Token("int", int(match.group(0)), self.line, column, match.group(0))
        patterns = [
            ("float", r"0x[0-9A-Fa-f](?:_?[0-9A-Fa-f])*\.[0-9A-Fa-f](?:_?[0-9A-Fa-f])*p[+-]?[0-9]+"),
            ("int", r"0x[0-9A-Fa-f](?:_?[0-9A-Fa-f])*"),
            ("int", r"0o[0-7](?:_?[0-7])*"),
            ("int", r"0b[01](?:_?[01])*"),
            ("float", r"[0-9](?:_?[0-9])*\.[0-9](?:_?[0-9])*(?:[eE][+-]?[0-9]+)?"),
            ("float", r"[0-9](?:_?[0-9])*[eE][+-]?[0-9]+"),
            ("int", r"[0-9](?:_?[0-9])*"),
        ]
        for kind, pattern in patterns:
            match = re.match(pattern, rest)
            if not match:
                continue
            spelling = match.group(0)
            following = rest[len(spelling):len(spelling) + 1]
            if following and (following.isalnum() or following == "_"):
                raise self.error("H0010", f"malformed numeric literal starting '{spelling}{following}'")
            if kind == "int" and re.match(r"0[0-9]", spelling):
                raise self.error("H0010", "decimal literals cannot have leading zeros")
            if kind == "float" and re.match(r"0[0-9]", spelling):
                raise self.error("H0010", "decimal literals cannot have leading zeros")
            self.pos += len(spelling)
            return Token(kind, spelling, self.line, column, spelling)
        raise self.error("H0010", "malformed numeric literal")

    def scan_string(self) -> Token:
        column = self.offset + self.pos + 1
        self.pos += 1
        parts: list[StringPart] = []
        buffer: list[str] = []
        while True:
            if self.pos >= len(self.text):
                raise self.error("H0014", "string literal is not closed on this line")
            char = self.peek()
            if char == '"':
                self.pos += 1
                break
            if char == "\\":
                buffer.append(self.scan_escape())
                continue
            if char == "{":
                parts.append(StringPart(text="".join(buffer)))
                buffer = []
                self.pos += 1
                parts.append(self.scan_hole())
                continue
            if char == "}":
                raise self.error("H0015", "a literal closing brace in a string must be written as \\}")
            if ord(char) < 0x20 or ord(char) == 0x7F:
                raise self.error("H0016", "control characters in string literals must be written as escapes")
            buffer.append(char)
            self.pos += 1
        parts.append(StringPart(text="".join(buffer)))
        return Token("string", parts, self.line, column, "string")

    def scan_escape(self) -> str:
        sequence = self.peek(1)
        simple = {"\\": "\\", '"': '"', "n": "\n", "r": "\r", "t": "\t", "0": "\0", "{": "{", "}": "}"}
        if sequence in simple:
            self.pos += 2
            return simple[sequence]
        if sequence == "x":
            digits = self.text[self.pos + 2:self.pos + 4]
            if not re.fullmatch(r"[0-7][0-9A-Fa-f]", digits):
                raise self.error("H0017", "\\x escapes take two hexadecimal digits from 00 to 7F")
            self.pos += 4
            return chr(int(digits, 16))
        if sequence == "u":
            match = re.match(r"\\u\{([0-9A-Fa-f]{1,6})\}", self.text[self.pos:])
            if not match:
                raise self.error("H0017", "\\u escapes have the form \\u{hex digits}")
            value = int(match.group(1), 16)
            if value > 0x10FFFF or 0xD800 <= value <= 0xDFFF:
                raise self.error("H0017", "\\u escape is not a Unicode scalar value")
            self.pos += len(match.group(0))
            return chr(value)
        raise self.error("H0017", f"unknown escape sequence \\{sequence}")

    def scan_hole(self) -> StringPart:
        start = self.pos
        nested = LineScanner(self.text, self.line, self.offset)
        nested.pos = self.pos
        tokens, _ = nested.scan(None, stop_at_brace=True)
        self.pos = nested.pos + 1
        if not tokens:
            raise HurosSyntaxError("H0018", "interpolation hole is empty", self.line, self.offset + start)
        spec: list[Token] = []
        for index, token in enumerate(tokens):
            if token.is_keyword("as"):
                spec = tokens[index + 1:]
                tokens = tokens[:index]
                if not spec:
                    raise HurosSyntaxError("H0019", "format specification after 'as' is empty", token.line, token.column)
                break
        return StringPart(tokens=tokens, spec=spec)


@dataclass
class PhysicalLine:
    number: int
    indent: int
    tokens: list[Token]


def physical_lines(source: str) -> list[tuple[int, str]]:
    if source.startswith("\ufeff"):
        source = source[1:]
    if re.search(r"\r(?!\n)", source):
        raise HurosSyntaxError("H0001", "a carriage return must be followed by a line feed", 1, 1)
    return list(enumerate(source.replace("\r\n", "\n").split("\n"), start=1))


def leading_spaces(text: str, number: int) -> int:
    count = 0
    for char in text:
        if char == " ":
            count += 1
        elif char == "\t":
            raise HurosSyntaxError("H0002", "indentation must use spaces only", number, count + 1)
        else:
            break
    return count


def tokenize(source: str) -> list[Token]:
    """Produces the token stream, including NEWLINE, INDENT and DEDENT tokens."""
    lines = physical_lines(source)
    logical: list[PhysicalLine] = []
    index = 0
    pending: PhysicalLine | None = None
    bracket_depth = 0
    continued_by_bracket = False
    while index < len(lines):
        number, text = lines[index]
        index += 1
        if not text.strip(" "):
            continue
        indent = leading_spaces(text, number)
        scanner = LineScanner(text[indent:], number, indent)
        tokens, comment_text = scanner.scan(pending.tokens[-1] if pending and pending.tokens else None)
        starts_line = pending is None
        if comment_text is not None and not tokens:
            if comment_text:
                continue
            if not starts_line:
                raise HurosSyntaxError("H0004", "a multi-line comment cannot appear inside a continued line", number, indent + 1)
            body_lines = 0
            while index < len(lines):
                body = lines[index][1]
                if body.strip(" \t") and len(body) - len(body.lstrip(" \t")) <= indent:
                    break
                body_lines += 1 if body.strip(" \t") else 0
                index += 1
            if body_lines == 0:
                raise HurosSyntaxError("H0004", "a comment must contain text", number, indent + 1)
            continue
        if comment_text == "" and tokens:
            raise HurosSyntaxError("H0004", "a trailing comment must contain text", number, indent + 1)
        if tokens and tokens[0].kind == "docmarker":
            if not starts_line:
                raise HurosSyntaxError("H0020", "documentation cannot appear inside a continued line", number, indent + 1)
            text_lines = [tokens[0].value] if tokens[0].value else []
            if not tokens[0].value:
                while index < len(lines):
                    body = lines[index][1]
                    if body.strip(" \t") and len(body) - len(body.lstrip(" \t")) <= indent:
                        break
                    text_lines.append(body.strip())
                    index += 1
                if not any(text_lines):
                    raise HurosSyntaxError("H0020", "documentation block is empty", number, indent + 1)
            logical.append(PhysicalLine(number, indent, [Token("doc", "\n".join(text_lines), number, indent + 1, "documentation")]))
            continue
        if any(token.kind == "docmarker" for token in tokens):
            raise HurosSyntaxError("H0020", "documentation must begin its own line", number, indent + 1)
        for token in tokens:
            if token.is_op("(", "["):
                bracket_depth += 1
            elif token.is_op(")", "]"):
                bracket_depth -= 1
                if bracket_depth < 0:
                    raise HurosSyntaxError("H0021", "closing bracket without an opening bracket", token.line, token.column)
        if pending is None:
            pending = PhysicalLine(number, indent, tokens)
        else:
            if not continued_by_bracket and indent <= pending.indent:
                raise HurosSyntaxError("H0022", "a continuation line must be indented more than the line it continues", number, indent + 1)
            pending.tokens.extend(tokens)
        last = pending.tokens[-1] if pending.tokens else None
        continued_by_bracket = bracket_depth > 0
        continued_by_operator = (
            last is not None
            and len(pending.tokens) > 1
            and (
                (last.kind == "op" and last.value in CONTINUATION_SYMBOLS)
                or (last.kind == "keyword" and last.value in CONTINUATION_WORDS)
            )
        )
        if continued_by_bracket or continued_by_operator:
            continue
        logical.append(pending)
        pending = None
    if pending is not None:
        raise HurosSyntaxError("H0023", "the file ends inside a continued line", pending.number, pending.indent + 1)
    return with_layout(logical)


def with_layout(logical: list[PhysicalLine]) -> list[Token]:
    stack = [0]
    stream: list[Token] = []
    for line in logical:
        if line.indent > stack[-1]:
            if line.indent != stack[-1] + INDENT_WIDTH:
                raise HurosSyntaxError("H0003", f"a block must be indented exactly {INDENT_WIDTH} spaces more than its header", line.number, line.indent + 1)
            stack.append(line.indent)
            stream.append(Token("indent", None, line.number, 1))
        while line.indent < stack[-1]:
            stack.pop()
            stream.append(Token("dedent", None, line.number, 1))
        if line.indent != stack[-1]:
            raise HurosSyntaxError("H0005", "this line does not match the indentation of any enclosing block", line.number, line.indent + 1)
        stream.extend(line.tokens)
        stream.append(Token("newline", None, line.number, 0))
    last_line = logical[-1].number if logical else 1
    while len(stack) > 1:
        stack.pop()
        stream.append(Token("dedent", None, last_line, 1))
    stream.append(Token("eof", None, last_line + 1, 1))
    return stream


class Parser:
    """Recursive-descent parser; each method corresponds to one production in Appendix A."""

    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0
        self.module_references: list[tuple[str, str, int]] = []
        self.imports: dict[str, str] = {}
        self.imported_names: list[tuple[str, str, int]] = []
        self.member_calls: list[tuple[str, int]] = []
        self.declared_functions: set[str] = set()
        self.local_names: set[str] = set()
        self.declared_variants: set[str] = set()

    # Token helpers

    @property
    def current(self) -> Token:
        return self.tokens[self.pos]

    def ahead(self, distance: int = 1) -> Token:
        index = min(self.pos + distance, len(self.tokens) - 1)
        return self.tokens[index]

    def advance(self) -> Token:
        token = self.tokens[self.pos]
        self.pos += 1
        return token

    def error(self, message: str, token: Token | None = None, code: str = "H0101") -> HurosSyntaxError:
        token = token or self.current
        return HurosSyntaxError(code, f"{message} (found {describe(token)})", token.line, token.column)

    def expect_keyword(self, word: str) -> Token:
        if not self.current.is_keyword(word):
            raise self.error(f"expected '{word}'")
        return self.advance()

    def expect_op(self, symbol: str) -> Token:
        if not self.current.is_op(symbol):
            raise self.error(f"expected '{symbol}'")
        return self.advance()

    def expect_kind(self, kind: str, what: str) -> Token:
        if self.current.kind != kind:
            raise self.error(f"expected {what}")
        return self.advance()

    def expect_name(self) -> Token:
        return self.expect_kind("name", "an identifier")

    def expect_newline(self) -> None:
        self.expect_kind("newline", "the end of the line")

    def accept_keyword(self, *words: str) -> Token | None:
        if self.current.is_keyword(*words):
            return self.advance()
        return None

    def accept_op(self, *symbols: str) -> Token | None:
        if self.current.is_op(*symbols):
            return self.advance()
        return None

    # Modules

    def parse_module(self) -> None:
        while self.current.is_keyword("pragma") and self.is_module_pragma():
            self.parse_pragma_line(module_scope=True)
        while self.starts_import(self.pos) or self.is_conditional_import():
            if self.current.is_keyword("pragma"):
                self.parse_pragma_line()
            self.parse_import_line()
        while self.current.kind != "eof":
            self.parse_declaration_item(top_level=True)

    def is_module_pragma(self) -> bool:
        return self.ahead().kind == "name" and self.ahead().value in MODULE_PRAGMAS

    def starts_import(self, index: int) -> bool:
        token = self.tokens[min(index, len(self.tokens) - 1)]
        following = self.tokens[min(index + 1, len(self.tokens) - 1)]
        return token.is_keyword("import") or token.is_keyword("from") or (
            token.is_keyword("export") and following.is_keyword("from")
        )

    def is_conditional_import(self) -> bool:
        """A `pragma when` line belongs to the import line that follows it, if one does."""
        if not (self.current.is_keyword("pragma") and self.ahead().kind == "name" and self.ahead().value == "when"):
            return False
        index = self.pos
        while index < len(self.tokens) - 1 and self.tokens[index].kind != "newline":
            index += 1
        return self.starts_import(index + 1)

    def parse_pragma_line(self, module_scope: bool = False) -> None:
        self.expect_keyword("pragma")
        name = self.expect_name()
        if name.value in MODULE_PRAGMAS and not module_scope:
            raise self.error("a module pragma must appear before every import and declaration", name)
        if name.value == "when":
            self.parse_expression()
        else:
            while self.current.kind in ("name", "type", "int", "string", "float") or (
                self.current.kind == "keyword" and self.current.value in PRAGMA_ARGUMENT_WORDS
            ):
                if self.current.kind == "string":
                    self.check_plain_string(self.current)
                self.advance()
        self.expect_newline()

    def parse_import_line(self) -> None:
        if self.accept_keyword("import"):
            path = self.parse_module_path()
            alias = path.split(".")[-1]
            if self.accept_keyword("as"):
                alias = self.expect_name().value
            self.imports[alias] = path
            self.expect_newline()
            return
        self.accept_keyword("export")
        self.expect_keyword("from")
        path = self.parse_module_path()
        self.expect_keyword("import")
        while True:
            item = self.expect_name()
            self.imported_names.append((path, item.value, item.line))
            if self.accept_keyword("as"):
                self.expect_name()
            if not self.accept_op(","):
                break
        self.expect_newline()

    def parse_module_path(self) -> str:
        parts = [self.expect_name().value]
        while self.accept_op("."):
            parts.append(self.expect_name().value)
        return ".".join(parts)

    def parse_declaration_item(self, top_level: bool) -> None:
        while self.current.kind == "doc" or self.current.is_keyword("pragma"):
            if self.current.kind == "doc":
                self.advance()
                self.expect_newline()
            else:
                self.parse_pragma_line()
        if top_level:
            self.accept_keyword("export")
        unchecked = self.accept_keyword("unchecked")
        token = self.current
        if unchecked and not token.is_keyword("function"):
            raise self.error("'unchecked' as a modifier applies only to functions")
        if token.is_keyword("function"):
            self.parse_function_declaration()
        elif not top_level:
            raise self.error("expected a declaration")
        elif token.is_keyword("structure"):
            self.parse_structure_declaration()
        elif token.is_keyword("enumeration"):
            self.parse_enumeration_declaration()
        elif token.is_keyword("interface"):
            self.parse_interface_declaration()
        elif token.is_keyword("type"):
            self.parse_type_declaration()
        elif token.is_keyword("constant", "variable"):
            self.parse_binding_declaration()
            self.expect_newline()
        elif token.is_keyword("foreign"):
            self.parse_foreign_declaration()
        else:
            raise self.error("expected a declaration")

    def parse_function_declaration(self) -> None:
        self.parse_function_header()
        self.expect_newline()
        if self.current.kind == "indent":
            self.parse_block()

    def parse_function_header(self) -> None:
        self.expect_keyword("function")
        if not (self.current.kind == "name" and self.ahead().is_op("(")):
            self.parse_type()
        self.declared_functions.add(self.expect_name().value)
        self.expect_op("(")
        if not self.current.is_op(")"):
            self.parse_parameter(allow_untyped=False)
            while self.accept_op(","):
                self.parse_parameter(allow_untyped=False)
        self.expect_op(")")
        self.parse_function_clauses()

    def parse_function_clauses(self) -> None:
        if self.accept_keyword("take"):
            self.parse_name_list()
        if self.accept_keyword("from"):
            self.parse_source_path()
            while self.accept_op(","):
                self.parse_source_path()
        if self.accept_keyword("fails"):
            self.parse_type()
        if self.accept_keyword("where"):
            self.parse_constraint()
            while self.accept_op(","):
                self.parse_constraint()

    def parse_source_path(self) -> None:
        self.expect_name()
        while self.accept_op("."):
            self.expect_name()

    def parse_name_list(self) -> None:
        self.expect_name()
        while self.accept_op(","):
            self.expect_name()

    def parse_constraint(self) -> None:
        self.expect_name()
        self.expect_keyword("is")
        self.parse_bound()
        while self.accept_keyword("and"):
            self.parse_bound()

    def parse_bound(self) -> None:
        if self.accept_keyword("type"):
            return
        if self.accept_keyword("take") and not self.current.is_keyword("function"):
            raise self.error("'take' in a bound must be followed by a function type")
        self.parse_type()

    def parse_parameter(self, allow_untyped: bool) -> None:
        if self.current.is_keyword("take"):
            self.advance()
            self.parse_type()
            self.local_names.add(self.expect_name().value)
        elif allow_untyped and self.current.kind == "name" and self.ahead().is_op(",", ")"):
            self.local_names.add(self.advance().value)
            return
        else:
            self.parse_type()
            self.local_names.add(self.expect_name().value)
        if self.accept_op("="):
            self.parse_expression()

    def parse_structure_declaration(self) -> None:
        self.expect_keyword("structure")
        self.expect_name()
        self.parse_generic_parameters_and_where()
        self.expect_newline()
        self.expect_kind("indent", "an indented member list")
        while self.current.kind != "dedent":
            while self.current.kind == "doc" or self.current.is_keyword("pragma"):
                if self.current.kind == "doc":
                    self.advance()
                    self.expect_newline()
                else:
                    self.parse_pragma_line()
            if self.accept_keyword("pass"):
                self.expect_newline()
                continue
            self.accept_keyword("export")
            self.parse_type()
            self.expect_name()
            if self.accept_op("="):
                self.parse_expression()
            self.expect_newline()
        self.advance()

    def parse_generic_parameters_and_where(self) -> None:
        if self.accept_keyword("of"):
            if self.accept_op("("):
                self.parse_generic_parameter()
                while self.accept_op(","):
                    self.parse_generic_parameter()
                self.expect_op(")")
            else:
                self.expect_name()
        if self.accept_keyword("where"):
            self.parse_constraint()
            while self.accept_op(","):
                self.parse_constraint()

    def parse_generic_parameter(self) -> None:
        if self.current.kind == "name" and self.ahead().is_op(",", ")"):
            self.advance()
            return
        if self.current.kind == "name" and self.ahead().is_op("="):
            self.advance()
            self.advance()
            self.parse_type()
            return
        self.parse_type()
        self.expect_name()
        if self.accept_op("="):
            self.parse_expression()

    def parse_enumeration_declaration(self) -> None:
        self.expect_keyword("enumeration")
        self.expect_name()
        self.parse_generic_parameters_and_where()
        self.expect_newline()
        self.expect_kind("indent", "an indented variant list")
        while self.current.kind != "dedent":
            while self.current.kind == "doc" or self.current.is_keyword("pragma"):
                if self.current.kind == "doc":
                    self.advance()
                    self.expect_newline()
                else:
                    self.parse_pragma_line()
            self.declared_variants.add(self.expect_name().value)
            if self.accept_op("("):
                self.parse_variant_field()
                while self.accept_op(","):
                    self.parse_variant_field()
                self.expect_op(")")
            if self.accept_op("="):
                self.parse_expression()
            self.expect_newline()
        self.advance()

    def parse_variant_field(self) -> None:
        self.parse_type()
        if self.current.kind == "name":
            self.advance()

    def parse_interface_declaration(self) -> None:
        self.expect_keyword("interface")
        self.expect_name()
        if not self.current.is_keyword("of"):
            raise self.error("an interface must name its conforming type with 'of'")
        self.parse_generic_parameters_and_where()
        self.expect_newline()
        self.expect_kind("indent", "an indented member list")
        while self.current.kind != "dedent":
            while self.current.kind == "doc" or self.current.is_keyword("pragma"):
                if self.current.kind == "doc":
                    self.advance()
                    self.expect_newline()
                else:
                    self.parse_pragma_line()
            if self.accept_keyword("type"):
                self.expect_name()
                self.expect_newline()
                continue
            if self.accept_keyword("pass"):
                self.expect_newline()
                continue
            self.accept_keyword("unchecked")
            self.parse_function_header()
            self.expect_newline()
            if self.current.kind == "indent":
                self.parse_block()
        self.advance()

    def parse_type_declaration(self) -> None:
        self.expect_keyword("type")
        self.expect_name()
        self.parse_generic_parameters_and_where()
        self.expect_op("=")
        self.parse_type()
        self.expect_newline()

    def parse_binding_declaration(self) -> None:
        self.advance()
        self.parse_binding_target()
        if self.accept_op("="):
            self.parse_expression()

    def parse_binding_target(self) -> None:
        if self.accept_op("("):
            self.local_names.add(self.expect_name().value)
            while self.accept_op(","):
                self.local_names.add(self.expect_name().value)
            self.expect_op(")")
            return
        if self.current.kind == "name" and (self.ahead().is_op("=") or self.ahead().kind == "newline"):
            self.local_names.add(self.advance().value)
            return
        self.parse_type()
        self.local_names.add(self.expect_name().value)

    def parse_foreign_declaration(self) -> None:
        self.expect_keyword("foreign")
        if self.current.is_keyword("function"):
            self.parse_function_header()
        elif self.accept_keyword("variable", "constant"):
            self.parse_type()
            self.expect_name()
        else:
            raise self.error("expected 'function', 'variable' or 'constant' after 'foreign'")
        self.expect_newline()

    # Types

    def parse_type(self) -> None:
        self.accept_keyword("read", "edit")
        self.parse_plain_type()

    def parse_plain_type(self) -> None:
        if self.current.is_keyword("function"):
            self.parse_function_type()
            return
        if self.current.kind == "type":
            self.advance()
        elif self.current.kind == "name":
            first = self.advance()
            if self.current.is_op(".") and self.ahead().kind == "name":
                self.module_references.append((first.value, self.ahead().value, first.line))
            while self.current.is_op(".") and self.ahead().kind == "name":
                self.advance()
                self.advance()
        else:
            raise self.error("expected a type")
        if self.accept_keyword("of"):
            self.parse_type_arguments()

    def parse_type_arguments(self) -> None:
        if self.accept_op("("):
            self.parse_type_argument()
            while self.accept_op(","):
                self.parse_type_argument()
            self.expect_op(")")
            return
        if self.current.is_keyword("function"):
            raise self.error("a function type used as a single type argument must be parenthesized")
        self.parse_type()

    def parse_type_argument(self) -> None:
        saved = self.pos
        try:
            self.parse_type()
            if self.current.is_op(",", ")"):
                return
        except HurosSyntaxError:
            pass
        self.pos = saved
        self.parse_expression()

    def parse_function_type(self) -> None:
        self.expect_keyword("function")
        if not self.current.is_op("("):
            self.parse_plain_type()
        self.expect_op("(")
        if not self.current.is_op(")"):
            self.parse_function_type_parameter()
            while self.accept_op(","):
                self.parse_function_type_parameter()
        self.expect_op(")")
        if self.accept_keyword("fails"):
            self.parse_type()

    def parse_function_type_parameter(self) -> None:
        self.accept_keyword("take")
        self.parse_type()

    # Statements

    def parse_block(self) -> None:
        self.expect_kind("indent", "an indented block")
        if self.current.kind == "dedent":
            raise self.error("a block must contain at least one statement; write 'pass' for an empty block")
        while self.current.kind != "dedent":
            self.parse_statement()
        self.advance()

    def parse_statement(self) -> None:
        token = self.current
        if token.kind == "doc":
            self.advance()
            self.expect_newline()
            if not self.current.is_keyword("function", "pragma"):
                raise self.error("documentation inside a block must precede a nested function")
            return
        if token.is_keyword("pragma"):
            self.parse_pragma_line()
            return
        if token.is_keyword("if"):
            self.parse_if_statement()
        elif token.is_keyword("while"):
            self.parse_while_statement()
        elif token.is_keyword("for"):
            self.parse_for_statement()
        elif token.is_keyword("repeat"):
            self.parse_repeat_statement()
        elif token.is_keyword("match"):
            self.parse_match_statement()
        elif token.is_keyword("unchecked"):
            self.parse_unchecked_statement()
        elif token.is_keyword("defer") and self.ahead().kind == "newline":
            self.advance()
            self.expect_newline()
            self.parse_block()
        elif token.is_keyword("function"):
            self.parse_function_declaration()
        elif token.is_keyword("elseif", "else", "case", "until"):
            raise self.error(f"'{token.value}' without a matching statement")
        else:
            self.parse_simple_statement()
            self.expect_newline()

    def parse_simple_statement(self) -> None:
        token = self.current
        if token.is_keyword("constant", "variable"):
            self.parse_binding_declaration()
            return
        if self.accept_keyword("return"):
            if self.current.kind != "newline":
                self.parse_expression()
            return
        if self.accept_keyword("break", "continue"):
            if self.current.kind == "name":
                self.advance()
            return
        if self.accept_keyword("fail"):
            self.parse_expression()
            return
        if self.accept_keyword("pass"):
            return
        if self.accept_keyword("defer"):
            self.parse_expression()
            if self.current.kind == "op" and self.current.value in ASSIGNMENT_OPERATORS:
                self.advance()
                self.parse_expression()
            return
        self.parse_expression()
        if self.current.kind == "op" and self.current.value in ASSIGNMENT_OPERATORS:
            self.advance()
            self.parse_expression()

    def parse_condition(self) -> None:
        if self.current.is_keyword("constant", "variable"):
            self.advance()
            self.parse_binding_target()
            self.expect_op("=")
            self.parse_expression()
            return
        self.parse_expression()

    def parse_if_statement(self) -> None:
        self.expect_keyword("if")
        self.parse_condition()
        self.expect_newline()
        self.parse_block()
        while self.accept_keyword("elseif"):
            self.parse_condition()
            self.expect_newline()
            self.parse_block()
        if self.current.is_keyword("else") and self.ahead().kind == "newline":
            self.advance()
            self.expect_newline()
            self.parse_block()

    def parse_label(self) -> None:
        if self.accept_keyword("as"):
            self.expect_name()

    def parse_while_statement(self) -> None:
        self.expect_keyword("while")
        self.parse_condition()
        self.parse_label()
        self.expect_newline()
        self.parse_block()

    def parse_for_statement(self) -> None:
        self.expect_keyword("for")
        self.accept_keyword("edit")
        if self.accept_op("("):
            self.local_names.add(self.expect_name().value)
            while self.accept_op(","):
                self.local_names.add(self.expect_name().value)
            self.expect_op(")")
        else:
            self.local_names.add(self.expect_name().value)
        self.expect_keyword("in")
        self.parse_expression()
        self.parse_label()
        self.expect_newline()
        self.parse_block()

    def parse_repeat_statement(self) -> None:
        self.expect_keyword("repeat")
        self.parse_label()
        self.expect_newline()
        self.parse_block()
        self.expect_keyword("until")
        self.parse_expression()
        self.expect_newline()

    def parse_match_statement(self) -> None:
        self.expect_keyword("match")
        self.parse_expression()
        self.expect_newline()
        self.expect_kind("indent", "an indented list of cases")
        if not self.current.is_keyword("case"):
            raise self.error("a match statement needs at least one case")
        while self.accept_keyword("case"):
            self.parse_pattern(top_level=True)
            while self.accept_keyword("or"):
                self.parse_pattern(top_level=True)
            if self.accept_keyword("if"):
                self.parse_expression()
            self.expect_newline()
            self.parse_block()
        if self.accept_keyword("else"):
            self.expect_newline()
            self.parse_block()
        if self.current.kind != "dedent":
            raise self.error("expected 'case', 'else' or the end of the match")
        self.advance()

    def parse_pattern(self, top_level: bool) -> None:
        token = self.current
        if token.is_keyword("none", "true", "false"):
            self.advance()
            return
        if token.kind == "string":
            self.check_plain_string(token)
            self.advance()
            if self.accept_keyword("to", "until"):
                self.check_plain_string(self.expect_kind("string", "a string literal"))
            return
        if token.is_op("-") or token.kind == "int":
            self.parse_numeric_pattern_literal()
            if self.accept_keyword("to", "until"):
                self.parse_numeric_pattern_literal()
            return
        if token.is_op("("):
            self.advance()
            self.parse_pattern(top_level=False)
            count = 1
            while self.accept_op(","):
                self.parse_pattern(top_level=False)
                count += 1
            self.expect_op(")")
            if count < 2:
                raise self.error("a tuple pattern needs at least two elements", token)
            return
        if token.kind == "name":
            self.advance()
            while self.current.is_op(".") and self.ahead().kind == "name":
                self.advance()
                self.advance()
            if self.accept_op("("):
                self.parse_pattern(top_level=False)
                while self.accept_op(","):
                    self.parse_pattern(top_level=False)
                self.expect_op(")")
            return
        raise self.error("expected a pattern")

    def parse_numeric_pattern_literal(self) -> None:
        self.accept_op("-")
        if self.current.kind != "int":
            raise self.error("expected an integer literal")
        self.advance()

    def parse_unchecked_statement(self) -> None:
        self.expect_keyword("unchecked")
        reason = self.expect_kind("string", "a string literal stating why the block is sound")
        self.check_plain_string(reason)
        self.expect_newline()
        self.parse_block()

    def check_plain_string(self, token: Token) -> None:
        if len(token.value) != 1:
            raise self.error("this string literal cannot contain interpolation", token)

    # Expressions

    def parse_expression(self) -> None:
        self.parse_logical()
        if self.accept_keyword("else"):
            if self.accept_keyword("return"):
                if self.current.kind not in ("newline",) and not self.current.is_op(")", ",", "]"):
                    self.parse_expression()
            elif self.accept_keyword("break", "continue"):
                if self.current.kind == "name":
                    self.advance()
            elif self.accept_keyword("fail"):
                self.parse_expression()
            else:
                self.parse_expression()

    def parse_logical(self) -> None:
        self.parse_negation()
        if self.current.is_keyword("and", "or"):
            operator = self.current.value
            while self.current.is_keyword(operator):
                self.advance()
                self.parse_negation()
            if self.current.is_keyword("and", "or"):
                raise self.error("'and' and 'or' cannot be mixed without parentheses", code="H0102")

    def parse_negation(self) -> None:
        if self.accept_keyword("not"):
            self.parse_negation()
            return
        self.parse_comparison()

    def parse_comparison(self) -> None:
        self.parse_range()
        if self.current.kind == "op" and self.current.value in COMPARISON_OPERATORS:
            self.advance()
            self.parse_range()
            if self.current.kind == "op" and self.current.value in COMPARISON_OPERATORS:
                raise self.error("comparisons cannot be chained; combine them with 'and'", code="H0103")
        elif self.accept_keyword("is"):
            if self.accept_keyword("none"):
                return
            self.expect_name()
            while self.current.is_op(".") and self.ahead().kind == "name":
                self.advance()
                self.advance()

    def parse_range(self) -> None:
        self.parse_operation()
        if self.accept_keyword("to", "until"):
            self.parse_operation()

    def parse_operation(self) -> None:
        first = self.parse_unary()
        token = self.current
        if token.kind == "op" and token.value in BITWISE_CHAIN_OPERATORS | SHIFT_OPERATORS:
            family = "bitwise" if token.value in BITWISE_CHAIN_OPERATORS else "shift"
            operands = [first]
            if family == "bitwise":
                while self.current.is_op(token.value):
                    self.advance()
                    operands.append(self.parse_unary())
            else:
                self.advance()
                operands.append(self.parse_unary())
            if any("arithmetic" in operand for operand in operands):
                raise self.error("a negation cannot be an operand of a bitwise operator without parentheses", token, code="H0104")
            self.reject_mixing(family)
            return
        operands = [first]
        arithmetic = False
        while self.current.kind == "op" and self.current.value in MULTIPLICATIVE_OPERATORS:
            self.advance()
            operands.append(self.parse_unary())
            arithmetic = True
        while self.current.kind == "op" and self.current.value in ADDITIVE_OPERATORS:
            self.advance()
            operands.extend(self.parse_term())
            arithmetic = True
        if arithmetic and any("bitwise" in operand for operand in operands):
            raise self.error("a complement cannot be an operand of an arithmetic operator without parentheses", token, code="H0104")
        if self.current.kind == "op" and self.current.value in BITWISE_CHAIN_OPERATORS | SHIFT_OPERATORS:
            raise self.error("arithmetic and bitwise operators cannot be mixed without parentheses", code="H0104")

    def reject_mixing(self, family: str) -> None:
        mixing = BITWISE_CHAIN_OPERATORS | SHIFT_OPERATORS | ADDITIVE_OPERATORS | MULTIPLICATIVE_OPERATORS
        if self.current.kind == "op" and self.current.value in mixing:
            raise self.error(f"a {family} operation cannot be combined with other operators without parentheses", code="H0104")

    def parse_term(self) -> list[set[str]]:
        operands = [self.parse_unary()]
        while self.current.kind == "op" and self.current.value in MULTIPLICATIVE_OPERATORS:
            self.advance()
            operands.append(self.parse_unary())
        return operands

    def parse_unary(self) -> set[str]:
        """
            Parses prefix operators and returns the operator families they belong to:
            a complement is bitwise, and a minus sign is arithmetic unless it directly
            precedes a numeric literal, where it forms a negative literal.
        """
        families: set[str] = set()
        start = self.current
        while self.current.is_op("-", "~"):
            if self.current.is_op("~"):
                families.add("bitwise")
            elif self.ahead().kind not in ("int", "float"):
                families.add("arithmetic")
            self.advance()
        if len(families) > 1:
            raise self.error("a negation and a complement cannot be combined without parentheses", start, code="H0104")
        self.parse_prefix()
        return families

    def parse_prefix(self) -> None:
        if self.accept_keyword("try", "must"):
            self.parse_prefix()
            return
        if self.accept_keyword("move", "read", "edit"):
            self.parse_postfix()
            return
        self.parse_postfix()

    def parse_postfix(self) -> None:
        base = self.current
        self.parse_primary()
        chain = [base.value] if base.kind == "name" else []
        while True:
            if self.accept_op("("):
                if not self.current.is_op(")"):
                    self.parse_argument()
                    while self.accept_op(","):
                        self.parse_argument()
                self.expect_op(")")
                chain = []
            elif self.accept_op("["):
                self.parse_expression()
                self.expect_op("]")
                chain = []
            elif self.accept_op("."):
                member = self.current
                if member.kind in ("name", "int"):
                    self.advance()
                    if member.kind == "name" and (self.current.is_op("(") or self.current.is_keyword("of")):
                        self.member_calls.append((member.value, member.line))
                    if chain and member.kind == "name":
                        chain.append(member.value)
                        if len(chain) == 2:
                            self.module_references.append((chain[0], chain[1], member.line))
                else:
                    raise self.error("expected a member name after '.'")
            elif self.current.is_keyword("of"):
                self.advance()
                self.parse_type_arguments()
                chain = []
            else:
                return

    def parse_argument(self) -> None:
        if self.current.kind == "name" and self.ahead().is_op("="):
            self.advance()
            self.advance()
        self.parse_expression()

    def parse_primary(self) -> None:
        token = self.current
        if token.kind in ("int", "float", "name", "type"):
            self.advance()
            return
        if token.kind == "string":
            self.advance()
            for part in token.value:
                if part.text is None:
                    self.parse_hole(part)
            return
        if token.is_keyword("true", "false", "none"):
            self.advance()
            return
        if token.is_op("("):
            self.advance()
            self.parse_expression()
            while self.accept_op(","):
                self.parse_expression()
            self.expect_op(")")
            return
        if token.is_op("["):
            self.advance()
            if not self.current.is_op("]"):
                self.parse_expression()
                while self.accept_op(","):
                    self.parse_expression()
            self.expect_op("]")
            return
        if token.is_keyword("function"):
            self.parse_anonymous_function()
            return
        raise self.error("expected an expression")

    def parse_anonymous_function(self) -> None:
        self.expect_keyword("function")
        if not self.current.is_op("("):
            self.parse_plain_type()
        self.expect_op("(")
        if not self.current.is_op(")"):
            self.parse_parameter(allow_untyped=True)
            while self.accept_op(","):
                self.parse_parameter(allow_untyped=True)
        self.expect_op(")")
        self.parse_expression()

    def parse_hole(self, part: StringPart) -> None:
        nested = Parser(part.tokens + [Token("eof", None, part.tokens[-1].line, 0)])
        nested.parse_expression()
        if nested.current.kind != "eof":
            raise nested.error("unexpected tokens in interpolation hole")
        self.module_references.extend(nested.module_references)
        self.member_calls.extend(nested.member_calls)
        validate_format_spec(part.spec)


MODULE_PRAGMAS = frozenset({"module"})
PRAGMA_ARGUMENT_WORDS = frozenset({"none", "true", "false", "type", "must"})
FORMAT_WORDS_PLAIN = frozenset(
    "decimal hex upperhex octal binary scientific left right center zeropad sign debug quoted".split()
)
FORMAT_WORDS_WITH_COUNT = frozenset("width fixed precision".split())


def validate_format_spec(spec: list[Token]) -> None:
    index = 0
    while index < len(spec):
        token = spec[index]
        if token.kind != "name":
            raise HurosSyntaxError("H0019", f"unexpected {describe(token)} in format specification", token.line, token.column)
        if token.value in FORMAT_WORDS_WITH_COUNT:
            if index + 1 >= len(spec) or spec[index + 1].kind != "int":
                raise HurosSyntaxError("H0019", f"format word '{token.value}' needs a count", token.line, token.column)
            index += 2
            continue
        if token.value not in FORMAT_WORDS_PLAIN:
            raise HurosSyntaxError("H0019", f"unknown format word '{token.value}'", token.line, token.column)
        index += 1


def describe(token: Token) -> str:
    if token.kind in ("newline", "indent", "dedent", "eof"):
        return {"newline": "end of line", "indent": "indented block", "dedent": "end of block", "eof": "end of file"}[token.kind]
    if token.kind == "string":
        return "string literal"
    return f"'{token.spelling or token.value}'"


def parse_source(source: str) -> Parser:
    parser = Parser(tokenize(source))
    parser.parse_module()
    return parser


def parse_statements(source: str) -> Parser:
    """Parses a fragment of statements as the body of an implicit function."""
    body = "\n".join(("    " + line) if line.strip() else line for line in source.split("\n"))
    return parse_source("function fragment()\n" + body + "\n")
