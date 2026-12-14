# Huros specification v0.1: independent review log

This log records the independent review loop of the specification. It is not part of the specification.

## Procedure

- Each cycle gives a reviewer with fresh context exactly two files: the PDF under review and the requirements list. The reviewer sees no authoring notes, sources or earlier review results.
- The reviewer reviews adversarially against the checklist of the requirements (goal conflicts, safety holes, grammar ambiguity, unverifiable claims, fabricated runner or platform availability, naming rules, forbidden content, samples that contradict the specification, needless complexity) and returns numbered findings, each with a severity of blocking or non-blocking, a location and a required fix.
- The author fixes every blocking finding, rebuilds the PDF and submits it to a new reviewer. The author never approves its own work. The loop ends when a reviewer signs off with zero blocking findings, or after six cycles. After cycle 6 the user lifted the six-cycle limit, so the loop continues until a sign-off.
- Every rebuild runs the same checks: every Huros sample is parsed by the reference grammar validator, every library name a sample uses must exist in the library reference, every library signature must parse, and the rendered text is checked for dash characters, names of other programming languages, marketing vocabulary, statements of future plans and unfinished markers.

## Changes made by the author before the first completed review

These were found by the author's own checks while the first review was being set up. They are listed for completeness; they are not review findings and were not approved by the author.

| Change | Reason |
|---|---|
| A function with a `from` clause can no longer return a value stored in the result region. | The caller would have treated region storage as living as long as an argument, which could leave a dangling view after the region was released. |
| Values stored through a read loan into a type with interior mutability now add their anchors to that value, and shared owners and channel endpoints require unanchored contents. | Without this, a value stored into a cell, channel or shared owner could outlive the storage it referred to. |
| Constructors that keep the allocator or value they are given declare a `from` clause, and `from` on a `take` parameter is defined. | Without it, the rules would have rejected the library's own constructors, or accepted them without tracking the anchor. |
| JSON reader events became pure views of the input, with a separate `unescape` function. | The previous design returned region storage from a function with a `from` clause. |
| The complexity of keeping flow facts closed was corrected to quadratic per join. | The earlier text overstated it as cubic. |

## Cycle 1

The first attempt of this cycle stopped before the reviewer produced any findings, because of a usage limit in the environment that ran the review. The cycle was restarted on the current PDF in a clean folder.

**Verdict:** no sign-off, with 19 blocking and 14 non-blocking findings. The reviewer's full report is summarized below; locations are section numbers of the reviewed PDF.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 1.5, 5.10 | Rows labelled G1 against G2 were resolved for G2, against the table's own rule; the data race row was mislabelled. | 1.5 now explains why checks that belong to an operation, and trapping overflow, are not G1 conflicts, and lists only genuine conflicts, each won by the higher goal. The data race row became G2 against G3 and G6, and a module-level variable row was added. 5.10 states the same argument. |
| 2 | Blocking | 5.5, 5.6, 5.8, 7.3 | Stores through a loan were recorded on the loan's local; read-argument loans could be stored in edit parameters; edit parameters were not live at exit, which allowed a race with a started task. | Places now have roots that follow loans to the places they came from (5.5). Arguments of view-like types are passed by value and others by loan; R8 forbids storing a loan of a local or of a parameter in a place rooted in a parameter or captured variable; edit parameters, parameters with interior mutability and editing captures are used at every exit, and destroying a value with a cleanup function is a use. Calls of editing closures pass their captures in edit mode. Four rejected programs with diagnostics were added to 5.12. |
| 3 | Blocking | 5.7, R10, 7.4 | A block released region storage owned by an enclosing block; fresh values could be stored in captured variables. | Region values have an owner; a block or statement that allocates for an enclosing owner releases nothing, and fresh values cannot reach places rooted in parameters or captured variables (H0408). 7.4 matches. |
| 4 | Blocking | 3.2.6, 3.7, 5.11, 6.8, 6.12 | Three different rules for module-level variables; a freed box could be read in single-threaded checked code; the claim that no pragma changes a checked program's meaning was false. | One rule everywhere: checked code only reads, and only shareable types; any other use is unchecked, including thread-local variables and interrupt handlers. Module-level constants may not have interior mutability (H0314). 3.7 now sorts the pragmas into three groups. |
| 5 | Blocking | 5.10.1 | Facts survived an edit loan; the for-loop fact used the bound's current value. | Edit loans, editing captures, moves and other assignments remove every fact about the local; loop facts are added only for bounds that the body does not change. |
| 6 | Blocking | 5.10.1, 7.4, B.1 | The fact analysis had no widening, so termination and the claim of identical results were unsupported. | A deterministic widening at loop heads with a defined iteration order; termination argued and marked verified, the practical speed marked assumed. |
| 7 | Blocking | 9.27, 9.28, 6.8 | Thread results could point into a dead thread's region; condition.wait lost the guard's anchor; GPU resources lacked anchors. | spawn, wait, detach and handle require sendable and unanchored results; condition.wait has from held; allocatebuffer and loadmodule have from card; generic results carry the anchors of the arguments that mention their type parameters; 5.6 states that library signatures are checked by the same rules. |
| 8 | Blocking | 6.8, 9.20 | globalindex used one dimension; launch had no aliasing obligation. | globalindex is the linear index over all three dimensions; launch requires that output memory overlaps no other argument. |
| 9 | Blocking | 5.11, 9.10 | Checked reinterpretation ignored padding; examples used float64 literals with 32-bit targets. | A derived property plain; reinterpret requires two plain types and uncheckedreinterpret covers the rest; examples pass float32 explicitly. |
| 10 | Blocking | 4.17, 2.9.1 | Inference rules did not cover operands, indices, ranges and patterns. | Rules for operands, shift amounts, indices, ranges, patterns, array literal elements and generic arguments; 2.9.1 refers to them. |
| 11 | Blocking | 4.17, 4.5 | Exported functions without a result type were errors, contradicting the samples. | In exported functions, interface members and foreign functions an omitted result type means nothing and is never inferred. |
| 12 | Blocking | 5.12, 9.7, 1.3, B.1 | Samples discarded a result, passed an integer array as bytes, and the validation claims overstated what was checked. | Samples corrected; 1.3 and B.1 state that grammar and library names are checked by the build and type rules by review. |
| 13 | Blocking | 4.8 | Array construction by a type call with a fill value was undefined. | Defined in 4.8 and in the operations table. |
| 14 | Blocking | all code boxes | Long lines were soft-wrapped to the left margin, changing their meaning. | Code renders without wrapping; the build rejects any code line wider than its box; long library signatures are broken at legal continuation points and the printed form is validated again; long sample and grammar lines were broken by hand. |
| 15 | Blocking | 8.8 | Inline tables wrapped across lines, which TOML forbids; the audit field was missing. | Long dependencies use their own tables, an audit line was added, and the lockfile sample is validated as TOML too. |
| 16 | Blocking | 8.1 to 8.11 | Several commands had no flag table or example invocation. | Every command has a flag table, or a statement that it has none, and example invocations. |
| 17 | Blocking | Table 4, 6.8, 9.4, 9.10, 9.28, 5.12.3 | Missing APIs: readwritelock, semaphore, formatter, uninitialized, allocator functions, the arena's conformance; a nonexistent channel type and clone function were named. | All documented with the required fields; readwritelock requires sendable and shareable contents; loan types of loans collapse so read memory.arena satisfies the allocator interface; sender and receiver replace the channel name; text clone added. |
| 18 | Blocking | 11.6.3 | Wasmtime was said to be preinstalled on ubuntu-24.04. | The jobs install a pinned Wasmtime release; recorded in B.3. |
| 19 | Blocking | 4.2, 4.3 | float128 was said to lack hardware everywhere; 32-bit portability was overstated. | POWER9 and later and z/Architecture are named; the portability statement now names its two exceptions. |
| 20 | Non-blocking | Index | Wrong labels and junk entries. | Documentation fields and exit statuses are labelled by their section; whole table cells are no longer indexed. |
| 21 | Non-blocking | 1.3, 5.11 | Sample categories did not cover module fragments; the entry sample lacked a trap handler. | Samples are labelled program, module fragment or statements automatically; the entry sample has a trap handler. |
| 22 | Non-blocking | 1.2, 8.12, 9.21 | The code scheme was inconsistent, a code was reused, and the check kinds did not match the checks. | 1.2 describes H and W codes; H0313, H0314 and H0315 added; the conversion kind replaced by slice; a handle destroyed without wait or detach waits for its thread. |
| 23 | Non-blocking | 6.3 | Using a call's value as an outcome was not listed as handling. | Stated. |
| 24 | Non-blocking | 8.8 | The vendor rule did not cover WASI identifiers. | Stated. |
| 25 | Non-blocking | 11.6 | bpfel was counted as native although it runs in the kernel's virtual machine. | Counted with emulation; the totals are regenerated. |
| 26 | Non-blocking | Appendix A | Undefined digit productions, a wrong note, float patterns, defer without assignment, unary operator mixing, member numbers, qualified names before an argument list, whitespace. | All resolved in the grammar and in the validator, with tests. |
| 27 | Non-blocking | 2.6, 2.8 | Alias widths outside the range and with leading zeros were unspecified; float was missing from the alias table. | Every such word is reserved and invalid ones are H0012; float is an alias of float64. |
| 28 | Non-blocking | Figure 6 | A layer diagram instead of a dependency diagram. | The figure now draws the dependency arrows from the module data. |
| 29 | Non-blocking | 9.13 | A colour emoji in a sample. | Written as an escape, as is a pair of CJK characters. |
| 30 | Non-blocking | Appendix B | Unrecorded claims and an overstated LLVM interface stability. | Entries added for cache clearing, the installer, atomics on every target and samples; the LLVM interface is described as stable where possible but not guaranteed. |
| 31 | Non-blocking | 4.15 | Owning dynamic values were unspecified. | A box of a type that satisfies I coerces to a box of dynamic of I, which destroys and releases through the table. |
| 32 | Non-blocking | various | Small inconsistencies in wording and labels. | Corrected. |
| 33 | Non-blocking | 6.12, 9.20 | Platform-dependent samples lacked guards and prerequisites. | The avx2 sample is guarded by architecture, the kernel has its calling convention, and the PTX file prerequisite is stated. |

Every fix was checked by a strict rebuild: all cross-references resolve, every sample and library signature parses as printed, no code line exceeds its box, and the lint finds no forbidden characters or wording. The PDF was then submitted to a new reviewer.

## Cycle 2

The PDF built after the cycle 1 fixes was given to a new reviewer with only the requirements list.

**Verdict:** no sign-off, with 9 blocking and 16 non-blocking findings. The reviewer found no em dashes, no names of other languages, no marketing or roadmap wording, and confirmed the runner labels and release dates it spot-checked.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 5.5, 4.6, 4.8, 4.12, 9.10, 7.5 | Editviews, edit loans and editdynamic values passed by value in read mode could be duplicated, giving two exclusive windows onto one array; a structure field holding an edit loan could be written through two read arguments. | These are now exclusive values: never copyable, passed only by move or by re-lending with `edit`, which counts as an edit argument for the overlap rule. A place reached through a read path is never mutable, even through an edit loan. Only closures without edit captures can be erased. R6 includes re-lent arguments. The program was added to 5.12 as a rejected example. |
| 2 | Blocking | 9.2, 3.2.6, 6.7 | A compile-time `regionview` produced a static editview that threads could race on. | `regionview` is not evaluable at compile time, and module-level constants and compile-time results may not contain exclusive values or interior mutability (H0314). |
| 3 | Blocking | 4.20.2, 5.11 | Checked code could take edit loans of overlay fields and read forged values. | Every overlay field must be plain; construction names one field and zero-fills the rest; all fields overlap for the loan rules; reading is checked. |
| 4 | Blocking | 6.8, 3.7 | The thread-safety derivation could not express conditional properties of pointer-based generic types, and several types had no stated properties. | Derivation rules per type kind, `pragma assume` conditional on type arguments by default or with an explicit `when` clause, and a table of every library type built on pointers or system handles. |
| 5 | Blocking | 4.17 | Inference rule 7 left type parameters fixed only by literals undetermined, invalidating many samples. | Such parameters take the rule 5 defaults of those literals, checked against their bounds. |
| 6 | Blocking | 9.5 | Library examples used modules that the stated convention did not import. | Example labels name every extra import, the convention says so, and the build rejects a sample that uses a module it does not import. |
| 7 | Blocking | 2.10, 3.5 | Tables printed escaped bars. | Fixed, and the build now checks that the symbol table equals the symbol production of A.1 and that no code shows an escaped bar. |
| 8 | Blocking | 5.12.12 | An accepted program was said to have no residual checks although its overflow check remains. | Now says no residual bounds checks, and names the remaining overflow check. |
| 9 | Blocking | 9.20 | `gpu.barrier` was checked although a barrier in divergent control flow has no defined behaviour. | It is an unchecked function whose obligation is block-uniform control flow; recorded in Appendix B. |
| 10 | Non-blocking | 9.16 | A from clause named a field not shown as exported. | The exported field is shown. |
| 11 | Non-blocking | 2.7, 2.8 | Aliases were counted among reserved type names. | The sets are separated and the proof cites the A.1 productions. |
| 12 | Non-blocking | 4.10, 3.6 | The present variant of optionals had no name or pattern. | It is `present(T)`, with the pattern `present(name)`. |
| 13 | Non-blocking | A.3 | No disambiguation rule for member numbers. | Rule 10 added. |
| 14 | Non-blocking | 9.5, B.1 | Header-only type entries did not parse as printed. | The convention for type entries is stated and the claim narrowed to signatures completed with an empty body. |
| 15 | Non-blocking | 4, 2.7, 9.2 | `range of T` was undefined and the prelude lists disagreed. | A range section was added and the lists reconciled. |
| 16 | Non-blocking | 3.2.1, 5.11 | Two rules for calling unchecked functions; assumption pragmas listed as operations. | Unchecked operations always need an unchecked block; the pragmas are described as audited unchecked assertions. |
| 17 | Non-blocking | 6.8, 9.11 | Atomics on every target was stated as fact. | Made conditional and tied to the Appendix B assumption, with H0207 as the fallback. |
| 18 | Non-blocking | 5.11, 9.10, 9.17 | Checked reinterpretation could forge private invariants; registers could load invalid enumerations. | Reinterpretation requires all fields visible at the call site; register structures may hold only integers and booleans. |
| 19 | Non-blocking | 9.10 | Allocation with a non-power-of-two alignment was unspecified. | Every allocator traps with T0007. |
| 20 | Non-blocking | 9.8 | Elided enumeration variants. | All 30 listed. |
| 21 | Non-blocking | Chapter 9 | Many functions documented together had no example exercising them. | Every example now calls every function of its entry, which the build enforces. |
| 22 | Non-blocking | 2.5 | Underscore-only identifiers were rejected, and the ASCII restriction was not recorded. | `_` and similar words are identifiers; the ASCII decision is in 1.5. |
| 23 | Non-blocking | 3.4.2 | Assembly operands were an unlisted exception to written modes. | Listed. |
| 24 | Non-blocking | 8.4 | Test runners for other targets were undefined. | Defined through the `runners` manifest table and support package defaults. |
| 25 | Non-blocking | 1.4, 7.11 | The runtime support library seemed to contradict G1. | 7.11 explains why it is not a runtime in G1's sense. |

The strict rebuild passed: cross-references resolve, every sample, signature and example parses as printed, every example calls each function of its entry, every sample imports the modules it uses, no code line exceeds its box, and the lint is clean. The PDF was then submitted to a new reviewer.

## Cycle 3

The first attempt of this cycle stopped after the reviewer had only extracted the text, because of a usage limit; the same reviewer was resumed after the limit reset, with the same two files.

**Verdict:** no sign-off, with 13 blocking and 10 non-blocking findings. The reviewer again found no em dashes, no marketing or roadmap wording, and no fabricated runner or release claim among those it checked on the web.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 3.2.6, 5.5, 5.6, R8 | A loan of a local could be stored in a module-level mutex through its guard and read after the frame ended. | Module-level variables must have unanchored types (H0417), and every type that changes through read loans requires unanchored contents; the false sentence was corrected. |
| 2 | Blocking | 5.6, 5.8, 6.5, 9.10 | A store into a cell through a read-captured closure, an erased function or a loan held in a field escaped R6. | Cells, mutexes, read-write locks, once values, shared owners, channels and atomics all require unanchored contents, so nothing that a read loan stores can dangle; the interior-mutability clause of R6 was removed as unnecessary. |
| 3 | Blocking | 6.5 | A closure that moved out of an owned capture could be called repeatedly, destroying the value more than once. | Such a closure is a consuming closure: calling it consumes it, it is passed only in take mode, it cannot be erased, and generic bodies treat owned callables the same way (H0418). |
| 4 | Blocking | 3.2.6 | Moving out of a module-level constant duplicated ownership. | Module-level constants cannot be moved out of (H0419). |
| 5 | Blocking | 5.6, 6.8 | `unanchored` was derived as true for pointer-based containers of anchored types. | A pointer to an anchored type is anchored, and every library type that stores values of a type argument is anchored exactly when one of its type arguments is. |
| 6 | Blocking | 5.11, 4.2 | Plain types included integers of widths that are not a whole number of bytes, so checked reinterpretation could create invalid integers. | Only integers of 8, 16, 32, 64 and 128 bits and the address-width types are plain, with bits-layout structures of integers and booleans. |
| 7 | Blocking | 9.20 | GPU buffers exposed uninitialized device memory to checked code. | Buffers are zero-filled and their element type must be plain; the launch obligation states that outputs hold valid values. |
| 8 | Blocking | 5.2, 5.7, 5.10, 7.11, B.1 | The guard-page mechanism stated for hosted targets does not exist on WebAssembly. | WebAssembly targets use the entry stack comparison, the region is a block of linear memory, and the claim is recorded as verified. |
| 9 | Blocking | 6.7, 3.2.6 | H0314 also forbade the module-level atomics and mutexes that the safety model relies on. | H0314 applies only to module-level constants and `compiletime` results; variables live in writable storage. |
| 10 | Blocking | 9.4, 6.6 | Marker interfaces without functions were satisfied by every type and provided no operations; built-in conformances were unstated. | Seven closed interfaces with exact membership and operations, a table of the built-in types' conformances, and `byteintegral` for `byteswap`. |
| 11 | Blocking | 4.17 | Anonymous functions passed to function-type bounds, untyped bindings from loans, and partial explicit type arguments were unspecified. | All three are specified in the inference rules. |
| 12 | Blocking | 9.2, 9.6, 5.7 | Missing set length, iteration functions, fixed-list access and atomicshared functions; an overstated elements claim; sequence members without signatures; no way to set a thread's region size. | Iteration functions with item types for every iterable library type, a drain type for consuming lists, the missing functions, corrected claims, full sequence member entries, and `build.threadregion`. |
| 13 | Blocking | 9.5, 9.17, 9.20, 8.4 | Hardware and GPU device examples could not run as bodies of `main`. | Freestanding-only examples run in a defined harness on an emulated board with their output on its serial port, and device-only examples are kernels that `huros test` launches; the board model is recorded as assumed. |
| 14 | Non-blocking | 3.7, 8.5 | `pragma checks forbid` could not cover `must` or stack checks. | Kinds `stack` and `must` added, and the no-kind case stated. |
| 15 | Non-blocking | 1.2 | Assumption pragma was undefined. | Defined in 1.2 and in the glossary. |
| 16 | Non-blocking | 4.6, 6.3, 6.7, 6.8 | Missing rules for self-containing types, cyclic constants, kernel parameters and fresh error values. | Rules and codes H0320, H0321 and H0809 added; error values follow the rules for results. |
| 17 | Non-blocking | 4.19, 9.4 | Comparison of NaN under `ordered` was unspecified. | `compare` on floating-point types is the IEEE total order; the operators remain the IEEE comparisons. |
| 18 | Non-blocking | 5.11 | The register example could be called twice. | `openuart` is an unchecked function documented to be called once. |
| 19 | Non-blocking | various | Wrong references and error texts. | Corrected. |
| 20 | Non-blocking | 9.13 | An example's output depended on how strings are fed to a hasher. | Feeding is specified, and the example compares two hashers fed the same bytes. |
| 21 | Non-blocking | 11.6.3, B.3 | A tool name embedded another language's abbreviation. | Written as Node. |
| 22 | Non-blocking | 10.2 | The line-count method could not apply to other implementations. | Each implementation is counted with its own comment syntax, recorded in the benchmark's configuration. |
| 23 | Non-blocking | 2.7, A.1 | Invalid sized words were reserved. | Only valid type names and aliases are reserved; other such words are identifiers with warning W0102. |

The strict rebuild passed with every check of the previous cycles, now also validating the freestanding harness and every example against it. The PDF was then submitted to a new reviewer.

## Cycle 4

The first attempt of this cycle stopped partway because of a usage limit; the same reviewer was resumed with the same two files after the limit reset.

**Verdict:** no sign-off, with 9 blocking and 12 non-blocking findings. The reviewer found no invalid sample, no wrong expected output, no em dash, no other language named and no fabricated external claim.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 6.5, 6.6 | A generic body could call a consuming or editing closure through loans, running a consuming closure twice. | Function-type bounds state a call capability, `function`, `edit function` or `take function`; closures satisfy only bounds that ask for no more than their own capability, and generic bodies are checked against their bounds (H0418). Library signatures were updated. |
| 2 | Blocking | 5.6, R7 | `from p.f` dropped the call's loan even for fields holding editviews, so two exclusive views of one element could exist. | `from p.f` is allowed only for fields that give no mutable access; otherwise `from p` is required (H0420). |
| 3 | Blocking | 9.10, 6.11 | A checked type could satisfy the allocator interface with a wrong `allocate`, and the library's unchecked code would trust it. | All allocator functions are unchecked, a required unchecked function is satisfied only by an unchecked function, and the allocator contract is stated as the implementation's obligation. |
| 4 | Blocking | 3.7, 5.10.3, 6.10, 6.12 | Link names, weak linkage and sections on Huros definitions could replace system symbols in checked code; interrupt and kernel functions could be called directly; feature functions could escape as values. | These pragmas on definitions are audited assumption pragmas; direct calls and values of interrupt and kernel functions are H0810; feature functions as values follow H0704. |
| 5 | Blocking | 9.10 | The order of storing and destroying in `cell.store` was unspecified, allowing a double destruction through re-entry. | The old value is moved out, the new one stored, and only then is the old one destroyed. |
| 6 | Blocking | 6.12, 7.9, 8.2, 8.4, 8.9, 9.5, 11.6.6 | Bare-metal programs had no defined start-up code, linker script or vector table, and test reporting contradicted itself. | Support packages provide start-up code, vector tables and linker scripts for a reference board, with `build.linkerscript` and `build.startup` to replace them; one serial-port protocol for tests and examples, also used by the CI description. |
| 7 | Blocking | 11.2, B.3 | Several target assumptions were missing from Appendix B. | Appendix B now generates its table of assumed target statuses from the target data, so every one is listed. |
| 8 | Blocking | 5.3 | An evaluative superlative. | Reworded; the text was searched for other superlatives. |
| 9 | Blocking | 8.9 | Git addresses were limited to three forms. | Every address form git accepts is allowed, with integrity resting on the content hash. |
| 10 | Non-blocking | 9.1, 9.2 | `print` on freestanding targets was unspecified. | It is H0207 there. |
| 11 | Non-blocking | 4.8, 9.6 | Length was a property for sequences and a function for collections. | Collection and text lengths are called as the property `length`. |
| 12 | Non-blocking | 1.2, R1, 8.13 | Several rules had no code and the catalogue grouped codes. | Every code is listed individually, and codes H0322 to H0327 were added for the rules that lacked one. |
| 13 | Non-blocking | 7.12, B.1 | Apple outputs depend on the installed Xcode. | The Xcode version is a stated input for Apple targets. |
| 14 | Non-blocking | 11.6.13 | The GPU target's status depended on the organization's plan without being marked assumed. | Marked assumed with a fallback. |
| 15 | Non-blocking | 8.10 | The environment omission rule was contradicted by examples. | Default environments are named. |
| 16 | Non-blocking | 9.10 | The arena's interior mutability was not stated. | Its position is a cell. |
| 17 | Non-blocking | 6.13, 8.2 | Kernel traps, kernel trap handlers and PTX output were unspecified. | Specified. |
| 18 | Non-blocking | 6.13 | Reporting a stack overflow needs stack space that was not specified. | Alternate stacks on hosted targets and a reserve below the limit elsewhere. |
| 19 | Non-blocking | 4.21.3 | Enumeration layout could differ between compilers. | Declared implementation-defined, with the guaranteed representations kept and the figure attributed to the reference compiler. |
| 20 | Non-blocking | 4.19, 9.4 | Generic code could assume that `equals` and `compare` agree. | Stated that it may not. |
| 21 | Non-blocking | 9.12 | `simd.sum` admitted non-lane types. | Bound by `vectorelement` as well. |

The strict rebuild passed with every check of the previous cycles. The PDF was then submitted to a new reviewer.

## Cycle 5

The first attempt of this cycle stopped partway because of a usage limit; the same reviewer was resumed with the same two files after the limit reset. The environment did not let the reviewer write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 10 blocking and 9 non-blocking findings. The reviewer confirmed by web search the external dates it checked, with the one exception in finding 17, and found no em dash, no other language named and no forbidden wording.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 3.2.1, 5.4, 5.5, R3, 6.5 | Nothing restricted a move to a place the function owns, so a callee could move a box out of a `read` parameter, causing a use after free and a double free. | A value can be moved only out of a place the function owns: a local, a `take` parameter or a variable captured by ownership, through fields and tuple elements only. Moves through loans, views and editviews are error H0421, and `swap`, `replace` and `takevalue` serve those places. A closure must capture by `take` to move a variable. R3 was restated, and a rejected worked example added. |
| 2 | Blocking | 4.16, 6.8 | `dynamic of I`, a read loan, was sendable whenever I required `sendable`, so two threads could store into one cell through it. | `dynamic of I` is sendable and shareable only when I requires `shareable`; `editdynamic of I` is sendable when I requires `sendable`; owning boxes of dynamic values follow the box. A rejected example was added. |
| 3 | Blocking | 4.6, 6.8, 9.11, 9.17, 9.28, 5.11 | Atomics, sync types and registers were copyable by structure, so copies could race with atomic writes or duplicate a register. | Every type with interior mutability and `hardware.register` are never copyable, and neither is any type that contains one. |
| 4 | Blocking | 4.21.2, 5.11, 9.20 | Overlay structures and GPU buffers could forge values of types with private fields. | The visibility condition applies to overlay field types (H0322) and to GPU buffer element types (H0301). |
| 5 | Blocking | 5.2, 6.13, 9.5 | A trap inside the trap handler, including a second stack overflow, called the handler again and could run past the end of the stack. | A trap during the trap path or handler never calls the handler again: hosted processes end at once, freestanding processors stop in a loop with interrupts disabled. The compiler computes the handler's largest stack use from the call graph and rejects a handler that could exceed the 1 KiB reserve, or that recurses or calls through a function value (H0811). |
| 6 | Blocking | 6.8, 9.20 | The GPU global index could wrap for very large launches, giving two threads the same output element. | `launch` fails with `toolarge` for more than 2^64 - 1 threads, and the sentence was corrected. |
| 7 | Blocking | 5.11, 9.2, 1.3, B.1 | Pointer operations had no reference entries, and a sample used an undefined name. | A table of pointer operations with signatures, semantics and obligations was added to 9.2, with `offset` counted in elements by a signed `integer`; the bump allocator sample converts its offset explicitly. |
| 8 | Blocking | 6.11, 9.10 | `memory.pagesource` was named but never documented. | Removed. |
| 9 | Blocking | 3.7, 6.10, 6.12 | The documented way to install interrupt vectors broke two rules of the document. | `section` and `alignment` are allowed on module-level constants, with `section` an assumption pragma. The type `hardware.handler` holds vector entries, `hardware.handler(name)` is the only value use of an interrupt function (H0810), and `hardware.defaulthandler()` fills unused entries. Compile-time evaluation of function addresses is specified, and a complete vector-table sample was added. |
| 10 | Blocking | 6.12, 8.4, 8.10, 9.5, 11.6 | WebAssembly without a system, BPF and UEFI had no program or test model that their runners could execute. | 6.12 defines a model for each: exported entry functions with scalar signatures, traps as `unreachable` and an imported `report` for WebAssembly; entry functions with a context parameter and an integer result, inlined calls, traps returning -1, a 512-byte stack limit (H0812) and test-run tests for BPF; image handle and system table parameters for UEFI; and the GPU kernel module model. The entry pragma, H0323, H0808, the test protocol, the harness description and the target data were aligned; that BPF programs pass the kernel's verifier is recorded as assumed. |
| 11 | Non-blocking | 1.6, glossary | The traceability row and glossary listed only two assumption pragmas. | Aligned with 1.2, and the glossary's checked program now excludes assumption pragmas. |
| 12 | Non-blocking | 8.11, 8.12 | The version selection rule did not match the lockfile example. | The rule selects the lowest release at or above the highest minimum, and the example selects 2.1.0 and 2.0.0. |
| 13 | Non-blocking | 3.3.2, 4.11 | Binding conditions on places had no stated binding mode. | They bind a read loan, or an edit loan with `variable`, of a place's contents, and own a temporary's contents, so they never move out of a place. |
| 14 | Non-blocking | 9.13, 9.7, 9.25 | Three library statements contradicted other sections. | Floats are excluded from the hashable scalars, `text` conforms through functions that take `text`, and the two network address functions cache nothing. |
| 15 | Non-blocking | 5.11 | The audit hash did not cover the checked code that unchecked reasons rely on. | The hash covers each construct, its whole enclosing function and its module's type declarations. |
| 16 | Non-blocking | 5.7 | The owner of a value created in a loop condition was unspecified. | It belongs to the current iteration. |
| 17 | Non-blocking | 11.3 | A date for the Arm64 runner images could not be confirmed. | The date was removed. |
| 18 | Non-blocking | 7.7 | Debug information for the Windows `gnu` targets and Cygwin was unspecified. | DWARF version 5. |
| 19 | Non-blocking | 9.9, 9.4, 9.11, 4.17 | `float128` math support, the `atomicvalue` widths and an undefined interface in an example. | `float128` math runs in software with the same accuracy; widths 8, 16, 32 and 64; the interface in the example is marked hypothetical. |

The strict rebuild passed with every check of the previous cycles, and the 44 validator tests passed. The PDF was then submitted to a new reviewer for the sixth and last cycle.

## Cycle 6

The first attempt of this cycle stopped partway because of a usage limit; the same reviewer was resumed with the same two files after the limit reset. The environment again did not let the reviewer write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 5 blocking and 11 non-blocking findings. The reviewer found no em dash or en dash, no other language named, no tagline, marketing, superlative or roadmap wording, no flatlowercase violation among 415 library names, no library entry missing a required row, no diagnostic code missing from the catalogue, correct target totals and index pages, and confirmed by web search the LLVM, WASI, runner and GPU claims it checked.

This was the sixth cycle, the limit that the requirements set. The author made the changes in the last column after this review, and the user then lifted the limit, so the next cycle's reviewer examined them; until then they counted as open.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 5.8, 5.10.1, 5.11, 9.2 | A write through a pointer from `addressof` could change a local that the flow facts still described, removing a bounds check that was needed. | A local whose address is taken with `addressof` in its function or a nested closure is never a term of a flow fact, nor is its length. Unchecked writes into a local must use a pointer derived from `addressof` in the local's own function, or from an edit loan of it while the loan is live. The invariant gained I6, "every flow fact holds", with its preservation argument. |
| 2 | Blocking | 5.2, 6.13, 8.13 | Functions reachable from the trap handler were compiled without the stack comparison but also called from ordinary code, and interrupt frames pushed below the limit were not counted, so the handler could run past the end of the stack. | On freestanding targets the trap path disables interrupts and switches to a separate trap stack (`build.trapstack`, 1 KiB by default) with its own limit, so no function is compiled without the comparison. H0811 checks the handler against the trap stack. The reserve below the ordinary limit holds only what is pushed before the switch: an exception frame and saved registers per nesting level, plus the trap path's entry, sized by each support package. |
| 3 | Blocking | 9.20, 9.23, 9.25 | Four samples passed a named resource to `ignore` without `move`. | Written `ignore(move ...)`. |
| 4 | Blocking | 3.7, A.2 | `pragma checks forbid must` could not be parsed, because `must` is a keyword. | `must` was added to `pragma-argument` in A.2, to the validator, with a regression test, and to the text of 3.7. |
| 5 | Blocking | 6.12, 2.9.4 | Operand references `{0}` in assembly templates were interpolation under the lexical grammar. | Templates are strings without interpolation (H0101), and operand references are written with escaped braces, `\{0\}`. |
| 6 | Non-blocking | 11.3, 11.6, B.3 | The deprecation of `ubuntu-22.04` and `ubuntu-22.04-arm` was not recorded. | Recorded in the runner table and in Appendix B, after a web check of the runner image release notes; the Linux statuses now rest on the 24.04 and 26.04 labels. |
| 7 | Non-blocking | 3.4.2, 5.4 | A method call could move a named receiver into a `take` parameter without a marker. | That form is error H0413; such calls are written `f(move x, ...)`. No sample used the form. |
| 8 | Non-blocking | 3.3.2 | Binding conditions with tuple targets had no stated meaning. | Each name binds one element, in the same mode as a single name. |
| 9 | Non-blocking | 6.12, 9.17 | The library's two-entry vector example installed its handler as the hard fault entry, and how the program's array combines with the start-up table was unstated. | The compiler completes the program's array with default entries up to the board's table length that the support package records; a longer array is the new error H0813. The library example uses the same 14-entry table as 6.12. |
| 10 | Non-blocking | 9.2 | The thread behaviour of `print` was unspecified. | Calls take a lock and write whole lines, so lines never interleave; the buffer is flushed when `main` returns, and a trap flushes it as 6.13 states. |
| 11 | Non-blocking | 6.5 | A returned erased closure could own a value with a cleanup function that region release never destroyed. | Returning such a closure as an erased value is error H0418. |
| 12 | Non-blocking | 5.7, 6.12 | Region and stack state for threads not created by the program, and for other cores of a freestanding program, were undefined. | Such a thread creates its region on its first allocation, through the slow path of the limit comparison. On freestanding targets the region, stack limit and trap stack are per-core state reached through the thread pointer register. Unchecked code that starts a core must give it its own stack and state block. Processors without such a register run Huros code on one core. |
| 13 | Non-blocking | 5.12 | Four worked examples lacked the promised accepted version. | Added, with outputs; the build validated them. |
| 14 | Non-blocking | 5.1 | Statement 1 did not allow the access through overlay fields and plain reinterpretation that the rules allow. | Statement 1 allows any plain type of the accessed size in those two cases. |
| 15 | Non-blocking | Glossary | Three entries disagreed with the body. | "source root", "plain" and "owner" were aligned with 8.1, 5.11 and 5.7. |
| 16 | Non-blocking | 6.12, 4.2, B | Two external claims were missing from Appendix B. | Both were added: the BPF stack limit, after a web check of the kernel documentation (marked verified, with the compiler keeping 512 bytes because newer kernels allow more only in some configurations), and native `float128` hardware (verified for POWER9, assumed for z/Architecture). |

The strict rebuild passed with every check of the previous cycles: 307 pages, 124 code blocks validated, and 45 validator tests passed.

After the table above was first written, the resolutions of findings 1, 2, 7, 9, 11 and 12 were refined:
- parameters are terms of flow facts, and fall under address exposure and the rule for writes into locals, like local variables;
- the method-form rule of H0413 applies only to receivers of types that are not copyable;
- an erased closure inside a returned value falls under the rule of H0418, as one returned on its own does;
- a second constant in the `vectors` section is H0813;
- the Arm64 thread pointer is the thread ID register of the exception level the program runs at;
- the trap stack keeps a reserve for exceptions that disabling interrupts does not mask, such as the non-maskable interrupt and a hard fault on Cortex-M.

## Lifting the six-cycle limit

The loop reached the limit of six cycles that the requirements set, without a sign-off. The blocking counts per cycle were 19, 9, 13, 9, 10 and 5. The user then lifted the limit and asked for the loop to continue until the specification is ready to be implemented, that is, until a reviewer signs off with zero blocking findings. The procedure is otherwise unchanged: each further cycle gives a new reviewer only the PDF and the requirements, and the author still never approves its own work.

## Cycle 7

The environment did not let the reviewer write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 5 blocking and 12 non-blocking findings. The reviewer found no em dash, no other language named, no forbidden wording, correct target totals and table of contents, every diagnostic code and pragma used defined, every library name a sample uses defined, and correct check values; it confirmed the release and runner dates it checked, the ubuntu-22.04 deprecation only through a secondary source.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 5.5, 5.6, R6, R8, 5.8 | Edit access moved into a call, inside a closure or a structure, did not make the edited places gain the call's anchors, so a thread could store a view of a local into a longer-lived variable. | R6 collects the edited places of a call: places passed in `edit` mode or re-lent, and every place that an argument of any mode, or the callee, can edit through an edit loan it holds, including variables captured for editing. Every root of an edited place gains the anchors of all arguments and the callee. Two precise exceptions apply: a root does not gain the edit loan that is the call's only edit access to it, and a root of unanchored type gains nothing. The soundness outline covers moved exclusive values, and a rejected worked example was added with its accepted version. |
| 2 | Blocking | 4.17, 4.21.2, 5.11, 9.10, 9.20 | Generic code could reinterpret into a type with private fields, because visibility was undefined for type parameters. | `plain` holds at a place only when every field is visible there. It is the one derived interface that depends on where it is checked: assumed inside a generic declaration and checked at each instantiation site. Reinterpretation sizes are compared per instantiation, and overlay fields may not have types containing type parameters (H0322). |
| 3 | Blocking | 2.9.5, 6.1 | The evaluation order of interpolation holes and literal elements was unspecified, while sample outputs depended on it. | Holes are evaluated left to right, each completely, before any text is formatted. Literal elements and type-call arguments are evaluated in the order written. Direct formatting into a writer happens only after every hole has run. |
| 4 | Blocking | 5.7, 6.8, 6.12, 8.9 | GPU kernels inherited a shared result region and an undefined stack check. | Kernel modules have no region (allocation there is H0408). Kernel code may not recurse or call through function values (H0809), so its stack size is fixed at compilation and the driver sizes each launch's stacks, a claim verified on the web and recorded in Appendix B. `build.resultregion` excludes kernel modules. |
| 5 | Blocking | 8.9 | The manifest example omitted `build.trapstack`. | Added; a script confirmed that every field in the table appears in the example. |
| 6 | Non-blocking | 3.1 | The ordering rule read as forbidding declaration pragmas. | It names module pragmas and imports only. |
| 7 | Non-blocking | 6.5 | Unanchored closures were said to be sendable. | Sending also needs `sendable`. |
| 8 | Non-blocking | 2.6 | `unchecked` was called the only way out of the checked subset. | Reworded to account for the assumption pragmas. |
| 9 | Non-blocking | 9.9 | Math examples printed exact values beyond the stated accuracy. | Exactly representable results, IEEE 754 special values and the axis results of `arctangent2` are returned exactly. |
| 10 | Non-blocking | 9.20 | The launch example used an undefined kernel, and the module had no way to pass a buffer to a kernel. | A `kernelargument` type and an `asargument` function pass buffers, the device layout of views is stated in 4.21, and the example launches the documented `scale` kernel. |
| 11 | Non-blocking | 8.2 | The output tree named a freestanding executable `firmware.elf`. | `greeter.elf`. |
| 12 | Non-blocking | 9.4 | The formatter functions lacked the builtin columns and `writecharacter` had no example. | Full columns, and the Point example uses `writecharacter`. |
| 13 | Non-blocking | 11.6.6 | `bpfeb` was link only although a big-endian guest could run its tests. | Tested in an s390x guest under QEMU, assumed, with link only as the fallback. |
| 14 | Non-blocking | 2.4 | Field-word recognition was ambiguous. | Lowercase only, first word of a line, with a backslash escape. |
| 15 | Non-blocking | 3.4.3, 4.18 | The `edit` marker for places coerced to editviews was undefined. | Required, whatever the parameter's mode, and it makes the edit loan of the call (H0414). A scan found no sample without it. |
| 16 | Non-blocking | 7.9, B | Solaris had no linker row and LLD support for illumos and Solaris was unrecorded. | Added, with LLD assumed and the system linker in the guest as the fallback. |
| 17 | Non-blocking | 5.3 | The originality argument skipped the nearest conventional mechanisms. | The table now addresses parameter-passing modes and plain secondary stacks, and states what Huros adds. |

Before resubmitting, the author traced the accepted parallel samples through the new R6 by hand. The trace showed that an unconditional exception for a root's own loan would be unsound when a call holds two disjoint editviews of one root, so the exception was narrowed to a call's only edit access. The strict rebuild passed: 312 pages, 128 code blocks validated, and 45 validator tests.

## Cycle 8

The reviewer stopped twice on usage limits, a five-hour limit and then a weekly one, and was resumed with the same two files each time a limit reset. The environment did not let it write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 5 blocking and 14 non-blocking findings. The reviewer found no em dash, no other language named, no forbidden wording, every diagnostic code used and defined, correct target totals, correct sample indentation and recomputed outputs, and confirmed every external claim it checked on the web.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 3.2.1, 4.12, 5.11, 6.10 | Unchecked and foreign functions could be taken as function values and called from checked code, and functions with other calling conventions could be called through values with the wrong convention. | Using an unchecked function, an unchecked interface member or a foreign function as a value is an unchecked operation (H0801). Its obligation covers every call through the value, and it is listed in 5.11. Functions with another calling convention become values through a generated adapter with the `huros` convention. |
| 2 | Blocking | 4.12, 5.6, 6.6, 7.4 | `from` clauses were lost through function values, function-type bounds and interface conformance, which allowed a use after free. | A call through a function value, or through a type parameter bounded by a function type, gives an anchored result the anchors of all arguments, the call's loans of them, the called value's anchors and the statement's region. Conformance requires `from` clauses to agree by parameter position. The library's iteration functions were checked against the rule. |
| 3 | Blocking | 4.16 | The rule for dynamic interfaces admitted members whose result or associated types are unknown at a dynamic call. | Required functions may mention neither the conforming type outside the first parameter nor an associated type (H0327). No sample uses such an interface dynamically. |
| 4 | Blocking | 3.3.5, 4.17, 7.4, 8.13 | No rule covered a path reaching the end of a function that has a result. | Reachability is defined by `return`, `fail`, expressions of type `never`, and `while true` without a leaving `break`; branches and unchecked blocks combine. A reachable end in a function with a result, or a `return` in a `never` function, is the new error H0328, computed by the first flow analysis. A scan confirmed that every sample function with a result ends every path. |
| 5 | Blocking | 6.8 | The memory model promised interleaving behaviour that the weaker atomic orderings do not give. | The interleaving guarantee holds for race-free programs whose atomics are all `sequential`. Weaker orderings have exactly the behaviours of LLVM's model, with the store-buffering example stated. |
| 6 | Non-blocking | 3.2.2, 3.4.2 | Type-argument defaults and inference conflicted in type calls. | Inference from arguments and the expected type comes first; defaults fill what remains. |
| 7 | Non-blocking | 3.7 | `pragma checks allow` was undefined. | It cancels an enclosing `forbid` within its scope; the innermost pragma decides. |
| 8 | Non-blocking | 6.7 | Configuration conditions named constants before name resolution. | Conditions contain only literals, `target` properties and the variants of their enumerations, and the resolver evaluates them first. |
| 9 | Non-blocking | 3.2.6, 3.3.1 | Assignment to places of loan type was underspecified. | Loans are never rebound. Assigning to an edit loan writes the referent, and assigning to a read loan is H0409. Variables holding views and similar values are replaced. |
| 10 | Non-blocking | A.3 | A statement starting with `function` was ambiguous. | Rule 12: it is always a function declaration. |
| 11 | Non-blocking | 3.3.6 | Exits inside deferred statements were undefined. | Forbidden, with the new error H0329. |
| 12 | Non-blocking | 1.7, 3.3.3 | The loop variable was described as always a read loan. | It has the item type of the subject's conformance. |
| 13 | Non-blocking | 2.9.6, 3.4.3, 9.5, 9.11 | Two samples lacked output, the example convention was incomplete, and an example shadowed `order`. | Outputs were added, the convention for machine-dependent examples is stated, and the local was renamed. A scan found no other shadowing. |
| 14 | Non-blocking | 9.11, B.2 | Atomics emulated by disabling interrupts were not atomic against non-maskable exceptions. | Emulated atomics in code reachable from such handlers are H0207, recorded in Appendix B. |
| 15 | Non-blocking | 4.21.2 | Destroying packed fields that need cleanup required a forbidden loan. | Such fields with alignment above 1 are H0322. |
| 16 | Non-blocking | 6.9 | A package could be named like a standard module. | H0206 covers `package.name`. |
| 17 | Non-blocking | 6.8 | GPU kernels could not take scalar parameters. | Plain copyable values are allowed and copied to every thread. |
| 18 | Non-blocking | 5.2, 5.7 | Foreign threads were assumed to have guard pages. | Assumption A2 now states it. |
| 19 | Non-blocking | 5.11, 9.10 | `uninitialized.location` conflicted with the rule for writes into locals. | The rule covers only writes that change integer locals and the address or length of view-like locals, the only values flow facts describe. |

The strict rebuild passed: 315 pages, 130 code blocks validated, and 45 validator tests.

## Cycle 9

The reviewer stopped once on a usage limit and was resumed with the same two files after the limit reset. The environment did not let it write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 4 blocking and 14 non-blocking findings. The reviewer found no dash characters, no other language named, no forbidden wording, every diagnostic code defined, flatlowercase library names, a module dependency table that matches every signature, correct sample indentation, correct target totals, and confirmed every external claim it checked on the web.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 5.6, 5.8, 6.5 | A closure could store a loan of a variable it captured by ownership into an outer place, then be destroyed, leaving a use after free. | A variable captured by ownership counts as a local of the closure for R7, R8 and R10, so no loan of it leaves the closure (H0416, H0407). A rejected worked example with its accepted version was added. |
| 2 | Blocking | 3.4.3, 4.8, 4.18 | A text place could be coerced to an editview of its bytes, letting checked code write invalid UTF-8. | Text coerces only to `string`; editviews come only from arrays, lists and fixed lists, and text bytes change only through the `strings` functions. A scan found no sample that relied on the old coercion. |
| 3 | Blocking | 9.8 | The `unicode` module declared a type and a function both named `graphemes`. | The type is `graphemeclusters`. A scan of every module found no other name declared twice. |
| 4 | Blocking | 9.2, 9.3, 9.4 | Builtins, prelude members and type properties lacked runnable examples and safety notes. | The builtin and type-property tables gained Safety columns, and type properties gained failure modes. Sentences give allocation, safety and compile-time availability for sequence and pointer members. Four runnable programs with outputs exercise every builtin, sequence member, pointer member and type property, which a script confirmed. |
| 5 | Non-blocking | 4.6, 5.6, 6.8, 7.5 | Interior mutability had three definitions. | One definition in 5.6 includes the shared owners and states that `hardware.register` has none; the other sections refer to it. |
| 6 | Non-blocking | 4.8, 4.18 | Fixed lists were missing from the coercion list. | Added. |
| 7 | Non-blocking | 3.6, A.2 | Patterns had no wildcard and repeated bindings were unspecified. | `_` inside parentheses binds nothing and may repeat; other names bind at most once (H0205). |
| 8 | Non-blocking | 3.3.6, 5.7 | The order of deferred statements and region release was unspecified. | Deferred statements run first, and storage they allocate belongs to them. |
| 9 | Non-blocking | 8.4 | Documentation examples that print could not run on freestanding targets. | Only examples labelled for the freestanding harness run there; the others run on hosted targets. |
| 10 | Non-blocking | 9.24 | Creation and truncation by each open mode were unspecified. | Stated for all four modes. |
| 11 | Non-blocking | 9.28 | One condition used with two mutexes was undefined. | The first wait records the mutex, and a wait with another traps with T0007. |
| 12 | Non-blocking | 7.11, 9.26 | Capturing arguments and environment at start-up implied an unaccounted allocation. | The start-up glue only records where they are; `process` converts them on first use and documents that allocation. |
| 13 | Non-blocking | 2.6 | The table of rejected keyword candidates described the syntax by what it lacks. | Removed, with its generator and data; the keyword table records the starting inventory and the added words. |
| 14 | Non-blocking | 4.21.2 | The layout was claimed identical across compilers even with enumeration fields. | Qualified by the field types' sizes, with the one exception named. |
| 15 | Non-blocking | 8.10 | Two target naming rules contradicted identifiers in the matrix. | Freestanding Thumb targets omit the vendor, and the simulator is the default x86-64 Apple mobile environment. |
| 16 | Non-blocking | 8.7, 8.11 | Vendor folder names were undefined for tags, branches, commits and local dependencies. | Defined for every selection kind; local dependencies are not copied. |
| 17 | Non-blocking | 9.1 | The core layer was said never to allocate. | It never allocates on the heap or through an allocator; region use is named. |
| 18 | Non-blocking | B.1 | Reproducibility across hosts was marked verified. | Marked assumed, with a fallback that compares unsigned outputs. |

The strict rebuild passed: 319 pages, 142 code blocks validated, and 45 validator tests.

## Cycle 10

The reviewer stopped once on a usage limit and was resumed with the same two files after the limit reset. The environment did not let it write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 6 blocking and 6 non-blocking findings. The reviewer found no dash characters, no other language named, no forbidden wording, a target matrix that matches the supplied one apart from the documented corrections, every diagnostic code defined and used, correct caret columns in every worked example, every library name defined, and confirmed every dated external claim it checked.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 4.17, 5.5, 6.5, 6.6, 7.5 | Generic code could pass one exclusive value to two read-mode parameters, because the passing convention of a type-parameter type depends on the type argument. | A type parameter that is the type of a read-mode parameter written without a mode, in a generic declaration or a function type of its bounds, does not accept an edit loan, editview or `editdynamic` type argument. An exclusive type does not satisfy an interface that takes the conforming type that way (H0301). A rejected worked example was added. Sequences are iterated directly, without the interfaces. |
| 2 | Blocking | 5.6, 9.27 | `threads.group` was unanchored by derivation, so tasks holding loans of a starter's locals escaped. | `threads.group` is always anchored and gains the anchors of every task started in it, so such a task is H0416. A rejected worked example was added. |
| 3 | Blocking | 5.6, R7, R8 | A loan of the callee's own copy of a parameter could be returned under `from p`. | Every parameter's own storage is a local of the callee, whatever its mode, and `from p` never covers it (H0407). |
| 4 | Blocking | 6.8, 9.28 | Channel endpoints were sendable regardless of their allocator, which the last endpoint uses on its own thread. | Both endpoints are sendable and shareable only when `T` and `A` are, and the table states that its conditions cover all type arguments unless a row says otherwise. |
| 5 | Blocking | 5.11, 6.2, 6.6 | An unchecked function could satisfy a checked requirement and be called implicitly by operators, interpolation, loops or hashing. | Requirements and conforming functions must agree on `unchecked` in both directions, and a cleanup function may not be unchecked (new error H0330). |
| 6 | Blocking | 9.4, 9.6 | The `editable` and `consumable` interfaces did not match the library's conforming functions. | `beginedit` takes the collection in `edit` mode and `consume` has `from collection`. A script checked every library iteration signature, and a list sample with `for edit` and `for ... in move` was added. |
| 7 | Non-blocking | 2.9.5, 4.18 | Holes and generic arguments of loan type relied on an unstated coercion. | Coercion 7 applies to holes and to arguments of type-parameter type before bounds are checked. |
| 8 | Non-blocking | 5.4 | Elements reached through temporaries were not places. | They are, for the rest of the statement. |
| 9 | Non-blocking | 5.7 | The bound on kept region storage ignored recursion. | Stated per activation, growing with recursion depth up to the region limit. |
| 10 | Non-blocking | A.3 | An example named `memory.box` without its type argument. | `memory.layout`. |
| 11 | Non-blocking | 9.7, 9.13 | The conformance functions of `text` and the built-in `feed` functions had no entries. | Entries with signatures, columns and runnable examples were added. |
| 12 | Non-blocking | 9.21 | `target.os` and `target.hosted` were ambiguous for UEFI and system-less WebAssembly. | Defined for every system in the matrix. |

The strict rebuild passed: 324 pages, 152 code blocks validated, and 45 validator tests.

## Cycle 11

The environment did not let the reviewer write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 4 blocking and 7 non-blocking findings. The reviewer found no dash characters, no other language named, no forbidden wording, aliases only in their tables, every diagnostic and trap code defined and used, every library name declared, valid sample indentation, correct line and column numbers in all 18 rejected examples, correct sampled outputs, correct target totals, and confirmed every external claim it checked.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 3.2.6, 3.7, 5.8, 6.8 | A loan of a thread-local variable could be stored where it outlived its thread. | Such a loan counts as a loan of a local in every function. It can never be returned (R7, H0407) or stored into a place rooted in a parameter or capture (R8, H0416), so it never outlives the calls on its thread. The soundness outline names thread exit. |
| 2 | Blocking | 3.2.1, 4.13, 6.6, A.2 | Read mode was spelled two ways with possibly different meanings, which let the generic exclusive-argument rule be bypassed with `read T`. | Writing `read` before a parameter's type only states the default mode, and `function (read X)` is the same type as `function (X)`. The exclusive-argument rule and H0301 cover both spellings, and the grammar notes it. |
| 3 | Blocking | 1.6, 6.11, 9.26 | `process.arguments` and `environment` allocated implicitly outside the result region. | Both return fresh values in the calling statement's result region at each call, and nothing is kept between calls. |
| 4 | Blocking | 2.9.5 | The optional direct formatting into a writer was observable when a hole's type had a `format` written in Huros. | Direct formatting is allowed only when every hole's formatting comes from the prelude. Otherwise the string is always built first, so program code never runs while the destination or its lock is held. |
| 5 | Non-blocking | 5.2 | Foreign callers of exported functions could pass invalid booleans or discriminants. | Assumption A2 covers foreign callers. |
| 6 | Non-blocking | 9.2 | `minimum` and `maximum` were ambiguous for floats. | NaN, signed zero and equality are specified. |
| 7 | Non-blocking | 3.2.1, 6.5 | `take` capture of a parameter was unspecified. | Parameters may be taken. A loan of a copyable value is captured as a copy, and a loan of anything else is H0421. |
| 8 | Non-blocking | 9.4 | The printed text of composite and built-in types was undefined. | Specified, including floats and the `debug` form; existing outputs follow it. |
| 9 | Non-blocking | 3.1, 3.7, A.2 | Imports could not be conditional. | `pragma when` may precede an import line, in the grammar, the prose and the validator, with a test. |
| 10 | Non-blocking | 8.10 | The naming rule did not produce `x86_64-apple-watchos-sim`. | The exception is stated. |
| 11 | Non-blocking | 9.20 | GPU transfers were not ordered against running kernels. | `upload` and `download` wait for every earlier launch. |

The strict rebuild passed: 324 pages, 152 code blocks validated, and 46 validator tests.

## Cycle 12

The environment did not let the reviewer write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 5 blocking and 18 non-blocking findings. The reviewer found no em dash, no other language named, no forbidden wording, canonical spellings throughout, valid indentation, every library name and diagnostic code defined, a dependency diagram that matches its table, correct target totals, and confirmed every external claim it checked.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 5.10.3, 6.12, 9.17 | Checked stores through registers that make hardware access memory, such as DMA, could corrupt memory. | The obligation of creating a register excludes every register whose writes can make the device or processor access memory, change protection or the vector table, or start a core. Those are written with unchecked volatile stores. |
| 2 | Blocking | 4.8, 5.4, 5.5, R5 | Range indexes had no defined loan or overlap, so two editviews could share an element. | A range index is a place made of its elements, and slicing an editview re-lends it. Indexed places overlap unless both index sets are constant and disjoint. A rejected worked example was added. |
| 3 | Blocking | 6.12, 9.11, B.2 | Atomics emulated by disabling interrupts were unsound once another core runs. | Starting another core requires every atomic width used to be native, stated in all three places. |
| 4 | Blocking | 4.17, 9.27 | `0 until 100` was typed as a range of `integer` where a range of `unsignedinteger` was expected. | A range takes its bounds' type from an expected `range of T`. |
| 5 | Blocking | 9.7 | A sample applied `==` to the `order` enumeration. | It uses `is less`. |
| 6 | Non-blocking | 8.5 | The check report omitted the overflow check of the worked example. | Added, with the corrected total. |
| 7 | Non-blocking | 1.3, 5.12.19 | Output blocks mixed standard error into standard output. | A separate Standard error block kind holds the trap report. |
| 8 | Non-blocking | 6.6 | Overload selection was undefined for literal first arguments. | The literal takes its default type for selection, and no match is H0301. |
| 9 | Non-blocking | 9.2 | Six member signatures lacked `where T is type`. | Added. |
| 10 | Non-blocking | 6.10 | `foreignfunction` was never defined. | Its type, conversion, representation, optional form and unchecked obligation are defined. |
| 11 | Non-blocking | 6.7 | Storage referred to by compile-time results was not said to be static. | All of it becomes static data. |
| 12 | Non-blocking | 5.10.1, 6.12 | Assembly output operands could change flow-fact terms unseen. | Naming a local in an output operand removes its facts. |
| 13 | Non-blocking | 5.11 | The audit hash missed functions that maintain private invariants. | It covers the whole module. |
| 14 | Non-blocking | 5.11, 6.10 | Asynchronous foreign callers, such as signal handlers, had no obligation. | Converting a function to `foreignfunction` carries the obligation, listed in 5.11. |
| 15 | Non-blocking | 2.4 | Field words inside examples and blank lines in outputs were ambiguous. | Field words count only at the body's indentation, and example and output fields span their indented lines. |
| 16 | Non-blocking | 9.5, 9.9, 9.21 | Constants lacked the required documentation. | Section 9.5 states their facts, and each module with constants has one validated example that uses them all; the build checks it. |
| 17 | Non-blocking | 8.2 | The output of `--emit library` was unspecified. | A static archive, named per target, with its exported symbols stated. |
| 18 | Non-blocking | 8.4, 9.5 | Examples were run on targets where their functions are unavailable. | They run only where every function they call is available. |
| 19 | Non-blocking | 5.7 | The allocation cost omitted the alignment round-up. | Added. |
| 20 | Non-blocking | 4.9 | Character ranges could yield surrogate code points. | They skip U+D800 to U+DFFF. |
| 21 | Non-blocking | 5.10.1 | The facts of `==`, `!=` and `match` were undefined. | Each is defined exactly. |
| 22 | Non-blocking | 8.13, A.1 | H0004 omitted a case, and the escape grammar allowed any number of digits. | Both aligned with the prose. |
| 23 | Non-blocking | 9 | About 15 signatures broke inside type-argument lists. | The line breaker never splits a list after `of`; a search of the rendered text found no split. |

The strict rebuild passed: 327 pages, 157 code blocks validated, and 46 validator tests.

## Cycle 13

The reviewer stopped once on a usage limit and was resumed with the same two files after the limit reset. The environment did not let it write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 5 blocking and 14 non-blocking findings. The reviewer found no dash characters, valid sample layout with no overflowing lines, every library name and diagnostic code defined, complete library entries, the documented matrix corrections only, no forbidden content, canonical spellings, the required visuals, and confirmed every external claim it checked.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 5.6, 5.8, 6.2 | A cleanup function could store through an edit loan in the destroyed value, outside R6, leaving a use after free. | Every destruction of a value with a cleanup function is a call of it in `edit` mode under the call rules, R6 included, at every destruction point. A rejected worked example was added. |
| 2 | Blocking | 4.17, 5.4 | Binding a call that returns a loan was read as copying the referent, which invalidated four samples. | Only a named place reached through a loan is copied; any other initializer of loan type binds the loan. |
| 3 | Blocking | 3.7, 6.6, 6.12 | Feature-gated and interrupt or kernel functions could be called implicitly through interfaces, cleanup or `create`. | They may not satisfy requirements or be cleanup or `create` functions (H0704, H0810). A feature test is defined as features joined only by `and`, and the pragma groups were corrected. |
| 4 | Blocking | 1.2, 3.7, 5.2, 5.11, 6.10 | `pragma library` and foreign declarations escaped the audit boundary. | Foreign declarations, with their `pragma library`, are audited unchecked constructs that `deny` rejects (H0802). A checked program contains none, and A2 covers all linked code, including initializers and replaced symbols. |
| 5 | Blocking | 2.9.5 | Whether interpolation into a writer allocated in the region, and so had a region check, was an optional compiler choice. | Direct formatting is mandatory in the stated cases. |
| 6 | Non-blocking | 9.11 | Invalid failure orderings of `compareexchange` were undefined. | Valid orderings are listed, and the others trap with T0007. |
| 7 | Non-blocking | 7.1, 7.9, 11.6 | The linker descriptions disagreed for Cygwin, illumos and Solaris. | The figure and the table agree with the CI chapter. |
| 8 | Non-blocking | 6.12 | A UEFI entry could not return a status. | It may return `unsignedinteger`. |
| 9 | Non-blocking | 6.3, 9.24 | The scope of H0307 was unclear, and an example dropped its outcome. | Every bound outcome must be used, and the example tests it. |
| 10 | Non-blocking | 4.16, 6.8, 9.10 | The owning dynamic box was described inconsistently. | It is a form of its own with stated functions and a stated anchoring rule. |
| 11 | Non-blocking | 9.17 | `criticalsection` could not be implemented under R7. | Its signature declares `from body`. |
| 12 | Non-blocking | 2.3, 2.4, A.1 | The word `comment` in documentation text would start a comment. | Documentation bodies are set aside before comments are removed. |
| 13 | Non-blocking | 5.1 | Statement 4 omitted validity invariants the document relies on. | Non-zero pointers, integer extension bits and valid dynamic and function values were added. |
| 14 | Non-blocking | 8.9 | New profiles had undefined defaults. | They start from `release`. |
| 15 | Non-blocking | 5.2, 5.11, 8.9 | Replacement linker scripts and start-up code were not audited. | They are listed in the audit report and covered by A1. |
| 16 | Non-blocking | Glossary | "editing closure" disagreed with 6.5. | Aligned. |
| 17 | Non-blocking | 6.13 | T0007 did not cover library preconditions. | It does. |
| 18 | Non-blocking | 1.5, 5.7 | Lazy regions for foreign threads were an unrecorded tradeoff. | Recorded. |
| 19 | Non-blocking | 1.5, 9.1 | Gaps in the hosted modules and the UTF-8 tradeoff were unstated. | 9.1 names what is reached through foreign declarations, and 1.5 records the UTF-8 tradeoff. |

The strict rebuild passed: 328 pages, 161 code blocks validated, and 46 validator tests.

## Cycle 14

The reviewer stopped once on a usage limit and was resumed with the same two files after the limit reset. The environment did not let it write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 3 blocking and 8 non-blocking findings. The reviewer found no em dash, no forbidden content, a target matrix that matches the supplied one apart from the documented corrections, correct totals, every diagnostic code defined and used, correct line and column numbers in the worked examples, and confirmed every external claim it checked.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 5.6, 6.6, 9.4 | A function without a `from` clause satisfied a requirement with one, so generic code could keep a fresh value past its owner. | `from` clauses must agree in both directions: a requirement with a clause needs a conforming function with one, and a requirement without a clause needs a function without one (H0308). A script checked every library conformance, and `filesystem.consume` gained `from listing`. A rejected worked example with its accepted version was added. |
| 2 | Blocking | 6.13, 9.17 | A trap handler could re-enable interrupts, letting maskable interrupts overflow the trap stack's reserve, and the position of the trap-stack limit was stated two ways. | H0811 rejects a handler whose calls can reach `enableinterrupts` or `restoreinterrupts`, and the limit lies a reserve above the trap stack's real end. |
| 3 | Blocking | 4.3 | Type checking was said to depend on the address width in only two ways. | Every width-dependent check is listed: literals, compile-time values and `staticassert`, reinterpretation sizes, padding and plainness, and types computed from sizes. |
| 4 | Non-blocking | Glossary | "checked program" omitted foreign declarations. | Aligned with 1.2. |
| 5 | Non-blocking | 3.4.3, 8.13 | The receiver exemption from the `edit` marker was not stated where the marker is required. | Stated in 3.4.3 and in H0414. |
| 6 | Non-blocking | 1.5 | Two conflict rows described the winning goal's protection instead of how the lower goal is served. | Both rows name the winner and the service to the lower goal. |
| 7 | Non-blocking | 6.5 | Recursion of nested functions was unspecified. | A nested function is in scope only after its declaration and not in its own body, so nested functions are not recursive. A scan found no sample that relied on it. |
| 8 | Non-blocking | 9.6 | Pool generations could wrap. | 64-bit, and a slot at the largest generation is retired. |
| 9 | Non-blocking | 5.6, 5.11 | A user container holding T behind untyped pointers derived wrong properties. | Its unchecked code must add a component that mentions T, an obligation stated in 5.11. |
| 10 | Non-blocking | 9.16 | `unescape` was unspecified for invalid escapes and lone surrogates. | Both become U+FFFD. |
| 11 | Non-blocking | 5.11, 8.5, 8.9 | The audit report had no canonical format, so audit hashes could differ between compilers. | The report's byte format and the `audit` hash are defined exactly. |

The strict rebuild passed: 332 pages, 165 code blocks validated, and 46 validator tests.

## Cycle 15

The reviewer stopped once on a usage limit and was resumed with the same two files after the limit reset. The environment did not let it write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 4 blocking and 8 non-blocking findings. The reviewer found no dash characters, no forbidden content, aliases only in their table, every diagnostic code defined, correct line and column numbers in all 22 worked examples, correct target totals, and confirmed every external claim it checked.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 5.6, R7, 9.17 | `criticalsection` declared `from body`, which drops the region anchor of a fresh result that the body returns. | The clause was removed. The rule for results without a clause counts a parameter bounded by a function type as containing the type parameters its result mentions, so the result carries the callable's anchors and the caller's region. |
| 2 | Blocking | 5.10.1 | The facts of `and` and `or` could be read as surviving a later operand that changes a term. | The facts follow the evaluation order: a later operand's removals also remove the earlier operand's facts. A rejected worked example was added. |
| 3 | Blocking | 1.5, 9.1, 9.23 to 9.26 | The hosted library lacked file seeking, truncation and permissions, child process pipes, environment and directory, a buffered writer, poller changes, and socket shutdown and timeouts. | Checked APIs were added, each with full entries and examples: `seek`, `position`, `truncate`, `setreadonly` and `setmode`; `spawnwith` with `spawnoptions` and the `take` stream functions; `bufferedwriter`; `modify` and `unwatch`, with level-triggered readiness stated; and `shutdown` and `settimeouts`. |
| 4 | Blocking | 1.2 | "This specification never leaves behaviour undefined" overstated the guarantee. | Replaced by the statement that is true under the assumptions of 5.2. |
| 5 | Non-blocking | 1.5, 9.24, 9.26 | Names and values that are not valid UTF-8 could be used only through foreign code. | Byte forms were added: `openraw`, `rawname`, `rawarguments` and `rawenvironment`, cited in 1.5. |
| 6 | Non-blocking | 3.4.2 | The other prelude properties and method calls with type arguments were undefined in 3.4.2. | Both defined. |
| 7 | Non-blocking | 3.4.3 | `read place` as an argument was not described. | Described. |
| 8 | Non-blocking | 1.5, 5.10.2 | `checked` and `saturating` were said to need no check. | They need no trap check, and their costs are stated. |
| 9 | Non-blocking | 5.11, 8.5 | Report fields could be ambiguous, versions were undefined for commit selections, and the hash missed code that reasons rely on in other modules. | Every field is escaped, the version is defined for every selection, and the hash covers the whole package. |
| 10 | Non-blocking | 6.2 | Destruction of module-level values at exit was unspecified. | They are never destroyed. |
| 11 | Non-blocking | 4.21.2, 5.5, 8.13 | H0412 disagreed with the layout table, and passing packed fields was unspecified. | Aligned, and copyable values of such fields are passed as copies. |
| 12 | Non-blocking | 8.4 | Examples that read standard input could block. | Tests and examples run with standard input at its end. |

The strict rebuild passed: 339 pages, 169 code blocks validated, and 46 validator tests.

## Cycle 16

The reviewer stopped twice on usage limits, once on the five-hour limit and once on the weekly limit, and was resumed with the same two files after each reset. The environment did not let it write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 2 blocking and 6 non-blocking findings. The reviewer found no dash characters and no forbidden content, matched all 118 target identifiers apart from the two documented corrections, found the status totals consistent, checked the stated output of every example of the prelude and 16 library modules by hand, and confirmed every external claim it checked.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 1.5, 5.7, 7.11, B | The conflict row for regions on threads that foreign code created let G6 win over G1: the runtime created a region on the first fresh value, an implicit allocation with work at thread exit, reachable even from signal handlers. | G1 wins. Such a thread has no region and an allocation on it traps with `T0005`. The new `pragma region n` gives a function a region of n bytes in its own stack frame for the duration of each call, which serves callbacks and handlers at a stated cost of two loads and four stores per call. |
| 2 | Blocking | 5.7, 6.12, 7.5, B | Region use in interrupt and signal handlers relied on an order of top updates that the optimizer is free to change. | No handler allocates in the region of the code it interrupts. Handler code, an interrupt handler without `pragma region` and what it calls directly, may neither allocate in the region nor call through function or `dynamic` values (`H0408`), and asynchronous foreign callbacks carry the same rule in their obligation. A handler with `pragma region` saves and restores the top and the limit exactly, so the interrupted code needs no fence, ordering or masking. I3, the soundness outline and Appendix B were updated. |
| 3 | Non-blocking | 5.7, 5.10.2, 9.2 | The limit comparison could wrap around for a huge size. | The test compares the padding and the size with the limit minus the top, which cannot wrap, and the cost and the `regionview` entry say so. |
| 4 | Non-blocking | 8.5, 8.11, 8.12 | The content hash and the lockfile were not specified to the byte. | The hash input is defined exactly, with git blob bytes for git packages, no file modes, `H1008` for symbolic links and paths that are not UTF-8, and a test vector computed two independent ways. Vendored folders get a `.gitattributes` that turns off git's conversions. The lockfile has a field table, a form for path dependencies and one canonical text. |
| 5 | Non-blocking | 9.2, 9.19, 9.23 | Four examples wrote to standard error without showing it, and the log line format was undefined. | Each shows a Standard error block, and the log line format is defined. |
| 6 | Non-blocking | 10.2 | `binary_size` measured a stripped executable with debug information. | It measures each executable as built and after `llvm-strip --strip-all`, with section sizes from `llvm-size -A`. |
| 7 | Non-blocking | 10.2, 7.11 | `peak_memory_usage` relied on an undefined region high-water report. | Removed; the resident set size already includes the touched region pages. |
| 8 | Non-blocking | 9.14 | Randomness sources were missing for illumos, Solaris, Cygwin and Emscripten, and WASI versions were not separated. | Every hosted system has its source, WASI 0.1, 0.2 and 0.3 are given separately, and the request limits of `getentropy` and Solaris `getrandom` and the short reads of WASI 0.3 are handled. |

The strict rebuild passed: 342 pages, 172 code blocks validated, and 46 validator tests.

## Cycle 17

The environment did not let the reviewer write its report into the review folder, so it returned the report as its answer. The author's session was restarted once while the fixes were in progress and continued from the saved working tree.

**Verdict:** no sign-off, with 4 blocking and 12 non-blocking findings. The reviewer found no dash characters and no forbidden content, rebuilt the indentation of all 1,423 code blocks from glyph positions, recomputed the content-hash test vector and the target totals, found every pragma and diagnostic code defined, and confirmed every external claim it checked.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 9.26, 1.3, B.1 | Two fields of `spawnoptions` were printed without indentation, so the printed signature was not valid Huros although the source was. | The cause was the build's HTML parser, which collapses whitespace between two tags everywhere except inside `pre` elements, so any signature line after a line ending in a highlighted word lost its indentation. Signatures are now `pre` elements, and the build fails unless the text of every signature box in the typeset document equals the text it validated; 1.3 and B.1 state this check. |
| 2 | Blocking | 4.18, 2.9.1 | The fallback of `else`, parameter and field defaults, enumeration values and the operand of `fail` had no expected type, which made several samples ill-typed. | Rule 2 lists these positions and tuple literal elements, with an example. |
| 3 | Blocking | 6.12, 6.13, 9.11, 7.4, 7.10, B.1 | The rules for handler code, kernel code, BPF programs, trap handlers and emulated atomics need facts about everything a function reaches, which the modular analysis did not provide. | Effect summaries are defined, computed per package and carried in interface files. Stack bounds are computed after code generation, where the compiler now produces the final code itself on freestanding and BPF targets; B.1 records both. |
| 4 | Blocking | 6.10, 5.11, 6.12, 9.20 | No construct could call code at a run-time address, which the gpu module, the UEFI harness and BPF helpers need. | `foreignfunction of S.fromaddress` and calls of `foreignfunction` values are unchecked operations listed in 5.11, system-layout structures may hold such fields, and a UEFI console call is shown. BPF helper calls and map declarations are specified, and the gpu module states how it loads the driver. |
| 5 | Non-blocking | 3.3.1 | H0307 literally rejected calls of result type `never` as statements. | Excluded. |
| 6 | Non-blocking | 5.3 | The originality sentence undercut G5. | The four mechanisms that differ in substance are named. |
| 7 | Non-blocking | 3.3.1, 1.5 | Assignment through a loan and rebinding of views look alike. | Recorded as a G3 against G6 trade-off with its justification. |
| 8 | Non-blocking | 6.12 | Cortex-M processors ran Huros code on one core. | Boards whose cores can read their number from a register keep an array of per-core blocks, at one load per access. |
| 9 | Non-blocking | 4.16, 4.19 | No coercion produced `editdynamic of I`. | An edit loan coerces to it. |
| 10 | Non-blocking | 4.15 | Integer vector division, remainder, negation and shifts were unspecified. | Each is defined or rejected (`H0312`). |
| 11 | Non-blocking | 9.4, 9.13 | Optionals were hashable without a feed. | The feed and its bytes are defined. |
| 12 | Non-blocking | 9.1, 9.19, 9.24, 9.26 | WASI behaviour of functions without an interface there was undefined. | Each is stated, with the examples guarded by the availability lines. |
| 13 | Non-blocking | 8.12 | The lockfile example omitted three of the manifest's dependencies. | It lists all six, in the canonical order. |
| 14 | Non-blocking | 7.12, B.1 | Unpinned linkers for Cygwin, illumos and Solaris were unstated inputs to reproducibility. | Stated and recorded. |
| 15 | Non-blocking | 5.2 | No assumption covered the processor's features. | A3 covers them, and no start-up check exists. |
| 16 | Non-blocking | 1.2, 3.7, 3.4.2 | Pragma scopes disagreed with the assumption pragma definition, and a sentence about properties was wrong. | Aligned and reworded. |

The strict rebuild passed: 346 pages, 173 code blocks validated, and 46 validator tests. The build's lint caught one forbidden language name in a new sentence, which was reworded before the final build.

## Cycle 18

The environment did not let the reviewer write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 1 blocking and 13 non-blocking findings. The reviewer found no dash characters and no forbidden content, all 425 exported library names flatlowercase, the grammar closed, every diagnostic code defined and used, every library entry complete, every recomputed output correct, including the content hash, the check values and the layout figures, and confirmed every external claim it checked.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 3.3.4, 3.3.5, 6.4 | A guarded case counted toward exhaustiveness, so a function could fall off its end when the guard was false. | Only unguarded cases count, a match over other subject types needs `else`, every accepted match runs one of its blocks, and the subject lists agree. |
| 2 | Non-blocking | 6.4 | Whether bindings move before a guard runs was unstated. | A guard sees read loans; parts move only once it holds. |
| 3 | Non-blocking | 3.3.3, 5.10.1 | Where `continue` goes in a `repeat` loop was unstated. | To the `until` condition, whose names must be initialized at every `continue` (`H0501`); the loop-head rule covers `repeat`. |
| 4 | Non-blocking | A.1, 2.3 | `documentation` inside a comment body was claimed as documentation. | One scan from the top; inside either body neither word begins anything. The validator already worked this way. |
| 5 | Non-blocking | 4.20, 9.2 | The remainder of the signed minimum divided by -1 was unspecified. | It is 0 in plain code and in all three forms, with the code generator testing for -1. |
| 6 | Non-blocking | 6.6, 3.4.2 | Same-named functions whose first parameters can match one argument, and the method lookup fallback, were undefined. | Such pairs are `H0205`; method lookup stays in the type's module when it declares the name. |
| 7 | Non-blocking | 6.6 | An unrestricted type parameter passed to a restricted one was not covered. | `H0301` at the generic declaration unless the parameter is restricted or bounded by `copyable`. |
| 8 | Non-blocking | 6.3 | The wording let a function with a `from` clause report a fresh error. | Reworded to match 5.6 and `H0415`. |
| 9 | Non-blocking | 2.9.5, 9.4 | The text of floating-point values was not exact. | Shortest digits, the switch to exponent form outside exponents -5 to 16, and the forms of `scientific`, `precision` and `fixed` are defined; no example output changed. |
| 10 | Non-blocking | 2.9.5, 9.4 | Direct formatting with right or centred alignment conflicted with collecting text in the region. | Prelude-formatted holes are measured without the region, using a stack buffer sized at compile time. |
| 11 | Non-blocking | 6.10, 4.21.3 | `optional of foreignfunction of S` was missing from two lists. | Added to both. |
| 12 | Non-blocking | 7.1, 7.4, 7.10 | Interface files were written before effect summaries existed. | Summaries are added after specialization, the figure shows both steps, and the recompilation claim is qualified. |
| 13 | Non-blocking | 8.1 | Not every command takes a source. | Each command's argument is stated. |
| 14 | Non-blocking | 9.26 | Windows batch files run through the command interpreter, which reinterprets arguments. | Arguments are quoted for the standard parser, batch files are refused with `invalidinput`, and the safety claim says so. |

The strict rebuild passed: 349 pages, 173 code blocks validated, and 46 validator tests.

## Cycle 19

The reviewer stopped once on a usage limit and was resumed with the same two files after the limit reset. The environment did not let it write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 2 blocking and 6 non-blocking findings. The reviewer found no dash characters, no forbidden content, every diagnostic code defined and used, 49 keywords as stated, all 407 exported names flatlowercase, the content hash and the target totals correct, every worked example's line and column correct, and confirmed every external claim it checked.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 4.18, 9.17, 9.18, 9.27 | Type parameters that occur only in another type parameter's function-type bound, such as the result of `threads.spawn`, were never inferred. | Once a type parameter bounded by a function type is determined, its bound is matched against the callable's signature, before skipped arguments are typed. |
| 2 | Blocking | 6.6, 9.4, 9.13 | The overloading rule of cycle 18 forbade pairs that the library declares, such as `feed` for `integer` and for `optional of integer`. | Only unifiable first parameters are forbidden; a call selects an exact match first and otherwise the one function its argument reaches by a coercion. |
| 3 | Non-blocking | 5.7, 6.2, 7.4 | The order of destruction and region release was unstated. | Deferred statements, then destruction, then release, for blocks and for statements' temporaries. |
| 4 | Non-blocking | 7.5, 5.11 | Default symbol names were unspecified. | Names begin with `_H` and encode package, module, name and type arguments; identical specializations are merged as link-once definitions. |
| 5 | Non-blocking | 5.7, 7.5, 1.5, B.1 | Region costs assumed plain thread-local access. | Apple targets add one call per function; Android targets require API level 29, with native thread-local storage; B.1 records both. |
| 6 | Non-blocking | 6.3, 4.18, 7.11, H0323 | The signature and exit status of `main` were unspecified. | No parameters, result `nothing`, optional `fails`; status 0 on return; other signatures are `H0323`. |
| 7 | Non-blocking | 3.4.2 | The list of unmarked modes was incomplete. | Limited to call arguments, with the other unmarked loans listed. |
| 8 | Non-blocking | 9.4 | `pragma assume` was said to assert properties it cannot. | Only `sendable` and `shareable` can be asserted. |

The strict rebuild passed: 349 pages, 173 code blocks validated, and 46 validator tests. The build's lint caught a type parameter name in prose that reads as a language name, which was put in code form before the final build.

## Cycle 20

The reviewer stopped once on a usage limit and was resumed with the same two files after the limit reset. The environment did not let it write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 3 blocking and 5 non-blocking findings. Two blocking findings were holes in the safety argument, each with a short accepted program that read freed memory. The reviewer found no dash characters and no forbidden content, correct sample indentation, the content hash, check values and status totals correct, and confirmed every external claim it checked.

| # | Severity | Location | Finding | Resolution |
|---|---|---|---|---|
| 1 | Blocking | 5.5, 5.6, 5.8, glossary | A value moved out of a `take` parameter into a local carried only a symbolic anchor, which gave no root, so a loan of a local could be stored through an edit loan it held into the caller's place. | A place reached through an edit loan, editview or `editdynamic` value whose anchors include the contents of a parameter or captured variable has the outer root, which R8 and R10 treat like a parameter. A rejected worked example and the soundness outline cover it. |
| 2 | Blocking | 5.6, 5.8, 6.5 | An owned closure capture counted as a local for stores, so it could keep a loan of one call's locals for the next call. | An owned capture counts as a captured variable for what may be stored into it and as a local for what may refer to it, and it is used at every exit. A rejected worked example shows the case. |
| 3 | Blocking | 5.7, 5.1, 9.2 | A zero-byte allocation on a thread without a region handed out address 0. | Such a thread's top and limit are 4096, so a zero-byte allocation receives a non-zero address and any other allocation traps; every zero-byte allocation hands out a non-zero top. |
| 4 | Non-blocking | 6.8, 9.11, B.2 | BPF has no 8-bit or 16-bit atomics and no atomic minimum or maximum. | Recorded as verified, and those are `H0207` on BPF. |
| 5 | Non-blocking | 2.5, 8.13 | W0205 fired on parameters, locals and conformance functions. | It covers only module-level declarations that hide a prelude function, type or constant other than an interface member. |
| 6 | Non-blocking | 1.7, 4.18, 6.3 | `main`'s result type was both inferred and never inferred. | It is inferred by rule 6 and must be `nothing`. |
| 7 | Non-blocking | 8.5 | The report sample showed a check that the example's pragma makes an error. | The sample uses the version without the pragma, with its line numbers. |
| 8 | Non-blocking | 9.13 | `feed` listed two of its integer functions. | The family for every integer type is stated. |

The strict rebuild passed: 354 pages, 181 code blocks validated, and 46 validator tests.

## Cycle 21

The reviewer stopped once on a usage limit and was resumed with the same two files after the limit reset. The environment did not let it write its report into the review folder, so it returned the report as its answer.

**Verdict:** no sign-off, with 1 blocking and 11 non-blocking findings. The reviewer could not construct a program that breaks the safety guarantee, and listed the attempts it made: thread groups across scopes, cleanup functions, values received by ownership, two-phase loans, the special layouts, `plain`, region values, handler code, closures, exclusive type arguments, derived thread properties, module-level state, emulated atomics, GPU outputs and guard types. It found no dash characters, no forbidden content, every diagnostic code defined and used, every library entry complete, the content hash, check values and target totals correct, every worked example's line and column correct, and confirmed every external claim it checked.

The review loop pauses after this cycle at the author's direction, so that Huros can be implemented from the specification first. The findings below are open; they are resolved before the review cycles resume with cycle 22, and before the implementation of the parts they touch.

| # | Severity | Location | Finding | Status |
|---|---|---|---|---|
| 1 | Blocking | 9.24, 1.5 | The filesystem module both rejects names that are not valid UTF-8 with `invalidinput` and reports them with U+FFFD in `name` and the exact bytes in `rawname`; 1.5 relies on the second. | Open. Keep the second behaviour everywhere, delete the `invalidinput` statements, and add a Linux example that opens an entry through `rawname` and `openraw`. |
| 2 | Non-blocking | 9.28 | The sync introduction states a shareability rule that is false for `readwritelock` and the guards. | Open. Refer to the table of 6.8. |
| 3 | Non-blocking | 4.12 | "Interrupt and kernel functions never become values" contradicts `hardware.handler`. | Open. |
| 4 | Non-blocking | 3.4.2 | The list of unmarked arguments is false for read-mode and copied arguments. | Open. Limit it to edit loans and moves. |
| 5 | Non-blocking | 4.13, 4.18, 6.6 | The meaning of assignment, binding and markers on places whose type is a type parameter instantiated with a loan type is unstated. | Open. State it, with an example. |
| 6 | Non-blocking | 4.18, 7.10 | Interface files omit non-exported declarations that exported generic or inline bodies reach, the inlining mark is undefined, and rule 8 is false for them. | Open. |
| 7 | Non-blocking | 8.11 | Dependency resolution is defined circularly. | Open. Define it as a monotone fixed point with its algorithm and termination. |
| 8 | Non-blocking | 8.9, 8.11, 8.12 | A path dependency inside a package fetched from git is undefined. | Open. Resolve it inside the same repository and commit. |
| 9 | Non-blocking | 2.4, 8.4 | How a documentation example of a user package is compiled is undefined. | Open. |
| 10 | Non-blocking | B | Several external claims lack rows: OpenBSD system-call pinning, BPF helper numbers and the BTF map layout, the UEFI conventions, the Cortex-M exception frame, the `getentropy` and Solaris `getrandom` limits, and level-triggered readiness on event ports. | Open. |
| 11 | Non-blocking | 7.5 | The `_H` symbol encoding is unspecified, and system libraries export names such as `_HUGE`. | Open. Specify a grammar that puts a digit after `_H`, and record the claim in B. |
| 12 | Non-blocking | 7.11, 9.23, 9.25 | A write to a closed pipe or socket raises SIGPIPE, which ends a POSIX process instead of reporting `brokenpipe`. | Open. Ignore the signal in the start-up glue, suppress it on sockets, and restore the default in children. |
