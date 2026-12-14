# Introduction {#introduction}

## Scope {#scope}

This document specifies version 0.1 of Huros, a Cebuano word chosen as the name of a compiled, statically typed programming language. It defines the source text, the syntax, the type system, the semantics of execution, the memory safety guarantee and its boundary, the implementation strategy, the command line toolchain, the project manifest and dependency resolution, the builtins and standard library, the layout of the project repository, and the continuous integration strategy with its target matrix.

The specification is written so that an independent team can build a conforming compiler, standard library and toolchain from it. Where a property depends on a tool or platform outside the project, [Appendix B](#feasibility){.xref} records whether the property was verified or assumed and on what basis.

## Conformance {#conformance}

The following terms have fixed meanings in this document.

- **must** and **must not** state requirements on programs or on implementations. A program that violates a requirement on programs is rejected with a diagnostic unless the requirement says otherwise.
- **may** states a permission.
- A **[conforming compiler]{.ix}** accepts every program that satisfies this specification, rejects every program that violates a compile-time rule with a diagnostic that carries the code given in this document, and produces executables whose behaviour matches the semantics given here.
- A **[diagnostic]{.ix}** is a message with a code. A code of the form `H` followed by four digits marks an error, which makes the program, the manifest or the command fail; a code of the form `W` followed by four digits marks a warning, which never changes whether a program is accepted.
- A **[trap]{.ix}** is the defined termination of a program at a specific operation. Trap codes have the form `T` followed by four digits ([Section 6.13](#traps){.xref}).
- **Implementation-defined** behaviour is behaviour that a conforming implementation chooses and documents. For a program that meets the assumptions of [Section 5.2](#safety-boundary){.xref}, no operation has undefined behaviour (statement 8 of [Section 5.1](#safety-guarantee){.xref}); this specification does not define the behaviour of an operation whose stated obligation is not met.
- An **[assumption pragma]{.ix}** is `pragma assume`, `pragma stackcheck off`, or `pragma linkname`, `pragma linkage weak` or `pragma section` on a function, variable or constant defined in Huros ([Section 5.11](#unchecked){.xref}).
- A **[checked program]{.ix}** is a program in which no package contains an `unchecked` block, an `unchecked` function, an assumption pragma or a foreign declaration, apart from the standard library.

## Notation {#notation}

Grammar productions use the notation of [Appendix A](#grammar){.xref}: `=` defines a production, `|` separates alternatives, `[ x ]` means zero or one `x`, `{ x }` means zero or more, terminal symbols are in double quotes and `(* ... *)` encloses commentary.

Code samples are labelled. A **Huros program** declares `main` or an entry function and is complete. A **Huros module fragment** consists of declarations that would be part of a module. **Huros statements** are the body of a function; in the library reference they are the body of `main`, with the module under discussion imported. A sample labelled **rejected by the compiler** conforms to the grammar but violates a semantic rule; the diagnostic it produces follows it. **Output** shows exactly what a program writes to standard output, **Standard error** what it writes there, such as a trap report, and **Compiler diagnostic** the exact diagnostic text.

The build of this document parses every Huros sample and every library signature and example with the reference grammar validator that is part of the specification sources, checks that every signature appears on the page exactly as it was parsed, indentation included, and checks that every library name a sample uses is defined in [Chapter 9](#library){.xref}. Type, inference and safety rules are not checked by a tool, because no compiler exists yet; the samples were checked against them by review.

Each design decision cites the goals it serves in the form (G1) to (G6), defined in [Section 1.4](#goals){.xref}.

## Design goals {#goals}

Huros is designed against six goals, listed in priority order. When two goals conflict, the higher goal decides, the tradeoff is stated, and the design serves the lower goal as far as the physical constraints allow. [Section 1.5](#goal-conflicts){.xref} lists every conflict that shaped the language.

[G1]{.ix data-term="goal G1, hardware limit"} **The hardware is the only speed limit.** Huros has no garbage collector, no mandatory runtime, no interpreter layer, no implicit heap allocation and no hidden bookkeeping in the default path. Every abstraction compiles to what an expert would write by hand for the same task, and no capability of the hardware is withheld.

[G2]{.ix data-term="goal G2, memory safety"} **Memory safety is a property of every accepted program.** [Chapter 5](#safety){.xref} defines the guarantee as a set of statements about every execution and states its boundary.

[G3]{.ix data-term="goal G3, learnability"} **Learnability.** The keyword set is small, orthogonal and made of words. Blocks are delimited by indentation. A competent programmer reads unfamiliar Huros code correctly on the first pass.

[G4]{.ix data-term="goal G4, low-level control"} **Low-level control.** Memory layout, alignment, allocators, atomics, vector instructions, linkage, calling conventions, freestanding and bare-metal targets, and direct hardware access are available.

[G5]{.ix data-term="goal G5, originality"} **Originality where it matters.** Variables, functions, loops, static types and modules are conventional and are not presented as novel. The execution, safety and abstraction model is specific to Huros; each distinctive mechanism states the problem it solves and why the conventional mechanism was rejected ([Section 5.3](#model-overview){.xref}).

[G6]{.ix data-term="goal G6, expressiveness"} **Expressiveness.** Kernels, firmware, drivers, games, desktop applications, servers, distributed systems, GPU compute and data pipelines can be written in Huros.

## Resolution of goal conflicts {#goal-conflicts}

When two goals conflict, the higher goal in the list of [Section 1.4](#goals){.xref} decides, the decision states what the lower goal gives up, and the design serves the lower goal as far as the constraints allow. Two kinds of run-time work resemble conflicts between G1 and G2 but are not conflicts, and are explained before the table.

**Checks that belong to an operation.** An index, an addition of fixed-width integers, a division, a shift, an allocation in the result region and, on targets without memory protection, a function's stack frame each have a condition in their definition: `values[i]` is the element at position i, which must exist, and `a + b` is the sum, which must fit in the type. Where the compiler cannot prove the condition, it emits one comparison and a branch to a trap, which is the code an expert writes for the same operation when the condition is not known in advance; it maintains no data and is not hidden bookkeeping. Where the flow facts prove the condition, no code is emitted ([Section 5.10](#reconciliation){.xref}). `huros check --report checks` lists every check that remains, and `pragma checks forbid` turns any check that would remain into a compile-time error, so a programmer can always see, and require, that a scope contains none.

**Overflow stops the program.** Because an addition cannot silently wrap, `index + 1` is exactly one more than `index`, and that is what lets the flow facts prove the next access in range. Trapping overflow therefore serves G1, by removing index checks, as well as G2. `wrapping`, `saturating` and `checked` request the other behaviours with no trap check, at the costs that [Section 9.2](#builtins){.xref} states: nothing for `wrapping`, a comparison or conditional move per operation for `saturating`, and a branch per operation for `checked` ([Section 4.19](#arithmetic){.xref}).

The table lists the genuine conflicts that shaped the language. In every row the higher goal wins; the last column states how the lower goal is still served.

| Conflict | Goals | Decision | How the lower goal is served |
|---|---|---|---|
| A check that the programmer knows to be redundant but the compiler cannot prove | G1 against G2 | G1 wins: every check can be removed without leaving the language. The code is restated so that the facts prove the condition, an arithmetic form states the intended overflow behaviour, or `uncheckedelement` and pointer operations are used in an `unchecked` block; `pragma stackcheck off` removes a stack check. | The guarantee still covers all other code. Each unchecked block states its reason and is listed by the audit report, which a dependency's users can pin by hash ([Section 5.11](#unchecked){.xref}). |
| Dynamically sized results such as formatted text | G1 against G3 and G6 | No implicit heap allocation; values of run-time size returned from functions live in the caller's result region ([Section 5.7](#result-regions){.xref}). | The seed program and ordinary string code need no allocator; storage is a pointer increment on a per-thread stack and is released when its owner block ends. |
| Allocation in containers | G1 against G3 | Every growable container is constructed with an explicit allocator value. | The allocator appears once, at construction; growth calls need no further ceremony, and an allocator whose exhaustion traps makes growth infallible to the caller ([Section 6.11](#allocators){.xref}). |
| Raw hardware access and foreign code | G2 against G4 | G2 wins: operations the type system cannot verify are allowed only in `unchecked` blocks that state a reason, which the audit report lists ([Section 5.11](#unchecked){.xref}). | Every hardware and foreign capability stays available inside those blocks at no run-time cost, and checked wrappers built on them, such as device registers and allocators, give checked code the same access. |
| Exclusive access rules | G2 against G3 | Loans of places are checked statically. | No lifetime parameters exist; access is stated with three words (`read`, `edit`, `take`) and dependencies are stated by naming parameters ([Section 5.5](#loans){.xref}). |
| Assignment through a loan | G3 against G6 | G3 wins: a name of loan type always stands for its referent, so assigning to it writes the referent and never rebinds the loan, even when the name is a `constant`, and code that receives `edit T` reads and writes like code that owns a T. A view, `string`, `dynamic` or function value is a value of its own, which assignment to a `variable` replaces ([Section 3.3.1](#assignment){.xref}). | G6 loses only the rebinding of a loan, which a new binding provides. A reader tells the two kinds apart from the declaration alone: a loan is declared with `edit` or `read`, in its parameter or in the `edit place` or `read place` that initializes it, and assigning to a `read` loan is an error (`H0409`). |
| Error propagation | G1 against G3 | No exceptions and no unwinding; errors are ordinary return values. | `try`, `must` and `else` make propagation a single word ([Section 6.3](#errors){.xref}). |
| Asynchronous functions | G1 against G6 | No coroutines, since they need either a hidden runtime or a second kind of function. | Event-driven servers use `io.poller` with explicit state; parallel work uses threads with checked loans ([Section 6.8](#concurrency){.xref}). |
| Data shared between threads | G2 against G3 and G6 | Thread safety is a static property of types; mutable data shared between threads goes through atomics, locks or unchecked code. | The properties are derived without annotations, structured parallelism lets tasks hold loans of the caller's locals, and the check has no run-time cost ([Section 6.8](#concurrency){.xref}). |
| Module-level variables | G2 against G6 | Checked code only reads module-level variables, and only those of shareable types; every other use is unchecked. | Atomics and locks give checked shared state, and per-thread state is passed as parameters ([Section 3.2.6](#binding-declarations){.xref}). |
| Cyclic and shared data structures | G2 against G6 | Ownership is a tree; cycles use pool handles and shared ownership is an explicit library type. | `collections.pool` handles are indices with a generation number that makes a stale handle find nothing, and `memory.shared` provides reference counting where the program asks for it ([Section 6.11](#allocators){.xref}). |
| Characters of identifiers | G3 against G6 | Identifiers use ASCII letters, digits and underscores only, so two names that look the same are the same name, and no normalisation is needed. | Any other script can be used in strings, comments and documentation ([Section 2.5](#identifiers){.xref}). |
| Result regions on threads the program did not create | G1 against G6 | G1 wins: the runtime never creates a region that the program did not ask for, so a thread that foreign code created has none, and an allocation of one byte or more on it traps with `T0005` ([Section 5.7](#result-regions){.xref}). | G6 is served by `pragma region`: a callback that needs fresh values states how many bytes it needs and gets them in its own stack frame for the duration of each call, at a cost of two loads and four stores per call, and one more call on Apple targets to find the thread's region state, never of a system allocation or of work when the thread ends. The same pragma lets interrupt and signal handlers create fresh values without touching the region of the code they interrupt. |
| Names and text from the system that are not valid UTF-8 | G2 against G3 and G6 | G2 wins: every `string` holds valid UTF-8, so where file names, arguments and environment values appear as strings, bytes that are not valid UTF-8 are replaced with U+FFFD. | Checked byte forms keep every byte: `filesystem.openraw` and the `rawname` of a directory entry ([Section 9.24](#library-filesystem){.xref}), and `process.rawarguments` and `process.rawenvironment` ([Section 9.26](#library-process){.xref}). |
| Indentation and line structure | G3 against G6 | Blocks use exactly four spaces and there is no single-line block form. | Expressions continue across lines inside brackets or after an operator ([Section 2.2](#lines){.xref}). |

## Decision traceability {#decision-trace}

Every design decision in this specification serves at least one goal. The table lists the decisions that shape the language and its tools, the goals each one serves, and where it is specified. A decision that served no goal was removed.

| Decision | Goals | Section |
|---|---|---|
| Blocks delimited by exactly four spaces of indentation; tabs rejected in indentation | G3 | [2.2](#lines){.xref} |
| Words for all syntax except operators, brackets and separators | G3 | [2.10](#operator-tokens){.xref} |
| ASCII identifiers, case-sensitive, reserved words by exact spelling | G3 | [2.5](#identifiers){.xref} |
| One keyword, `comment`, for all three comment forms; a trailing comment must have text | G3 | [2.3](#comments){.xref} |
| Documentation with fixed fields whose examples are compiled and run | G3, G2 | [2.4](#documentation){.xref} |
| A fixed list of pragmas, none of which weakens the guarantee except the assumption pragmas, which the audit report lists as unchecked assertions | G4, G2 | [3.7](#pragmas){.xref} |
| No mixing of arithmetic and bitwise operators or of `and` and `or`, and no chained comparisons, without parentheses | G3 | [3.5](#precedence){.xref} |
| Result type before the function name, inferred only for functions that are not exported | G3, G6 | [4.17](#inference){.xref} |
| Exact-width integers of every width from 1 to 128 bits | G4 | [4.2](#primitive-types){.xref} |
| `integer` and `unsignedinteger` as wide as an address | G1 | [4.3](#convenience-types){.xref} |
| No implicit numeric conversions; conversions named by what they do to values that do not fit | G2, G3 | [4.18](#conversions){.xref} |
| Overflow stops the program unless proved impossible; `wrapping`, `saturating` and `checked` request other behaviour | G2, G1 | [4.19](#arithmetic){.xref} |
| A fully specified default layout, plus `system`, `packed`, `bits` and `overlay` layouts | G4, G1 | [4.20](#layout){.xref} |
| Guaranteed address-sized optionals for pointer-like types | G4, G1 | [4.20](#layout){.xref} |
| Access modes `read`, `edit` and `take`, with `edit` and `move` written at call sites | G2, G3, G5 | [5.5](#loans){.xref} |
| Anchors and the `from` clause instead of lifetime parameters; one anchor per structure value | G2, G3, G5 | [5.6](#anchors){.xref} |
| Result regions for values of run-time size returned from functions | G1, G6, G5 | [5.7](#result-regions){.xref} |
| Flow facts with fixed rules, the residual check report and `pragma checks forbid` | G1, G2, G5 | [5.10](#reconciliation){.xref} |
| Static placement of destruction after conditional moves | G1 | [5.4](#ownership){.xref} |
| `unchecked` blocks with stated reasons, the audit report and per-dependency policy | G2, G4 | [5.11](#unchecked){.xref} |
| Errors as values with `try`, `must` and `else`; no unwinding | G1, G3 | [6.3](#errors){.xref} |
| Traps end the program at the failing operation | G2, G1 | [6.13](#traps){.xref} |
| Closures checked by the ordinary loan rules and never allocated implicitly | G2, G1, G3 | [6.5](#closures){.xref} |
| Generics specialised per use and checked once against their bounds, with coherent structural conformance | G1, G3, G6 | [6.6](#generic-semantics){.xref} |
| Overloading only on the first parameter's type, and constructors named `create` | G3 | [6.6](#generic-semantics){.xref} |
| Deterministic compile-time evaluation and configuration conditions | G4, G6 | [6.7](#compile-time){.xref} |
| Derived `sendable` and `shareable` properties, and structured parallelism as library functions | G2, G6 | [6.8](#concurrency){.xref} |
| No coroutines; event-driven code through `io.poller` | G1, G6 | [6.8](#concurrency){.xref} |
| No module initializers; every module-level value is computed at compile time | G1, G3 | [6.9](#modules){.xref} |
| Foreign declarations with the system calling convention and foreign-compatible types only | G4, G2 | [6.10](#ffi){.xref} |
| Every allocation through an allocator value whose type decides what exhaustion does | G1, G4 | [6.11](#allocators){.xref} |
| Freestanding entry points, trap handlers, device registers, inline assembly and checked feature tests | G4, G2, G6 | [6.12](#hardware){.xref} |
| LLVM as the code generator, pinned per release | G1, G4, G6 | [7.5](#backend){.xref} |
| Interface files, so importers recompile only when an interface changes | G3, G6 | [7.10](#interface-files){.xref} |
| Reproducible builds and a two-stage bootstrap comparison | G2, G4 | [7.12](#reproducible-builds){.xref} |
| One executable with a small command set, `compile` and the default `compiled` folder | G3 | [8.1](#commands){.xref} |
| Dependencies from any git repository, highest-of-minimums selection, content hashes, and no code run at fetch or build time | G6, G2 | [8.10](#dependencies){.xref} |
| Library layers: core, freestanding and hosted | G4, G6 | [9.1](#library-layers){.xref} |
| Library functions that build text or arrays without an allocator argument return them in the result region; the heap is used only through an allocator argument | G1 | [9.5](#library-conventions){.xref} |
| Containers take their allocator type as a parameter that defaults to the heap | G1, G3 | [6.11](#allocators){.xref} |
| Diagnostics that show the conflicting spans with a reason and a suggested fix | G3 | [8.12](#diagnostic-catalogue){.xref} |

## A first program {#first-program}

The following program is the seed sample that fixes the declaration order of Huros. A function declaration names its result type before its name, and a missing result type is inferred.

```huros
function string x(string name) comment expected to return a string
    return "Hello {name}"

function main() comment infered
    print(x("huros"))
```

```output
Hello huros
```

`x` takes a `string` in the default `read` mode and returns a new string built by interpolation. The new string is stored in the caller's result region, so no heap allocation takes place ([Section 5.7](#result-regions){.xref}). `main` declares no result type; it returns nothing, so its result type is inferred as `nothing`.

A second program shows a view parameter and a loop.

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

```output
total 16
```

The array `numbers` is passed as a view without copying. The loop variable is a read loan of each element of the view. If the addition overflowed, the program would stop with trap `T0002` at that addition instead of producing a wrapped value.
