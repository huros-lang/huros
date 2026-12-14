# Implementation strategy {#implementation}

This chapter describes how the reference compiler is built with tools that exist today. A conforming implementation may be built differently; the behaviour required by the other chapters is what defines conformance. Each claim about an external tool is recorded in [Appendix B](#feasibility){.xref}.

## Architecture {#architecture}

The compiler is one executable, `huros`, that contains the driver, the frontend, the flow checker, the backend built on LLVM, the formatter, the documentation generator and the language server. They share the lexer, parser and checker, so the editor sees exactly the diagnostics the compiler produces. (G3)

<!-- generate: pipeline-diagram -->

Modules are compiled in parallel. Each module's frontend work depends only on the interface files of the modules it imports ([Section 7.10](#interface-files){.xref}), so the work is ordered by the import graph and modules of one package that import each other in a cycle are checked together.

## Frontend {#frontend}

**Lexer and layout.** A hand-written lexer produces tokens and applies the layout rules of [Section 2.2](#lines){.xref}, emitting explicit `INDENT`, `DEDENT` and `NEWLINE` tokens. It also records comments and blank lines so that the formatter and the language server can reproduce the source exactly. The lexer works line by line, so an edit in an editor re-lexes only the changed lines and the following lines until the indentation state matches again.

**Parser.** A recursive-descent parser implements the grammar of [Appendix A](#grammar){.xref}. The grammar is designed so that each decision needs at most two tokens of lookahead after a type has been read, and the disambiguation rules are stated next to the productions that need them. Error recovery works at the granularity of logical lines: after an error the parser skips to the next line with the same or smaller indentation, so one mistake produces one diagnostic.

**Resolver.** The resolver evaluates configuration conditions, applies `pragma when`, resolves imports through the package graph, and binds every name to a declaration. It reports `H02xx` diagnostics.

**Type checker.** The checker performs bidirectional type inference within each function ([Section 4.17](#inference){.xref}), checks generic declarations against their bounds, resolves conformance ([Section 6.6](#generic-semantics){.xref}), validates interpolation and format specifications, and evaluates compile-time expressions with an interpreter over the checked representation. Its output is the **checked tree**.

## Intermediate representations {#intermediate-representations}

| Representation | Produced by | Contents | Used by |
|---|---|---|---|
| Syntax tree | parser | every token, comment and blank line, with positions | formatter, language server, documentation generator |
| Checked tree | type checker | resolved names, types of every expression, implicit coercions made explicit | flow IR builder, compile-time evaluator, interface files |
| Flow IR | flow IR builder | a control-flow graph per function whose statements read, write, move and lend places; explicit destruction points; region marks and releases; check sites | flow checks, specializer, LLVM IR emitter |
| LLVM IR | LLVM IR emitter | target-specific code with debug information | LLVM |

The flow IR is where [Chapter 5](#safety){.xref} is enforced. Each statement operates on places written as a starting local followed by projections; the roots of a place that goes through a loan or an editview are computed from anchor sets as [Section 5.5](#loans){.xref} defines. Calls carry the mode of each argument. Every point where a value may be destroyed, every region mark and release, and every residual check is an explicit statement, so the LLVM IR emitter makes no safety decisions of its own.

## Flow analyses {#flow-analyses}

The flow checker runs the following analyses on each function's flow IR. The first four are data-flow analyses over finite lattices, so each terminates in time polynomial in the size of the function. The fifth works over an infinite set of bounds and terminates because of the widening of [Section 5.10.1](#flow-facts){.xref}; its cost is polynomial in the size of the function for a fixed depth of loop nesting.

1. **Definite initialization and move state.** A forward analysis computes, for every place, whether it is full, empty or partially empty on all paths. It reports `H0401`, `H0501` and `H0502`, and decides the static destruction points of [Section 5.4](#ownership){.xref}. The same pass computes which points are reachable under the rules of [Section 3.3.5](#exits){.xref} and reports `H0328` when the end of a body that may not be reached is reachable.
2. **Loan liveness.** A backward analysis computes the locals that may be used later at each point; a forward analysis propagates which loans each local depends on through its anchor set. Together they give the set of live loans at each point, against which rules R1 to R10 are checked.
3. **Anchors across calls.** Each call is summarised by its callee's signature: modes, `from` clause, and whether the result is fresh. No callee body is examined, so the analysis is modular.
4. **Region placement.** For each allocation in the result region, the analysis finds its owner ([Section 5.7](#result-regions){.xref}). It inserts a mark at the entry and a release at each exit of every block and statement that allocates, after the exit's deferred statements and destruction points, except along paths that return a fresh value and in blocks and statements that contain an allocation owned by an enclosing block, which release nothing.
5. **Flow facts.** A forward analysis over difference-bound matrices computes the facts of [Section 5.10](#reconciliation){.xref}. The transfer functions are the rules given there, the join is the element-wise maximum of bounds, which keeps closed sets closed, adding a fact uses the incremental shortest-path update, and loop heads are widened in the order that section defines. Accesses and operations proved safe lose their check sites; the remaining check sites are what `huros check --report checks` prints and what `pragma checks forbid` rejects.

**Effect summaries.** A few rules concern everything that a function can reach, not only its signature: handler code ([Section 6.12](#hardware){.xref}), kernel code (`H0809`), BPF programs (`H0812`), trap handlers (`H0811`) and emulated atomic widths in code that a handler of an exception that cannot be masked reaches (`H0207`). For them the compiler computes an **[effect summary]{.ix}** of every function, which records whether a call of it can:

- allocate in the result region, or call through a function value or a `dynamic` value, without first entering a function with `pragma region`, which is what handler code may not do;
- call through a function value or a `dynamic` value at all;
- reach a cycle of calls;
- reach `hardware.enableinterrupts` or `hardware.restoreinterrupts`;

and which atomic widths it can use, where a call through a value counts as using every width. A function's summary combines what its own body does with the summaries of the functions it calls directly. Within a package, the compiler computes summaries over the package's call graph, taking each cycle of calls together, after specializing the generic functions it uses, so that calls of function-typed parameters are direct. The summaries of other packages' functions come from their interface files ([Section 7.10](#interface-files){.xref}), so no callee body from another package is examined and the analysis stays modular.

**Stack bounds.** Whether a trap handler fits its trap stack, and a BPF program its 512 bytes, is known only after code generation. On freestanding and BPF targets the compiler therefore produces the final code itself: it performs any link-time optimization in its own process, as it does on Apple targets ([Section 7.8](#lto){.xref}), and passes ordinary object files to LLD, so it sees the calls each function makes and the frame size that LLVM gives it, which LLVM reports in a stack size section on ELF targets and as an analysis remark on every target. It adds the frame sizes along those calls, which for these functions form no cycle and contain no call through a value, together with the stack use that the support package records for each runtime builtin the code calls, and reports `H0811` and `H0812` then. `huros check` stops before code generation and so does not report these two limits. A BPF program is compiled as one unit, with every function it calls marked for inlining whatever the profile, so each can be inlined into it, whichever package defines it.

## Backend {#backend}

The backend uses **LLVM 23**, whose first release, 23.1.0, was published on 25 August 2026. The compiler links LLVM as a library through the interface LLVM provides for bindings from other languages, which LLVM's developer policy keeps stable where it can but does not guarantee. The compiler pins one LLVM release per Huros release, so code generation does not change with the host's LLVM installation, and any change to the interface is absorbed when the pin moves. LLVM provides code generation for every architecture in the target matrix: x86, AArch64 (including arm64e, arm64_32 and Arm64EC), ARM and Thumb, RISC-V, PowerPC, SystemZ, LoongArch, MIPS, SPARC, BPF, NVPTX and WebAssembly ([Chapter 11](#ci){.xref}).

The emitter is responsible for the parts of the target ABI that LLVM IR does not express:

- **Calling conventions.** For `system` and the named conventions, the emitter classifies aggregate arguments and results according to each target's ABI document (for example, how a 24-byte structure is passed on x86-64 System V and on Windows x64) and emits the corresponding LLVM argument attributes. The `huros` convention passes small values in registers and is free to change between compiler releases.
- **Residual checks.** Each check site becomes a comparison and a branch to a cold block that calls the runtime's trap entry with the trap code and a pointer to static location data. Overflow checks use LLVM's overflow intrinsics, so on most targets the check is a branch on the flag that the arithmetic instruction already set.
- **Aliasing information.** An edit loan parameter is exclusive for the duration of the call, and so is an editview parameter, which the caller moves or re-lends ([Section 5.5](#loans){.xref}); both are marked `noalias`. A read loan parameter of a type without interior mutability cannot be modified during the call, so it is marked `noalias` and `readonly`. This information is derived from the rules of [Chapter 5](#safety){.xref} and is the reason exclusive access is cheaper than unrestricted aliasing, not more expensive. (G1)
- **Symbol names.** A definition without `pragma linkname` gets a symbol name that begins with `_H` and encodes the identity of its package ([Section 8.11](#dependencies){.xref}), its module path, its name and, for a specialization of a generic function or type, its type arguments. No system or foreign library symbol is named that way, so an ordinary definition can never take the place of one at link time, and two Huros definitions never share a name by accident. Identical specializations made in different modules get the same name and are emitted as link-once definitions, which the linker merges into one. Only `pragma linkname` gives a definition another name, which is why it is an audited assumption pragma ([Section 5.11](#unchecked){.xref}).
- **Result regions.** The top and the limit are thread-local variables, or fields of the per-core block on freestanding targets ([Section 6.12](#hardware){.xref}), read and written with ordinary loads and stores, on Apple targets after one call per function that finds their address ([Section 5.7](#result-regions){.xref}), which the optimizer may combine and move like those of any memory that one thread uses; no handler allocates in the region of the code it interrupts, so no fence or volatile access is needed ([Section 5.7](#result-regions){.xref}). A function with `pragma region` gets a block of its stack frame, and its entry and each exit save, set and restore the top and the limit.
- **Atomics, volatile access and inline assembly** map one to one to LLVM atomic instructions with the orderings of [Section 6.8](#concurrency){.xref}, volatile loads and stores, and LLVM inline assembly with constraint strings.

## Optimization {#optimization}

Each build profile selects an LLVM optimization pipeline. The default profiles are:

| Profile | LLVM pipeline | Debug information | Link-time optimization | Use |
|---|---|---|---|---|
| `debug` | no optimization, fast instruction selection | full | off | development |
| `release` | the default speed pipeline at level 3 | line tables | thin | distribution |
| `small` | the size pipeline | line tables | full | firmware and WebAssembly |

The semantics of a program never depend on the profile: residual checks, overflow traps and evaluation order are identical in all profiles, and `pragma checks forbid` accepts or rejects the same programs. Only `debugassert` is profile-dependent, by definition ([Section 9.2](#builtins){.xref}).

## Debug information {#debug-info}

The emitter produces DWARF version 5 for ELF and Mach-O targets, with separate debug files on Apple targets, and CodeView with PDB files for Windows targets in the `msvc` and `gnullvm` environments. The Windows targets in the `gnu` environment and `x86_64-pc-cygwin` carry DWARF version 5 in sections of their executable files, which the GNU debugger reads. WebAssembly targets carry DWARF in custom sections. The information describes source locations, inlined frames, local variables (including loan and view variables as pointers to their referents) and the layout of every type, so standard debuggers can step through Huros code and inspect values. Trap reports use the same information to print backtraces.

## Link-time optimization {#lto}

With thin or full link-time optimization, object files contain LLVM bitcode, and LLD optimizes across modules and packages at link time. Because link-time optimization requires the linker and the compiler to agree on the LLVM version, Huros does not rely on linker plug-ins for Apple targets, whose system linker embeds its own LLVM: on those targets the compiler merges and optimizes the bitcode of the whole program itself and passes ordinary object files to the linker. It does the same on freestanding and BPF targets, where it needs the final code to bound the stack ([Section 7.4](#flow-analyses){.xref}).

## Cross-compilation {#cross-compilation}

Every `huros` executable contains code generators for every supported target, so cross-compilation needs no other compiler. Linking a target needs that target's start-up objects and the libraries of its system, which the toolchain obtains as a **target support package**: a content-hashed archive per target, fetched once and verified like a dependency ([Section 8.9](#dependencies){.xref}).

| Target family | Linker | System libraries |
|---|---|---|
| Linux and Android | LLD | for `gnu`, link-time stubs generated from the published symbol version lists of the GNU system library; for `musl`, the static library built from source; for Android, the NDK, with API level 29 as the minimum, the first with native thread-local storage |
| Windows | LLD | import libraries generated from the export lists of the system libraries; the `gnu` and `gnullvm` environments use MinGW-w64 libraries |
| Cygwin | the linker of the Cygwin toolchain | the Cygwin libraries |
| Apple platforms | the linker of the installed Xcode | the Xcode SDK; Apple's licence allows these SDKs only on Apple hardware, so Apple targets are linked on macOS hosts |
| BSDs | LLD | libraries taken from the system's release images |
| illumos and Solaris | LLD where it supports these systems, otherwise the system's own linker inside the virtual machine that runs the tests ([Section 11.6](#ci-status){.xref}) | libraries taken from the system's release images, or the system's own inside the virtual machine |
| WebAssembly | LLD | the WASI system library for WASI targets; the Emscripten SDK for the Emscripten target; nothing for `unknown` and `none` |
| Freestanding and UEFI | LLD | none; the target support package provides start-up code and a linker script for the target's reference board, which a program can replace ([Section 6.12](#hardware){.xref}) |

Huros code needs no foreign header files, because foreign declarations are written in Huros ([Section 6.10](#ffi){.xref}).

## Interface files and separate compilation {#interface-files}

Compiling a module writes an **interface file** next to its object file. It contains:

- every exported declaration with its full signature, which by the rules of [Section 4.17](#inference){.xref} never depends on inference from a function body;
- the checked representation of exported generic declarations and of functions marked for cross-module inlining, so importers can specialise and inline them;
- the values of exported compile-time constants and the layout of exported types;
- the conformance table of the module's types and interfaces;
- the effect summary of every function that an importer can call, directly or through the generic and inline bodies above ([Section 7.4](#flow-analyses){.xref});
- a content hash of everything above.

Everything except the effect summaries is written once the module is type-checked, so that importers can start, and the summaries are added after specialization; the hash covers both. An importing module is recompiled only when the hash of an interface it uses changes, so editing the body of a non-generic function recompiles that module alone, unless the edit changes the function's effect summary, which also recompiles the modules that import it. Interface files are an implementation artefact; their binary format is versioned with the compiler and is not part of the language.

## Runtime support library {#runtime-support}

A program links a small runtime support library, of which only the parts the program uses are included. It is not a runtime in the sense of goal G1: it contains no garbage collector, no scheduler, no reflection data and no threads, and apart from the start-up glue of hosted executables, which calls `main`, it runs no code of its own. Every other routine in it is called by code the compiler generated for an operation the program wrote, at a cost stated where the operation is specified, and a freestanding program can avoid every part except the builtins its operations need. Its parts are:

- **start-up glue** for hosted executables: it records where the system passed the command-line arguments and environment, without copying them, since the `process` module converts them at each call into the result region ([Section 9.26](#library-process){.xref}), reserves the main thread's result region if the program uses one, sets up the buffers of the standard streams, calls `main` and turns its return into exit status 0 and its failure into exit status 1;
- **the trap path** described in [Section 6.13](#traps){.xref};
- **compiler builtins**: routines for operations the hardware lacks, such as 128-bit division, `float128` arithmetic and floating-point emulation on processors without a floating-point unit;
- **stack probes** for hosted targets with memory protection, and the stack limit check for freestanding and WebAssembly targets.

A freestanding program links only the builtins it uses and a trap path that calls its trap handler.

## Reproducible builds {#reproducible-builds}

Given the same sources, lockfile, toolchain version, target and profile, `huros compile` produces bit-identical outputs on any host. Apple targets are linked with the system linker and SDK of the installed Xcode ([Section 7.9](#cross-compilation){.xref}), so for them the Xcode version is a further input: their outputs are bit-identical for the same Xcode version, which the build records in its reports. In the same way, the version of the Cygwin toolchain's linker is a further input for the Cygwin target, and the version of the system linker for an illumos or Solaris target that LLD does not support, and the build records both. The compiler:

- writes no timestamps, host names or user names into outputs, and uses the `SOURCE_DATE_EPOCH` environment variable where a format requires a date;
- records source paths in debug information relative to the package root under a fixed prefix;
- orders symbols, sections and archive members deterministically, independent of the number of parallel jobs;
- uses hash functions with fixed seeds for all internal tables whose iteration order can reach the output;
- pins the LLVM release and the target support packages by content hash.

The CI pipeline compiles the compiler twice on different runners and compares the results byte for byte ([Chapter 11](#ci){.xref}).

## Bootstrap {#bootstrap}

The reference compiler is written in Huros. Building it from nothing uses a **stage 0** compiler implemented outside Huros, which accepts the complete language but performs no optimization and implements only the targets of the build machines. Its sole purpose is to compile stage 1.

1. Stage 0 compiles the compiler sources into **stage 1**.
2. Stage 1 compiles the same sources into **stage 2**.
3. Stage 2 compiles them into **stage 3**.
4. Stage 2 and stage 3 must be bit-identical. A difference means the compiler's output depends on how it was compiled, which is a defect.

Released compilers are stage 2 executables. Each later release can be built from the previous release instead of from stage 0; stage 0 remains in the repository so that the chain can always be restarted from sources. The implementation language of stage 0 is not part of this specification.
