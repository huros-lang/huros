/*!
    Diagnostics in the format of Section 8.13, and the refusal of constructs that stage 0
    does not implement yet (decision 0010).
*/

use crate::TOOLCHAIN_VERSION;
use crate::source::{SourceFile, Span};
use std::fmt::Write as _;

/**
    Width of the right-aligned line number in front of each source line, as in the
    examples of Section 5.12: "   8 |".
*/
const LINE_NUMBER_WIDTH: usize = 4;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Severity {
    Error,
    Warning,
}

impl Severity {
    fn word(self) -> &'static str {
        match self {
            Severity::Error => "error",
            Severity::Warning => "warning",
        }
    }
}

/// Markers under one source line: one or more spans on that line and the text after them.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Label {
    pub spans: Vec<Span>,
    pub text: String,
}

impl Label {
    pub fn new(span: Span, text: impl Into<String>) -> Self {
        Self { spans: vec![span], text: text.into() }
    }
}

/**
    A diagnostic: a code, a position, a message, and optionally labelled source lines and
    `why` and `help` lines.
*/
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Diagnostic {
    pub severity: Severity,
    pub code: &'static str,
    pub span: Span,
    pub message: String,
    pub labels: Vec<Label>,
    pub why: Option<String>,
    pub help: Option<String>,
}

impl Diagnostic {
    pub fn error(code: &'static str, span: Span, message: impl Into<String>) -> Self {
        Self::new(Severity::Error, code, span, message)
    }

    pub fn warning(code: &'static str, span: Span, message: impl Into<String>) -> Self {
        Self::new(Severity::Warning, code, span, message)
    }

    fn new(severity: Severity, code: &'static str, span: Span, message: impl Into<String>) -> Self {
        Self { severity, code, span, message: message.into(), labels: Vec::new(), why: None, help: None }
    }

    #[must_use]
    pub fn with_label(mut self, label: Label) -> Self {
        self.labels.push(label);
        self
    }

    #[must_use]
    pub fn with_help(mut self, help: impl Into<String>) -> Self {
        self.help = Some(help.into());
        self
    }

    /**
        Renders the diagnostic as Section 8.13 and the examples of Section 5.12 show it:
        the header line, the message indented by two spaces, then, after a blank line,
        each labelled source line with a marker line under it, and, after another blank
        line, the why and help lines. Every line ends with a line feed except the last.
    */
    pub fn render(&self, file: &SourceFile) -> String {
        let position = file.position(self.span.start);
        let mut text = format!(
            "{} {} in {} at line {}, column {}\n  {}",
            self.severity.word(),
            self.code,
            file.name(),
            position.line,
            position.column,
            self.message
        );
        if !self.labels.is_empty() {
            text.push('\n');
            for label in &self.labels {
                text.push('\n');
                text.push_str(&render_label(label, file));
            }
        }
        if self.why.is_some() || self.help.is_some() {
            text.push('\n');
            for (word, line) in [("why", &self.why), ("help", &self.help)] {
                if let Some(line) = line {
                    let _ = write!(text, "\n  {word}: {line}");
                }
            }
        }
        text
    }
}

/**
    A labelled source line: the line number right-aligned in four characters, " | " and
    the source line, then a marker line with one caret per Unicode scalar value of each
    span and the label text after the last span (erratum E14). A span that continues past
    the end of its first line is marked to the end of that line.
*/
fn render_label(label: &Label, file: &SourceFile) -> String {
    let first = label.spans.iter().map(|span| span.start).min().unwrap_or(0);
    let line = file.position(first).line;
    let source = file.line_text(line);
    let line_start = file.line_start(line).unwrap_or(0);
    let mut markers = String::new();
    let mut spans = label.spans.clone();
    spans.sort();
    let mut cursor = 0;
    for span in spans {
        let start = span.start.saturating_sub(line_start).min(source.len());
        let end = span.end.saturating_sub(line_start).clamp(start, source.len());
        let before = source[..start].chars().count();
        let width = source[start..end].chars().count().max(1);
        markers.push_str(&" ".repeat(before.saturating_sub(cursor)));
        markers.push_str(&"^".repeat(width));
        cursor = before + width;
    }
    let gutter = " ".repeat(LINE_NUMBER_WIDTH);
    format!("{line:>LINE_NUMBER_WIDTH$} | {source}\n{gutter} | {markers} {}", label.text)
}

/**
    The message of exit status 4, which identifies the compiler version and the phase
    (Section 8.8, decision 0010).
*/
pub fn internal_error(phase: &str, message: &str) -> String {
    format!("internal error in huros {TOOLCHAIN_VERSION} stage 0, phase {phase}: {message}")
}

/// A construct that stage 0 does not implement yet (decision 0010).
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Limitation {
    pub phase: &'static str,
    pub construct: String,
    pub span: Option<Span>,
}

impl Limitation {
    pub fn new(phase: &'static str, construct: impl Into<String>, span: Option<Span>) -> Self {
        Self { phase, construct: construct.into(), span }
    }

    pub fn render(&self, file: Option<&SourceFile>) -> String {
        let mut text = internal_error(self.phase, &format!("{} is not implemented yet", self.construct));
        if let (Some(file), Some(span)) = (file, self.span) {
            let position = file.position(span.start);
            let _ = write!(text, "\n  in {} at {position}", file.name());
        }
        text
    }
}

/// Why a phase stopped.
#[derive(Clone, Debug, PartialEq, Eq)]
pub enum Failure {
    /// The program breaks a rule of the specification; the diagnostics say which.
    Rejected(Vec<Diagnostic>),
    /// The program uses a construct that stage 0 does not implement yet.
    NotImplemented(Limitation),
}

impl From<Diagnostic> for Failure {
    fn from(diagnostic: Diagnostic) -> Self {
        Failure::Rejected(vec![diagnostic])
    }
}

impl From<Box<Diagnostic>> for Failure {
    fn from(diagnostic: Box<Diagnostic>) -> Self {
        Failure::Rejected(vec![*diagnostic])
    }
}

impl From<Limitation> for Failure {
    fn from(limitation: Limitation) -> Self {
        Failure::NotImplemented(limitation)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const SCORES: &str = "import memory
from collections import list

function main()
    variable scores = list of integer (memory.heap)
    scores.append(10)
    scores.append(3)
    for score in scores
        if score > 5
            scores.append(score)
";

    fn span_of(file: &SourceFile, line: usize, column: usize, length: usize) -> Span {
        let start = file.line_start(line).expect("the line exists") + column - 1;
        Span::new(start, start + length)
    }

    /// The first worked example of Section 5.12, rendered byte for byte.
    #[test]
    fn renders_the_iterator_example_of_section_5_12() {
        let file = SourceFile::new("scores.huros", SCORES);
        let mut diagnostic =
            Diagnostic::error("H0402", span_of(&file, 10, 13, 6), "cannot edit scores while it is held for reading")
                .with_label(Label::new(
                    span_of(&file, 8, 18, 6),
                    "held for reading by this loop, which ends after line 10",
                ))
                .with_label(Label::new(
                    span_of(&file, 10, 13, 6),
                    "edit needed here: append takes its first parameter in edit mode",
                ))
                .with_help("collect the new values in another list and append them after the loop");
        diagnostic.why = Some("appending may move the elements of scores, and score refers to one of them".into());
        let expected = "error H0402 in scores.huros at line 10, column 13
  cannot edit scores while it is held for reading

   8 |     for score in scores
     |                  ^^^^^^ held for reading by this loop, which ends after line 10
  10 |             scores.append(score)
     |             ^^^^^^ edit needed here: append takes its first parameter in edit mode

  why: appending may move the elements of scores, and score refers to one of them
  help: collect the new values in another list and append them after the loop";
        assert_eq!(diagnostic.render(&file), expected);
    }

    #[test]
    fn renders_two_spans_on_one_line() {
        let file = SourceFile::new("exchange.huros", "x\n\n\n\n\n\n    exchange(edit values[i], edit values[j])\n");
        let diagnostic =
            Diagnostic::error("H0404", span_of(&file, 7, 30, 14), "values[i] and values[j] may be the same element")
                .with_label(Label {
                    spans: vec![span_of(&file, 7, 14, 14), span_of(&file, 7, 30, 14)],
                    text: "both passed for editing to one call".into(),
                });
        let expected = "error H0404 in exchange.huros at line 7, column 30
  values[i] and values[j] may be the same element

   7 |     exchange(edit values[i], edit values[j])
     |              ^^^^^^^^^^^^^^  ^^^^^^^^^^^^^^ both passed for editing to one call";
        assert_eq!(diagnostic.render(&file), expected);
    }

    #[test]
    fn renders_a_bare_diagnostic() {
        let file = SourceFile::new("a.huros", "function main()\n\tprint(1)\n");
        let diagnostic = Diagnostic::error("H0002", span_of(&file, 2, 1, 1), "a tab character in indentation");
        assert_eq!(
            diagnostic.render(&file),
            "error H0002 in a.huros at line 2, column 1\n  a tab character in indentation"
        );
    }

    #[test]
    fn renders_an_internal_error() {
        assert_eq!(
            internal_error("linker", "ld.lld failed"),
            "internal error in huros 0.1.0 stage 0, phase linker: ld.lld failed"
        );
    }

    #[test]
    fn renders_a_limitation() {
        let file = SourceFile::new("a.huros", "function main()\n    x\n");
        let limitation = Limitation::new("parser", "an import line", Some(span_of(&file, 2, 5, 1)));
        assert_eq!(
            limitation.render(Some(&file)),
            "internal error in huros 0.1.0 stage 0, phase parser: an import line is not implemented yet\n  in a.huros at line 2, column 5"
        );
    }
}
