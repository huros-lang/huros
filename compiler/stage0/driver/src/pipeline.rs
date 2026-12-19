/*!
    The phases of `huros compile` and `huros check` (Sections 7.1 to 7.5, 8.2 and 8.5).
    The command line is validated in full before the source is read, so that an invalid
    command line is exit status 2 whatever the program holds (decision 0012).
*/

use crate::arguments::{Arguments, Color, EmitKind};
use crate::scratch::ScratchDirectory;
use backend::emit::{ModuleInput, emit};
use backend::symbol::PackageIdentity;
use backend::target::{Lookup, Target, host_identifier, lookup};
use backend::tools::{OutputKind, ToolError, Tools};
use base::diagnostic::{Diagnostic, Failure, Limitation, Severity};
use base::source::{SourceFile, Span};
use frontend::check::{Checked, check};
use frontend::lexer::tokenize;
use frontend::parser::parse;
use std::ffi::OsStr;
use std::fs;
use std::io::Write as _;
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

/// The source file of a single-file program (Section 8.1), named but not yet read.
#[derive(Debug)]
struct SourcePath<'a> {
    path: &'a Path,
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

/// What `huros compile` builds, validated before the source is read.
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
    fn print(&self, diagnostics: &[Diagnostic], file: &SourceFile) {
        let mut error = std::io::stderr().lock();
        for diagnostic in diagnostics {
            if self.quiet && diagnostic.severity == Severity::Warning {
                continue;
            }
            let _ = writeln!(error, "{}", diagnostic.render(file));
        }
    }
}

pub fn run(arguments: &Arguments) -> Result<(), Stop> {
    if arguments.global.color == Color::Always {
        return Err(not_implemented("coloured diagnostics (--color always)"));
    }
    if arguments.global.locked {
        return Err(not_implemented("the --locked option"));
    }
    if !arguments.reports.is_empty() {
        return Err(not_implemented("the --report option"));
    }
    let reporter = Reporter { quiet: arguments.global.quiet };
    let targets = targets(arguments)?;
    let source = source_path(arguments.source.as_deref())?;
    let build = match arguments.command.as_deref() {
        Some("compile") => Some(build(arguments, targets, &source)?),
        Some("check") => None,
        other => unreachable!("main dispatches only implemented commands, not {other:?}"),
    };
    let file = load(&source, &reporter)?;
    let checked = front(&file, source.stem, &reporter)?;
    match build {
        Some(build) => compile(&build, &file, source.stem, &checked, &reporter),
        None => Ok(()),
    }
}

fn targets(arguments: &Arguments) -> Result<Vec<&'static Target>, Stop> {
    let requested: Vec<String> = if arguments.targets.is_empty() {
        let host = host_identifier()
            .ok_or_else(|| not_implemented("compiling on a machine that is not a target of the matrix"))?;
        vec![host.to_string()]
    } else {
        arguments.targets.clone()
    };
    requested
        .iter()
        .map(|identifier| match lookup(identifier) {
            Lookup::Implemented(target) => Ok(target),
            Lookup::NotImplemented => Err(not_implemented(&format!("the target {identifier}"))),
            Lookup::Unknown => Err(Stop::Usage(format!("{identifier} is not a target identifier of Section 8.10"))),
        })
        .collect()
}

fn source_path(source: Option<&Path>) -> Result<SourcePath<'_>, Stop> {
    let path = source.unwrap_or_else(|| Path::new("."));
    if path.is_dir() {
        return if path.join(MANIFEST).is_file() {
            Err(not_implemented("compiling a package"))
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
    let source_root = match path.parent() {
        Some(parent) if !parent.as_os_str().is_empty() => parent.to_path_buf(),
        _ => PathBuf::from("."),
    };
    Ok(SourcePath { path, name, stem, source_root })
}

fn build<'a>(
    arguments: &'a Arguments,
    targets: Vec<&'static Target>,
    source: &SourcePath<'_>,
) -> Result<Build<'a>, Stop> {
    if arguments.cpu.is_some() {
        return Err(not_implemented("the --cpu option"));
    }
    if let Some(kind) = arguments.emit.iter().find(|kind| matches!(kind, EmitKind::Library | EmitKind::Interface)) {
        return Err(not_implemented(&format!(
            "--emit {}",
            if *kind == EmitKind::Library { "library" } else { "interface" }
        )));
    }
    let profile = arguments.profile.as_deref().unwrap_or(DEFAULT_PROFILE);
    if !BUILT_IN_PROFILES.contains(&profile) {
        return Err(Stop::Usage(format!(
            "{profile} is not a built-in profile; a single-file program can use {}",
            BUILT_IN_PROFILES.join(", ")
        )));
    }
    let emit = if arguments.emit.is_empty() { vec![EmitKind::Executable] } else { arguments.emit.clone() };
    if emit.contains(&EmitKind::Executable) {
        for target in &targets {
            let executable = format!("{}{}", source.stem, target.executable_extension);
            if BUILD_FOLDERS.contains(&executable.as_str()) {
                return Err(Stop::Usage(format!(
                    "the executable of {} would be named {executable}, like a folder of the build (erratum E21)",
                    source.name
                )));
            }
        }
    }
    let output = arguments.output.clone().unwrap_or_else(|| source.source_root.join(OUTPUT_FOLDER));
    Ok(Build { targets, profile, emit, output })
}

/// Reads and decodes the source file; bytes that are not UTF-8 are erratum E17.
fn load(source: &SourcePath<'_>, reporter: &Reporter) -> Result<SourceFile, Stop> {
    let bytes = fs::read(source.path)
        .map_err(|error| Stop::Usage(format!("cannot read {}: {error}", source.path.display())))?;
    SourceFile::from_bytes(source.name, bytes).map_err(|invalid| {
        let span = Span::new(invalid.offset, invalid.offset);
        reporter.print(&[Diagnostic::error("H0011", span, "the source file is not valid UTF-8")], &invalid.file);
        Stop::Rejected
    })
}

/// The frontend phases: lexer and layout, parser, resolver and checker.
fn front(file: &SourceFile, module_path: &str, reporter: &Reporter) -> Result<Checked, Stop> {
    match tokenize(file).and_then(parse).and_then(|module| check(&module, module_path)) {
        Ok(checked) => {
            reporter.print(&checked.warnings, file);
            Ok(checked)
        }
        Err(Failure::Rejected(diagnostics)) => {
            reporter.print(&diagnostics, file);
            Err(Stop::Rejected)
        }
        Err(Failure::NotImplemented(limitation)) => Err(Stop::NotImplemented(limitation.render(Some(file)))),
    }
}

fn compile(
    build: &Build<'_>,
    file: &SourceFile,
    stem: &str,
    checked: &Checked,
    reporter: &Reporter,
) -> Result<(), Stop> {
    let Some(entry) = checked.program.main() else {
        // Erratum E16.
        let diagnostic =
            Diagnostic::error("H0323", Span::new(0, 0), format!("{} declares no function main", file.name()))
                .with_help("an executable starts at main, which has no parameters and the result type nothing");
        reporter.print(&[diagnostic], file);
        return Err(Stop::Rejected);
    };
    let flow = flow::build(&checked.program);
    let tools = Tools::locate()?;
    let package = PackageIdentity::single_file_program();
    let executables = build.emit.contains(&EmitKind::Executable);
    let scratch = if executables { Some(scratch_directory()?) } else { None };
    for target in &build.targets {
        let directory = build.output.join(target.identifier).join(build.profile);
        let modules = directory.join(MODULES_FOLDER);
        create_directory(&modules)?;
        let input =
            ModuleInput { program: &flow, target, source_name: file.name(), package: &package, entry: Some(entry) };
        let text = emit(&input).map_err(|limitation| Stop::NotImplemented(limitation.render(Some(file))))?;
        let ir = modules.join(format!("{stem}.ll"));
        let object = modules.join(format!("{stem}.o"));
        write_file(&ir, &text)?;
        tools.compile(target, &ir, &object, OutputKind::Object)?;
        if build.emit.contains(&EmitKind::Assembly) {
            tools.compile(target, &ir, &modules.join(format!("{stem}.s")), OutputKind::Assembly)?;
        }
        if !build.emit.contains(&EmitKind::Llvm) {
            remove_file(&ir)?;
        }
        if let Some(scratch) = &scratch {
            let runtime = build_runtime(&tools, target, scratch.path())?;
            let executable = directory.join(format!("{stem}{}", target.executable_extension));
            tools.link(target, &[object, runtime], &executable)?;
        }
    }
    Ok(())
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
    let ir = scratch.join(format!("runtime-{}.ll", target.identifier));
    let object = scratch.join(format!("runtime-{}.o", target.identifier));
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

fn remove_file(path: &Path) -> Result<(), Stop> {
    fs::remove_file(path).map_err(|error| file_error("remove", path, &error))
}
