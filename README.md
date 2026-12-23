<div align="center">

<img src="documentation/specification/assets/huros-icon.svg" alt="The Huros logo: a blue gust of wind" width="144" height="144">

# The Huros Programming Language

**Compiled, statically typed and memory safe, with direct control of the hardware.**

[![CI](https://github.com/huros-lang/huros/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/huros-lang/huros/actions/workflows/ci.yml)
[![Specification: 0.1](https://img.shields.io/badge/Specification-0.1-1B7FBF)](documentation/specification/huros-specification-v0.1.pdf)
[![Stage 0: Rust 1.100.1](https://img.shields.io/badge/Stage_0-Rust_1.100.1-CE422B?logo=rust)](compiler/stage0)
[![Backend: LLVM 23.1.7](https://img.shields.io/badge/Backend-LLVM_23.1.7-5C6BC0?logo=llvm)](documentation/decisions/0002-stage0-language-and-backend.md)
[![Status: in development](https://img.shields.io/badge/Status-in_development-F0883E)](#status)

[Specification](documentation/specification/huros-specification-v0.1.pdf) · [Quick start](#quick-start) · [Documentation](#documentation) · [Testing](#testing) · [Status](#status)

</div>

Huros is a systems programming language for kernels, firmware, games, desktop applications, servers and GPU compute. It has no garbage collector and no mandatory runtime. Code states how it accesses memory with three words, `read`, `edit` and `take`, and every program that the compiler accepts is memory safe, without lifetime parameters. Operations that the compiler cannot verify stand in `unchecked` blocks, each with a reason, and an audit report lists them all.

This repository holds the specification of the language, its compiler and libraries, and the conformance suite that tests the compiler against the specification.

> [!IMPORTANT]
> Huros is in development and not ready for use. The specification is at version 0.1, and the bootstrap compiler compiles only the first small programs, which [Status](#status) describes.

## Example

```huros
function integer sum(view of integer values)
    variable total = 0
    for value in values
        total += value
    return total

function main()
    constant numbers = [3, 5, 8]
    print("total {sum(numbers)}")
```

The program prints `total 16`. The array is passed as a view, without a copy, and an addition that overflowed would stop the program at that line instead of wrapping. The example is from Section 1.7 of the specification, and the bootstrap compiler does not compile it yet.

## Quick start

The bootstrap compiler, stage 0, runs on x86-64 Linux and needs these tools:

| Tool | Version | Used for |
|---|---|---|
| Rust | 1.100.1 | Building stage 0. `rustup` installs the version that `compiler/stage0/rust-toolchain.toml` pins. |
| LLVM | 23.1.7 | `llc` and `ld.lld`, which stage 0 runs to make an executable |
| GNU C library | that of the system | `crt1.o` and `libc.so`, with which executables are linked. Debian and Ubuntu have them in the package `libc6-dev`. |
| Python | 3.13 | The conformance suite |

1. Clone the repository and build stage 0. Cargo runs in `compiler/stage0`, where `rustup` finds the pinned version.

   ```bash
   git clone https://github.com/huros-lang/huros.git
   cd huros
   (cd compiler/stage0 && cargo build --release)
   ```

2. Name the directory that holds `llc` and `ld.lld`, such as the one below, unless they are on the `PATH`.

   ```bash
   export HUROS_STAGE0_LLVM=/opt/llvm-23.1.7/bin
   ```

3. Save this program as `hello.huros`.

   ```huros
   function main()
       print("hello")
   ```

4. Compile it, and run the executable, which stands in the folder `compiled` beside the source file.

   ```bash
   compiler/stage0/target/release/huros compile hello.huros
   compiled/x86_64-unknown-linux-gnu/debug/hello
   ```

## Documentation

| Document | Contents |
|---|---|
| [Language specification](documentation/specification/huros-specification-v0.1.pdf) | The definition of Huros: syntax, types, memory safety, semantics, standard library and toolchain |
| [Errata](documentation/specification/errata.md) | The corrections and clarifications of the specification, each with its problem, its resolution and the goal it serves |
| [Decisions](documentation/decisions/README.md) | How Huros is implemented, and why |
| [Conformance suite](tests/README.md) | The test cases, how they are generated from the specification, and how to run them |
| [Implementation review log](documentation/implementation-review-log.md) | The milestones, and every finding of the independent reviews with its resolution |

## Repository layout

The repository follows the tree of Section 10.1 of the specification. [Decision 0005](documentation/decisions/0005-repository-tree.md) records the three additions inside it.

| Directory | Contents |
|---|---|
| [`compiler/stage0`](compiler/stage0) | The bootstrap compiler of Section 7.13, written in Rust |
| [`compiler`](compiler) | The reference compiler, written in Huros (milestone 9) |
| [`libraries/runtime`](libraries/runtime) | The runtime support library of Section 7.11 |
| [`libraries/standard`](libraries/standard) | The standard library of Chapter 9 (milestone 7) |
| [`libraries/targets`](libraries/targets), [`libraries/boards`](libraries/boards) | The support packages of the targets, and the start-up code and linker scripts of microcontroller boards (milestones 8 and 10) |
| [`tests`](tests) | The conformance suite, generated from the specification |
| [`documentation`](documentation) | The specification with its sources and errata, the decisions and the review log |
| [`examples`](examples), [`benchmarks`](benchmarks), [`editors`](editors), [`installer`](installer) | Written in later milestones; a README in each folder states its purpose |

## Testing

Test the bootstrap compiler:

```bash
(cd compiler/stage0 && cargo test)
```

Run the cases of the conformance suite that it must pass at this milestone:

```bash
python3 tests/run.py --compiler compiler/stage0/target/release/huros --milestone 1
```

The suite holds more than 1,000 cases: the samples of the specification, the examples of its library reference, and programs for its rules and for the findings of its reviews. Each case belongs to the milestone that must pass it, and `--milestone` runs those up to the one it names.

## Status

Ten milestones lead from the skeleton of the repository to the compiler written in Huros and the rest of its targets. Each one ends with independent review cycles, and the next one starts only after their sign-off. **Milestone 1, the skeleton, is in review.** The [review log](documentation/implementation-review-log.md) lists all ten with their scope.

Stage 0 checks the command line of every command, and implements `huros check` and `huros compile` for a module of functions without parameters whose bodies call each other and print string literals. It compiles such a module on `x86_64-unknown-linux-gnu` when no function reaches a cycle of calls. It refuses every other command and construct, documentation included, with exit status 4 ([decisions 0010 to 0012](documentation/decisions/README.md)).
