# 0012. Stage 0's command line and exit statuses

Status: accepted in milestone 1. Origin: implementation team, after implementation review cycle 1 of milestone 1.

## Context

Section 8.8 gives the exit statuses: 0 for success, 1 when the program has errors, 2 when the command line is invalid, 3 when a dependency cannot be resolved, and 4 for an internal compiler error, whose message identifies the compiler version and phase. Section 8.1 lists the commands and the options of every command. Several cases need a decision: arguments that are not text, a source that cannot be read, tools that are missing, and the order in which problems are found.

## Decision

1. **Arguments.** Stage 0 reads its arguments as the system gives them. A path, the source or the value of `--output`, may hold any bytes. Every other argument must be valid UTF-8: a command, an option name or an option value that is not is an invalid command line. A single-file program whose file name is not valid UTF-8 is an invalid command line too (erratum E24).
2. **Order.** The whole command line is validated before the source is read: the command, every option and its value, the targets, the profile, the kinds to emit, and the executable names of erratum E21. So an invalid command line is exit status 2 whatever the program holds, and the source's diagnostics come only from a valid command line.
3. **Exit status 2** covers an unknown command or option, an option without its argument, an invalid option value, an identifier that is not a target of Section 8.10, a source that does not exist, cannot be read, or is neither a `.huros` file nor a directory with `huros.toml`, a profile that is not built in, and errata E21 and E24.
4. **Exit status 4** covers the refusals of decisions 0010 and 0011 and every failure of the compiler's environment, each in the format `internal error in huros 0.1.0 stage 0, phase NAME: MESSAGE`. The phase is `driver` for the command line and for files that cannot be written or temporary directories that cannot be created, `backend` for `llc`, and `linker` for `ld.lld`. A missing LLVM tool, or one of another release, is an internal error of the phase that uses it.
5. **Options without effect.** `--jobs N` is validated, a positive number, and changes nothing: stage 0 runs one job, which no maximum forbids. `--offline` changes nothing, since stage 0 never uses the network.
6. **Help.** `--help` prints the usage of the command given, or of every command without one, and exits with status 0, also for a command that stage 0 does not implement, whose usage says so. `--version` prints `huros 0.1.0 (stage 0), LLVM 23.1.7`.
7. **Warnings.** Without `--quiet`, the warnings found before an error are printed with it, all in the order of their positions; `--quiet` leaves out every warning.

## Consequences

- The exit statuses that the conformance runner and the driver's integration tests expect follow from this record and Section 8.8.
- Stage 1 follows the same rules unless a later record changes them.

## Goals and sections

G3; Sections 8.1, 8.8 and 8.13.
