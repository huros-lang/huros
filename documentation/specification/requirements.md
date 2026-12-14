# Huros: Language Design Specification, always v0.1 until first stable release.

## 0. Role and deliverable

Act as a coordinated design team: language specifier, compiler engineer, standard library engineer, release and CI engineer, and technical writer. Research current, real-world implementation techniques before deciding anything.

Produce **one authoritative, multi-page PDF** specifying the complete Huros language, toolchain, standard library, repository layout, and CI strategy. The document must be detailed enough that an independent team could implement Huros from it without asking clarifying questions.

## 1. Design goals, in priority order

When two goals conflict, resolve in this order, state the tradeoff explicitly, and show how the design satisfies the weaker goal as far as physically possible. Never silently drop a goal.

1. **The hardware is the only speed limit.** No garbage collector, no mandatory runtime, no interpreter layer, no implicit heap allocation, no hidden bookkeeping in the default path. Every abstraction must compile down to what an expert would hand-write for that exact task. The language must never remove a capability the hardware offers.
2. **Memory safety is a guaranteed property of every program the compiler accepts.** Define the guarantee precisely, including its boundary. Never express it as a percentage, a superlative, or a marketing claim.
3. **Learnability.** Small, orthogonal, word-based keyword set. Indentation-delimited blocks. No sigils or punctuation puzzles. A competent programmer should read unfamiliar Huros code correctly on first pass.
4. **Low-level control stays available.** Memory layout, alignment, allocators, atomics, SIMD, linkage, calling conventions, freestanding and bare-metal targets, and direct hardware access.
5. **Originality where it matters.** Conventional fundamentals (variables, functions, loops, static types, modules) are expected and are not novelty claims. The core execution, safety, and abstraction model must be genuinely your own design, not a re-skin of an existing mechanism. For each distinctive feature, state the problem it solves and why the obvious conventional approach was rejected.
6. **Expressiveness.** A user must be able to write any program they can imagine: kernels, firmware, drivers, games, desktop apps, servers, distributed systems, GPU compute, data pipelines.

## 2. Identity and naming rules

- Name: **Huros**, a Cebuano word.
- **No tagline. No marketing descriptions. No roadmap. No comparisons to other languages. No other language may be named anywhere in the document.**
- Keywords, builtins, type names, standard library modules, functions, and methods are **flatlowercase**: all lowercase, words concatenated, no separators. Examples: `function`, `elseif`, `unsignedinteger8`, `float32`, `print`.
- User-defined identifiers are **not** restricted to flatlowercase. Any single-word identifier is legal, including `x12`, `HHFH_DDHD`, `hhh_dsw`. Flatlowercase is the documented convention for language and library surface only, never a compiler-enforced rule for user code. Define the exact identifier grammar and keyword collision rules.
- Overlong keywords may have official short aliases for convenience. Provide one alias table, prove no alias is ambiguous, and use the canonical long form consistently throughout the document.

## 3. Syntax

- Blocks are delimited by indentation. Specify the exact indentation rule, tab policy, continuation lines, and how empty blocks are written. Do not describe the syntax by listing what it lacks.
- Symbols appear only as operators (`+`, `-`, `*`, `/`, `%`, comparison, logical, bitwise, assignment). Everything else is a word.
- Declaration order follows this seed sample, which must remain valid under the final grammar:

```
function string x(string name) comment expected to return a string
    return "Hello {name}"

function main() comment infered
    print(x("huros"))
```

- Starting keyword inventory, to be corrected, extended, or pruned with a one-line justification per decision: `function`, `return`, `if`, `elseif`, `else`, `for`, `while`, `repeat`, `until`, `structure`, `enumeration`, `constant`, `variable`, `import`, `export`, `from`, `as`, `comment`, `documentation`, `pragma`. Add whatever the design genuinely needs, and reject anything that adds ceremony without value.
- Comments must work exactly in these three forms, and the grammar must disambiguate them unambiguously, including a trailing comment after a signature:

```
comment This is a single line comment

comment
    This is a comment that
    takes multiple lines
```

- String interpolation as shown: `print("something {something}")`. Define escaping, literal braces, format specifiers, and compile-time validation of interpolated expressions.
- `documentation` attaches to declarations, feeds editor hover and completion, and generates reference documentation. Define its grammar, attachment rules, and supported fields.
- `pragma` takes the form `pragma <name> <arguments>`. Enumerate every supported pragma, its scope, its legal arguments, and its effect on codegen.
- Provide a complete formal grammar (EBNF or equivalent), an operator precedence and associativity table, and a full keyword and alias table.

## 4. Types and inference

- Specify every primitive with exact width, signedness, alignment, representation, and literal syntax: sized integers and unsigned integers, `integer`, `float`, `float32`, `float64`, `string`, booleans, and whatever else the model requires. Define the width and behavior of the unsuffixed convenience types.
- Define composite and abstract types: structures, enumerations, arrays, slices or views, tuples, function types, optional and error types, generics or their equivalent, and reference or pointer-like constructs spelled with words rather than sigils.
- Define type inference precisely: where it applies, where explicit annotation is mandatory, how return type inference works (as in `function main()` above), and how inference interacts with generics and separate compilation.
- Define conversion rules. No silent lossy or surprising conversions. Overflow behavior must be specified, not left implicit.
- Define memory layout guarantees, padding, alignment control, and how the user requests specific layouts.

## 5. Semantics and the safety model

This section carries the most weight. Be rigorous, not aspirational.

- Define the mechanism that guarantees memory safety, with formal rules and worked examples showing both an accepted program and a rejected one, including the exact diagnostic text.
- Cover every failure class explicitly: out-of-bounds, null or absent values, uninitialized reads, dangling references, use-after-free, double free, iterator invalidation, data races, aliasing violations, integer overflow, and invalid enum states.
- **Reconcile goals 1 and 2 in writing.** Show which checks are discharged at compile time, which residual runtime checks remain and what they cost, and how a programmer reaches raw hardware capability without abandoning the guarantee. If the design includes an explicit escape mechanism, define its exact boundary, its audit surface, and why it is necessary. If it does not, demonstrate that drivers, allocators, and firmware are still writable.
- Define the concurrency and parallelism model, error handling model, generics or equivalent, compile-time evaluation, closures and capture rules, pattern matching, module and visibility rules, FFI, allocator control, and deterministic resource cleanup.
- Every feature must justify its existence against Section 1. Reject anything that adds learning cost without adding capability.

## 6. Implementation strategy

- State the actual buildable approach: frontend structure, intermediate representation, backend and codegen choice, optimization pipeline, debug info, link-time optimization, cross-compilation, and reproducible builds. Research current tooling and pick what exists today.
- Add a **feasibility appendix**. Every significant claim is marked verified or assumed, with the reasoning or source. No invented performance numbers, no fabricated citations, no invented benchmarks, no capability that current technology cannot deliver. If something is genuinely uncertain, say so and give the fallback.

## 7. Toolchain

- CLI uses `compile`, not `build`: `huros compile <source> [--output <dir>]`. With no output flag, artifacts go to a `compiled` folder created in the source root. Define the rest of the command set, keeping it small and consistent, with full flag tables and example invocations.
- Project manifest is a **TOML** file. Keep it minimal. Show one complete annotated example, define every field, its type, its default, and whether it is required. Define lockfile behavior.
- Dependencies resolve from **any git host or git URL**, requiring only a valid manifest and a valid package. Specify version, tag, branch, and commit resolution, transitive resolution, integrity verification, offline and vendored operation. No central registry is required.

## 8. Standard library and builtins

- Comprehensive builtins table: signature, semantics, allocation behavior, failure modes, complexity, compile-time availability.
- Comprehensive standard library, flatlowercase throughout, covering at minimum: collections, strings and text, unicode, math, time, filesystem, io, networking, threads and synchronization, atomics, simd, memory and allocators, randomness, encoding and serialization, process, testing, and diagnostics.
- Every public API documents signature, errors, complexity, allocation behavior, safety notes, and a runnable example.
- Define library layering: what is available on hosted targets, what degrades on freestanding targets, and what is unavailable where.

## 9. Repository layout

Specify and justify this tree, adding directories only with justification:

```
huros/
  installer/
    app/                  downloadable installer application that sets up Huros
    scripts/              command line installation scripts per platform
  compiler/
  documentation/
  libraries/
  editors/
    vscode/
    additional editor integrations/
  benchmarks/
    execution_time/
      warm/
      cold/
    peak_memory_usage/
    build_time/
    binary_size/
    lines_of_code/
    dependency_count_and_setup_time/
    runtime_errors_encountered/
  tests/
  examples/
```

Describe the purpose and contents of each directory, and the benchmark methodology for each metric. Do not publish invented results.

## 10. CI

State plainly that the pipeline is comprehensive, covering build, test, lint, formatting, documentation, packaging, and release across the full matrix. Do not invent pipeline internals or fabricate runner availability.

Then include the target matrix below verbatim, and for **each entry** verify and label its real status today: builds and runs tests natively, builds and tests under emulation or VM, cross-compile and link only, or not currently feasible with the reason. Verify every runner label and target identifier against current reality rather than assuming this list is accurate. Define the target naming scheme in the document's own terms.

```
# Apple Mobile, TV, Watch & Vision (via Xcode on macos-* runners)
aarch64-apple-ios
aarch64-apple-ios-sim
aarch64-apple-ios-macabi
x86_64-apple-ios
x86_64-apple-ios-macabi
aarch64-apple-tvos
aarch64-apple-tvos-sim
x86_64-apple-tvos
aarch64-apple-visionos
aarch64-apple-visionos-sim
aarch64-apple-watchos
aarch64-apple-watchos-sim
arm64_32-apple-watchos
x86_64-apple-watchos-sim
arm64e-apple-ios
arm64e-apple-tvos

# Android (via Android NDK + KVM-accelerated Emulator on ubuntu-* runners)
aarch64-linux-android
armv7-linux-androideabi
arm-linux-androideabi
thumbv7neon-linux-androideabi
x86_64-linux-android
i686-linux-android
riscv64-linux-android

# WebAssembly (build + test via Wasmtime / Node / headless browsers)
wasm32-unknown-unknown
wasm32-wasip1
wasm32-wasip1-threads
wasm32-wasip2
wasm32-wasip3
wasm32-unknown-emscripten
wasm32v1-none
wasm64-unknown-unknown

# Linux Other Architectures (via cross / zigbuild + QEMU user-mode on ubuntu-*)
arm-unknown-linux-gnueabi
arm-unknown-linux-gnueabihf
arm-unknown-linux-musleabi
arm-unknown-linux-musleabihf
armv5te-unknown-linux-gnueabi
armv5te-unknown-linux-musleabi
armv7-unknown-linux-gnueabi
armv7-unknown-linux-gnueabihf
armv7-unknown-linux-musleabi
armv7-unknown-linux-muslhfbihf
thumbv7neon-unknown-linux-gnueabihf
thumbv7neon-unknown-linux-musleabihf
riscv64gc-unknown-linux-gnu
riscv64gc-unknown-linux-musl
powerpc-unknown-linux-gnu
powerpc-unknown-linux-musl
powerpc64-unknown-linux-gnu
powerpc64-unknown-linux-musl
powerpc64le-unknown-linux-gnu
powerpc64le-unknown-linux-musl
s390x-unknown-linux-gnu
s390x-unknown-linux-musl
loongarch64-unknown-linux-gnu
loongarch64-unknown-linux-musl
mips-unknown-linux-gnu
mips-unknown-linux-musl
mipsel-unknown-linux-gnu
mipsel-unknown-linux-musl
mips64-unknown-linux-gnuabi64
mips64-unknown-linux-muslabi64
mips64el-unknown-linux-gnuabi64
mips64el-unknown-linux-muslabi64
sparc64-unknown-linux-gnu

# BSDs & Solaris/illumos (via KVM VM actions on ubuntu-* or cross-compile)
x86_64-unknown-freebsd
aarch64-unknown-freebsd
x86_64-unknown-netbsd
aarch64-unknown-netbsd
x86_64-unknown-openbsd
aarch64-unknown-openbsd
x86_64-unknown-dragonfly
x86_64-unknown-illumos
x86_64-pc-solaris

# Bare-Metal, UEFI & eBPF (cross-compile + QEMU where supported)
x86_64-unknown-uefi
aarch64-unknown-uefi
i686-unknown-uefi
x86_64-unknown-none
aarch64-unknown-none
aarch64-unknown-none-softfloat
thumbv6m-none-eabi
thumbv7m-none-eabi
thumbv7em-none-eabi
thumbv7em-none-eabihf
thumbv8m.base-none-eabi
thumbv8m.main-none-eabi
thumbv8m.main-none-eabihf
riscv32i-unknown-none-elf
riscv32im-unknown-none-elf
riscv32imc-unknown-none-elf
riscv32imac-unknown-none-elf
riscv32imafc-unknown-none-elf
riscv64imac-unknown-none-elf
riscv64gc-unknown-none-elf
bpfel-unknown-none
bpfeb-unknown-none

# Linux x86_64 (ubuntu-latest / ubuntu-24.04 / ubuntu-22.04 / ubuntu-26.04)
x86_64-unknown-linux-gnu
x86_64-unknown-linux-musl
i686-unknown-linux-gnu
i686-unknown-linux-musl
i586-unknown-linux-gnu
i586-unknown-linux-musl

# Linux ARM64 (ubuntu-24.04-arm / ubuntu-22.04-arm / ubuntu-26.04-arm)
aarch64-unknown-linux-gnu
aarch64-unknown-linux-musl

# Windows x86_64 (windows-latest / windows-2025 / windows-2022)
x86_64-pc-windows-msvc
x86_64-pc-windows-gnu
x86_64-pc-windows-gnullvm
i686-pc-windows-msvc
i686-pc-windows-gnu
i686-pc-windows-gnullvm
x86_64-pc-cygwin

# Windows ARM64 (windows-11-arm / windows-11-vs2026-arm)
aarch64-pc-windows-msvc
aarch64-pc-windows-gnullvm
arm64ec-pc-windows-msvc

# macOS Apple Silicon / ARM64 (macos-latest / macos-15 / macos-26)
aarch64-apple-darwin
arm64e-apple-darwin

# macOS Intel / x86_64 (macos-15-intel / macos-26-intel)
x86_64-apple-darwin
x86_64h-apple-darwin

# NVIDIA GPU (GPU larger runners with Tesla T4)
nvptx64-nvidia-cuda
```

Correct any malformed identifier in that list and note the correction.

## 11. Document production standards

- Multi-page PDF, cover page using the attached official logo (a blue wind-gust mark supplied as an SVG file), table of contents, numbered sections, consistent headers and page numbers, glossary, and index.
- Professional and neutral tone. No filler, no hype, no superlatives, no marketing language, no roadmap.
- **No em dashes anywhere.** Restrained, professional palette and typography. No neon accents, no purple gradients, no decorative color noise.
- Required visual material: grammar productions, keyword and alias tables, type tables, operator precedence table, pragma table, memory layout diagrams, compilation pipeline diagram, module dependency diagram, error diagnostic examples, and code examples with expected output.
- Every code sample must conform to the final grammar and type rules. Cross-check every sample against the spec before rendering. No sample may use undefined syntax.
- Every design decision must trace back to a goal in Section 1. If a decision cannot be traced, remove it.

## 12. Independent review loop

The reviewer reviews adversarially against this checklist: goal conflicts and unmet goals, holes in the safety argument, grammar ambiguity, unimplementable or unverifiable claims, fabricated platform or runner availability, naming rule violations, forbidden content (taglines, marketing, roadmap, other language names, em dashes), samples that contradict the spec, and needless complexity. It returns numbered findings with severity, exact location, and a concrete required fix. Findings are classified blocking or non-blocking.

## 13. Definition of done

- [ ] Every Section 1 goal addressed, with conflicts resolved in writing
- [ ] Safety guarantee defined precisely, with the zero-overhead reconciliation shown
- [ ] Complete grammar, keyword table, alias table, type table, operator table, pragma table
- [ ] Inference rules fully specified, seed sample valid
- [ ] All three comment forms specified and unambiguous
- [ ] Comprehensive builtins and standard library with per-API documentation
- [ ] CLI with `compile` and default `compiled` output folder
- [ ] Minimal annotated TOML manifest, git-based dependency resolution
- [ ] Repository tree including installer app and scripts, and all benchmark categories
- [ ] Full target matrix with verified per-entry feasibility status
- [ ] Feasibility appendix marking every claim verified or assumed
- [ ] Logo on cover, no em dashes, restrained styling, no tagline, no marketing, no roadmap, no other language named
