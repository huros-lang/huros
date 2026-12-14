//! The `huros` command of the stage 0 compiler (Section 8.1, decision 0001).

mod arguments;
mod pipeline;

use arguments::{Arguments, COMMANDS, IMPLEMENTED_COMMANDS};
use base::diagnostic::Limitation;
use base::{LLVM_RELEASE, TOOLCHAIN_VERSION};
use pipeline::{Status, Stop};
use std::process::ExitCode;

const USAGE: &str = "\
usage: huros COMMAND [SOURCE] [OPTIONS]

commands:
  new NAME [--library]     create a package
  compile [SOURCE]         compile a file or package
  run [SOURCE] [-- ARGS]   compile for the host and run the program
  test [SOURCE]            compile and run tests and documentation examples
  check [SOURCE]           check without generating code, and write reports
  format [PATHS]           rewrite source files in the canonical layout
  document [SOURCE]        generate reference pages from documentation
  fetch                    resolve and download dependencies, write the lockfile
  targets                  list the supported targets
  clean [SOURCE]           remove the compiled folder of the source root
  languageserver           serve the Language Server Protocol on standard input and output

options of every command:
  --help  --version  --jobs N  --offline  --locked  --color auto|always|never  --quiet

options of compile:
  --output DIRECTORY  --target IDENTIFIER  --profile NAME  --emit KIND  --report KIND  --cpu NAME

options of check:
  --report KIND  --target IDENTIFIER

This is the stage 0 compiler; it implements the commands compile and check.";

fn main() -> ExitCode {
    let status = match Arguments::parse(std::env::args().skip(1)) {
        Err(error) => {
            eprintln!("huros: {}", error.0);
            eprintln!("run huros --help for the commands and options");
            Status::InvalidCommandLine
        }
        Ok(arguments) => dispatch(&arguments),
    };
    ExitCode::from(status as u8)
}

fn dispatch(arguments: &Arguments) -> Status {
    if arguments.version {
        println!("huros {TOOLCHAIN_VERSION} (stage 0), LLVM {LLVM_RELEASE}");
        return Status::Success;
    }
    let Some(command) = arguments.command.as_deref() else {
        if arguments.help {
            println!("{USAGE}");
            return Status::Success;
        }
        eprintln!("huros: no command given; the commands are {}", COMMANDS.join(", "));
        return Status::InvalidCommandLine;
    };
    if arguments.help {
        println!("{USAGE}");
        return Status::Success;
    }
    if !IMPLEMENTED_COMMANDS.contains(&command) {
        eprintln!("{}", Limitation::new("driver", format!("the command {command}"), None).render(None));
        return Status::InternalError;
    }
    match pipeline::run(arguments) {
        Ok(()) => Status::Success,
        Err(stop) => {
            match &stop {
                Stop::Usage(message) => eprintln!("huros: {message}"),
                Stop::Rejected => {}
                Stop::NotImplemented(message) => eprintln!("{message}"),
                Stop::Internal(message) => eprintln!("internal error in huros {TOOLCHAIN_VERSION} stage 0: {message}"),
            }
            stop.status()
        }
    }
}
