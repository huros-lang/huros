<div align="center">

<img src="documentation/specification/assets/huros-icon.svg" alt="The Huros logo: a blue gust of wind" width="144" height="144">

# The Huros Programming Language

**A programming language made to be fast, safe and easy to read.**

[![CI](https://github.com/huros-lang/huros/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/huros-lang/huros/actions/workflows/ci.yml)
[![Specification: 0.1](https://img.shields.io/badge/Specification-0.1-1B7FBF)](documentation/specification/huros-specification-v0.1.pdf)
[![Rust: 1.100.1](https://img.shields.io/badge/Rust-1.100.1-CE422B?logo=rust)](compiler/stage0)
[![LLVM: 23.1.7](https://img.shields.io/badge/LLVM-23.1.7-5C6BC0?logo=llvm)](documentation/decisions/0002-stage0-language-and-backend.md)
[![License: Apache 2.0 with LLVM exception](https://img.shields.io/badge/License-Apache_2.0_with_LLVM_exception-3DA639)](LICENSE)
[![Status: in development](https://img.shields.io/badge/Status-in_development-F0883E)](#status)

[Specification](documentation/specification/huros-specification-v0.1.pdf) · [Quick start](#quick-start) · [Documentation](#documentation) · [Tests](#tests) · [Status](#status) · [License](#license)

</div>

Huros is a programming language for all kinds of software, from small tools and games to servers and operating systems. It is designed to run fast and to protect you from memory bugs, like reading past the end of a list or using data that is already gone. The code is mostly plain words, so you can follow it even if you have never seen Huros before.

This is where the language is being built. You will find its specification, its compiler and its tests here.

> [!IMPORTANT]
> Huros is still in development and not ready for real projects. Right now the compiler only understands very small programs. [Status](#status) tells you what works today.

## Example

This program adds up three numbers and prints `total 16`:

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

The compiler can't build this one yet. The program in the quick start below already works.

## Quick start

You need a 64-bit Linux computer (x86-64) and these tools:

| Tool | Version | What it is for |
|---|---|---|
| Rust | 1.100.1 | Building the compiler. If you use `rustup`, it picks the right version for you. |
| LLVM | 23.1.7 | Turning your code into a program that runs. You can get it from the [LLVM downloads](https://github.com/llvm/llvm-project/releases/tag/llvmorg-23.1.7). |
| C library files | the ones for your system | Linking programs. On Debian and Ubuntu, install the package `libc6-dev`. |
| Python | 3.13 | Running the tests. You don't need it just to try the language. |

1. Get the code and build the compiler:

   ```bash
   git clone https://github.com/huros-lang/huros.git
   cd huros
   (cd compiler/stage0 && cargo build --release)
   ```

2. Tell the compiler where LLVM is. This is the folder with `llc` and `ld.lld` in it. If both are already on your `PATH`, skip this step.

   ```bash
   export HUROS_STAGE0_LLVM=/opt/llvm-23.1.7/bin
   ```

3. Save this program as `hello.huros`:

   ```huros
   function main()
       print("hello")
   ```

4. Compile it and run it:

   ```bash
   compiler/stage0/target/release/huros compile hello.huros
   compiled/x86_64-unknown-linux-gnu/debug/hello
   ```

You should see `hello`.

## Documentation

| Document | What it covers |
|---|---|
| [Language specification](documentation/specification/huros-specification-v0.1.pdf) | How the whole language works. Section 1.7 has two short programs to start with. |
| [Errata](documentation/specification/errata.md) | Corrections to the specification |
| [Decisions](documentation/decisions/README.md) | Why the compiler is built the way it is |
| [Test suite](tests/README.md) | How the tests work and how to run them |
| [Review log](documentation/implementation-review-log.md) | What each review found and how it was fixed |

## What is in this repository

| Folder | What is inside |
|---|---|
| [`compiler/stage0`](compiler/stage0) | The first compiler, written in Rust. This is the one you build in the quick start. |
| [`compiler`](compiler) | A place for the main compiler, which will be written in Huros itself |
| [`libraries`](libraries) | Code that Huros programs need to run. The standard library will go here too. |
| [`tests`](tests) | The test suite |
| [`documentation`](documentation) | The specification, the decisions and the review log |
| [`examples`](examples), [`benchmarks`](benchmarks), [`editors`](editors), [`installer`](installer) | Empty for now. Each folder has a note about what will go in it. |

## Tests

To test the compiler:

```bash
(cd compiler/stage0 && cargo test)
```

To run the language tests that should pass today:

```bash
python3 tests/run.py --compiler compiler/stage0/target/release/huros --milestone 1
```

There are more than 1,300 language tests, and they check that the compiler does what the specification says. Most of them are for parts that are not built yet, so `--milestone` leaves those out.

## Status

Huros is being built in ten milestones, and each one has to pass an independent review before the next one starts. **Milestone 1, the foundation, is in review now.**

What works today, on 64-bit Linux:

- programs made of functions that print text and call each other
- `huros check`, which looks for mistakes in a program
- `huros compile`, which turns it into something you can run

If your program uses anything else, the compiler stops and tells you which part is missing.

The full syntax comes next, followed by the type and memory checks, the standard library and the other commands. After that, the compiler will be written again in Huros itself, and support for more platforms will follow. The [review log](documentation/implementation-review-log.md#milestones) lists all ten milestones.

## License

Huros is free and open source. You can use it, change it and share it under the [Apache License 2.0 with the LLVM exception](LICENSE).

The exception is there for the programs you make: you can share or sell them without adding our license.
