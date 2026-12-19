//! The `huros` command of the stage 0 compiler (Section 8.1, decision 0001).

mod arguments;
mod help;
mod pipeline;
mod scratch;

use arguments::{Arguments, COMMANDS, IMPLEMENTED_COMMANDS};
use base::diagnostic::{Limitation, internal_error};
use base::{LLVM_RELEASE, TOOLCHAIN_VERSION};
use pipeline::{Status, Stop};
use std::process::ExitCode;

fn main() -> ExitCode {
    let status = match Arguments::parse(std::env::args_os().skip(1)) {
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
    if arguments.help {
        println!("{}", help::usage(arguments.command.as_deref()));
        return Status::Success;
    }
    let Some(command) = arguments.command.as_deref() else {
        eprintln!("huros: no command given; the commands are {}", COMMANDS.join(", "));
        return Status::InvalidCommandLine;
    };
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
                Stop::Internal { phase, message } => eprintln!("{}", internal_error(phase, message)),
            }
            stop.status()
        }
    }
}
