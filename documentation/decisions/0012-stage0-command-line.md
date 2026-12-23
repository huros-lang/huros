# 0012. Stage 0's command line and exit statuses

Status: accepted in milestone 1. Origin: implementation team, after implementation review cycle 1 of milestone 1.

## Context

Section 8.8 gives the exit statuses: 0 for success, 1 when the program has errors, 2 when the command line is invalid, 3 when a dependency cannot be resolved, and 4 for an internal compiler error, whose message identifies the compiler version and phase. Section 8.1 lists the commands and the options of every command. Several cases need a decision: arguments that are not text, a source that cannot be read, tools that are missing, and the order in which problems are found.

## Decision

1. **Arguments.** Stage 0 reads its arguments as the system gives them. A path, the source or the value of `--output`, may hold any bytes. Every other argument must be valid UTF-8: a command, an option name or an option value that is not is an invalid command line. A single-file program whose file name is not valid UTF-8 is an invalid command line too (erratum E24).
2. **Order.** The grammar of the whole command line is checked first, for every command of Section 8.1, those that stage 0 does not implement included: the command, its operands, each of its options with its argument, the values that Sections 8.1 to 8.7 enumerate, a positive `--jobs`, an `--output` that is not empty, and options given twice that their tables do not mark as repeatable. Then what the command line names is validated, for every command that names it: the target identifiers, the source, which is read in full so that a source that does not exist or cannot be read is found here, the profile of a single-file program, and the executable names of erratum E21 for every target of the matrix that `huros compile` or `huros run` would build for. Only then is anything refused that stage 0 does not implement (decisions 0010 and 0011), and only then are the source's bytes decoded (erratum E17) and checked. So an invalid command line is exit status 2 whatever the program holds and whatever stage 0 leaves out, and the source's diagnostics come only from a valid command line. The arguments that only a command itself can judge, such as the name given to `huros new`, the paths given to `huros format`, the dependency name of `--update` and the processor name of `--cpu`, are left to the command, so stage 0 refuses those commands before judging them; the profile of a package, which its manifest may define, is judged when packages are read (milestone 8).
3. **Exit status 2** covers an unknown command or option, an option without its argument, an invalid option value, which an empty `--output` is because it names no directory, an option given twice that may not be repeated, an operand that the command does not take or a missing name of `huros new`, an identifier that is not a target of Section 8.10, a source that does not exist, cannot be read, or is neither a `.huros` file nor a directory with `huros.toml`, a profile that is not built in, and errata E21 and E24.
4. **Exit status 4** covers the refusals of decisions 0010 and 0011 and every failure of the compiler's environment, each in the format `internal error in huros 0.1.0 stage 0, phase NAME: MESSAGE`. The phase is `driver` for the command line, for files that cannot be written, for temporary directories that cannot be created or removed, and for standard output or standard error when a write to it fails, such as a pipe whose reader has closed it (`cannot write to standard output: ERROR`), `backend` for `llc`, and `linker` for `ld.lld`. Stage 0 never ends with a panic: a failed write of the report of a failed write is ignored, and the exit status is still 4. A temporary directory that a failed build leaves behind is removed when the build stops, and a failure to remove it is reported on standard error, ignoring a failure of that write, without changing the build's exit status. A missing LLVM tool, or one of another release, is an internal error of the phase that uses it.
5. **Options without effect.** `--jobs N` is validated, a positive number in decimal digits, however large, and changes nothing: stage 0 runs one job, which no maximum forbids. `--offline` changes nothing, since stage 0 never uses the network.
6. **Help.** `--help` prints the usage of the command given, or of every command without one, and exits with status 0, also for a command that stage 0 does not implement, whose usage says so. `--version` prints `huros 0.1.0 (stage 0), LLVM 23.1.7`.
7. **Warnings.** Without `--quiet`, the warnings found before an error are printed with it, all in the order of their positions; `--quiet` leaves out every warning.

## Consequences

- The exit statuses that the conformance runner and the driver's integration tests expect follow from this record and Section 8.8.
- Stage 1 follows the same rules unless a later record changes them.

## Goals and sections

G3; Sections 8.1, 8.8 and 8.13.
