/*!
    The command line of Section 8.1: one command, its source, and options. Arguments are
    read as the system gives them, so that a path that is not valid UTF-8 can still name a
    source or an output directory; every other argument must be text (decision 0012).
*/

use std::ffi::OsString;
use std::path::PathBuf;

/// The commands of Section 8.1.
pub const COMMANDS: [&str; 11] =
    ["new", "compile", "run", "test", "check", "format", "document", "fetch", "targets", "clean", "languageserver"];

/**
    The commands that stage 0 implements so far; the others are refused (decision 0010),
    so their own options are not read.
*/
pub const IMPLEMENTED_COMMANDS: [&str; 2] = ["compile", "check"];

/// After this word, the arguments of `huros run` belong to the program (Section 8.3).
const PROGRAM_ARGUMENTS: &str = "--";

const OPTION_PREFIX: &[u8] = b"--";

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

/**
    The options of every command (Section 8.1) that change what stage 0 does. `--jobs` and
    `--offline` are validated and change nothing: stage 0 runs one job, which no maximum
    forbids, and never uses the network (decision 0012).
*/
#[derive(Debug, PartialEq, Eq)]
pub struct Global {
    pub color: Color,
    pub quiet: bool,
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

/// The options each implemented command accepts besides the options of every command.
fn command_options(command: &str) -> &'static [&'static str] {
    match command {
        "compile" => &["--output", "--target", "--profile", "--emit", "--report", "--cpu"],
        "check" => &["--report", "--target"],
        _ => &[],
    }
}

fn is_option(word: &OsString) -> bool {
    word.as_encoded_bytes().starts_with(OPTION_PREFIX)
}

/// An argument that must be text, such as a command, an option or a target identifier.
fn text(word: OsString, what: &str) -> Result<String, UsageError> {
    word.into_string().map_err(|word| UsageError(format!("{what} {} is not valid UTF-8", word.to_string_lossy())))
}

/// The next word, which an option needs as its argument.
fn option_argument(option: &str, words: &mut impl Iterator<Item = OsString>) -> Result<OsString, UsageError> {
    words.next().ok_or_else(|| UsageError(format!("the option {option} needs an argument")))
}

impl Arguments {
    pub fn parse(words: impl IntoIterator<Item = OsString>) -> Result<Arguments, UsageError> {
        let mut arguments = Arguments {
            command: None,
            source: None,
            output: None,
            targets: Vec::new(),
            profile: None,
            emit: Vec::new(),
            reports: Vec::new(),
            cpu: None,
            global: Global { color: Color::Auto, quiet: false, locked: false },
            help: false,
            version: false,
        };
        let mut words = words.into_iter();
        while let Some(word) = words.next() {
            if is_option(&word) {
                arguments.option(&text(word, "the option")?, &mut words)?;
            } else if !arguments.positional(word, &mut words)? {
                break;
            }
        }
        Ok(arguments)
    }

    /**
        Reads a word that is not an option: the command, then the source. After a command
        that stage 0 does not implement, the rest of the line is only searched for `--help`,
        and false is returned.
    */
    fn positional(&mut self, word: OsString, rest: &mut impl Iterator<Item = OsString>) -> Result<bool, UsageError> {
        if self.command.is_some() {
            if self.source.is_some() {
                return Err(UsageError(format!("unexpected argument {}", word.to_string_lossy())));
            }
            self.source = Some(PathBuf::from(word));
            return Ok(true);
        }
        let command = text(word, "the command")?;
        if !COMMANDS.contains(&command.as_str()) {
            return Err(UsageError(format!("unknown command {command}; the commands are {}", COMMANDS.join(", "))));
        }
        let implemented = IMPLEMENTED_COMMANDS.contains(&command.as_str());
        self.command = Some(command);
        if !implemented {
            self.help |= rest.take_while(|word| word != PROGRAM_ARGUMENTS).any(|word| word == "--help");
        }
        Ok(implemented)
    }

    /// Reads an option of every command, or an option of the command given.
    fn option(&mut self, option: &str, words: &mut impl Iterator<Item = OsString>) -> Result<(), UsageError> {
        match option {
            "--help" => self.help = true,
            "--version" => self.version = true,
            "--offline" => {}
            "--locked" => self.global.locked = true,
            "--quiet" => self.global.quiet = true,
            "--jobs" => {
                let jobs = text(option_argument(option, words)?, "the value of --jobs")?;
                if !jobs.parse::<usize>().is_ok_and(|jobs| jobs > 0) {
                    return Err(UsageError(format!("--jobs needs a positive number, not {jobs}")));
                }
            }
            "--color" => {
                self.global.color = match text(option_argument(option, words)?, "the value of --color")?.as_str() {
                    "auto" => Color::Auto,
                    "always" => Color::Always,
                    "never" => Color::Never,
                    other => return Err(UsageError(format!("--color takes auto, always or never, not {other}"))),
                };
            }
            _ => {
                let command = self.command.as_deref().unwrap_or("");
                if !command_options(command).contains(&option) {
                    return Err(UsageError(format!(
                        "unknown option {option} for the command {}",
                        if command.is_empty() { "line" } else { command }
                    )));
                }
                let argument = option_argument(option, words)?;
                self.command_option(option, argument)?;
            }
        }
        Ok(())
    }

    /// Reads an option that `command_options` lists for the command, with its argument.
    fn command_option(&mut self, option: &str, argument: OsString) -> Result<(), UsageError> {
        if option == "--output" {
            self.output = Some(PathBuf::from(argument));
            return Ok(());
        }
        let argument = text(argument, &format!("the value of {option}"))?;
        match option {
            "--target" => self.targets.push(argument),
            "--profile" => self.profile = Some(argument),
            "--cpu" => self.cpu = Some(argument),
            "--emit" => {
                let kind = EmitKind::parse(&argument).ok_or_else(|| {
                    UsageError(format!(
                        "--emit takes executable, library, object, assembly, llvm or interface, not {argument}"
                    ))
                })?;
                self.emit.push(kind);
            }
            "--report" => {
                if !REPORTS.contains(&argument.as_str()) {
                    return Err(UsageError(format!("--report takes {}, not {argument}", REPORTS.join(", "))));
                }
                self.reports.push(argument);
            }
            _ => unreachable!("command_options lists only the options handled here"),
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::os::unix::ffi::OsStringExt;

    fn parse(text: &str) -> Result<Arguments, UsageError> {
        Arguments::parse(text.split_whitespace().map(OsString::from))
    }

    /// A word that is not valid UTF-8: `h`, the byte FF, then `i.huros`.
    fn invalid_word() -> OsString {
        OsString::from_vec(b"h\xFFi.huros".to_vec())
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
        let arguments = parse("--quiet check hello.huros --color never --jobs 2 --offline --locked").expect("valid");
        assert!(arguments.global.quiet);
        assert!(arguments.global.locked);
        assert_eq!(arguments.global.color, Color::Never);
    }

    #[test]
    fn stops_at_a_command_that_stage_0_does_not_implement() {
        let arguments = parse("--quiet run --profile release -- --port 8080").expect("valid");
        assert_eq!(arguments.command.as_deref(), Some("run"));
        assert!(arguments.global.quiet);
        assert_eq!(arguments.profile, None);
        assert!(!arguments.help);
    }

    #[test]
    fn finds_help_after_a_command_that_stage_0_does_not_implement() {
        assert!(parse("run --profile release --help").expect("valid").help);
        assert!(!parse("run -- --help").expect("valid").help);
        assert!(parse("check --help").expect("valid").help);
    }

    #[test]
    fn keeps_paths_that_are_not_text() {
        let arguments = Arguments::parse(["compile".into(), invalid_word(), "--output".into(), invalid_word()])
            .expect("paths may hold any bytes");
        assert_eq!(arguments.source, Some(PathBuf::from(invalid_word())));
        assert_eq!(arguments.output, Some(PathBuf::from(invalid_word())));
    }

    #[test]
    fn rejects_text_arguments_that_are_not_text() {
        for words in [
            vec![invalid_word()],
            vec!["compile".into(), "--target".into(), invalid_word()],
            vec!["compile".into(), "--profile".into(), invalid_word()],
            vec!["check".into(), "--color".into(), invalid_word()],
            vec!["check".into(), OsString::from_vec(b"--\xFF".to_vec())],
        ] {
            assert!(Arguments::parse(words.clone()).is_err(), "{words:?}");
        }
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
            "compile --jobs many",
            "compile --color blue",
        ] {
            assert!(parse(text).is_err(), "{text}");
        }
    }
}
