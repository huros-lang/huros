//! The `huros` command of the stage 0 compiler (Section 8.1, decision 0001).

mod arguments;
mod help;
mod output;
mod pipeline;
mod scratch;

use arguments::{Arguments, COMMANDS, IMPLEMENTED_COMMANDS};
use base::diagnostic::{Limitation, internal_error};
use base::{LLVM_RELEASE, TOOLCHAIN_VERSION};
use output::{WriteFailure, print, print_error};
use pipeline::{Status, Stop};
use std::io::Write as _;
use std::process::ExitCode;

const DRIVER: &str = "driver";

fn main() -> ExitCode {
    let status = command().unwrap_or_else(|failure| {
        /*
            The failed write leaves standard error as the only channel. When it is closed
            as well, exit status 4 is the only report left, so a failure here changes nothing.
        */
        let _ = writeln!(std::io::stderr(), "{}", internal_error(DRIVER, &failure.to_string()));
        Status::InternalError
    });
    ExitCode::from(status as u8)
}

fn command() -> Result<Status, WriteFailure> {
    match Arguments::parse(std::env::args_os().skip(1)) {
        Err(error) => {
            print_error(&format!("huros: {}\nrun huros --help for the commands and options", error.0))?;
            Ok(Status::InvalidCommandLine)
        }
        Ok(arguments) => dispatch(&arguments),
    }
}

fn dispatch(arguments: &Arguments) -> Result<Status, WriteFailure> {
    if arguments.version {
        print(&format!("huros {TOOLCHAIN_VERSION} (stage 0), LLVM {LLVM_RELEASE}"))?;
        return Ok(Status::Success);
    }
    if arguments.help {
        print(&help::usage(arguments.command.as_deref()))?;
        return Ok(Status::Success);
    }
    let Some(command) = arguments.command.as_deref() else {
        print_error(&format!("huros: no command given; the commands are {}", COMMANDS.join(", ")))?;
        return Ok(Status::InvalidCommandLine);
    };
    let outcome = pipeline::validate(command, arguments).and_then(|plan| {
        if IMPLEMENTED_COMMANDS.contains(&command) {
            pipeline::run(arguments, plan)
        } else {
            Err(Stop::NotImplemented(Limitation::new(DRIVER, format!("the command {command}"), None).render(None)))
        }
    });
    let Err(stop) = outcome else {
        return Ok(Status::Success);
    };
    match &stop {
        Stop::Usage(message) => print_error(&format!("huros: {message}"))?,
        Stop::Rejected => {}
        Stop::NotImplemented(message) => print_error(message)?,
        Stop::Internal { phase, message } => print_error(&internal_error(phase, message))?,
    }
    Ok(stop.status())
}
