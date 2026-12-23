# 0008. The conformance suite: format, generation and scope

Status: accepted in milestone 1. Origin: implementation team, following the project owner's instructions for the suite.

## Context

Section 10.1 places in `tests/` "the conformance suite: accepted programs with their exact expected output, rejected programs with their exact expected diagnostics, trap tests with the expected trap code, library tests, toolchain tests and per-target run configurations", and states that every example of the specification is in it. The project is built in milestones; a milestone is done only when every test in its scope passes and every earlier test still passes.

## Decision

### Generation

`tests/generate.py` writes the suite and can be rerun at any time; `python3 tests/generate.py --check` fails when the committed suite differs from a fresh generation, and the CI runs it. It reuses the specification's own tools, so the suite contains exactly what the PDF contains:

- the chapters' code samples, found with the fence pattern of `tools/build.py` after `tools/build.py` has expanded the generated sections, so that each case records the section number the PDF prints;
- the library examples of Chapter 9, built into programs by `example_program` of `tools/generators.py`, the same function the PDF build validates them with. The examples of `gpu.loadmodule` and `gpu.launch` embed `kernels.ptx`, which Section 9.20 calls "a file produced by compiling kernels such as the scale kernel of the mine example", so their cases hold the program of that example as `kernels.huros`, and the runner compiles it with the compiler under test. An example that declares a kernel is checked for `nvptx64-nvidia-cuda`, and a second case launches its kernel as Section 9.5 says that `huros test` does: with one block of 32 threads, and with a zero-filled buffer of 32 elements for each view and outputview. `huros test` itself finds such examples only in the library's own sources, since erratum E9 compiles an example of a user package as the body of a function;
- the toolchain vectors of Chapter 8: the content-hash test vector of Section 8.11, whose files the generator builds from their description and whose hash it recomputes, with the runner's implementation of Section 8.11, before writing the case; the canonical lockfile of Section 8.12, whose order it checks; the manifest of Section 8.9; the residual check report of Section 8.5; and the target identifiers of Section 8.10, which `huros targets` lists, from the data of the target matrix;
- the freestanding harness of Section 9.5, which the PDF renders from `FREESTANDING_HARNESS` of `tools/generators.py`, as a check case of its own for the reference board's target. This case and those of the library examples that run in the harness are packages whose manifest sets `build.resultregion` to 4096, with which Section 9.5 compiles the harness: without it, a freestanding target has no result region, and an example that creates a string is `H0408` (Section 5.7);
- `tests/curated.toml`, for programs that the specification describes without writing them out: the walking skeleton, one trap test for every trap code of Section 6.13, the packages of the toolchain cases, and a disposition for every finding of the specification's review log, whose programs the log describes in prose only. Every curated program must parse with the reference grammar validator, except that a program expected to fail with a lexical or syntax code may fail there with that same code. The validator's own divergences from the PDF are listed in decision 0013.

`tests/curated.toml` also holds overrides: an expectation that a generated case cannot take from the specification's blocks, such as the warnings that an erratum adds to a sample. An override names the case and sets its `compiler-warnings`, with the reason, and nothing else.

A trap case gives the first line of its trap report as a template, `trap CODE in FILE at line L, column C, in function NAME`, in which `{line}`, `{column}` and `{function}` stand for any value. The generator turns the template into the case's pattern, and fails unless the template names the case's trap code and source file. The column is never pinned, since the specification does not fix which token of an operation a trap names; the line and the function are pinned wherever the source fixes them. A trap inside a library function, which has no location in the program that the specification fixes, pins the code only.

The generator reads the findings tables of `documentation/specification/review-log.md` and fails unless every finding has at least one entry in `tests/curated.toml`. A finding whose text, resolution or refinement names several rules, codes or behaviours has one entry for each, told apart by `part`, and the summaries of its entries together say what the finding says, so `coverage.md` shows a part that has no program instead of hiding it. Each entry has one disposition: `program`, a rejected program with the code the specification names for the rule, with the errata where it names none or several; `accepted`, a program that the corrected specification accepts, which becomes a check case; `run`, a program with the output the finding fixes, which `stdout-repeat` repeats where the program prints one line many times, and the text of standard error and the exit status where the program fails; `trap`, a program that traps with the code given; `sample`, the other cases of the suite that show the finding, generated or curated, named by their directories under `tests/`; or `none`, with the reason, for a finding that changes neither what a program means nor what a command of the toolchain does, because it concerns the text of the document, its external claims or the CI description, or for a behaviour that no test can produce or observe, such as one that rests on an assumption or on an obligation of unchecked code. A behaviour that only some hosts can show, such as one that needs a GPU, has a program that requires the capability. `tests/safety/review-log/coverage.md` quotes every finding of the log with its resolution, and lists for each of its entries the test, the cases that cover it or the reason. After the tables of cycles 6 and 7 the log refines some of their resolutions in prose. The `refinement` entries of `tests/curated.toml` name the finding that each of these sentences is about, and the page quotes them after its resolution; the generator fails unless the log says each of them of its cycle, and unless a list that the log introduces as refining the resolutions of named findings is quoted completely. A program case takes its `section` from the first section that its rule cites.

The generator refuses an entry of `tests/curated.toml` that gives a field which nothing reads for its kind, its procedure or its disposition, since the case would then check less than the entry says. It also refuses a case for a target that is not one of the identifiers of Section 8.10, since every configuration would skip it; a case whose program embeds a file that the case neither holds nor builds, since a correct compiler rejects it with H0316, unless that is the code which the case expects; and a case whose program creates a string on a freestanding target without a manifest that sets `build.resultregion`, since a correct compiler rejects it with H0408 at the string, whatever the case is about (Section 5.7). GPU kernel modules and BPF programs have no result region whatever the manifest says (Section 6.12), so for these targets such a case must expect H0408.

### Declaration warnings

Every case that the compiler accepts lists the warnings that errata E19 and E23 require at the declarations of its source, in the order of their positions, and the generator checks them. It finds the module-level declarations of the program with the reference validator's tokens and computes W0101, W0102 and W0205 at their names, from the names that W0205 covers: the builtins of Table 4, read from the specification's data, and the prelude's types and interfaces, which it compares with the sample of Section 9.4. A name elsewhere in the program that could give W0101 or W0102 where a body declares it must have one listed warning at one of its places, since the generator does not find declarations inside bodies. A case that lists any other warning of these three codes fails the generation. The generator checks every other program of a `check`, `run`, `trap` or `toolchain` case in the same way, the modules of its packages and the kernels that it embeds, and these must need no such warning, since the runner accepts none for them.

### Requirements

A case's `requires` lists the capabilities that a target configuration must provide for the case to run. The generator derives them from the availability lines of the standard library (Section 9.5), whose text it compares with the specification's data so that a changed line fails the generation until it is read again: the capabilities of every module that the program imports, and of every function whose line singles it out and that the program names, through its module, an alias or a direct import. A program that runs, or traps, also needs `hosted`, since `print` needs standard output (Section 9.2), and one that ends with a stack overflow, T0006, needs `stackreports`. A counterexample adds the capabilities that its program needs from the system, such as `posix`; one that requires `wasi` does not need `processes`, `permissions`, `backtraces` or `stackreports`, which WASI lacks, because it shows what happens there. For a case with a `target`, the generator derives none, since the target decides what its program can use. A case that requires a capability other than these fails the generation, because every configuration would skip it:

| Capability | Meaning |
|---|---|
| `hosted` | an operating system gives the program standard streams, time and the hosted layer (Section 9.1) |
| `threads`, `filesystem`, `sockets` | the system has threads, a file system or sockets, as the availability lines of `threads`, `sync`, `filesystem` and `network` require |
| `processes` | the system creates child processes and gives process identifiers, unlike WASI and Emscripten (`process.spawn`, `spawnwith`, `currentdirectory`, `identifier`) |
| `permissions` | the file system has permissions, unlike WASI (`filesystem.setreadonly`, `setmode`) |
| `backtraces` | the program can walk its own stack, unlike WebAssembly (`diagnostics.backtrace`) |
| `stackreports` | a stack overflow writes a trap report, unlike on WebAssembly, whose trap path for it is the unreachable instruction (Section 6.13) |
| `atomics64` | atomic operations up to 64 bits (`atomics`) |
| `gpu-host` | the host functions of `gpu`, which the examples of Section 9.20 call with or without a GPU |
| `nvptx` | a GPU that runs kernels for `nvptx64-nvidia-cuda`, and its driver |
| `x64` | the architecture is x86-64, so `target.architecture == x64` holds |
| `posix` | a POSIX system with pthreads, pipes and the standard utilities such as `true` |
| `bytefilenames` | file names are byte strings, so a name need not be valid UTF-8 |
| `windows` | a Windows system |
| `wasi` | a WebAssembly system with WASI, of any version |

A sample followed by an Output block becomes a run case whose standard output must equal the block, line feed included; a Standard error block likewise fixes standard error, and a sample with an Output block and no Standard error block must write nothing there. A sample whose Standard error block is a trap report becomes a trap case, whose standard error must begin with the block, since a report shows its backtrace after the lines the block shows (erratum E22). A rejected sample becomes a reject case whose compiler output must equal its Compiler diagnostic block, followed by one line feed. Huros statements become the body of `main` (Section 1.3). Any other sample is a check case, which `huros check` must accept. The generator refuses an accepted sample with a Compiler diagnostic block, since no case would check what the block says.

### Layout

The generator owns `tests/lexical`, `syntax`, `types`, `safety`, `semantics`, `library` and `toolchain`, and rewrites them completely. `tests/targets` and the files directly in `tests/` are written by hand. Each case is a directory holding `test.toml`, its source files, and `expected.stdout`, `expected.stderr`, `expected.diagnostic` or `expected.lock` where an exact text is expected. `test.toml` gives:

| Field | Meaning |
|---|---|
| `kind` | `check`, `run`, `trap`, `reject`, `reject-code` or `toolchain` |
| `milestone` | the milestone whose scope contains the case |
| `title`, `origin` | what the case shows and where it comes from: a chapter source line, a library entry, a curated entry or a review-log finding |
| `section` | the section of the PDF that the case comes from, or that its rule cites |
| `source` | the file, or the package directory, given to `huros` |
| `kernels` | for a `run` case whose program embeds GPU kernels, the file of the kernels. Before it compiles the program, the runner compiles this file for `nvptx64-nvidia-cuda`, which must succeed without a warning, and puts the PTX text file that Section 8.2 names beside it |
| `target` | the target identifier given with `--target`, when not the host |
| `requires` | the capabilities that the case needs, as described above |
| `command` | for `reject-code`: `check`, or `compile` for errors found after code generation |
| `code` | the expected diagnostic code of a `reject-code` case, the trap code of a trap case, or the code of the first error of a `fetch` case that fails |
| `rule` | for a review-log case, the rule of the specification or errata that decides it, with its section |
| `file` | for a `reject-code` case of a package, the file that the diagnostic names |
| `exit-status` | for a `run` case whose program fails, the exit status it ends with; without the field, 0 |
| `compiler-warnings` | for `check`, `run` and `trap` cases, the headers of the warnings that the compiler must print, without the word `warning`; the compiler must print nothing else |
| `stdout` | `exact`, compared with `expected.stdout`, or `any` |
| `stderr` | `exact`, compared with `expected.stderr`; `prefix`, which `expected.stderr` must begin; `empty`; `any`; or `pattern`, which the first line must match |
| `stderr-pattern` | the regular expression of the `pattern` mode |
| `procedure` | for `toolchain` cases, the procedure below that checks the case |
| `content-hash` | for the `content-hash` procedure, the content hash it expects |
| `profile` | for the `package-run` and `compile-output` procedures, the profile given with `--profile`; without the field, the option is not given |
| `command-statuses` | for the `command-statuses` procedure, a table of command lines without the word `huros`, their words separated by one space each, with the exit status of Section 8.8 that each ends with |
| `standard-input` | for the `command-statuses` procedure, the text that every command line gets as its standard input; without the field, it is empty and at its end, as it is for every other command and program that the runner starts |
| `output` | for the `compile-output` procedure, the path of the file that `huros compile` writes, below the folder of the case's target and profile (Section 8.2). The case gives one of the next three fields with it |
| `output-pattern` | a regular expression, in the syntax of Python's `re` module, that the bytes of the output must match from their first |
| `archive-symbols` | the symbols in the index of the static archive, in any order |
| `dwarf-version` | the version of DWARF in the first unit header of the Windows executable's debug information (Section 7.7) |
| `hosted-targets`, `freestanding-targets` | for the `targets-list` procedure, the target identifiers of the two kinds of Section 8.10 |
| `fetch-status` | for the `fetch` procedure, the exit status of `huros fetch` |
| `symbolic-links`, `undecodable-paths`, `executable-files` | for the `fetch` procedure, files of the case's releases that the commit of the release holds in a way of its own (Section 8.11): as a symbolic link to the path that the file gives, or under a path that ends with the byte 0xFF, which UTF-8 does not have, neither of which a package may contain; or with the mode of an executable, which its content hash leaves out. They reach the commit through git's index, so the case itself holds only files that every file system has |
| `vendored` | for the `fetch` procedure, the folders that `huros fetch --vendor` writes, each with the package whose files it holds, named as in a `content` placeholder |
| `unchecked-lines` | for the `fetch`, `audit` and `unchecked-report` procedures, the lines of the unchecked report, in order, each with its seven fields as Section 8.5 writes them, separated by tabs. `{any}` stands for a field that Section 8.5 leaves open: the spelling of the kind of an item, the version of the root package or of a path dependency, the line of an item that takes several lines, such as an unchecked function with its documentation, the last field of an item that has neither a reason nor a safety text, and, in the line of a replaced linker script or start-up code, every field but the package, the content hash and the path of the script. `{content}`, in an `audit` or `unchecked-report` case, stands for the content hash of the package whose lines the case gives |
| `dependency`, `audit-status` | for the `audit` procedure, the name of the dependency, and the exit status that H0807 gives (erratum E32) |

A `reject` case passes when `huros` exits with status 1 and its standard error equals `expected.diagnostic`, the text of the Compiler diagnostic block, whose last line ends with its line feed; the generator checks that each block ends with exactly one. A `reject-code` case passes when `huros` exits with status 1 and its first error line is `error CODE in FILE at line L, column C`; the specification names only the code for these programs. A `check` case passes when `huros check` exits with status 0 and prints exactly the warnings listed, in order, and nothing else: every line of its standard error is a header of Section 8.13, a line indented under one, or empty, and the headers are exactly the warnings listed. A `run` case is compiled into the default output folder of Section 8.2, under the same rule for the compiler's standard error, and passes when the program ends with the exit status of the case and its streams match. A trap case passes when the program ends with the abort signal of Section 6.13 and its standard error matches.

The program of a `run` case for a freestanding target writes its output to the serial port of the target's reference board and never ends, as the programs of Section 9.5 do. Once the runner has such a target (milestone 10), it starts the program in the emulator of the board and waits until the port has sent as many bytes as the expected output holds, or until the time limit of a run has passed. Two seconds later it stops the emulator. The case passes when everything that the port has sent until then equals `expected.stdout`, so a program that writes more than it should fails.

A `toolchain` case holds one package or more under its directory, the one to work on in `package`, and passes when its procedure does. Every procedure runs `huros` in `package` with `--color never`, with `HUROS_CACHE` naming an empty folder of the case's own (Section 8.11), and with a git configuration that sets `core.autocrlf` to `true`, the default of Git for Windows, so a compiler that hashes or vendors the files of a checkout, rather than the bytes that git stores, fails the cases that compare content hashes. That git, and the git with which the suite makes its repositories, read nothing else that the machine sets: no `GIT_` variable of the environment, no configuration, attributes or ignore file of the user or the system, and no template folder, so a case never depends on them:

| Procedure | What it runs, and when the case passes |
|---|---|
| `report-checks` | `huros check --report checks`: the package is accepted as a `check` case is, and standard output equals `expected.stdout` (Section 8.5) |
| `manifest-reads` | `huros check --offline` on the annotated manifest of Section 8.9, in a package that holds every file the manifest needs, its path dependency included: every field is read, and with an empty cache the dependencies from git cannot be fetched, so `huros` exits with status 3 and its first error is `H1006` in `huros.toml` |
| `content-hash` | the package is committed to a new local git repository, and a second package that depends on it at that commit through its `file:` address runs `huros fetch`: the command exits with status 0, and the lockfile records exactly the content hash that the case gives for the package (Sections 8.11 and 8.12) |
| `fetch` | each release of the case's repositories, `repositories/NAME/RELEASE`, is committed in version order to a new local git repository and tagged `vRELEASE`, and `huros fetch` runs: it exits with `fetch-status`, and then either its first error has the case's `code` or, without a code, the lockfile it writes equals `expected.lock` byte for byte (Sections 8.11 and 8.12, errata E7, E8 and E32). A case with `vendored` runs `huros fetch --vendor`: the vendor folder then holds exactly the folders named, each with the files of its package, and the attributes file of Section 8.11, the only one below it (erratum E35); `huros compile` builds the package from it once the repositories and the cache are gone; and after one byte is added to a vendored file, `huros compile` exits with status 3 and its first error is `H1005`. A case without `vendored` leaves no vendor folder, since every later build would use it. In a case with `unchecked-lines`, `huros check --report unchecked` then exits with status 0 and writes exactly those lines, with the selected release as the version of a package, or its commit where a tag, a branch or a commit selects it (Section 8.5) |
| `audit` | of the lines that `huros check --report unchecked` writes, those of the dependency named by `dependency` are `unchecked-lines`, each with the content hash of the whole dependency (Sections 5.11 and 8.5); the audit value of those lines, appended to the last table of the package's manifest, `[dependencies.NAME]`, lets `huros compile` build the package; once the files of `change` replace the dependency's, `huros compile` exits with `audit-status` and its first error is `H0807` |
| `package-run` | `huros run`, with `--profile` when the case names a profile: it exits with status 0, and standard output equals `expected.stdout` |
| `command-statuses` | every command line of the case in its order, for the case's target when it names one: each ends with the exit status given for it (Section 8.8). A case about tests gives 0 for `test`, so every test and documentation example passes, and 1 for a selection of tests that fail (Section 8.4) |
| `compile-output` | `huros compile`, for the case's target and with its profile: the package is accepted as a `check` case is, and the file `output` has the property that the case gives of it (Sections 7.7 and 8.2) |
| `targets-list` | `huros targets`: it exits with status 0 and prints one line for each target of the case and no other line, each with one identifier and the word `hosted` or `freestanding` that holds for it, among whatever else says whether the support package is installed (Sections 8.7 and 8.10) |
| `unchecked-report` | `huros check --report unchecked`, for the case's target: it exits with status 0 and writes exactly `unchecked-lines` (Section 8.5) |
| `lockfile-canonical` | nothing at run time: the generator checks that the lockfile of Section 8.12 is in the canonical order before it writes the case, and the runner reports the case as skipped with that reason; the unit tests of the lockfile writer compare their output with the file |

A `fetch` case writes its repositories' addresses and the values that git gives them as placeholders, which the runner replaces: `{repository:NAME}`, the `file:` address of the repository NAME; `{commit:NAME@RELEASE}`, the commit of a release; `{shortcommit:NAME@RELEASE}`, the first twelve digits of that commit; and `{content:NAME@RELEASE}` or `{content:NAME@RELEASE/DIRECTORY}`, the content hash of Section 8.11, with erratum E35, of the package at the root of a release or in a directory of it, which the runner computes from the bytes that git stores in the commit. Placeholders stand only in manifests, where those of a release name repositories only, in `expected.lock`, in `unchecked-lines`, and in the names of vendor folders, where only `shortcommit` stands; the generator checks that every one names a repository, release or package of the case, that every manifest of a release states that release as its version, and that `vendored` names exactly the packages with a content hash in `expected.lock`. An error that a fetch case expects is pinned by its code alone, since a dependency's files lie in the cache, whose paths the specification does not fix.

### Scope

Each case belongs to the milestone whose phase decides it:

| Cases | Milestone |
|---|---|
| the walking skeleton, and the invalid command lines | 1 |
| lexical diagnostics (`H00xx`) | 2 |
| syntax diagnostics (`H01xx`) | 3 |
| name, type and conformance diagnostics (`H02xx`, `H03xx`, `H09xx`), except `H0328` | 4 |
| flow diagnostics (`H04xx` to `H08xx`, and `H0328`, which the first flow analysis reports), and every rejected program that imports a standard library module | 5 |
| check cases without standard library imports | 5 |
| run and trap cases without standard library imports, outside Chapter 9, and rejected programs whose error only `huros compile` finds, after code generation | 6 |
| run and check cases that import the standard library, and every library example | 7 |
| the other toolchain cases, and cases that need a package manifest | 8 |
| cases for a target other than the host | 10 |

Milestone 5 therefore provides the declarations of the library functions and types that the rejected programs of Section 5.12 use, since those programs must produce their diagnostics byte for byte in milestone 5. A counterexample whose rule an erratum decides that a later milestone implements names that milestone, as c08-f08a names milestone 4 for erratum E26.

### Running

`python3 tests/run.py --compiler PATH --milestone N` runs every case of milestone N and below, in parallel, and exits with status 1 when any fails. An invalid command line ends it with status 2 before any case runs: a compiler that is missing or cannot be run, a target without a configuration, a milestone other than 1 to 10, fewer jobs than one, a log that cannot be written, a folder for `--keep` that cannot be written or is not empty, since it would mix two runs, or a `--filter` that leaves no case in scope, since a run of nothing would look like one that passed. A case in scope whose target or capability the target configuration in `tests/targets/` does not provide is reported as skipped, with the reason, and never as passed. A case that the runner cannot finish, for instance because the system refuses it a file, fails alone, with the traceback in the log, and the others still run. The log says that the run has not ended until the runner replaces it with the outcomes at the end, and a log that cannot be written then gives status 1 even when every case passed.

### Scripts

The scripts and their modules are files directly in `tests/`, since Section 10.1 gives the subdirectories of `tests/`:

| Script | Modules |
|---|---|
| `generate.py`, which builds the cases of the curated programs, checks every case, and writes or compares the suite | `cases.py`, a case, its milestone and the files it writes; `specification.py`, the specification's sources and tools; `sample_cases.py`, the cases of the chapters' samples; `library_cases.py`, those of the library's examples and of the freestanding harness; `capabilities.py`, the requirements; `declaration_warnings.py`, the warnings of errata E19 and E23; `result_regions.py`, the result region that a program for a freestanding target needs to create a string; `toolchain_cases.py`, `command_cases.py` and `dependency_cases.py`, the toolchain cases, and what those about commands and those about dependencies expect; `review_log.py`, the findings of the review log and what it refines in their resolutions; `counterexamples.py`, the cases of the findings' programs and the coverage page |
| `run.py`, which selects the cases, compiles and runs their programs, and reports the outcomes | `commands.py`, the commands that it runs and where `huros compile` writes, which the generator uses too; `git_commands.py`, those of git and the configuration they see; `expectations.py`, the checks of what a compiler and a program write; `procedures.py` and `dependency_procedures.py`, the procedures of the toolchain cases; `object_files.py`, what they read in archives and executables; `packages.py`, their content hashes, placeholders, git repositories and vendor folders; `unchecked_reports.py`, the unchecked reports they compare. The generator uses the content hashes, the placeholders and the fields of an unchecked report too |

`test_generator.py`, `test_cases.py`, `test_review_log.py`, `test_counterexamples.py` and `test_toolchain_cases.py` test the first script, and `test_runner.py`, `test_expectations.py`, `test_packages.py`, `test_procedures.py` and `test_command_procedures.py` the second: the writing and the comparing of the suite, the section numbers and the blocks of the chapters, the cases of samples, examples, vectors and findings and what is refused of each, the milestones, the trap report templates and their patterns, the TOML they write, the reading of the review log, the requirements, the declaration warnings, the result regions, the paths, overrides and refusals of curated entries, the symbol names and command lines that curated entries take from the errata and from Chapter 8, the checks of standard error, the exit statuses, the selection of cases, the runner's own command line, log and exit statuses, the commands it runs and what reaches them from the machine, the files that a content hash covers, the repositories made of a case's releases, the reading of archives and executables, whole and cut off, and every procedure of the runner against a stand-in compiler. `stand_in_compiler.py` writes the stand-ins; the one of the content-hash and fetch procedures is `stand_in_resolver.py`, which resolves, vendors, verifies and reports dependencies as Sections 8.5, 8.11 and 8.12 and errata E7, E8, E32 and E35 state and shares no code with the runner or the generator, so the expected lockfiles, vendor folders and unchecked reports are checked against a second reading of the rules. It serves the kinds of dependency that the cases have, which its documentation lists, and stops at any other. The CI runs the tests with the specification job.

## Consequences

- Every expected output in the suite is a text of the specification or of an erratum, or, for the hand-written programs of the review log, a code, output or trap named by the rule that decides the finding.
- The review log cannot gain a finding that the suite does not account for: the generator fails until `tests/curated.toml` gives it a disposition.
- A change to the specification's sources is reflected in the suite by rerunning the generator, and the CI fails until the regenerated suite is committed.

## Goals and sections

G2, G3; Sections 1.3, 8.4, 9.5 and 10.1.
