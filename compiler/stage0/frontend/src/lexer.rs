/*
    The lexer and the layout rules of Chapter 2 and Appendix A.1.

    The procedure follows the layout paragraph of Appendix A.1. The physical lines are read
    once, from the top. A comment (Section 2.3) or a documentation line or block (Section
    2.4) claims the rest of its line or its indented body, inside which neither word begins
    anything. Continuation lines are joined (Section 2.2.1), and the layout rules of Section
    2.2 then produce NEWLINE at the end of each logical line, INDENT where a logical line is
    indented four spaces more than the previous one, and DEDENT for each block that ends.
    Aliases are replaced by their canonical words (Section 2.8).
*/

use crate::token::{Hole, Keyword, StringPart, Symbol, Token, TokenKind, classify_word};
use base::diagnostic::Diagnostic;
use base::source::{SourceFile, Span};

/// Each block is indented exactly this many spaces more than its header (Section 2.2).
pub const INDENT_WIDTH: usize = 4;

const LARGEST_SCALAR_VALUE: u32 = 0x10_FFFF;
const SURROGATES: std::ops::RangeInclusive<u32> = 0xD800..=0xDFFF;
const LARGEST_ASCII: u32 = 0x7F;

/**
    A lexical error. The diagnostic is boxed, so that the result of every scanning step
    stays as small as a token.
*/
fn reject(code: &'static str, span: Span, message: impl Into<String>) -> Box<Diagnostic> {
    Box::new(Diagnostic::error(code, span, message))
}

/// Produces the token stream of a file, ending with `EndOfFile`.
pub fn tokenize(file: &SourceFile) -> Result<Vec<Token>, Box<Diagnostic>> {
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

fn physical_lines(text: &str) -> Result<Vec<PhysicalLine>, Box<Diagnostic>> {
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

fn leading_spaces(text: &str, start: usize) -> Result<usize, Box<Diagnostic>> {
    for (index, character) in text.char_indices() {
        match character {
            ' ' => {}
            '\t' => {
                return Err(reject(
                    "H0002",
                    Span::new(start + index, start + index + 1),
                    "indentation must use spaces only",
                ));
            }
            _ => return Ok(index),
        }
    }
    Ok(text.len())
}

/// Leading spaces and tabs, which measure the extent of comment and documentation bodies.
fn leading_blank(text: &str) -> usize {
    text.len() - text.trim_start_matches([' ', '\t']).len()
}

fn is_blank(text: &str) -> bool {
    text.trim_start_matches([' ', '\t']).is_empty()
}

/// What a physical line holds besides its tokens.
enum LineEnd {
    Nothing,
    /// A comment, with its text after the word `comment`, leading spaces removed.
    Comment {
        word: Span,
        text: String,
    },
    /// The word `documentation`, with its text on the same line.
    Documentation {
        word: Span,
        text: String,
    },
}

fn logical_lines(text: &str, lines: &[PhysicalLine]) -> Result<Vec<LogicalLine>, Box<Diagnostic>> {
    let mut joiner = Joiner {
        text,
        lines,
        next: 0,
        logical: Vec::new(),
        pending: None,
        bracket_depth: 0,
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
    bracket_depth: usize,
    continued_by_bracket: bool,
}

impl Joiner<'_> {
    fn physical_line(&mut self) -> Result<(), Box<Diagnostic>> {
        let line = self.lines[self.next];
        self.next += 1;
        let content = &self.text[line.start..line.end];
        if content.trim_start_matches(' ').is_empty() {
            return Ok(());
        }
        let indent = leading_spaces(content, line.start)?;
        let start = line.start + indent;
        let previous = self.pending.as_ref().and_then(|line| line.tokens.last()).cloned();
        let (tokens, end) = LineScanner::new(self.text, start, line.end).scan_line(previous.as_ref())?;
        match end {
            LineEnd::Comment { word, text } => {
                if self.comment(word, &text, tokens.is_empty(), indent)? {
                    return Ok(());
                }
            }
            LineEnd::Documentation { word, text } => {
                return self.documentation(word, text, tokens.is_empty(), indent, start);
            }
            LineEnd::Nothing => {}
        }
        self.join(tokens, indent, start)
    }

    /**
        Handles a comment that ends a physical line, and returns whether the line holds
        nothing else (Section 2.3, rules 2 to 6).
    */
    fn comment(&mut self, word: Span, text: &str, alone: bool, indent: usize) -> Result<bool, Box<Diagnostic>> {
        if text.is_empty() && !alone {
            return Err(reject("H0004", word, "a trailing comment must contain text"));
        }
        if !alone {
            return Ok(false);
        }
        if text.is_empty() {
            if self.pending.is_some() {
                return Err(reject(
                    "H0004",
                    word,
                    "a multi-line comment cannot start inside brackets or a continued line",
                ));
            }
            let (next, body_lines) = indented_body(self.text, self.lines, self.next, indent);
            if body_lines == 0 {
                return Err(reject("H0004", word, "a comment must contain text"));
            }
            self.next = next;
        }
        Ok(true)
    }

    /// A documentation line or block becomes one logical line of one token (Section 2.4).
    fn documentation(
        &mut self,
        word: Span,
        text: String,
        alone: bool,
        indent: usize,
        start: usize,
    ) -> Result<(), Box<Diagnostic>> {
        if !alone {
            return Err(reject("H0020", word, "documentation must begin its own line"));
        }
        if self.pending.is_some() {
            return Err(reject("H0020", word, "documentation cannot appear inside brackets or a continued line"));
        }
        let body = if text.is_empty() {
            let (next, body_lines) = indented_body(self.text, self.lines, self.next, indent);
            if body_lines == 0 {
                return Err(reject("H0004", word, "a documentation block must contain text"));
            }
            let body = self.lines[self.next..next]
                .iter()
                .map(|line| &self.text[line.start..line.end])
                .collect::<Vec<_>>()
                .join("\n");
            self.next = next;
            body
        } else {
            text
        };
        self.logical.push(LogicalLine {
            indent,
            start,
            tokens: vec![Token::new(TokenKind::Documentation(body), word)],
        });
        Ok(())
    }

    /**
        Adds the tokens of a physical line to the current logical line, which continues
        inside brackets and after an operator (Section 2.2.1).
    */
    fn join(&mut self, tokens: Vec<Token>, indent: usize, start: usize) -> Result<(), Box<Diagnostic>> {
        for token in &tokens {
            if token.is_symbol(Symbol::OpenParenthesis) || token.is_symbol(Symbol::OpenBracket) {
                self.bracket_depth += 1;
            } else if token.is_symbol(Symbol::CloseParenthesis) || token.is_symbol(Symbol::CloseBracket) {
                self.bracket_depth = self
                    .bracket_depth
                    .checked_sub(1)
                    .ok_or_else(|| reject("H0021", token.span, "a closing bracket without an opening bracket"))?;
            }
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
        self.continued_by_bracket = self.bracket_depth > 0;
        let continued_by_operator = current.tokens.len() > 1
            && current.tokens.last().is_some_and(|last| match &last.kind {
                TokenKind::Symbol(symbol) => symbol.continues_line(),
                TokenKind::Keyword(keyword) => keyword.continues_line(),
                _ => false,
            });
        if self.continued_by_bracket || continued_by_operator {
            self.pending = Some(current);
        } else {
            self.logical.push(current);
        }
        Ok(())
    }

    fn finish(self) -> Result<Vec<LogicalLine>, Box<Diagnostic>> {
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
    or indented more than `indent` (Section 2.3, rule 4).
*/
fn indented_body(text: &str, lines: &[PhysicalLine], from: usize, indent: usize) -> (usize, usize) {
    let mut index = from;
    let mut body_lines = 0;
    while index < lines.len() {
        let content = &text[lines[index].start..lines[index].end];
        if !is_blank(content) {
            if leading_blank(content) <= indent {
                break;
            }
            body_lines += 1;
        }
        index += 1;
    }
    (index, body_lines)
}

fn layout(logical: Vec<LogicalLine>, text_length: usize) -> Result<Vec<Token>, Box<Diagnostic>> {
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

/// Scans the tokens of one physical line, or of one interpolation hole.
struct LineScanner<'a> {
    text: &'a str,
    position: usize,
    end: usize,
}

impl<'a> LineScanner<'a> {
    fn new(text: &'a str, position: usize, end: usize) -> Self {
        Self { text, position, end }
    }

    fn rest(&self) -> &'a str {
        &self.text[self.position..self.end]
    }

    fn peek(&self) -> Option<char> {
        self.rest().chars().next()
    }

    fn error(&self, code: &'static str, length: usize, message: impl Into<String>) -> Box<Diagnostic> {
        reject(code, Span::new(self.position, (self.position + length).min(self.end)), message)
    }

    /// The tokens of a physical line, and the comment or documentation that ends it.
    fn scan_line(&mut self, previous: Option<&Token>) -> Result<(Vec<Token>, LineEnd), Box<Diagnostic>> {
        let mut tokens: Vec<Token> = Vec::new();
        while let Some(character) = self.peek() {
            let start = self.position;
            match character {
                ' ' => self.position += 1,
                '\t' => {
                    return Err(self.error(
                        "H0002",
                        1,
                        "tab characters may appear only inside comments and documentation",
                    ));
                }
                'A'..='Z' | 'a'..='z' | '_' => {
                    let word = self.take_word();
                    if word == "comment" || word == "documentation" {
                        let span = Span::new(start, self.position);
                        let text = self.rest().trim_start_matches(' ').trim_end_matches(' ').to_string();
                        self.position = self.end;
                        let end = if word == "comment" {
                            LineEnd::Comment { word: span, text }
                        } else {
                            LineEnd::Documentation { word: span, text }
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

    /// The tokens of an interpolation hole, up to its closing brace, which is consumed.
    fn scan_hole(&mut self) -> Result<(Vec<Token>, Vec<Token>), Box<Diagnostic>> {
        let mut tokens: Vec<Token> = Vec::new();
        let mut format_at: Option<usize> = None;
        let mut depth: usize = 0;
        loop {
            let Some(character) = self.peek() else {
                return Err(self.error("H0013", 0, "interpolation hole is not closed on this line"));
            };
            let start = self.position;
            match character {
                ' ' => self.position += 1,
                '\t' => {
                    return Err(self.error(
                        "H0002",
                        1,
                        "tab characters may appear only inside comments and documentation",
                    ));
                }
                '}' if depth == 0 => {
                    let format = match format_at {
                        Some(index) => tokens.split_off(index),
                        None => Vec::new(),
                    };
                    if format_at.is_some() && format.is_empty() {
                        return Err(self.error("H0019", 1, "the format specification after 'as' is empty"));
                    }
                    self.position += 1;
                    return Ok((tokens, format));
                }
                'A'..='Z' | 'a'..='z' | '_' => {
                    let word = self.take_word();
                    let kind = classify_word(word);
                    if depth == 0 && format_at.is_none() && kind == TokenKind::Keyword(Keyword::As) {
                        format_at = Some(tokens.len());
                        continue;
                    }
                    tokens.push(Token::new(kind, Span::new(start, self.position)));
                }
                '0'..='9' => {
                    let last = tokens.last();
                    let token = self.scan_number(last)?;
                    tokens.push(token);
                }
                '"' => tokens.push(self.scan_string()?),
                _ => {
                    let token = self.scan_symbol()?;
                    if token.is_symbol(Symbol::OpenParenthesis) || token.is_symbol(Symbol::OpenBracket) {
                        depth += 1;
                    } else if token.is_symbol(Symbol::CloseParenthesis) || token.is_symbol(Symbol::CloseBracket) {
                        depth = depth.saturating_sub(1);
                    }
                    tokens.push(token);
                }
            }
        }
    }

    fn take_word(&mut self) -> &'a str {
        let rest = self.rest();
        let length =
            rest.bytes().position(|byte| !(byte.is_ascii_alphanumeric() || byte == b'_')).unwrap_or(rest.len());
        self.position += length;
        &rest[..length]
    }

    fn scan_symbol(&mut self) -> Result<Token, Box<Diagnostic>> {
        let start = self.position;
        if let Some(symbol) = Symbol::longest_at(self.rest()) {
            self.position += symbol.spelling().len();
            return Ok(Token::new(TokenKind::Symbol(symbol), Span::new(start, self.position)));
        }
        let character = self.peek().expect("scan_symbol is called before the end of the line");
        Err(self.error(
            "H0011",
            character.len_utf8(),
            format!(
                "the character '{}' may appear only in strings, comments and documentation",
                character.escape_default()
            ),
        ))
    }

    /*
        A numeric literal (Sections 2.9.1 and 2.9.2). Immediately after the symbol `.`,
        digits form a decimal literal and never a floating-point literal (Appendix A.1).
        A literal followed directly by a letter or underscore, and a decimal literal other
        than 0 that starts with 0, are H0010.
    */
    fn scan_number(&mut self, previous: Option<&Token>) -> Result<Token, Box<Diagnostic>> {
        let start = self.position;
        let rest = self.rest();
        if previous.is_some_and(|token| token.is_symbol(Symbol::Dot)) {
            let length = rest.bytes().take_while(u8::is_ascii_digit).count();
            self.position += length;
            return Ok(Token::new(TokenKind::Integer(rest[..length].to_string()), Span::new(start, self.position)));
        }
        let (length, is_float) = numeric_literal_length(rest);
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

    fn scan_string(&mut self) -> Result<Token, Box<Diagnostic>> {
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
                    let hole_start = self.position;
                    self.position += 1;
                    let (tokens, format) = self.scan_hole()?;
                    let span = Span::new(hole_start, self.position);
                    if tokens.is_empty() {
                        return Err(reject("H0018", span, "interpolation hole has no expression"));
                    }
                    parts.push(StringPart::Hole(Hole { tokens, format, span }));
                }
                '}' => {
                    return Err(self.error("H0015", 1, "a closing brace in a string must be written as \\}"));
                }
                character if u32::from(character) < 0x20 || u32::from(character) == LARGEST_ASCII => {
                    return Err(self.error(
                        "H0016",
                        1,
                        "control characters in string literals must be written as escapes",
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

    /// An escape sequence of Section 2.9.4.
    fn scan_escape(&mut self) -> Result<char, Box<Diagnostic>> {
        let rest = self.rest();
        let mut characters = rest.chars().skip(1);
        let simple = match characters.next() {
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
            self.position += 2;
            return Ok(character);
        }
        if let Some(digits) = rest.strip_prefix("\\x") {
            let digits = digits.get(..2).filter(|digits| digits.bytes().all(|byte| byte.is_ascii_hexdigit()));
            let value = digits.and_then(|digits| u32::from_str_radix(digits, 16).ok());
            return match value.filter(|value| *value <= LARGEST_ASCII) {
                Some(value) => {
                    self.position += 4;
                    Ok(char::from_u32(value).expect("an ASCII value is a scalar value"))
                }
                None => Err(self.error("H0017", 2, "\\x escapes take two hexadecimal digits from 00 to 7F")),
            };
        }
        if let Some(after) = rest.strip_prefix("\\u{") {
            let digits_length = after.bytes().take_while(u8::is_ascii_hexdigit).count();
            let closed = after.as_bytes().get(digits_length) == Some(&b'}');
            if !(1..=6).contains(&digits_length) || !closed {
                return Err(self.error(
                    "H0017",
                    2,
                    "\\u escapes have the form \\u{hexadecimal digits}, with one to six digits",
                ));
            }
            let value = u32::from_str_radix(&after[..digits_length], 16).expect("validated hexadecimal digits");
            if value > LARGEST_SCALAR_VALUE || SURROGATES.contains(&value) {
                return Err(self.error("H0017", digits_length + 4, "\\u escape is not a Unicode scalar value"));
            }
            self.position += digits_length + 4;
            return Ok(char::from_u32(value).expect("a validated scalar value"));
        }
        let shown = rest.chars().nth(1).map_or_else(String::new, |character| character.to_string());
        Err(self.error("H0017", 1 + shown.len(), format!("unknown escape sequence \\{shown}")))
    }
}

/*
    The length of the numeric literal at the start of `text`, and whether it is a
    floating-point literal: the longest of the forms of Appendix A.1, tried in the order of
    the reference validator: hexadecimal floating point, hexadecimal, octal and binary
    integers, decimal floating point with a point, with an exponent only, then decimal
    integers.
*/
fn numeric_literal_length(text: &str) -> (usize, bool) {
    let bytes = text.as_bytes();
    let digits = |from: usize, valid: fn(&u8) -> bool| -> usize {
        // A run of digits in which single underscores may separate two digits.
        let mut index = from;
        if !bytes.get(index).is_some_and(valid) {
            return 0;
        }
        index += 1;
        loop {
            if bytes.get(index).is_some_and(valid) {
                index += 1;
            } else if bytes.get(index) == Some(&b'_') && bytes.get(index + 1).is_some_and(valid) {
                index += 2;
            } else {
                return index - from;
            }
        }
    };
    let exponent = |from: usize, marker: &[u8]| -> usize {
        if !bytes.get(from).is_some_and(|byte| marker.contains(byte)) {
            return 0;
        }
        let sign = usize::from(matches!(bytes.get(from + 1), Some(b'+' | b'-')));
        let run = bytes[from + 1 + sign..].iter().take_while(|byte| byte.is_ascii_digit()).count();
        if run == 0 { 0 } else { 1 + sign + run }
    };
    if let Some(prefix) = text.get(..2) {
        let based: Option<fn(&u8) -> bool> = match prefix {
            "0x" => Some(u8::is_ascii_hexdigit),
            "0o" => Some(|byte: &u8| (b'0'..=b'7').contains(byte)),
            "0b" => Some(|byte: &u8| *byte == b'0' || *byte == b'1'),
            _ => None,
        };
        if let Some(valid) = based {
            let integer = digits(2, valid);
            if integer > 0 {
                if prefix == "0x" && bytes.get(2 + integer) == Some(&b'.') {
                    let fraction = digits(3 + integer, valid);
                    if fraction > 0 {
                        let power = exponent(3 + integer + fraction, b"p");
                        if power > 0 {
                            return (3 + integer + fraction + power, true);
                        }
                    }
                }
                return (2 + integer, false);
            }
        }
    }
    let integer = digits(0, u8::is_ascii_digit);
    if bytes.get(integer) == Some(&b'.') {
        let fraction = digits(integer + 1, u8::is_ascii_digit);
        if fraction > 0 {
            let power = exponent(integer + 1 + fraction, b"eE");
            return (integer + 1 + fraction + power, true);
        }
    }
    let power = exponent(integer, b"eE");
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

    fn error_code(text: &str) -> &'static str {
        let file = SourceFile::new("test.huros", text);
        tokenize(&file).expect_err("the text is invalid").code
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
    fn numeric_literals() {
        let cases = [
            ("1_000_000", TokenKind::Integer("1_000_000".into())),
            ("0xFF_FF", TokenKind::Integer("0xFF_FF".into())),
            ("0o755", TokenKind::Integer("0o755".into())),
            ("0b1010_0001", TokenKind::Integer("0b1010_0001".into())),
            ("1.5", TokenKind::Float("1.5".into())),
            ("2.0e-3", TokenKind::Float("2.0e-3".into())),
            ("6e23", TokenKind::Float("6e23".into())),
            ("0x1.8p3", TokenKind::Float("0x1.8p3".into())),
            ("0", TokenKind::Integer("0".into())),
        ];
        for (text, expected) in cases {
            assert_eq!(kinds(&format!("{text}\n"))[0], expected, "{text}");
        }
    }

    #[test]
    fn malformed_numbers_are_h0010() {
        for text in ["12x\n", "012\n", "0x\n", "1_\n", "00.5\n", "0_1\n"] {
            assert_eq!(error_code(text), "H0010", "{text:?}");
        }
    }

    #[test]
    fn strings_decode_escapes_and_holes() {
        let kinds = kinds("\"a\\tb\\u{48}\\x41 {count as hex width 8} \\{\"\n");
        let TokenKind::String(parts) = &kinds[0] else { panic!("a string literal") };
        assert_eq!(parts.len(), 3);
        assert_eq!(parts[0], StringPart::Text("a\tbHA ".into()));
        let StringPart::Hole(hole) = &parts[1] else { panic!("a hole") };
        assert_eq!(hole.tokens.len(), 1);
        assert_eq!(hole.format.len(), 3);
        assert_eq!(parts[2], StringPart::Text(" {".into()));
    }

    #[test]
    fn lexical_errors_have_their_codes() {
        let cases = [
            ("function main()\r    pass\n", "H0001"),
            ("function main()\n\tpass\n", "H0002"),
            ("function main()\n      pass\n", "H0003"),
            ("comment\nfunction main()\n", "H0004"),
            ("function main() comment\n    pass\n", "H0004"),
            ("function main()\n    if true\n        pass\n  pass\n", "H0005"),
            ("x = 5 $ 3\n", "H0011"),
            ("x = é\n", "H0011"),
            ("x = \"abc\n", "H0014"),
            ("x = \"a}\"\n", "H0015"),
            ("x = \"a\u{1}\"\n", "H0016"),
            ("x = \"\\q\"\n", "H0017"),
            ("x = \"\\x80\"\n", "H0017"),
            ("x = \"\\u{D800}\"\n", "H0017"),
            ("x = \"{}\"\n", "H0018"),
            ("x = \"{as hex}\"\n", "H0018"),
            ("x = \"{a as}\"\n", "H0019"),
            ("x = \"{a\n", "H0013"),
            ("x = \"{a\"\n", "H0014"),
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
    fn a_comment_inside_brackets_may_be_single_line_or_trailing() {
        let text = "function integer total(integer a, integer b)\n    constant sum = add(\n        a, comment first operand\n        comment a full-line comment inside brackets\n        b\n    )\n    return sum\n";
        assert!(kinds(text).contains(&identifier("sum")));
    }

    #[test]
    fn documentation_becomes_one_token() {
        let text = "documentation\n    Returns the greeting.\n    parameter name the person\nexport function string greet(string name)\n    return name\n";
        let kinds = kinds(text);
        let TokenKind::Documentation(body) = &kinds[0] else { panic!("documentation first") };
        assert_eq!(body, "    Returns the greeting.\n    parameter name the person");
        assert_eq!(kinds[1], TokenKind::Newline);
    }

    #[test]
    fn a_byte_order_mark_and_crlf_line_ends_are_accepted() {
        let kinds = kinds("\u{FEFF}function main()\r\n    pass\r\n");
        assert_eq!(kinds[0], TokenKind::Keyword(Keyword::Function));
        assert!(kinds.contains(&TokenKind::Keyword(Keyword::Pass)));
    }
}
