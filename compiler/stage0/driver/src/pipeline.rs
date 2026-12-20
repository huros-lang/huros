/*!
    The phases of `huros compile` and `huros check` (Sections 7.1 to 7.5, 8.2 and 8.5).
    Every command's command line is validated in full, the source file read included,
    before anything is refused or checked, so that an invalid command line is exit status 2
    whatever else it asks for (decision 0012).
*/

use crate::arguments::{Arguments, Color, EmitKind, Operands, operands};
use crate::output::{WriteFailure, print_error};
use crate::scratch::ScratchDirectory;
use backend::emit::{ModuleInput, emit};
use backend::symbol::PackageIdentity;
use backend::target::{Lookup, Target, executable_extension, host_identifier, lookup};
use backend::tools::{OutputKind, ToolError, Tools};
use base::diagnostic::{Diagnostic, Failure, Limitation, Severity};
use base::source::{SourceFile, Span};
use frontend::check::{Checked, check};
use frontend::lexer::tokenize;
use frontend::parser::parse;
use std::ffi::OsStr;
use std::fs;
use std::path::{Path, PathBuf};

/// The exit statuses of Section 8.8.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Status {
    Success = 0,
    ProgramErrors = 1,
    InvalidCommandLine = 2,
    InternalError = 4,
}

/// Why a command stopped before it finished.
#[derive(Debug)]
pub enum Stop {
    /// The command line is invalid.
    Usage(String),
    /// The program breaks a rule; the diagnostics are already printed.
    Rejected,
    /// A construct that stage 0 does not implement yet (decision 0010), with its message.
    NotImplemented(String),
    /// A failure of the compiler or its environment in a phase (decision 0012).
    Internal { phase: &'static str, message: String },
}

impl Stop {
    pub fn status(&self) -> Status {
        match self {
            Stop::Usage(_) => Status::InvalidCommandLine,
            Stop::Rejected => Status::ProgramErrors,
            Stop::NotImplemented(_) | Stop::Internal { .. } => Status::InternalError,
        }
    }
}

impl From<ToolError> for Stop {
    fn from(error: ToolError) -> Self {
        Stop::Internal { phase: error.phase, message: error.message }
    }
}

impl From<WriteFailure> for Stop {
    fn from(failure: WriteFailure) -> Self {
        Stop::Internal { phase: DRIVER, message: failure.to_string() }
    }
}

/// The phase of the work that the driver does itself: reading the command line and files, writing files.
const DRIVER: &str = "driver";

fn not_implemented(construct: &str) -> Stop {
    Stop::NotImplemented(Limitation::new(DRIVER, construct, None).render(None))
}

/**
    The built-in profiles of Section 7.6. Stage 0 performs no optimization in any of them
    (Section 7.13), so they differ only in the directory their outputs go to.
*/
const BUILT_IN_PROFILES: [&str; 3] = ["debug", "release", "small"];
const DEFAULT_PROFILE: &str = "debug";
const OUTPUT_FOLDER: &str = "compiled";
const MODULES_FOLDER: &str = "modules";
/// The folders of a target and profile directory, which no executable may be named (erratum E21).
const BUILD_FOLDERS: [&str; 2] = [MODULES_FOLDER, "reports"];
const SOURCE_EXTENSION: &str = "huros";
const MANIFEST: &str = "huros.toml";
/// The extensions of the assembly and the LLVM IR that `--emit` writes (erratum E28).
const ASSEMBLY_EXTENSION: &str = "s";
const LLVM_EXTENSION: &str = "ll";

/// A target that the command line names, or the host, found in the matrix of Section 8.10.
#[derive(Debug)]
enum Requested<'a> {
    Implemented(&'static Target),
    /// A target of the matrix that stage 0 does not implement yet.
    NotImplemented(&'a str),
    /// A host outside the matrix, for which nothing can be built.
    UnknownHost,
}

impl Requested<'_> {
    fn identifier(&self) -> Option<&str> {
        match self {
            Requested::Implemented(target) => Some(target.identifier),
            Requested::NotImplemented(identifier) => Some(identifier),
            Requested::UnknownHost => None,
        }
    }
}

/// What a valid command line names: its targets, its source when the command takes one, and its profile.
#[derive(Debug)]
pub struct Plan<'a> {
    requested: Vec<Requested<'a>>,
    source: Option<Source<'a>>,
    profile: &'a str,
}

/// The source that the command line names.
#[derive(Debug)]
enum Source<'a> {
    File(SourcePath<'a>),
    /// A directory with a manifest, which stage 0 does not compile yet.
    Package,
}

/// The source file of a single-file program (Section 8.1), read but not yet decoded.
#[derive(Debug)]
struct SourcePath<'a> {
    bytes: Vec<u8>,
    /// The file name, which diagnostics show.
    name: &'a str,
    /**
        The file name without its extension: the module path (erratum E13) and the name of
        the executable (Section 8.2).
    */
    stem: &'a str,
    /// The directory that contains the file.
    source_root: PathBuf,
}

/// What `huros compile` builds.
#[derive(Debug)]
struct Build<'a> {
    targets: Vec<&'static Target>,
    profile: &'a str,
    emit: Vec<EmitKind>,
    output: PathBuf,
}

/// Prints diagnostics in the format of Section 8.13 on standard error, warnings only without `--quiet`.
#[derive(Debug)]
struct Reporter {
    quiet: bool,
}

impl Reporter {
    fn print(&self, diagnostics: &[Diagnostic], file: &SourceFile) -> Result<(), WriteFailure> {
        for diagnostic in diagnostics {
            if self.quiet && diagnostic.severity == Severity::Warning {
                continue;
            }
            print_error(&diagnostic.render(file))?;
        }
        Ok(())
    }

    /// Prints diagnostics in the order of their positions (decision 0012) and rejects the program.
    fn reject(&self, mut diagnostics: Vec<Diagnostic>, file: &SourceFile) -> Stop {
        diagnostics.sort_by_key(|diagnostic| diagnostic.span.start);
        match self.print(&diagnostics, file) {
            Ok(()) => Stop::Rejected,
            Err(failure) => failure.into(),
        }
    }
}

/// The kinds of output of `huros compile`: those of `--emit`, or an executable (Section 8.2).
fn emitted(arguments: &Arguments) -> Vec<EmitKind> {
    if arguments.emit.is_empty() { vec![EmitKind::Executable] } else { arguments.emit.clone() }
}

/**
    Validates what the command line names, for every command (decision 0012): the targets,
    the source of a command that takes one, the profile of a single-file program, and the
    names of the executables that `huros compile` and `huros run` would write (erratum E21).
*/
pub fn validate<'a>(command: &str, arguments: &'a Arguments) -> Result<Plan<'a>, Stop> {
    let requested = requested_targets(arguments)?;
    let source = match operands(command) {
        Some(Operands::Source) => Some(source(arguments.source.as_deref())?),
        _ => None,
    };
    let profile = profile(arguments, source.as_ref())?;
    let builds_executable = match command {
        "compile" => emitted(arguments).contains(&EmitKind::Executable),
        "run" => true,
        _ => false,
    };
    if let (true, Some(source)) = (builds_executable, &source) {
        check_executable_names(&requested, source)?;
    }
    Ok(Plan { requested, source, profile })
}

/// Runs `huros compile` or `huros check` on a validated command line.
pub fn run(arguments: &Arguments, plan: Plan<'_>) -> Result<(), Stop> {
    let compiling = match arguments.command.as_deref() {
        Some("compile") => true,
        Some("check") => false,
        other => unreachable!("main dispatches only implemented commands, not {other:?}"),
    };
    let Plan { requested, source, profile } = plan;
    let source = source.expect("compile and check take a source");
    refuse_what_is_not_implemented(arguments, &requested, &source)?;
    let targets: Vec<&'static Target> = requested
        .iter()
        .filter_map(|target| match target {
            Requested::Implemented(target) => Some(*target),
            Requested::NotImplemented(_) | Requested::UnknownHost => None,
        })
        .collect();
    let Source::File(source) = source else {
        unreachable!("a package is refused before anything is checked");
    };
    let emit = emitted(arguments);
    let reporter = Reporter { quiet: arguments.global.quiet };
    let file = decode(source.name, source.bytes, &reporter)?;
    let checked = front(&file, source.stem, &reporter)?;
    if !compiling {
        return Ok(reporter.print(&checked.warnings, &file)?);
    }
    let output = arguments.output.clone().unwrap_or_else(|| source.source_root.join(OUTPUT_FOLDER));
    compile(&Build { targets, profile, emit, output }, &file, source.stem, checked, &reporter)
}

/// The targets of the command line, or the host; an identifier outside the matrix is exit status 2.
fn requested_targets(arguments: &Arguments) -> Result<Vec<Requested<'_>>, Stop> {
    if arguments.targets.is_empty() {
        return Ok(vec![match host_identifier() {
            Some(identifier) => match lookup(identifier) {
                Lookup::Implemented(target) => Requested::Implemented(target),
                Lookup::NotImplemented | Lookup::Unknown => Requested::NotImplemented(identifier),
            },
            None => Requested::UnknownHost,
        }]);
    }
    arguments
        .targets
        .iter()
        .map(|identifier| match lookup(identifier) {
            Lookup::Implemented(target) => Ok(Requested::Implemented(target)),
            Lookup::NotImplemented => Ok(Requested::NotImplemented(identifier)),
            Lookup::Unknown => Err(Stop::Usage(format!("{identifier} is not a target identifier of Section 8.10"))),
        })
        .collect()
}

fn source(source: Option<&Path>) -> Result<Source<'_>, Stop> {
    let path = source.unwrap_or_else(|| Path::new("."));
    if path.is_dir() {
        return if path.join(MANIFEST).is_file() {
            Ok(Source::Package)
        } else {
            Err(Stop::Usage(format!("{} is a directory without {MANIFEST}", path.display())))
        };
    }
    if path.extension() != Some(OsStr::new(SOURCE_EXTENSION)) {
        return Err(Stop::Usage(format!(
            "{} is not a .{SOURCE_EXTENSION} file or a package directory",
            path.display()
        )));
    }
    let (Some(name), Some(stem)) = (path.file_name().and_then(OsStr::to_str), path.file_stem().and_then(OsStr::to_str))
    else {
        return Err(Stop::Usage(format!(
            "the file name of {} is not valid UTF-8, so it cannot name a program (erratum E24)",
            path.display()
        )));
    };
    let bytes = fs::read(path).map_err(|error| Stop::Usage(format!("cannot read {}: {error}", path.display())))?;
    let source_root = match path.parent() {
        Some(parent) if !parent.as_os_str().is_empty() => parent.to_path_buf(),
        _ => PathBuf::from("."),
    };
    Ok(Source::File(SourcePath { bytes, name, stem, source_root }))
}

/**
    The build profile. A single-file program can use only the built-in profiles; a package
    can also define its own in its manifest, which stage 0 does not read yet, so its profile
    is not judged here (packages are refused before it is used).
*/
fn profile<'a>(arguments: &'a Arguments, source: Option<&Source<'_>>) -> Result<&'a str, Stop> {
    let profile = arguments.profile.as_deref().unwrap_or(DEFAULT_PROFILE);
    if matches!(source, Some(Source::File(_))) && !BUILT_IN_PROFILES.contains(&profile) {
        return Err(Stop::Usage(format!(
            "{profile} is not a built-in profile; a single-file program can use {}",
            BUILT_IN_PROFILES.join(", ")
        )));
    }
    Ok(profile)
}

/**
    Erratum E21: no executable may take the name of a folder of its build directory, for any
    target of the matrix that the command line names. For a package, E21 makes it H1003 at
    `package.name`, which milestone 8 reports when it reads manifests.
*/
fn check_executable_names(requested: &[Requested<'_>], source: &Source<'_>) -> Result<(), Stop> {
    let Source::File(source) = source else {
        return Ok(());
    };
    for identifier in requested.iter().filter_map(Requested::identifier) {
        let executable = format!("{}{}", source.stem, executable_extension(identifier));
        if BUILD_FOLDERS.contains(&executable.as_str()) {
            return Err(Stop::Usage(format!(
                "the executable of {} would be named {executable}, like a folder of the build (erratum E21)",
                source.name
            )));
        }
    }
    Ok(())
}

/// The refusals of decisions 0010 and 0011, made once the command line is known to be valid.
fn refuse_what_is_not_implemented(
    arguments: &Arguments,
    requested: &[Requested<'_>],
    source: &Source<'_>,
) -> Result<(), Stop> {
    if arguments.global.color == Color::Always {
        return Err(not_implemented("coloured diagnostics (--color always)"));
    }
    if arguments.global.locked {
        return Err(not_implemented("the --locked option"));
    }
    if !arguments.reports.is_empty() {
        return Err(not_implemented("the --report option"));
    }
    if arguments.cpu.is_some() {
        return Err(not_implemented("the --cpu option"));
    }
    if arguments.emit.contains(&EmitKind::Library) {
        return Err(not_implemented("--emit library"));
    }
    if arguments.emit.contains(&EmitKind::Interface) {
        return Err(not_implemented("--emit interface"));
    }
    if let Source::Package = source {
        return Err(not_implemented("compiling a package"));
    }
    for target in requested {
        match target {
            Requested::Implemented(_) => {}
            Requested::NotImplemented(identifier) => return Err(not_implemented(&format!("the target {identifier}"))),
            Requested::UnknownHost => return Err(not_implemented("compiling on a machine outside the matrix")),
        }
    }
    Ok(())
}

/// Decodes the source file; bytes that are not UTF-8 are erratum E17.
fn decode(name: &str, bytes: Vec<u8>, reporter: &Reporter) -> Result<SourceFile, Stop> {
    SourceFile::from_bytes(name, bytes).map_err(|invalid| {
        let span = Span::new(invalid.offset, invalid.offset);
        reporter.reject(vec![Diagnostic::error("H0011", span, "the source file is not valid UTF-8")], &invalid.file)
    })
}

/// The frontend phases: lexer and layout, parser, resolver and checker. Warnings are left to the caller.
fn front(file: &SourceFile, module_path: &str, reporter: &Reporter) -> Result<Checked, Stop> {
    match tokenize(file).and_then(parse).and_then(|module| check(&module, module_path)) {
        Ok(checked) => Ok(checked),
        Err(Failure::Rejected(diagnostics)) => Err(reporter.reject(diagnostics, file)),
        Err(Failure::NotImplemented(limitation)) => Err(Stop::NotImplemented(limitation.render(Some(file)))),
    }
}

fn compile(
    build: &Build<'_>,
    file: &SourceFile,
    stem: &str,
    checked: Checked,
    reporter: &Reporter,
) -> Result<(), Stop> {
    let Some(entry) = checked.program.main() else {
        // Erratum E16, printed among the warnings in the order of positions.
        let mut diagnostics = checked.warnings;
        diagnostics.push(
            Diagnostic::error("H0323", Span::new(0, 0), format!("{} declares no function main", file.name()))
                .with_help("an executable starts at main, which has no parameters and the result type nothing"),
        );
        return Err(reporter.reject(diagnostics, file));
    };
    reporter.print(&checked.warnings, file)?;
    let flow = flow::build(&checked.program);
    let tools = Tools::locate()?;
    let package = PackageIdentity::single_file_program();
    let scratch = scratch_directory()?;
    for target in &build.targets {
        let directory = build.output.join(target.identifier).join(build.profile);
        let modules = directory.join(MODULES_FOLDER);
        create_directory(&modules)?;
        let input = ModuleInput { program: &flow, target, source_name: file.name(), package: &package, entry };
        let text = emit(&input).map_err(|limitation| Stop::NotImplemented(limitation.render(Some(file))))?;
        let ir = scratch.path().join(format!("{stem}-{}.{LLVM_EXTENSION}", target.identifier));
        write_file(&ir, &text)?;
        if build.emit.contains(&EmitKind::Llvm) {
            write_file(&modules.join(format!("{stem}.{LLVM_EXTENSION}")), &text)?;
        }
        if build.emit.contains(&EmitKind::Assembly) {
            let assembly = modules.join(format!("{stem}.{ASSEMBLY_EXTENSION}"));
            tools.compile(target, &ir, &assembly, OutputKind::Assembly)?;
        }
        if !build.emit.contains(&EmitKind::Object) && !build.emit.contains(&EmitKind::Executable) {
            continue;
        }
        let object = modules.join(format!("{stem}{}", target.object_extension));
        tools.compile(target, &ir, &object, OutputKind::Object)?;
        if build.emit.contains(&EmitKind::Executable) {
            let runtime = build_runtime(&tools, target, scratch.path())?;
            let executable = directory.join(format!("{stem}{}", executable_extension(target.identifier)));
            tools.link(target, &[object, runtime], &executable)?;
        }
    }
    let scratch_path = scratch.path().to_path_buf();
    scratch.remove().map_err(|error| file_error("remove the temporary directory", &scratch_path, &error))
}

fn scratch_directory() -> Result<ScratchDirectory, Stop> {
    ScratchDirectory::create().map_err(|error| Stop::Internal {
        phase: DRIVER,
        message: format!("cannot create a temporary directory in {}: {error}", std::env::temp_dir().display()),
    })
}

/**
    Compiles the runtime support library of the target into the scratch directory, outside
    the build folder of Section 8.2 (decision 0007).
*/
fn build_runtime(tools: &Tools, target: &Target, scratch: &Path) -> Result<PathBuf, Stop> {
    let ir = scratch.join(format!("runtime-{}.{LLVM_EXTENSION}", target.identifier));
    let object = scratch.join(format!("runtime-{}{}", target.identifier, target.object_extension));
    write_file(&ir, target.runtime)?;
    tools.compile(target, &ir, &object, OutputKind::Object)?;
    Ok(object)
}

fn file_error(action: &str, path: &Path, error: &std::io::Error) -> Stop {
    Stop::Internal { phase: DRIVER, message: format!("cannot {action} {}: {error}", path.display()) }
}

fn create_directory(path: &Path) -> Result<(), Stop> {
    fs::create_dir_all(path).map_err(|error| file_error("create", path, &error))
}

fn write_file(path: &Path, text: &str) -> Result<(), Stop> {
    fs::write(path, text).map_err(|error| file_error("write", path, &error))
}
