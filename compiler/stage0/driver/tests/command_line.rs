/*!
    Integration tests of the huros command (Sections 8.1, 8.2 and 8.8, errata E16, E17, E21
    and E24, decisions 0010 to 0012). Each test runs the built executable on files in a
    directory of its own. The tests that compile need the LLVM tools that
    `HUROS_STAGE0_LLVM` or the `PATH` provides, as stage 0 itself does.
*/

use std::ffi::OsStr;
use std::fs;
use std::io::{ErrorKind, Read};
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::PermissionsExt;
use std::os::unix::process::ExitStatusExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Output, Stdio};

const HUROS: &str = env!("CARGO_BIN_EXE_huros");
const HOST: &str = "x86_64-unknown-linux-gnu";
const HELLO: &str = "function main()\n    print(\"hello\")\n";

/// How the driver's part of a message of exit status 4 begins (decisions 0010 to 0012).
const DRIVER_ERROR: &str = "internal error in huros 0.1.0 stage 0, phase driver: ";
/// The longest name of a file, on the file systems of Linux and of the other host systems.
const FILE_NAME_BYTES: usize = 255;

/// Lines of the program whose output is larger than both the runtime's buffer and a pipe.
const LARGE_OUTPUT_LINES: usize = 3000;
/// Calls in a chain whose syntax tree, built whole, would overflow the compiler's stack when dropped.
const CALL_CHAIN_LENGTH: usize = 1_000_000;
const LARGE_OUTPUT_TEXT: &str =
    "0123456789012345678901234567890123456789012345678901234567890123456789012345678901234567890";
/// The stems of the source files whose executables would have the name of a folder of the build (erratum E21).
const BUILD_FOLDER_NAMES: [&str; 4] = [".", "..", "modules", "reports"];
/// The kinds of output of `--emit` that stage 0 writes (Section 8.2, decision 0010).
const EMITTED_KINDS: [&str; 4] = ["executable", "object", "assembly", "llvm"];
/**
    A shell script that runs the program given to it and leaves the number of write calls
    that the program made in the file `writes`. The counters of a process in `/proc/self/io`
    include those of the children that it has waited for, and the shell writes nothing itself
    between the two readings.
*/
const COUNT_WRITES: &str = "\
set -e
count() {
    while read -r name value; do
        if [ \"$name\" = syscw: ]; then writes=$value; fi
    done < /proc/self/io
}
count
before=$writes
\"$1\"
count
echo $((writes - before)) > writes
";

/// A directory of one test, empty when the test starts and removed when it ends.
struct Work {
    path: PathBuf,
}

impl Work {
    fn new(name: &str) -> Self {
        let path = std::env::temp_dir().join(format!("huros-driver-test-{}-{name}", std::process::id()));
        match fs::remove_dir_all(&path) {
            Ok(()) => {}
            Err(error) if error.kind() == ErrorKind::NotFound => {}
            Err(error) => panic!("cannot empty {}: {error}", path.display()),
        }
        fs::create_dir_all(&path).expect("the temporary folder is writable");
        Self { path }
    }

    fn write(&self, name: impl AsRef<Path>, bytes: &[u8]) {
        fs::write(self.path.join(name), bytes).expect("the work directory is writable");
    }

    fn command(&self, arguments: &[&OsStr]) -> Command {
        let mut command = Command::new(HUROS);
        command.args(arguments).current_dir(&self.path);
        command
    }

    fn huros(&self, arguments: &[&str]) -> Output {
        let arguments: Vec<&OsStr> = arguments.iter().map(OsStr::new).collect();
        self.command(&arguments).output().expect("huros runs")
    }

    fn executable(&self, stem: &str) -> PathBuf {
        self.path.join("compiled").join(HOST).join("debug").join(stem)
    }
}

impl Drop for Work {
    fn drop(&mut self) {
        if let Err(error) = fs::remove_dir_all(&self.path) {
            eprintln!("cannot remove {}: {error}", self.path.display());
        }
    }
}

fn text(bytes: &[u8]) -> &str {
    std::str::from_utf8(bytes).expect("huros prints UTF-8")
}

fn first_line(bytes: &[u8]) -> &str {
    text(bytes).lines().next().unwrap_or("")
}

#[track_caller]
fn assert_status(output: &Output, status: i32) {
    assert_eq!(
        output.status.code(),
        Some(status),
        "stdout: {}\nstderr: {}",
        text(&output.stdout),
        text(&output.stderr)
    );
}

/// The files below a directory, relative to it, in sorted order.
fn files_below(root: &Path) -> Vec<String> {
    let mut found = Vec::new();
    let mut pending = vec![root.to_path_buf()];
    while let Some(directory) = pending.pop() {
        for entry in fs::read_dir(&directory).expect("the directory is readable") {
            let path = entry.expect("the entry is readable").path();
            if path.is_dir() {
                pending.push(path);
            } else {
                found.push(path.strip_prefix(root).expect("below the root").to_string_lossy().into_owned());
            }
        }
    }
    found.sort();
    found
}

/// Asserts that the driver refused a construct as not implemented yet.
#[track_caller]
fn assert_refused(output: &Output, construct: &str) {
    assert_status(output, 4);
    assert_eq!(text(&output.stderr), format!("{DRIVER_ERROR}{construct} is not implemented yet\n"));
}

fn large_output_program() -> String {
    format!("function main()\n{}", format!("    print(\"{LARGE_OUTPUT_TEXT}\")\n").repeat(LARGE_OUTPUT_LINES))
}

/**
    The executable and the object file of Section 8.2. Stage 0 writes no interface file
    until milestone 8 (decision 0011), so `modules` holds only the object.
*/
#[test]
fn compile_writes_the_executable_and_the_object() {
    let work = Work::new("tree");
    work.write("hello.huros", HELLO.as_bytes());
    let output = work.huros(&["compile", "hello.huros"]);
    assert_status(&output, 0);
    assert_eq!(text(&output.stderr), "");
    assert_eq!(
        files_below(&work.path.join("compiled")),
        [format!("{HOST}/debug/hello"), format!("{HOST}/debug/modules/hello.o")]
    );
    let run = Command::new(work.executable("hello")).output().expect("the executable runs");
    assert!(run.status.success());
    assert_eq!(text(&run.stdout), "hello\n");
}

/**
    Each built-in profile has a directory of its own, `--output` takes the place of the
    default output folder, and the default output folder is in the source root, which need
    not be the working directory (Section 8.2).
*/
#[test]
fn output_folders_follow_section_8_2() {
    let work = Work::new("folders");
    fs::create_dir(work.path.join("sub")).expect("the work directory is writable");
    work.write("sub/hello.huros", HELLO.as_bytes());
    for (arguments, executable) in [
        (&["compile", "sub/hello.huros"][..], format!("sub/compiled/{HOST}/debug/hello")),
        (&["compile", "sub/hello.huros", "--profile", "release"], format!("sub/compiled/{HOST}/release/hello")),
        (&["compile", "sub/hello.huros", "--profile", "small"], format!("sub/compiled/{HOST}/small/hello")),
        (&["compile", "sub/hello.huros", "--output", "out"], format!("out/{HOST}/debug/hello")),
        (&["compile", "sub/hello.huros", "--output", "out", "--profile", "small"], format!("out/{HOST}/small/hello")),
    ] {
        assert_status(&work.huros(arguments), 0);
        let run = Command::new(work.path.join(&executable)).output().expect("the executable runs");
        assert_eq!(text(&run.stdout), "hello\n", "{executable}");
    }
    let built = |profiles: &[&str]| -> Vec<String> {
        profiles
            .iter()
            .flat_map(|profile| [format!("{HOST}/{profile}/hello"), format!("{HOST}/{profile}/modules/hello.o")])
            .collect()
    };
    assert_eq!(files_below(&work.path.join("sub/compiled")), built(&["debug", "release", "small"]));
    assert_eq!(files_below(&work.path.join("out")), built(&["debug", "small"]));
    assert!(!work.path.join("compiled").exists(), "the working directory holds no output folder");
}

/**
    A program's name may be as long as the name of a file may be, with every kind of output,
    and may be a name that the compiler gives to a file of its own.
*/
#[test]
fn long_names_and_the_names_of_the_compilers_files_can_be_compiled() {
    let work = Work::new("names");
    let longest = "n".repeat(FILE_NAME_BYTES - ".huros".len());
    for stem in [longest.as_str(), "runtime", "program"] {
        let source = format!("{stem}.huros");
        work.write(&source, format!("function main()\n    print(\"{stem}\")\n").as_bytes());
        for kind in EMITTED_KINDS {
            assert_status(&work.huros(&["compile", &source, "--emit", kind]), 0);
        }
        let run = Command::new(work.executable(stem)).output().expect("the executable runs");
        assert_eq!(text(&run.stdout), format!("{stem}\n"));
    }
}

/**
    The LLVM tools read the paths of a build as paths, also where a folder is named like one
    of their options, or like a file of further arguments: `dir` holds an object file at the
    path that `@dir` would name.
*/
#[test]
fn a_folder_may_be_named_like_an_argument_of_the_tools() {
    let work = Work::new("folder-names");
    let built = [format!("{HOST}/debug/hello"), format!("{HOST}/debug/modules/hello.o")];
    for folder in ["dir", "@dir", "-dir", "-o", "-"] {
        fs::create_dir(work.path.join(folder)).expect("the work directory is writable");
        let source = format!("{folder}/hello.huros");
        work.write(&source, HELLO.as_bytes());
        for output in ["compiled", "temporary"] {
            let place = format!("{folder}/{output}");
            let mut command = work.command(&["compile", &source, "--output", &place].map(OsStr::new));
            assert_status(&command.env("TMPDIR", folder).output().expect("huros runs"), 0);
            assert_eq!(files_below(&work.path.join(&place)), built, "{place}");
            let run = Command::new(work.path.join(&place).join(&built[0])).output().expect("the executable runs");
            assert_eq!(text(&run.stdout), "hello\n", "{place}");
        }
    }
}

/// A new build takes the place of an executable that is running, which its process keeps.
#[test]
fn an_executable_that_is_running_is_replaced() {
    let work = Work::new("running");
    work.write("large.huros", large_output_program().as_bytes());
    assert_status(&work.huros(&["compile", "large.huros"]), 0);
    let mut child = Command::new(work.executable("large")).stdout(Stdio::piped()).spawn().expect("the executable runs");
    let mut reader = child.stdout.take().expect("standard output is piped");
    let mut start = [0u8; 1];
    reader.read_exact(&mut start).expect("the program writes, and then waits for the pipe to be read");
    work.write("large.huros", HELLO.as_bytes());
    assert_status(&work.huros(&["compile", "large.huros"]), 0);
    let mut rest = Vec::new();
    reader.read_to_end(&mut rest).expect("the first program goes on");
    assert!(child.wait().expect("the first program ends").success());
    assert_eq!(start.len() + rest.len(), (LARGE_OUTPUT_TEXT.len() + 1) * LARGE_OUTPUT_LINES);
    let run = Command::new(work.executable("large")).output().expect("the executable runs");
    assert_eq!(text(&run.stdout), "hello\n");
}

/// Something other than an executable in its place is an internal error that names it, and stays as it is.
#[test]
fn a_folder_in_the_place_of_the_executable_is_not_replaced() {
    let work = Work::new("occupied");
    work.write("hello.huros", HELLO.as_bytes());
    let place = work.executable("hello");
    fs::create_dir_all(&place).expect("the work directory is writable");
    fs::write(place.join("notes"), b"kept").expect("the work directory is writable");
    let output = work.huros(&["compile", "hello.huros"]);
    assert_status(&output, 4);
    let expected = format!("{DRIVER_ERROR}cannot replace compiled/{HOST}/debug/hello: ");
    assert!(text(&output.stderr).starts_with(&expected), "{}", text(&output.stderr));
    assert_eq!(files_below(&place), ["notes"]);
}

/// The temporary directory of a build is gone when it ends, however it ends (decisions 0007 and 0012).
#[test]
fn a_build_leaves_nothing_in_the_temporary_folder() {
    let work = Work::new("scratch");
    let temporary = work.path.join("temporary");
    fs::create_dir(&temporary).expect("the work directory is writable");
    work.write("hello.huros", HELLO.as_bytes());
    work.write("exported.huros", b"export function ping()\n    ping()\n\nfunction main()\n    ping()\n");
    for (source, status) in [("hello.huros", 0), ("exported.huros", 4)] {
        let mut command = work.command(&[OsStr::new("compile"), OsStr::new(source)]);
        let output = command.env("TMPDIR", &temporary).output().expect("huros runs");
        assert_status(&output, status);
        assert_eq!(files_below(&temporary), [""; 0], "{source}");
        assert_eq!(fs::read_dir(&temporary).expect("the folder is readable").count(), 0, "{source}");
    }
}

/**
    A program writes each line when it ends on a terminal, and otherwise everything at once
    when `main` returns (Section 9.2). `script` of util-linux gives the program a
    pseudo-terminal as standard output and copies what arrives there, with the terminal's
    carriage returns.
*/
#[test]
fn a_program_writes_line_by_line_only_on_a_terminal() {
    let work = Work::new("terminal");
    work.write("lines.huros", b"function main()\n    print(\"first\")\n    print(\"second\")\n");
    work.write("count.sh", COUNT_WRITES.as_bytes());
    assert_status(&work.huros(&["compile", "lines.huros"]), 0);
    let counted = format!("sh count.sh compiled/{HOST}/debug/lines");
    let cases = [
        ("sh", &["-c", &counted][..], "first\nsecond\n", "1\n"),
        ("script", &["--quiet", "--return", "--command", &counted, "/dev/null"], "first\r\nsecond\r\n", "2\n"),
    ];
    for (command, arguments, printed, writes) in cases {
        let output = Command::new(command)
            .args(arguments)
            .current_dir(&work.path)
            .stdin(Stdio::null())
            .output()
            .expect("the system has a shell and the script utility");
        assert_status(&output, 0);
        assert_eq!(text(&output.stdout), printed, "{command}");
        let counted = fs::read_to_string(work.path.join("writes")).expect("the script leaves its count");
        assert_eq!(counted, writes, "{command}");
    }
}

#[test]
fn check_writes_nothing() {
    let work = Work::new("check");
    work.write("hello.huros", HELLO.as_bytes());
    let output = work.huros(&["check", "hello.huros"]);
    assert_status(&output, 0);
    assert_eq!((text(&output.stdout), text(&output.stderr)), ("", ""));
    assert!(!work.path.join("compiled").exists());
}

#[test]
fn a_file_without_main_is_rejected_only_when_compiled() {
    let work = Work::new("no-main");
    work.write("helper.huros", b"function helper()\n    pass\n");
    assert_status(&work.huros(&["check", "helper.huros"]), 0);
    let output = work.huros(&["compile", "helper.huros"]);
    assert_status(&output, 1);
    assert_eq!(first_line(&output.stderr), "error H0323 in helper.huros at line 1, column 1");
}

#[test]
fn bytes_that_are_not_utf8_are_h0011_at_the_first_of_them() {
    let work = Work::new("encoding");
    let program = b"function main()\n    print(\"a\xFFb\")\n";
    for (name, mark) in [("plain.huros", &b""[..]), ("marked.huros", &b"\xEF\xBB\xBF"[..])] {
        work.write(name, &[mark, program].concat());
        let output = work.huros(&["check", name]);
        assert_status(&output, 1);
        assert_eq!(first_line(&output.stderr), format!("error H0011 in {name} at line 2, column 13"));
    }
}

#[test]
fn exit_statuses_follow_section_8_8() {
    let work = Work::new("statuses");
    work.write("hello.huros", HELLO.as_bytes());
    work.write("unknown.huros", b"function main()\n    greet()\n");
    assert_status(&work.huros(&["check", "hello.huros"]), 0);
    let rejected = work.huros(&["check", "unknown.huros"]);
    assert_status(&rejected, 1);
    assert_eq!(first_line(&rejected.stderr), "error H0201 in unknown.huros at line 2, column 5");
    for arguments in [
        &["frobnicate"][..],
        &["compile", "missing.huros"],
        &["compile", "hello.huros", "--profile", "fast"],
        &["compile", "hello.huros", "--output"],
        &["compile", "hello.huros", "--output", ""],
        &["run", "hello.huros", "--output", ""],
        &["document", "hello.huros", "--output", ""],
        &["check", "hello.huros", "--target", "x86_64-unknown-plan9"],
        &["check", "hello.huros", "--jobs", "0"],
    ] {
        assert_status(&work.huros(arguments), 2);
    }
    assert_eq!(files_below(&work.path), ["hello.huros", "unknown.huros"]);
}

/// The driver refuses, by its name, everything that decisions 0010 and 0011 leave out, and writes nothing.
#[test]
fn what_stage_0_leaves_out_is_refused_by_its_name() {
    let work = Work::new("refusals");
    work.write("hello.huros", HELLO.as_bytes());
    fs::create_dir(work.path.join("package")).expect("the work directory is writable");
    work.write("package/huros.toml", b"[package]\nname = \"sample\"\nversion = \"1.0.0\"\n");
    let before = files_below(&work.path);
    for (arguments, construct) in [
        (&["run", "hello.huros"][..], "the command run"),
        (&["compile", "hello.huros", "--color", "always"], "coloured diagnostics (--color always)"),
        (&["check", "hello.huros", "--locked"], "the --locked option"),
        (&["compile", "hello.huros", "--report", "checks"], "the --report option"),
        (&["check", "hello.huros", "--report", "layout"], "the --report option"),
        (&["compile", "hello.huros", "--cpu", "x86-64-v3"], "the --cpu option"),
        (&["compile", "hello.huros", "--emit", "library"], "--emit library"),
        (&["compile", "hello.huros", "--emit", "executable", "--emit", "interface"], "--emit interface"),
        (&["check", "package"], "compiling a package"),
        (&["check", "hello.huros", "--target", "thumbv7em-none-eabihf"], "the target thumbv7em-none-eabihf"),
        (&["compile", "hello.huros", "--target", HOST, "--target", "wasm32-wasip1"], "the target wasm32-wasip1"),
    ] {
        assert_refused(&work.huros(arguments), construct);
    }
    assert_eq!(files_below(&work.path), before);
}

#[test]
fn quiet_leaves_out_warnings_but_not_errors() {
    let work = Work::new("quiet");
    work.write("hiding.huros", b"function trap()\n    pass\n\nfunction main()\n    trap()\n");
    work.write("both.huros", b"function trap()\n    pass\n\nfunction main()\n    greet()\n");
    let warned = work.huros(&["check", "hiding.huros"]);
    assert_status(&warned, 0);
    assert_eq!(first_line(&warned.stderr), "warning W0205 in hiding.huros at line 1, column 10");
    let quiet = work.huros(&["check", "hiding.huros", "--quiet"]);
    assert_status(&quiet, 0);
    assert_eq!(text(&quiet.stderr), "");
    let both = work.huros(&["check", "both.huros"]);
    assert_status(&both, 1);
    let headers: Vec<&str> =
        text(&both.stderr).lines().filter(|line| !line.starts_with(' ') && !line.is_empty()).collect();
    assert_eq!(
        headers,
        ["warning W0205 in both.huros at line 1, column 10", "error H0201 in both.huros at line 5, column 5"]
    );
    let only_error = work.huros(&["--quiet", "check", "both.huros"]);
    assert_status(&only_error, 1);
    assert_eq!(first_line(&only_error.stderr), "error H0201 in both.huros at line 5, column 5");
}

#[test]
fn recursion_without_a_stated_result_type_is_h0303() {
    let work = Work::new("h0303");
    work.write("recursive.huros", b"function main()\n    main()\n");
    for verb in ["check", "compile"] {
        let output = work.huros(&[verb, "recursive.huros"]);
        assert_status(&output, 1);
        assert_eq!(first_line(&output.stderr), "error H0303 in recursive.huros at line 1, column 10");
    }
}

#[test]
fn refusals_and_internal_errors_name_their_phase() {
    let work = Work::new("phases");
    work.write("exported.huros", b"export function ping()\n    ping()\n\nfunction main()\n    ping()\n");
    work.write("hello.huros", HELLO.as_bytes());
    assert_status(&work.huros(&["check", "exported.huros"]), 0);
    let recursive = work.huros(&["compile", "exported.huros"]);
    assert_status(&recursive, 4);
    assert_eq!(
        text(&recursive.stderr),
        "internal error in huros 0.1.0 stage 0, phase backend: a cycle of calls through ping, which needs the \
         stack exhaustion trap T0006, is not implemented yet\n  in exported.huros at line 2, column 5\n"
    );
    let mut missing = work.command(&[OsStr::new("compile"), OsStr::new("hello.huros")]);
    missing.env("HUROS_STAGE0_LLVM", work.path.join("no-llvm"));
    let output = missing.output().expect("huros runs");
    assert_status(&output, 4);
    assert!(
        first_line(&output.stderr).starts_with("internal error in huros 0.1.0 stage 0, phase backend: "),
        "{}",
        text(&output.stderr)
    );
}

/**
    A chain of calls far longer than the stack could hold as a syntax tree is refused by the
    parser with exit status 4 (decisions 0010 and 0011), by both commands and also as an argument.
*/
#[test]
fn a_long_chain_of_calls_is_refused_without_a_stack_overflow() {
    let work = Work::new("chain");
    let chain = "()".repeat(CALL_CHAIN_LENGTH);
    work.write("statement.huros", format!("function main()\n    main{chain}\n").as_bytes());
    work.write("argument.huros", format!("function main()\n    print(main{chain})\n").as_bytes());
    for (file, column) in [("statement.huros", 11), ("argument.huros", 17)] {
        for command in ["check", "compile"] {
            let output = work.huros(&[command, file]);
            assert_status(&output, 4);
            assert_eq!(
                text(&output.stderr),
                format!(
                    "internal error in huros 0.1.0 stage 0, phase parser: a call of the result of a call is not \
                     implemented yet\n  in {file} at line 2, column {column}\n"
                )
            );
        }
    }
}

#[test]
fn tools_of_another_llvm_release_are_refused() {
    let work = Work::new("fake-llvm");
    let tools = work.path.join("llvm");
    fs::create_dir(&tools).expect("the work directory is writable");
    for name in ["llc", "ld.lld"] {
        let path = tools.join(name);
        fs::write(&path, "#!/bin/sh\necho 'LLVM version 1.0.0'\n").expect("the directory is writable");
        fs::set_permissions(&path, fs::Permissions::from_mode(0o755)).expect("the script can be made executable");
    }
    work.write("hello.huros", HELLO.as_bytes());
    let mut command = work.command(&[OsStr::new("compile"), OsStr::new("hello.huros")]);
    command.env("HUROS_STAGE0_LLVM", &tools);
    let output = command.output().expect("huros runs");
    assert_status(&output, 4);
    assert!(text(&output.stderr).contains("is not of LLVM 23.1.7"), "{}", text(&output.stderr));
}

#[test]
fn a_file_name_that_is_not_utf8_is_an_invalid_command_line() {
    let work = Work::new("file-name");
    let name = OsStr::from_bytes(b"h\xFFi.huros");
    work.write(name, HELLO.as_bytes());
    for verb in ["compile", "check"] {
        let output = work.command(&[OsStr::new(verb), name]).output().expect("huros runs");
        assert_status(&output, 2);
        assert!(text(&output.stderr).contains("erratum E24"), "{}", text(&output.stderr));
    }
}

/// Only the executable of such a program is refused: it can be checked, and compiled to the other kinds of output.
#[test]
fn an_executable_named_like_a_build_folder_is_an_invalid_command_line() {
    for name in BUILD_FOLDER_NAMES {
        let work = Work::new(&format!("collision-{name}"));
        let source = format!("{name}.huros");
        work.write(&source, HELLO.as_bytes());
        for emitted in [&[][..], &["--emit", "object", "--emit", "executable"]] {
            let output = work.huros(&[&["compile", &source], emitted].concat());
            assert_status(&output, 2);
            let message = format!("the executable of {source} would be named {name}, ");
            assert!(text(&output.stderr).contains(&message), "{}", text(&output.stderr));
            assert!(text(&output.stderr).contains("erratum E21"), "{}", text(&output.stderr));
        }
        assert!(!work.path.join("compiled").exists());
        assert_status(&work.huros(&["check", &source]), 0);
        for kind in EMITTED_KINDS.into_iter().filter(|&kind| kind != "executable") {
            assert_status(&work.huros(&["compile", &source, "--emit", kind]), 0);
        }
        let written = [".ll", ".o", ".s"].map(|extension| format!("{HOST}/debug/modules/{name}{extension}"));
        assert_eq!(files_below(&work.path.join("compiled")), written);
    }
}

#[test]
fn output_larger_than_the_buffer_arrives_whole() {
    let work = Work::new("large");
    work.write("large.huros", large_output_program().as_bytes());
    assert_status(&work.huros(&["compile", "large.huros"]), 0);
    let run = Command::new(work.executable("large")).output().expect("the executable runs");
    assert!(run.status.success());
    let expected: String = format!("{LARGE_OUTPUT_TEXT}\n").repeat(LARGE_OUTPUT_LINES);
    assert_eq!(run.stdout.len(), expected.len());
    assert_eq!(text(&run.stdout), expected);
}

#[test]
fn a_closed_pipe_does_not_end_the_program_with_sigpipe() {
    let work = Work::new("pipe");
    work.write("large.huros", large_output_program().as_bytes());
    assert_status(&work.huros(&["compile", "large.huros"]), 0);
    let mut child = Command::new(work.executable("large")).stdout(Stdio::piped()).spawn().expect("the executable runs");
    let mut reader = child.stdout.take().expect("standard output is piped");
    let mut start = [0u8; 1000];
    reader.read_exact(&mut start).expect("the program writes");
    drop(reader);
    let status = child.wait().expect("the program ends");
    assert_eq!(status.signal(), None, "the program ended by a signal");
    assert!(status.success());
}

#[test]
fn help_prints_the_usage_of_the_command() {
    let work = Work::new("help");
    let check = work.huros(&["check", "anything.huros", "--help"]);
    assert_status(&check, 0);
    assert_eq!(first_line(&check.stdout), "usage: huros check [SOURCE] [OPTIONS]");
    let general = work.huros(&["--help"]);
    assert_status(&general, 0);
    assert_eq!(first_line(&general.stdout), "usage: huros COMMAND [SOURCE] [OPTIONS]");
    let version = work.huros(&["--version"]);
    assert_status(&version, 0);
    assert_eq!(text(&version.stdout), "huros 0.1.0 (stage 0), LLVM 23.1.7\n");
}

/// Runs huros with one of its standard streams writing into a pipe whose reader has gone.
fn with_closed_stream(work: &Work, arguments: &[&str], stream: &str) -> Output {
    let (reader, writer) = std::io::pipe().expect("a pipe can be made");
    drop(reader);
    let mut command = work.command(&arguments.iter().map(OsStr::new).collect::<Vec<_>>());
    match stream {
        "stdout" => command.stdout(writer),
        _ => command.stderr(writer),
    };
    command.output().expect("huros runs")
}

#[test]
fn a_closed_output_stream_is_an_internal_error_not_a_panic() {
    let work = Work::new("closed");
    work.write("unknown.huros", b"function main()\n    greet()\n");
    for arguments in [&["--help"][..], &["--version"], &["check", "anything.huros", "--help"]] {
        let output = with_closed_stream(&work, arguments, "stdout");
        assert_status(&output, 4);
        assert_eq!(
            first_line(&output.stderr),
            "internal error in huros 0.1.0 stage 0, phase driver: cannot write to standard output: Broken pipe (os error 32)"
        );
    }
    for arguments in [&["frobnicate"][..], &["run", "unknown.huros"], &["check", "unknown.huros"]] {
        let output = with_closed_stream(&work, arguments, "stderr");
        assert_eq!(output.status.code(), Some(4), "{arguments:?}");
    }
}

#[test]
fn emit_writes_only_the_kinds_asked_for() {
    let work = Work::new("emit");
    work.write("hello.huros", HELLO.as_bytes());
    let cases = [
        ("llvm", vec![format!("{HOST}/debug/modules/hello.ll")]),
        ("assembly", vec![format!("{HOST}/debug/modules/hello.s")]),
        ("object", vec![format!("{HOST}/debug/modules/hello.o")]),
    ];
    for (kind, files) in cases {
        let compiled = work.path.join("compiled");
        if compiled.exists() {
            fs::remove_dir_all(&compiled).expect("the folder can be removed");
        }
        assert_status(&work.huros(&["compile", "hello.huros", "--emit", kind]), 0);
        assert_eq!(files_below(&compiled), files, "{kind}");
    }
}

#[test]
fn an_invalid_command_line_comes_before_any_refusal() {
    let work = Work::new("precedence");
    work.write("hello.huros", HELLO.as_bytes());
    for arguments in [
        &["compile", "missing.huros", "--color", "always"][..],
        &["compile", "hello.huros", "--color", "always", "--profile", "fast"],
        &["check", "hello.huros", "--target", "thumbv7em-none-eabihf", "--target", "bogus"],
        &["compile", "hello.huros", "--report", "checks", "--profile", "fast"],
    ] {
        assert_status(&work.huros(arguments), 2);
    }
}

/// Commands that stage 0 does not implement are refused only after their command line is checked.
#[test]
fn commands_that_stage_0_does_not_implement_are_validated_first() {
    let work = Work::new("unimplemented");
    work.write("hello.huros", HELLO.as_bytes());
    for name in BUILD_FOLDER_NAMES {
        let source = format!("{name}.huros");
        work.write(&source, HELLO.as_bytes());
        let output = work.huros(&["run", &source]);
        assert_status(&output, 2);
        assert!(text(&output.stderr).contains("erratum E21"), "{}", text(&output.stderr));
    }
    for arguments in [
        &["run", "--jobs", "0"][..],
        &["fetch", "--color", "blue"],
        &["test", "hello.huros", "--target", "bogus"],
        &["test", "hello.huros", "--documentation", "maybe"],
        &["run", "missing.huros"],
        &["new"],
        &["format", "--output", "build"],
    ] {
        assert_status(&work.huros(arguments), 2);
    }
    for arguments in
        [&["run", "hello.huros", "--", "--jobs", "0"][..], &["test", "hello.huros"], &["fetch", "--update"]]
    {
        let output = work.huros(arguments);
        assert_status(&output, 4);
        assert!(first_line(&output.stderr).contains("is not implemented yet"), "{arguments:?}");
    }
}

/// Erratum E21 holds for every target of the matrix, also those that stage 0 does not implement.
#[test]
fn an_executable_named_like_a_build_folder_is_refused_for_every_target() {
    let work = Work::new("everytarget");
    for name in BUILD_FOLDER_NAMES {
        let source = format!("{name}.huros");
        work.write(&source, HELLO.as_bytes());
        assert_status(&work.huros(&["compile", &source, "--target", "aarch64-unknown-linux-gnu"]), 2);
        let windows = "x86_64-pc-windows-msvc";
        assert_refused(&work.huros(&["compile", &source, "--target", windows]), &format!("the target {windows}"));
        for targets in [[windows, HOST], [HOST, windows]] {
            let output = work.huros(&["compile", &source, "--target", targets[0], "--target", targets[1]]);
            assert_status(&output, 2);
            assert!(text(&output.stderr).contains("erratum E21"), "{}", text(&output.stderr));
        }
    }
}

#[test]
fn diagnostics_appear_in_the_order_of_their_positions() {
    let work = Work::new("order");
    work.write("order.huros", b"function trap()\n    pass\n");
    let output = work.huros(&["compile", "order.huros"]);
    assert_status(&output, 1);
    let headers: Vec<&str> =
        text(&output.stderr).lines().filter(|line| !line.starts_with(' ') && !line.is_empty()).collect();
    assert_eq!(
        headers,
        ["error H0323 in order.huros at line 1, column 1", "warning W0205 in order.huros at line 1, column 10"]
    );
}
