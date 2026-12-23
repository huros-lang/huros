/*!
    The lexer and the layout rules of Chapter 2 and Appendix A.1.

    The procedure follows the layout paragraph of Appendix A.1. The physical lines are read
    once, from the top. A comment (Section 2.3) or a documentation line or block (Section
    2.4) claims the rest of its line or its indented body, inside which neither word begins
    anything. Continuation lines are joined (Section 2.2.1), and the layout rules of Section
    2.2 then produce NEWLINE at the end of each logical line, INDENT where a logical line is
    indented four spaces more than the previous one, and DEDENT for each block that ends.
    Aliases are replaced by their canonical words (Section 2.8).
*/

use crate::NESTING_LIMIT;
use crate::brackets::OpenBrackets;
use crate::token::{Keyword, StringPart, Symbol, Token, TokenKind, classify_word};
use base::diagnostic::{Diagnostic, Failure, Limitation};
use base::source::{SourceFile, Span};
use std::ops::RangeInclusive;

/// Each block is indented exactly this many spaces more than its header (Section 2.2).
pub const INDENT_WIDTH: usize = 4;

const PHASE: &str = "lexer";

/// A `\x` escape is followed by two hexadecimal digits, from 00 to 7F (Section 2.9.4).
const HEX_ESCAPE_OPENING: &str = "\\x";
const HEX_ESCAPE_DIGITS: usize = 2;
const LARGEST_HEX_ESCAPE: u32 = 0x7F;

/// A `\u{...}` escape holds one to six hexadecimal digits (Section 2.9.4).
const UNICODE_ESCAPE_OPENING: &str = "\\u{";
const UNICODE_ESCAPE_CLOSING: &str = "}";
const UNICODE_ESCAPE_DIGITS: RangeInclusive<usize> = 1..=6;

const HEXADECIMAL_RADIX: u32 = 16;

/// A lexical error: a diagnostic of Section 8.13 at a span.
fn reject(code: &'static str, span: Span, message: impl Into<String>) -> Failure {
    Diagnostic::error(code, span, message).into()
}

/**
    A control character is a Unicode scalar value of the general category Cc: U+0000 to U+001F
    and U+007F to U+009F (erratum E18).
*/
fn is_control_character(character: char) -> bool {
    character.is_control()
}

/// Produces the token stream of a file, ending with `EndOfFile`.
pub fn tokenize(file: &SourceFile) -> Result<Vec<Token>, Failure> {
    let lines = physical_lines(file.text())?;
    let logical = logical_lines(file.text(), &lines)?;
    layout(logical, file.text().len())
}

/// A physical line: the byte range of its text, without the line end.
#[derive(Clone, Copy, Debug)]
struct PhysicalLine {
    start: usize,
    end: usize,
}

fn physical_lines(text: &str) -> Result<Vec<PhysicalLine>, Failure> {
    let bytes = text.as_bytes();
    let mut lines = Vec::new();
    let mut start = 0;
    for (offset, &byte) in bytes.iter().enumerate() {
        if byte == b'\r' && bytes.get(offset + 1) != Some(&b'\n') {
            return Err(reject(
                "H0001",
                Span::new(offset, offset + 1),
                "a carriage return must be followed by a line feed",
            ));
        }
        if byte == b'\n' {
            let end = if offset > start && bytes[offset - 1] == b'\r' { offset - 1 } else { offset };
            lines.push(PhysicalLine { start, end });
            start = offset + 1;
        }
    }
    lines.push(PhysicalLine { start, end: text.len() });
    Ok(lines)
}

/// A logical line: its indentation and its tokens, without NEWLINE.
#[derive(Debug)]
struct LogicalLine {
    indent: usize,
    start: usize,
    tokens: Vec<Token>,
}

/// A physical line that contains only spaces is blank (Section 2.2).
fn is_blank(line: &str) -> bool {
    line.bytes().all(|byte| byte == b' ')
}

/// The number of spaces that begin a physical line: its indentation (Section 2.2).
fn leading_spaces(line: &str) -> usize {
    line.len() - line.trim_start_matches(' ').len()
}

/// The indentation of a non-blank physical line; a tab before its first token is H0002.
fn indentation(line: &str, start: usize) -> Result<usize, Failure> {
    let indent = leading_spaces(line);
    if line[indent..].starts_with('\t') {
        return Err(reject("H0002", Span::new(start + indent, start + indent + 1), "indentation must use spaces only"));
    }
    Ok(indent)
}

/// What a physical line holds besides its tokens.
enum LineEnd {
    Nothing,
    /// The word `comment`, and whether text follows it on the line.
    Comment {
        word: Span,
        has_text: bool,
    },
    /// The word `documentation`, and whether text follows it on the line.
    Documentation {
        word: Span,
        has_text: bool,
    },
}

fn logical_lines(text: &str, lines: &[PhysicalLine]) -> Result<Vec<LogicalLine>, Failure> {
    let mut joiner = Joiner {
        text,
        lines,
        next: 0,
        logical: Vec::new(),
        pending: None,
        open_brackets: OpenBrackets::default(),
        continued_by_bracket: false,
    };
    while joiner.next < lines.len() {
        joiner.physical_line()?;
    }
    joiner.finish()
}

/**
    Joins physical lines into logical lines (Section 2.2.1), setting aside comments and
    documentation as it reads them (Sections 2.3 and 2.4).
*/
struct Joiner<'a> {
    text: &'a str,
    lines: &'a [PhysicalLine],
    /// The index of the next physical line to read.
    next: usize,
    logical: Vec<LogicalLine>,
    /// A logical line that continues on the next physical line.
    pending: Option<LogicalLine>,
    open_brackets: OpenBrackets,
    continued_by_bracket: bool,
}

impl Joiner<'_> {
    fn physical_line(&mut self) -> Result<(), Failure> {
        let line = self.lines[self.next];
        self.next += 1;
        let content = &self.text[line.start..line.end];
        if is_blank(content) {
            return Ok(());
        }
        let indent = indentation(content, line.start)?;
        let start = line.start + indent;
        let previous = self.pending.as_ref().and_then(|line| line.tokens.last()).cloned();
        let (tokens, end) = LineScanner::new(self.text, start, line.end).scan_line(previous.as_ref())?;
        match end {
            LineEnd::Comment { word, has_text } => {
                if self.comment(word, has_text, tokens.is_empty(), indent)? {
                    return Ok(());
                }
            }
            LineEnd::Documentation { word, has_text } => {
                return self.documentation(word, has_text, tokens.is_empty(), indent, start);
            }
            LineEnd::Nothing => {}
        }
        self.join(tokens, indent, start)
    }

    /**
        Handles a comment that ends a physical line, and returns whether the line holds
        nothing else (Section 2.3, rules 2 to 6). Only inside brackets is the multi-line
        form refused (rule 6); after a continuation operator it is removed like any other
        comment, and the logical line continues after its body.
    */
    fn comment(&mut self, word: Span, has_text: bool, alone: bool, indent: usize) -> Result<bool, Failure> {
        if !has_text && !alone {
            return Err(reject("H0004", word, "a trailing comment must contain text"));
        }
        if !alone {
            return Ok(false);
        }
        if !has_text {
            if self.open_brackets.innermost().is_some() {
                return Err(reject("H0004", word, "a multi-line comment cannot start inside brackets"));
            }
            let (next, body_lines) = indented_body(self.text, self.lines, self.next, indent);
            if body_lines == 0 {
                return Err(reject("H0004", word, "a comment must contain text"));
            }
            self.next = next;
        }
        Ok(true)
    }

    /**
        A documentation line or block becomes one logical line of one token (Section 2.4). It
        is a single-line form when text follows the word on its line, and otherwise a block,
        whose indented body must not be empty.
    */
    fn documentation(
        &mut self,
        word: Span,
        has_text: bool,
        alone: bool,
        indent: usize,
        start: usize,
    ) -> Result<(), Failure> {
        if !alone {
            return Err(reject("H0020", word, "documentation must begin its own line"));
        }
        if self.pending.is_some() {
            return Err(reject("H0020", word, "documentation cannot appear inside brackets or a continued line"));
        }
        if !has_text {
            let (next, body_lines) = indented_body(self.text, self.lines, self.next, indent);
            if body_lines == 0 {
                return Err(reject("H0004", word, "a documentation block must contain text"));
            }
            self.next = next;
        }
        self.logical.push(LogicalLine { indent, start, tokens: vec![Token::new(TokenKind::Documentation, word)] });
        Ok(())
    }

    /**
        Adds the tokens of a physical line to the current logical line, which continues
        inside brackets and after an operator (Section 2.2.1).
    */
    fn join(&mut self, tokens: Vec<Token>, indent: usize, start: usize) -> Result<(), Failure> {
        /*
            The physical line continues the logical line when its own last token is a
            continuing operator and the physical line has at least one token before it.
        */
        let continued_by_operator = tokens.len() > 1
            && tokens.last().is_some_and(|last| match &last.kind {
                TokenKind::Symbol(symbol) => symbol.continues_line(),
                TokenKind::Keyword(keyword) => keyword.continues_line(),
                _ => false,
            });
        for token in &tokens {
            self.open_brackets.follow(token)?;
        }
        let current = match self.pending.take() {
            None => LogicalLine { indent, start, tokens },
            Some(mut open) => {
                if !self.continued_by_bracket && indent <= open.indent {
                    return Err(reject(
                        "H0022",
                        Span::new(start, start + 1),
                        "a continuation line must be indented more than the line it continues",
                    ));
                }
                open.tokens.extend(tokens);
                open
            }
        };
        self.continued_by_bracket = self.open_brackets.innermost().is_some();
        if self.continued_by_bracket || continued_by_operator {
            self.pending = Some(current);
        } else {
            self.logical.push(current);
        }
        Ok(())
    }

    fn finish(self) -> Result<Vec<LogicalLine>, Failure> {
        if let Some(open) = self.pending {
            return Err(reject(
                "H0023",
                Span::new(open.start, open.start + 1),
                "the file ends inside brackets or after a continuation operator",
            ));
        }
        Ok(self.logical)
    }
}

/**
    The end of the body of a multi-line comment or documentation block that starts after
    line `from`, and the number of non-blank lines in it: every following line that is blank
    or indented more than `indent` (Section 2.3, rule 4). Blank lines and indentation are
    those of Section 2.2, made of spaces only.
*/
fn indented_body(text: &str, lines: &[PhysicalLine], from: usize, indent: usize) -> (usize, usize) {
    let mut index = from;
    let mut body_lines = 0;
    while index < lines.len() {
        let content = &text[lines[index].start..lines[index].end];
        if !is_blank(content) {
            if leading_spaces(content) <= indent {
                break;
            }
            body_lines += 1;
        }
        index += 1;
    }
    (index, body_lines)
}

/**
    Produces the token stream with its layout tokens (Section 2.2). No block encloses the
    first logical line, so any indentation there is H0005 (erratum E36).
*/
fn layout(logical: Vec<LogicalLine>, text_length: usize) -> Result<Vec<Token>, Failure> {
    if let Some(first) = logical.first().filter(|line| line.indent > 0) {
        return Err(reject(
            "H0005",
            Span::new(first.start, first.start + 1),
            "the first line of a file, after any comments and blank lines, must not be indented",
        ));
    }
    let mut stack = vec![0];
    let mut stream = Vec::new();
    for line in logical {
        let at = Span::new(line.start, line.start);
        let top = *stack.last().expect("the stack always holds the outermost level");
        if line.indent > top {
            if line.indent != top + INDENT_WIDTH {
                return Err(reject(
                    "H0003",
                    Span::new(line.start, line.start + 1),
                    format!("a block must be indented exactly {INDENT_WIDTH} spaces more than its header"),
                ));
            }
            stack.push(line.indent);
            stream.push(Token::new(TokenKind::Indent, at));
        }
        while line.indent < *stack.last().expect("the stack always holds the outermost level") {
            stack.pop();
            stream.push(Token::new(TokenKind::Dedent, at));
        }
        if line.indent != *stack.last().expect("the stack always holds the outermost level") {
            return Err(reject(
                "H0005",
                Span::new(line.start, line.start + 1),
                "this line does not match the indentation of any enclosing block",
            ));
        }
        let end = line.tokens.last().map_or(line.start, |token| token.span.end);
        stream.extend(line.tokens);
        stream.push(Token::new(TokenKind::Newline, Span::new(end, end)));
    }
    let end = Span::new(text_length, text_length);
    for _ in 1..stack.len() {
        stream.push(Token::new(TokenKind::Dedent, end));
    }
    stream.push(Token::new(TokenKind::EndOfFile, end));
    Ok(stream)
}

/**
    Whether a message can show a character as it is. A control, format, combining or
    unassigned character, or a space other than U+0020, has no visible form of its own, and
    some of them change how the text around them is shown, so messages name these by code.
*/
fn has_visible_form(character: char) -> bool {
    let is_escaped_by_code = character.escape_debug().nth(1) == Some('u');
    !is_control_character(character) && !is_escaped_by_code
}

/**
    The message of H0011 for a character that cannot begin a token (Section 2.1). A
    character that Section 2.10 uses only inside longer symbols, `!` of `!=`, may appear
    outside strings, so its message names those symbols instead.
*/
fn disallowed_character(character: char) -> String {
    let code = u32::from(character);
    let symbols: Vec<&str> =
        Symbol::ALL.iter().map(|symbol| symbol.spelling()).filter(|spelling| spelling.contains(character)).collect();
    if character == '\t' {
        "a tab character may appear only inside comments and documentation".to_string()
    } else if is_control_character(character) {
        format!("the control character U+{code:04X} may appear only inside comments and documentation")
    } else if !symbols.is_empty() {
        format!(
            "the character '{character}' (U+{code:04X}) begins no symbol here; Section 2.10 uses it only in {}",
            symbols.join(", ")
        )
    } else {
        let shown =
            if has_visible_form(character) { format!("'{character}' (U+{code:04X})") } else { format!("U+{code:04X}") };
        format!("the character {shown} may appear only in the text of strings, comments and documentation")
    }
}

/// What an interpolation hole holds (Section 2.9.5).
#[derive(Default)]
struct Hole {
    expression: Vec<Token>,
    /// The tokens after `as`, once it is read.
    format: Option<Vec<Token>>,
    /// The brackets that the expression opens and has not closed (erratum E37).
    open_brackets: OpenBrackets,
}

impl Hole {
    /// The tokens of the part that is being read.
    fn tokens(&mut self) -> &mut Vec<Token> {
        self.format.as_mut().unwrap_or(&mut self.expression)
    }

    /// Whether `as` begins the format specification here: once, and outside brackets.
    fn may_begin_format(&self) -> bool {
        self.format.is_none() && self.open_brackets.innermost().is_none()
    }

    fn is_empty(&self) -> bool {
        self.expression.is_empty() && self.format.is_none()
    }
}

/// Scans the tokens of one physical line, or of one interpolation hole.
struct LineScanner<'a> {
    text: &'a str,
    position: usize,
    end: usize,
    /// How many interpolation holes enclose the position.
    hole_depth: usize,
}

impl<'a> LineScanner<'a> {
    fn new(text: &'a str, position: usize, end: usize) -> Self {
        Self { text, position, end, hole_depth: 0 }
    }

    fn rest(&self) -> &'a str {
        &self.text[self.position..self.end]
    }

    fn peek(&self) -> Option<char> {
        self.rest().chars().next()
    }

    fn error(&self, code: &'static str, length: usize, message: impl Into<String>) -> Failure {
        reject(code, Span::new(self.position, (self.position + length).min(self.end)), message)
    }

    /**
        The tokens of a physical line, and the comment or documentation that ends it. The
        line starts at its first token, so every tab met here follows a token and is H0011
        (Section 2.1); a tab before the first token is H0002 (Section 2.2, rule 1).
    */
    fn scan_line(&mut self, previous: Option<&Token>) -> Result<(Vec<Token>, LineEnd), Failure> {
        let mut tokens: Vec<Token> = Vec::new();
        while let Some(character) = self.peek() {
            let start = self.position;
            match character {
                ' ' => self.position += 1,
                'A'..='Z' | 'a'..='z' | '_' => {
                    let word = self.take_word();
                    if word == "comment" || word == "documentation" {
                        let span = Span::new(start, self.position);
                        let has_text = !is_blank(self.rest());
                        self.position = self.end;
                        let end = if word == "comment" {
                            LineEnd::Comment { word: span, has_text }
                        } else {
                            LineEnd::Documentation { word: span, has_text }
                        };
                        return Ok((tokens, end));
                    }
                    tokens.push(Token::new(classify_word(word), Span::new(start, self.position)));
                }
                '0'..='9' => {
                    let last = tokens.last().or(previous);
                    let token = self.scan_number(last)?;
                    tokens.push(token);
                }
                '"' => tokens.push(self.scan_string()?),
                _ => tokens.push(self.scan_symbol()?),
            }
        }
        Ok((tokens, LineEnd::Nothing))
    }

    /**
        Reads an interpolation hole up to its closing brace, which is consumed. The expression
        of a hole is code (Section 2.9.5), so the characters between its tokens follow Section
        2.1 as on any line, and `comment` and `documentation` begin nothing inside a string
        literal (Section 2.3, rule 1).
    */
    fn scan_hole(&mut self) -> Result<Hole, Failure> {
        let mut hole = Hole::default();
        loop {
            let Some(character) = self.peek() else {
                return Err(self.error("H0013", 0, "interpolation hole is not closed on this line"));
            };
            let start = self.position;
            match character {
                ' ' => self.position += 1,
                '}' => {
                    self.check_hole_end(&hole)?;
                    self.position += 1;
                    return Ok(hole);
                }
                'A'..='Z' | 'a'..='z' | '_' => {
                    let kind = classify_word(self.take_word());
                    if kind == TokenKind::Keyword(Keyword::As) && hole.may_begin_format() {
                        hole.format = Some(Vec::new());
                    } else {
                        hole.tokens().push(Token::new(kind, Span::new(start, self.position)));
                    }
                }
                '0'..='9' => {
                    let number = self.scan_number(hole.tokens().last())?;
                    hole.tokens().push(number);
                }
                '"' => {
                    let string = self.scan_string()?;
                    hole.tokens().push(string);
                }
                _ => {
                    let symbol = self.scan_symbol()?;
                    if hole.format.is_none() {
                        hole.open_brackets.follow(&symbol)?;
                    }
                    hole.tokens().push(symbol);
                }
            }
        }
    }

    /**
        Checks that a hole may end at the brace at the position. A bracket that is still open
        leaves its expression incomplete, so the brace is an unexpected token (erratum E37). A
        hole whose first token is `as` has no expression, which the grammar of Appendix A.1
        rejects with H0101 in the parser, so its format specification is checked only when an
        expression precedes it.
    */
    fn check_hole_end(&self, hole: &Hole) -> Result<(), Failure> {
        if let Some(open) = hole.open_brackets.innermost() {
            let message = format!("the interpolation hole ends before its open bracket '{open}' is closed");
            return Err(self.error("H0101", 1, message));
        }
        if !hole.expression.is_empty() && hole.format.as_ref().is_some_and(Vec::is_empty) {
            return Err(self.error("H0019", 1, "the format specification after 'as' is empty"));
        }
        Ok(())
    }

    fn take_word(&mut self) -> &'a str {
        let rest = self.rest();
        let length =
            rest.bytes().position(|byte| !(byte.is_ascii_alphanumeric() || byte == b'_')).unwrap_or(rest.len());
        self.position += length;
        &rest[..length]
    }

    fn scan_symbol(&mut self) -> Result<Token, Failure> {
        let start = self.position;
        if let Some(symbol) = Symbol::longest_at(self.rest()) {
            self.position += symbol.spelling().len();
            return Ok(Token::new(TokenKind::Symbol(symbol), Span::new(start, self.position)));
        }
        let character = self.peek().expect("scan_symbol is called before the end of the line");
        Err(self.error("H0011", character.len_utf8(), disallowed_character(character)))
    }

    /**
        A numeric literal (Sections 2.9.1 and 2.9.2). Immediately after the symbol `.`,
        digits form a decimal literal and never a floating-point literal (Appendix A.1).
        A literal followed directly by a letter, an underscore or a digit that it cannot
        contain (erratum E42), and a decimal literal other than 0 that starts with 0, are
        H0010.
    */
    fn scan_number(&mut self, previous: Option<&Token>) -> Result<Token, Failure> {
        let start = self.position;
        let rest = self.rest();
        let after_dot = previous.is_some_and(|token| token.is_symbol(Symbol::Dot));
        let (length, is_float) = if after_dot {
            (digit_run(rest.as_bytes(), 0, u8::is_ascii_digit), false)
        } else {
            numeric_literal_length(rest)
        };
        let spelling = &rest[..length];
        if let Some(following) = rest[length..].chars().next()
            && (following.is_ascii_alphanumeric() || following == '_')
        {
            return Err(reject(
                "H0010",
                Span::new(start, start + length + following.len_utf8()),
                format!("malformed numeric literal starting '{spelling}{following}'"),
            ));
        }
        let bytes = spelling.as_bytes();
        if bytes.len() > 1 && bytes[0] == b'0' && (bytes[1].is_ascii_digit() || bytes[1] == b'_') {
            return Err(reject(
                "H0010",
                Span::new(start, start + length),
                "decimal literals other than 0 cannot start with 0",
            ));
        }
        self.position += length;
        let text = spelling.to_string();
        let kind = if is_float { TokenKind::Float(text) } else { TokenKind::Integer(text) };
        Ok(Token::new(kind, Span::new(start, self.position)))
    }

    fn scan_string(&mut self) -> Result<Token, Failure> {
        let start = self.position;
        self.position += 1;
        let mut parts = Vec::new();
        let mut text = String::new();
        loop {
            let Some(character) = self.peek() else {
                return Err(reject("H0014", Span::new(start, self.end), "string literal is not closed on this line"));
            };
            match character {
                '"' => {
                    self.position += 1;
                    break;
                }
                '\\' => text.push(self.scan_escape()?),
                '{' => {
                    parts.push(StringPart::Text(std::mem::take(&mut text)));
                    self.hole()?;
                    parts.push(StringPart::Hole);
                }
                '}' => {
                    return Err(self.error("H0015", 1, "a closing brace in a string must be written as \\}"));
                }
                character if is_control_character(character) => {
                    return Err(self.error(
                        "H0016",
                        character.len_utf8(),
                        format!(
                            "the control character U+{:04X} must be written as an escape in a string literal",
                            u32::from(character)
                        ),
                    ));
                }
                character => {
                    text.push(character);
                    self.position += character.len_utf8();
                }
            }
        }
        parts.push(StringPart::Text(text));
        Ok(Token::new(TokenKind::String(parts), Span::new(start, self.position)))
    }

    /// Checks an interpolation hole, starting at its opening brace (Section 2.9.5).
    fn hole(&mut self) -> Result<(), Failure> {
        let hole_start = self.position;
        if self.hole_depth == NESTING_LIMIT {
            return Err(Limitation::new(
                PHASE,
                format!("a string literal nested in more than {NESTING_LIMIT} interpolation holes"),
                Some(Span::new(hole_start, hole_start + 1)),
            )
            .into());
        }
        self.position += 1;
        self.hole_depth += 1;
        let hole = self.scan_hole();
        self.hole_depth -= 1;
        if hole?.is_empty() {
            return Err(reject("H0018", Span::new(hole_start, self.position), "the interpolation hole is empty"));
        }
        Ok(())
    }

    /**
        An escape sequence of Section 2.9.4. A malformed one is H0017, marked on the
        backslash and the character after it; a `\u{...}` escape whose digits are not a
        Unicode scalar value is marked whole.
    */
    fn scan_escape(&mut self) -> Result<char, Failure> {
        let rest = self.rest();
        let letter = rest['\\'.len_utf8()..].chars().next();
        let introducer = '\\'.len_utf8() + letter.map_or(0, char::len_utf8);
        let simple = match letter {
            Some('\\') => Some('\\'),
            Some('"') => Some('"'),
            Some('n') => Some('\n'),
            Some('r') => Some('\r'),
            Some('t') => Some('\t'),
            Some('0') => Some('\0'),
            Some('{') => Some('{'),
            Some('}') => Some('}'),
            _ => None,
        };
        if let Some(character) = simple {
            self.position += introducer;
            return Ok(character);
        }
        if let Some(after) = rest.strip_prefix(HEX_ESCAPE_OPENING) {
            let value = after
                .get(..HEX_ESCAPE_DIGITS)
                .filter(|digits| digits.bytes().all(|byte| byte.is_ascii_hexdigit()))
                .and_then(|digits| u32::from_str_radix(digits, HEXADECIMAL_RADIX).ok())
                .filter(|value| *value <= LARGEST_HEX_ESCAPE);
            let Some(value) = value else {
                return Err(self.error("H0017", introducer, "\\x escapes take two hexadecimal digits from 00 to 7F"));
            };
            self.position += HEX_ESCAPE_OPENING.len() + HEX_ESCAPE_DIGITS;
            return Ok(char::from_u32(value).expect("an ASCII value is a scalar value"));
        }
        if let Some(after) = rest.strip_prefix(UNICODE_ESCAPE_OPENING) {
            let digits = after.bytes().take_while(u8::is_ascii_hexdigit).count();
            if !UNICODE_ESCAPE_DIGITS.contains(&digits) || !after[digits..].starts_with(UNICODE_ESCAPE_CLOSING) {
                return Err(self.error(
                    "H0017",
                    introducer,
                    "\\u escapes have the form \\u{hexadecimal digits}, with one to six digits",
                ));
            }
            let length = UNICODE_ESCAPE_OPENING.len() + digits + UNICODE_ESCAPE_CLOSING.len();
            let value = u32::from_str_radix(&after[..digits], HEXADECIMAL_RADIX).expect("validated hexadecimal digits");
            let Some(character) = char::from_u32(value) else {
                return Err(self.error("H0017", length, "\\u escape is not a Unicode scalar value"));
            };
            self.position += length;
            return Ok(character);
        }
        Err(self.error("H0017", introducer, unknown_escape(letter)))
    }
}

/// The message of H0017 for a backslash and the character after it, if the line has one, that begin no escape sequence.
fn unknown_escape(letter: Option<char>) -> String {
    match letter {
        Some(letter) if has_visible_form(letter) => format!("unknown escape sequence '\\{letter}'"),
        Some(letter) => format!("a backslash before the character U+{:04X} is no escape sequence", u32::from(letter)),
        None => "a backslash at the end of the line is no escape sequence".to_string(),
    }
}

/**
    The length of the run of digits at `from`, in which single underscores may separate
    two digits (Appendix A.1): `digit { [ "_" ] digit }`.
*/
fn digit_run(bytes: &[u8], from: usize, valid: fn(&u8) -> bool) -> usize {
    let mut end = from;
    while bytes.get(end).is_some_and(valid)
        || (end > from && bytes.get(end) == Some(&b'_') && bytes.get(end + 1).is_some_and(valid))
    {
        end += 1;
    }
    end - from
}

/// The length of an exponent at `from`: a marker, an optional sign and decimal digits.
fn exponent_length(bytes: &[u8], from: usize, markers: &[u8]) -> usize {
    if !bytes.get(from).is_some_and(|byte| markers.contains(byte)) {
        return 0;
    }
    let sign = usize::from(matches!(bytes.get(from + 1), Some(b'+' | b'-')));
    let digits = bytes[from + 1 + sign..].iter().take_while(|byte| byte.is_ascii_digit()).count();
    if digits == 0 { 0 } else { 1 + sign + digits }
}

/// The digits that may follow each base prefix of Appendix A.1.
fn based_digit(prefix: &str) -> Option<fn(&u8) -> bool> {
    match prefix {
        "0x" => Some(u8::is_ascii_hexdigit),
        "0o" => Some(|byte: &u8| (b'0'..=b'7').contains(byte)),
        "0b" => Some(|byte: &u8| *byte == b'0' || *byte == b'1'),
        _ => None,
    }
}

/**
    The length of a hexadecimal, octal or binary literal at the start of `text`, and whether
    it is a hexadecimal floating-point literal: digits, then for `0x` a point, digits and a
    binary exponent. None when `text` has no base prefix followed by a digit.
*/
fn based_literal_length(text: &str) -> Option<(usize, bool)> {
    let prefix = text.get(..2)?;
    let valid = based_digit(prefix)?;
    let bytes = text.as_bytes();
    let integer = digit_run(bytes, prefix.len(), valid);
    if integer == 0 {
        return None;
    }
    let point = prefix.len() + integer;
    if prefix != "0x" || bytes.get(point) != Some(&b'.') {
        return Some((point, false));
    }
    let fraction = digit_run(bytes, point + 1, valid);
    let power = if fraction > 0 { exponent_length(bytes, point + 1 + fraction, b"p") } else { 0 };
    Some(if power > 0 { (point + 1 + fraction + power, true) } else { (point, false) })
}

/**
    The length of the numeric literal at the start of `text`, and whether it is a
    floating-point literal: the longest of the forms of Appendix A.1, tried in the order of
    the reference validator: hexadecimal floating point, hexadecimal, octal and binary
    integers, decimal floating point with a point, with an exponent only, then decimal
    integers.
*/
fn numeric_literal_length(text: &str) -> (usize, bool) {
    if let Some(based) = based_literal_length(text) {
        return based;
    }
    let bytes = text.as_bytes();
    let integer = digit_run(bytes, 0, u8::is_ascii_digit);
    if bytes.get(integer) == Some(&b'.') {
        let fraction = digit_run(bytes, integer + 1, u8::is_ascii_digit);
        if fraction > 0 {
            let power = exponent_length(bytes, integer + 1 + fraction, b"eE");
            return (integer + 1 + fraction + power, true);
        }
    }
    let power = exponent_length(bytes, integer, b"eE");
    if power > 0 {
        return (integer + power, true);
    }
    (integer, false)
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::token::{FixedType, ReservedType};

    fn kinds(text: &str) -> Vec<TokenKind> {
        let file = SourceFile::new("test.huros", text);
        tokenize(&file).expect("the text is valid").into_iter().map(|token| token.kind).collect()
    }

    fn rejection(text: &str) -> Diagnostic {
        let file = SourceFile::new("test.huros", text);
        match tokenize(&file) {
            Err(Failure::Rejected(mut diagnostics)) => diagnostics.remove(0),
            other => panic!("{text:?} gave {other:?}"),
        }
    }

    fn error_code(text: &str) -> &'static str {
        rejection(text).code
    }

    /// The line and column of the first diagnostic for `text`.
    fn error_position(text: &str) -> (usize, usize) {
        let file = SourceFile::new("test.huros", text);
        let position = file.position(rejection(text).span.start);
        (position.line, position.column)
    }

    /// The part of `text` that its first diagnostic is about.
    fn marked_text(text: &str) -> &str {
        let span = rejection(text).span;
        &text[span.start..span.end]
    }

    fn identifier(name: &str) -> TokenKind {
        TokenKind::Identifier(name.to_string())
    }

    #[test]
    fn the_seed_sample_has_the_expected_layout() {
        let seed = "function string x(string name) comment expected to return a string\n    return \"Hello {name}\"\n\nfunction main() comment infered\n    print(x(\"huros\"))\n";
        let kinds = kinds(seed);
        let layout: Vec<&str> = kinds
            .iter()
            .filter_map(|kind| match kind {
                TokenKind::Newline => Some("NEWLINE"),
                TokenKind::Indent => Some("INDENT"),
                TokenKind::Dedent => Some("DEDENT"),
                TokenKind::EndOfFile => Some("EOF"),
                _ => None,
            })
            .collect();
        assert_eq!(layout, ["NEWLINE", "INDENT", "NEWLINE", "DEDENT", "NEWLINE", "INDENT", "NEWLINE", "DEDENT", "EOF"]);
        assert_eq!(kinds[0], TokenKind::Keyword(Keyword::Function));
        assert_eq!(kinds[1], TokenKind::Type(ReservedType::Fixed(FixedType::String)));
    }

    #[test]
    fn comments_of_all_three_forms_produce_no_tokens() {
        let text = "comment This is a single line comment\n\ncomment\n    This is a comment that\n    takes multiple lines\n\nfunction integer answer() comment a trailing comment after a signature\n    return 42\n";
        let kinds = kinds(text);
        assert_eq!(kinds[0], TokenKind::Keyword(Keyword::Function));
        assert!(!kinds.contains(&TokenKind::Keyword(Keyword::Comment)));
    }

    #[test]
    fn continuation_after_an_operator_and_inside_brackets() {
        let text = "function integer total(integer a,\n        integer b)\n    return a +\n            b\n";
        let newlines = kinds(text).iter().filter(|kind| **kind == TokenKind::Newline).count();
        assert_eq!(newlines, 2);
    }

    /// The words and symbols of Section 2.2.1, and others, each at the end of a line that holds `x` before it.
    #[test]
    fn a_line_continues_after_a_binary_operator_a_comma_and_six_words() {
        let lines_after = |last: &str| {
            let kinds = kinds(&format!("x {last}\n    y\n"));
            kinds.iter().filter(|kind| **kind == TokenKind::Newline).count()
        };
        for word in ["and", "or", "to", "until", "else", "is", "+", ",", "=", "<<="] {
            assert_eq!(lines_after(word), 1, "{word}");
        }
        for word in ["not", "of", "as", "in", "if", "match", "y", "1", "\"\"", ".", "~", "()", "[]"] {
            assert_eq!(lines_after(word), 2, "{word}");
        }
    }

    #[test]
    fn a_multi_line_comment_may_follow_a_continuation_operator() {
        let text = "function main()\n    constant x = 1 +\n        comment\n            the second operand follows\n        2\n    print(\"hello\")\n";
        let kinds = kinds(text);
        let newlines = kinds.iter().filter(|kind| **kind == TokenKind::Newline).count();
        assert_eq!(newlines, 3);
        assert!(kinds.contains(&TokenKind::Integer("2".into())));
    }

    #[test]
    fn a_multi_line_comment_inside_brackets_is_h0004() {
        let text = "function main()\n    print(\n        comment\n            the text\n        \"hello\"\n    )\n";
        assert_eq!(error_code(text), "H0004");
        assert_eq!(error_position(text), (3, 9));
    }

    #[test]
    fn member_numbers_are_integers() {
        let kinds = kinds("pair.0.1\n");
        assert_eq!(
            kinds[..5],
            [
                identifier("pair"),
                TokenKind::Symbol(Symbol::Dot),
                TokenKind::Integer("0".into()),
                TokenKind::Symbol(Symbol::Dot),
                TokenKind::Integer("1".into()),
            ]
        );
    }

    #[test]
    fn member_numbers_follow_the_decimal_literal_rules() {
        assert_eq!(kinds("x.1_0\n")[2], TokenKind::Integer("1_0".into()));
        for text in ["x.01\n", "x.0_1\n", "x.0abc\n", "x.1e5\n", "x.0x1\n", "x.1_\n", "0x1.8P3\n"] {
            assert_eq!(error_code(text), "H0010", "{text:?}");
        }
    }

    #[test]
    fn numeric_literals() {
        let cases = [
            ("1_000_000", TokenKind::Integer("1_000_000".into())),
            ("0xFF_FF", TokenKind::Integer("0xFF_FF".into())),
            ("0o755", TokenKind::Integer("0o755".into())),
            ("0b1010_0001", TokenKind::Integer("0b1010_0001".into())),
            ("1.5", TokenKind::Float("1.5".into())),
            ("2.0e-3", TokenKind::Float("2.0e-3".into())),
            ("6e23", TokenKind::Float("6e23".into())),
            ("1E5", TokenKind::Float("1E5".into())),
            ("1.5E+3", TokenKind::Float("1.5E+3".into())),
            ("0x1.8p3", TokenKind::Float("0x1.8p3".into())),
            ("0", TokenKind::Integer("0".into())),
        ];
        for (text, expected) in cases {
            assert_eq!(kinds(&format!("{text}\n"))[0], expected, "{text}");
        }
    }

    /// A point or an exponent belongs to a literal only where the whole form of Appendix A.1 is there.
    #[test]
    fn a_numeric_literal_is_the_longest_form_that_is_complete() {
        for text in ["12.345", "1.50e+10", "0x12.345p6", "0xA.80p-3", "0xF_F.0_1p+10", "1_0.2_5"] {
            assert_eq!(kinds(&format!("{text}\n"))[0], TokenKind::Float(text.into()), "{text}");
        }
        let dot = TokenKind::Symbol(Symbol::Dot);
        for (text, literal, member) in [
            ("1.x\n", "1", identifier("x")),
            ("12.e5\n", "12", identifier("e5")),
            ("0x1.8\n", "0x1", TokenKind::Integer("8".into())),
            ("0x1.p3\n", "0x1", identifier("p3")),
            ("0b1.1\n", "0b1", TokenKind::Integer("1".into())),
        ] {
            assert_eq!(kinds(text)[..3], [TokenKind::Integer(literal.into()), dot.clone(), member], "{text:?}");
        }
    }

    #[test]
    fn malformed_numbers_are_h0010() {
        for text in ["12x\n", "012\n", "0x\n", "1_\n", "1__0\n", "00.5\n", "0_1\n", "0x_1\n", "0o78\n", "0b12\n"] {
            assert_eq!(error_code(text), "H0010", "{text:?}");
        }
    }

    #[test]
    fn strings_decode_escapes_and_holes() {
        let kinds = kinds("\"a\\tb\\u{48}\\x41 {count as hex width 8} \\{\"\n");
        let TokenKind::String(parts) = &kinds[0] else { panic!("a string literal") };
        assert_eq!(parts, &[StringPart::Text("a\tbHA ".into()), StringPart::Hole, StringPart::Text(" {".into())]);
    }

    #[test]
    fn every_simple_escape_gives_its_character() {
        let TokenKind::String(parts) = &kinds("\"\\\\\\\"\\n\\r\\t\\0\\{\\}.\"\n")[0] else {
            panic!("a string literal")
        };
        assert_eq!(parts, &[StringPart::Text("\\\"\n\r\t\0{}.".into())]);
    }

    #[test]
    fn unicode_escapes_stop_at_the_largest_scalar_value() {
        let TokenKind::String(parts) = &kinds("\"\\u{10FFFF}\\u{0}\"\n")[0] else { panic!("a string literal") };
        assert_eq!(parts[0], StringPart::Text("\u{10FFFF}\0".into()));
        for text in ["\"\\u{110000}\"\n", "\"\\u{D800}\"\n", "\"\\u{DFFF}\"\n", "\"\\u{}\"\n", "\"\\u{0000041}\"\n"] {
            assert_eq!(error_code(text), "H0017", "{text:?}");
        }
        assert_eq!(error_position("x = \"ab\\u{110000}\"\n"), (1, 8));
    }

    #[test]
    fn hex_escapes_stop_at_7f() {
        let TokenKind::String(parts) = &kinds("\"\\x7F\\x00\"\n")[0] else { panic!("a string literal") };
        assert_eq!(parts[0], StringPart::Text("\u{7F}\0".into()));
        for text in ["\"\\x80\"\n", "\"\\x7\"\n", "\"\\xé1\"\n"] {
            assert_eq!(error_code(text), "H0017", "{text:?}");
        }
    }

    #[test]
    fn control_characters_in_strings_are_h0016() {
        for character in ['\u{0}', '\t', '\u{1F}', '\u{7F}', '\u{80}', '\u{85}', '\u{9F}'] {
            let text = format!("x = \"a{character}b\"\n");
            assert_eq!(error_code(&text), "H0016", "U+{:04X}", u32::from(character));
            assert_eq!(error_position(&text), (1, 7));
        }
        let TokenKind::String(parts) = &kinds("\"a\u{A0}b\u{FEFF}\"\n")[0] else { panic!("a string literal") };
        assert_eq!(parts[0], StringPart::Text("a\u{A0}b\u{FEFF}".into()));
    }

    #[test]
    fn tabs_after_the_first_token_are_h0011_and_before_it_h0002() {
        let cases = [
            ("function main()\t\n    pass\n", "H0011", (1, 16)),
            ("function main()\n    print(\t\"hello\")\n", "H0011", (2, 11)),
            ("function main()\n    print(\"{x\t}\")\n", "H0011", (2, 14)),
            ("x = (1,\n\t2)\n", "H0002", (2, 1)),
            ("x = (1,\n    \t2)\n", "H0002", (2, 5)),
        ];
        for (text, code, position) in cases {
            assert_eq!(error_code(text), code, "{text:?}");
            assert_eq!(error_position(text), position, "{text:?}");
        }
    }

    #[test]
    fn a_body_may_run_to_the_end_of_the_file() {
        for end in ["", "\n", "\n\n    \n"] {
            assert_eq!(kinds(&format!("comment\n    text{end}")), [TokenKind::EndOfFile], "{end:?}");
            let documentation = kinds(&format!("documentation\n    text{end}"));
            assert_eq!(documentation, [TokenKind::Documentation, TokenKind::Newline, TokenKind::EndOfFile], "{end:?}");
        }
    }

    #[test]
    fn a_tab_indented_line_ends_a_comment_body() {
        assert_eq!(error_code("comment\n\tindented with a tab\n"), "H0004");
        assert_eq!(error_code("function main()\n    comment\n    \ttext\n    pass\n"), "H0004");
        assert!(kinds("comment\n    text\twith a tab\nfunction main()\n    pass\n").contains(&identifier("main")));
    }

    /// The positions of erratum E29, for every lexical code that stage 0 reports, and the text that each one marks.
    #[test]
    fn lexical_errors_are_reported_where_erratum_e29_states() {
        for (text, code, position, marked) in [
            ("function main()\r    pass\n", "H0001", (1, 16), "\r"),
            ("x = 1\r", "H0001", (1, 6), "\r"),
            ("function main()\n\tpass\n", "H0002", (2, 1), "\t"),
            ("function main()\n      pass\n", "H0003", (2, 7), "p"),
            ("comment\nfunction main()\n    pass\n", "H0004", (1, 1), "comment"),
            ("function main() comment\n    pass\n", "H0004", (1, 17), "comment"),
            ("documentation\nfunction main()\n    pass\n", "H0004", (1, 1), "documentation"),
            ("function main()\n    if true\n        pass\n  pass\n", "H0005", (4, 3), "p"),
            ("function main()\n    print(\"{012}\")\n", "H0010", (2, 13), "012"),
            ("function main()\n    print(\"{12ab}\")\n", "H0010", (2, 13), "12a"),
            ("function main()\n    print(\"a\") $\n", "H0011", (2, 16), "$"),
            ("function main()\n    print(\"{a\n", "H0013", (2, 14), ""),
            ("function main()\n    print(\"abc\n", "H0014", (2, 11), "\"abc"),
            ("function main()\n    print(\"a}b\")\n", "H0015", (2, 13), "}"),
            ("function main()\n    print(\"a\u{1}b\")\n", "H0016", (2, 13), "\u{1}"),
            ("function main()\n    print(\"a\\qb\")\n", "H0017", (2, 13), "\\q"),
            ("function main()\n    print(\"a{}b\")\n", "H0018", (2, 13), "{}"),
            ("function main()\n    print(\"{1 as}\")\n", "H0019", (2, 17), "}"),
            ("function main() documentation text\n    pass\n", "H0020", (1, 17), "documentation"),
            ("x = 1 +\n    documentation text\n    2\n", "H0020", (2, 5), "documentation"),
            ("x = (1,\n    documentation text\n    2)\n", "H0020", (2, 5), "documentation"),
            ("function main())\n    pass\n", "H0021", (1, 16), ")"),
            ("function main()\n    constant x = 1 +\n    2\n", "H0022", (3, 5), "2"),
            ("function main()\n    print(\"a\",\n", "H0023", (2, 5), "p"),
            (" pass\n", "H0005", (1, 2), "p"),
            ("x = 0x1 8p3\n", "H0010", (1, 9), "8p"),
            ("x = é\n", "H0011", (1, 5), "é"),
            ("x = \"\\x80\"\n", "H0017", (1, 6), "\\x"),
            ("x = \"\\u{D800}\"\n", "H0017", (1, 6), "\\u{D800}"),
        ] {
            assert_eq!((error_code(text), error_position(text)), (code, position), "{text:?}");
            assert_eq!(marked_text(text), marked, "{text:?}");
        }
    }

    #[test]
    fn an_indented_first_line_is_h0005() {
        for (text, position) in [
            (" function main()\n     pass\n", (1, 2)),
            ("    function main()\n        pass\n", (1, 5)),
            ("comment text\n\n        function main()\n            pass\n", (3, 9)),
            ("    documentation text\nfunction main()\n    pass\n", (1, 5)),
        ] {
            assert_eq!((error_code(text), error_position(text)), ("H0005", position), "{text:?}");
        }
        assert!(kinds("    comment text\nfunction main()\n    pass\n").contains(&identifier("main")));
    }

    #[test]
    fn brackets_match_by_kind_in_lines_and_within_holes() {
        for (text, code, position) in [
            ("x = [1, 2)\n", "H0021", (1, 10)),
            ("x = (1]\n    )\n", "H0021", (1, 7)),
            ("x = (\n1]\n", "H0021", (2, 2)),
            ("x = \"{a)}\"\n", "H0021", (1, 8)),
            ("x = \"{(a]}\"\n", "H0021", (1, 9)),
            ("x = (\"{a)}\"\n", "H0021", (1, 9)),
            ("x = \"{(a}\"\n", "H0101", (1, 9)),
            ("x = \"{(a} b)}\"\n", "H0101", (1, 9)),
            ("x = \"{[a as hex}\"\n", "H0101", (1, 16)),
            ("x = \"{f(a) as}\"\n", "H0019", (1, 14)),
        ] {
            assert_eq!((error_code(text), error_position(text)), (code, position), "{text:?}");
        }
        for text in ["x = ([1], (2))\n", "x = (\"{f([a], (b)) as hex}\"\n    )\n"] {
            assert!(tokenize(&SourceFile::new("test.huros", text)).is_ok(), "{text:?}");
        }
    }

    /**
        Digits form a member number only immediately after `.` (Appendix A.1), so a number
        after `as` never is one, whatever ends the expression before it.
    */
    #[test]
    fn a_number_in_a_format_specification_is_not_a_member_number() {
        assert!(tokenize(&SourceFile::new("test.huros", "x = \"{a. as 0x1}\"\n")).is_ok());
        assert_eq!(error_position("x = \"{a. as 012}\"\n"), (1, 13));
        assert_eq!(error_position("x = \"{a.012 as hex}\"\n"), (1, 9));
    }

    /**
        `as` begins the format specification of a hole once, and only outside the brackets of
        its expression (erratum E37). The lexer leaves any other `as` to the parser.
    */
    #[test]
    fn as_begins_a_format_specification_once_and_outside_brackets() {
        for text in ["x = \"{a as hex as}\"\n", "x = \"{(a as)}\"\n", "x = \"{f[a as] as hex}\"\n"] {
            assert!(tokenize(&SourceFile::new("test.huros", text)).is_ok(), "{text:?}");
        }
        assert_eq!((error_code("x = \"{(a as) as}\"\n"), error_position("x = \"{(a as) as}\"\n")), ("H0019", (1, 16)));
    }

    #[test]
    fn a_line_that_ends_inside_nested_literals_is_about_the_innermost() {
        for (text, code, position) in [
            ("x = \"{a\"\n", "H0014", (1, 8)),
            ("x = \"{a + \"b\n", "H0014", (1, 11)),
            ("x = \"{a + \"b {c\n", "H0013", (1, 16)),
        ] {
            assert_eq!((error_code(text), error_position(text)), (code, position), "{text:?}");
        }
    }

    /**
        Section 2.2.1 continues a logical line only when the physical line holds a token
        before its final operator, so a line that holds only an operator ends its logical
        line, and the next line starts a new one instead of being checked as a continuation.
    */
    #[test]
    fn an_operator_alone_on_its_physical_line_does_not_continue() {
        let kinds = kinds("function main()\n    print(\"a\") +\n        +\n    pass\n");
        let plus = TokenKind::Symbol(Symbol::Plus);
        let second = kinds.iter().rposition(|kind| *kind == plus).expect("the second +");
        assert_eq!(kinds[second - 1], plus);
        assert_eq!(kinds[second + 1], TokenKind::Newline);
        assert_eq!(kinds[second + 2], TokenKind::Keyword(Keyword::Pass));
    }

    /**
        Section 2.9.5 makes only an empty hole H0018. A hole whose first token is `as` is
        not empty but has no expression, which Appendix A.1 rejects in the parser (H0101),
        so the lexer reports nothing for it, whatever follows `as`.
    */
    #[test]
    fn a_hole_without_an_expression_is_left_to_the_parser() {
        for text in ["x = \"{as hex}\"\n", "x = \"{as}\"\n", "x = \"{as as}\"\n", "x = \"{ as width 3 }\"\n"] {
            assert!(tokenize(&SourceFile::new("test.huros", text)).is_ok(), "{text:?}");
        }
    }

    #[test]
    fn a_character_of_a_longer_symbol_is_not_called_forbidden() {
        let alone = rejection("x = !y\n");
        assert_eq!(alone.code, "H0011");
        assert_eq!(alone.message, "the character '!' (U+0021) begins no symbol here; Section 2.10 uses it only in !=");
        assert_eq!(kinds("x = y != z\n")[3], TokenKind::Symbol(Symbol::NotEqual));
        assert!(
            rejection("x = 1 $ 2\n")
                .message
                .ends_with("may appear only in the text of strings, comments and documentation")
        );
    }

    #[test]
    fn lexical_errors_have_their_codes() {
        let cases = [
            ("function main()\r    pass\n", "H0001"),
            ("function main()\n\tpass\n", "H0002"),
            ("function main()\n    \tpass\n", "H0002"),
            ("function main()\n      pass\n", "H0003"),
            ("comment\nfunction main()\n", "H0004"),
            ("function main() comment\n    pass\n", "H0004"),
            ("function main()\n    if true\n        pass\n  pass\n", "H0005"),
            ("x = 5 $ 3\n", "H0011"),
            ("x = é\n", "H0011"),
            ("x = \u{85}\n", "H0011"),
            ("x = {\n", "H0011"),
            ("x = \"abc\n", "H0014"),
            ("x = \"a}\"\n", "H0015"),
            ("x = \"a\u{1}\"\n", "H0016"),
            ("x = \"\\q\"\n", "H0017"),
            ("x = \"\\\n", "H0017"),
            ("x = \"\\x80\"\n", "H0017"),
            ("x = \"\\u{D800}\"\n", "H0017"),
            ("x = \"{}\"\n", "H0018"),
            ("x = \"{ }\"\n", "H0018"),
            ("x = \"{a as}\"\n", "H0019"),
            ("x = \"{a\n", "H0013"),
            ("x = \"{a\"\n", "H0014"),
            ("x = \"{é}\"\n", "H0011"),
            ("x = 1 documentation text\n", "H0020"),
            ("x = (1))\n", "H0021"),
            ("x = 1 +\ny\n", "H0022"),
            ("x = (1,\n", "H0023"),
            ("documentation\nfunction main()\n", "H0004"),
        ];
        for (text, code) in cases {
            assert_eq!(error_code(text), code, "{text:?}");
        }
    }

    #[test]
    fn the_message_of_h0011_names_control_characters_by_code() {
        assert_eq!(
            rejection("x = \u{1}\n").message,
            "the control character U+0001 may appear only inside comments and documentation"
        );
        assert_eq!(
            rejection("x = é\n").message,
            "the character 'é' (U+00E9) may appear only in the text of strings, comments and documentation"
        );
    }

    /**
        A soft hyphen, a no-break space, a combining accent, a zero-width space, a line
        separator, a right-to-left override, a byte order mark inside the file, an unassigned
        character and a tag.
    */
    #[test]
    fn messages_name_characters_without_a_visible_form_by_code() {
        for character in
            ['\u{AD}', '\u{A0}', '\u{301}', '\u{200B}', '\u{2028}', '\u{202E}', '\u{FEFF}', '\u{378}', '\u{E0020}']
        {
            let code = u32::from(character);
            assert_eq!(
                rejection(&format!("x = {character}\n")).message,
                format!(
                    "the character U+{code:04X} may appear only in the text of strings, comments and documentation"
                )
            );
            assert_eq!(
                rejection(&format!("x = \"\\{character}\"\n")).message,
                format!("a backslash before the character U+{code:04X} is no escape sequence")
            );
        }
    }

    #[test]
    fn the_message_of_an_unknown_escape_says_what_follows_the_backslash() {
        let cases = [
            ("x = \"\\q\"\n", "unknown escape sequence '\\q'"),
            ("x = \"\\é\"\n", "unknown escape sequence '\\é'"),
            ("x = \"\\ \"\n", "unknown escape sequence '\\ '"),
            ("x = \"\\\t\"\n", "a backslash before the character U+0009 is no escape sequence"),
            ("x = \"\\\u{1B}\"\n", "a backslash before the character U+001B is no escape sequence"),
            ("x = \"\\\n", "a backslash at the end of the line is no escape sequence"),
        ];
        for (text, message) in cases {
            let error = rejection(text);
            assert_eq!((error.code, error.message.as_str()), ("H0017", message), "{text:?}");
        }
    }

    #[test]
    fn a_comment_inside_brackets_may_be_single_line_or_trailing() {
        let text = "function integer total(integer a, integer b)\n    constant sum = add(\n        a, comment first operand\n        comment a full-line comment inside brackets\n        b\n    )\n    return sum\n";
        assert!(kinds(text).contains(&identifier("sum")));
    }

    #[test]
    fn documentation_becomes_one_token() {
        let text = "documentation\n    Returns the greeting.\n    parameter name the person\nexport function string greet(string name)\n    return name\n";
        let kinds = kinds(text);
        assert_eq!(kinds[..2], [TokenKind::Documentation, TokenKind::Newline]);
        assert_eq!(kinds[2], TokenKind::Keyword(Keyword::Export));
    }

    #[test]
    fn a_file_may_be_empty_or_begin_with_blank_lines() {
        for text in ["", "\n", "\r\n", "  \n\n", "    "] {
            assert_eq!(kinds(text), [TokenKind::EndOfFile], "{text:?}");
        }
        assert_eq!(kinds("\n\r\npass\n")[0], TokenKind::Keyword(Keyword::Pass));
    }

    #[test]
    fn a_byte_order_mark_and_crlf_line_ends_are_accepted() {
        let kinds = kinds("\u{FEFF}function main()\r\n    pass\r\n");
        assert_eq!(kinds[0], TokenKind::Keyword(Keyword::Function));
        assert!(kinds.contains(&TokenKind::Keyword(Keyword::Pass)));
    }

    #[test]
    fn interpolation_nested_beyond_the_limit_is_refused() {
        let nested = |depth: usize| format!("x = {}a{}\n", "\"{".repeat(depth), "}\"".repeat(depth));
        assert!(tokenize(&SourceFile::new("test.huros", nested(NESTING_LIMIT))).is_ok());
        let side_by_side = format!("x = \"{}\"\n", "{a}".repeat(NESTING_LIMIT + 1));
        assert!(
            tokenize(&SourceFile::new("test.huros", side_by_side)).is_ok(),
            "holes that are not nested do not count"
        );
        match tokenize(&SourceFile::new("test.huros", nested(NESTING_LIMIT + 1))) {
            Err(Failure::NotImplemented(limitation)) => {
                assert_eq!(limitation.phase, PHASE);
                let brace = "x = ".len() + "\"{".len() * NESTING_LIMIT + "\"".len();
                assert_eq!(limitation.span, Some(Span::new(brace, brace + 1)));
            }
            other => panic!("{other:?}"),
        }
    }
}
