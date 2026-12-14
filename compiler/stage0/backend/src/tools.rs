/*!
    The LLVM tools that stage 0 drives (decision 0002): `llc` and `ld.lld`, of the pinned
    release only.
*/

use crate::target::{Linker, Target};
use base::LLVM_RELEASE;
use std::env;
use std::fmt;
use std::path::{Path, PathBuf};
use std::process::Command;

/// The environment variable that names the directory holding the LLVM tools.
pub const LLVM_DIRECTORY_VARIABLE: &str = "HUROS_STAGE0_LLVM";

/**
    A failure of the tools or of their environment, which is an internal error of the
    compiler (Section 8.8, exit status 4).
*/
#[derive(Debug, PartialEq, Eq)]
pub struct ToolError {
    pub message: String,
}

impl fmt::Display for ToolError {
    fn fmt(&self, formatter: &mut fmt::Formatter<'_>) -> fmt::Result {
        formatter.write_str(&self.message)
    }
}

impl ToolError {
    fn new(message: impl Into<String>) -> Self {
        Self { message: message.into() }
    }
}

/// What `llc` writes.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum OutputKind {
    Object,
    Assembly,
}

/// The located and verified tools.
#[derive(Debug)]
pub struct Tools {
    llc: PathBuf,
    linker: PathBuf,
}

impl Tools {
    /**
        Finds `llc` and `ld.lld` in the directory named by `HUROS_STAGE0_LLVM`, or else on
        the `PATH`, and refuses them unless both are of the pinned LLVM release.
    */
    pub fn locate() -> Result<Tools, ToolError> {
        let llc = find("llc")?;
        let linker = find("ld.lld")?;
        verify_version(&llc, &format!("LLVM version {LLVM_RELEASE}"))?;
        verify_version(&linker, &format!("LLD {LLVM_RELEASE}"))?;
        Ok(Tools { llc, linker })
    }

    /**
        Compiles one module of textual IR without optimization, as stage 0 always does
        (Section 7.13).
    */
    pub fn compile(&self, target: &Target, input: &Path, output: &Path, kind: OutputKind) -> Result<(), ToolError> {
        let file_type = match kind {
            OutputKind::Object => "obj",
            OutputKind::Assembly => "asm",
        };
        let mut command = Command::new(&self.llc);
        command
            .arg("-O0")
            .arg(format!("-filetype={file_type}"))
            .arg(format!("-mtriple={}", target.triple))
            .arg("-o")
            .arg(output)
            .arg(input);
        run(command, "llc")
    }

    /// Links objects into an executable with the system libraries of decision 0009.
    pub fn link(&self, target: &Target, objects: &[PathBuf], output: &Path) -> Result<(), ToolError> {
        match target.linker {
            Linker::GnuLinux { dynamic_linker, emulation, start_objects, end_object } => {
                let directory = target
                    .library_directories
                    .iter()
                    .map(Path::new)
                    .find(|directory| directory.join(start_objects[0]).is_file())
                    .ok_or_else(|| {
                        ToolError::new(format!(
                            "the start-up object {} of the system library was not found in {}",
                            start_objects[0],
                            target.library_directories.join(", ")
                        ))
                    })?;
                let mut command = Command::new(&self.linker);
                command
                    .arg("-m")
                    .arg(emulation)
                    .arg("--hash-style=gnu")
                    .arg("--eh-frame-hdr")
                    .arg("-dynamic-linker")
                    .arg(dynamic_linker)
                    .arg("-o")
                    .arg(output);
                for start in start_objects {
                    command.arg(directory.join(start));
                }
                command.args(objects);
                command.arg(format!("-L{}", directory.display())).arg("-lc").arg(directory.join(end_object));
                run(command, "ld.lld")
            }
        }
    }
}

fn find(name: &str) -> Result<PathBuf, ToolError> {
    if let Some(directory) = env::var_os(LLVM_DIRECTORY_VARIABLE) {
        let path = PathBuf::from(directory).join(name);
        return if path.is_file() {
            Ok(path)
        } else {
            Err(ToolError::new(format!("{} names no {name} at {}", LLVM_DIRECTORY_VARIABLE, path.display())))
        };
    }
    let path_variable = env::var_os("PATH").unwrap_or_default();
    env::split_paths(&path_variable)
        .map(|directory| directory.join(name))
        .find(|path| path.is_file())
        .ok_or_else(|| {
            ToolError::new(format!(
                "{name} of LLVM {LLVM_RELEASE} was not found; set {LLVM_DIRECTORY_VARIABLE} to the directory that holds it"
            ))
        })
}

fn verify_version(tool: &Path, expected: &str) -> Result<(), ToolError> {
    let output = Command::new(tool)
        .arg("--version")
        .output()
        .map_err(|error| ToolError::new(format!("cannot run {}: {error}", tool.display())))?;
    let text = String::from_utf8_lossy(&output.stdout);
    if output.status.success() && text.contains(expected) {
        Ok(())
    } else {
        Err(ToolError::new(format!(
            "{} is not of LLVM {LLVM_RELEASE}: its --version output does not contain \"{expected}\"",
            tool.display()
        )))
    }
}

fn run(mut command: Command, name: &str) -> Result<(), ToolError> {
    let output = command.output().map_err(|error| ToolError::new(format!("cannot run {name}: {error}")))?;
    if output.status.success() {
        Ok(())
    } else {
        Err(ToolError::new(format!(
            "{name} failed with {}:\n{}",
            output.status,
            String::from_utf8_lossy(&output.stderr).trim_end()
        )))
    }
}
