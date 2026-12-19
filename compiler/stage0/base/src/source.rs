/*!
    Source files and positions.

    Offsets are byte offsets into the text of a file after its byte order mark, if any, has
    been removed (Section 2.1). Line and column numbers count from 1, and a column counts
    Unicode scalar values (erratum E14).
*/

use std::fmt;

/// A half-open range of byte offsets in one source file.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct Span {
    pub start: usize,
    pub end: usize,
}

impl Span {
    pub fn new(start: usize, end: usize) -> Self {
        debug_assert!(start <= end, "a span ends before it starts");
        Self { start, end }
    }

    /// The smallest span that covers both spans.
    #[must_use]
    pub fn to(self, other: Span) -> Span {
        Span::new(self.start.min(other.start), self.end.max(other.end))
    }
}

/// A line and a column, both counted from 1.
#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord)]
pub struct Position {
    pub line: usize,
    pub column: usize,
}

impl fmt::Display for Position {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(formatter, "line {}, column {}", self.line, self.column)
    }
}

/// A source file may start with a byte order mark, which is ignored (Section 2.1).
const BYTE_ORDER_MARK: &str = "\u{FEFF}";

/**
    A source file whose bytes are not valid UTF-8 (erratum E17): the file decoded with
    U+FFFD in place of each invalid sequence, which diagnostics show, and the offset in its
    text of the first byte that does not begin or continue a valid sequence.
*/
#[derive(Debug)]
pub struct InvalidEncoding {
    pub file: SourceFile,
    pub offset: usize,
}

/// The text of one source file, with the name that diagnostics show for it.
#[derive(Debug)]
pub struct SourceFile {
    name: String,
    text: String,
    line_starts: Vec<usize>,
}

impl SourceFile {
    /**
        Creates a source file. `name` is the file's path as diagnostics show it, relative
        to the directory that holds the module files (the source root of a single-file
        program, Section 8.1).
    */
    pub fn new(name: impl Into<String>, text: impl Into<String>) -> Self {
        let mut text = text.into();
        if text.starts_with(BYTE_ORDER_MARK) {
            text.drain(..BYTE_ORDER_MARK.len());
        }
        let line_starts = std::iter::once(0).chain(text.match_indices('\n').map(|(offset, _)| offset + 1)).collect();
        Self { name: name.into(), text, line_starts }
    }

    /**
        Decodes the bytes of a source file. Offsets, here and in every diagnostic, count
        from after a byte order mark at the start, which is ignored (Section 2.1).
    */
    pub fn from_bytes(name: impl Into<String>, bytes: Vec<u8>) -> Result<Self, InvalidEncoding> {
        match String::from_utf8(bytes) {
            Ok(text) => Ok(Self::new(name, text)),
            Err(error) => {
                let valid = error.utf8_error().valid_up_to();
                let bytes = error.into_bytes();
                let ignored = if bytes.starts_with(BYTE_ORDER_MARK.as_bytes()) { BYTE_ORDER_MARK.len() } else { 0 };
                let file = Self::new(name, String::from_utf8_lossy(&bytes).into_owned());
                Err(InvalidEncoding { file, offset: valid - ignored })
            }
        }
    }

    pub fn name(&self) -> &str {
        &self.name
    }

    pub fn text(&self) -> &str {
        &self.text
    }

    /// The line and column of a byte offset, which must lie on a character boundary.
    pub fn position(&self, offset: usize) -> Position {
        let index = match self.line_starts.binary_search(&offset) {
            Ok(index) => index,
            Err(insertion) => insertion - 1,
        };
        let start = self.line_starts[index];
        let column = self.text[start..offset].chars().count() + 1;
        Position { line: index + 1, column }
    }

    /// The byte offset where a line, counted from 1, starts.
    pub fn line_start(&self, line: usize) -> Option<usize> {
        line.checked_sub(1).and_then(|index| self.line_starts.get(index).copied())
    }

    /// The text of a line, counted from 1, without its line end.
    pub fn line_text(&self, line: usize) -> &str {
        let Some(start) = self.line_start(line) else {
            return "";
        };
        let end = self.line_starts.get(line).map_or(self.text.len(), |next| next - 1);
        self.text[start..end].strip_suffix('\r').unwrap_or(&self.text[start..end])
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn positions_count_from_one() {
        let file = SourceFile::new("a.huros", "ab\ncd\n");
        assert_eq!(file.position(0), Position { line: 1, column: 1 });
        assert_eq!(file.position(1), Position { line: 1, column: 2 });
        assert_eq!(file.position(3), Position { line: 2, column: 1 });
        assert_eq!(file.position(6), Position { line: 3, column: 1 });
    }

    #[test]
    fn columns_count_unicode_scalar_values() {
        let file = SourceFile::new("a.huros", "x = \"ñü\" + y\n");
        let offset = file.text().find('+').expect("the plus sign is present");
        assert_eq!(file.position(offset), Position { line: 1, column: 10 });
    }

    #[test]
    fn the_byte_order_mark_is_ignored() {
        let file = SourceFile::new("a.huros", "\u{FEFF}function main()\n");
        assert_eq!(file.text(), "function main()\n");
        assert_eq!(file.position(0), Position { line: 1, column: 1 });
    }

    #[test]
    fn line_text_drops_the_line_end() {
        let file = SourceFile::new("a.huros", "one\r\ntwo\nthree");
        assert_eq!(file.line_text(1), "one");
        assert_eq!(file.line_text(2), "two");
        assert_eq!(file.line_text(3), "three");
        assert_eq!(file.line_text(4), "");
    }

    fn invalid_position(bytes: &[u8]) -> Position {
        let invalid = SourceFile::from_bytes("a.huros", bytes.to_vec()).expect_err("the bytes are not UTF-8");
        invalid.file.position(invalid.offset)
    }

    #[test]
    fn decodes_valid_bytes_with_or_without_a_byte_order_mark() {
        let file = SourceFile::from_bytes("a.huros", b"\xEF\xBB\xBFab\n".to_vec()).expect("valid UTF-8");
        assert_eq!(file.text(), "ab\n");
    }

    #[test]
    fn locates_the_first_invalid_byte_after_a_byte_order_mark() {
        assert_eq!(invalid_position(b"ab\xFF\n"), Position { line: 1, column: 3 });
        assert_eq!(invalid_position(b"\xEF\xBB\xBFab\xFF\n"), Position { line: 1, column: 3 });
        assert_eq!(invalid_position(b"\xEF\xBB\xBF\xFF\n"), Position { line: 1, column: 1 });
        assert_eq!(invalid_position(b"\xFF"), Position { line: 1, column: 1 });
        let program = b"\xEF\xBB\xBFfunction main()\n    print(\"\xC3\xA9a\xFFb\")\n";
        assert_eq!(invalid_position(program), Position { line: 2, column: 14 });
        assert_eq!(invalid_position(&program[3..]), Position { line: 2, column: 14 });
    }
}
