# Huros

Huros is a compiled, statically typed programming language. Its definition is the specification in `documentation/specification/huros-specification-v0.1.pdf`, together with the errata in `documentation/specification/errata.md`.

## Layout

The repository follows the tree of Section 10.1 of the specification; decision 0005 records the three additions inside it.

| Directory | Contents |
|---|---|
| `compiler/stage0` | The bootstrap compiler of Section 7.13, written in Rust |
| `compiler/driver`, `frontend`, `flow`, `backend`, `tools` | The reference compiler, written in Huros (milestone 9) |
| `libraries/runtime` | The runtime support library of Section 7.11 |
| `libraries/standard` | The standard library of Chapter 9 (milestone 7) |
| `tests` | The conformance suite, generated from the specification |
| `documentation/specification` | The specification, its sources and tools, and its errata |
| `documentation/decisions` | The decisions about how Huros is implemented |
| `documentation/implementation-review-log.md` | The implementation review cycles |

## Building stage 0

Stage 0 needs Rust 1.100.1, which `compiler/stage0/rust-toolchain.toml` pins so that `rustup` installs it, and the tools `llc` and `ld.lld` of LLVM 23.1.7 (decision 0002). Point `HUROS_STAGE0_LLVM` at the directory that holds them, or put them on the `PATH`. Cargo runs in `compiler/stage0`, as in CI, because `rustup` reads the pin from the directory it runs in; from the repository root it would use the default toolchain. The commands below run from the repository root.

```bash
(cd compiler/stage0 && cargo build --release)
```

```bash
export HUROS_STAGE0_LLVM=/opt/llvm-23.1.7/bin
```

```bash
compiler/stage0/target/release/huros compile hello.huros
```

The executable is written to `compiled/x86_64-unknown-linux-gnu/debug/hello` beside the source file (Section 8.2).

## Testing

```bash
(cd compiler/stage0 && cargo test)
```

```bash
python3 tests/run.py --compiler compiler/stage0/target/release/huros --milestone 1
```

`tests/README.md` describes the conformance suite and how it is generated.

## Status

Milestone 1: the walking skeleton. Stage 0 checks the command line of every command, and implements `huros check` and `huros compile` for a module of functions without parameters whose bodies call each other and print string literals, which it compiles on `x86_64-unknown-linux-gnu` when no function reaches a cycle of calls. It refuses every other command and construct, documentation included, with exit status 4 (decisions 0010 to 0012). The plan of milestones is in `documentation/implementation-review-log.md`.
