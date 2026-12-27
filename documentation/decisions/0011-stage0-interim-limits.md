# 0011. What stage 0 leaves out until the milestone that implements it

Status: accepted in milestone 1. Origin: implementation team, after implementation review cycle 1 of milestone 1.

## Context

Decision 0010 makes stage 0 refuse, with exit status 4, every construct that the current milestone does not implement. Some parts of the specification are not constructs of a program but properties of every executable or every diagnostic, such as debug information, the trap path for stack exhaustion and colour. Stage 0 also needs limits that the specification does not have, because its lexer and parser recurse. This record states each gap, what stage 0 does instead, and the milestone that closes it.

## Decision

1. **Nesting.** The lexer reads at most 256 levels of string literals nested in interpolation holes, and the parser at most 256 levels of expressions nested in expressions (`NESTING_LIMIT` in `compiler/stage0/frontend`). Deeper nesting is refused with exit status 4 in the phase that meets it. A chain of postfix forms does not deepen the syntax tree in milestone 1, because a call of the result of a call is refused under decision 0010; milestone 3, which parses every postfix form, counts each form of a chain toward the limit. The limit keeps the recursion of every phase, and the depth of the syntax tree that the phases build and drop, far inside the stack of the compiler's main thread, so no input can end stage 0 with a stack overflow. Stage 1 sets its own limits.
2. **Stack exhaustion.** Until milestone 6 writes the trap path of Section 6.13, executables have no alternate signal stack and no T0006 report. `huros compile` therefore refuses, in the backend phase, a module with a cycle of calls, and a chain of calls through more than 4096 functions (`FRAME_LIMIT` in `compiler/stage0/backend/src/stack.rs`). A function of the walking skeleton that calls another takes 16 bytes of stack at `-O0`, so the longest chain uses 64 KiB besides the runtime's own frames, far less than the 8 MiB main-thread stack of the usual Linux limit. `huros check` decides recursion as the specification does: a cycle of calls through a function whose result type is omitted and inferred is error H0303, and an exported function, whose omitted result type means nothing, may recurse (erratum E27); only `huros compile` refuses the cycles that it accepts.
3. **Debug information.** Sections 7.6 and 7.7 give every built-in profile debug information. Stage 0's executables have none until milestone 6, when trap reports need it for backtraces. The profiles `debug`, `release` and `small` differ only in their output directories, since stage 0 performs no optimization (Section 7.13).
4. **Colour.** Stage 0 prints diagnostics without colour until milestone 3 implements the full format of Section 8.13. `--color auto` and `--color never` print plain text, and `--color always` is refused with exit status 4.
5. **Documentation.** Documentation is refused with exit status 4 until milestone 4 checks its fields (Section 2.4, errata E9 and E25), so that no documentation with an invalid field is accepted.
6. **Options without an implementation.** `--report`, `--cpu`, `--emit library`, `--emit interface` and `--locked` are refused with exit status 4 until the milestones that implement reports (5 and 8), processor models (6), libraries and interface files (8) and lockfiles (8).
7. **Interface files.** Section 7.10 writes an interface file next to every object file, and the tree of Section 8.2 shows them in `modules`. Stage 0 writes none until milestone 8 implements interface files (erratum E6), so until then `modules` holds only the object files, assembly and LLVM IR of erratum E28.
8. **The diagnostic format.** Until milestone 3 implements the full format of Section 8.13, a diagnostic is its header line, its message indented by two spaces, and, where stage 0 has them, its `why` and `help` lines after an empty line; source lines with markers and labels are printed only for the errors about two declarations, H0205 and H0326. Stage 0 stops at the first error it finds and prints it with the warnings found before it (decision 0012), so a program with several errors reports one; the conformance runner compares the first error of a `reject-code` case and the whole text of a `reject` case, whose samples hold one error each.

## Consequences

- No executable that stage 0 writes can reach a stack overflow through Huros code alone; only a stack limit far below the usual one could exhaust it, and such a process would end by the system's segmentation fault instead of a T0006 report until milestone 6.
- Each gap is closed by the milestone named, and this record is updated when it is.

## Goals and sections

G2, G3; Sections 2.4, 6.13, 7.6, 7.7, 7.10, 7.13, 8.1, 8.2 and 8.13.
