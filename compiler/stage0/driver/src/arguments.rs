/*!
    The command line of Section 8.1: one command, its operands, and options. Arguments are
    read as the system gives them, so that a path that is not valid UTF-8 can still name a
    source or an output directory; every other argument must be text. The grammar of every
    command of Sections 8.1 to 8.7 is checked, for the commands that stage 0 does not
    implement as well, so that an invalid command line is exit status 2 before anything is
    refused (decision 0012).
*/

use std::ffi::OsString;
use std::iter::Peekable;
use std::path::PathBuf;

/// The commands of Section 8.1.
pub const COMMANDS: [&str; 11] =
    ["new", "compile", "run", "test", "check", "format", "document", "fetch", "targets", "clean", "languageserver"];

/// The commands that stage 0 implements so far; the others are refused (decision 0010).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Implemented {
    Compile,
    Check,
}

impl Implemented {
    pub const ALL: [Implemented; 2] = [Implemented::Compile, Implemented::Check];

    pub fn name(self) -> &'static str {
        match self {
            Implemented::Compile => "compile",
            Implemented::Check => "check",
        }
    }

    /// The implemented command of this name, or nothing when stage 0 does not implement it.
    pub fn named(command: &str) -> Option<Self> {
        Self::ALL.into_iter().find(|implemented| implemented.name() == command)
    }
}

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
    `--offline` are checked and change nothing: stage 0 runs one job, which no maximum
    forbids, and never uses the network (decision 0012).
*/
#[derive(Debug, PartialEq, Eq)]
pub struct Global {
    pub color: Color,
    pub quiet: bool,
    pub locked: bool,
}

/**
    The parsed command line: what stage 0 uses of it. The options of the commands that stage
    0 does not implement are checked and not kept.
*/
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
const DOCUMENTATION_SETTINGS: [&str; 2] = ["on", "off"];

/// How an option takes its argument.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Takes {
    /// No argument: the option is a flag.
    Nothing,
    /// The next word.
    Word,
    /// The next word when there is one and it is not an option, as for `--update` (Section 8.7).
    OptionalWord,
}

/// An option of a command (Sections 8.1 to 8.7).
#[derive(Debug)]
struct OptionSyntax {
    name: &'static str,
    takes: Takes,
    /// Whether the option's table says that it may be repeated; any other is given once.
    repeatable: bool,
}

const fn option(name: &'static str, takes: Takes, repeatable: bool) -> OptionSyntax {
    OptionSyntax { name, takes, repeatable }
}

/// What a command takes besides options (Section 8.1).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Operands {
    Nothing,
    /// At most one source: a `.huros` file or a directory with a manifest.
    Source,
    /// Exactly one name, of the package to create.
    Name,
    /// Any number of files and directories.
    Paths,
}

/// The operands and options of one command.
#[derive(Debug)]
struct CommandSyntax {
    name: &'static str,
    operands: Operands,
    options: &'static [OptionSyntax],
}

/// The options of every command (Section 8.1).
const GLOBAL_OPTIONS: [OptionSyntax; 7] = [
    option("--help", Takes::Nothing, false),
    option("--version", Takes::Nothing, false),
    option("--jobs", Takes::Word, false),
    option("--offline", Takes::Nothing, false),
    option("--locked", Takes::Nothing, false),
    option("--color", Takes::Word, false),
    option("--quiet", Takes::Nothing, false),
];

/// The operands and options of each command, from its section of Chapter 8.
const COMMAND_SYNTAX: [CommandSyntax; 11] = [
    CommandSyntax { name: "new", operands: Operands::Name, options: &[option("--library", Takes::Nothing, false)] },
    CommandSyntax {
        name: "compile",
        operands: Operands::Source,
        options: &[
            option("--output", Takes::Word, false),
            option("--target", Takes::Word, true),
            option("--profile", Takes::Word, false),
            option("--emit", Takes::Word, true),
            option("--report", Takes::Word, true),
            option("--cpu", Takes::Word, false),
        ],
    },
    CommandSyntax {
        name: "run",
        operands: Operands::Source,
        options: &[
            option("--output", Takes::Word, false),
            option("--profile", Takes::Word, false),
            option("--report", Takes::Word, true),
            option("--cpu", Takes::Word, false),
        ],
    },
    CommandSyntax {
        name: "test",
        operands: Operands::Source,
        options: &[
            option("--filter", Takes::Word, false),
            option("--target", Takes::Word, false),
            option("--profile", Takes::Word, false),
            option("--documentation", Takes::Word, false),
        ],
    },
    CommandSyntax {
        name: "check",
        operands: Operands::Source,
        options: &[option("--report", Takes::Word, true), option("--target", Takes::Word, true)],
    },
    CommandSyntax {
        name: "format",
        operands: Operands::Paths,
        options: &[option("--check", Takes::Nothing, false), option("--canonical", Takes::Nothing, false)],
    },
    CommandSyntax { name: "document", operands: Operands::Source, options: &[option("--output", Takes::Word, false)] },
    CommandSyntax {
        name: "fetch",
        operands: Operands::Nothing,
        options: &[option("--vendor", Takes::Nothing, false), option("--update", Takes::OptionalWord, false)],
    },
    CommandSyntax { name: "targets", operands: Operands::Nothing, options: &[] },
    CommandSyntax { name: "clean", operands: Operands::Source, options: &[] },
    CommandSyntax { name: "languageserver", operands: Operands::Nothing, options: &[] },
];

fn command_syntax(command: &str) -> Option<&'static CommandSyntax> {
    COMMAND_SYNTAX.iter().find(|syntax| syntax.name == command)
}

/// What a command of Section 8.1 takes besides options; `None` for a word that is not a command.
pub fn operands(command: &str) -> Option<Operands> {
    command_syntax(command).map(|syntax| syntax.operands)
}

/// The names of the options of a command, for the help module's test of its usages.
#[cfg(test)]
pub(crate) fn option_names(command: &str) -> Vec<&'static str> {
    command_syntax(command).map_or_default(|syntax| syntax.options.iter().map(|option| option.name).collect())
}

/// The names of the options that a command accepts more than once, for the same test.
#[cfg(test)]
pub(crate) fn repeatable_option_names(command: &str) -> Vec<&'static str> {
    command_syntax(command).map_or_default(|syntax| {
        syntax.options.iter().filter(|option| option.repeatable).map(|option| option.name).collect()
    })
}

fn is_option(word: &OsString) -> bool {
    word.as_encoded_bytes().starts_with(OPTION_PREFIX)
}

/// Decimal digits of any number, not all of them zero.
fn is_positive_number(word: &str) -> bool {
    word.bytes().all(|byte| byte.is_ascii_digit()) && word.bytes().any(|byte| byte != b'0')
}

/// An argument that must be text, such as a command, an option or a target identifier.
fn text(word: OsString, what: &str) -> Result<String, UsageError> {
    word.into_string().map_err(|word| UsageError(format!("{what} {} is not valid UTF-8", word.to_string_lossy())))
}

/// The state of parsing one command line.
struct Parser {
    arguments: Arguments,
    syntax: Option<&'static CommandSyntax>,
    /// The options given so far that may not be repeated.
    given: Vec<&'static str>,
    /// Whether the name that `huros new` needs has been given.
    named: bool,
}

impl Arguments {
    pub fn parse(words: impl IntoIterator<Item = OsString>) -> Result<Arguments, UsageError> {
        let mut parser = Parser {
            arguments: Arguments {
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
            },
            syntax: None,
            given: Vec::new(),
            named: false,
        };
        let mut words = words.into_iter().peekable();
        while let Some(word) = words.next() {
            if word == PROGRAM_ARGUMENTS && parser.syntax.is_some_and(|syntax| syntax.name == "run") {
                break;
            }
            if is_option(&word) {
                parser.option(&text(word, "the option")?, &mut words)?;
            } else {
                parser.operand(word)?;
            }
        }
        parser.finish()
    }
}

impl Parser {
    /// Reads the command, then the operands that the command takes.
    fn operand(&mut self, word: OsString) -> Result<(), UsageError> {
        let Some(syntax) = self.syntax else {
            let command = text(word, "the command")?;
            let syntax = command_syntax(&command).ok_or_else(|| {
                UsageError(format!("unknown command {command}; the commands are {}", COMMANDS.join(", ")))
            })?;
            self.syntax = Some(syntax);
            self.arguments.command = Some(command);
            return Ok(());
        };
        match syntax.operands {
            Operands::Source if self.arguments.source.is_none() => self.arguments.source = Some(PathBuf::from(word)),
            Operands::Name if !self.named => {
                text(word, "the package name")?;
                self.named = true;
            }
            Operands::Paths => {}
            Operands::Nothing | Operands::Source | Operands::Name => {
                return Err(UsageError(format!("unexpected argument {}", word.to_string_lossy())));
            }
        }
        Ok(())
    }

    /// Reads an option of every command, or an option of the command given, with its argument.
    fn option(&mut self, name: &str, words: &mut Peekable<impl Iterator<Item = OsString>>) -> Result<(), UsageError> {
        let own = self.syntax.map_or(&[][..], |syntax| syntax.options);
        let Some(syntax) = GLOBAL_OPTIONS.iter().chain(own).find(|syntax| syntax.name == name) else {
            let command = self.syntax.map_or("line", |syntax| syntax.name);
            return Err(UsageError(format!("unknown option {name} for the command {command}")));
        };
        if !syntax.repeatable {
            if self.given.contains(&syntax.name) {
                return Err(UsageError(format!("the option {name} may be given only once")));
            }
            self.given.push(syntax.name);
        }
        let argument = match syntax.takes {
            Takes::Nothing => None,
            Takes::Word => {
                Some(words.next().ok_or_else(|| UsageError(format!("the option {name} needs an argument")))?)
            }
            Takes::OptionalWord => words.next_if(|word| !is_option(word)),
        };
        match argument {
            None => {
                self.flag(syntax.name);
                Ok(())
            }
            Some(argument) if syntax.name == "--output" => {
                if argument.is_empty() {
                    return Err(UsageError("--output needs the name of a directory, not an empty one".to_string()));
                }
                self.arguments.output = Some(PathBuf::from(argument));
                Ok(())
            }
            Some(argument) => self.value(syntax.name, text(argument, &format!("the value of {name}"))?),
        }
    }

    /// Records an option without an argument.
    fn flag(&mut self, name: &str) {
        match name {
            "--help" => self.arguments.help = true,
            "--version" => self.arguments.version = true,
            "--locked" => self.arguments.global.locked = true,
            "--quiet" => self.arguments.global.quiet = true,
            _ => {}
        }
    }

    /// Checks the text argument of an option and records what stage 0 uses.
    fn value(&mut self, name: &str, value: String) -> Result<(), UsageError> {
        match name {
            "--jobs" if !is_positive_number(&value) => {
                return Err(UsageError(format!("--jobs needs a positive number, not {value}")));
            }
            "--color" => {
                self.arguments.global.color = match value.as_str() {
                    "auto" => Color::Auto,
                    "always" => Color::Always,
                    "never" => Color::Never,
                    other => return Err(UsageError(format!("--color takes auto, always or never, not {other}"))),
                };
            }
            "--emit" => {
                let kind = EmitKind::parse(&value).ok_or_else(|| {
                    UsageError(format!(
                        "--emit takes executable, library, object, assembly, llvm or interface, not {value}"
                    ))
                })?;
                self.arguments.emit.push(kind);
            }
            "--report" if !REPORTS.contains(&value.as_str()) => {
                return Err(UsageError(format!("--report takes {}, not {value}", REPORTS.join(", "))));
            }
            "--report" => self.arguments.reports.push(value),
            "--documentation" if !DOCUMENTATION_SETTINGS.contains(&value.as_str()) => {
                return Err(UsageError(format!("--documentation takes on or off, not {value}")));
            }
            "--target" => self.arguments.targets.push(value),
            "--profile" => self.arguments.profile = Some(value),
            "--cpu" => self.arguments.cpu = Some(value),
            _ => {}
        }
        Ok(())
    }

    /// The operands that a command must have: the name of `huros new`, unless only help or the version is asked for.
    fn finish(self) -> Result<Arguments, UsageError> {
        let wants_name = self.syntax.is_some_and(|syntax| syntax.operands == Operands::Name);
        if wants_name && !self.named && !self.arguments.help && !self.arguments.version {
            return Err(UsageError("huros new needs the name of the package to create".to_string()));
        }
        Ok(self.arguments)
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
    fn the_syntax_covers_every_command() {
        let names: Vec<&str> = COMMAND_SYNTAX.iter().map(|syntax| syntax.name).collect();
        assert_eq!(names, COMMANDS);
    }

    #[test]
    fn implemented_commands_are_found_by_their_names() {
        for implemented in Implemented::ALL {
            assert!(COMMANDS.contains(&implemented.name()), "{implemented:?}");
            assert_eq!(Implemented::named(implemented.name()), Some(implemented));
        }
        for command in ["run", "test", "fetch", "Compile", ""] {
            assert_eq!(Implemented::named(command), None, "{command}");
        }
    }

    /// Every command line of Chapter 8, without the word huros.
    #[test]
    fn parses_every_command_line_of_chapter_8() {
        for line in [
            "check --report checks",
            "check --target aarch64-unknown-none --report unchecked --report layout",
            "clean",
            "compile",
            "compile --report checks --report unchecked",
            "compile --target aarch64-unknown-linux-musl --profile release",
            "compile --target thumbv7em-none-eabihf --profile small --emit executable --emit assembly",
            "compile source/main.huros --output build",
            "document",
            "document --output site/reference",
            "fetch",
            "fetch --update textformat",
            "fetch --vendor",
            "format",
            "format --canonical",
            "format source/net --check",
            "languageserver",
            "new greeter",
            "new textformat --library",
            "run -- --port 8080",
            "run --profile release examples/server.huros -- --verbose",
            "targets",
            "test",
            "test --filter parsesnumbers --documentation off",
            "test --target thumbv7em-none-eabihf --profile small",
        ] {
            assert!(parse(line).is_ok(), "{line}");
        }
    }

    #[test]
    fn keeps_what_stage_0_uses() {
        let arguments = parse("compile source/main.huros --output build --target thumbv7em-none-eabihf --emit object")
            .expect("valid");
        assert_eq!(arguments.command.as_deref(), Some("compile"));
        assert_eq!(arguments.source, Some(PathBuf::from("source/main.huros")));
        assert_eq!(arguments.output, Some(PathBuf::from("build")));
        assert_eq!(arguments.targets, ["thumbv7em-none-eabihf"]);
        assert_eq!(arguments.emit, [EmitKind::Object]);
        let arguments = parse("--quiet run --profile release server.huros -- --port 8080").expect("valid");
        assert_eq!(arguments.command.as_deref(), Some("run"));
        assert_eq!(arguments.profile.as_deref(), Some("release"));
        assert!(arguments.global.quiet);
        assert!(!arguments.help);
    }

    #[test]
    fn options_of_every_command_go_anywhere() {
        let arguments = parse("--quiet check hello.huros --color never --jobs 2 --offline --locked").expect("valid");
        assert!(arguments.global.quiet);
        assert!(arguments.global.locked);
        assert_eq!(arguments.global.color, Color::Never);
    }

    #[test]
    fn the_arguments_of_the_program_are_not_options() {
        assert!(parse("run --profile release --help").expect("valid").help);
        assert!(!parse("run -- --help").expect("valid").help);
        assert!(parse("run -- --jobs 0 --unknown").is_ok());
        assert!(parse("check --help").expect("valid").help);
    }

    #[test]
    fn update_takes_a_name_only_when_one_follows() {
        assert!(parse("fetch --update").is_ok());
        assert!(parse("fetch --update --vendor").is_ok());
        assert!(parse("fetch --update textformat --vendor").is_ok());
        assert!(parse("fetch --update textformat extra").is_err());
    }

    #[test]
    fn new_needs_its_name_unless_help_is_asked_for() {
        assert!(parse("new").is_err());
        assert!(parse("new one two").is_err());
        assert!(parse("new --help").is_ok());
    }

    #[test]
    fn keeps_paths_that_are_not_text() {
        let arguments = Arguments::parse(["compile".into(), invalid_word(), "--output".into(), invalid_word()])
            .expect("paths may hold any bytes");
        assert_eq!(arguments.source, Some(PathBuf::from(invalid_word())));
        assert_eq!(arguments.output, Some(PathBuf::from(invalid_word())));
        assert!(Arguments::parse(["format".into(), invalid_word(), invalid_word()]).is_ok());
    }

    #[test]
    fn an_empty_output_directory_is_rejected() {
        for command in ["compile", "run", "document"] {
            assert!(Arguments::parse([command.into(), "--output".into(), OsString::new()]).is_err(), "{command}");
        }
    }

    /// Stage 0 runs one job, so no maximum forbids any, whatever its size (decision 0012).
    #[test]
    fn a_number_of_jobs_is_positive_and_has_no_limit() {
        for jobs in ["1", "007", "18446744073709551615", "18446744073709551616", &"9".repeat(1000)] {
            assert!(parse(&format!("compile --jobs {jobs}")).is_ok(), "{jobs}");
        }
        assert!(Arguments::parse(["compile".into(), "--jobs".into(), OsString::new()]).is_err());
    }

    #[test]
    fn rejects_text_arguments_that_are_not_text() {
        for words in [
            vec![invalid_word()],
            vec!["compile".into(), "--target".into(), invalid_word()],
            vec!["compile".into(), "--profile".into(), invalid_word()],
            vec!["check".into(), "--color".into(), invalid_word()],
            vec!["check".into(), OsString::from_vec(b"--\xFF".to_vec())],
            vec!["new".into(), invalid_word()],
            vec!["test".into(), "--filter".into(), invalid_word()],
        ] {
            assert!(Arguments::parse(words.clone()).is_err(), "{words:?}");
        }
    }

    #[test]
    fn rejects_invalid_command_lines_of_every_command() {
        for text in [
            "build",
            "compile --output",
            "check --output build",
            "check --cpu native",
            "compile --emit binary",
            "compile --report everything",
            "compile one.huros two.huros",
            "compile --jobs 0",
            "compile --jobs 000",
            "compile --jobs -1",
            "compile --jobs +5",
            "compile --jobs 1.5",
            "compile --jobs many",
            "compile --color blue",
            "compile --profile debug --profile release",
            "check --quiet --quiet",
            "--target x86_64-unknown-linux-gnu compile",
            "run --jobs 0",
            "run --target x86_64-unknown-linux-gnu",
            "run one.huros two.huros",
            "test --documentation maybe",
            "test --target a --target b",
            "fetch --color blue",
            "fetch extra",
            "format --output build",
            "document --target thumbv7em-none-eabihf",
            "new greeter --vendor",
            "targets --check",
            "clean one.huros two.huros",
            "languageserver --report checks",
            "check -- hello.huros",
        ] {
            assert!(parse(text).is_err(), "{text}");
        }
    }
}
