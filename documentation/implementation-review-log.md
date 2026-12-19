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
| 2 | Blocking | `frontend/src/check.rs`, `backend/src/emit.rs` | Recursion compiled without the T0006 trap path: a recursive `main` died with SIGSEGV and lost its last buffer of output. | `huros compile` refuses, with exit status 4 in the backend phase, a cycle of calls and a chain through more than 4096 functions (`backend/src/stack.rs`, decision 0011). `huros check` still accepts recursion. Unit tests and an integration test. |
| 3 | Blocking | `frontend/src/parser.rs`, `ast.rs` | Documentation with an invalid `parameter`, `see` or `fails` field was accepted. | Documentation is refused with exit status 4 until milestone 4 checks its fields; erratum E25 gives the code of the `fails` rule. Parser tests with the finding's three programs. |
| 4 | Blocking | `frontend/src/lexer.rs` | A multi-line comment after a continuation operator, outside brackets, was rejected with H0004. | H0004 only inside brackets (Section 2.3, rule 6). Lexer tests for both cases; the validator's divergence is listed for milestone 2. |
| 5 | Blocking | `frontend/src/lexer.rs` | A tab after the first token was H0002. | H0011 after the first token, on a line or in a hole; H0002 before the first token of every physical line. Tests with positions. |
| 6 | Blocking | `frontend/src/lexer.rs` | U+0080 to U+009F were accepted in string literals. | Erratum E18 defines control characters as Unicode Cc; they are H0016 in strings and H0011 outside. Boundary tests at U+001F, U+007F, U+0080, U+0085, U+009F and U+00A0. |
| 7 | Blocking | `frontend/src/lexer.rs` | Digits after `.` ignored the decimal-literal rules. | After `.`, digits follow the decimal-literal production with the H0010 rules. Tests for `x.01`, `x.0_1`, `x.0abc`, `x.1e5`, `x.0x1`, `x.1_`, `0x1.8P3` and `x.1_0`. |
| 8 | Blocking | `frontend/src/token.rs`, `check.rs` | W0101 and W0102 were never reported. | Both are reported where a declaration introduces the name (erratum E19), and `--quiet` leaves them out. Tests. |
| 9 | Blocking | `frontend/src/check.rs` | Prelude functions such as `compare` and `format` were reported as unknown names. | `frontend/src/prelude.rs` holds every prelude name; those not implemented are refused with exit status 4. Erratum E23 fixes which names W0205 covers. Tests. |
| 10 | Blocking | `driver/src/pipeline.rs`, `base/src/source.rs` | Erratum E17 positions counted the byte order mark. | `SourceFile::from_bytes` counts from after the mark, and E17 says so. Unit tests, and integration tests of E16 and E17 with and without a mark. |
| 11 | Blocking | `driver/src/main.rs` | Some exit status 4 messages named no phase. | Every one names `driver`, `backend` or `linker` (`base::diagnostic::internal_error`, the phase of `ToolError`); decision 0012. Integration tests. |
| 12 | Blocking | `driver/src/main.rs` | An argument that is not UTF-8 made stage 0 panic with status 101. | Arguments are read as OS strings; text arguments that are not UTF-8 are exit status 2, and so is a file name that is not UTF-8 (erratum E24). Unit and integration tests. |
| 13 | Blocking | `driver/src/pipeline.rs`, decision 0007 | The build folder held a `runtime/` directory, and `runtime.huros` or `modules.huros` could not be compiled. | The runtime object is built in a temporary directory, removed after linking, and its IR has a fixed source name; erratum E21 makes an executable named `modules` or `reports` exit status 2. Decision 0007 updated; an integration test checks the exact tree. |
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
