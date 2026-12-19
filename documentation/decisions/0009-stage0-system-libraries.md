# 0009. Stage 0 links against the build machine's own system libraries

Status: accepted in milestone 1. Origin: implementation team.

## Context

Section 7.9 links each target against a content-hashed target support package: for Linux with the GNU system library, link-time stubs generated from that library's published symbol version lists. The support packages, their recipes in `libraries/targets` and the cache that holds them belong to milestones 8 and 10. Stage 0 implements only the targets of the build machines (Section 7.13), whose system libraries are installed on those machines.

## Decision

On `x86_64-unknown-linux-gnu`, stage 0 links executables with `ld.lld` against the build machine's installed GNU system library: the start-up objects `crt1.o`, `crti.o` and `crtn.o` and the library `libc.so` from the multiarch library directory (`/usr/lib/x86_64-linux-gnu`, else `/usr/lib64`, else `/usr/lib`), dynamically, with the dynamic linker `/lib64/ld-linux-x86-64.so.2`. Each host target added later records its own equivalent.

The executable is not position-independent: `llc` compiles with the default relocation model of the target, which is static for executables, and `ld.lld` links without `-pie`. Section 7.9 does not ask for position-independent executables; stage 0's executables only compile stage 1, so the address randomization that a position-independent executable allows gains nothing there. `ld.lld` is given `--hash-style=gnu`, so the dynamic linker finds symbols through the GNU hash table that every supported system library reads, and `--eh-frame-hdr`, so the system's unwinder, which the trap path of milestone 6 uses for backtraces, finds the frame tables.

## Consequences

- Executables built by stage 0 depend on the build machine's GNU system library version for the symbols they use, as executables built with the support package's stubs would depend on the stubs' version.
- Reproducibility (Section 7.12) holds for a given build machine image; the support packages of milestone 8 remove that input for stage 1 (decision 0001). Until then this is an interim divergence from Sections 7.9 and 7.12.

## Goals and sections

G4, G6; Sections 7.9, 7.12 and 7.13.
