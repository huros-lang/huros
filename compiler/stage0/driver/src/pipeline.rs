//! The phases of `huros compile` and `huros check` (Sections 7.1 to 7.5, 8.2 and 8.5).

use crate::arguments::{Arguments, Color, EmitKind};
use backend::emit::{ModuleInput, emit};
use backend::symbol::PackageIdentity;
use backend::target::{Lookup, Target, host_identifier, lookup};
use backend::tools::{OutputKind, Tools};
use base::diagnostic::{Diagnostic, Failure, Limitation};
use base::source::{SourceFile, Span};
use frontend::check::{Checked, check};
use frontend::lexer::tokenize;
use frontend::parser::parse;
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
    /// A construct that stage 0 does not implement yet (decision 0010).
    NotImplemented(String),
    /// A failure of the compiler or its environment.
    Internal(String),
}

impl Stop {
    pub fn status(&self) -> Status {
        match self {
            Stop::Usage(_) => Status::InvalidCommandLine,
            Stop::Rejected => Status::ProgramErrors,
            Stop::NotImplemented(_) | Stop::Internal(_) => Status::InternalError,
        }
    }
}

fn not_implemented(construct: &str) -> Stop {
    Stop::NotImplemented(Limitation::new("driver", construct, None).render(None))
}

/**
    The built-in profiles of Section 7.6. Stage 0 performs no optimization in any of them
    (Section 7.13), so they differ only in the directory their outputs go to.
*/
const BUILT_IN_PROFILES: [&str; 3] = ["debug", "release", "small"];
const DEFAULT_PROFILE: &str = "debug";
const OUTPUT_FOLDER: &str = "compiled";
const SOURCE_EXTENSION: &str = "huros";
const MANIFEST: &str = "huros.toml";

/// A single-file program (Section 8.1), loaded and named.
#[derive(Debug)]
struct SingleFile {
    file: SourceFile,
    /// The directory that contains the file.
    source_root: PathBuf,
    /**
        The file name without its extension: the module path (erratum E13) and the name of
        the executable (Section 8.2).
    */
    stem: String,
}

/// Prints diagnostics in the format of Section 8.13 on standard error.
fn print_diagnostics(diagnostics: &[Diagnostic], file: &SourceFile) {
    let mut error = std::io::stderr().lock();
    for diagnostic in diagnostics {
        let _ = writeln!(error, "{}", diagnostic.render(file));
    }
}

/// Prints warnings unless `--quiet` asks for errors only (Section 8.1).
#[derive(Debug)]
struct Reporter {
    quiet: bool,
}

impl Reporter {
    fn warnings(&self, warnings: &[Diagnostic], file: &SourceFile) {
        if !self.quiet {
            print_diagnostics(warnings, file);
        }
    }
}

pub fn run(arguments: &Arguments) -> Result<(), Stop> {
    if arguments.global.color == Color::Always {
        return Err(not_implemented("coloured diagnostics (--color always)"));
    }
    if !arguments.reports.is_empty() {
        return Err(not_implemented("the --report option"));
    }
    let reporter = Reporter { quiet: arguments.global.quiet };
    let targets = targets(arguments)?;
    let single = load(arguments.source.as_deref())?;
    let checked = front(&single, &reporter)?;
    match arguments.command.as_deref() {
        Some("check") => Ok(()),
        Some("compile") => compile(arguments, &single, &checked, &targets),
        other => unreachable!("main dispatches only implemented commands, not {other:?}"),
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

fn load(source: Option<&Path>) -> Result<SingleFile, Stop> {
    let source = source.unwrap_or_else(|| Path::new("."));
    if source.is_dir() {
        return if source.join(MANIFEST).is_file() {
            Err(not_implemented("compiling a package"))
        } else {
            Err(Stop::Usage(format!("{} is a directory without {MANIFEST}", source.display())))
        };
    }
    if source.extension().and_then(|extension| extension.to_str()) != Some(SOURCE_EXTENSION) {
        return Err(Stop::Usage(format!(
            "{} is not a .{SOURCE_EXTENSION} file or a package directory",
            source.display()
        )));
    }
    let bytes = fs::read(source).map_err(|error| Stop::Usage(format!("cannot read {}: {error}", source.display())))?;
    let name = source.file_name().and_then(|name| name.to_str()).unwrap_or_default().to_string();
    let stem = source.file_stem().and_then(|stem| stem.to_str()).unwrap_or_default().to_string();
    let source_root = source.parent().map_or_else(|| PathBuf::from("."), Path::to_path_buf);
    let source_root = if source_root.as_os_str().is_empty() { PathBuf::from(".") } else { source_root };
    match String::from_utf8(bytes) {
        Ok(text) => Ok(SingleFile { file: SourceFile::new(name, text), source_root, stem }),
        Err(error) => {
            // Erratum E17: the first byte that does not begin or continue a valid sequence.
            let offset = error.utf8_error().valid_up_to();
            let file = SourceFile::new(name, String::from_utf8_lossy(error.as_bytes()).into_owned());
            let diagnostic =
                Diagnostic::error("H0011", Span::new(offset, offset + 1), "the source file is not valid UTF-8");
            print_diagnostics(&[diagnostic], &file);
            Err(Stop::Rejected)
        }
    }
}

/// The frontend phases: lexer and layout, parser, resolver and checker.
fn front(single: &SingleFile, reporter: &Reporter) -> Result<Checked, Stop> {
    let result =
        tokenize(&single.file).map_err(Failure::from).and_then(parse).and_then(|module| check(&module, &single.stem));
    match result {
        Ok(checked) => {
            reporter.warnings(&checked.warnings, &single.file);
            Ok(checked)
        }
        Err(Failure::Rejected(diagnostics)) => {
            print_diagnostics(&diagnostics, &single.file);
            Err(Stop::Rejected)
        }
        Err(Failure::NotImplemented(limitation)) => Err(Stop::NotImplemented(limitation.render(Some(&single.file)))),
    }
}

fn compile(
    arguments: &Arguments,
    single: &SingleFile,
    checked: &Checked,
    targets: &[&'static Target],
) -> Result<(), Stop> {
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
    let Some(entry) = checked.program.main() else {
        // Erratum E16.
        let diagnostic =
            Diagnostic::error("H0323", Span::new(0, 0), format!("{} declares no function main", single.file.name()))
                .with_help("an executable starts at main, which has no parameters and the result type nothing");
        print_diagnostics(&[diagnostic], &single.file);
        return Err(Stop::Rejected);
    };
    let emit_kinds = if arguments.emit.is_empty() { vec![EmitKind::Executable] } else { arguments.emit.clone() };
    let flow = flow::build(&checked.program);
    let tools = Tools::locate().map_err(|error| Stop::Internal(error.message))?;
    let output = arguments.output.clone().unwrap_or_else(|| single.source_root.join(OUTPUT_FOLDER));
    let package = PackageIdentity::single_file_program();
    for target in targets {
        let directory = output.join(target.identifier).join(profile);
        let modules = directory.join("modules");
        create_directory(&modules)?;
        let input = ModuleInput {
            program: &flow,
            target,
            source_name: single.file.name(),
            package: &package,
            entry: Some(entry),
        };
        let ir = modules.join(format!("{}.ll", single.stem));
        let object = modules.join(format!("{}.o", single.stem));
        write_file(&ir, &emit(&input))?;
        tools.compile(target, &ir, &object, OutputKind::Object).map_err(|error| Stop::Internal(error.message))?;
        if emit_kinds.contains(&EmitKind::Assembly) {
            let assembly = modules.join(format!("{}.s", single.stem));
            tools
                .compile(target, &ir, &assembly, OutputKind::Assembly)
                .map_err(|error| Stop::Internal(error.message))?;
        }
        if !emit_kinds.contains(&EmitKind::Llvm) {
            remove_file(&ir)?;
        }
        if emit_kinds.contains(&EmitKind::Executable) {
            let runtime = build_runtime(&tools, target, &directory)?;
            let executable = directory.join(&single.stem);
            tools
                .link(target, &[object.clone(), runtime], &executable)
                .map_err(|error| Stop::Internal(error.message))?;
        }
    }
    Ok(())
}

/**
    Compiles the runtime support library of the target into the build directory
    (decision 0007).
*/
fn build_runtime(tools: &Tools, target: &Target, directory: &Path) -> Result<PathBuf, Stop> {
    let runtime = directory.join("runtime");
    create_directory(&runtime)?;
    let ir = runtime.join("runtime.ll");
    let object = runtime.join("runtime.o");
    write_file(&ir, target.runtime)?;
    tools.compile(target, &ir, &object, OutputKind::Object).map_err(|error| Stop::Internal(error.message))?;
    remove_file(&ir)?;
    Ok(object)
}

fn create_directory(path: &Path) -> Result<(), Stop> {
    fs::create_dir_all(path).map_err(|error| Stop::Internal(format!("cannot create {}: {error}", path.display())))
}

fn write_file(path: &Path, text: &str) -> Result<(), Stop> {
    fs::write(path, text).map_err(|error| Stop::Internal(format!("cannot write {}: {error}", path.display())))
}

fn remove_file(path: &Path) -> Result<(), Stop> {
    fs::remove_file(path).map_err(|error| Stop::Internal(format!("cannot remove {}: {error}", path.display())))
}
