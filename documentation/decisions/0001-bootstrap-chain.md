# 0001. Bootstrap chain

Status: accepted in milestone 1. Origin: given by the project owner.

## Context

Section 7.13 requires the reference compiler to be written in Huros and built from nothing through a stage 0 compiler implemented outside Huros. Stage 0 "accepts the complete language but performs no optimization and implements only the targets of the build machines. Its sole purpose is to compile stage 1." Section 7.12 requires reproducible builds, and the CI compares two builds of the compiler byte for byte.

## Decision

1. Stage 0 is written outside Huros (decision 0002), performs no optimization, and targets only the build machines (decision 0004). It lives in `compiler/stage0`.
2. Stage 1 is the reference compiler, written in Huros, in `compiler/driver`, `compiler/frontend`, `compiler/flow`, `compiler/backend` and `compiler/tools`.
3. Stage 0 compiles the compiler sources into stage 1; stage 1 compiles them into stage 2; stage 2 compiles them into stage 3.
4. Stage 2 and stage 3 must be bit-identical. A difference is a defect of the compiler, never a tolerance of the check.
5. Stage 0 stays in the repository after stage 1 exists, so that the chain can always be restarted from sources.

## Consequences

- Stage 0 must accept the complete language that the compiler sources use, and reject every program the specification rejects, since stage 1 is checked by it (decision 0003).
- The reproducibility rules of Section 7.12 apply to stage 0's own outputs as well, so that stage 1 does not vary between build machines.
- The bootstrap comparison is part of milestone 9.

## Goals and sections

G2, G4; Sections 7.12 and 7.13.
