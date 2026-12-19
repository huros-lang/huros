# 0002. Stage 0 language and backend

Status: accepted in milestone 1. Origin: given by the project owner; the pinned patch release and its hash were chosen by the implementation team.

## Context

Section 7.13 leaves the implementation language of stage 0 open. Section 7.5 states that the reference compiler uses LLVM 23 through the interface LLVM provides for bindings from other languages, and that one LLVM release is pinned per Huros release.

## Decision

1. Stage 0 is written in Rust, stable channel, and is built with one pinned stable release, named in `compiler/stage0/rust-toolchain.toml`: 1.100.1, the stable release when milestone 1 was reviewed. A pinned release keeps warnings and lints the same on every machine and in CI; moving it is a change to that file and this record.
2. Stage 0 emits textual LLVM IR and drives the LLVM tools as separate processes: `llc` turns the IR into object files, `ld.lld` links them for ELF targets and `lld-link` for Windows targets. Apple targets link with the linker of the installed Xcode, as Section 7.9 states. Stage 0 therefore needs no LLVM bindings and no LLVM library at build time.
3. Stage 1 uses LLVM's C interface, as Section 7.5 states.
4. The pinned release is LLVM 23.1.7, the latest patch release of LLVM 23 when milestone 1 started. The tools come from the release archive `LLVM-23.1.7-Linux-X64.tar.xz` of the `llvmorg-23.1.7` tag of the LLVM project on GitHub, SHA-256 `18d3b71c62d87d2593e10fb8043b2c7484f3467fd2628c0055ff4629bfe48d78`. That hash equals the subject digest recorded in the release's SLSA provenance attestation (`LLVM-23.1.7-Linux-X64.tar.xz.jsonl`); the signature of the attestation itself was not verified.
5. Stage 0 finds the tools in the directory named by the environment variable `HUROS_STAGE0_LLVM`, or else on the `PATH`. Before the first use it runs `llc --version` and `ld.lld --version` and refuses to continue, with exit status 4, unless their output names LLVM 23.1.7 and LLD 23.1.7, so a build never silently uses another code generator or linker.

## Consequences

- Textual IR is a stable, inspectable interface: `huros compile --emit llvm` writes exactly what `llc` reads.
- Each compilation pays for starting `llc` and the linker as processes. Stage 0 performs no optimization, so this cost is acceptable for its sole purpose.
- Moving the pin to a later LLVM release changes this record and the CI cache key together.

## Goals and sections

G1, G4, G6; Sections 7.5, 7.13 and Appendix B.
