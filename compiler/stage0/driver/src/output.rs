/*!
    Writing to standard output and standard error (decision 0012). Every write can fail, for
    example when the reader of a pipe has gone, and a failure is an internal error of the
    driver, exit status 4, never a panic.
*/

use std::fmt;
use std::io::{self, Write};

/// A write to standard output or standard error that failed.
#[derive(Debug)]
pub struct WriteFailure {
    stream: &'static str,
    error: io::Error,
}

impl fmt::Display for WriteFailure {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(formatter, "cannot write to {}: {}", self.stream, self.error)
    }
}

fn write_line(mut stream: impl Write, name: &'static str, text: &str) -> Result<(), WriteFailure> {
    writeln!(stream, "{text}").and_then(|()| stream.flush()).map_err(|error| WriteFailure { stream: name, error })
}

/// Writes a line of text to standard output.
pub fn print(text: &str) -> Result<(), WriteFailure> {
    write_line(io::stdout().lock(), "standard output", text)
}

/// Writes a line of text to standard error.
pub fn print_error(text: &str) -> Result<(), WriteFailure> {
    write_line(io::stderr().lock(), "standard error", text)
}
