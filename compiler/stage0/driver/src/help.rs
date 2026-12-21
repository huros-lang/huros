//! What `--help` prints (Section 8.1): the usage of every command, or of the command given.

use crate::arguments::Implemented;
use std::fmt::Write as _;

/// One command of Section 8.1, with the options of its section of Chapter 8.
struct Usage {
    command: &'static str,
    synopsis: &'static str,
    purpose: &'static str,
    options: &'static [(&'static str, &'static str)],
}

const USAGES: [Usage; 11] = [
    Usage {
        command: "new",
        synopsis: "huros new NAME [--library]",
        purpose: "Create a package directory with a manifest and source/main.huros (Section 8.7).",
        options: &[("--library", "create source/library.huros instead")],
    },
    Usage {
        command: "compile",
        synopsis: "huros compile [SOURCE] [OPTIONS]",
        purpose: "Compile a .huros file or a package (Section 8.2).",
        options: &[
            ("--output DIRECTORY", "where the artefacts are written; compiled in the source root by default"),
            ("--target IDENTIFIER", "a target to compile for, repeatable; the host by default"),
            ("--profile NAME", "the build profile; debug by default"),
            ("--emit KIND", "executable, library, object, assembly, llvm or interface, repeatable"),
            ("--report KIND", "checks, unchecked, layout or timings, repeatable"),
            ("--cpu NAME", "the processor model to optimize for"),
        ],
    },
    Usage {
        command: "run",
        synopsis: "huros run [SOURCE] [OPTIONS] [-- ARGUMENTS]",
        purpose: "Compile for the host and run the program with the given arguments (Section 8.3).",
        options: &[
            ("--output DIRECTORY", "where the artefacts are written"),
            ("--profile NAME", "the build profile"),
            ("--report KIND", "checks, unchecked, layout or timings, repeatable"),
            ("--cpu NAME", "the processor model to optimize for"),
        ],
    },
    Usage {
        command: "test",
        synopsis: "huros test [SOURCE] [OPTIONS]",
        purpose: "Compile and run tests and documentation examples (Section 8.4).",
        options: &[
            ("--filter TEXT", "run only the tests whose names contain the text"),
            ("--target IDENTIFIER", "the target to run the tests on"),
            ("--profile NAME", "the build profile"),
            ("--documentation on|off", "include the documentation examples"),
        ],
    },
    Usage {
        command: "check",
        synopsis: "huros check [SOURCE] [OPTIONS]",
        purpose: "Check without generating code, and write reports (Section 8.5).",
        options: &[
            ("--report KIND", "checks, unchecked, layout or timings, repeatable"),
            ("--target IDENTIFIER", "a target whose configuration is checked, repeatable"),
        ],
    },
    Usage {
        command: "format",
        synopsis: "huros format [PATHS] [OPTIONS]",
        purpose: "Rewrite source files in the canonical layout (Section 8.6).",
        options: &[
            ("--check", "report the files that would change, and change none"),
            ("--canonical", "also replace aliases with their canonical words"),
        ],
    },
    Usage {
        command: "document",
        synopsis: "huros document [SOURCE] [OPTIONS]",
        purpose: "Generate reference pages from documentation (Section 8.6).",
        options: &[("--output DIRECTORY", "where the pages are written")],
    },
    Usage {
        command: "fetch",
        synopsis: "huros fetch [OPTIONS]",
        purpose: "Resolve and download dependencies and write the lockfile (Section 8.11).",
        options: &[
            ("--vendor", "also copy every dependency into the vendor folder"),
            ("--update [NAME]", "resolve again, all dependencies or the one named"),
        ],
    },
    Usage {
        command: "targets",
        synopsis: "huros targets",
        purpose: "List the supported targets and whether their support packages are installed (Section 8.7).",
        options: &[],
    },
    Usage {
        command: "clean",
        synopsis: "huros clean [SOURCE]",
        purpose: "Remove the compiled folder of the source root (Section 8.7).",
        options: &[],
    },
    Usage {
        command: "languageserver",
        synopsis: "huros languageserver",
        purpose: "Serve the Language Server Protocol on standard input and output, for editors (Section 8.7).",
        options: &[],
    },
];

const GLOBAL_OPTIONS: &str = "\
options of every command:
  --help                    print this usage
  --version                 print the toolchain version and its LLVM release
  --jobs N                  the most parallel jobs
  --offline                 never use the network
  --locked                  fail if the lockfile is missing or would change
  --color auto|always|never colour in diagnostics
  --quiet                   print only errors";

/// The width of the option column, so that the descriptions line up.
const OPTION_COLUMN: usize = 26;

/// The usage of the command given, or of every command.
pub fn usage(command: Option<&str>) -> String {
    match command.and_then(|command| USAGES.iter().find(|usage| usage.command == command)) {
        Some(usage) => command_usage(usage),
        None => general_usage(),
    }
}

fn general_usage() -> String {
    let mut text = String::from("usage: huros COMMAND [SOURCE] [OPTIONS]\n\ncommands:\n");
    for usage in &USAGES {
        let _ = writeln!(text, "  {:<OPTION_COLUMN$}{}", usage.command, usage.purpose);
    }
    text.push('\n');
    text.push_str(GLOBAL_OPTIONS);
    let _ = write!(
        text,
        "\n\nThis is the stage 0 compiler; it implements the commands {}. Run huros COMMAND --help for the \
         options of a command.",
        Implemented::ALL.map(Implemented::name).join(" and ")
    );
    text
}

fn command_usage(usage: &Usage) -> String {
    let mut text = format!("usage: {}\n\n{}\n", usage.synopsis, usage.purpose);
    if !usage.options.is_empty() {
        text.push_str("\noptions:\n");
        for (option, meaning) in usage.options {
            let _ = writeln!(text, "  {option:<OPTION_COLUMN$}{meaning}");
        }
    }
    text.push('\n');
    text.push_str(GLOBAL_OPTIONS);
    if Implemented::named(usage.command).is_none() {
        text.push_str("\n\nThe stage 0 compiler does not implement this command yet.");
    }
    text
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::arguments::COMMANDS;

    #[test]
    fn every_command_has_a_usage() {
        let commands: Vec<&str> = USAGES.iter().map(|usage| usage.command).collect();
        assert_eq!(commands, COMMANDS);
    }

    #[test]
    fn a_command_prints_its_own_options() {
        let check = usage(Some("check"));
        assert!(check.starts_with("usage: huros check [SOURCE] [OPTIONS]\n"), "{check}");
        assert!(check.contains("  --report KIND"));
        assert!(!check.contains("--output"));
        assert!(!check.contains("does not implement"));
        assert!(usage(Some("run")).ends_with("The stage 0 compiler does not implement this command yet."));
    }

    /// The usage of each command lists exactly the options that its grammar accepts.
    #[test]
    fn every_usage_lists_the_options_of_its_command() {
        for usage in &USAGES {
            let listed: Vec<&str> = usage
                .options
                .iter()
                .map(|(option, _)| option.split(' ').next().expect("an option has a name"))
                .collect();
            assert_eq!(listed, crate::arguments::option_names(usage.command), "{}", usage.command);
        }
    }

    /// The usage of each command calls an option repeatable exactly when its grammar accepts it more than once.
    #[test]
    fn every_usage_says_which_options_repeat() {
        for usage in &USAGES {
            let described: Vec<&str> = usage
                .options
                .iter()
                .filter(|(_, meaning)| meaning.contains("repeatable"))
                .map(|(option, _)| option.split(' ').next().expect("an option has a name"))
                .collect();
            assert_eq!(described, crate::arguments::repeatable_option_names(usage.command), "{}", usage.command);
        }
    }

    #[test]
    fn without_a_command_every_command_is_listed() {
        let general = usage(None);
        for command in COMMANDS {
            assert!(general.contains(&format!("\n  {command} ")), "{command}");
        }
    }
}
