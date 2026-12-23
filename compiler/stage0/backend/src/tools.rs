/*!
    The LLVM tools that stage 0 drives (decision 0002): `llc` and `ld.lld`, of the pinned
    release only.
*/

use crate::target::{Linker, Target};
use base::LLVM_RELEASE;
use std::env;
use std::path::{Path, PathBuf};
use std::process::Command;

/// The environment variable that names the directory holding the LLVM tools.
pub const LLVM_DIRECTORY_VARIABLE: &str = "HUROS_STAGE0_LLVM";

/// The phase that `llc` serves: code generation (Section 7.5).
const BACKEND: &str = "backend";

/// The phase that `ld.lld` serves: linking (Section 7.9).
const LINKER: &str = "linker";

/**
    A failure of the tools or of their environment, which is an internal error of the
    compiler in the phase that the tool serves (Section 8.8, exit status 4).
*/
#[derive(Debug, PartialEq, Eq)]
pub struct ToolError {
    pub phase: &'static str,
    pub message: String,
}

impl ToolError {
    fn new(phase: &'static str, message: impl Into<String>) -> Self {
        Self { phase, message: message.into() }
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
        let llc = find("llc", BACKEND)?;
        let linker = find("ld.lld", LINKER)?;
        verify_version(&llc, BACKEND, LLC_VERSION_LABEL)?;
        verify_version(&linker, LINKER, LLD_VERSION_LABEL)?;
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
            .arg(path_argument(output))
            .arg(path_argument(input));
        run(command, "llc", BACKEND)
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
                        ToolError::new(
                            LINKER,
                            format!(
                                "the start-up object {} of the system library was not found in {}",
                                start_objects[0],
                                target.library_directories.join(", ")
                            ),
                        )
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
                    .arg(path_argument(output));
                for start in start_objects {
                    command.arg(directory.join(start));
                }
                command.args(objects.iter().map(|object| path_argument(object)));
                command.arg(format!("-L{}", directory.display())).arg("-lc").arg(directory.join(end_object));
                run(command, "ld.lld", LINKER)
            }
        }
    }
}

/**
    A path as an argument of a tool. A relative one begins with the current directory, since
    the tools read an argument that begins with `-` as an option, and one that begins with
    `@` as the name of a file of further arguments.
*/
fn path_argument(path: &Path) -> PathBuf {
    Path::new(".").join(path)
}

fn find(name: &str, phase: &'static str) -> Result<PathBuf, ToolError> {
    if let Some(directory) = env::var_os(LLVM_DIRECTORY_VARIABLE) {
        let path = PathBuf::from(directory).join(name);
        return if path.is_file() {
            Ok(path)
        } else {
            Err(ToolError::new(phase, format!("{LLVM_DIRECTORY_VARIABLE} names no {name} at {}", path.display())))
        };
    }
    let path_variable = env::var_os("PATH").unwrap_or_default();
    env::split_paths(&path_variable).map(|directory| directory.join(name)).find(|path| path.is_file()).ok_or_else(
        || {
            ToolError::new(
                phase,
                format!(
                    "{name} of LLVM {LLVM_RELEASE} was not found; set {LLVM_DIRECTORY_VARIABLE} to the directory that \
                     holds it"
                ),
            )
        },
    )
}

/// The words that precede the release in the `--version` output of `llc` and of `ld.lld`.
const LLC_VERSION_LABEL: &str = "LLVM version";
const LLD_VERSION_LABEL: &str = "LLD";

/**
    Whether a `--version` output names the pinned release exactly: some line begins, after
    its indentation, with the label, and the next word is the release, so that 23.1.70 is
    not taken for 23.1.7.
*/
fn names_release(text: &str, label: &str) -> bool {
    text.lines().any(|line| {
        line.trim_start().strip_prefix(label).and_then(|rest| rest.split_whitespace().next()) == Some(LLVM_RELEASE)
    })
}

fn verify_version(tool: &Path, phase: &'static str, label: &str) -> Result<(), ToolError> {
    let output = Command::new(tool)
        .arg("--version")
        .output()
        .map_err(|error| ToolError::new(phase, format!("cannot run {}: {error}", tool.display())))?;
    let text = String::from_utf8_lossy(&output.stdout);
    if output.status.success() && names_release(&text, label) {
        Ok(())
    } else {
        Err(ToolError::new(
            phase,
            format!(
                "{} is not of LLVM {LLVM_RELEASE}: its --version output does not name {label} {LLVM_RELEASE}",
                tool.display()
            ),
        ))
    }
}

fn run(mut command: Command, name: &str, phase: &'static str) -> Result<(), ToolError> {
    let output = command.output().map_err(|error| ToolError::new(phase, format!("cannot run {name}: {error}")))?;
    if output.status.success() {
        Ok(())
    } else {
        Err(ToolError::new(
            phase,
            format!("{name} failed with {}:\n{}", output.status, String::from_utf8_lossy(&output.stderr).trim_end()),
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn no_path_reads_as_an_option_or_a_file_of_arguments() {
        for (path, argument) in [
            ("-o/hello.o", "./-o/hello.o"),
            ("@build/hello.o", "./@build/hello.o"),
            ("-", "./-"),
            ("compiled/hello.o", "./compiled/hello.o"),
            ("/tmp/-o/hello.o", "/tmp/-o/hello.o"),
        ] {
            assert_eq!(path_argument(Path::new(path)).to_str(), Some(argument));
        }
    }

    #[test]
    fn the_release_must_be_named_exactly() {
        let llc = "LLVM (http://llvm.org/):\n  LLVM version 23.1.7\n  Optimized build.\n";
        assert!(names_release(llc, LLC_VERSION_LABEL));
        assert!(names_release("LLD 23.1.7 (compatible with GNU linkers)\n", LLD_VERSION_LABEL));
        for text in ["  LLVM version 23.1.70\n", "  LLVM version 23.1\n", "  LLVM version 18.1.3\n", "23.1.7\n", ""] {
            assert!(!names_release(text, LLC_VERSION_LABEL), "{text:?}");
        }
        assert!(!names_release("LLD 23.1.71 (compatible with GNU linkers)\n", LLD_VERSION_LABEL));
    }
}
