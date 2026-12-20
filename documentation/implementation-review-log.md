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
| 2 | Blocking | `tests/curated.toml`, c21-f05 | The program declared a module-level `replace`, a builtin of Table 4, without the W0205 that erratum E23 gives it. | The function is named `overwrite`. The generator computes W0101, W0102 and W0205 at module-level declarations, and requires a listed warning at a place of each other name that could warn, for every accepted program; every case agrees. Tests of the computation; decision 0008 describes it. |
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
