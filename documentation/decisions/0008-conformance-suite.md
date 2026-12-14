# 0008. The conformance suite: format, generation and scope

Status: accepted in milestone 1. Origin: implementation team, following the project owner's instructions for the suite.

## Context

Section 10.1 places in `tests/` "the conformance suite: accepted programs with their exact expected output, rejected programs with their exact expected diagnostics, trap tests with the expected trap code, library tests, toolchain tests and per-target run configurations", and states that every example of the specification is in it. The project is built in milestones; a milestone is done only when every test in its scope passes and every earlier test still passes.

## Decision

### Generation

`tests/generate.py` writes the suite and can be rerun at any time; `python3 tests/generate.py --check` fails when the committed suite differs from a fresh generation, and the CI runs it. It reuses the specification's own tools, so the suite contains exactly what the PDF contains:

- the chapters' code samples, found with the fence pattern of `tools/build.py` after `tools/build.py` has expanded the generated sections, so that each case records the section number the PDF prints;
- the library examples of Chapter 9, built into programs by `example_program` of `tools/generators.py`, the same function the PDF build validates them with;
- the toolchain vectors of Chapter 8: the content-hash test vector of Section 8.11, whose files the generator builds from their description and whose hash it recomputes before writing the case; the canonical lockfile of Section 8.12, whose order it checks; the manifest of Section 8.9; and the residual check report of Section 8.5;
- `tests/curated.toml`, for programs that the specification describes without writing them out: the walking skeleton, one trap test for every trap code of Section 6.13, the package files of the check report, and the counterexamples of the specification's review log, which the log describes in prose only. Every curated program must parse with the reference grammar validator. `tests/safety/review-log/coverage.md` lists every finding of the log that describes a program, with its disposition: a written program, a worked example of Section 5.12 that covers it, or the reason no program can show it at compile time.

A sample followed by an Output block becomes a run case whose standard output must equal the block, line feed included; a Standard error block likewise fixes standard error, and a sample with an Output block and no Standard error block must write nothing there. A sample whose Standard error block is a trap report becomes a trap case. A rejected sample becomes a reject case whose compiler output must equal its Compiler diagnostic block, followed by one line feed. Huros statements become the body of `main` (Section 1.3). Any other sample is a check case, which `huros check` must accept.

### Layout

The generator owns `tests/lexical`, `syntax`, `types`, `safety`, `semantics`, `library` and `toolchain`, and rewrites them completely. `tests/targets` and the files directly in `tests/` are written by hand. Each case is a directory holding `test.toml`, its source files, and `expected.stdout`, `expected.stderr` or `expected.diagnostic` where an exact text is expected. `test.toml` gives:

| Field | Meaning |
|---|---|
| `kind` | `check`, `run`, `trap`, `reject`, `reject-code` or `toolchain` |
| `milestone` | the milestone whose scope contains the case |
| `title`, `origin`, `section` | where the case comes from |
| `source` | the file, or the package directory, given to `huros` |
| `target` | the target identifier given with `--target`, when not the host |
| `command` | for `reject-code`: `check`, or `compile` for errors found after code generation |
| `code` | the expected diagnostic code of a `reject-code` case |
| `requires` | capabilities beyond a hosted target, such as `x64` |
| `stdout`, `stderr` | `exact`, `empty`, `any`, or for trap cases `pattern` with `stderr-pattern` |

A `reject-code` case passes when `huros` exits with status 1 and its first error line is `error CODE in FILE at line L, column C`; the specification names only the code for these programs. A trap case passes when the program ends with the abort signal of Section 6.13 and its standard error matches.

### Scope

Each case belongs to the milestone whose phase decides it:

| Cases | Milestone |
|---|---|
| the walking skeleton | 1 |
| lexical diagnostics (`H00xx`) | 2 |
| syntax diagnostics (`H01xx`) | 3 |
| name, type and conformance diagnostics (`H02xx`, `H03xx`, `H09xx`), except `H0328` | 4 |
| flow diagnostics (`H04xx` to `H08xx`, and `H0328`, which the first flow analysis reports), and every rejected program that imports a standard library module | 5 |
| check cases without standard library imports | 5 |
| run and trap cases without standard library imports, outside Chapter 9 | 6 |
| run and check cases that import the standard library, and every library example | 7 |
| toolchain cases, and cases that need a package manifest | 8 |
| cases for a target other than the host | 10 |

Milestone 5 therefore provides the declarations of the library functions and types that the rejected programs of Section 5.12 use, since those programs must produce their diagnostics byte for byte in milestone 5.

### Running

`python3 tests/run.py --compiler PATH --milestone N` runs every case of milestone N and below, in parallel, and exits with status 1 when any fails. A case in scope whose target or capability the target configuration in `tests/targets/` does not provide is reported as skipped, with the reason, and never as passed. Programs run with standard input empty and at its end, as Section 8.4 requires of tests.

## Consequences

- Every expected output in the suite is a text of the specification or of an erratum, or, for the 61 hand-written counterexample programs, a code named by the rule the review log's finding added.
- A change to the specification's sources is reflected in the suite by rerunning the generator, and the CI fails until the regenerated suite is committed.

## Goals and sections

G2, G3; Sections 1.3, 8.4, 9.5 and 10.1.
