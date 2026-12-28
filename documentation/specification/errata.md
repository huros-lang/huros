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

- **Location**: page 42; Section 4.12. Related: Section 6.12 (page 105) and H0810 (page 135).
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

- **Location**: pages 43, 45, 46 and 96; Sections 4.13, 4.18 and 6.6.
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
- **Problem**: E11 hashes "the package identity". Sections 8.11 and 8.12 make a package's source, directory and compatibility line its identity for the packages that a lockfile lists, those fetched from git and path dependencies (page 131), but give no exact text for it, and no identity at all for the root package, a single-file program or the standard library, which no lockfile lists. Every default symbol name depends on it, including that of `main`.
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

- **Location**: pages 44, 61, 67, 95 to 97 and 133 to 135; Sections 4.17, 5.8 (rule R11), 5.11, 6.5, 6.6 and 8.13.
- **Problem**: One unsatisfied bound can fall under several codes: `H0308`, "an interface that is not satisfied", which covers the derived interfaces of Section 4.17 as well; `H0601` to `H0603` of rule R11, for values passed to parameters bounded by `sendable`, `shareable` or `unanchored`; `H0301`, for exclusive type arguments (Section 6.6) and for reinterpretations and GPU buffer element types that are not plain (Section 5.11); and `H0418`, for a callable given for a function-type bound that asks for more than its capability (Section 6.5). An operator applied to a declared type calls the function of a prelude interface (Section 6.6), so a type without that function falls under both `H0301`, a call that reaches no function, and `H0308`. The specification does not say which code a given unsatisfied bound reports, so one program could be reported with different codes by two compilers.
- **Resolution**: An unsatisfied bound is reported with exactly one code, chosen in this order. A type that does not satisfy `plain` is H0301, as the entries for reinterpretation and GPU buffers state, and an exclusive type given where Section 6.6 forbids one is H0301. A callable whose capability a function-type bound does not allow is H0418. Where a value is passed to a parameter whose type is a type parameter bounded by `sendable`, `shareable` or `unanchored`, or a callable so passed returns a value whose type is a type parameter with such a bound, a type that lacks the property is H0601, H0602 or H0603 respectively (rule R11). An operator applied to values of a declared type that does not satisfy the operator's prelude interface (Section 6.6) is H0308. Every other unsatisfied bound, including one on a type argument written in a type, is H0308.
- **Goal**: G3: one program, one code, on every conforming compiler.
- **Origin**: implementation, milestone 1: the expected codes of the counterexamples of the specification's review log (decision 0008).
- **Implemented in**: milestones 4 and 5.

## E16. Compiling a program that declares no main

- **Location**: pages 6, 94, 104, 106, 117, 125 and 133; Sections 1.3, 6.3, 6.12, 8.1, 8.9 and 8.13 (`H0323`).
- **Problem**: `huros compile` of a single-file program, or of an executable package, produces an executable whose entry is `main` (Section 6.3) or, on a freestanding target, the function with `pragma entry` (Sections 6.12 and 8.9), although a kernel module for nvptx64-nvidia-cuda, which is a freestanding target too, has no entry function (Section 6.12). The specification gives no diagnostic for a file that declares none: `H0323` covers an entry function whose signature is wrong, not a missing one. Meanwhile `huros check` must accept a file without `main`: the rejected programs of Section 5.12 that declare none, such as `firsttwo.huros`, produce exactly one diagnostic, about something else.
- **Resolution**: `huros compile` of a single-file program, or of an executable package, whose main module declares no function `main` on a hosted target, or no function with `pragma entry` on a freestanding target other than nvptx64-nvidia-cuda, is error H0323, reported at line 1, column 1 of that module. A kernel module needs no entry function (Section 6.12). `huros check` does not require an entry function: it checks a file that declares none as a module, as the rejected programs of Section 5.12 show.
- **Goal**: G3: the command that needs an entry says so with a code, and checking stays possible for any module.
- **Origin**: implementation, milestone 1: `huros compile` must do something with a file without `main`; for kernel modules, implementation review of milestone 1, cycle 6, finding 1.
- **Implemented in**: milestone 1 (hosted targets) and milestone 10 (freestanding targets).

## E17. A source file that is not valid UTF-8

- **Location**: pages 14 and 132; Sections 2.1 and 8.13 (`H0011`).
- **Problem**: Section 2.1 states that a source file is a sequence of Unicode scalar values encoded in UTF-8, but no diagnostic covers a file whose bytes are not valid UTF-8. The nearest code, H0011, covers characters that may not appear outside string literals, comments and documentation (page 132), while an invalid byte can stand anywhere, inside a string or a comment as well.
- **Resolution**: A source file whose bytes are not valid UTF-8 is error H0011, wherever the bytes stand, string literals, comments and documentation included; this extends the meaning that Section 8.13 gives H0011. It is reported at the first byte that does not begin or continue a valid UTF-8 sequence; its column counts the Unicode scalar values before that byte on its line (erratum E14), after the byte order mark that may begin the file, which is ignored (Section 2.1).
- **Goal**: G3: every invalid source file is rejected with a code at a position, like any other character that may not appear.
- **Origin**: implementation, milestone 1: the driver reads source files.
- **Implemented in**: milestone 1.

## E18. Control characters

- **Location**: pages 21, 22, 132 and 325; Sections 2.9.4, 2.9.5 and 8.13 (`H0016`), and the production `string-character` of Appendix A.1.
- **Problem**: A string literal may not contain control characters (Section 2.9.4 and the production `string-character`), and the format word `quoted` writes escapes for them (Section 2.9.5), but the specification does not define the term. The control characters of Unicode, its general category Cc, include U+0080 to U+009F, which the reference validator in `tools/hurosparse.py` accepts in strings; it rejects only U+0000 to U+001F and U+007F.
- **Resolution**: A control character is a Unicode scalar value of the general category Cc: U+0000 to U+001F and U+007F to U+009F. A string literal that contains one is error H0016; it is written as an escape, such as `\u{85}`.
- **Goal**: G3 (no invisible character changes a string without a visible escape).
- **Origin**: implementation review of milestone 1, cycle 1, finding 6.
- **Implemented in**: milestone 1 (string literals) and milestone 7 (the format word `quoted`).

## E19. Where warnings W0101 and W0102 are reported

- **Location**: pages 17, 20 and 136; Sections 2.5, 2.7 and 8.13.
- **Problem**: W0101 reports "an identifier that differs from a reserved word only by letter case", and W0102 an identifier that has the form of a sized type name with an invalid width. An identifier occurs where it is declared and wherever it is used, and the specification does not say which occurrences produce the warning: one name could produce one warning or one for each use, and a program could receive warnings for names that another package declares.
- **Resolution**: W0101 and W0102 are reported once for each declaration whose name is such an identifier, at that name: a module-level declaration, a nested function, a parameter, a binding, including the names that a pattern or a for loop binds, a field, a variant, an interface member, a type parameter and an import alias. Uses of the name produce no warning.
- **Goal**: G3 (each name is flagged once, where its code base can rename it, as Section 2.5 intends).
- **Origin**: implementation review of milestone 1, cycle 1, finding 8.
- **Implemented in**: milestone 1 (function names) and milestone 4 (every other declaration).

## E20. An expression statement that is not a call

- **Location**: pages 28, 133 and 327; Sections 3.3.1 and 8.13 (`H0307`), and the production `simple-statement` of Appendix A.2.
- **Problem**: Section 3.3.1 states that an expression used as a statement must be a call, possibly under `try`, `must` or `else`, but names no code for a statement that is not one, such as a name or a literal alone on a line. The grammar accepts any expression as a simple statement, so such a statement is not a syntax error (`H0101`).
- **Resolution**: An expression used as a statement that is not a call, possibly under try, must or else, is error H0307, reported at the expression, whose value is not used.
- **Goal**: G3 (one code for every statement whose value is lost).
- **Origin**: implementation review of milestone 1, cycle 1, finding 19.
- **Implemented in**: milestone 1.

## E21. Executables named like a folder of the build

- **Location**: pages 118, 124 and 136; Sections 8.2, 8.9 (`package.name`) and 8.13 (`H1003`).
- **Problem**: Each target and profile directory of the output folder holds the executable, named after the package or, for a single-file program, after the file, with the target's conventional extension, next to the folders `modules` and `reports`. On targets whose executables have no extension, a program named `modules` or `reports` has an executable with the name of one of those folders, so the two cannot both be written. The files `..huros` and `...huros` have the names `.` and `..` without their extension, which on such a target would name the target and profile directory itself and the directory above it.
- **Resolution**: Compiling an executable whose name, with the target's executable extension, is modules, reports, a single dot or two dots is an invalid command line, exit status 2, for a single-file program, and error H1003 at its package.name for a package. Either is reported before anything is written.
- **Goal**: G3 (every build has the layout of Section 8.2).
- **Origin**: implementation review of milestone 1, cycle 1, finding 13, and cycle 8, finding 8 (the names of one and two dots).
- **Implemented in**: milestone 1 (single-file programs) and milestone 8 (packages).

## E22. Trap reports in Standard error blocks

- **Location**: pages 91, 108, 113 and 114; Sections 5.12.25, 6.13, 7.6 and 7.7.
- **Problem**: On hosted targets a trap report holds the code, the source location and function, a message, "and a backtrace when debug information is present" (Section 6.13). Every built-in profile has debug information (Section 7.6), which trap reports use to print backtraces (Section 7.7). The Standard error block of Section 5.12.25 shows the first two lines of a report and no backtrace, and the specification gives no text for a backtrace, so no compiler's output can equal that block.
- **Resolution**: A Standard error block that shows a trap report shows it without its backtrace: the report begins with exactly the lines shown, and the backtrace, when debug information is present, follows them. Such a block is therefore a prefix of the program's standard error.
- **Goal**: G3 (the examples stay exact wherever the specification fixes the text).
- **Origin**: implementation review of milestone 1, cycle 1, finding 17.
- **Implemented in**: milestone 6.

## E23. The names that warning W0205 covers

- **Location**: pages 17, 31, 136 and 138 to 153; Sections 2.5, 3.4.2, 8.13 (`W0205`), 9.2, 9.4 and 9.5.
- **Problem**: W0205 reports a module-level declaration that hides "a prelude function, type or constant other than a member of an interface". The prelude declares nothing it calls a constant, though the variants `less`, `equal` and `greater` of its enumeration `order` are written as bare names, as in `result is less`. The members of sequences, pointers, foreign function values and `formatter` (Sections 9.2 and 9.4) are prelude functions, but member syntax reaches them through the module that declares the receiver's type before any name in scope (Section 3.4.2), so a declaration of the same name changes only plain calls; the harness of the freestanding examples of the reference (Section 9.5) names its entry function `start`, a member of views. The forms of Table 4, such as `checked`, are builtins that are not ordinary functions. The specification does not say which of these names the warning covers.
- **Resolution**: W0205 covers the names of the prelude's types and interfaces (the composite type constructors, order, formatter and the prelude interfaces of Section 9.4), of its builtin functions and forms (Table 4), and of the variants less, equal and greater of order, which are the prelude's constants. It does not cover the members of sequences, pointers, foreign function values and formatter (Sections 9.2 and 9.4), properties included, which member syntax reaches through their types, the functions that satisfy the requirements of the prelude interfaces (equals, compare, format, debugformat, begin, next, beginedit, nextedit, consume, nextowned, add, subtract, multiply, divide, remainder and negate), which are interface members, the variants present, success and failure of optional and outcome, which are written in patterns, or the compile-time target module. Every one of these names is still found by name lookup in the prelude (Section 6.9).
- **Goal**: G3 (one warning for exactly the declarations that change what a prelude name means in their module).
- **Origin**: implementation review of milestone 1, cycle 1, finding 9.
- **Implemented in**: milestone 1 (function declarations) and milestone 4 (every other module-level declaration).

## E24. Single-file programs whose file names are not UTF-8

- **Location**: pages 117, 118 and 136; Sections 8.1, 8.2 and 8.13 (`H1008`), and erratum E13.
- **Problem**: The file name of a single-file program, without `.huros`, names its module (erratum E13) and its executable (Section 8.2), and diagnostics show the file name (Section 8.13). Systems such as Linux allow file names that are not valid UTF-8. The specification rejects such paths inside packages, whose content hash they would make differ between systems (`H1008`), but says nothing of a single-file program, which has no content hash.
- **Resolution**: A single-file program whose file name is not valid UTF-8 cannot be compiled or checked: huros reports an invalid command line, exit status 2.
- **Goal**: G3 (a program's name reads the same in every diagnostic and on every system).
- **Origin**: implementation review of milestone 1, cycle 1, finding 12.
- **Implemented in**: milestone 1.

## E25. A fails field on a declaration without a fails clause

- **Location**: pages 16 and 132; Sections 2.4 and 8.13 (`H0024`).
- **Problem**: The documentation field `fails` is "allowed only on declarations with a fails clause" (Section 2.4), but no code is given for a `fails` field on a declaration without one.
- **Resolution**: A documentation fails field on a declaration without a fails clause is error H0024, reported at the field word; this extends H0024 from parameter fields to fails fields, which both name something that the declaration does not have.
- **Goal**: G3 (every documentation field that does not fit its declaration has a code).
- **Origin**: implementation review of milestone 1, cycle 1, finding 3.
- **Implemented in**: milestone 4. Until then stage 0 refuses documentation with exit status 4 (decision 0010).

## E26. A configuration condition that names something else

- **Location**: pages 34, 36, 97, 98 and 132; Sections 3.7, 6.7 and 8.13 (`H0101`).
- **Problem**: Section 3.7 makes an invalid pragma argument error H0101 (page 34), and the argument of `pragma when` is a configuration condition (page 36), which "is an expression built only from literals, the properties of the target module, the variants of the enumerations those properties have ... and the operators and, or, not, == and !=; it may name nothing else", so that it can be evaluated before any other name is resolved (Section 6.7). The specification does not say whether a condition that names something else, such as a module-level constant, is such an invalid argument or an unknown name of the resolver (`H0201`), nor where its diagnostic is reported.
- **Resolution**: The condition of a pragma when that contains anything other than literals, properties of the target module, the variants of their enumerations and the operators and, or, not, == and != is error H0101, an invalid pragma argument, reported at the first such part.
- **Goal**: G3 (one code for every condition that cannot be evaluated before names are resolved).
- **Origin**: implementation review of milestone 1, cycle 1, finding 15 (the counterexample of review cycle 8, finding 8); the problem was restated in cycle 3, finding 7.
- **Implemented in**: milestone 4, whose resolver evaluates configuration conditions; its counterexample belongs to milestone 4.

## E27. Recursive functions whose omitted result type means nothing

- **Location**: pages 24, 45 and 133; Sections 3.2.1, 4.18 (rule 6) and 8.13 (`H0303`).
- **Problem**: Rule 6 of Section 4.18 requires a function that is part of a recursive cycle of calls within its module to state its result type (H0303), "because its type would otherwise depend on itself". In an exported function, an interface member and a foreign function, the same rule makes an omitted result type mean nothing, and it is "never inferred", so the type of such a function never depends on itself; the requirement as written covers these functions all the same.
- **Resolution**: In an exported function, an interface member and a foreign function, an omitted result type states the result type nothing, so such a function in a recursive cycle of calls is not error H0303. Every other function of a recursive cycle of calls within its module whose result type is omitted is error H0303, reported at its name.
- **Goal**: G3 (the header of a function decides alone: one that fixes its result type, stated or, in these three kinds of function, omitted, may be on a cycle of calls, and one whose result type is inferred may not, whatever the other functions of the cycle state).
- **Origin**: implementation review of milestone 1, cycle 2, finding 1.
- **Implemented in**: milestone 1 (functions without parameters, whose cycles stage 0 finds in the module) and milestone 4 (every function).

## E28. The files that huros compile writes for each kind of output

- **Location**: pages 115 and 118; Sections 7.10 and 8.2.
- **Problem**: Section 8.2 lets `--emit` ask for executable, library, object, assembly, llvm or interface output, and its tree places "object and interface files, one pair per module" in `modules`. It does not say where assembly and LLVM IR are written, what extension an object file has, or whether object files are written when only assembly or LLVM IR is asked for.
- **Resolution**: In the directory of each target and profile, huros compile writes the kinds that --emit asks for and nothing else. Each module's object file is written in modules when executable, library or object is asked for, with the extension .obj on Windows targets and .o on every other target, and the module's interface file beside it (Section 7.10). Each module's assembly is written in modules with the extension .s when assembly is asked for, and its LLVM IR with the extension .ll when llvm is asked for. Every file in modules is named after its module. The executable and the library are written as Section 8.2 states.
- **Goal**: G3 (one layout of the output folder on every conforming compiler).
- **Origin**: implementation review of milestone 1, cycle 2, finding 8.
- **Implemented in**: milestone 1 (executable, object, assembly and llvm on Linux targets), milestone 8 (library and interface files) and milestone 10 (the other targets).

## E29. The position of a lexical diagnostic

- **Location**: pages 14 to 23 and 132; Sections 2.1 to 2.9 and 8.13; erratum E14.
- **Problem**: Every diagnostic of Section 8.13 names a line and a column, but no rule of Chapter 2 says where its lexical codes are reported, and no Compiler diagnostic block of the specification shows one. A carriage return, an unclosed string literal or a misplaced comment can be reported at different positions by two conforming compilers; the reference grammar validator in `tools/hurosparse.py` reports some of them at the start of their line and others at its end.
- **Resolution**: A lexical diagnostic is reported at the first character of what the rule concerns. H0001 at the carriage return, H0002 at the tab, H0011 at the character, H0015 at the closing brace, H0016 at the control character and H0021 at the closing bracket. H0004 and H0020 at the word comment or documentation, H0010 at the first character of the literal, H0014 at the opening quotation mark, H0017 at the backslash of the escape, H0018 at the opening brace of the hole, and H0019 at the first token that the grammar of a format specification (Appendix A.1) does not allow, which is the closing brace of the hole when the specification is empty or ends before the number that `width`, `fixed` or `precision` needs. H0003, H0005 and H0022 at the first token of their line, and H0023 at the first token of the logical line that the end of the file leaves open. H0013 at the end of the line, where the closing brace of the hole is missing. A line that ends inside several string literals and holes gives one diagnostic, about the innermost of them: H0014 for a string literal, H0013 for a hole. H0024 at the name that a parameter field gives, or at the word fails of a fails field (erratum E25).
- **Goal**: G3 (one program, one diagnostic, at one position, on every conforming compiler).
- **Origin**: implementation review of milestone 1, cycle 2, finding 18.
- **Implemented in**: milestone 1 (every code but H0024, with H0019 only for an empty format specification and H0020 only for documentation that shares its line with other tokens or stands in a continued line), milestone 2 (H0019 for every other format specification) and milestone 4 (H0020 for documentation that no declaration follows, and H0024).

## E30. The positions of diagnostics about names, declarations and calls

- **Location**: pages 17, 25, 31, 97, 101 and 132 to 136; Sections 2.5, 3.2.1, 3.4.2, 6.6, 6.9 and 8.13 (`H0201`, `H0205`, `H0301`, `H0325`, `W0205`).
- **Problem**: Every diagnostic of Section 8.13 names a line and a column, but the rules that give an unknown name (H0201), a duplicate declaration (H0205), a call that no function accepts because of its number of arguments (H0301), a function without a body (H0325) and a declaration that hides a prelude name (W0205) do not say where the diagnostic is reported. Two conforming compilers can report one program at different positions.
- **Resolution**: A diagnostic about a name is reported at the name, and one about a declaration at the name that the declaration introduces. H0201 at the unknown name. H0205 at the name of the later declaration, with a label at the earlier one. H0325 at the name of the function without a body. W0205 at the name of the declaration that hides a prelude name. H0301 for a call whose number of arguments differs from the number of parameters of its function is reported at the first argument that no parameter takes, or, when an argument is missing, at the start of the call.
- **Goal**: G3 (one program, one diagnostic, at one position, on every conforming compiler).
- **Origin**: implementation review of milestone 1, cycle 3, finding 10.
- **Implemented in**: milestone 1 (functions without parameters, calls of them and of `print`) and milestone 4 (every declaration and call).

## E31. The extension of executables on targets that two rules or none name

- **Location**: pages 118 and 127; Sections 8.2 and 8.10.
- **Problem**: Section 8.2 names executables "with the conventional extension of the target: .exe on Windows, .wasm on WebAssembly, .efi on UEFI and .elf on freestanding targets", and gives nvptx64-nvidia-cuda the extension .ptx. Section 8.10 counts Cygwin as a system of its own, apart from Windows, and counts the UEFI and CUDA targets and the WebAssembly targets without a system as freestanding. The list therefore gives no extension for x86_64-pc-cygwin, whose executables are Windows executable files that the Cygwin toolchain writes with .exe, and two extensions for those freestanding targets. The extension decides the file that `huros compile` writes and whether erratum E21 refuses a program named `modules` or `reports`.
- **Resolution**: An executable for x86_64-pc-cygwin takes the extension .exe, as an executable for a Windows target does. An executable for a WebAssembly target takes .wasm, for a UEFI target .efi and for nvptx64-nvidia-cuda .ptx, although those targets are freestanding; .elf is the extension of the other freestanding targets, whose system is none. The executables of a target to which neither Section 8.2 nor this erratum gives an extension take none.
- **Goal**: G3 (one name for a program's executable on every conforming compiler).
- **Origin**: implementation review of milestone 1, cycle 4, finding 9.
- **Implemented in**: milestone 1 (the check of erratum E21 for every target of the matrix) and milestone 10 (writing executables for these targets).

## E32. The exit status of an error about a dependency

- **Location**: pages 67, 123 to 125, 128, 135 and 136; Sections 5.11, 8.8, 8.9, 8.11 and 8.13 (`H0807`, `H1001`, `H1002`, `H1003`, `H1008`), and erratum E8.
- **Problem**: Section 8.8 gives exit status 1 when "the program has errors" and exit status 3 when "a dependency could not be resolved, fetched or verified". An error in the manifest of a dependency fits both: H1001, H1002 and H1003 there, the H1003 of erratum E8 for a path dependency that leaves the repository of a package fetched from git included, are errors in a file of the program, and the dependency cannot be resolved. So does H1008 for a package fetched from git that holds a symbolic link or a path that is not valid UTF-8, whose files cannot be hashed and so cannot be verified, and H0807, which fails the build when a dependency's unchecked report differs from the audit value that the depending package's manifest records (Section 5.11): the dependency cannot be verified as audited. The status is how a build script tells an error in its own code from a dependency that needs attention.
- **Resolution**: A command that stops at an error in the manifest of a dependency, H1001, H1002 or H1003, the H1003 of erratum E8 included, at error H1008 for a package fetched from git, or at error H0807, ends with exit status 3. An error in the root package's own manifest ends with exit status 1 wherever it stands, in a dependency entry or at the package name of erratum E21, and so does an error in the sources of any package.
- **Goal**: G3 (one status for one failure on every conforming compiler) and G6 (builds that tell a changed dependency from an error in their own code).
- **Origin**: implementation review of milestone 1, cycle 4, finding 2, cycle 5, finding 4, and cycle 6, finding 1.
- **Implemented in**: milestone 8.

## E33. The code of coercing an editing closure to an erased function type

- **Location**: pages 42, 47, 95 and 135; Sections 4.12, 4.19, 6.5 and 8.13 (`H0418`).
- **Problem**: Section 4.12 says that only a closure that is not an editing closure can be coerced to its erased form, and Section 6.5 that an editing closure cannot be coerced to an erased function type, but neither gives a code. Section 6.5 and the catalogue give H0418 for a consuming closure coerced in the same way, and a coercion that does not exist is also a type mismatch, H0301, so two compilers can report one program with different codes.
- **Resolution**: Coercing an editing closure to an erased function type is error H0418, as it is for a consuming closure.
- **Goal**: G3 (one program, one code, on every conforming compiler).
- **Origin**: implementation review of milestone 1, cycle 6, finding 1.
- **Implemented in**: milestone 5.

## E34. The line that a failing main writes

- **Location**: page 94; Section 6.3.
- **Problem**: When `main` fails with an error whose type is printable, the program "writes error: followed by the error's text to standard error". The text does not say whether anything stands between the colon and the error's text, or whether a line feed ends the line, so two conforming compilers can write different bytes for one program.
- **Resolution**: The program writes `error:`, one space, the error's text and one line feed to standard error. When the error's type is not printable, it writes nothing.
- **Goal**: G3 (one program, one output, on every conforming compiler).
- **Origin**: implementation review of milestone 1, cycle 6, finding 1.
- **Implemented in**: milestone 6.

## E35. A package's own .gitattributes files

- **Location**: pages 128, 129 and 141; Sections 8.11 and 9.2 (`embedfile`).
- **Problem**: Section 8.11 says that the line of `vendor/.gitattributes` "turns off every conversion that git can apply when it stores or checks out the vendored files, so their content hashes are the same on every system". Git gives the attributes file nearest to a file the last word, so a `.gitattributes` file inside a vendored package overrides that line for the package's files. With `* text=auto` in it, a checkout under `core.autocrlf=true`, the default of Git for Windows, converts the line endings of the package's files, and every build from the vendor folder then fails with H1005.
- **Resolution**: A file named `.gitattributes`, in any directory of a package, is left out of the package's content hash, as a directory named `.git` is, and `huros fetch --vendor` does not copy it, so `vendor/.gitattributes` is the only attributes file in the vendor folder. The attributes files of the directories above the vendor folder cannot turn a conversion on for the vendored files, because git lets the file nearest to a path decide each attribute. Because no hash covers such a file, a build never reads one: `embedfile` treats it as a missing file (H0316).
- **Goal**: G6 (a vendored package builds on every system, whatever its repository's attributes say).
- **Origin**: implementation team, while writing the vendor case of the conformance suite; checked with git 2.43.0.
- **Implemented in**: milestone 4 (`embedfile`) and milestone 8 (the content hash and the vendor folder).

## E36. The code of an indented first line

- **Location**: pages 14, 132 and 326; Section 2.2 (rule 2), Section 8.13 (`H0003` and `H0005`) and the layout procedure of Appendix A.1.
- **Problem**: Rule 2 of Section 2.2 gives the first logical line of a file indentation zero, but no code for a file that breaks it. H0003 covers a block indented by another amount than four spaces, and the first line follows no block header. The layout procedure produces INDENT for a line indented four spaces more than the previous one, and the first line has none. The reference grammar validator in `tools/hurosparse.py` reports H0101 when the indentation is four spaces and H0003 for any other amount.
- **Resolution**: A first logical line whose indentation is not zero is error H0005, whatever the amount, reported at its first token: no block encloses the line, so its indentation matches none.
- **Goal**: G3 (one mistake, one code, whatever the number of spaces).
- **Origin**: implementation team, while planning milestone 2.
- **Implemented in**: milestone 1.

## E37. Which opening bracket a closing bracket closes

- **Location**: pages 14, 22, 132 and 325; Sections 2.2.1, 2.9.5 and 8.13 (`H0021`), and the production `interpolation` of Appendix A.1.
- **Problem**: H0021 is "a closing bracket without an opening bracket", and line ends are ignored while a bracket "is still open" (Section 2.2.1), but the specification does not say whether a closing bracket can close an opening bracket of the other kind. In `[1, 2)` the parenthesis is H0021 if it cannot and an unexpected token, H0101, if it can, and the next line continues this one in the first reading only. Nor does it say whether the brackets of the expression in an interpolation hole are matched in the hole alone, or what the closing brace of `"{(a}"` is. The reference grammar validator in `tools/hurosparse.py` counts both kinds together, and reports that brace as a character that may not appear outside string literals, H0011, although it stands in one.
- **Resolution**: A closing bracket closes the innermost open bracket, which must be of its own kind. A closing bracket for which no bracket is open, or whose innermost open bracket is of the other kind, is error H0021, reported at the closing bracket. The brackets of the expression in an interpolation hole are matched within the hole. The first closing brace outside the string literals of that expression ends the hole; when a bracket of the expression is open there, the brace is an unexpected token, error H0101, reported at the brace.
- **Goal**: G3 (the diagnostic names the bracket or brace that shows the mistake, not a later line or the end of the file).
- **Origin**: implementation team, while planning milestone 2.
- **Implemented in**: milestone 1.

## E38. Moving out of an element that a view reaches

- **Location**: pages 53, 60, 134 and 135; Section 5.4, rule R3 of Section 5.8, and Section 8.13 (`H0411` and `H0421`).
- **Problem**: Section 5.4 gives `move boxes[0]` two codes when `boxes` is a view or an editview: "a place reached through a loan [...], or through a view or an editview, belongs to someone else, so moving out of it is error H0421", and "a value may also not be moved out of an element of an array or view" is H0411. The same happens to a field of a value whose type has a cleanup function when a loan reaches that value. Rule R3 names both codes for the same conditions.
- **Resolution**: A move out of a place whose path goes through a loan, a view or an editview is error H0421, whatever else the path goes through. H0411 covers the places that the function owns: an element of an array, anything inside one, and a field of a value whose type has a cleanup function.
- **Goal**: G3 (one mistake, one code, and the one that names the reason that remains when the element or the cleanup function is gone: the value belongs to someone else).
- **Origin**: implementation review of milestone 1, cycle 7, while adding the programs of finding 8.
- **Implemented in**: milestone 5.

## E39. The kind of a BPF map

- **Location**: pages 18 and 106; Sections 2.6 (`type`) and 6.12 (BPF).
- **Problem**: Section 6.12 declares a map as a structure whose fields describe it "in the form that the kernel's loader library reads from the program's BTF type information", with "the kind of map" as one of the numbers. That library, libbpf, looks each property up by the name of its field, takes the kind of the map from the field named `type`, and refuses a map without it. `type` is a keyword, so no structure can have a field of that name, and no program can declare a map that the library accepts.
- **Resolution**: In the structure of a map, the type of a module-level variable with `pragma section ".maps"`, the field that gives the kind of the map is named `type_`, and the debug information gives it the name `type`. Every other field keeps its name there.
- **Goal**: G4 (a program can declare the maps it shares with the kernel and with user space) and G3 (one documented name instead of a general way to write reserved words as names).
- **Origin**: implementation review of milestone 1, cycle 7, while adding the programs of finding 8; checked with libbpf 1.8.0.
- **Implemented in**: milestone 10.

## E40. Arguments that fit no field or no parameter

- **Location**: pages 26, 31, 32, 49, 132 and 133; Sections 3.2.2, 3.4.2, 4.21.2 and 8.13 (`H0201` and `H0301`).
- **Problem**: A structure is constructed "with a type call: the type name followed by arguments that name each field", of which those with defaults may be omitted, and an overlay value "by naming exactly one field". No rule gives the code or the position of the diagnostic for a type call that breaks this: one that leaves out a field without a default, gives a field twice, gives an argument without a name, names something that is no field, or names none or several fields of an overlay. The same is missing for a named argument of a function call that names no parameter, or a parameter that an earlier argument already gives.
- **Resolution**: An argument name that is no field of the structure, or no parameter of the function, is an unknown name, error H0201, reported at the name. Any other argument that has no field or no parameter to go to is error H0301, reported at the first such argument: one without a name in the type call of a structure, one for a field or a parameter that an earlier argument already gives, and the second argument in the type call of an overlay. A type call that leaves out a field without a default, or that names no field of an overlay, is error H0301, reported at the start of the call, as erratum E30 reports a missing argument.
- **Goal**: G3 (one mistake, one code, at one position, on every conforming compiler).
- **Origin**: implementation review of milestone 1, cycle 8, finding 1.
- **Implemented in**: milestone 4.

## E41. Functions named create outside type calls

- **Location**: pages 32, 97 and 134; Sections 3.4.2, 6.6 and 8.13 (`H0326`).
- **Problem**: Section 6.6 makes functions named `create` the exception to the rule that two functions of a module share a name only if their first parameter types do not unify: a module declares at most one for each type it declares, the function is selected by its result type, and it is called only through type calls. The section does not say what a function named `create` is when its module does not declare its result type, as for one that returns nothing or an integer. Two such functions could be a second create function for one type (H0326), functions whose first parameter types unify (H0205) or no error, and one alone could be an error or not. Erratum E30 does not give the position of H0326.
- **Resolution**: The exception holds for every function named `create` that a module declares, whatever its result type, so H0205 is never reported for two of them. Two functions named `create` in one module are error H0326 when they return the same type, or one declared type with whatever type arguments, and no error otherwise; two that return nothing return the same type. A function named `create` whose result type its module does not declare is no error, and since no type call selects it, nothing can call it. H0326 for two functions is reported at the name of the later one, with a label at the earlier one. H0326 for a call of a function named `create` that is no type call is reported at the name `create`, before the arguments of the call are checked.
- **Goal**: G3 (one mistake, one code, at one position, on every conforming compiler).
- **Origin**: implementation review of milestone 1, cycle 9, finding 1.
- **Implemented in**: milestone 1 (functions without parameters and calls of them) and milestone 4 (every function and call).

## E42. A digit that a numeric literal cannot contain

- **Location**: pages 21, 132 and 325; Sections 2.9.1 and 8.13 (`H0010`); Appendix A.1.
- **Problem**: Section 2.9.1 makes a literal followed directly by a letter or underscore error H0010 and does not name a digit. The digits of a binary literal are 0 and 1 and those of an octal literal 0 to 7, so in `0b102` the longest literal is `0b10`, and in `0o78` it is `0o7`. Each spelling could then be one malformed literal (H0010), or two literals side by side, which no production of Appendix A.2 allows (H0101 at the second).
- **Resolution**: A numeric literal followed directly by a digit is error H0010 as well, at the first character of the literal (erratum E29).
- **Goal**: G3 (one mistake, one code, at one position, on every conforming compiler).
- **Origin**: implementation of milestone 1, after review cycle 9.
- **Implemented in**: milestone 1.

## E43. The code of a value that cannot become a dynamic value

- **Location**: pages 43, 44, 46, 47 and 133; Sections 4.16, 4.19 and 8.13 (`H0301` and `H0308`).
- **Problem**: A value whose type satisfies I is coerced to `dynamic of I` where one is expected, an edit loan of such a value to `editdynamic of I`, and a `memory.box of (T, A)` whose T satisfies I to `memory.box of (dynamic of I, A)`, for which T must be unanchored when I requires its conforming type to be. When the type does not satisfy I, no coercion applies, and the program falls under two codes: `H0301`, a type mismatch, and `H0308`, "an interface that is not satisfied". Erratum E15 chooses the code of an unsatisfied bound, and a coercion has no bound.
- **Resolution**: Where `dynamic of I`, `editdynamic of I` or `memory.box of (dynamic of I, A)` is expected, a value, an edit loan or a box that would be coerced to it if its type, or for a box its T, satisfied I is error H0308, reported at that value. A type that lacks a property that I requires of its conforming type, such as unanchored, does not satisfy I. A value that no conformance could make fit, such as a box with another allocator, is error H0301.
- **Goal**: G3: the diagnostic names the interface that is missing, as it does where generic code needs it (Section 5.12.14).
- **Origin**: implementation, milestone 1: the expected code of a program for cycle 13, finding 10 of the specification's review log (decision 0008).
- **Implemented in**: milestone 4.

## E44. An array filled with a value that cannot be copied

- **Location**: pages 41, 133 and 134; Sections 4.8 and 8.13 (`H0301`, `H0308` and `H0413`).
- **Problem**: The type call `array of (T, N) (value)` creates an array whose N elements are copies of value, and "T must then be copyable". Section 4.8 gives no code for a T that is not. No `where` clause states the condition, so erratum E15, which chooses the code of an unsatisfied bound, does not say whether it is one. One program could be reported as a type mismatch (`H0301`), as an interface that is not satisfied (`H0308`) or, when a named place gives the value, as a move without its marker (`H0413`).
- **Resolution**: The condition is a bound on T, as if a `where` clause of the type call stated `T is copyable`. A type call `array of (T, N) (value)` whose T is not copyable is error H0308, reported at the value, whatever N is and whether or not the value is written with `move`.
- **Goal**: G3: one program, one code, on every conforming compiler.
- **Origin**: implementation review of milestone 1, cycle 10, finding 8.
- **Implemented in**: milestone 4.

## E45. Strings passed to a writer

- **Location**: pages 22, 148, 265 and 268; Sections 2.9.5, 9.4 and 9.23.
- **Problem**: Section 2.9.5 says that a string with holes that is "passed straight to print, printerror or a writer", and whose holes the prelude formats, is never built, so it allocates nothing in the result region and has no region check. No call passes a string to a writer: the functions of `io.writer` take a `view of unsignedinteger8`, and one that a program declares can receive a text only as bytes that exist before the call. Whether `output.writeall("{count}\n".bytes)` counts decides whether the statement allocates, and can trap with T0005. The same question arises for `write` of `formatter`, which takes a string, since Section 9.4 names writers among its destinations.
- **Resolution**: In version 0.1 no call passes a string straight to a writer, so the words about writers in Sections 2.9.5 and 9.4 have no effect. A literal with a hole is formatted directly only when it is the argument of `print` or `printerror`. Everywhere else, also when its bytes are passed to a writer or when it is passed to `write` of `formatter`, it creates its string in the result region of the enclosing statement, with a region check.
- **Goal**: G3: the function that a statement calls shows whether it allocates, on every conforming compiler.
- **Origin**: implementation review of milestone 1, cycle 10, finding 16.
- **Implemented in**: milestone 6.

## E46. The positions of warnings W0302 and W0314

- **Location**: pages 41, 94 and 136; Sections 4.6, 6.4 and 8.13.
- **Problem**: W0302 reports an implicit copy of a value larger than 256 bytes, and W0314 a case that no value can reach. Every diagnostic of Section 8.13 names a line and a column, and neither rule says which. The rules also leave open which copies count: Section 5.4 copies a copyable value wherever a place gives it, a `return` statement ends the local that it names, and a generic declaration is checked once, without the sizes of its type arguments. Whether an `else` that no value can reach counts as an unreachable case is open as well.
- **Resolution**: W0302 is reported for every copy that Sections 4.19 and 5.4 make, in a function, of the value of a place or of the referent of a loan, when the size of its type on the compilation target is above 256 bytes: at the start of the expression that names the place or gives the loan, or, for a capture, at the name in the `take` clause. A `return` statement that names a local of the function, or a parameter in `take` mode, moves the value out, since the place ends there, and makes no copy. A value whose type contains a type parameter gives no warning W0302, because a generic declaration is checked once, for all its type arguments. W0314 is reported at the word `case` of every case whose patterns match only values that the cases before it without a guard match already. An `else` that no value can reach gives no warning.
- **Goal**: G3 (one program, one list of warnings, at one position each, on every conforming compiler).
- **Origin**: implementation of milestone 1, after review cycle 10: the programs that show these warnings.
- **Implemented in**: milestone 4.

## E47. A from clause that names a private field

- **Location**: pages 55, 101 and 132; Sections 5.6, 6.9 and 8.13.
- **Problem**: Section 5.6 says that a `from` clause in an exported function may name only exported fields, and gives no code and no position for one that names another field. The module's own code may name the field, so Section 6.9 alone does not reject the clause, and the clause is part of a header that other packages read.
- **Resolution**: A `from` clause in the header of an exported function that names a field which is not exported is error H0203, at the name of that field in the clause. The clause of a function that is not exported may name every field that its module can see.
- **Goal**: G3 (a caller can read every name in the header of an exported function).
- **Origin**: implementation of milestone 1, after review cycle 10: the rules of Chapter 5 that no program showed.
- **Implemented in**: milestone 4.

## E48. The code for assigning a constant

- **Location**: pages 54, 60, 92, 134 and 135; Sections 5.5, 5.8, 6.2 and 8.13.
- **Problem**: An assignment of a `constant` that has an initializer fits two codes: H0409, because the place is not mutable (Section 5.5 and rule R2), and H0502, "a constant assigned more than once" (Section 8.13). For a `constant` declared without an initializer, Section 6.2 allows an assignment "exactly once on every path", which leaves open whether a path without an assignment is an error of its own.
- **Resolution**: An assignment of a `constant` that is declared with an initializer, or of any part of it, is error H0409, as for every place that is not mutable. H0502 is reported only for a `constant` declared without an initializer, at an assignment that some path reaches after another assignment of it, which includes one in a loop body that a further iteration reaches again. A path that assigns it nowhere is no error in itself: a read that such a path reaches is H0501. After its assignment the constant is as immutable as every other, so an edit loan of it, and an assignment of a part of it, is H0409.
- **Goal**: G3 (one code for one mistake on every conforming compiler).
- **Origin**: implementation of milestone 1, after review cycle 10: the rules of Chapters 5 and 6 that no program showed.
- **Implemented in**: milestone 5.

## E49. Functions named cleanup that are no cleanup function

- **Location**: pages 92 and 134; Sections 6.2 and 8.13 (`H0330`).
- **Problem**: Section 6.2 lets a module declare `function cleanup(edit T value)` for a structure or enumeration that it declares, and says that a cleanup function "cannot fail and cannot be called directly". It gives a code only for one that is an `unchecked function`. One that declares `fails` or a result, one whose parameter has another mode, and a direct call of one have none, and each of these functions could also be an ordinary function that the language never calls, so that a value would lose its cleanup without a word.
- **Resolution**: A function declared at module level with the name `cleanup` and exactly one parameter, whose type apart from its mode is a structure or enumeration that the module declares, is the cleanup function of that type. It is error H0330, at its name, when the mode of the parameter is not `edit`, when it declares a `fails` clause or a result type other than `nothing`, or when it is an `unchecked function`. A call that selects a cleanup function is error H0330, at the name `cleanup` in the call. A function named `cleanup` with any other parameters is an ordinary function.
- **Goal**: G2 (no type loses its cleanup because of a slip in the header) and G3 (one code for one mistake).
- **Origin**: implementation of milestone 1, after review cycle 10: the rules of Chapter 6 that no program showed.
- **Implemented in**: milestone 4.

## E50. The code of a try, must, else or fail that does not fit

- **Location**: pages 32, 93 and 133; Sections 3.4.4, 6.3 and 8.13 (`H0301`).
- **Problem**: Section 6.3 says what `try` requires of the enclosing function: the same error type, or an enumeration with exactly one variant whose single payload has the error's type, for a failure, and an optional result type for `none`; that `try` cannot be applied to an optional in a function that declares `fails E`; and that a function that can fail declares its error type. Section 3.4.4 applies `try`, `must` and `else` to optional and outcome types and to calls of failable functions only. No code is given for a program that breaks one of these rules.
- **Resolution**: Each of these is a type mismatch, error H0301. It is reported at the word `try` when the failure or the absence that the operand can give cannot be reported by the enclosing function; at the word `try` or `must`, and for `else` at its left operand, when the operand is neither an optional, nor an outcome, nor a call of a failable function; and at the word `fail` when the enclosing function declares no `fails` clause.
- **Goal**: G3 (one code for one mistake on every conforming compiler).
- **Origin**: implementation of milestone 1, after review cycle 10: the rules of Chapter 6 that no program showed.
- **Implemented in**: milestone 4.

## E51. The code of an operator that a type does not have

- **Location**: pages 47, 97, 133 and 150; Sections 4.20, 6.6, 8.13 (`H0301` and `H0308`) and 9.4.
- **Problem**: Erratum E15 gives H0308 to an operator applied to values of a declared type that does not satisfy the operator's prelude interface. For the built-in types only Section 4.20 names a code, H0301 for the negation of an unsigned integer. The built-in types satisfy the prelude interfaces as well (Section 9.4), so `+` on two strings fits both codes. So does `==` on two arrays, whose conformance depends on the type of their elements. The bitwise operators and the shifts call no function of an interface and "apply only to integer and vector types" (Section 6.6), again without a code.
- **Resolution**: An arithmetic or comparison operator on a tuple, an array or an optional whose type would satisfy the operator's prelude interface if every component did is error H0308 when a component does not. Every other arithmetic or comparison operator that a built-in type does not have is error H0301, as the negation of an unsigned integer is, except where Section 4.15 gives H0312 for vectors. A bitwise operator or a shift on a type that is neither an integer nor a vector type is error H0301, also when the type is declared, because no function could provide it. An operator of either kind on a value of a type parameter whose bounds do not provide it is error H0308, because a further bound could.
- **Goal**: G3 (one code for one mistake on every conforming compiler, which names an interface only where a declaration could satisfy it).
- **Origin**: implementation of milestone 1, after review cycle 10: the rules of Chapter 6 that no program showed.
- **Implemented in**: milestone 4.

## E52. Function addresses in module-level constants

- **Location**: pages 97, 102 and 133; Sections 6.7, 6.10 and 8.13 (`H0316`).
- **Problem**: Section 6.7 says that a value that holds the address of a module-level function, "such as a foreignfunction or hardware.handler value", evaluates to a relocation. It also says that the compile-time evaluator rejects unchecked operations, and Section 6.10 makes the conversion of a function's name to `foreignfunction of S` an unchecked operation. Read together, no constant could ever hold a `foreignfunction` value.
- **Resolution**: The conversion of the name of a module-level function to `foreignfunction of S` is the one unchecked operation that the evaluator performs; its value is the relocation of Section 6.7. The conversion still needs an unchecked context, so a module-level constant gets such a value from a function whose unchecked block converts the name. Every other unchecked operation is error H0316.
- **Goal**: G4 (tables of callbacks and handlers are static data, as in C).
- **Origin**: implementation of milestone 1, after review cycle 10: the rules of Chapter 6 that no program showed.
- **Implemented in**: milestone 4.

## E53. The exit status of the other errors of dependencies

- **Location**: pages 101, 123, 126, 128, 131, 132 and 136; Sections 6.9, 8.8, 8.9, 8.11, 8.12 and 8.13 (`H0204`, `H1001` and `H1004` to `H1007`).
- **Problem**: Erratum E32 gives the exit status of errors in the manifests of dependencies, of H1008 and of H0807. Section 8.8 gives status 3 when "a dependency could not be resolved, fetched or verified" and status 1 when "the program has errors", and does not say which one ends a command that stops at a cycle among packages (H0204), at requests that cannot be satisfied together (H1004), at a content hash that differs from the lockfile (H1005), at a package that is missing while offline (H1006), at a lockfile that would change under `--locked` (H1007) or at one that is not valid TOML (H1001).
- **Resolution**: H0204 and H1004 end a command with exit status 3, because the dependencies cannot be resolved; so does H1006, because a package cannot be fetched, and H1005, because one cannot be verified. H1007 and the H1001 of a lockfile end it with exit status 1, because the error is in a file of the root package, and every dependency may be sound.
- **Goal**: G3 (one status for one failure on every conforming compiler) and G6 (builds that tell a dependency that needs attention from an error in their own files).
- **Origin**: implementation of milestone 1, after review cycle 10: the rules of Chapters 6 and 8 that no program showed.
- **Implemented in**: milestone 8.

## E54. Comparing pointers

- **Location**: pages 43, 143 and 150; Sections 4.14, 9.2 and 9.4.
- **Problem**: Section 4.14 says that checked code may compare pointers. No section says with which operators, or what the comparison gives, and the table of the built-in types that satisfy the prelude interfaces (Section 9.4) does not list pointers. So each of these could be right or an error: `<` on two pointers, a pointer given where a bound asks for `equatable`, `==` on two optional pointers, and a comparison of pointers at compile time, when their addresses are not known.
- **Resolution**: The operators `==`, `!=`, `<`, `<=`, `>` and `>=` apply to two values of one pointer type, in checked code, and compare their addresses as they compare the values of `address`. A pointer type satisfies none of the prelude interfaces that have functions, because Section 9.4 names none for it. A bound such as `equatable` or `ordered` therefore does not accept one, error H0308, and `==` on two optional pointers is error H0308 as well (erratum E51). A comparison of pointers cannot be evaluated at compile time, error H0316, just as `address` cannot (Section 9.2).
- **Goal**: G4 (checked code can tell two addresses apart with one instruction) and G3 (one meaning on every conforming compiler).
- **Origin**: implementation of milestone 1, after review cycle 10: the rules of Chapter 4 that no program showed.
- **Implemented in**: milestone 4.
