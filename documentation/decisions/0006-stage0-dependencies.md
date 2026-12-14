# 0006. Stage 0 uses only the Rust standard library

Status: accepted in milestone 1. Origin: implementation team.

## Context

Stage 0 is the root of trust of the bootstrap chain (decision 0001): every later stage is built by it, directly or indirectly. Each third-party crate it depends on is code that the chain trusts without review, and a crate fetched from a registry is also an input that can change between builds.

Stage 0 needs SHA-256 (symbol names of erratum E11 and the content hash of Section 8.11), a TOML 1.0 reader and writer (Sections 8.9 and 8.12), and process management for the LLVM tools. The reference compiler needs the same pieces written in Huros.

## Decision

Stage 0 depends on the Rust standard library only. Its `Cargo.lock` lists no package from a registry. SHA-256 is implemented in `compiler/stage0/base` and tested against the test vectors of FIPS 180-4 and the content-hash test vector of Section 8.11; the TOML reader and writer are written when the manifest is implemented (milestone 8).

## Consequences

- Building stage 0 needs no network access beyond the Rust toolchain itself, and the bootstrap's trusted code is the Rust toolchain, LLVM 23.1.7 and this repository.
- The cost is writing and testing those pieces in stage 0. Stage 1 needs them in Huros anyway, so stage 0's versions also serve as references for the port.

## Goals and sections

G2; Sections 7.12, 7.13, 8.9, 8.11 and 8.12.
