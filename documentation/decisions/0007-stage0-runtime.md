# 0007. The runtime support library of stage 0's targets is written in LLVM IR

Status: accepted in milestone 1. Origin: implementation team.

## Context

Section 7.11 defines the runtime support library: the start-up glue of hosted executables, the trap path, compiler builtins and stack probes. Every program links the parts it uses. Writing these parts in Huros needs unchecked blocks, pointers, foreign declarations and thread-local variables, which stage 0 implements only in milestones 4 to 6, while the walking skeleton of milestone 1 already needs start-up glue and the standard output buffer of `print` (Section 9.2).

## Decision

1. The runtime support library for stage 0's targets is written in textual LLVM IR, in `libraries/runtime/`, one file per system family, starting with `linux.ll` for the Linux targets with the GNU system library. It calls only functions of the system library.
2. Stage 0 embeds those files when it is built and compiles the one for the target with `llc` into the build's `modules` directory, so the `huros` executable needs no other file at run time.
3. Runtime symbols begin with `_H0`. Erratum E11 makes every default symbol of a Huros definition begin with `_H16`, because its first component is always 16 hexadecimal digits, so no Huros definition can take a runtime symbol's name, and no system library is known to export a name beginning with `_H0`.
4. The C-level `main` symbol that the system's start-up objects call is part of the start-up glue. The compiler emits it in each program's own object, because only the compiler knows the symbol name of the program's `main` (erratum E11) and whether it declares `fails`.

## Consequences

- Hand-written IR must be reviewed as carefully as unchecked Huros code. The runtime is kept small: in milestone 1 it holds the start-up glue and the standard output buffer only.
- Whether the runtime stays in IR or moves to Huros once stage 0 compiles unchecked code is decided in milestone 6, when the trap path and the rest of Section 7.11 are written.

## Goals and sections

G1, G4; Sections 6.13, 7.5, 7.11 and 9.2.
