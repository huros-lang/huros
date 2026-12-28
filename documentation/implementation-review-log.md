# Implementation review log

This log records the independent review cycles of the implementation of Huros. Each milestone ends with review cycles that reach sign-off before the next milestone starts. The implementation team never approves its own work: each cycle gives a new reviewer, who starts without context, a snapshot of the specification PDF, its errata, an archive of the repository at the reviewed commit, and the complete test log; the reviewer builds the archive, runs its tests, and reviews it adversarially.

A finding is **blocking** when it is a deviation from the specification or its errata, a safety hole, a failing or missing required test, or a false claim; every other finding is **non-blocking**. Every finding is fixed, blocking or not, before the next cycle.

## Milestones

| Milestone | Scope |
|---|---|
| 1 | Repository skeleton, decision records, errata, conformance-suite generator, CI for the first host target, and the walking skeleton: a program whose `main` prints `hello`, through every phase to a running executable on `x86_64-unknown-linux-gnu` |
| 2 | The complete lexer and layout of Chapter 2 and Appendix A, with differential tests against `tools/hurosparse.py` |
| 3 | The complete parser of Chapter 3 and Appendix A, and the diagnostic format of Section 8.13 |
| 4 | The resolver, type checker and inference of Chapters 4 and 6 |
| 5 | The flow IR and the safety rules of Chapter 5, effect summaries and stack bounds |
| 6 | Code generation, ABI lowering, residual checks, traps, the runtime support library and `pragma region` |
| 7 | The standard library, in the layer order of Chapter 9 |
| 8 | The toolchain of Chapter 8 |
| 9 | Stage 1 in Huros, the bootstrap chain and the reproducibility check |
| 10 | The remaining targets of Chapter 11, benchmarks, installers and editor integrations |

## Cycles

### Milestone 1, cycle 1

Reviewed commit 577b2e8. **Verdict:** no sign-off, with 15 blocking and 12 non-blocking findings. The report is kept in the cycle's snapshot folder.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | `.github/workflows/ci.yml`; no `rust-toolchain.toml` | The lint step failed on the current stable Rust, 1.100.1, with four lints, so CI depended on the day it ran. | Rust 1.100.1 is pinned in `compiler/stage0/rust-toolchain.toml`, which CI installs with `rustup install`; the four lints are fixed. Decision 0002 and `README.md` name the pin. Done in 6ca42f1, before this log existed. |
| 2 | Blocking | `frontend/src/check.rs`, `backend/src/emit.rs` | Recursion compiled without the T0006 trap path: a recursive `main` died with SIGSEGV and lost its last buffer of output. | `huros compile` refuses, with exit status 4 in the backend phase, a cycle of calls and a chain through more than 4096 functions (`backend/src/stack.rs`, decision 0011). `huros check` still accepted recursion, until cycle 2, finding 1. Unit tests and an integration test. |
| 3 | Blocking | `frontend/src/parser.rs`, `ast.rs` | Documentation with an invalid `parameter`, `see` or `fails` field was accepted. | Documentation is refused with exit status 4 until milestone 4 checks its fields; erratum E25 gives the code of the `fails` rule. Parser tests with the finding's three programs. |
| 4 | Blocking | `frontend/src/lexer.rs` | A multi-line comment after a continuation operator, outside brackets, was rejected with H0004. | H0004 only inside brackets (Section 2.3, rule 6). Lexer tests for both cases; the validator's divergence is listed in decision 0013 since cycle 2, finding 18. |
| 5 | Blocking | `frontend/src/lexer.rs` | A tab after the first token was H0002. | H0011 after the first token, on a line or in a hole; H0002 before the first token of every physical line. Tests with positions. |
| 6 | Blocking | `frontend/src/lexer.rs` | U+0080 to U+009F were accepted in string literals. | Erratum E18 defines control characters as Unicode Cc; they are H0016 in strings and H0011 outside. Boundary tests at U+001F, U+007F, U+0080, U+0085, U+009F and U+00A0. |
| 7 | Blocking | `frontend/src/lexer.rs` | Digits after `.` ignored the decimal-literal rules. | After `.`, digits follow the decimal-literal production with the H0010 rules. Tests for `x.01`, `x.0_1`, `x.0abc`, `x.1e5`, `x.0x1`, `x.1_`, `0x1.8P3` and `x.1_0`. |
| 8 | Blocking | `frontend/src/token.rs`, `check.rs` | W0101 and W0102 were never reported. | Both are reported where a declaration introduces the name (erratum E19), and `--quiet` leaves them out. Tests. |
| 9 | Blocking | `frontend/src/check.rs` | Prelude functions such as `compare` and `format` were reported as unknown names. | `frontend/src/prelude.rs` holds every prelude name; those not implemented are refused with exit status 4. Erratum E23 fixes which names W0205 covers. Tests. |
| 10 | Blocking | `driver/src/pipeline.rs`, `base/src/source.rs` | Erratum E17 positions counted the byte order mark. | `SourceFile::from_bytes` counts from after the mark, and E17 says so. Unit tests, and integration tests of E16 and E17 with and without a mark. |
| 11 | Blocking | `driver/src/main.rs` | Some exit status 4 messages named no phase. | Every one names `driver`, `backend` or `linker` (`base::diagnostic::internal_error`, the phase of `ToolError`); decision 0012. Integration tests. |
| 12 | Blocking | `driver/src/main.rs` | An argument that is not UTF-8 made stage 0 panic with status 101. | Arguments are read as OS strings; text arguments that are not UTF-8 are exit status 2, and so is a file name that is not UTF-8 (erratum E24). Unit and integration tests. |
| 13 | Blocking | `driver/src/pipeline.rs`, decision 0007 | The build folder held a `runtime/` directory, and `runtime.huros` or `modules.huros` could not be compiled. | The runtime object is built in a temporary directory, removed after linking, and its IR has a fixed source name; erratum E21 makes an executable named `modules` or `reports` exit status 2. Decision 0007 updated; an integration test checks the files written. Cycle 2, finding 3, corrected the claim that this is exactly the tree of Section 8.2, which also holds interface files. |
| 14 | Blocking | `errata.md`, E11 | The E11 resolution was a list, not the owner's single paragraph. | No change. `errata.md` holds the owner's resolution exactly as the owner gave it, as a list; the copy that the reviewer compared it with had been flattened in the cycle's instructions, which now quote the owner's text as given. |
| 15 | Blocking | `tests/curated.toml`, `coverage.md`, decision 0008 | Many review-log findings that describe a program had no test and no row. | The generator reads the review log and fails unless every finding has a disposition. All 345 findings have one (352 entries); 67 new programs (25 rejected, 37 accepted, 4 run, 1 trap) include the 17 programs and 5 accepted cases the finding names. Erratum E26 gives the code of one of them. Decision 0008 corrected. |
| 16 | Non-blocking | `errata.md` | Citations of E3, E13, E15 and E17 were inaccurate. | E15 cites pages 67 and 95 to 97, E3 page 135; E13's problem names what the PDF leaves undefined; E17 states that it extends H0011. |
| 17 | Non-blocking | `tests/safety/example-overflow-1` | The trap report of Section 5.12.25 could not be matched exactly, since a report holds a backtrace. | Erratum E22; trap samples compare their Standard error block as a prefix. |
| 18 | Non-blocking | decisions 0001, 0002, 0008, 0009 | The records contradicted each other or the PDF, and T0002 had no curated trap test. | 0001 and 0009 reconciled, with the interim divergence from Sections 7.9 and 7.12 stated; 0002 names the right linkers; a T0002 trap test was added. |
| 19 | Non-blocking | decisions | Several team decisions had no record. | Decisions 0011 and 0012; 0007 records the buffer and the terminal test, 0009 the linker flags; erratum E20 gives H0307 for a statement that is not a call. |
| 20 | Non-blocking | `parser.rs`, `ast.rs`, `arguments.rs`, `check.rs`, `base` | Dead code: an unreachable branch, unread fields and test-only functions. | The statement decides what follows an expression, so the assignment branch is reached; the unread fields, spans and functions are removed. |
| 21 | Non-blocking | ten locations | Item and module documentation written as plain block comments. | `/*!` and `/**` at every listed location. |
| 22 | Non-blocking | `lexer.rs`, `sha256.rs` | Unnamed magic values. | Named constants for the escapes; the general category test for E18; the SHA-256 constants were named in 6ca42f1. |
| 23 | Non-blocking | tests | The driver, the runtime and several boundaries had no test, and the runner always passed `--output` and ignored the compiler's output. | Thirteen integration tests of the driver, lexer and width boundary tests; the runner compiles into the default folder and checks the compiler's standard error against `compiler-warnings`. |
| 24 | Non-blocking | suite metadata | Missing sections, an incomplete field table and a wrong citation. | Every case has a section; decision 0008 lists every field; the report case cites Section 5.12.23. |
| 25 | Non-blocking | lexer and parser | 50,000 nested calls overflowed stage 0's stack. | Nesting deeper than 256 levels is refused with exit status 4 (decision 0011). Tests at the limit. |
| 26 | Non-blocking | `driver/src/main.rs` | `--help` after a command printed the general usage. | It prints the usage of the command (`driver/src/help.rs`). Tests. |
| 27 | Non-blocking | test log, this log, `documentation/guide/README.md` | Results without commands, an empty Cycles section, and a README without its milestone. | The test log prints every command before its output; this section; the guide's README names milestones 8 and 10. |

**Fixed in** 2112191, 6ddde89 and the commit that adds this entry. The message of 6ddde89 counts 62 new programs; the generated suite has 67, as the table states.

**Verification**, on the commit that adds this entry, with rustc 1.100.1, LLVM 23.1.7 and Python 3.13.18; the cycle 2 snapshot holds the full log:

- `cargo fmt --check` and `cargo clippy --all-targets --locked -- --deny warnings`: no findings.
- `cargo test --locked`: 97 tests passed: base 15, frontend 45, flow 1, backend 12, driver 11 unit tests and 13 integration tests.
- `cargo build --release --locked`: success.
- `python3 -m unittest test_hurosparse`: 46 tests passed.
- `python3 tests/generate.py --check`: the suite matches a fresh generation of 543 cases (78 check, 24 reject, 86 reject-code, 337 run, 4 toolchain, 14 trap).
- `tests/run.py --milestone 1`: 1 passed of 1.
- `tests/run.py --milestone 10`: 6 passed, 506 failed and 31 skipped of 543. Every failure is either an exit status 4 refusal of a construct beyond milestone 1 (502) or a toolchain case that the runner has no procedure for yet (4); no case is accepted or rejected wrongly.
- The walking skeleton compiled in two directories gives byte-identical executables and objects, and the build folder holds only the executable and `modules/hello.o`.

### Milestone 1, cycle 2

Reviewed commit d45bd33. **Verdict:** no sign-off, with 7 blocking and 14 non-blocking findings. The report is kept in the cycle's snapshot folder.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | `frontend/src/check.rs` | `huros check` accepted recursive functions that rule 6 of Section 4.18 rejects with H0303. | `frontend/src/cycles.rs` finds the functions on cycles of calls with an iterative search, and a function on a cycle whose result type is omitted and inferred is H0303 at its name. Erratum E27: an exported function, whose omitted result type means nothing, may recurse. Unit tests of self, mutual and unreachable cycles and of a chain of 200,000 functions, and an integration test; decision 0011 item 2 corrected. |
| 2 | Blocking | `driver/src/main.rs` | A closed standard output or standard error made stage 0 panic with exit status 101. | `driver/src/output.rs` writes and flushes each line and returns the failure, which is exit status 4 in phase `driver`, `cannot write to standard output: ...`; a failure to report it is ignored. Decision 0012 item 4; an integration test with a closed pipe expects the exact message. |
| 3 | Blocking | `driver/src/pipeline.rs`, decision 0007, the driver's tests | No interface file was written, while decision 0007 and a test claimed exactly the tree of Section 8.2. | Decision 0011 item 7 records that interface files come with milestone 8 (erratum E6); decision 0007 and the test, now `compile_writes_the_executable_and_the_object`, claim only the files written; erratum E28 states which files each kind of `--emit` writes. |
| 4 | Blocking | `tests/curated.toml` | The pattern of the T0002 trap test had a doubled backslash, so it could never match. | A trap case gives the first line of its report as a template with `{line}`, `{column}` and `{function}`; the generator builds the pattern and fails unless the template names the case's code and file. `tests/test_scripts.py` checks every template's pattern against its report. |
| 5 | Blocking | `tests/library/standard-interfaces-1` | The case expected no warnings, while erratum E23 gives it eleven W0205 warnings. | `[[override]]` entries of `tests/curated.toml` set the warnings of a generated case; this one lists the eleven headers. |
| 6 | Blocking | `tests/curated.toml`, c08-f16 | H0206 was expected in `main.huros`, but the specification reports it when the manifest is read. | A counterexample may name the file of its diagnostic; c08-f16 names `huros.toml`. |
| 7 | Blocking | `tests/curated.toml` | Wrong `none` and `sample` dispositions for findings whose programs can be written. | Programs for the nine findings named (c02-f13, c09-f11, c12-f12a and b, c12-f21a to e, c13-f06, c16-f03, c21-f01, c21-f02a and b, c21-f12). Every other `none` and `sample` entry was audited against the definitions of decision 0008, now stated as "changes no program's meaning" or "no test can produce": programs for c04-f05, c04-f12a to d, c15-f10, c16-f01, c18-f14, c20-f03 and c21-f05; c01-f06, c03-f08, c06-f12, c09-f09, c12-f18, c15-f12, c16-f08, c17-f03, c17-f12 and c21-f04 covered by named cases; c13-f14, c21-f06 and c21-f09 covered by the new toolchain cases `profile-defaults`, `interface-reached-declarations` and `documentation-example-scope`; and the reasons of the other toolchain findings no longer promise later tests. 25 new programs: 9 rejected, 4 accepted, 8 run and 4 trapping. |
| 8 | Non-blocking | decision 0011 | The partial diagnostic format and the files that `--emit` writes were unrecorded. | Decision 0011 item 8 records the format until milestone 3 and that stage 0 stops at its first error; erratum E28 states the files of each kind, which stage 0 writes. |
| 9 | Non-blocking | `driver/src/pipeline.rs` | Refusals of what stage 0 does not implement came before exit status 2 for invalid command lines. | The whole command line, the source included, is validated before anything is refused; decision 0012 item 2 states the order. An integration test. |
| 10 | Non-blocking | `driver/src/pipeline.rs` | E16's H0323 was printed after warnings with later positions. | The error and the warnings are printed in the order of their positions. An integration test. |
| 11 | Non-blocking | `base`, `frontend`, `backend` | Dead code. | `LANGUAGE_VERSION`, `Token::is_keyword` and the backend's dependency on the front end are removed, and the entry of `ModuleInput` is no longer optional. |
| 12 | Non-blocking | `backend/src/symbol.rs`, `emit.rs`, `frontend/src/lexer.rs` | An unnamed magic value and deep nesting. | `HASH_PREFIX_DIGITS` and `PRINTABLE_ASCII` are named; the lexer's numeric literal length is split into `based_digit` and `based_literal_length`. |
| 13 | Non-blocking | `libraries/runtime/linux.ll` | The results of `signal` and of the mutex calls were ignored. | Each is checked, and a failure, which these arguments leave the system library no documented reason for, ends the process with `abort`; decision 0007 item 6 says why. |
| 14 | Non-blocking | the snapshot's `conformance-m1.log` | A log without its command, produced with LLVM 18, contradicted the test log. | Both conformance logs come from `--log` options of commands that the test log shows; the verification script sets `HUROS_STAGE0_LLVM`. |
| 15 | Non-blocking | decision 0008, `tests/run.py` | Toolchain cases had no pass criterion. | Decision 0008 defines the procedures `report-checks`, `manifest-reads`, `content-hash`, `test-passes`, `package-run` and `lockfile-canonical`, and `tests/run.py` implements them, with `HUROS_CACHE` naming an empty folder of each case. Tests against a stand-in compiler. |
| 16 | Non-blocking | `tests/generate.py` | Library cases ignored the availability lines. | Requirements come from the availability line of every module a program imports and of every function a line singles out, compared with the specification's data; `tests/targets/x86_64-unknown-linux-gnu.toml` lists its capabilities. |
| 17 | Non-blocking | `tests/generate.py` | The freestanding harness of Section 9.5 had no case of its own. | `library/freestanding-harness`, a check case for `thumbv7em-none-eabihf`. |
| 18 | Non-blocking | decisions | The validator's divergences and the positions of lexical diagnostics were unrecorded. | Decision 0013 lists each divergence with its input, checked by running stage 0 and the validator on it; erratum E29 fixes the position of every lexical code. |
| 19 | Non-blocking | `documentation/specification/tools/lint.py` | An em dash character in the repository. | The four dash characters of the lint's table are written as escapes; its output is unchanged, which a run before and after showed. Cycle 3, finding 6, found that run vacuous, since `python3 lint.py` checks nothing; a comparison of the two versions' tables replaced it. |
| 20 | Non-blocking | `backend/src/tools.rs` | The LLVM version check matched a substring, so 23.1.70 passed. | The whole version token after the tool's label must equal the release. A unit test. |
| 21 | Non-blocking | `tests/run.py` | The scripts had no tests, and the runner checked only diagnostic headers. | Every line of the compiler's standard error must be a header, a line indented under one, or empty. `tests/test_scripts.py`, 37 tests of both scripts, runs in the CI's specification job. |

**Fixed in** 42ef545 (stage 0), 13aae60 (the suite) and the commit that adds this entry (the records).

**Verification**, on the commit that adds this entry, with rustc 1.100.1, LLVM 23.1.7 and Python 3.13.18; the cycle 3 snapshot holds the full log:

- `cargo fmt --check` and `cargo clippy --all-targets --locked -- --deny warnings`: no findings.
- `cargo test --locked`: 107 tests passed: base 15, frontend 49, flow 1, backend 13, driver 11 unit tests and 18 integration tests.
- `cargo build --release --locked`: success.
- `python3 -m unittest test_hurosparse`: 46 tests passed; `python3 lint.py`: no findings, which says nothing, since run as a script it checks nothing (cycle 3, finding 6).
- `python3 -m unittest discover -s tests -p test_scripts.py`: 37 tests passed.
- `python3 tests/generate.py --check`: the suite matches a fresh generation of 572 cases (83 check, 24 reject, 95 reject-code, 345 run, 7 toolchain, 18 trap).
- `tests/run.py --milestone 1`: 1 passed of 1.
- `tests/run.py --milestone 10`: 6 passed, 532 failed and 34 skipped of 572. Every failure is an exit status 4 refusal of a construct, command or option beyond milestone 1 (521 in the parser, 9 in the driver, 2 in the checker); no case is accepted or rejected wrongly. The skips are cases for other targets (30), cases that need `nvptx` or `windows` (3), and the lockfile case, which the generator checks.
- The walking skeleton compiled in two directories gives byte-identical executables and objects, and the build folder holds the executable and `modules/hello.o`.

### Milestone 1, cycle 3

Reviewed commit 13ebe29. **Verdict:** no sign-off, with 4 blocking and 10 non-blocking findings. The report is kept in the cycle's snapshot folder. The reviewer reproduced every result of the test log.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | `tests/run.py` | A `reject` case expected an empty line after the diagnostic, so no correct compiler could pass the 24 rejected samples. | The compiler's standard error must equal the Compiler diagnostic block exactly; the generator checks that each block ends with one line feed. A test runs a `reject` case against a stand-in that prints the block, and one that adds an empty line. Decision 0008 states the rule. |
| 2 | Blocking | `tests/curated.toml`, c21-f05 | The program declared a module-level `replace`, a builtin of Table 4, without the W0205 that erratum E23 gives it. | The function is named `overwrite`. The generator computes W0101, W0102 and W0205 at module-level declarations, and requires a listed warning at a place of each other name that could warn, for every accepted program of one file, and for every file of an accepted case since cycle 9, finding 9; every case agrees. Tests of the computation; decision 0008 describes it. |
| 3 | Blocking | `frontend/src/lexer.rs` | The condition "the line has at least one token before it" of Section 2.2.1 was applied to the logical line, giving H0022 where the PDF gives none. | The condition is applied to the physical line. A lexer test with the reviewer's input; decision 0013 lists the validator's divergence on it. |
| 4 | Blocking | `driver/src/scratch.rs` | `eprintln!` in `Drop` could panic when standard error was closed and the temporary directory could not be removed. | A successful build removes the directory with `remove`, whose failure is an internal error of the driver; `Drop` writes its report through `print_error` and ignores a failure to write it. Unit tests of both paths; decisions 0007 and 0012. |
| 5 | Non-blocking | `driver/src/arguments.rs`, `pipeline.rs` | Options after an unimplemented command, and erratum E21 for unimplemented targets, were not validated before refusals. | The grammar of every command of Sections 8.1 to 8.7 is checked, options that may not be repeated included, then targets, source, profile and E21 for every target of the matrix, before anything is refused; Section 8.2's executable extensions are derived for every identifier. Unit tests of every command line of Chapter 8 and of invalid ones, integration tests of the reviewer's command lines, and a test that each command's help lists its grammar's options. Decision 0012 items 2 and 3. |
| 6 | Non-blocking | `lint.py`, the test log, CI, decision 0013 | `python3 lint.py` checks nothing, so the claims made from it were vacuous, and the edit contradicted decision 0013. | `.github/scripts/forbidden_characters.py` checks every file for U+2014 and runs in CI and in the test log; a run with a planted dash failed with exit status 1. A comparison of the tables of `lint.py` before and after the edit, in the test log, shows them equal. Decision 0013 allows edits that leave the tools' results the same. The cycle 2 entry is annotated. |
| 7 | Non-blocking | `errata.md` E26, c08-f08 | E26 misstated its problem, and its case was in milestone 3 while E26 is implemented in milestone 4. | E26 cites Section 3.7's H0101 and states what it leaves open; a counterexample may name a later milestone, and c08-f08 names milestone 4. |
| 8 | Non-blocking | `tests/curated.toml`, c19-f04, c21-f11 | Two findings about default symbol names claimed coverage by the walking skeleton, which observes no symbol. | c21-f11 runs a program that calls its exported `answer` through a foreign declaration named `_H16f68b351d472b5fa67symbols6answer`, which links only if E11 and E13 hold; c19-f04 is covered by it. |
| 9 | Non-blocking | `frontend/src/lexer.rs` | E29's positions were untested for 13 codes. | A table test asserts the line and column of every lexical code that stage 0 reports. |
| 10 | Non-blocking | `frontend/src/check.rs` | The positions of H0201, H0205, H0301 and H0325 were unrecorded. | Erratum E30 states them, with W0205; a table test asserts each, and one the warnings at declarations. |
| 11 | Non-blocking | `tests/generate.py` | A two-line `#` comment. | One line. |
| 12 | Non-blocking | `base`, `frontend` | Production code that only tests exercised: `why`, labels with several spans, the payloads of holes and documentation tokens. | H0303 has a `why` line; a label has one span; holes and documentation tokens keep no payload until the milestones that parse them. |
| 13 | Non-blocking | `tests/run.py` | A failure to remove a case's work directory was ignored silently. | It is reported on standard error. |
| 14 | Non-blocking | the test log | Commands were printed without their quoting, and the environment and the creation of `hello.huros` were not shown. | Every command is printed quoted as it runs, the environment settings and the file creation included. |

**Fixed in** 1833693 (stage 0), 6b38f9b (the suite) and the commit that adds this entry (the records).

**Verification**, on the commit that adds this entry, with rustc 1.100.1, LLVM 23.1.7 and Python 3.13.18; the cycle 4 snapshot holds the full log:

- `python3 .github/scripts/forbidden_characters.py`: no forbidden character in 1,670 files; the tables of `lint.py` equal those of d45bd33.
- `cargo fmt --check` and `cargo clippy --all-targets --locked -- --deny warnings`: no findings.
- `cargo test --locked`: 118 tests passed: base 14, frontend 52, flow 1, backend 14, driver 17 unit tests and 20 integration tests.
- `cargo build --release --locked`: success.
- `python3 -m unittest test_hurosparse`: 46 tests passed.
- `python3 -m unittest discover -s tests -p test_scripts.py`: 42 tests passed.
- `python3 tests/generate.py --check`: the suite matches a fresh generation of 573 cases (83 check, 24 reject, 95 reject-code, 346 run, 7 toolchain, 18 trap).
- `tests/run.py --milestone 1`: 1 passed of 1.
- `tests/run.py --milestone 10`: 6 passed, 533 failed and 34 skipped of 573. Every failure is an exit status 4 refusal of a construct, command or option beyond milestone 1 (522 in the parser, 9 in the driver, 2 in the checker); no case is accepted or rejected wrongly. The skips are cases for other targets (30), cases that need `nvptx` or `windows` (3), and the lockfile case, which the generator checks.
- The walking skeleton compiled in two directories gives byte-identical executables and objects, and the build folder holds the executable and `modules/hello.o`.

### Milestone 1, cycle 4

Reviewed commit d1c448d. **Verdict:** no sign-off, with 4 blocking and 9 non-blocking findings. The report is kept in the cycle's snapshot folder. The reviewer reproduced every result of the test log.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | `.github/scripts/`, decision 0005, `README.md` | `.github/scripts/` was an unrecorded addition to the tree of Section 10.1, and two documents said that the tree had three additions. | The em dash check is a step of `.github/workflows/ci.yml`: a `git grep` that tells a found character (status 0) from none (1) and from an error (above 1). `.github` holds only `workflows/`, so decision 0005 and the README are true again, and decision 0005 says where such checks go. The test log runs the step's own script, read from the workflow; a planted dash makes it exit with status 1, and a directory outside git with 128. |
| 2 | Blocking | `tests/curated.toml` | Four review-log findings whose resolutions change programs had the disposition `none`: c21-f08, c01-f22, c21-f07 and c05-f12. | Two runner procedures. `fetch` commits each release of a case's repositories to a local git repository, tagged `vRELEASE`, runs `huros fetch`, and compares the lockfile byte for byte, or the exit status and the first error's code. `audit` checks the lines of the unchecked report, appends their audit value to the manifest, and requires H0807 once checked code in another module of the dependency changes. New cases: erratum E7's selection, where a replaced revision's request keeps counting (c21-f07, c05-f12); a path dependency inside and outside its repository (c21-f08); the audit value (c05-f15, c12-f13, c14-f11, c15-f09); and, for c01-f22, a thread handle destroyed without `wait` or `detach`, H0313, H0314 and H0315. Erratum E32 gives the exit status of H0807 and of E8's H1003. An audit of every other `none` entry against the resolution text made c02-f17, c02-f23, c04-f09 and c13-f10 samples, c09-f05, c17-f16 and c19-f08 rejected programs, c12-f11 a run case and c18-f11 an accepted program, and made the reasons of c04-f17, c13-f15, c18-f12 and c19-f07 precise. A stand-in that resolves dependencies as E7 and E8 state writes exactly the expected lockfiles, and expecting the selection that E7 rules out fails against it. Decision 0008 describes both procedures and their placeholders. |
| 3 | Blocking | `tests/curated.toml`, `trap-T0012-heap` | The case pinned a line and a function for a trap that `memory.heap` raises inside the library, which neither the specification nor decision 0008 fixes. | It pins the code only; a curated trap case without a template pins the code, as a counterexample does. |
| 4 | Blocking | `frontend/src/parser.rs` | A chain of a million call suffixes built a syntax tree whose drop overflowed the stack, ending stage 0 with status 134. | A call of the result of a call, which milestone 1 does not implement, is refused under decision 0010, so a chain never deepens the tree; decision 0011 says how milestone 3 counts chains. A parser test refuses chains of 2, 3 and 100,000 calls. An integration test refuses a million, as a statement and as an argument, with `check` and with `compile`, with exit status 4 in the parser phase; against the previous parser it ends by a signal. |
| 5 | Non-blocking | `base/src/diagnostic.rs` | `impl From<Box<Diagnostic>> for Failure` was unused. | Removed. |
| 6 | Non-blocking | `tests/generate.py`, `tests/run.py` | Five module-level descriptions stood before the constants they describe. | Each stands directly after its constant; the other constants of the prelude group have one-line comments. |
| 7 | Non-blocking | `driver/src/pipeline.rs`, `frontend/src/parser.rs` | Unreachable branches stood for invariants that the types did not carry. | `Implemented` names the commands that stage 0 implements. `run` takes it and validates its own command line, and the refusals return the source file and the targets to build, so no `unreachable!` or `expect` remains; the parser takes the function's name from the token it matched. A unit test of `Implemented`. |
| 8 | Non-blocking | `tests/generate.py` | The trap case taken from a sample had no `code`. | `chapter_cases` sets it from the report's first line. |
| 9 | Non-blocking | `backend/src/target.rs` | The `.exe` extension of Cygwin executables was an unrecorded reading. | Erratum E31 gives the extension of Cygwin executables and of the freestanding targets that two of Section 8.2's rules name; the comment and the test cite it. |
| 10 | Non-blocking | `frontend/src/prelude.rs` | `fromparts`, a type property of Section 9.3, was listed among the prelude's members. | Removed, so a plain call of it is H0201, as for `size`; a unit test of four type properties. |
| 11 | Non-blocking | `tests/generate.py` | A failure to remove a category of the old suite was ignored. | Only a missing category is ignored; any other failure is reported with its path, and the generator exits with status 1. |
| 12 | Non-blocking | decision 0007 | The decision did not say that every executable links the whole runtime. | Item 6 says so, why, and that milestone 6 splits the runtime as Section 7.11 requires. |
| 13 | Non-blocking | `README.md` | The build and test commands ran Cargo from the repository root, where `rustup` ignores the pin. | Cargo runs in `compiler/stage0`, as in CI. |

**Also fixed**: while writing the audit case, Section 6.9's rule for module paths showed that `toolchain/interface-reached-declarations` imported `helpers`, a module that its dependency does not have: the file `source/library.huros` of the package `helpers` is the module `helpers.library`. The case imports `twice` from `helpers.library`.

**Fixed in** 900bdf3 (stage 0 and errata E31 and E32), 13b7eba (the suite, CI and decisions 0005 and 0008) and the commit that adds this entry (the records).

**Verification**, with rustc 1.100.1, LLVM 23.1.7 and Python 3.13.18; the cycle 5 snapshot holds the full log:

- The em dash step of the workflow: no file holds the character; the tables of `lint.py` equal those of d45bd33.
- `cargo fmt --check` and `cargo clippy --all-targets --locked -- --deny warnings`: no findings.
- `cargo test --locked`: 122 tests passed: base 14, frontend 54, flow 1, backend 14, driver 18 unit tests and 21 integration tests.
- `cargo build --release --locked`: success.
- `python3 -m unittest test_hurosparse`: 46 tests passed.
- `python3 -m unittest discover -s tests -p test_scripts.py`: 46 tests passed.
- `python3 tests/generate.py --check`: the suite matches a fresh generation of 586 cases (84 check, 24 reject, 101 reject-code, 348 run, 11 toolchain, 18 trap).
- `tests/run.py --milestone 1`: 1 passed of 1.
- `tests/run.py --milestone 10`: 6 passed, 546 failed and 34 skipped of 586. Every failure is an exit status 4 refusal of a construct, command or option beyond milestone 1 (531 in the parser, 13 in the driver, 2 in the checker); no case is accepted or rejected wrongly. The skips are cases for other targets (30), cases that need `nvptx` or `windows` (3), and the lockfile case, which the generator checks.
- The walking skeleton compiled in two directories gives byte-identical executables and objects, and the build folder holds the executable and `modules/hello.o`.

### Milestone 1, cycle 5

Reviewed commit 1ffa7f1. **Verdict:** no sign-off, with 2 blocking and 6 non-blocking findings. The report is kept in the cycle's snapshot folder. The reviewer reproduced every result of the test log, confirmed every resolution of cycle 4, and fuzzed stage 0 against the reference validator with about 7,500 generated files.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | `frontend/src/lexer.rs` | A hole that holds `as` and a format specification but no expression, such as `"{as hex}"`, was H0018, which Section 2.9.5 gives only for an empty hole; `{as}` gave H0019 and `{as as}` H0018. | H0018 is reported only for a hole that holds no token. A hole whose first token is `as` has no expression, which the grammar of Appendix A.1 rejects with H0101 in the parser, so the lexer reports nothing for it, and its format specification is checked only once an expression precedes it; until milestone 3 the parser refuses interpolation with exit status 4. A lexer test covers `{as hex}`, `{as}`, `{as as}` and `{ as width 3 }`, and the code table covers `{ }`. |
| 2 | Blocking | `errata.md` E31 | The resolution's last sentence gave every target it did not name no extension, Windows included, which contradicts Section 8.2 and the implementation. | The resolution says that a Cygwin executable takes `.exe` as a Windows one does, and that a target to which neither Section 8.2 nor E31 gives an extension takes none. |
| 3 | Non-blocking | decision 0013 | Seven inputs on which stage 0 and the validator differ were not listed. | Each is a row of item 3 with the PDF's answer and its rule, stage 0's and the validator's: a comment or documentation body line indented with a tab, a tab-only line after a comment body, `0_1`, `1é`, `é`, and a hole whose first token is `as`; each was rerun on both. |
| 4 | Non-blocking | `errata.md` E21, E32 | E32 cited its codes at sections that do not define them and decided only some errors about dependencies; E21 did not cite the sections of `package.name` and H1003. | E32 cites Sections 5.11 and 8.13 with their pages and decides every error in a dependency's manifest, H1001, H1002 and H1003, with H0807, as exit status 3, and every error in the root package's own manifest or in the sources of any package as exit status 1. E21 cites Sections 8.9 and 8.13. |
| 5 | Non-blocking | `frontend/src/token.rs` | The `words!` macro generated `FixedType::ALL` and `Symbol::from_spelling`, which nothing used, and `Keyword::ALL`, which only a test used. | Each class of words lists the lookups it uses: `Keyword` has `from_spelling` and, for the unit tests only, `ALL`; `Symbol` has `ALL`; `FixedType` has `from_spelling`. |
| 6 | Non-blocking | `frontend/src/check.rs` | The W0102 message repeated the width bounds as literals. | The message is built from `SMALLEST_SIGNED_WIDTH`, `SMALLEST_UNSIGNED_WIDTH` and `LARGEST_WIDTH`, which `token.rs` exports; its text is unchanged. |
| 7 | Non-blocking | `driver/tests/command_line.rs` | No test exercised output on a terminal, the `release` and `small` profiles, `--output`, or a source outside the working directory. | One integration test builds a source in a subdirectory with each built-in profile and with `--output`, runs every executable, and compares the files of both output folders with Section 8.2; another runs a program under `script` of util-linux, which gives it a pseudo-terminal, and checks every line with the terminal's carriage returns. |
| 8 | Non-blocking | `driver/src/help.rs`, `frontend/src/lexer.rs` | The help of `check` did not say that `--target` repeats, and the H0011 message for a lone `!` said that it may appear only inside strings. | The help says so, and a unit test checks that every usage calls an option repeatable exactly when the grammar accepts it more than once. The H0011 message for a character that Section 2.10 uses only inside longer symbols names those symbols, `!=` for `!`; a unit test checks both messages. |

**Also fixed**: CI failed on 7f339d0, the first commit of this entry, in the unit test `a_failure_to_remove_on_drop_does_not_panic`: every scratch directory of a process tried the names `huros-stage0-PROCESS-0` onwards, so a test running in parallel took the name that another had just freed, and found a directory where it expected its file. Each directory now takes the next number of a counter that the process shares, so no name is taken twice; the unit test `a_freed_name_is_not_taken_again` fails with the previous naming and passes with this one.

**Fixed in** bc093b9, 7f339d0 (the records) and the commit that adds this paragraph (the scratch directory names).

**Verification**, with rustc 1.100.1, LLVM 23.1.7 and Python 3.13.18; the cycle 6 snapshot holds the full log:

- The em dash step of the workflow: no file holds the character; the tables of `lint.py` equal those of d45bd33.
- `cargo fmt --check` and `cargo clippy --all-targets --locked -- --deny warnings`: no findings.
- `cargo test --locked`: 128 tests passed: base 14, frontend 56, flow 1, backend 14, driver 20 unit tests and 23 integration tests.
- `cargo build --release --locked`: success.
- `python3 -m unittest test_hurosparse`: 46 tests passed.
- `python3 -m unittest discover -s tests -p test_scripts.py`: 46 tests passed.
- `python3 tests/generate.py --check`: the suite matches a fresh generation of 586 cases (84 check, 24 reject, 101 reject-code, 348 run, 11 toolchain, 18 trap).
- `tests/run.py --milestone 1`: 1 passed of 1.
- `tests/run.py --milestone 10`: 6 passed, 546 failed and 34 skipped of 586. Every failure is an exit status 4 refusal of a construct, command or option beyond milestone 1 (531 in the parser, 13 in the driver, 2 in the checker); no case is accepted or rejected wrongly. The skips are cases for other targets (30), cases that need `nvptx` or `windows` (3), and the lockfile case, which the generator checks.
- The walking skeleton compiled in two directories gives byte-identical executables and objects, and the build folder holds the executable and `modules/hello.o`.

### Milestone 1, cycle 6

Reviewed commit c459ba5. **Verdict:** no sign-off, with 1 blocking and 9 non-blocking findings. The report is kept in the cycle's snapshot folder. The reviewer reproduced every result of the test log, rechecked the resolutions of cycle 5, and compared stage 0 with the reference validator on 9,000 generated files and with two models of the milestone's rules on 4,500 generated programs.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | `tests/curated.toml`, `coverage.md` | Programs of the specification's review log for H0321, H0809 and H0415 were missing, and curated summaries left out the parts of findings that had no program, so the coverage page did not show the gaps. | Every finding was read again, text and resolution, against its entries. A finding that names several rules, codes or behaviours has one entry for each, and the summaries of its entries together say everything that it says (decision 0008). The 345 findings have 536 entries instead of 365: 204 rejected programs, 50 accepted ones, 66 with a fixed output, 5 that trap, 113 covered by other cases, and 98 without a program, each with its reason. The programs for H0321, H0809 and H0415 are there, and H0011, H0309, H0318 and H0321, H0404, H0415, H0416 and H0809 are new among the codes. Seventeen findings lost the disposition `none`: thirteen of them, about what the commands of `huros` accept and write, have toolchain cases with four new procedures of the runner (`command-statuses`, `compile-output`, `targets-list`, `unchecked-report`) or the vendor folder of `fetch`. `coverage.md` quotes every finding with its resolution above its entries, so a missing part shows there. This entry first said that every program was there. Cycle 7, findings 3, 4 and 8, named parts of 20 findings for which the entries gave no program and did not say so. |
| 2 | Non-blocking | decision 0013 | Member numbers with an underscore, on which stage 0 and the validator differ, were not listed. | Rows for an underscore that does not separate two digits or follows a first digit 0, and for one that separates digits, each rerun on both tools; the two rows of member numbers that existed name their whole class. |
| 3 | Non-blocking | `driver/tests/command_line.rs` | The terminal test passed whether or not the runtime took the terminal path. | The test counts the program's write calls, from `/proc/self/io`: one for each line on a pseudo-terminal, and one for all of the output into a pipe. With the terminal path switched off in the runtime, it fails. |
| 4 | Non-blocking | `driver/tests/command_line.rs` | No test covered the name `reports` of erratum E21. | The three tests of E21 run with both names, for `compile` and `run`. |
| 5 | Non-blocking | the stand-in of the fetch procedure | The stand-in left its clones in the temporary folder and kept one selection for each repository and directory, not for each compatibility line as erratum E7 states. | `tests/stand_in_resolver.py`, a program of its own that shares no code with the runner or the generator, keeps its clones in a temporary directory that it removes, and selects for each repository and compatibility line. Decision 0008 names the kinds of dependency that it serves, and it stops at any other. |
| 6 | Non-blocking | `errata.md` E23 | The example `result == less` is an expression that the specification rejects. | The example is `result is less`. |
| 7 | Non-blocking | `errata.md` E27 | The goal did not describe the resolution. | The goal says what the resolution does: the header of a function decides alone whether the function may be on a cycle of calls. |
| 8 | Non-blocking | `toolchain/manifest-every-field` | The case had two errors, and nothing fixes which a compiler reports first. | The package has its main module and every file that the manifest names, and the path dependency `shared` stands beside it, so H1006 for the dependencies from git is the only error. |
| 9 | Non-blocking | `safety/review-log/c18-f07` | The program broke a second rule. | `pair` is declared with `where T is type`; the case is `c18-f07a`. |
| 10 | Non-blocking | `driver/src/scratch.rs`, decision 0007 | The private temporary directory could be read by every user. | It is created with mode 0700 on Unix systems, which a unit test checks; decision 0007 and the module's documentation say who can open it. |

**Errata from this work**: E33 gives the code of coercing an editing closure to an erased function type, E34 the line that a failing `main` writes, and E35 leaves a package's own `.gitattributes` files out of its content hash and its vendor folder. E32 covers H1008 for a package fetched from git. E16 no longer asks a kernel module, which has no entry function (Section 6.12), for one.

**Also fixed**:

- Git could convert the line endings of the suite's files on a system configured to, so the repository has a `.gitattributes` file that forbids it, which decision 0005 records, and the runner runs every toolchain procedure under a git configuration that converts line endings, so that a compiler that hashes a converted checkout fails.
- The generator refuses an entry of `tests/curated.toml` with a field that nothing reads, and a case for a target that Section 8.10 does not list, since either would check less than it says.
- A log that the runner could not write ended it with a traceback after every case had run. An invalid command line now ends it with exit status 2 before any case runs, except that `--keep`, `--jobs`, `--milestone` and a `--filter` that leaves no case were not checked until cycle 7, finding 7.
- `tests/generate.py`, `tests/run.py` and `tests/test_scripts.py` mixed several concerns. Each is split into modules with one concern each (decision 0008), in a commit that changes neither the generated suite nor the outcome of a case.

**Open for milestone 10**: `gpu.launch` starts a kernel by its name in the source (Section 9.20), while Section 7.5 and erratum E11 give a kernel without `pragma linkname` a symbol that only contains that name, and no rule says which functions a kernel module holds. Both need an erratum before kernel modules are implemented. The first answer has to let `launch` find `scale` by that name, as the example of `launch` and the counterexamples that launch kernels do (corrected in cycle 8, finding 2, which found that the suite depends on it).

**Fixed in** 7496b66 (stage 0), 7033232 (the suite and the errata), 7699626 (the split of the scripts), 89e15d4 (the toolchain cases and E16), c1b0603 (the runner's command line) and the commit that adds this entry (the records).

**Verification**, with rustc 1.100.1, LLVM 23.1.7 and Python 3.13.18; the cycle 7 snapshot holds the full log:

- The em dash step of the workflow: no file holds the character; the tables of `lint.py` equal those of d45bd33.
- `cargo fmt --check` and `cargo clippy --all-targets --locked -- --deny warnings`: no findings.
- `cargo test --locked`: 129 tests passed: base 14, frontend 56, flow 1, backend 14, driver 21 unit tests and 23 integration tests.
- `cargo build --release --locked`: success.
- `python3 -m unittest test_hurosparse`: 46 tests passed.
- `python3 -m unittest discover -s tests -p "test_*.py"`: 87 tests passed.
- `python3 tests/generate.py --check`: the suite matches a fresh generation of 768 cases (92 check, 24 reject, 204 reject-code, 399 run, 31 toolchain, 18 trap).
- `tests/run.py --milestone 1`: 2 passed of 2.
- `tests/run.py --milestone 10`: 8 passed, 678 failed and 82 skipped of 768. Every failure is an exit status 4 refusal of a construct, command or option beyond milestone 1 (651 in the parser, 25 in the driver, 2 in the checker); no case is accepted or rejected wrongly. The skips are cases for other targets (78), cases that need `nvptx` or `windows` (3), and the lockfile case, which the generator checks.
- The walking skeleton compiled in two directories gives byte-identical executables and objects, and the build folder holds the executable and `modules/hello.o`.

### Milestone 1, cycle 7

Reviewed commit 9e7996d. **Verdict:** no sign-off, with 7 blocking and 10 non-blocking findings. The report is kept in the cycle's snapshot folder. The reviewer reproduced every result of the test log, read the programs of the specification's review log against the findings that they stand for, compared stage 0 with the reference validator on about 48,000 generated files, and removed or changed checks of stage 0 and of the runner one at a time to see whether a test failed.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | `safety/review-log/c05-f05a` | The recursive function of the program had no stated result type, so the first error is H0303 and not the H0811 that the case expects. | The function states its result type, `never`, so H0811 is the only error. |
| 2 | Blocking | `safety/review-log/c13-f08` | A program for UEFI without a trap handler, which is H0808, was expected to be accepted. | The program declares a trap handler. |
| 3 | Blocking | `safety/review-log/c02-f22a` | The case about identifiers made only of underscores held none. | The program declares and uses `_` and `__` beside `__1`. |
| 4 | Blocking | `safety/review-log/c17-f02a` | The case claimed to show the expected type of the operand of `fail`, and no program of the suite did. | A function of the program declares `fails unsignedinteger8`, and its `fail 3` needs that type. |
| 5 | Blocking | `tests/packages.py` | A hooks folder, an ignore file or an attributes file of the user's git configuration changed what the suite's git commands did. | `tests/git_commands.py` runs every git command of the suite, and gives the compiler's own ones the same: no `GIT_` variable of the environment, no configuration, ignore or attributes file of the user or the system, and no template folder. A test builds a release under 18 such settings and compares its commit and content hash with those of a machine without any. |
| 6 | Non-blocking | `safety/review-log/c05-f10a` | The case compiled a program whose error `huros check` reports. | The case runs `huros check`. |
| 7 | Blocking | `tests/run.py` | `--keep` was not validated, a number of jobs or a milestone out of range was taken without a message, and a run without cases ended with status 0. | Decision 0008 lists every invalid command line. Each ends the runner with exit status 2 before any case runs, and a test gives each one. |
| 8 | Blocking | `tests/curated.toml`, `coverage.md` | Parts of 18 findings of the specification's review log had no program, and no entry said so. | All 21 cycles were read again, each finding and its resolution sentence by sentence against its entries, not only the 18 findings. The reading added 147 entries, for the parts named here and for those that it found itself, so the 345 findings have 683 entries: 279 rejected programs, 63 accepted ones, 103 with a fixed output, 8 that trap, 131 covered by other cases, and 99 without a program, each with its reason. Every new program was then read against the sections that its rule cites, and the 317 programs that did not change were read once more for an error that comes before the expected one; there was none. The entry of cycle 6 said that every program was there, which findings 3, 4 and 8 show to be false, and is corrected. The reading still left parts of findings without a program and took cases for something that they do not show (cycle 8, finding 1). |
| 9 | Non-blocking | `safety/review-log/c09-f05` | The initializer of a module-level constant broke a second rule, H0316. | The constant is an `optional of memory.shared of integer` with the value `none`, so H0314 is the only error. |
| 10 | Non-blocking | decision 0013 | Three classes of inputs on which stage 0 and the validator differ were not listed, and a row described `"{as}"` wrongly. | A row, or a wider one, for each class with the PDF's answer, and a row for `"{as}"`. Every row was run on both tools. |
| 11 | Non-blocking | `frontend/src/lexer.rs`, `errata.md` | No erratum gave the code of a hole that ends inside an open bracket, and its message was false. | Erratum E37: a closing bracket closes the innermost open bracket, which must be of its own kind (H0021), and the brace that ends a hole is H0101 when a bracket of the hole is open there. `frontend/src/brackets.rs` implements it, and the message says which bracket is open. |
| 12 | Non-blocking | `errata.md` E35 | The erratum called `vendor/.gitattributes` the only attributes file that applies to the vendored files. | It is the only one in the vendor folder, and those above it cannot turn a conversion on, because git lets the file nearest to a path decide each attribute. |
| 13 | Non-blocking | `driver/src/pipeline.rs` | A program with a long name could be checked but not compiled. | The files in the temporary directory have names of their own. The executable is linked there and then copied to its place, because `ld.lld` first writes a file whose name is eleven bytes longer than that of its output; without that, names of 245 to 249 bytes would still fail. A test compiles programs with the longest name, with `runtime` and with `program`, with every kind of output. |
| 14 | Non-blocking | `tools/highlight.py`, `tools/hurosparse.py` | A stacked comment, and a parameter that nothing read. | The comment is a docstring and the parameter is gone. Both versions of the tools give the same results on every source file of the suite, and decision 0013 names the edit. |
| 15 | Non-blocking | `tests/test_runner.py`, `tests/test_procedures.py` | A test passed without the check that it is named for, and five checks had no test. | Each of the six has a stand-in that breaks that rule alone, and the test compares the reason of the failure. |
| 16 | Non-blocking | stage 0's tests | Eight behaviours that the records or the PDF state had no test, nor had the case of finding 11. | Each has one. |
| 17 | Non-blocking | `driver/src/arguments.rs` | An empty `--output` was accepted and wrote into the working directory. | It is an invalid command line, exit status 2, for every command that takes the option (decision 0012). |

**Errata from this work**: E36 gives an indented first line of a file the code H0005. E37 says which opening bracket a closing bracket closes, and what the brace is that ends a hole while a bracket is open. E38 gives the code of a move out of an element or a field that a loan or a view leads to. E39 names the field that gives the kind of a BPF map, since the name that the kernel's loader library looks for is a keyword. E29 now says where a malformed format specification is reported and which milestone implements it, and E35 is reworded as finding 12 asks.

**Also fixed**:

- The lexer read digits after the word `as` as a member number when a dot stood before the word, as in `"{a. as 0x1}"`. The tokens of a hole's expression and those of its format specification are now kept apart.
- `huros compile` replaces an executable that is running instead of failing to write it.
- The runner read a missing expectation file as an empty text, and a lockfile that is not UTF-8 ended it with a traceback. A missing file is now an error, and a case that the runner cannot finish, whatever stops it, fails alone.
- A capability in a case's `requires` that no target configuration defines fails the generation, since every run would skip the case, and a program that requires WASI no longer needs capabilities that WASI lacks.
- The toolchain cases check more: a package fetched from git holds an executable file, whose mode its content hash leaves out; `huros fetch` without `--vendor` must leave no vendor folder; and the package of the audit case has an unchecked block of its own, which its dependency's audit value leaves out.
- The generator ignored a Compiler diagnostic block after an accepted sample, and wrote the source of a curated program to a path that it did not check. It refuses both now. No entry and no sample had either fault, so the suite is the same.
- The cases of the chapters' samples and of the library's examples were built in two long functions of `tests/generate.py` that no test reached. They are modules of their own, and there are tests for every module of the generator and of the runner (decision 0008).

**Mutation testing**: findings 15 and 16 name checks that no test decided, so the rest of the code was searched for others: it was changed in one place at a time, to see whether a test fails. Each change that passed led to a test, or to the removal of code that it showed to have no effect. The last runs:

- Stage 0, with `cargo-mutants` 27.1.0, which gives a function a plain result in place of its body, and changes operators, match arms and guards: 810 changes. 89 do not compile, and of the others all but 6 make a test fail or never end. Five of the six, four in the SHA-256 code and one in the reader of `\u` escapes, give the same results, and one is in code of `scratch.rs` that only systems other than Unix compile.
- The suite's scripts, with a script that removes calls and `raise` statements, inverts conditions, leaves out their operands, and changes numbers and returned values: 1,702 changes, 629 in the nine modules of the runner and 1,073 in the eleven of the generator. All but 21 make a test fail, or the comparison of the committed suite with a fresh generation. The 21 change time limits, the length of a quoted output, help texts, the `__main__` guards, which show only when a script itself runs, and values that make no difference.

**Differential testing**: the lexer of stage 0 was compared with the reference validator on the 905 different source files of the suite and on 760,000 inputs generated from seven seeds. Every difference is one that decision 0013 records. The program that compares them is part of milestone 2.

**Questions for the errata of later milestones**, which the specification leaves open and the reading for finding 8 collected:

- Milestone 3: where H0101 stands when the unexpected token is an indentation or the end of a hole.
- Milestone 4: whether `width` may stand twice in one hole, and the largest number that it takes; what "the body's own indentation" of a documentation block is when its lines differ (Section 2.4); how a `create` function builds a value of its own type inside the module that declares it (Section 3.4.2); and which pattern matches the success of a call without a result.
- Milestone 5: whether a closure may return a value that depends on what it captured, and what the result of a direct call of it then depends on (Section 5.6).
- Milestone 8: the vendor folders of two packages with the same name and selection; the text of `requested` when two manifests write one version differently; whether the lockfile records a package that only replaced revisions request (erratum E7); a file named `.git` in the content hash of a path dependency; the fields of the unchecked report that Section 8.5 leaves open; the exact lines of `huros targets`; and whether the file names in `modules` (erratum E28) come from module paths.
- Milestone 10: the question of the entry above, about `gpu.launch` and the symbols of kernels.

**Fixed in** 72eb46a and a6e46a4 (the lexer and errata E36 and E37), fc63e1b (the driver), b0424e9 (the tests of stage 0), d9078ed (the runner), 3af52c1 (errata E38 and E39, decision 0013 and the specification's tools), 4bf67d6 (the programs of the review log), 42f38a2 (a test of the parser), ad4c81c (the runner and its tests), f1b3b02 (the generator and its tests) and the commit that adds this entry (the records).

**Verification**, with rustc 1.100.1, LLVM 23.1.7 and Python 3.13.18; the cycle 8 snapshot holds the full log:

- The em dash step of the workflow: no file holds the character; the tables of `lint.py` equal those of d45bd33.
- `cargo fmt --check` and `cargo clippy --all-targets --locked -- --deny warnings`: no findings.
- `cargo test --locked`: 155 tests passed: base 15, frontend 72, flow 1, backend 15, driver 24 unit tests and 28 integration tests.
- `cargo build --release --locked`: success.
- `python3 -m unittest test_hurosparse`: 46 tests passed.
- `python3 -m unittest discover -s tests -p "test_*.py"`: 180 tests passed.
- `python3 tests/generate.py --check`: the suite matches a fresh generation of 896 cases (105 check, 24 reject, 279 reject-code, 436 run, 31 toolchain, 21 trap).
- `tests/run.py --milestone 1`: 2 passed of 2.
- `tests/run.py --milestone 10`: 8 passed, 792 failed and 96 skipped of 896. Every failure is an exit status 4 refusal of a construct, command or option beyond milestone 1 (764 in the parser, 26 in the driver, 2 in the checker); no case is accepted or rejected wrongly. The skips are cases for other targets (89), cases that need `wasi`, `nvptx` or `windows` (6), and the lockfile case, which the generator checks.
- The walking skeleton compiled in two directories gives byte-identical executables and objects, and the build folder holds the executable and `modules/hello.o`.

### Milestone 1, cycle 8

Reviewed commit ff41168. **Verdict:** no sign-off, with 2 blocking and 8 non-blocking findings. The report is kept in the cycle's snapshot folder. The reviewer reproduced every result of the test log, repeated the mutation run of stage 0 and that of five scripts, compared the lexers on 180,000 inputs from new seeds, compared stage 0 with a model of the checker and a recognizer of the grammar of their own on 22,800 generated programs, and read the findings of the specification's review log against their entries three times.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | `tests/curated.toml`, `coverage.md`, `tests/review_log.py` | Parts of 17 findings of the specification's review log had no program and no entry that said so, 12 entries named a case that a compiler with the defect passes, or one about something else, and `coverage.md` left out what the log refines after its tables. | Each part has a program, except three with a reason why no program shows them: the reserve of the trap stack, the register of the per-core state on Arm64, and a kernel function as a cleanup function. The 12 entries hold programs of their own, name a case that shows what they say, or give the reason. The generator reads what the log says after the table of a cycle, and fails unless the entries quote every refinement that the log lists. Then all 345 findings were read again with a question that cycle 7 did not ask: for each statement of a finding and of its resolution, would a compiler with the defect fail the case that stands for it? The answers changed the entries of more than 90 findings that the report does not name, and missed those of cycle 9, findings 2 to 8. Among other changes, 33 programs that were only accepted now run and have their output compared, and 8 entries whose reason was not true hold a program. The findings have 812 entries now: 354 rejected programs, 33 accepted ones, 176 with a fixed output, 9 that trap, 138 covered by other cases, and 102 without a program, each with its reason. Eight new toolchain cases show the parts that concern a command: the fields of a documentation example, the examples that `huros test` leaves out on a board and on WASI, the standard input of tests, the size of the trap stack, the items of the unchecked report, `target.os` on every system of the matrix, and the forms of a git address in a manifest. |
| 2 | Blocking | `tests/library/gpu/`, `tests/library_cases.py`, decision 0008, this log | The examples of `loadmodule` and `launch` embed `kernels.ptx`, which nothing provided, so no correct compiler passed their cases, and the entry of cycle 6 said that no case depends on the name by which `launch` finds a kernel. | The cases hold the program of the `mine` example, which the runner compiles for `nvptx64-nvidia-cuda` with the compiler under test before it compiles the example. The generator refuses a case whose program embeds a file that the case neither holds nor builds. The three examples that declare a kernel have a second case, which launches it as Section 9.5 says that `huros test` does. Decision 0008 records both, and the entry of cycle 6 is corrected. |
| 3 | Non-blocking | `c01-f12b`, `c02-f03c`, `c12-f02b` | The rules of three counterexamples cited a section that does not hold them. | They cite Sections 4.19 and 5.5. A script then compared the rules of all 572 programs with the text of the sections that they cite, by their code and their words, and those with the least in common were read: none of them cites a wrong section. |
| 4 | Non-blocking | decision 0003 | It said that milestone 5 checks every rejected program and every worked example, which contradicts the milestones of decision 0008. | It says which of them follow in milestones 6, 7, 8 and 10. |
| 5 | Non-blocking | `tests/curated.toml` | Five cases did not require what their programs need from the target: addresses of 64 bits, or the report of a stack overflow, which WebAssembly does not write. | The programs hold for both widths of an address. The new capability `stackreports` stands for a system that writes that report, and the generator requires it for every program that ends with T0006 on a target that the case does not name (decision 0008). |
| 6 | Non-blocking | `driver/src/arguments.rs` | `--jobs` refused the positive numbers from 2^64 on with a false message, and accepted `+5`. | It takes every sequence of decimal digits that is not zero, and nothing else (decision 0012). |
| 7 | Non-blocking | `frontend/src/lexer.rs` | The lexer trimmed and copied the text of a comment line only to ask whether it is empty. | It keeps whether text follows the word. |
| 8 | Non-blocking | `driver/src/pipeline.rs`, `errata.md` E21 | `..huros` and `...huros` passed `huros check` and ended `huros compile` with an internal error. | E21 covers the names of one and of two dots. Compiling such a file is an invalid command line, exit status 2, before anything is written, and the tests of the names of build folders hold both. |
| 9 | Non-blocking | `errata.md` E39 | The location left out the page of Section 2.6. | It names pages 18 and 106. |
| 10 | Non-blocking | decision 0010, `backend/src/target.rs`, `tests/generate.py`, `tests/toolchain_cases.py` | Decision 0010 did not say that stage 0 refuses syntax errors as well until milestone 3, `host_identifier` was documented as knowing every target of the matrix, and two docstrings left out the vector of Section 8.10. | Each says what the code does. |

**Errata from this work**: E40 gives the code and the position for an argument that fits no field or no parameter, and for a type call that leaves out a field, which programs of finding 1 need. E21 and E39 are changed as findings 8 and 9 ask.

**Also fixed**:

- `llc` and `ld.lld` read an argument that begins with a hyphen as an option and one that begins with `@` as a file of further arguments, so a build in an output folder with such a name failed. Every relative path given to them now begins with the current directory.
- A program whose error only `huros compile` finds belonged to the milestone of the checker. It belongs to milestone 6, which generates code (decision 0008).
- The further files of a counterexample were not parsed by the reference validator, so a syntax error in one of them would have gone unseen. They are now, as its program is.
- The field `file`, which names the file of a rejected package's error, stood in cases that expect no error, where nothing reads it.
- `tests/review_log.py` read the log and built the cases of its programs. Each is a module of its own now.
- Decision 0008 says how the runner will judge a program that writes to the serial port of a board and never ends (milestone 10), and which further fields of an unchecked report Section 8.5 leaves open.
- The harness of Section 9.5 and the eight examples that run in it were single files. A single file has no manifest, so its result region has the default size of a freestanding target, zero, and a correct compiler refuses the examples that create a string with H0408. No review had found this. They are packages with the `build.resultregion = 4096` that Section 9.5 names. The generator refuses a case for a freestanding target whose program creates a string, unless its manifest gives the region a size or the case expects H0408, as every such case for a kernel module or a BPF program must (decision 0008).
- The question of finding 1 was then put to every case that stands for a finding, those of earlier cycles included. Eight entries rested, for a part of their finding or for all of it, on cases that a compiler with the defect passes, and nine programs could give the same result with the defect: for example, a program that binds the loan a call returns printed 3 whether the loan or a copy was bound. All 17 show their finding now, and seven more programs show what no entry did.
- Three programs for the board's timer enable interrupts first, since Section 6.12 does not say whether they are enabled when the start-up code calls the entry function. The delay of a GPU kernel chooses the element that the kernel reads, so no optimizer can remove it.

**What could not run**: no compiler accepts most of the programs yet, and the boards and GPUs come with milestone 10. Two kinds of programs rest on the behaviour of a processor, which was tried with C programs that do the same. In the emulator of the reference board, the fourteenth entry of the program's array handles the system timer, an entry that the array leaves out reaches the default handler, and the timer's handler does not run while interrupts are disabled. On x86-64, two threads that each store 1 and then read what the other stores never both read 0 in 100,000 rounds with sequential stores, and did so in 1,703 of 100,000 rounds with release stores, a number that changes from run to run. The programs and their output are in the cycle 9 snapshot.

**Mutation testing** of the lines that changed since cycle 7, with the tools of that cycle:

- Stage 0: 28 changes. 4 do not compile, and all others make a test fail or never end.
- The suite's scripts: 199 changes in eight modules. Two passed and led to a test each, and 5 make no difference. Of 32 changes in the lines written after that run, one passed, and it makes no difference.

**Differential testing**: the lexer of stage 0 was compared with the reference validator on the 1,054 different source files of the suite and on 240,000 inputs generated from four new seeds. Every difference is one that decision 0013 records, and the 48 inputs of its rows were run on both again.

**Questions for the errata of later milestones**, which the reading for finding 1 adds to those of the entry above:

- Milestone 6: the dialect in which `assembly` reads its templates on x86 processors (Section 6.12).
- Milestone 7: the order of the four bytes in which `feed` gives a character to a hasher (Section 9.13).
- Milestone 10: the symbols and sections that a linker script which replaces the board's must define for the start-up code and the trap path, the name of the reset symbol (Sections 6.12 and 8.9), and whether interrupts are enabled when the start-up code calls the entry function (Section 6.12).

**Fixed in** 0a092f0 (stage 0, decisions 0003, 0010 and 0012, errata E21 and E39), 9ecae18 (the kernels, the refinements, the requirements and the cited sections), a1c7197 (the parts without a program and erratum E40), cb811e4 (the launched kernels), b19211a, 89ea0d8 and dbe9955 (the other programs), 4cbbac7 (the standard input and decision 0008), 5c47955 (two tests and the records), 7487a88 (the harness of the board and the eight entries) and the commit that completes this entry (the stronger programs).

**Verification**, with rustc 1.100.1, LLVM 23.1.7 and Python 3.13.18; the cycle 9 snapshot holds the full log:

- The em dash step of the workflow: no file holds the character; the tables of `lint.py` equal those of d45bd33.
- `cargo fmt --check` and `cargo clippy --all-targets --locked -- --deny warnings`: no findings.
- `cargo test --locked`: 158 tests passed: base 15, frontend 72, flow 1, backend 16, driver 25 unit tests and 29 integration tests.
- `cargo build --release --locked`: success.
- `python3 -m unittest test_hurosparse`: 46 tests passed.
- `python3 -m unittest discover -s tests -p "test_*.py"`: 193 tests passed.
- `python3 tests/generate.py --check`: the suite matches a fresh generation of 1,026 cases (75 check, 24 reject, 354 reject-code, 512 run, 39 toolchain, 22 trap).
- `tests/run.py --milestone 1`: 2 passed of 2.
- `tests/run.py --milestone 10`: 8 passed, 897 failed and 121 skipped of 1,026. Every failure is an exit status 4 refusal of a construct, command or option beyond milestone 1 (862 in the parser, 34 in the driver, 1 in the checker); no case is accepted or rejected wrongly. The skips are cases for other targets (107), cases that need `nvptx`, `wasi` or `windows` (13), and the lockfile case, which the generator checks.
- The walking skeleton compiled in two directories gives byte-identical executables and objects, and the build folder holds the executable and `modules/hello.o`.

### Milestone 1, cycle 9

Reviewed commit fbbb7e2. **Verdict:** no sign-off, with 8 blocking and 2 non-blocking findings. The report is kept in the cycle's snapshot folder. The reviewer reproduced every result of the test log, compared the output of 750 generated programs with a model of their own, compared the lexers on 360,000 inputs from six new seeds, repeated the mutation runs and the other evidence, compared 413 cases with the blocks of the PDF, and read each of the 812 entries for the specification's review log twice, the second time against its finding's text and resolution.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | `frontend/src/check.rs` | Stage 0 accepted, compiled and ran a call of a function named `create` by its name, which Section 6.6 rejects with H0326, and reported two functions of that name as H0205. | Both are H0326. Erratum E41 gives the positions, and says what a function named `create` is whose result type its module does not declare. Tests of both codes, their positions and their labels. |
| 2 | Blocking | `tests/curated.toml`, `c03-f08` | The entry about the guard page that WebAssembly lacks named a stack case that every WebAssembly configuration skips, so a compiler without the comparison at the entry of a function passed the suite. | A program overflows the stack under WASI, must end with the `unreachable` instruction, and writes no report. The part about the result region and the one about Appendix B have an entry each. |
| 3 | Blocking | `c12-f21c`, `c12-f21d` | Each entry named both constraints of `a == b`, and its program needed one of them. | Each program has a second function, which needs the other one. |
| 4 | Blocking | `c17-f10e` | The entry about the shifts of integer vectors had one left shift of positive lanes, and no case tested the amount. | It shifts signed and unsigned lanes both ways. New parts have an amount that is not less than the width of a lane, in plain code, inside `saturating` and inside `wrapping`, and the operations that Section 4.15 rejects: the remainder, division inside `wrapping`, and negation inside `checked`. |
| 5 | Blocking | `c19-f03` | Its cleanup function allocated nothing in the result region, so storage that was released too early still held its text. | The cleanup function and the deferred call build a string in the region before they read their own text, at the end of a function, of a block and of a statement with a temporary. |
| 6 | Blocking | `c02-f04`, `c21-f02b` | Nine kinds of types that are never shareable, and three conditions of the table of Section 6.8, had no program that shows them. | Every condition of Section 6.8 that can fail, for a kind of type or for a row of the table, has a rejected program for each property and each type argument that it names, beside accepted programs in which the conditions hold: 120 entries in `c02-f04`, `c05-f02` and `c10-f04`. The entries of `c21-f02` name those about the types of `sync`. |
| 7 | Blocking | `c01-f26e` | The entry gave no program, because other cases test every form of the literals. That was not true of hexadecimal floating-point literals and of the escapes `\xNN` and `\0`. | A program prints every form of the literals, the escapes and the format words, and three more show malformed ones: a digit that a binary or an octal literal cannot contain (erratum E42), and an underscore that does not stand between two digits. |
| 8 | Blocking | `c10-f07a` | The hole of its program had the type string, so the program did not show the coercion of a loan. | Its holes are a read loan and an edit loan. |
| 9 | Non-blocking | `tests/declaration_warnings.py` | The generator checked the warnings of errata E19 and E23 for programs of one file only, although decision 0008 and this log said that it did so for every accepted case. | It checks every program file of a case. The warnings that a case lists are those of its source, and a further module or a program of kernels must need none (decision 0008). The entry of cycle 3 is corrected. |
| 10 | Non-blocking | `frontend/src/lexer.rs` | The message of H0011 printed format characters, separators and other characters without a visible form, one of which reverses the order of the text after it. | It names them by their code alone, and so does the message of H0017, which had the same defect. |

**Errata from this work**: E41 for finding 1. E42 for a digit that a numeric literal cannot contain, which the programs of finding 7 need. E43 gives the code for a value that cannot become a dynamic value, which a program for cycle 13, finding 10 of the specification's review log needs.

**Also fixed**:

- Findings 2 to 8 have one cause. Cycle 8 had asked of every case whether a compiler with the defect fails it. That reading began with the programs, so it passed over the items of a rule that no program mentions. This time it began with the specification. For each of the 345 findings, the items that its text, its resolution and the sections that resolve it name were listed, and each item needs a case that a compiler without it fails, that runs on a configuration for the platform concerned, and whose code or output shows the difference (corrected in cycle 10, whose findings 2 to 19 are items that these lists had missed). This changed the entries of 63 findings that the report does not name. The findings have 1,102 entries now: 581 rejected programs, 47 accepted ones, 213 with a fixed output, 12 that trap, 147 covered by other cases, and 102 without a program, each with its reason. The 326 entries that are new or changed were then read again against the specification.
- Two programs did not show what their entries said, which no review had found. The loop of `c01-f05b` changed its bound by an increment, so the widening of loop heads alone removed the fact that the entry is about. The program of `c08-f09a` assigned to a constant, so it was rejected whatever the rule for loans.
- Three toolchain cases are new: the functions that a WebAssembly module exports, the definitions that the unchecked report lists, and a C program that is linked with a Huros library. The last one shows the part of erratum E12 about libraries, which no case did: the C program keeps its own disposition of SIGPIPE. The runner reads the exports of a module, and builds and runs a C program, for which a configuration needs the new capability `c-compiler` (decision 0008).
- The README has a header and tables at the owner's request, and describes the language in plain words. Its quick start names the files of the C library that a build needs, which it had left out.

**What could not run**: no compiler accepts most of the programs yet, and WASI, the boards and the GPUs come with milestone 10. What some of the new cases rest on was tried in other ways, and the snapshot of cycle 10 holds the programs and their output:

- A C program that does what `c03-f08b` does was built for WebAssembly with four sizes of the stack, which stood before the data and after it. With a comparison at the entry of each function, all eight modules ended with the `unreachable` instruction in Wasmtime 51.0.0. Without it, all eight ended with an access outside the memory, which decision 0008 counts as a failure of the case.
- The C program of `foreign-program-links-a-library` was linked with an archive of its library's function, written in LLVM IR, and printed what the case expects, with both relocation models.
- The programs of 18 cases about the facts of Section 5.10.1 were translated by hand for a model of that section, which gives each its expected result. For 13 of them the model can have the defect that the case is about, and it then gives the opposite result. The two functions of `c12-f21c` and of `c12-f21d` need one constraint each, and not the other.

**Mutation testing** of the lines that changed since the reviewed commit, with the tools of cycle 7:

- Stage 0: 21 changes. 4 do not compile, and all others make a test fail or never end.
- The suite's scripts: 89 changes in six modules. The seventh module that changed, `toolchain_cases.py`, has only new rows of its tables, which the tool leaves alone. Four changes passed, and three tests, two of them new, catch them now: which file's warnings a case lists, a length of 128 bytes in a WebAssembly module, and a module that exports nothing but the functions of its case.

**Differential testing**: the lexer of stage 0 was compared with the reference validator on the 1,339 different source files of the suite and on 240,000 inputs generated from four new seeds. Every difference is one that decision 0013 records, and the 48 inputs of its rows were run on both again.

**Questions for the errata of later milestones**, which this cycle adds to those of the entries above:

- Milestone 4: a function named `create` that is used as a function value, and a nested function or a variable of that name (Section 6.6, erratum E41); the code of a direct call of a cleanup function, and of one that declares `fails` (Section 6.2); how an overloaded function is selected when its name is used as a function value (Section 6.6); the code when the default types of two literals disagree, as in `larger(3, 4.5)` (Section 4.18, rule 7); whether `integer` and `unsignedinteger` are lane types of `vector` (Section 4.15).
- Milestone 5: whether a named exclusive value that is passed without a marker is H0413 or H0414 (Section 3.4.3); whether the exit of a `while` whose condition is the literal `true` takes part in the facts after the loop, and what the length of a local array or of an editview contributes as a term (Section 5.10.1).
- Milestone 7: whether `sync.once of T` is shareable when T is shareable and not sendable (Sections 6.8 and 9.28).
- Milestone 8: what a foreign program links beside the static archive of a library, since the archive holds the object files of the library's own modules only, and the relocation model of those files (Sections 7.11 and 8.2).

**Fixed in** 56da121 (stage 0 and erratum E41), cbe1bb7 (the warnings), 36d00e4 (erratum E42), fab7cc8 (the entries that the report names), 1494bc8, 5001e6c and e83da5e (the other findings and erratum E43), ed4bcfa (the C program), a51f501 (the last entries and the tests), e1859d6 and 65c128f (the README) and the commit that adds this entry.

**Verification**, with rustc 1.100.1, LLVM 23.1.7 and Python 3.13.18; the cycle 10 snapshot holds the full log:

- The em dash step of the workflow: no file holds the character; the tables of `lint.py` equal those of d45bd33.
- `cargo fmt --check` and `cargo clippy --all-targets --locked -- --deny warnings`: no findings.
- `cargo test --locked`: 162 tests passed: base 15, frontend 76, flow 1, backend 16, driver 25 unit tests and 29 integration tests.
- `cargo build --release --locked`: success.
- `python3 -m unittest test_hurosparse`: 46 tests passed.
- `python3 -m unittest discover -s tests -p "test_*.py"`: 202 tests passed.
- `python3 tests/generate.py --check`: the suite matches a fresh generation of 1,310 cases (89 check, 24 reject, 581 reject-code, 549 run, 42 toolchain, 25 trap).
- `tests/run.py --milestone 1`: 2 passed of 2.
- `tests/run.py --milestone 10`: 12 passed, 1,158 failed and 140 skipped of 1,310. Every failure is an exit status 4 refusal of a construct, command or option beyond milestone 1 (1,116 in the parser, 41 in the driver, 1 in the checker); no case is accepted or rejected wrongly. The skips are cases for other targets (125), cases that need `nvptx`, `wasi` or `windows` (14), and the lockfile case, which the generator checks.
- The walking skeleton compiled in two directories gives byte-identical executables and objects, and the build folder holds the executable and `modules/hello.o`.

### Milestone 1, cycle 10

Reviewed commit 03e9675. **Verdict:** no sign-off, with 19 blocking and 3 non-blocking findings. The report is kept in the cycle's snapshot folder. The reviewer reproduced every result of the test log, compared the lexer of stage 0 with one of their own on 300,000 inputs and with the reference validator on 80,000 inputs from two new seeds, compared stage 0 with the validator on 100,000 generated programs and with a model of the PDF's rules on 64,000 more, ran 600 random programs in both profiles against an interpreter of their own, repeated the mutation runs over all of stage 0 and of the suite's scripts, and judged every entry of `tests/curated.toml`. None of these showed a defect of stage 0 or a wrong expected result. Findings 2 to 19 are rules that no program of the suite showed.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | decision 0011, item 8 | It said that stage 0 prints labels only for H0205. Since cycle 9 it prints them for H0326 too. | It names both. |
| 2 | Blocking | `c08-f11` | No deferred statement had an `else` fallback that exits, one of the exits that H0329 forbids. | `c08-f11g` to `c08-f11i`: a fallback that returns, one that reports a failure, and one that leaves a loop outside the statement. |
| 3 | Blocking | `c16-f01`, `tests/result_regions.py` | Four rules of `pragma region` and of the region's size had no program, and the generator refused every program of the fourth. | `c16-f01c` to `c16-f01h`: a fresh value that a function with the pragma returns, and one that it reports with `fail` (H0408); a region of 64 bytes that values fill to its end, and one that a value exceeds although the thread's region has room (T0005); a freestanding program without a size for its region, whose function has the pragma or does not (H0408). The generator accepts such a case when it expects H0408. |
| 4 | Blocking | `c05-f10` | No case showed that a BPF program has no result region. | `c05-f10t` to `c05-f10v`: an allocation in the region, one in a function with `pragma region`, and one whose manifest gives a size (H0408). |
| 5 | Blocking | `c04-f12` | A default value that is no compile-time constant (H0324) and the rules of the bits layout (H0322) had no program, and the summary of `c04-f12e` claimed the second. | `c04-f12g` to `c04-f12j`: such a default, a field type that the layout does not allow, an enumeration without a representation, and unused bits that no field declares. The summary is corrected. |
| 6 | Blocking | `c01-f11` | No interface member without a result type had a body that returns a value. | `c01-f11d` (H0304). |
| 7 | Blocking | `c03-f16` | No program showed that a `from` clause covers the error value of its function. | `c03-f16s` to `c03-f16v`: an error with a view of the argument that the clause names, which the caller reads; that argument changed (H0402) or destroyed (H0405) while the error is in use; and an error that depends on another parameter (H0415). |
| 8 | Blocking | `c01-f13` | No program filled an array with a value that cannot be copied, for which the PDF gives no code. | Erratum E44 gives H0308. `c01-f13b` and `c01-f13c` fill arrays with a `memory.box` and with a value of a type parameter whose bounds do not provide copying. |
| 9 | Blocking | `c05-f13` | No binding condition with `variable` was about a place that is not mutable. | `c05-f13e` and `c05-f13f`: a constant, and a parameter in read mode (H0409). |
| 10 | Blocking | `c08-f07` | No program had `pragma checks allow` without kinds, or showed that one for one kind leaves the others forbidden. | `c08-f07c`, which is accepted, and `c08-f07d` (H0701). |
| 11 | Blocking | `c11-f02` | No interface member took the conforming type with `read`. | `c11-f02d` (H0301). |
| 12 | Blocking | `c18-f07` | No program gave an unrestricted type parameter as an explicit type argument. | `c18-f07c` (H0301). |
| 13 | Blocking | `c13-f09` | H0307 was shown for outcomes that a failable call gives, and for no other. | `c13-f09b`: the item of a loop over outcomes. |
| 14 | Blocking | `c02-f15` | No range had its upper end below its lower bound, and no program copied one. | `c02-f15b` and `c02-f15c`. |
| 15 | Blocking | `c01-f10` | No index had a signed type. | `c01-f10c` (H0301), and `c01-f10d`, which indexes with the other unsigned widths. |
| 16 | Blocking | `c13-f05` | Text that is written without a string was shown for `print` only, and the PDF does not say which call passes a string to a writer. | Erratum E45 says that none does. `c13-f05b` uses `printerror` in a region of 16 bytes. `c13-f05c` and `c13-f05d` show that text for a writer, and text that a `format` function interpolates, need the region (T0005). |
| 17 | Blocking | `c05-f05` | Nothing depended on whether a processor that stops after a trap in its trap handler has its interrupts disabled. | `c05-f05f`: a program for the board whose timer handler would write to the serial port in every period after the second trap. |
| 18 | Blocking | `c07-f06` | No program had an import or a module pragma after the first declaration. | `c07-f06b` and `c07-f06c` (H0101). |
| 19 | Blocking | `c19-f06` | No `main` failed with an error that is not printable. | `c19-f06d`: nothing on standard error, and exit status 1. |
| 20 | Non-blocking | `tests/README.md` | It left out `result_regions.py`. | It names the module, and new tests compare the README and decision 0008 with the scripts, fields, procedures and capabilities that exist. |
| 21 | Non-blocking | `tests/declaration_warnings.py` | For a function whose result type is a function type with a result type of its own, the check of errata E19 and E23 read that type as the function's name. | It reads the result type first, and a test has such headers. |
| 22 | Non-blocking | erratum E5 | Its location named a page that none of its sections is on. | "pages 43, 45, 46 and 96". |

**Errata from this work**: E44 for finding 8 and E45 for finding 16. E46 to E54 settle what programs of the rule list below need: the positions of W0302 and W0314 and which copies count, a `from` clause that names a private field, the code for assigning a constant, functions named `cleanup` that are no cleanup function, the code of a `try`, `must`, `else` or `fail` that does not fit, the code of an operator that a type does not have, function addresses in constants, the exit status of the errors of dependencies that E32 leaves out, and how pointers compare.

**Also fixed**:

- Findings 2 to 19 have one cause. Every pass so far went through the findings of the specification's review log, so a rule that no finding names, or one of its alternatives, stayed out of sight. The suite now starts from the rules as well: `tests/rules.toml` quotes 1,473 of them from the chapters, the data and the resolutions of the errata, 485 that name a code and 988 that name none, and gives the cases that show each. 758 programs are new for it: 429 rejected ones, 213 with a fixed output, 98 that trap and 18 accepted ones. Nine passages have a reason in place of a case. The specification and the errata name a code at 562 places, and the generator fails when no entry quotes one of them (decision 0008). It cannot notice that a rule without a code has no case, or that a case does not show what its rule says.
- The claim of cycle 9 about the items of every finding is corrected in its entry.
- 20 older rejected programs give the position that an erratum fixes, and `c10-f05a` cites E49.
- 22 toolchain cases are new: `huros new`, `run`, `format` and `test`, `--help` and `--version`, executables named like a folder of the build, both profiles with every check, reproducible output, the imports of a WebAssembly module, and `huros fetch` with cycles, pins, `--locked`, and lockfiles and manifests that are wrong. The vendoring case has a second attributes file.
- The generator refuses an entry that names a milestone which its program needs anyway. The runner waits three minutes for a program, because one that counts to 2 to the power of 32 takes half a minute.
- The repository has a license, Apache 2.0 with the LLVM exceptions (decision 0014).
- Two pushed commits failed in CI and were corrected by the next: 74861f9, whose test of the refused fields had not been changed with them, and aef3997, whose new attributes file made git convert the suite's own copy of a package.

**What no case shows yet**: E24 and E28, which tests of stage 0's driver cover; the marker lines of E14, which come with the diagnostic format in milestone 3; the identities of git packages and of the standard library in E13; and of E21 that the error is reported before anything is written. With milestones 7 and 8 come cases for two spellings of one git address, version tags with a pre-release part, the folders that a content hash leaves out, `--update`, the executable for UEFI, `--quiet`, `huros clean`, `huros document`, the reports of layouts and of timings, and what `huros languageserver` does.

**What could not run**: no compiler accepts most of the programs yet, and WASI, the boards and the GPUs come with milestone 10. The expected results were therefore tested with tools that were written from the specification for this purpose. They are no part of the repository; the snapshot of cycle 11 holds them and their output:

- An interpreter runs 745 of the 896 programs of the suite that run or trap. For 744 it gives the output, the exit status and the first line of the trap report that the case expects. The other is `c03-f08b`, for which it writes the report that WebAssembly leaves out. The 151 that it cannot run need, for example, inline assembly, foreign functions, a GPU, files, processes, networks, or more time or memory than it has; the 30 of them that come from the rule list were read by hand once more. It found two wrong programs, which 352afe0 corrects.
- A checker of names, types, inference, bounds and argument markers reads the 990 programs that must be accepted, apart from the toolchain cases, and reports nothing for 986. Its reports about the other four are limits of the checker: an `if` on the compilation target, a member of an interface that is used as a value, and two programs that call `feed`, whose variants the data describes in words. Of the 1,063 rejected programs it cannot read six, and 63 stop at a syntax error. For 115 it reports the expected code, for three another one because of a limit, and for 876 nothing, since it knows 16 codes and not every rule of these. It found two more wrong programs, which 70b756d corrects: one had a second error before the expected one, and one contradicted Section 4.14, about which erratum E54 now says the rest.
- The rejected programs of the rule list whose rules the checker does not know, those about loans, flow, regions and unchecked code, were read against the specification once more.
- 23 programs of the rule list about the facts of Section 5.10.1 were translated by hand for the model of that section from cycle 9, which gives each its expected result.
- The templates of the assembly programs were compiled in a C program with clang, in both dialects.

**Mutation testing** of the lines that changed since the reviewed commit, with the tools of cycle 7: of 354 changes in 15 modules of the suite's scripts, 11 passed. Six showed missing tests, which 4881e4b adds. The other five change nothing that a test can see. Stage 0 has not changed.

**Differential testing**: the lexer of stage 0 was compared with the reference validator on the 2,183 different source files of the suite and on 240,000 inputs generated from four new seeds. Every difference is one that decision 0013 records, and the 48 inputs of its rows were run on both again.

**Questions for the errata of later milestones**, which this cycle adds to those of the entries above:

- Milestone 2: the code for an exclamation mark that does not begin `!=`, which Section 2.1 allows as an operator character and both lexers report as H0011.
- Milestone 3: the code for a second `is` after a comparison (H0101 or H0103).
- Milestone 4, names and declarations: the name under which `import shop.prices` without `as` makes a module available; whether two imports of one name, or a parameter and a local of the outermost block, are two declarations in one scope (H0205); whether an import that names a deprecated declaration is a use of it (W0901); the code for a `constant` or `variable` with neither a type nor an initializer; the code for an explicit variant value without `pragma representation`; how the exported `create` function of a structure builds a value of its own type.
- Milestone 4, statements and expressions: the codes for `break` or `continue` outside every loop, a positional argument after a named one, an assignment to an expression that is no place, a type name on its own as an expression, a name bound in only one alternative of an `or` pattern, `return` statements of different types in a function whose result type is inferred, and a vector whose lanes Section 4.15 forbids; how a generic function is named as a function value with explicit type arguments; whether a nested function whose parameter in read mode has a type parameter of its enclosing function restricts that type parameter (Section 6.6); whether a cleanup function of a generic type must take the type with its own type parameters; whether an empty selection beyond the length, such as `values[5 until 2]` of three elements, traps.
- Milestone 4, compile-time evaluation: what counts as one operation of the limit; the size of the result region and of the stack; the constant of a cycle at which H0321 is reported.
- Milestone 5: whether a generic function whose parameter `T value` is received by a copy or a read loan may return `read value` under `from value`, and which code it gets without the clause; whether a call whose edit loan overlaps a loan that another argument holds is H0402 or H0404 when that argument is also used after the call; when a range selection is proved in range under `pragma checks forbid bounds`; what `for edit` does to the facts about a length; the code for assigning a field of a local that was never assigned as a whole; whether `assembly` with `options("noreturn")` ends a path (Section 3.3.5).
- Milestone 6: the size and alignment of vectors and the layout of tuples; the dialect of the `assembly` template; what `pragma inline always` means where inlining is impossible; which calling conventions exist on which target, and the code for one that does not; whether the type of a foreign variable, and those of an exported function with the system convention, must be foreign-compatible.
- Milestone 7: on which targets `target.hasfeature("atomic128")` holds; the trap of `simd.load` and `simd.store` for an offset whose end overflows; the widths of the nanosecond count of `time.systemtime` and of the reference counts of `memory.shared` and `memory.atomicshared`.
- Milestone 8: whether a package that only a replaced revision requests stays in the lockfile, and whether a cycle through such a revision is H0204; the code for a manifest without a required field, for a dependency that gives none or two of its sources or versions, and for a path without a manifest; whether `huros test --filter` selects documentation examples; whether modules that nothing imports belong to a compiled package; what the `main.huros` of `huros new` holds; the code for a single-file program that imports a module that is not in the standard library.
- Milestone 10: the sections and symbols that a linker script named by `build.linkerscript` must define.

**Fixed in** 823c461 (the license), 6a1d063 and cc702aa (the findings, with errata E44 and E45), 08ab23a, 74861f9, 68404f3, 390744f, 48b164f, 49d81c6, a36ef92, d2fcf6f, 03f9d94, fcaf6da, aef3997 and d710a0b (the rule list, with errata E46 to E53 and the toolchain cases), cbaa370 (its completeness check), 4881e4b (the tests that the mutation run asked for), 352afe0, 70b756d and 00dd4f6 (the wrong programs, with erratum E54) and the commit that adds this entry.

**Verification**, with rustc 1.100.1, LLVM 23.1.7 and Python 3.13.18; the cycle 11 snapshot holds the full log:

- The em dash step of the workflow: no file holds the character; the tables of `lint.py` equal those of d45bd33.
- `cargo fmt --check` and `cargo clippy --all-targets --locked -- --deny warnings`: no findings.
- `cargo test --locked`: 162 tests passed: base 15, frontend 76, flow 1, backend 16, driver 25 unit tests and 29 integration tests.
- `cargo build --release --locked`: success.
- `python3 -m unittest test_hurosparse`: 46 tests passed.
- `python3 -m unittest discover -s tests -p "test_*.py"`: 233 tests passed.
- `python3 tests/generate.py --check`: the suite matches a fresh generation of 2,131 cases (108 check, 24 reject, 1,039 reject-code, 770 run, 64 toolchain, 126 trap).
- `tests/run.py --milestone 1`: 4 passed of 4.
- `tests/run.py --milestone 10`: 61 passed, 1,903 failed and 167 skipped of 2,131. Every failure is an exit status 4 refusal of a construct, command or option beyond milestone 1 (1,800 in the parser, 101 in the driver, 2 in the checker); no case is accepted or rejected wrongly. The skips are cases for other targets (151), cases that need `nvptx`, `wasi` or `windows` (15), and the lockfile case, which the generator checks.
- The walking skeleton compiled in two directories gives byte-identical executables and objects, and the build folder holds the executable and `modules/hello.o`.
