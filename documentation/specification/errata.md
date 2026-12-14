# Errata of the Huros specification, version 0.1

This file records every point where the implementation follows a resolution instead of the text of `huros-specification-v0.1.pdf`. The PDF stays authoritative everywhere else. An erratum is added only where the specification is silent, ambiguous or self-contradictory at a point that must be implemented; the implementation follows the adopted resolution and nothing else, and never diverges from the PDF without an erratum here.

Each entry gives:

- **Location**: the PDF pages and the sections concerned. Page numbers are those printed in the PDF footers, which equal the PDF page indices.
- **Problem**: what the PDF says, or fails to say.
- **Resolution**: the adopted wording, exactly as implemented.
- **Goal**: the design goal of Section 1.4 that the resolution serves.
- **Origin**: where the erratum comes from.
- **Implemented in**: the milestone that implements it.

E1 to E12 are the open findings of review cycle 21 of the specification (`review-log.md`), with the resolutions given by the project owner. E13 onwards were added while implementing.

## E1. Directory entries whose names are not valid UTF-8

- **Location**: pages 10, 272 to 273, 275 and 278; Sections 1.5 and 9.24.
- **Problem**: Section 9.24 states on page 272 that names that are not valid UTF-8 "are reported as `io.error.invalidinput` when they are listed", and also reports such names with U+FFFD in `name` and the exact bytes in `rawname` (page 273). Section 1.5 (page 10) relies on the second behaviour.
- **Resolution**: A directory entry whose name is not valid UTF-8 is reported successfully, with U+FFFD in name and the exact bytes in rawname. Ignore every statement that such a name gives io.error.invalidinput; invalidinput is only for entries that cannot be read.
- **Goal**: G6, while keeping G2: every entry can be listed and opened through its `rawname`, and every `string` still holds valid UTF-8.
- **Origin**: review cycle 21, finding 1 (blocking).
- **Implemented in**: milestone 7, `filesystem` module.

## E2. Shareability of the sync types

- **Location**: pages 99 and 295; Sections 6.8 and 9.28.
- **Problem**: The introduction of Section 9.28 states that every sync type "is shareable when its contents are sendable", which is false for `readwritelock`, which needs sendable and shareable contents, and for the guards, which are never shareable, as the table of Section 6.8 states.
- **Resolution**: The shareability of each sync type is exactly the table of Section 6.8: a readwritelock needs sendable and shareable contents, and guards are never shareable.
- **Goal**: G2 (data-race freedom, statement 6 of Section 5.1).
- **Origin**: review cycle 21, finding 2.
- **Implemented in**: milestone 5 (derived properties) and milestone 7, `sync` module.

## E3. Interrupt functions as values

- **Location**: page 42; Section 4.12. Related: Section 6.12 (page 105) and H0810 (page 136).
- **Problem**: Section 4.12 states that "interrupt and kernel functions never become values", which contradicts `hardware.handler(name)`, the documented way to put an interrupt function into a vector table.
- **Resolution**: Interrupt functions become values only as the argument of hardware.handler; kernel functions never do.
- **Goal**: G4 (vector tables of freestanding programs), keeping G2.
- **Origin**: review cycle 21, finding 3.
- **Implemented in**: milestone 4 (H0810) and milestone 10 (freestanding targets).

## E4. Arguments whose mode is not written

- **Location**: page 31; Section 3.4.2.
- **Problem**: Section 3.4.2 states that the receiver, a temporary passed to an `edit` parameter and the place operands of `assembly` "are the only ones whose mode is not written", which is false for arguments passed in `read` mode and for copied arguments, whose mode is never written either.
- **Resolution**: The sentence about arguments whose mode is not written covers only edit loans and moves.
- **Goal**: G3.
- **Origin**: review cycle 21, finding 4.
- **Implemented in**: milestone 4 (H0413 and H0414 checks).

## E5. Places whose type is a type parameter

- **Location**: pages 43, 45 to 47 and 96; Sections 4.13, 4.18 and 6.6.
- **Problem**: The meaning of assignment, binding and access markers on a place whose type is a type parameter instantiated with a loan type is unstated.
- **Resolution**: Inside a generic body, a value of a type parameter is opaque. Assigning to a place of that type replaces the stored value, a loan included; a binding holds the value itself; every specialization keeps this meaning.
- **Goal**: G3 and G2: a generic body has one meaning, checked once, whatever its type arguments.
- **Origin**: review cycle 21, finding 5.
- **Implemented in**: milestone 4 (generics) and milestone 5 (loans).

## E6. What interface files hold

- **Location**: pages 46 and 115; Section 4.18 rule 8 and Section 7.10.
- **Problem**: Interface files omit the non-exported declarations that exported generic or inline bodies reach, the mark "for cross-module inlining" is undefined, and rule 8 of Section 4.18 is false for such bodies.
- **Resolution**: An interface file, and its hash, also hold the checked representation and signature of every non-exported declaration that an exported generic or inline body reaches. "Marked for cross-module inlining" means pragma inline always or hint.
- **Goal**: G3 and G6 (separate compilation), G1 (cross-module inlining).
- **Origin**: review cycle 21, finding 6.
- **Implemented in**: milestone 8 (interface files).

## E7. Dependency resolution as a least fixed point

- **Location**: page 128; Section 8.11.
- **Problem**: Dependency resolution is defined circularly: the selected revisions decide which manifests are read, and the manifests decide the selections.
- **Resolution**: Resolution is the least fixed point. Start from the root's requests. For each repository and compatibility line, select the lowest release at or above the highest minimum requested so far, read the manifests of every selected revision, and add their requests. Requests from revisions that a later selection replaces keep counting. Stop when no request is added. Selections only rise and releases are finite, so this terminates with one result.
- **Goal**: G6, and G2 through Section 7.12: the same graph gives the same result on every machine.
- **Origin**: review cycle 21, finding 7.
- **Implemented in**: milestone 8.

## E8. Path dependencies inside packages fetched from git

- **Location**: pages 125, 127 to 128 and 129 to 131; Sections 8.9, 8.11 and 8.12.
- **Problem**: A `path` dependency inside a package fetched from git is undefined.
- **Resolution**: In a package fetched from git, a path dependency names a directory of the same repository at the same commit. It must stay inside that repository, otherwise H1003, and it is locked as a git package with that directory and commit.
- **Goal**: G6, and G2: every fetched file is covered by a content hash.
- **Origin**: review cycle 21, finding 8.
- **Implemented in**: milestone 8.

## E9. Documentation examples of a user package

- **Location**: pages 16 and 119; Sections 2.4 and 8.4.
- **Problem**: How a documentation example of a user package is compiled is undefined.
- **Resolution**: A documentation example of a user package is compiled as the body of a function that the compiler adds to the module declaring the documented item, under a name no program can use, so the module's private names and imports are in scope. It runs like a test.
- **Goal**: G3 (documentation whose examples are compiled and run) and G2.
- **Origin**: review cycle 21, finding 9.
- **Implemented in**: milestone 8 (`huros test`).

## E10. Missing rows of Appendix B

- **Location**: pages 330 to 336; Appendix B.
- **Problem**: Appendix B lacks rows for several external claims: OpenBSD system-call pinning, BPF helper numbers and the BTF map layout, the UEFI conventions, the Cortex-M exception frame, the `getentropy` and Solaris `getrandom` limits, and level-triggered readiness on event ports.
- **Resolution**: Rows are missing for several external claims. No behaviour changes.
- **Goal**: G2 and G4: the guarantee's assumptions and the low-level interfaces rest on these external facts, which Appendix B exists to record.
- **Origin**: review cycle 21, finding 10.
- **Implemented in**: no implementation change; the rows are added when the errata are folded into the specification.

## E11. Default symbol names

- **Location**: page 113; Section 7.5.
- **Problem**: The `_H` symbol encoding is unspecified, and system libraries export names such as `_HUGE`, so a default name could collide with a system symbol.
- **Resolution**: A default symbol name is _H followed by the decimal length and bytes of each component, in order:
  - the first 16 hexadecimal digits of the SHA-256 hash of the package identity;
  - the module path;
  - the name;
  - for a specialization, I, then each type argument's canonical text with its length, then E.

  So a digit always follows _H.
- **Goal**: G2 (no ordinary definition replaces a system symbol at link time, and no two Huros definitions share a name by accident) and G4.
- **Origin**: review cycle 21, finding 11.
- **Implemented in**: milestone 1 (functions without type arguments) and milestone 4 (specializations). E13 defines the package identity that the first component hashes.

## E12. Writes to closed pipes and sockets

- **Location**: pages 115 to 116, 265 and 280; Sections 7.11, 9.23 and 9.25.
- **Problem**: On POSIX systems a write to a closed pipe or socket raises SIGPIPE, which ends the process instead of reporting `io.error.brokenpipe`.
- **Resolution**: The hosted start-up glue on POSIX systems ignores SIGPIPE. Socket writes also use MSG_NOSIGNAL, or SO_NOSIGPIPE where that is the mechanism. The process module restores the default disposition in every child before it executes the program. Writes then report io.error.brokenpipe. A Huros library linked into a foreign program keeps that program's disposition.
- **Goal**: G6 (servers and pipelines handle a closed peer as an error value) and G3.
- **Origin**: review cycle 21, finding 12.
- **Implemented in**: milestone 1 (the start-up glue ignores SIGPIPE) and milestone 7 (`io`, `network` and `process` modules).

## E13. The package identity hashed by default symbol names

- **Location**: pages 113, 127 to 128 and 131; Sections 7.5, 8.11 and 8.12, and erratum E11.
- **Problem**: E11 hashes "the package identity". Section 8.11 defines a package's identity for packages fetched from git, as its repository address, directory and compatibility line, but not as an exact text, and does not define it for the root package, a path dependency, a single-file program or the standard library. Every default symbol name depends on it, including that of `main`.
- **Resolution**: The package identity that a default symbol name hashes (E11) is the UTF-8 text made of three fields, each followed by one line feed: the package's source, its directory and its compatibility line. For a package fetched from git, these are the values of `source`, `directory` and `line` that its lockfile entry holds (Section 8.12), with an empty directory when the entry has none. For a package in a local directory, the source is `path+` followed by the path of its directory relative to the root package's source root, with `/` between components, the directory is empty, and the line is the compatibility line of the version in its manifest; the root package's source is `path+.`. A single-file program is a package whose source is `path+.`, whose directory and line are empty, and whose only module has the path formed by the file name without its `.huros` extension. The standard library's source is `standard`, its directory is empty and its line is the language version, `0.1`. The 16 hexadecimal digits that E11 takes from the hash are lowercase, as in a content hash (Section 8.11).
- **Goal**: G2 (distinct packages never share symbol names, and the names do not depend on the machine that builds them, as Section 7.12 requires) and G4.
- **Origin**: implementation, milestone 1: the symbol name of `main` needs it.
- **Implemented in**: milestone 1 (single-file programs) and milestone 8 (packages and dependencies).

## E14. The unit of a column

- **Location**: pages 69 and 132 to 136; Sections 5.12 and 8.13.
- **Problem**: Diagnostics and trap reports give line and column numbers that "count from 1" (Section 5.12) and mark spans under source lines (Section 8.13), without stating what a column counts. Characters outside ASCII can stand in a string literal before a later token on the same line, where a count of bytes and a count of characters differ. The reference grammar validator in `tools/hurosparse.py` counts characters.
- **Resolution**: A column number is one more than the number of Unicode scalar values that precede the position on its physical line. Under a source line, the marker line has one character for each Unicode scalar value of the line before the span, and one marker character for each Unicode scalar value of the span.
- **Goal**: G3: a position names the same character in every editor that counts characters, and agrees with the reference validator.
- **Origin**: implementation, milestone 1: stage 0 reports positions from its first milestone on.
- **Implemented in**: milestone 1 (positions) and milestone 3 (marker lines of the full diagnostic format).

## E15. The code of an unsatisfied bound

- **Location**: pages 44, 61, 66 to 67, 96 and 133 to 135; Sections 4.17, 5.8 (rule R11), 5.11, 6.5, 6.6 and 8.13.
- **Problem**: One unsatisfied bound can fall under several codes: `H0308`, "an interface that is not satisfied", which covers the derived interfaces of Section 4.17 as well; `H0601` to `H0603` of rule R11, for values passed to parameters bounded by `sendable`, `shareable` or `unanchored`; `H0301`, for exclusive type arguments (Section 6.6) and for reinterpretations and GPU buffer element types that are not plain (Section 5.11); and `H0418`, for a callable given for a function-type bound that asks for more than its capability (Section 6.5). An operator applied to a declared type calls the function of a prelude interface (Section 6.6), so a type without that function falls under both `H0301`, a call that reaches no function, and `H0308`. The specification does not say which code a given unsatisfied bound reports, so one program could be reported with different codes by two compilers.
- **Resolution**: An unsatisfied bound is reported with exactly one code, chosen in this order. A type that does not satisfy `plain` is H0301, as the entries for reinterpretation and GPU buffers state, and an exclusive type given where Section 6.6 forbids one is H0301. A callable whose capability a function-type bound does not allow is H0418. Where a value is passed to a parameter whose type is a type parameter bounded by `sendable`, `shareable` or `unanchored`, or a callable so passed returns a value whose type is a type parameter with such a bound, a type that lacks the property is H0601, H0602 or H0603 respectively (rule R11). An operator applied to values of a declared type that does not satisfy the operator's prelude interface (Section 6.6) is H0308. Every other unsatisfied bound, including one on a type argument written in a type, is H0308.
- **Goal**: G3: one program, one code, on every conforming compiler.
- **Origin**: implementation, milestone 1: the expected codes of the counterexamples of the specification's review log (decision 0008).
- **Implemented in**: milestones 4 and 5.

## E16. Compiling a program that declares no main

- **Location**: pages 6, 94, 117 and 133; Sections 1.3, 6.3, 8.1 and 8.13 (`H0323`).
- **Problem**: `huros compile` of a single-file program, or of an executable package, produces an executable whose entry is `main` (Section 6.3) or, on a freestanding target, the function with `pragma entry` (Section 6.12). The specification gives no diagnostic for a file that declares none: `H0323` covers an entry function whose signature is wrong, not a missing one. Meanwhile `huros check` must accept a file without `main`: the rejected programs of Section 5.12 that declare none, such as `firsttwo.huros`, produce exactly one diagnostic, about something else.
- **Resolution**: `huros compile` of a single-file program, or of an executable package, whose main module declares no function `main` on a hosted target, or no function with `pragma entry` on a freestanding target, is error H0323, reported at line 1, column 1 of that module. `huros check` does not require an entry function: it checks a file that declares none as a module, as the rejected programs of Section 5.12 show.
- **Goal**: G3: the command that needs an entry says so with a code, and checking stays possible for any module.
- **Origin**: implementation, milestone 1: `huros compile` must do something with a file without `main`.
- **Implemented in**: milestone 1.

## E17. A source file that is not valid UTF-8

- **Location**: pages 14 and 132; Sections 2.1 and 8.13 (`H0011`).
- **Problem**: Section 2.1 states that a source file is a sequence of Unicode scalar values encoded in UTF-8, but no diagnostic covers a file whose bytes are not valid UTF-8.
- **Resolution**: A source file whose bytes are not valid UTF-8 is error H0011, reported at the first byte that does not begin or continue a valid UTF-8 sequence; its column counts the Unicode scalar values before that byte on its line (erratum E14).
- **Goal**: G3: every invalid source file is rejected with a code at a position, like any other character that may not appear.
- **Origin**: implementation, milestone 1: the driver reads source files.
- **Implemented in**: milestone 1.
