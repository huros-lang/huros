# 0004. Host targets

Status: accepted in milestone 1. Origin: given by the project owner.

## Context

Stage 0 implements only the targets of the build machines (Section 7.13). Chapter 11 lists 118 targets with their statuses.

## Decision

The host targets are implemented in this order:

1. `x86_64-unknown-linux-gnu`
2. `aarch64-unknown-linux-gnu`
3. `aarch64-apple-darwin`
4. `x86_64-pc-windows-msvc`

The rest of the matrix of Chapter 11 comes after stage 1 exists, in milestone 10.

## Consequences

- Milestones 1 to 9 run their tests on `x86_64-unknown-linux-gnu`; the other three host targets are added to the CI as stage 0 gains them.
- Stage 0 records, for each host target, its triple, its LLVM data layout and its linker. The data layouts of LLVM 23.1.7 for the four targets are:
  - `x86_64-unknown-linux-gnu`: `e-m:e-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128`
  - `aarch64-unknown-linux-gnu`: `e-m:e-p270:32:32-p271:32:32-p272:64:64-i8:8:32-i16:16:32-i64:64-i128:128-n32:64-S128-Fn32`
  - `aarch64-apple-darwin`: `e-m:o-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-n32:64-S128-Fn32`
  - `x86_64-pc-windows-msvc`: `e-m:w-p270:32:32-p271:32:32-p272:64:64-i64:64-i128:128-f80:128-n8:16:32:64-S128`

  They were read from the IR that the LLVM 23.1.7 release's own C front end emits for each triple.

## Goals and sections

G4, G6; Sections 7.9, 7.13, 8.10 and Chapter 11.
