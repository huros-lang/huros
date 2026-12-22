# 0007. The runtime support library of stage 0's targets is written in LLVM IR

Status: accepted in milestone 1. Origin: implementation team.

## Context

Section 7.11 defines the runtime support library: the start-up glue of hosted executables, the trap path, compiler builtins and stack probes, of which "only the parts the program uses are included". Writing these parts in Huros needs unchecked blocks, pointers, foreign declarations and thread-local variables, which stage 0 implements only in milestones 4 to 6, while the walking skeleton of milestone 1 already needs start-up glue and the standard output buffer of `print` (Section 9.2).

## Decision

1. The runtime support library for stage 0's targets is written in textual LLVM IR, in `libraries/runtime/`, one file per system family, starting with `linux.ll` for the Linux targets with the GNU system library. It calls only functions of the system library.
2. Stage 0 embeds those files when it is built. For each link it compiles the one for the target with `llc` in a directory of the system's temporary folder that only the user who builds can open, with mode 0700 on Unix systems, and which it removes after linking, a failure to remove it being an internal error of the driver (decision 0012), so the build folder holds only the files of erratum E28. Interface files are left out until milestone 8 (decision 0011). The files in that directory have names that do not depend on the program's, so no source name can collide with the runtime's object, and a program's name can be as long as the name of a file may be. For the same reason the executable is linked there and then copied to its place in the build folder: `ld.lld` first writes a file whose name is that of its output and eleven bytes more. The copy replaces the executable of an earlier build by removing it first, because Linux refuses to write into an executable that is running. The IR names its source file `linux.ll`, so the object, and every executable linked with it, is the same whatever that directory is. The `huros` executable needs no other file at run time.
3. Runtime symbols begin with `_H0`. Erratum E11 makes every default symbol of a Huros definition begin with `_H16`, because its first component is always 16 hexadecimal digits, so no Huros definition can take a runtime symbol's name, and no system library is known to export a name beginning with `_H0`.
4. The C-level `main` symbol that the system's start-up objects call is part of the start-up glue. The compiler emits it in each program's own object, because only the compiler knows the symbol name of the program's `main` (erratum E11) and whether it declares `fails`.
5. The start-up glue ignores SIGPIPE (erratum E12) and records where the system passed the arguments and environment, without copying them.
6. Stage 0 links the whole runtime object into every executable, so a program that never prints still holds the output buffer and its functions, and the 64 KiB buffer in its `.bss`. In milestone 1 the runtime is one small object whose parts are all reached from the start-up glue, which flushes the buffer when `main` returns, so splitting it would save only the buffer's address space of a program without `print`. Milestone 6, which writes the trap path and the rest of Section 7.11, splits the runtime into parts that the linker includes only when the program uses them, as Section 7.11 requires.
7. The buffer of standard output that `print` writes into (Section 9.2) holds 64 KiB, the size of a pipe's buffer on Linux, so a full buffer is written in one call when a pipe reads it. Whether standard output is a terminal is decided once, at start-up, with `isatty`: a program's standard output does not change from a terminal to a file while it runs, and one test per program costs nothing per line. Each call of `print` holds a mutex of the system library while it adds its text and line feed; the buffer is written when it is full, when a line ends on a terminal, and when `main` returns, under the same mutex, which is never released afterwards so that text printed later by a running thread is lost, as Section 9.2 states. Write errors are ignored, as Section 9.2 states, and an interrupted write is retried. The results of every other call of the system library are checked: `signal` with SIGPIPE, and the locking and unlocking of the output mutex, a statically initialized mutex of the default kind that only its owner unlocks, have no documented way to fail with these arguments, so a failure means a broken system library, and the runtime then ends the process with `abort` rather than continue with the buffer unprotected.

## Consequences

- Hand-written IR must be reviewed as carefully as unchecked Huros code. The runtime is kept small: in milestone 1 it holds the start-up glue and the standard output buffer only, and no trap path (decision 0011).
- Whether the runtime stays in IR or moves to Huros once stage 0 compiles unchecked code is decided in milestone 6, when the trap path and the rest of Section 7.11 are written.

## Goals and sections

G1, G4; Sections 6.13, 7.5, 7.11 and 9.2.
