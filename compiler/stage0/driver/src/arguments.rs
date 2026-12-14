//! The command line of Section 8.1: one command, its source, and options.

use std::path::PathBuf;

/// The commands of Section 8.1.
pub const COMMANDS: [&str; 11] =
    ["new", "compile", "run", "test", "check", "format", "document", "fetch", "targets", "clean", "languageserver"];

/// Kinds of output of `--emit` (Section 8.2).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum EmitKind {
    Executable,
    Library,
    Object,
    Assembly,
    Llvm,
    Interface,
}

impl EmitKind {
    fn parse(word: &str) -> Option<Self> {
        Some(match word {
            "executable" => EmitKind::Executable,
            "library" => EmitKind::Library,
            "object" => EmitKind::Object,
            "assembly" => EmitKind::Assembly,
            "llvm" => EmitKind::Llvm,
            "interface" => EmitKind::Interface,
            _ => return None,
        })
    }
}

/// `--color` (Section 8.1).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Color {
    Auto,
    Always,
    Never,
}

/// The options of every command (Section 8.1).
#[derive(Debug, PartialEq, Eq)]
pub struct Global {
    pub color: Color,
    pub quiet: bool,
    pub jobs: Option<usize>,
    pub offline: bool,
    pub locked: bool,
}

/// The parsed command line.
#[derive(Debug, PartialEq, Eq)]
pub struct Arguments {
    pub command: Option<String>,
    pub source: Option<PathBuf>,
    pub output: Option<PathBuf>,
    pub targets: Vec<String>,
    pub profile: Option<String>,
    pub emit: Vec<EmitKind>,
    pub reports: Vec<String>,
    pub cpu: Option<String>,
    pub global: Global,
    pub help: bool,
    pub version: bool,
}

/// A command line that Section 8.1 does not allow, which is exit status 2 (Section 8.8).
#[derive(Debug, PartialEq, Eq)]
pub struct UsageError(pub String);

const REPORTS: [&str; 4] = ["checks", "unchecked", "layout", "timings"];

/**
    The commands that stage 0 implements so far; the others are refused (decision 0010),
    so their own options are not read.
*/
pub const IMPLEMENTED_COMMANDS: [&str; 2] = ["compile", "check"];

/// The options each implemented command accepts besides the options of every command.
fn command_options(command: &str) -> &'static [&'static str] {
    match command {
        "compile" => &["--output", "--target", "--profile", "--emit", "--report", "--cpu"],
        "check" => &["--report", "--target"],
        _ => &[],
    }
}

impl Arguments {
    pub fn parse(words: impl IntoIterator<Item = String>) -> Result<Arguments, UsageError> {
        let mut arguments = Arguments {
            command: None,
            source: None,
            output: None,
            targets: Vec::new(),
            profile: None,
            emit: Vec::new(),
            reports: Vec::new(),
            cpu: None,
            global: Global { color: Color::Auto, quiet: false, jobs: None, offline: false, locked: false },
            help: false,
            version: false,
        };
        let mut words = words.into_iter();
        while let Some(word) = words.next() {
            if !word.starts_with("--") {
                if arguments.command.is_none() {
                    if !COMMANDS.contains(&word.as_str()) {
                        return Err(UsageError(format!(
                            "unknown command {word}; the commands are {}",
                            COMMANDS.join(", ")
                        )));
                    }
                    let implemented = IMPLEMENTED_COMMANDS.contains(&word.as_str());
                    arguments.command = Some(word);
                    if !implemented {
                        break;
                    }
                } else if arguments.source.is_none() {
                    arguments.source = Some(PathBuf::from(word));
                } else {
                    return Err(UsageError(format!("unexpected argument {word}")));
                }
                continue;
            }
            let mut value =
                |option: &str| words.next().ok_or_else(|| UsageError(format!("the option {option} needs an argument")));
            match word.as_str() {
                "--help" => arguments.help = true,
                "--version" => arguments.version = true,
                "--offline" => arguments.global.offline = true,
                "--locked" => arguments.global.locked = true,
                "--quiet" => arguments.global.quiet = true,
                "--jobs" => {
                    let text = value("--jobs")?;
                    let jobs = text.parse::<usize>().ok().filter(|jobs| *jobs > 0);
                    arguments.global.jobs =
                        Some(jobs.ok_or_else(|| UsageError(format!("--jobs needs a positive number, not {text}")))?);
                }
                "--color" => {
                    arguments.global.color = match value("--color")?.as_str() {
                        "auto" => Color::Auto,
                        "always" => Color::Always,
                        "never" => Color::Never,
                        other => return Err(UsageError(format!("--color takes auto, always or never, not {other}"))),
                    };
                }
                option => {
                    let command = arguments.command.as_deref().unwrap_or("");
                    if !command_options(command).contains(&option) {
                        return Err(UsageError(format!(
                            "unknown option {option} for the command {}",
                            if command.is_empty() { "line" } else { command }
                        )));
                    }
                    match option {
                        "--output" => arguments.output = Some(PathBuf::from(value(option)?)),
                        "--target" => arguments.targets.push(value(option)?),
                        "--profile" => arguments.profile = Some(value(option)?),
                        "--cpu" => arguments.cpu = Some(value(option)?),
                        "--emit" => {
                            let kind = value(option)?;
                            arguments.emit.push(EmitKind::parse(&kind).ok_or_else(|| {
                                UsageError(format!(
                                    "--emit takes executable, library, object, assembly, llvm or interface, not {kind}"
                                ))
                            })?);
                        }
                        "--report" => {
                            let report = value(option)?;
                            if !REPORTS.contains(&report.as_str()) {
                                return Err(UsageError(format!("--report takes {}, not {report}", REPORTS.join(", "))));
                            }
                            arguments.reports.push(report);
                        }
                        _ => unreachable!("command_options lists only the options handled here"),
                    }
                }
            }
        }
        Ok(arguments)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn parse(text: &str) -> Result<Arguments, UsageError> {
        Arguments::parse(text.split_whitespace().map(String::from))
    }

    #[test]
    fn parses_the_examples_of_section_8_2() {
        let arguments = parse("compile source/main.huros --output build").expect("valid");
        assert_eq!(arguments.command.as_deref(), Some("compile"));
        assert_eq!(arguments.source, Some(PathBuf::from("source/main.huros")));
        assert_eq!(arguments.output, Some(PathBuf::from("build")));
        let arguments =
            parse("compile --target thumbv7em-none-eabihf --profile small --emit executable --emit assembly")
                .expect("valid");
        assert_eq!(arguments.targets, ["thumbv7em-none-eabihf"]);
        assert_eq!(arguments.emit, [EmitKind::Executable, EmitKind::Assembly]);
        let arguments = parse("compile --report checks --report unchecked").expect("valid");
        assert_eq!(arguments.reports, ["checks", "unchecked"]);
    }

    #[test]
    fn options_of_every_command_go_anywhere() {
        let arguments = parse("--quiet check hello.huros --color never --jobs 2").expect("valid");
        assert!(arguments.global.quiet);
        assert_eq!(arguments.global.color, Color::Never);
        assert_eq!(arguments.global.jobs, Some(2));
    }

    #[test]
    fn stops_at_a_command_that_stage_0_does_not_implement() {
        let arguments = parse("--quiet run --profile release -- --port 8080").expect("valid");
        assert_eq!(arguments.command.as_deref(), Some("run"));
        assert!(arguments.global.quiet);
        assert_eq!(arguments.profile, None);
    }

    #[test]
    fn rejects_invalid_command_lines() {
        for text in [
            "build",
            "compile --output",
            "check --output build",
            "compile --emit binary",
            "compile --report everything",
            "compile one.huros two.huros",
            "compile --jobs 0",
            "compile --color blue",
        ] {
            assert!(parse(text).is_err(), "{text}");
        }
    }
}
