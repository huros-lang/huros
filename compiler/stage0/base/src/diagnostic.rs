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

/// Markers under one source line: a span on that line and the text after it.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Label {
    pub span: Span,
    pub text: String,
}

impl Label {
    pub fn new(span: Span, text: impl Into<String>) -> Self {
        Self { span, text: text.into() }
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
    pub fn with_why(mut self, why: impl Into<String>) -> Self {
        self.why = Some(why.into());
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
    the source line, then a marker line with one caret per Unicode scalar value of the span
    and the label text after it (erratum E14). A span that continues past the end of its
    first line is marked to the end of that line.
*/
fn render_label(label: &Label, file: &SourceFile) -> String {
    let line = file.position(label.span.start).line;
    let source = file.line_text(line);
    let line_start = file.line_start(line).unwrap_or(0);
    let start = label.span.start.saturating_sub(line_start).min(source.len());
    let end = label.span.end.saturating_sub(line_start).clamp(start, source.len());
    let before = " ".repeat(source[..start].chars().count());
    let markers = "^".repeat(source[start..end].chars().count().max(1));
    let gutter = " ".repeat(LINE_NUMBER_WIDTH);
    format!("{line:>LINE_NUMBER_WIDTH$} | {source}\n{gutter} | {before}{markers} {}", label.text)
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
        let diagnostic =
            Diagnostic::error("H0402", span_of(&file, 10, 13, 6), "cannot edit scores while it is held for reading")
                .with_label(Label::new(
                    span_of(&file, 8, 18, 6),
                    "held for reading by this loop, which ends after line 10",
                ))
                .with_label(Label::new(
                    span_of(&file, 10, 13, 6),
                    "edit needed here: append takes its first parameter in edit mode",
                ))
                .with_why("appending may move the elements of scores, and score refers to one of them")
                .with_help("collect the new values in another list and append them after the loop");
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
    fn renders_a_bare_diagnostic() {
        let file = SourceFile::new("a.huros", "function main()\n\tprint(1)\n");
        let diagnostic = Diagnostic::error("H0002", span_of(&file, 2, 1, 1), "a tab character in indentation");
        assert_eq!(
            diagnostic.render(&file),
            "error H0002 in a.huros at line 2, column 1\n  a tab character in indentation"
        );
    }

    #[test]
    fn renders_a_why_or_a_help_line_without_the_other() {
        let file = SourceFile::new("a.huros", "function main()\n    x()\n");
        let diagnostic = || Diagnostic::error("H0201", span_of(&file, 2, 5, 1), "x is not declared");
        let header = "error H0201 in a.huros at line 2, column 5\n  x is not declared";
        assert_eq!(diagnostic().with_why("a reason").render(&file), format!("{header}\n\n  why: a reason"));
        assert_eq!(diagnostic().with_help("a repair").render(&file), format!("{header}\n\n  help: a repair"));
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
