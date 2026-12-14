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
