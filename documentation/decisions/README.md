# Decision records

Each file records one decision about how Huros is implemented: its context, the decision, and its consequences, with the goals (G1 to G6, Section 1.4) and the sections of the specification it rests on. The specification and its errata (`documentation/specification/errata.md`) decide what the language and toolchain do; these records decide how the implementation is built.

| Record | Decision | Origin |
|---|---|---|
| [0001](0001-bootstrap-chain.md) | The bootstrap chain of Section 7.13: stage 0 outside Huros, stage 1 in Huros, stages 2 and 3 bit-identical | given by the project owner |
| [0002](0002-stage0-language-and-backend.md) | Stage 0 is written in Rust and emits textual LLVM IR for the pinned LLVM 23 tools | given by the project owner |
| [0003](0003-stage0-complete-checker.md) | Stage 0 implements the complete checker, including every rule of Chapter 5 | given by the project owner |
| [0004](0004-host-targets.md) | The four host targets and their order | given by the project owner |
| [0005](0005-repository-tree.md) | The repository follows the tree of Chapter 10 | given by the project owner |
| [0006](0006-stage0-dependencies.md) | Stage 0 uses only the Rust standard library | implementation team |
| [0007](0007-stage0-runtime.md) | The runtime support library of stage 0's targets is written in LLVM IR | implementation team |
| [0008](0008-conformance-suite.md) | Format, generation and milestone scope of the conformance suite | implementation team |
| [0009](0009-stage0-system-libraries.md) | Stage 0 links against the build machine's own system libraries | implementation team |
| [0010](0010-constructs-beyond-the-milestone.md) | Stage 0 refuses constructs it does not implement yet, with exit status 4 | implementation team |
| [0011](0011-stage0-interim-limits.md) | What stage 0 leaves out until the milestone that implements it, and its nesting limit | implementation team |
| [0012](0012-stage0-command-line.md) | Stage 0's command line and exit statuses | implementation team |
| [0013](0013-reference-validator-divergences.md) | Where the reference grammar validator and stage 0 differ, and why stage 0 follows the PDF | implementation team |
| [0014](0014-license.md) | The repository is under the Apache License 2.0 with the LLVM exceptions | asked for by the project owner, chosen by the implementation team |
