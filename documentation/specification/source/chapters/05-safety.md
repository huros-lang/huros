# Memory safety {#safety}

This chapter defines what Huros guarantees, the mechanism that delivers the guarantee, and what the guarantee does not cover. The rules are stated so that a compiler can implement them exactly; the examples in [Section 5.12](#safety-examples){.xref} show accepted and rejected programs with the diagnostics a conforming compiler produces.

## The guarantee {#safety-guarantee}

Let P be a program accepted by a conforming compiler. Under the assumptions of [Section 5.2](#safety-boundary){.xref}, every execution of P on a conforming target satisfies the following statements.

1. **Spatial safety.** Every memory access reads or writes storage within the bounds of a live object, using a type the object was stored with or, for an overlay field or a reinterpretation between plain types, any plain type of the accessed size, every bit pattern of which is a valid value ([Section 5.11](#unchecked){.xref}).
2. **Temporal safety.** No access goes through a loan, view, `string`, closure or `dynamic` value after the storage it refers to has been destroyed, moved from, released, or reused.
3. **Initialization.** No read observes storage that has not been initialized.
4. **Validity.** Every value of type `boolean`, `character`, an enumeration, a loan, a view, an editview or `string` has a valid representation, and every `string` holds valid UTF-8. Every pointer is non-zero; the bits beyond the width of an integer type of another width agree with its value ([Section 4.2](#primitive-types){.xref}); and every `dynamic`, `editdynamic` and erased function value holds the addresses of a live value and of the table or code that belongs to it.
5. **Exclusivity.** While an edit loan of a place is live, the place is accessed only through that loan. While a read loan of a place is live, the place is not modified, except through types that synchronize or confine their own mutation (atomics, locks, cells).
6. **Data-race freedom.** No two threads access the same memory location concurrently unless both accesses are atomic or both are reads.
7. **Single destruction.** Every owned value is destroyed at most once.
8. **Defined behaviour.** Every operation either has the result this specification defines or stops the program with a trap at that operation ([Section 6.13](#traps){.xref}). No operation has undefined behaviour.

Statements 1 to 7 are the memory safety property. Statement 8 is what makes them hold for every program rather than only for programs without mistakes: an index that is out of range, an overflow or an exhausted region stops the program at a defined point instead of corrupting memory. (G2)

## Boundary of the guarantee {#safety-boundary}

The guarantee rests on four assumptions.

- **A1.** Every `unchecked` block, `unchecked` function and assumption pragma in P and its dependencies, including the standard library, meets the obligations of the operations it performs, and every linker script and start-up code that replaces the support package's describes the board and starts the program as the support package's would ([Section 5.11](#unchecked){.xref}). The audit report lists every one of them, so the assumption is a finite, enumerable list of code locations.
- **A2.** Foreign code behaves as its declarations state and does not violate the guarantee on its own: code called through `foreign` declarations, and all other code in the libraries the program links, including their initializers and any symbols they define that the runtime or the system uses. In particular, a thread that foreign code creates and that calls into Huros has a stack that ends in a guard region, as the threads that the operating system creates by default do, and foreign code that calls a Huros function, through `pragma linkname` or a `foreignfunction` value, passes valid values of its parameter types, such as 0 or 1 for a `boolean` and a declared discriminant for an enumeration.
- **A3.** The compiler, the linker, the runtime support library and the processor behave as specified, and the processor implements every instruction set feature that the target's baseline and the `--cpu` option of the build select. Nothing checks this at start-up; a program that may run on processors without an optional feature tests it with `simd.supports` and uses `pragma targetfeature` functions only under that test ([Section 6.12](#hardware){.xref}).
- **A4.** The operating system honours its documented interface, including memory protection.

The guarantee does not cover:

- memory leaks, for example a cycle of `memory.shared` references or a value passed to `memory.forget`;
- deadlocks, livelocks and starvation;
- logic errors, including the use of a pool handle with a pool other than the one that issued it, which yields a valid but unintended element or none;
- resource exhaustion, which ends the program with a trap (stack, result region, a trapping allocator) or is reported as an error (a fallible allocator);
- timing and other side channels.

**Stack exhaustion.** On hosted targets with memory protection the stack ends in a guard page and the compiler emits stack probes for frames larger than a page, so exhaustion is a trap (`T0006`) at no cost to functions with small frames. WebAssembly linear memory has no page protection, so on WebAssembly targets, as on freestanding targets without a guard region, every function with a frame compares the stack pointer with the thread's stack limit on entry and traps if the frame does not fit. `pragma stackcheck off` removes the comparison for one function; it is an unchecked assertion that the stack is large enough and is listed in the audit report. (G1, G2)

## Model overview {#model-overview}

Huros obtains the guarantee with no garbage collector, no reference counts and no run-time ownership data. Four of the mechanisms below differ from the conventional ones in what they do, not only in how they are written: anchor sets, with one anchor per structure value and `from` clauses that name parameters in place of lifetime parameters; result regions whose storage owners the compiler infers, bounded by the loop rule; flow facts whose rules are fixed, so every compiler proves the same accesses and `pragma checks forbid` can require that a check is gone; and destruction placed statically after conditional moves, without run-time flags. The others combine known techniques. The third column states, for each, why the obvious conventional mechanism was not used. (G5)

| Mechanism | Problem it solves | Conventional approach and why it was rejected |
|---|---|---|
| **Access modes** `read`, `edit`, `take`, with `edit` and `move` written at the call site ([Section 5.5](#loans){.xref}) | Stating whether a function may modify or keep what it is given | Reference types with lifetime parameters make every signature that relates two references carry abstract lifetime names, which every writer and reader of such a signature must learn (G3). Reference counting pays for every copy and cannot express exclusive access (G1). Parameter-passing modes alone, which say whether a callee reads, updates or consumes an argument, cannot say how long a returned value depends on the arguments; Huros adds anchors, which the compiler infers, and `from` clauses on the signatures that return loans. |
| **Anchors** and the `from` clause, which names parameters ([Section 5.6](#anchors){.xref}) | Functions that return views and loans into their arguments | Lifetime variables are rejected as above; forbidding returned views forces copies (G1). Naming a parameter that already exists adds no new concept. |
| **One anchor per structure value** | Parsers, cursors and other structures that hold views | Types parameterized by lifetimes are precise but add a second level of annotation. Huros accepts a small loss of precision: a structure holding views from two sources lives as long as the shorter-lived source. |
| **Result regions** ([Section 5.7](#result-regions){.xref}) | Returning text and arrays whose size is known only at run time | A heap allocation per result violates G1; caller-provided buffers force two-pass interfaces (G3); fixed-capacity results truncate or fail. A plain secondary stack per thread, released when the allocating function returns, cannot hold a value that its caller keeps; Huros adds owners, inferred from where each value is stored, so that storage lives until its owner ends, and the loop rule, which bounds the storage kept across iterations. |
| **Flow facts** and `pragma checks forbid` ([Section 5.10](#reconciliation){.xref}) | Proving indices and arithmetic safe at no run-time cost, and knowing that they were proved | Implicit checks that the optimizer removes only when it happens to prove them leave the programmer unable to know or require that a check is gone (G1). Dependent types make the programmer write proofs (G3). |
| **Static destruction placement** ([Section 5.4](#ownership){.xref}) | Deterministic cleanup after a value is moved on some paths | Run-time flags recording whether a value was moved are hidden bookkeeping (G1). |
| **Closures as anchored values** ([Section 6.5](#closures){.xref}) | Callbacks and structured parallelism | A separate thread-safety system for closures; in Huros the ordinary loan rules check them, so one rule set covers sequential and parallel code (G3). |
| **Unchecked blocks that state a reason**, with audit reports and dependency policy ([Section 5.11](#unchecked){.xref}) | Hardware access, allocators and foreign code | An unrestricted escape hatch with no required justification gives no way to enumerate or pin what was trusted. |

## Places, ownership and moves {#ownership}

A **[place]{.ix}** is a location that holds a value: a local variable or parameter, a field of a place, a tuple element of a place, an element or a range of elements of an array, view or editview place, or the referent of a loan. The element of an editview, and the referent of a loan, that a temporary holds is a place as well, so `readings.editelements()[0] = 8` assigns an element through the temporary editview, which lives until the end of the statement. Every value stored in a place is **owned** by that place, and every value has exactly one owner at a time.

Assignment, initialization and argument passing either **copy** or **move** a value. A value of a copyable type ([Section 4.6](#structure-types){.xref}) is copied. A value of any other type is moved, which leaves the source place **empty**. Moving out of a named place is written `move place`; a `return` statement and a temporary need no marker. Omitting a required marker is error `H0413`. Reading an empty place is error `H0401`. A value can be moved only out of a place the function owns: a local, a `take` parameter, a variable a closure captured by ownership, or a field or tuple element of one of these. A place reached through a loan, which includes every `read` and `edit` parameter and every variable captured by a loan, or through a view or an editview, belongs to someone else, so moving out of it is error `H0421`. A value may also not be moved out of an element of an array or view, or out of anything inside an element, since that would leave a hole the type cannot describe, nor out of a field of a value whose type has a cleanup function, since the cleanup function would see an incomplete value (`H0411`). `swap`, `replace` and `optional.takevalue` exchange values in these places instead. Moving out of a field of any other structure leaves the structure partially empty: it cannot be used as a whole until the field is assigned again, and only its remaining fields are destroyed.

A place is **destroyed** when its scope ends, when it is assigned a new value, or when its owner is destroyed. Destroying a value runs the `cleanup` function of its type, if any, and then destroys its fields in reverse declaration order. Local variables are destroyed in reverse order of declaration at the end of their block. Empty places are not destroyed.

Whether a place is full or empty is known at compile time at every program point. When a value is moved on some paths into a join point and not on others, the compiler destroys it at the end of each path on which it was not moved, immediately before the paths join, so no run-time flag is needed. A variable moved inside a loop body must be assigned again before the next iteration (`H0410`). (G1, G2)

## Loans {#loans}

A **[loan]{.ix}** is temporary access to a place. A read loan permits reading; an edit loan permits reading and modifying. Loans are created by passing an argument to a `read` or `edit` parameter, by `read place` and `edit place`, by `for` loops over their subject, by method receivers, and by closures that capture variables.

**Exclusivity rule.** At every program point, for every place, either any number of read loans of overlapping places are live, or exactly one edit loan is live and the place is accessed only through it. A loan is **live** from its creation to the last use of any value that depends on it ([Section 5.6](#anchors){.xref}); its lifetime is computed by the compiler and never written. (G2, G3)

**Overlap.** Two places overlap when one is a prefix of the other. Two different fields of one place do not overlap, except in a structure with the `overlay` layout, whose fields all overlap each other ([Section 4.20](#layout){.xref}). A range index `s[a until b]` or `s[a to b]` is a place made of the elements it selects, and the view or editview it gives is a loan of exactly those elements; slicing an editview re-lends it for them. Two indexed places of one place, each an element or a range, overlap unless both index sets are compile-time constants and disjoint, so `edit values[0]` and `edit values[1]` may be passed together, and so may `edit values[0 until 2]` and `edit values[2 until 4]`, while `edit values[i]` and `edit values[j]`, or `edit values[0 until 3]` and `edit values[2 until 4]`, may not ([Section 5.12](#example-ranges){.xref}); `swapelements`, `splitat` and `editsplitat` cover the dynamic cases. The referent of a loan overlaps the place the loan was taken from.

**Exclusive values.** An edit loan, an editview and an `editdynamic` value each grant access that no other value may grant at the same time. They are **exclusive values**: none of them is copyable, and neither is any type that contains one ([Section 4.6](#structure-types){.xref}).

**Calls.** All arguments of a call are evaluated first, from left to right. Each argument is then passed in one of the following ways.

- In `take` mode, the argument is moved into the callee, or copied when its type is copyable.
- In `read` mode, an argument of a copyable view, `string`, read loan, `dynamic` or erased function type is copied: the callee receives its addresses, and the call makes no loan of the place that held it. An exclusive value is not copied: it is moved, written `move place`, or **re-lent**, written `edit place`, which gives the callee an editview or edit loan of the same elements or referent for the duration of the call; a receiver of an exclusive type is re-lent without a marker. A copyable value read from a field of a `bits` structure, or from a field of a `packed` structure that could not be lent (`H0412`), is passed as a copy. Any other argument in `read` mode is passed by a read loan of its place.
- In `edit` mode, the argument is passed by an edit loan of its place.

The loans of a call are created after all arguments are evaluated, immediately before control enters the callee, and end when it returns unless the result depends on them. Two arguments of one call may not overlap if either is passed in `edit` mode or re-lent; this includes a view coerced from the same value (`H0404`).

**Mutability.** Assigning a place and taking an edit loan of it need a **mutable** place (`H0409`). A local declared with `variable`, an `edit` or `take` parameter, a parameter that received an exclusive value, and a variable captured for editing are mutable, and so are the fields and elements of a mutable place. The referent of an edit loan and the elements of an editview are mutable when the path that reaches the loan or editview starts at a local of the function, whatever its binding, at a temporary, or at one of the mutable parameters and captures above, and goes only through fields, elements, edit loans and editviews. A path through a read loan, a view, a `read`-mode parameter passed by a loan, or a variable captured for reading never gives a mutable place, even when it reaches an edit loan or editview: reading a value that holds an edit loan gives read access only.

**Roots.** The **[roots]{.ix data-term="root of a place"}** of a place are the locals, parameters and captured variables whose values a write to the place can change. A place that does not go through a loan or an editview has one root: the name it starts from. A place that goes through a loan or an editview v also has as roots the roots of the place of every loan in the anchor set of v ([Section 5.6](#anchors){.xref}). After `constant slot = edit holder`, the place `slot.label` therefore has the roots `slot` and `holder`; in the same way, a `for edit` loop variable, an editview and a loan returned by a function with a `from` clause are rooted in the places they were taken from. Some loans come from outside the function inside a value: the symbolic anchor **the contents of** a parameter or a captured variable ([Section 5.8](#formal-rules){.xref}) stands for whatever the caller, or the closure's creator, provided, which may include edit loans of its own places. A place that goes through an edit loan, an editview or an `editdynamic` value whose anchor set contains such a symbolic anchor therefore also has the **[outer root]{.ix}**, which stands for those places: it outlives everything the function creates, whichever local now holds the value, so a value moved out of a `take` parameter into a local still writes to the caller's places ([Section 5.12](#example-moved-writer){.xref}). Storing a value, and every other change of anchors, applies to all roots of a place (rules R6 and R8).

## Anchors and the from clause {#anchors}

An **[anchor]{.ix}** is something a value depends on for its validity. Every value has an **anchor set**, computed by the compiler:

- a loan's anchor set contains the loan itself;
- a view, `string`, `dynamic` value or erased function value has the anchors of the storage it refers to;
- a structure, tuple, array, optional or enumeration value has the union of the anchor sets of its components, which gives **one anchor per structure value**;
- a string literal, a module-level constant and a function declared at module level have only the **static** anchor, which is always valid;
- a value created in a result region has the anchor of that region ([Section 5.7](#result-regions){.xref}).

A type whose values can have anchors other than static is an **anchored** type: loans, views, editviews, `string`, `dynamic` values, function values, a `pointer of T` whose T is anchored, and every type with an anchored component. Every library type that stores values of a type argument, directly or behind pointers or system handles, is anchored exactly when one of its type arguments is anchored, so `collections.list of string` is anchored and `collections.list of integer` is not. `threads.group` stores tasks of any type and is always anchored: `start` passes the group in `edit` mode, so the group gains the anchors of each task it keeps (rule R6), and a task that holds a loan of a local cannot be started in a group that outlives that local (`H0416`). All other types are **unanchored**.

The anchors of a value keep it valid: as long as a value is live, every loan in its anchor set is live, and so every place it depends on stays unmodified (for read loans) or unaccessed (for edit loans) and is not destroyed. A value that would be used after one of its anchors ends is rejected at the point of the conflicting action, such as destroying the place (`H0405`) or editing it (`H0402`).

**The `from` clause.** A function whose result type is anchored states where the result comes from.

- `from p` means the result may refer into the argument for parameter p, or to anything the argument refers to. At a call, the result's anchor set is the argument's own anchor set, together with the call's loan of the argument when the argument is passed by a loan ([Section 5.5](#loans){.xref}). It never covers a loan of the callee's own storage for p: a parameter that received its argument by a copy, such as a `string`, a view or a read loan, or that received an exclusive value, is a local of the callee, so `function read string pin(string s) from s` returning `read s` is error `H0407`.
- `from p.f` names a field of a parameter that holds a view or a read loan. The result may refer to what that field refers to, but not into the parameter itself. At a call, the result's anchor set is the anchor set of the argument, without the loan of the argument. Because the call's loan is dropped, the field must give no mutable access: its type is a `string`, a view, a read loan, a `dynamic` value, an erased function value, or a structure, tuple or optional of these. For a field that holds an editview, an edit loan or any other exclusive value, `from p` is written instead, so the result keeps the call's loan of the argument (`H0420`).
- Several sources are separated by commas, and the result's anchor set is their union.
- When p is a `take` parameter, `from p` means that the result may contain the value of p or parts of it, as a constructor that stores its argument does, and the result's anchor set is the anchor set of that value. A view into p's own storage is still a loan of a local of the function and is rejected (`H0407`).
- Without a `from` clause, the result's anchor set contains the static anchor; the region of the calling statement, when the result is **fresh**, that is, created in the result region during the call; and, for each type parameter that occurs in the result type, the anchor sets of the arguments whose parameter types contain that type parameter, where a parameter whose type is a type parameter bounded by a function type counts as containing every type parameter that its bound's result type mentions. The last part lets a generic function such as `collections.list.pop` return an element that carries the anchors of the elements the container held, without depending on the loan of the container, and lets a function such as `hardware.criticalsection` return the result of calling its parameter, which carries that callable's anchors and may be fresh. A function with a `from` clause cannot return a fresh value, so the caller never mistakes region storage for storage that lives as long as an argument.

The body of the function is checked against its header: returning a value whose anchors are not covered by the clause or by the rule for functions without one, including a fresh value from a function that has a clause, is error `H0415`, and returning a value that depends on a local of the function is error `H0407`. A `from` clause in an exported function may name only exported fields. The standard library is checked by the same rules, so no library signature promises less than its body does.

```huros
export structure Tokenizer
    export string source
    unsignedinteger position

export function optional of string nexttoken(edit Tokenizer state) from state.source
    while state.position < state.source.length and state.source.bytes[state.position] == " "
        state.position += 1
    if state.position == state.source.length
        return none
    constant start = state.position
    while state.position < state.source.length and state.source.bytes[state.position] != " "
        state.position += 1
    return state.source[start until state.position]

export function integer countwords(string text)
    variable state = Tokenizer(source = text, position = 0)
    variable count = 0
    while constant word = nexttoken(edit state)
        count += 1
    return count
```

Because `nexttoken` declares `from state.source`, each word depends on `text` and not on the loan of `state`, so the loop may call `nexttoken` again while the previous word is still in use.

**Calls through function values.** A function type has no `from` clause, so a call through a function value, or through a value whose type is a type parameter bounded by a function type, cannot know where its result comes from. When the result type is anchored, the result therefore has the anchor sets of all argument values, the loans that the call makes of its arguments, the anchors of the called value and the region of the calling statement. A function with a `from` clause can thus become a function value without losing what its result depends on.

**Anchors that flow into edited places.** A function may store a value it receives into a place it edits, as `list.append` does. A call can edit a place in more ways than through an `edit` argument: a closure moved into it can edit the variables it captured for editing, and a structure moved into it can edit through the edit loans it holds. Rule R6 therefore collects the **edited places** of a call: the places passed in `edit` mode or re-lent, and every place that an argument value of any mode, or the callee, can edit through an edit loan it holds, directly or inside a structure, tuple, optional, editview, `editdynamic` value or closure. Every root of every edited place gains the anchor sets of all argument values and of the callee, with two exceptions that lose nothing. A root does not gain an edit loan of itself, or of a part of itself, that is the call's only edit access to the root, such as the loan by which a closure captured it: a value holding that loan could be stored into the root only through a second edit path to it. When a call has several edit paths into one root, such as two disjoint editviews made by `editsplitat`, the root gains them all. A root whose type is unanchored gains nothing, because no value of its type can depend on a loan. This is conservative and needs no annotation; [Section 5.12](#example-moved-edit){.xref} shows a program it rejects.

**Interior mutability.** A type has **interior mutability** when it contains `memory.cell`, one of the atomic and synchronization types of the `atomics` and `sync` modules, or a shared owner, `memory.shared` or `memory.atomicshared`, whose reference count changes when it is cloned through a read loan; these are the only values that can change through a read loan, and the compiler recognizes them structurally. This is the one definition that the rest of the specification uses, for copyability ([Section 4.6](#structure-types){.xref}), module-level constants (`H0314`) and the marking of read-loan parameters ([Section 7.5](#backend){.xref}). `hardware.register` does not have interior mutability: it changes only through edit loans, and it is not copyable for its own reason. Every one of these types requires its contents to be `unanchored`, and so do the types through which several owners or endpoints share one value (`memory.shared`, `memory.atomicshared` and the channel endpoints of `sync`). A value stored through a read loan therefore never depends on storage other than static storage, whichever closure, field or loan the store goes through, so no anchors flow through read loans and none need to be tracked. A program that needs to keep loans or views in mutable shared state keeps them in a place it edits instead.

Inside a function, a place rooted in a parameter, in a captured variable or in the outer root outlives the function's locals, the loans the call made of its parameters and the region storage the function allocates. A value that depends on a loan of a local or on the loan of a parameter therefore cannot be stored there (`H0416`), and neither can a fresh value (`H0408`). Inside a closure, a variable that the closure captured by ownership, through its `take` clause, is part of the closure's state: it outlives each call of the closure and is destroyed with the closure. It therefore counts as a captured variable for what may be stored into it, so it never receives a loan of a call's locals or parameters, or a fresh value ([Section 5.12](#example-owned-capture-store){.xref}), and as a local of the closure for what may refer to it, so a loan of it, or of a part of it, is never returned (R7) or stored into a place that outlives the closure (R8) ([Section 5.12](#example-owned-capture){.xref}). Checked code never assigns a module-level variable, and the type of every module-level variable is unanchored ([Section 3.2.6](#binding-declarations){.xref}); a value given to a thread that may outlive its creator must be `unanchored` as well ([Section 6.8](#concurrency){.xref}). (G2, G3)

## Result regions {#result-regions}

Every thread has a **[result region]{.ix}**: a contiguous block of memory used as a stack, with a base, a current top and a limit. Values whose size is known only at run time and that must outlive the function that computes them are stored there: text produced by interpolation, strings and views returned by functions without a `from` clause, and storage requested with `regionview`.

**Allocation** of n bytes with alignment a computes the padding p, from 0 to a minus 1, that rounds the top up to a multiple of a. It traps with `T0005` when p is greater than the limit minus the top, or when n is greater than the limit minus the top minus p; otherwise it advances the top by p plus n and hands out the n bytes that start p bytes above the old top. The top never exceeds the limit, so neither subtraction wraps around, and no size, however large, passes the test. An allocation of zero bytes hands out the rounded top without advancing it, which is never zero, since no region starts at address zero. **Release** sets the top back to a recorded mark. Both are a handful of instructions and need no locking, because only the code of the region's own thread allocates in it, never a handler that interrupts that code (see below).

**Which storage lives how long.** A value created in the region during a statement belongs to an **owner**, a block or statement determined at compile time:

1. If the value is stored, directly or through a call (rule R6), into places whose roots are locals, it belongs to the outermost block that declares one of those roots.
2. If the value is returned from the function, or is part of an error reported with `fail`, it belongs to the calling statement in the caller, and rule 1 or 3 applies there.
3. Otherwise it belongs to the statement that created it.

A value created in the condition of a `while` or the `until` condition of a `repeat`, including the value that a binding condition binds, counts as created in the loop body: under rule 3 it belongs to the current iteration, not to the whole loop statement, so its storage is released before the condition is evaluated again, and the loop rule below applies to it.

A region value may not reach a place that has among its roots a parameter, a captured variable, or a local declared outside the innermost loop body in which the value was created (`H0408`). Parameters and captured variables outlive the storage, which is released when the function returns; and without the loop rule, each iteration would leave its storage behind until the loop ended.

**Release.** When control enters a block or statement that allocates in the region, the top is recorded as its mark. When a block is left, its deferred statements run first, its locals are destroyed next, and only then is its region storage released, so a deferred statement or a cleanup function may use fresh values that the block owns; in the same way a statement's temporaries are destroyed before its storage is released; storage that a deferred statement allocates belongs to that statement and is released when it ends. When control leaves it, the top is reset to that mark, which releases everything allocated during it, with two exceptions. Along a path that returns a fresh value from the function, nothing is released, and the caller releases the storage. A block or statement that contains an allocation belonging to an enclosing block releases nothing; its storage, including temporaries allocated before the value that outlives it, is released when the owner is left. Because the loop rule allows no loop between such an allocation and its owner, the storage kept this way is bounded by the code between them in each activation of a function; a recursive function that returns fresh values keeps them for every active call, so its kept storage grows with the depth of recursion, which the region's limit bounds with trap `T0005`. A function does not move its result to compact the region, so storage that a function allocated before its result is released by the caller together with the result.

<!-- generate: region-diagram -->

**Sizes.** On hosted targets the main thread's region reserves 8 MiB of address space by default, committed as it is used; the manifest field `build.resultregion` changes it ([Section 8.7](#manifest){.xref}). WebAssembly cannot reserve address space without committing it, so on WebAssembly targets the region is a block of linear memory of that size, obtained at start-up. Threads created by the `threads` module have regions of 1 MiB by default, which the manifest field `build.threadregion` changes. A thread that the program did not create, such as a system thread that calls a Huros function through a foreign callback, has no region: its top and limit both hold the address 4096, which the initial values of thread-local storage give every thread, so outside a call of a function with `pragma region`, described below, such as the callback that foreign code called, an allocation of one byte or more on it traps with `T0005`, and one of zero bytes with an alignment of at most 4096 receives that address, which is not zero, and uses no storage. The runtime never creates a region that the program did not ask for, and does no work when such a thread ends. Such a thread needs no stack limit on hosted targets, whose stacks end in guard pages, and on WebAssembly every thread enters through the runtime's thread start, which sets its limit. On freestanding targets the default size is zero, which disables the region: every operation in the program that would allocate in it, including one in a function with `pragma region`, is error `H0408` until the manifest gives a size, and the storage is then a static array. GPU kernel modules and BPF programs have no region whatever the manifest or `pragma region` says ([Section 6.12](#hardware){.xref}).

**Handlers and `pragma region`.** The top and the limit are ordinary memory of their thread, and the compiler treats them as it treats any memory that only one thread uses: it may keep the top in a register, merge the writes of two allocations into one, and move a write of the top past the accesses to the storage that the write hands out or releases. An interrupt or signal handler that allocated in the region of the code it interrupted could therefore overwrite storage that is still in use. No handler does so. An interrupt handler, and every function it calls, may allocate in the region only when the handler has `pragma region` ([Section 6.12](#hardware){.xref}), and a foreign callback that can interrupt other code, such as a signal handler, takes on the same rule as part of its obligation ([Section 6.10](#ffi){.xref}).

A function with `pragma region n`, where n is a number of bytes, runs with a region of its own. On entry it saves its thread's top and limit and makes a block of n bytes in its own stack frame the region; on every exit it restores the saved top and limit. It may not return a fresh value or report one with `fail`, since its region ends when it returns (`H0408`). Whatever point the code it interrupted, or its caller, had reached, including the middle of an allocation or of another function's entry or exit, that code finds the top and limit exactly as they were in memory and its storage untouched, so no fence, no ordering of region accesses and no masking of interrupts is needed anywhere. A callback that foreign code calls on a thread without a region obtains one in the same way:

```huros
pragma region 256
pragma callingconvention system
function integer32 reportstatus(integer32 code)
    constant message = "status {code}"
    printerror(message)
    return integer32.convert(message.length) else -1
```

The text that `message` holds is built in the 256 bytes of the callback's own frame and released when it returns, on whichever thread foreign code calls it.

**Cost.** Allocation costs the thread-local loads of the top and the limit, a subtraction, a comparison, an addition and a store; when the value's alignment is larger than that of the previous allocation, rounding the top up adds four instructions and a second comparison. Release costs one store. `pragma region n` costs n bytes of stack, two loads and two stores on entry and two stores on each exit. These costs assume that a thread-local variable is reached with ordinary loads and stores, as it is on every target except the Apple systems, whose thread-local variables are reached through a descriptor with an access function: there a function that allocates in the region, or has `pragma region`, first makes one call to find its thread's region state, and every operation then costs what is stated above. Android targets have a minimum API level of 29, which provides native thread-local storage ([Section 7.9](#cross-compilation){.xref}). A function that creates no fresh values pays nothing; the region is not even created for a program that never uses it. (G1, G6)

## Formal rules {#formal-rules}

The checks of this chapter run on the flow IR of each function ([Section 7.3](#intermediate-representations){.xref}): a control-flow graph whose statements read, write, move and lend places. The state at each program point consists of:

- for every place, whether it is **full**, **empty** or **partially empty**;
- the set of **loans** created so far, each a triple of a kind (`read` or `edit`), a place and a creation point;
- for every local, parameter and captured variable, its **anchor set**, a set whose members are loans, region anchors and symbolic anchors. Each parameter passed by a loan has the symbolic anchor **the loan of the parameter**, which stands for the caller's loan of the argument, and each parameter and captured variable has the symbolic anchor **the contents of** it, which stands for the anchor set of the value the caller provided;
- the set of **live** loans: a loan is live at a point if some local, parameter or captured variable whose anchor set contains it, directly or through another live loan, is used at that point or later.

Two kinds of use are implicit. Destroying a value whose type, or the type of one of its components, has a cleanup function calls that function with the value in `edit` mode, wherever the value is destroyed: at the end of its scope, when it is assigned over, at the end of the statement for a temporary, and when the remaining fields of a partly moved value are destroyed. The rules for calls apply at each of these points, R6 included, so a place that the cleanup function can edit through an edit loan the value holds gains the value's anchors there ([Section 5.12](#example-cleanup-store){.xref}). Every `edit` parameter, every parameter that received an exclusive value, every variable captured for editing and every variable captured by ownership is used at every exit of the function, because the caller, or the next call of the closure, continues to use it; a value stored into one of them therefore keeps its loans live until the function returns.

Liveness is computed backward over the graph and the other components forward, to a fixed point. The rules below must hold at every point; each names the diagnostic for its violation.

| Rule | Condition | Diagnostic |
|---|---|---|
| R1 Read | A place that is read is full on every path to the point, and no live edit loan overlaps it except one through which the read is made. | `H0401`, `H0501`, `H0403` |
| R2 Write | A place that is assigned is mutable, and no live loan overlaps it except one through which the write is made. The old value is destroyed after the new value is computed. | `H0409`, `H0402`, `H0403` |
| R3 Move | A place moved from is full and owned by the function: its path starts at a local, a `take` parameter or a variable captured by ownership, and goes only through fields and tuple elements, never through a loan, a view, an editview, an element or a field of a value with a cleanup function. No live loan overlaps it. Afterwards it is empty. | `H0401`, `H0406`, `H0411`, `H0421` |
| R4 Lend for reading | The place is full and no live edit loan overlaps it. | `H0403` |
| R5 Lend for editing | The place is full and mutable, and no live loan overlaps it, where a range of elements overlaps every element and range that shares an element with it. | `H0402`, `H0403`, `H0409` |
| R6 Call | Arguments satisfy R3, R4 or R5 for their modes; no two arguments overlap if either is in `edit` mode, and no edit loan of the call overlaps a loan held by another argument's value. The result's anchors are those given in [Section 5.6](#anchors){.xref}. The edited places of the call are the places passed in `edit` mode or re-lent and every place that an argument value of any mode, or the callee, can edit through an edit loan it holds, directly or inside another value, which includes every variable that a closure among them captures for editing. Every root of each edited place gains the anchors of every argument value and of the callee, except an edit loan of the root, or of a part of it, that is the call's only edit access to the root, and except when the root's type is unanchored. Nothing needs to be recorded for places with interior mutability, whose contents are unanchored ([Section 5.6](#anchors){.xref}). | `H0404` |
| R7 Return | With a `from` clause, the returned value's anchors are static or covered by the clause; without one, they are static, the caller's region, or the contents of parameters whose types contain a type parameter that occurs in the result type, counting a parameter of a type parameter bounded by a function type whose result type mentions it. They never include a loan of a local, including the storage of any parameter, whatever its mode and however it received its argument, a variable that a closure captured by ownership, and a thread-local variable, nor the loan of a parameter that the clause does not name, which is the loan the caller made of its argument. | `H0407`, `H0415` |
| R8 Store | Storing a value into a place, and adding anchors to it by R6, adds the anchors to the anchor set of every root of the place. When a root is a parameter, a captured variable, whether captured by a loan or by ownership, or the outer root, the anchors may not include a loan of a local or the loan of a parameter, because the place outlives both; a loan of the storage of a parameter, of a variable that the closure captured by ownership or of a thread-local variable counts as a loan of a local. | `H0416` |
| R9 Destroy | When a place is destroyed, no live loan overlaps it. | `H0405` |
| R10 Region | Every root of a place whose anchor set contains a region anchor is a local declared inside the owner of that region value, and the owner lies within the innermost loop body around the allocation; a parameter, a captured variable of either kind and the outer root never are. | `H0408` |
| R11 Thread boundary | A value passed to a parameter bounded by `sendable`, `shareable` or `unanchored` satisfies the bound ([Section 6.8](#concurrency){.xref}). | `H0601`, `H0602`, `H0603` |
| R12 Unchecked | An operation listed in [Section 5.11](#unchecked){.xref} occurs in an unchecked context. | `H0801` |

**Soundness argument.** Define the invariant I over the states of a running checked program:

- **I1.** For every live loan, the storage of its place is allocated and holds an initialized value of the place's type.
- **I2.** For every live edit loan, no other live loan overlaps its place, and the place is accessed only through it.
- **I3.** Every address held in a live value refers to storage that is allocated: static storage, storage owned by a place whose loan is in the value's anchor set, or region storage that has not been released, which lies below the current top of its region or, for a region that a function with `pragma region` has set aside, below the top that the function saved.
- **I4.** Every value held in a full place is valid for its type.
- **I5.** For any two threads, the loans each holds on places reachable from the other are read loans of shareable types, or the places are disjoint.
- **I6.** Every flow fact that the rules of [Section 5.10.1](#flow-facts){.xref} give at a point of a function holds whenever execution reaches that point.

The initial state satisfies I. Each rule establishes that the corresponding step preserves I: R1, R4 and R5 preserve I1 and I2 at the point a loan is created; R2, R3 and R9 ensure that no action invalidates storage that a live loan refers to; R6 and R7 carry anchors across calls so that I3 holds in the caller, whichever way the callee can edit: through `edit` arguments, through re-lent exclusive values, or through edit loans inside moved or copied arguments and inside the callee, and the implicit uses at function exit make the callee's view of liveness agree with the caller's; R8 records every place that can reach a stored value through its roots and keeps loans of locals and parameters, including loans of thread-local variables, whose instances are destroyed when their thread ends, out of every place that outlives them: places rooted in parameters and captured variables, the owned captures of a closure, which outlive each of its calls, and the caller's places that a value received by ownership can write through the loans it holds, which the outer root stands for; R10 ensures that region storage referenced by a live value is never released, and the rules for handler code and `pragma region` ensure that no code that interrupts another allocates in its region, so the region holds exactly what the interrupted code's own allocations and releases leave in it; R11 establishes I5 when values cross between threads, and the rule for module-level variables ([Section 3.2.6](#binding-declarations){.xref}) establishes it for the one kind of place that every thread can name; checked operations can only produce valid values, which gives I4; the flow-fact rules give I6, because checked code changes a term only by an assignment, a loan or a move, which those rules track, and unchecked code writes a local only where the rules keep no facts about it; and every residual run-time check stops execution before an operation that would break I. Statements 1 to 7 of [Section 5.1](#safety-guarantee){.xref} follow from I; I6 is what makes it sound to omit the checks that the facts prove. This argument is a proof outline: the rules have not been mechanised for Huros, and [Appendix B](#feasibility){.xref} records that status.

## Failure classes {#failure-classes}

| Failure class | How Huros excludes it | When |
|---|---|---|
| Out-of-bounds access | Indices are proved in range by flow facts or checked; views carry their length; iteration needs no index | Compile time, or a run-time check (`T0001`) |
| Null or absent values | There is no null address in checked code; absence is `none` of an optional type, reachable only through matching, `try`, `must` or `else` | Compile time |
| Uninitialized reads | Definite initialization (R1); `memory.uninitialized` requires `unchecked` to read | Compile time |
| Dangling references | Anchors and liveness (R7, R9); result regions (R10) | Compile time |
| Use after free | A destroyed or moved place cannot be reached by any live loan (R3, R9) | Compile time |
| Double free | One owner per value, and an empty place is never destroyed (R3) | Compile time |
| Iterator invalidation | A `for` loop holds a read loan of its subject, so an edit of the subject inside the loop violates R5 | Compile time |
| Data races | `sendable` and `shareable` bounds on every thread boundary (R11); closures obey the exclusivity rule; checked code only reads module-level variables, and only those of shareable types | Compile time |
| Aliasing violations | The exclusivity rule (R4, R5, R6) | Compile time |
| Integer overflow | Overflow traps unless proved impossible; `wrapping`, `saturating` and `checked` state other intentions | Compile time, or a run-time check (`T0002`) |
| Invalid enumeration states | Closed variants; `E.convert` validates numbers; reinterpretation requires `unchecked` | Compile time, or `none` from `convert` |
| Division by zero, shift range | Proved or checked | Compile time, or a run-time check (`T0003`, `T0010`) |
| Stack and region exhaustion | Guard pages or entry checks; region limit check | Run-time check (`T0006`, `T0005`) |

## Reconciling performance and safety {#reconciliation}

Goal G1 asks that the hardware be the only speed limit; goal G2 asks that no accepted program violate memory safety. Most of the guarantee costs nothing at run time, because temporal safety, aliasing, initialization, data races and validity are decided entirely by the compiler. What remains are conditions on values that the compiler cannot know in general: indices, arithmetic results, divisors, shift amounts and resource limits. Each condition is part of the definition of the operation that needs it, so its test is the code an expert writes for that operation when the condition is not known in advance. The compiler removes the test wherever the flow facts prove the condition, the programmer can remove every test that remains, and the tools show which remain ([Section 1.5](#goal-conflicts){.xref}). Overflow stops the program instead of wrapping for the same reason the facts work: an addition that cannot wrap makes `index + 1` exactly one more than `index`, which is what lets the compiler prove the next access in range.

### Flow facts {#flow-facts}

The compiler proves indices and arithmetic safe with **[flow facts]{.ix data-term="flow facts"}**: constraints of the form `a - b <= c`, where c is an integer constant and a and b are **terms**: zero, an integer local variable or parameter, or the length of an array, view or string that is a local variable or parameter. A set of facts is kept closed under transitivity. Facts are generated, removed and combined by the following rules, in the order of evaluation of the program, so every conforming compiler proves exactly the same accesses.

- **Ranges.** A term of an integer type lies within the range of its type; every length is at least zero and at most the maximum of `unsignedinteger`.
- **Conditions.** A condition `a < b`, `a <= b`, `a > b` or `a >= b`, where each side is a term plus an optional integer constant, adds its constraint where it holds and the negated constraint where it does not, such as `a - b <= -1` where `a < b` holds and `b - a <= 0` where it does not. `a == b` adds the two constraints `a - b <= 0` and `b - a <= 0` where it holds and nothing where it does not, and `a != b` adds nothing where it holds and those two constraints where it does not, since an inequality is not a difference constraint; the one exception is that where `a == 0` does not hold, or `a != 0` holds, for an unsigned a, `a >= 1` holds. `and` and `or` decide their operands in order, so their facts follow the control flow: in `p and q`, q is analysed from the facts where p holds, every action in q that removes facts about a term, such as an assignment, an edit loan or a move, removes them from what p contributed as well, and where `p and q` holds the facts are what remains after q together with the facts of q ([Section 5.12](#example-condition-order){.xref}). `p or q` is analysed the same way from the negation of p, and where it does not hold the facts are what remains of that negation after q together with the negation of q. `not p` exchanges the two. Conditions of other forms, and the cases of a `match`, add no facts.
- **Constants and copies.** Initializing or assigning x with a compile-time constant k replaces the facts about x with `x - zero <= k` and `zero - x <= -k`. Assigning `x = y + c` or `x = y - c`, where y is a term other than x and c is a constant, replaces the facts about x with the two facts that fix `x - y` at c or at minus c.
- **Increments.** Assigning `x = x + c` or `x = x - c`, including `x += c` and `x -= c`, shifts every fact about x by c.
- **Other changes.** Any other assignment to x removes the facts about x, and so does naming x in an `output` or `inputoutput` operand of `assembly`, which writes it. So do creating an edit loan of x, which includes passing it in `edit` mode, `for edit` over it and capturing it in a closure for editing, and moving out of x. For an array, view or string local, the same actions remove the facts about its length.
- **Address exposure.** A local variable or parameter whose address is taken with `addressof`, of itself or of any part of it, anywhere in the function that declares it or in a closure nested in that function, is not a term anywhere in that function, and neither is its length, because unchecked code can change it through the pointer without an assignment that these rules see ([Section 5.11](#unchecked){.xref}).
- **Loops over ranges.** `for i in a until b` adds `a <= i` and `i <= b - 1` at the start of the body, and `for i in a to b` adds `a <= i` and `i <= b`. Each bound contributes only if it is a constant, or a term that the loop body does not change by any of the actions above; the range is evaluated once, so a bound that the body changes would no longer describe it.
- **Joins.** Where paths join, a fact holds if it holds on every incoming path: each bound is the larger of the incoming bounds.
- **Loop heads.** Let E be the facts on entry to a loop. The facts H at the loop's head start as E. The body is analysed from H, and N is the join of E with the facts at the end of the body and at each `continue` of the loop; for a `repeat` loop, the `until` condition is analysed from the join of the facts at the end of the body and at each `continue`, and N joins E with the facts where the condition does not hold. The next H keeps each bound of H that is at least as large as the corresponding bound of N and removes every other bound, without closing the result again. This step is called **[widening]{.ix}**, and it repeats until H no longer changes. A loop nested in the body is analysed completely, by the same procedure, each time the body is analysed. The facts after the loop are the join of the facts at its exits, computed from the final H.

An access `v[i + c]` is proved in range when the facts imply `i + c >= 0` and `i + c <= v.length - 1`. An addition or subtraction of a constant on an integer term is proved not to overflow when the facts imply that the result lies within the range of the type.

**Termination and cost.** With n terms there are at most n squared bounds. Each widening step either leaves H unchanged, which ends the iteration, or removes at least one bound, so the body of a loop is analysed at most n squared plus one times for each analysis of the code around it, and the analysis always terminates. Adding a fact to a closed set costs at most n squared operations, and so does joining two closed sets, because the element-wise maximum of two closed sets is closed. Nested loops multiply the iteration counts of their heads; how quickly loop heads stabilize in practice is recorded as an assumption in [Appendix B](#feasibility){.xref}. A conforming compiler applies these rules exactly, neither proving less nor more.

The optimizer may remove further checks, but only checks proved by the rules above count for `pragma checks forbid`, so whether a program compiles never depends on the optimization level.

### Residual checks and their cost {#residual-checks}

| Check | Discharged at compile time when | Residual run-time code | Cost when present |
|---|---|---|---|
| Index in range | the flow facts prove it, or the loop iterates elements directly | compare index with length, branch to trap | one comparison and one predicted branch |
| Integer overflow | the flow facts or constant values prove it | test of the overflow condition | one predicted branch; it can prevent a loop from being vectorized |
| Zero divisor | the divisor is a non-zero constant or the facts prove `d >= 1` | compare divisor with zero | one comparison and branch |
| Shift amount | the amount is a constant below the width | compare amount with width | one comparison and branch |
| String slice boundary | the offsets are constants within ASCII literals | test that the byte at the offset is not a continuation byte | one load, mask and comparison |
| `must` | never; the programmer wrote it | test of the variant | one comparison and branch |
| Region limit | never | compare the size with the limit minus the top, after any padding | one subtraction, comparison and branch per allocation |
| Stack limit on freestanding and WebAssembly targets | never | compare stack pointer with limit | one comparison and branch per function with a frame |

Every residual check branches to a cold trap path, so in the common case it costs one predicted-not-taken branch. The checks are visible in three ways:

- `huros check --report checks` lists every residual check with its location, kind, and the fact that was missing ([Section 8.5](#tool-check){.xref});
- `pragma checks forbid` turns every residual check of the listed kinds in a function, block or module into error `H0701`, so code that must contain none is verified to contain none;
- `wrapping`, `saturating` and `checked` state a different arithmetic intention explicitly and need no trap check; `saturating` costs a comparison or conditional move and `checked` a branch per operation.

### Reaching the hardware without leaving the guarantee {#raw-capability}

A programmer who needs exactly the machine code an expert would write has, in order of preference:

1. restructuring the loop so that the facts prove the accesses, as in [Section 5.12](#safety-examples){.xref};
2. arithmetic forms that state the intended overflow behaviour;
3. `simd` vectors, atomics and the `hardware` module, which are checked interfaces to machine features;
4. an `unchecked` block that states why an access is in range, using `uncheckedelement` or pointer operations. The guarantee then rests on that stated reason, which the audit report lists.

No hardware capability is unavailable: inline assembly, arbitrary memory layouts, volatile access, calling conventions, calls of code at addresses that the system, a driver or the firmware provides, symbol names, linkage and section placement are all reachable. Volatile access and calling conventions are reachable in checked code; symbol names, weak linkage and section placement of Huros definitions are audited assumption pragmas ([Section 5.11](#unchecked){.xref}), because a symbol can replace another at link time. (G1, G2, G4)

## Unchecked code {#unchecked}

The following operations are allowed only in an **[unchecked]{.ix}** context, which is the inside of an `unchecked` block, in any function, including a function declared `unchecked function`.

| Operation | Obligation the programmer takes on |
|---|---|
| `p.load()`, `p.store(value)`, `p.volatileload()`, `p.volatilestore(value)` on a `pointer of T` | p is aligned and refers to live storage holding a valid T (for loads) or writable storage for a T (for stores), and no live loan conflicts with the access. A write into a local also follows the rule for writes into locals below. |
| `p.offset(n)`, `pointer of T.fromaddress(n)` | The resulting address stays within, or one past the end of, the same allocation, or is a device address. |
| `view of T.fromparts(p, n)`, `editview of T.fromparts(p, n)` | p refers to n valid, initialized elements that stay valid and correctly shared or exclusive for as long as the view is used. |
| `uncheckedelement(v, i)` | i is less than `v.length`. |
| Calling a `foreign` function or using a `foreign` variable | The foreign code matches its declaration and upholds the guarantee. |
| Using an `unchecked function`, an unchecked interface member or a `foreign` function as a function value ([Section 4.12](#function-types){.xref}) | Every call made through the value, wherever it happens, meets the obligations of the function. |
| Converting a function to `foreignfunction of S` ([Section 6.10](#ffi){.xref}) | Foreign code calls it only with valid arguments, and, when the call can interrupt other code, as a signal handler does, the function and everything it calls use only operations that are safe at that moment, which excludes allocators, locks and `print`, and allocation in the result region unless the function has `pragma region` ([Section 5.7](#result-regions){.xref}). |
| `foreignfunction of S.fromaddress(n)` ([Section 6.10](#ffi){.xref}) | n is the entry of code that has exactly the signature S and the `system` convention, or on BPF targets the number of a kernel helper with that signature, for as long as the value is used. |
| Calling a `foreignfunction of S` value | The code is called with valid arguments, on a thread that A2 describes, and behaves as A2 requires. |
| Calling an `unchecked function` | The preconditions in its `safety` documentation hold. |
| `assembly(...)` | The instructions respect the declared operands and clobbers, and the guarantee. |
| Assigning a module-level variable, lending it for editing, moving out of it, or using one whose type is not shareable | No other use of the variable, by another thread, by an interrupt or signal handler, or through a loan that is still live, overlaps or runs concurrently with this one. |
| Calling a `targetfeature` function without a matching feature test | The processor supports the features. |

**Writes into locals.** The flow facts of [Section 5.10.1](#flow-facts){.xref} describe locals, so every unchecked write that changes a local variable or parameter of an integer type, or the address or length of a view, editview or `string` held in one, through a pointer or through a view made from one, uses a pointer derived in one of two ways: from `addressof` of it in the function that declares it or in a closure nested in that function, which keeps it out of the facts; or from an edit loan of it while that loan is live, which has already removed its facts. This is part of the obligation of every operation in the table that writes.

**Values held behind untyped pointers.** The derived properties of a type follow its components ([Section 4.17](#generics){.xref}). Unchecked code that stores values of a type parameter T behind a pointer whose type does not mention T, such as `pointer of unsignedinteger8`, must therefore also give the type a component whose type mentions T, such as a field of type `pointer of T`, so that the type is anchored, copyable, sendable and shareable only as T allows; this is part of its obligation. The library's types obtain their properties the same way, together with the `pragma assume` declarations that [Section 6.8](#concurrency){.xref} lists.

Some declaration pragmas are **unchecked assertions** rather than operations: `pragma assume`, `pragma stackcheck off`, and, on a function, variable or constant defined in Huros, `pragma linkname`, `pragma linkage weak` and `pragma section`. The last three can make a definition replace another symbol at link time, such as a routine of the system library, or place data where the loader treats it specially, so their obligation is that the symbol, its linkage and its section are what the rest of the program and the system expect. They are audited like unchecked blocks: the audit report lists them, and `build.unchecked = "deny"` rejects them. On a `foreign` declaration, `pragma linkname` only names the foreign symbol and is not an assertion.

Reinterpreting the bits of a value is checked when both types are **[plain]{.ix}** where the call is written, which includes that every field of both is visible there ([Section 4.17](#generics){.xref}). The plain types are the integer types of 8, 16, 32, 64 and 128 bits, `integer` and `unsignedinteger`; the floating-point types; vectors and arrays of plain types; structures with the `bits` layout whose fields are integers and booleans; and other structures whose fields are plain and whose layout has no padding bytes. An integer of any other width is not plain, because the bits of its storage beyond its width must agree with its value ([Section 4.2](#primitive-types){.xref}). The visibility condition keeps checked code from forging a value of a type whose private fields carry an invariant that the type's module relies on. It applies wherever checked code turns bytes into values of a plain type: the field types of an `overlay` structure must be fully visible in the module that declares it (`H0322`), and the element type of a `gpu` buffer must be fully visible where the buffer is allocated, uploaded or downloaded (`H0301`). Generic code meets the condition only through the bound `T is plain`, which every instantiation checks at its own site, and the sizes of the two types of a reinterpretation are compared at each instantiation (`H0301`), so a generic function cannot forge a value that its caller could not. Every bit pattern of a plain type is a valid value and every byte of it is initialized, so `memory.reinterpret of (unsignedinteger32, float32) (1.5)` is checked code. Every other reinterpretation uses the unchecked function `memory.uncheckedreinterpret`, whose obligation is that every byte the result uses comes from an initialized byte of the source and that the result is a valid value of its type, including the loan rules for any storage it refers to ([Section 9.10](#library-memory){.xref}).

**Audit surface.** Every unchecked construct is visible to tools:

- each `unchecked` block states its reason as a string literal, and an `unchecked function` must document its preconditions with a `safety` field (`H0806`);
- `huros check --report unchecked` lists every unchecked block, unchecked function, foreign declaration and assumption pragma in the package and its dependencies, and every linker script or start-up code that replaces the support package's (`build.linkerscript`, `build.startup = "none"`), since the memory map and start-up code are part of what the guarantee rests on. It gives the package, file, line and reason of each, and the content hash of the whole package that contains it, in the format that [Section 8.5](#tool-check){.xref} defines. The hash covers the whole package, because a reason may depend on any of its code, such as a comparison just before the block, the functions that maintain an invariant of private fields, or an imported function that guarantees an index bound;
- the manifest field `build.unchecked = "deny"` makes every unchecked construct in the package an error (`H0802`);
- a dependency entry may set `unchecked = "deny"`, which fails the build if the dependency contains unchecked code, or `audit = "sha256:..."`, which fails the build with `H0807` if the dependency's unchecked report no longer matches the recorded hash, so a changed unchecked block in a dependency is never accepted without review.

**Why the escape exists.** Allocators hand out raw memory, device drivers write to addresses defined by hardware, kernels install interrupt vectors, and every operating system interface is foreign code. A type system cannot verify these from the source, so a language that forbade them could not be used for G4 and G6. Huros confines them to small, named, enumerable regions whose correctness is a stated claim. The standard library is written the same way and is subject to the same report.

A memory-mapped device register. The unchecked block is confined to constructing the registers from documented addresses; using them is checked code. `openuart` is itself an unchecked function, because a second call would create a second value for the same registers.

```huros
import hardware

export structure Uart
    hardware.register of unsignedinteger32 data
    hardware.register of unsignedinteger32 status

documentation
    The UART0 registers of the board.
    safety call at most once in the program, so that one Uart refers to the registers
export unchecked function Uart openuart()
    unchecked "0x4000C000 and 0x4000C018 are the data and status registers of UART0"
        constant dataaddress = pointer of unsignedinteger32.fromaddress(0x4000C000)
        constant statusaddress = pointer of unsignedinteger32.fromaddress(0x4000C018)
        return Uart(
            data = hardware.register of unsignedinteger32 (dataaddress),
            status = hardware.register of unsignedinteger32 (statusaddress)
        )

export function send(edit Uart uart, view of unsignedinteger8 bytes)
    for byte in bytes
        while (uart.status.load() & 0x20) != 0
            pass
        uart.data.store(unsignedinteger32(byte))
```

A bump allocator over caller-provided storage, the core of `memory.arena`. Pointer arithmetic is the only unchecked operation, and its reason refers to the comparison just before it.

```huros
export structure Bump
    editview of unsignedinteger8 storage
    unsignedinteger used

export function optional of pointer of unsignedinteger8 reserve(edit Bump arena,
        unsignedinteger size, unsignedinteger alignment)
    constant current = arena.storage.start.address + arena.used
    constant padding = (alignment - current % alignment) % alignment
    constant end = checked(arena.used + padding + size) else return none
    if end > arena.storage.length
        return none
    constant offset = integer.convert(arena.used + padding) else return none
    arena.used = end
    unchecked "offset + size is at most storage.length, as checked; no range is given twice"
        return arena.storage.start.offset(offset)
```

The entry point of a bare-metal program, which the start-up code of the target's support package calls, with the trap handler that every freestanding program declares ([Section 6.12](#hardware){.xref}). Neither function returns.

```huros
import diagnostics
import hardware

pragma entry
function never reset()
    hardware.enableinterrupts()
    while true
        hardware.waitforinterrupt()

pragma traphandler
function never halt(diagnostics.trapinfo information)
    ignore(information)
    while true
        hardware.waitforinterrupt()
```

## Worked examples {#safety-examples}

Each rejected program below is followed by the exact diagnostic, then by an accepted version. Line and column numbers count from 1.

### Iterator invalidation {#example-iterator}

```huros-reject
import memory
from collections import list

function main()
    variable scores = list of integer (memory.heap)
    scores.append(10)
    scores.append(3)
    for score in scores
        if score > 5
            scores.append(score)
```

```diagnostic
error H0402 in scores.huros at line 10, column 13
  cannot edit scores while it is held for reading

   8 |     for score in scores
     |                  ^^^^^^ held for reading by this loop, which ends after line 10
  10 |             scores.append(score)
     |             ^^^^^^ edit needed here: append takes its first parameter in edit mode

  why: appending may move the elements of scores, and score refers to one of them
  help: collect the new values in another list and append them after the loop
```

```huros
import memory
from collections import list

function main()
    variable scores = list of integer (memory.heap)
    scores.append(10)
    scores.append(3)
    variable additions = list of integer (memory.heap)
    for score in scores
        if score > 5
            additions.append(score)
    for addition in additions
        scores.append(addition)
    print("{scores.length} scores")
```

```output
3 scores
```

### Returning a view of a local {#example-dangling}

```huros-reject
function view of integer firsttwo()
    constant values = [1, 2, 3]
    return values[0 until 2]
```

```diagnostic
error H0407 in firsttwo.huros at line 3, column 12
  the returned view refers to values, which is destroyed when firsttwo returns

   2 |     constant values = [1, 2, 3]
     |              ^^^^^^ declared here, inside firsttwo
   3 |     return values[0 until 2]
     |            ^^^^^^^^^^^^^^^^^ returned here

  help: take the values as a parameter and add "from values" to the header, or return an array
```

```huros
function view of integer firsttwo(view of integer values) from values
    return values[0 until 2]

function main()
    constant values = [1, 2, 3]
    for value in firsttwo(values)
        print("{value}")
```

```output
1
2
```

### Use after move {#example-moved}

```huros-reject
import memory
from strings import text

function keep(take text value)
    print(value)

function main()
    variable message = text(memory.heap)
    message.append("hello")
    keep(move message)
    print(message)
```

```diagnostic
error H0401 in message.huros at line 11, column 11
  message has no value here

  10 |     keep(move message)
     |          ^^^^^^^^^^^^ moved here, into keep
  11 |     print(message)
     |           ^^^^^^^ read here

  help: print before moving, or keep a copy with message.clone(memory.heap)
```

```huros
import memory
from strings import text

function keep(take text value)
    print(value)

function main()
    variable message = text(memory.heap)
    message.append("hello")
    print(message)
    keep(move message)
```

```output
hello
hello
```

### Two editors at once {#example-race}

```huros-reject
import threads

function main()
    variable counter = 0
    function first()
        counter += 1
    function second()
        counter += 1
    threads.join(move first, move second)
    print("{counter}")
```

```diagnostic
error H0403 in counter.huros at line 8, column 9
  cannot edit counter while it is held for editing by first

   5 |     function first()
     |              ^^^^^ captures counter for editing; the capture lasts until line 9
   8 |         counter += 1
     |         ^^^^^^^ second needs counter for editing here

  why: first and second are both alive at line 9, and threads.join runs them at the same time
  help: give each task its own data, or make counter an atomics.atomic of integer
```

```huros
import atomics
import threads

function main()
    constant counter = atomics.atomic of integer (0)
    function first()
        ignore(counter.add(1, atomics.ordering.relaxed))
    function second()
        ignore(counter.add(1, atomics.ordering.relaxed))
    threads.join(move first, move second)
    print("{counter.load(atomics.ordering.relaxed)}")
```

```output
2
```

### Moving out of a borrowed value {#example-borrowed-move}

A `read` parameter is a loan of the caller's value, so the callee cannot move anything out of it ([Section 5.4](#ownership){.xref}). Taking the value by ownership makes the move legal and makes the caller give the value up.

```huros-reject
import memory

structure Holder
    memory.box of integer content

function steal(Holder holder)
    ignore(move holder.content)
```

```diagnostic
error H0421 in steal.huros at line 7, column 12
  holder.content cannot be moved, because steal does not own holder

   6 | function steal(Holder holder)
     |                ^^^^^^^^^^^^^ lent to steal for reading only
   7 |     ignore(move holder.content)
     |            ^^^^^^^^^^^^^^^^^^^ moved here

  why: the caller still owns holder, and would read and destroy the box again
  help: declare the parameter as take Holder holder, so that the caller moves it in
```

```huros
import memory

structure Holder
    memory.box of integer content

function steal(take Holder holder)
    ignore(move holder.content)

function main()
    constant holder = Holder(content = memory.box of integer (memory.heap, 1))
    steal(move holder)
    print("stolen")
```

```output
stolen
```

### Storing through a loan {#example-store-through-loan}

A store through a loan changes the place the loan was taken from, so the stored value's anchors are recorded on every root of the place ([Section 5.5](#loans){.xref}).

```huros-reject
import memory
from strings import text

structure Holder
    string label

function main()
    variable holder = Holder(label = "static")
    if true
        variable owned = text(memory.heap)
        owned.append("temporary")
        constant slot = edit holder
        slot.label = owned
    print(holder.label)
```

```diagnostic
error H0405 in holder.huros at line 13, column 22
  owned is destroyed at the end of its block while holder still refers to it

  10 |         variable owned = text(memory.heap)
     |                  ^^^^^ declared in the if block, which ends after line 13
  13 |         slot.label = owned
     |                      ^^^^^ a view of owned is stored through slot into holder
  14 |     print(holder.label)
     |           ^^^^^^ used here, after owned is destroyed

  why: slot is an edit loan of holder, so a store through slot changes holder
  help: declare owned before holder, in the same block, so that it lives longer
```

```huros
import memory
from strings import text

structure Holder
    string label

function main()
    variable owned = text(memory.heap)
    variable holder = Holder(label = "static")
    if true
        owned.append("kept")
        constant slot = edit holder
        slot.label = owned
    print(holder.label)
```

```output
kept
```

### Edit access moved into a call {#example-moved-edit}

A closure moved into a call can still edit the variables it captured for editing, so those variables count as edited places of the call and gain the anchors of its arguments ([Section 5.6](#anchors){.xref}). Without that rule, this program would store a view of `owned` into `holder` through a thread.

```huros-reject
import memory
import threads
from strings import text

structure Holder
    string label

function main()
    variable holder = Holder(label = "static")
    if true
        variable owned = text(memory.heap)
        owned.append("temporary")
        function store()
            holder.label = owned
        function idle()
            pass
        threads.join(move store, move idle)
    print(holder.label)
```

```diagnostic
error H0405 in holder.huros at line 17, column 9
  owned is destroyed at the end of its block while holder still refers to it

  11 |         variable owned = text(memory.heap)
     |                  ^^^^^ declared in the if block, which ends after line 17
  17 |         threads.join(move store, move idle)
     |         ^^^^^^^^^^^^ store can edit holder and reads owned, and is moved into this call
  18 |     print(holder.label)
     |           ^^^^^^ used here, after owned is destroyed

  why: holder is an edited place of the call, so it gains the anchors of every argument
  help: declare owned before holder, in the same block, so that it lives longer
```

```huros
import memory
import threads
from strings import text

structure Holder
    string label

function main()
    variable owned = text(memory.heap)
    owned.append("kept")
    variable holder = Holder(label = "static")
    function store()
        holder.label = owned
    function idle()
        pass
    threads.join(move store, move idle)
    print(holder.label)
```

```output
kept
```

### Storing a loan of an owned capture {#example-owned-capture}

A variable that a closure captures by ownership is destroyed with the closure, so inside the closure it counts as a local: a loan of it cannot be stored into a place that outlives the closure ([Section 5.6](#anchors){.xref}).

```huros-reject
import memory
import threads
from strings import text

structure Holder
    string label

function main()
    variable holder = Holder(label = "static")
    variable owned = text(memory.heap)
    owned.append("temporary")
    function store() take owned
        holder.label = owned
    function idle()
        pass
    threads.join(move store, move idle)
    print(holder.label)
```

```diagnostic
error H0416 in holder.huros at line 13, column 24
  a view of owned, which store owns, is stored into holder, which outlives store

  12 |     function store() take owned
     |                           ^^^^^ captured by ownership: owned is destroyed with store
  13 |         holder.label = owned
     |                        ^^^^^ stored here into holder, a variable captured by loan

  why: a closure's owned captures are destroyed with the closure, so they count as its locals
  help: capture owned by loan and declare it before holder, so that it outlives holder's use
```

```huros
import memory
import threads
from strings import text

structure Holder
    string label

function main()
    variable owned = text(memory.heap)
    owned.append("kept")
    variable holder = Holder(label = "static")
    function store()
        holder.label = owned
    function idle()
        pass
    threads.join(move store, move idle)
    print(holder.label)
```

```output
kept
```

### A loan received by ownership {#example-moved-writer}

A value that a function receives by ownership can hold edit loans of its caller's places. Moving it into a local does not make those places local: a place reached through such a loan has the outer root, which outlives the function ([Section 5.5](#loans){.xref}), so storing a loan of a local into it is rejected wherever the value now is.

```huros-reject
import memory
from strings import text

structure Holder
    string label

structure Writer
    edit Holder target

function poison(take Writer writer)
    variable owned = text(memory.heap)
    owned.append("temporary")
    variable kept = move writer
    kept.target.label = owned

function main()
    variable holder = Holder(label = "static")
    poison(Writer(target = edit holder))
    print(holder.label)
```

```diagnostic
error H0416 in poison.huros at line 14, column 25
  a view of owned is stored through kept into a place that poison's caller provided

  13 |     variable kept = move writer
     |                          ^^^^^^ holds an edit loan that the caller made
  14 |     kept.target.label = owned
     |                         ^^^^^ a local of poison, destroyed when it returns

  why: kept holds writer's edit loan, so kept.target is rooted in the outer root
  help: store a string that the caller provides, which outlives the call
```

```huros
structure Holder
    string label

structure Writer
    edit Holder target

function relabel(take Writer writer, string label)
    variable kept = move writer
    kept.target.label = label

function main()
    variable holder = Holder(label = "static")
    relabel(Writer(target = edit holder), "updated")
    print(holder.label)
```

```output
updated
```

### Keeping a loan in an owned capture {#example-owned-capture-store}

A variable that a closure captures by ownership outlives each call of the closure, so it may not keep a loan of a call's locals: the next call would read storage that the previous call released ([Section 5.6](#anchors){.xref}).

```huros-reject
import memory
from strings import text

function calltwice(take F action) where F is edit function (string)
    action("one")
    action("two")

function main()
    variable previous = ""
    function remember(string word) take previous
        variable owned = text(memory.heap)
        owned.append(word)
        print(previous)
        previous = owned
    calltwice(move remember)
```

```diagnostic
error H0416 in remember.huros at line 14, column 20
  a view of owned is stored into previous, which remember keeps between its calls

  10 |     function remember(string word) take previous
     |                                         ^^^^^^^^ captured by ownership
  14 |         previous = owned
     |                    ^^^^^ destroyed when this call of remember returns

  why: an owned capture outlives each call, so it may not hold a loan of a call's locals
  help: make previous a text that owns its characters, and copy word into it
```

```huros
import memory
from strings import text

function calltwice(take F action) where F is edit function (string)
    action("one")
    action("two")

function main()
    variable previous = text(memory.heap)
    function remember(string word) take previous
        print("{word} after [{previous}]")
        previous.clear()
        previous.append(word)
    calltwice(move remember)
```

```output
one after []
two after [one]
```

### Passing an exclusive value to generic code {#example-generic-exclusive}

A generic body passes a value of a type parameter in `read` mode by a copy or a read loan, so it may pass the same value twice. An exclusive value cannot be given for such a type parameter ([Section 6.6](#generic-semantics){.xref}).

```huros-reject
import memory

enumeration Slot
    boxed(memory.box of integer content)
    empty

function confuse(editview of Slot first, editview of Slot second)
    match first[0]
        case boxed(content)
            second[0] = Slot.empty
            print("{content.contents()}")
        else
            pass

function twice(T value, F action) where T is type, F is function (T, T)
    action(value, value)

function main()
    variable slots = [Slot.boxed(memory.box of integer (memory.heap, 7)), Slot.empty]
    constant (front, back) = slots.editsplitat(1)
    twice(move front, confuse)
```

```diagnostic
error H0301 in twice.huros at line 21, column 11
  an editview cannot be given for T, the type of read-mode parameters of twice

  15 | function twice(T value, F action) where T is type, F is function (T, T)
     |                ^ T is passed without a mode, by a copy or a read loan
  21 |     twice(move front, confuse)
     |           ^^^^^^^^^^ front is an editview of Slot, an exclusive value

  why: twice may pass value twice, which would give confuse two editviews of one element
  help: bound T by copyable, or call confuse directly with two disjoint editviews
```

```huros
function twice(T value, F action) where T is copyable, F is function (T, T)
    action(value, value)

function show(integer first, integer second)
    print("{first + second}")

function main()
    twice(21, show)
```

```output
42
```

### A task that outlives a local of its starter {#example-group-local}

`threads.group` keeps the tasks started in it until the `scope` call ends, so it gains the anchors of each task, and a task that reads a local of the function that started it is rejected ([Section 5.6](#anchors){.xref}).

```huros-reject
import threads

function main()
    function work(edit threads.group tasks)
        variable local = 5
        function reader()
            print("{local}")
        tasks.start(move reader)
    threads.scope(move work)
```

```diagnostic
error H0416 in tasks.huros at line 8, column 21
  reader reads local, which ends when work returns, but tasks keeps reader longer

   5 |         variable local = 5
     |                  ^^^^^ declared in work
   8 |         tasks.start(move reader)
     |                     ^^^^^^^^^^^ stored into tasks, which outlives work's locals

  why: threads.group is anchored, so a group gains the anchors of every task started in it
  help: declare local before threads.scope, outside work
```

```huros
import threads

function main()
    variable local = 5
    function work(edit threads.group tasks)
        function reader()
            print("{local}")
        tasks.start(move reader)
    threads.scope(move work)
```

```output
5
```

### A store made by a cleanup function {#example-cleanup-store}

Destroying a value calls its cleanup function, which can store through the edit loans the value holds, so the edited places gain the value's anchors at that point ([Section 5.8](#formal-rules){.xref}).

```huros-reject
import memory
from strings import text

structure Holder
    string label

structure Writer
    edit Holder target
    string source

function cleanup(edit Writer writer)
    writer.target.label = writer.source

function main()
    variable holder = Holder(label = "static")
    if true
        variable owned = text(memory.heap)
        owned.append("temporary")
        variable writer = Writer(target = edit holder, source = "static")
        writer.source = owned
    print(holder.label)
```

```diagnostic
error H0405 in writer.huros at line 20, column 25
  owned is destroyed at the end of its block while holder still refers to it

  17 |         variable owned = text(memory.heap)
     |                  ^^^^^ declared in the if block, which ends after line 20
  20 |         writer.source = owned
     |                         ^^^^^ a view of owned is stored into writer
  21 |     print(holder.label)
     |           ^^^^^^ used here, after owned is destroyed

  why: destroying writer calls cleanup, which can store writer.source into holder
  help: declare owned before holder, in the same block, so that it lives longer
```

```huros
import memory
from strings import text

structure Holder
    string label

structure Writer
    edit Holder target
    string source

function cleanup(edit Writer writer)
    writer.target.label = writer.source

function main()
    variable owned = text(memory.heap)
    owned.append("kept")
    variable holder = Holder(label = "static")
    if true
        variable writer = Writer(target = edit holder, source = "static")
        writer.source = owned
    print(holder.label)
```

```output
kept
```

### A conforming function without the requirement's clause {#example-conformance-from}

Generic code places the result of a call through an interface by the requirement's `from` clause, so a function that satisfies the requirement must have a clause as well, and cannot return a fresh value ([Section 6.6](#generic-semantics){.xref}).

```huros-reject
interface namer of T
    function string name(T value, string source) from source

structure Thing
    integer id

function string name(Thing value, string source)
    return "{source} {value.id}"

function show(T value) where T is namer
    print(name(value, "thing"))

function main()
    show(Thing(id = 7))
```

```diagnostic
error H0308 in namer.huros at line 14, column 10
  Thing does not satisfy namer, so it cannot be given for T

   2 |     function string name(T value, string source) from source
     |                                                  ^^^^^^^^^^^ the requirement's clause
   7 | function string name(Thing value, string source)
     |                 ^^^^ this function has none, so it may return a fresh value
  14 |     show(Thing(id = 7))
     |          ^^^^^^^^^^^^^ Thing is given for T, which must satisfy namer

  why: generic code would place a fresh result as if it came from source
  help: give name the clause from source, or drop the clause from the requirement
```

```huros
interface namer of T
    function string name(T value, string source) from source

structure Thing
    integer id

function string name(Thing value, string source) from source
    return source

function show(T value) where T is namer
    print(name(value, "thing"))

function main()
    show(Thing(id = 7))
```

```output
thing
```

### Keeping a loan of a parameter {#example-parameter-loan}

A `text` argument is lent to the callee only for the call. A view of it may not be stored where the caller keeps it, because the caller cannot see that dependency. A `string` parameter receives the view itself, so the caller records that `holder` depends on `owned` (rule R6).

```huros-reject
import memory
from strings import text

structure Holder
    string label

function stash(edit Holder holder, text source)
    holder.label = source
```

```diagnostic
error H0416 in stash.huros at line 8, column 20
  a view of source cannot be stored in holder, which outlives the call

   7 | function stash(edit Holder holder, text source)
     |                                    ^^^^^^^^^^^ lent to stash only until it returns
   8 |     holder.label = source
     |                    ^^^^^^ stored here, into a place the caller keeps

  why: the caller may destroy source after the call, while holder still refers to it
  help: take a string parameter, so that the caller sees what holder depends on
```

```huros
import memory
from strings import text

structure Holder
    string label

function stash(edit Holder holder, string source)
    holder.label = source

function main()
    variable owned = text(memory.heap)
    owned.append("kept")
    variable holder = Holder(label = "")
    stash(edit holder, owned)
    print(holder.label)
```

```output
kept
```

### Editing what a running task uses {#example-task}

An `edit` parameter is used at every exit of its function, because the caller keeps using it. Here the caller of `work` waits for the tasks in `tasks`, so the loan that `bump` holds stays live until `work` returns.

```huros-reject
import threads

function main()
    variable counter = 0
    function work(edit threads.group tasks)
        function bump()
            counter += 1
        tasks.start(move bump)
        counter += 1
    threads.scope(move work)
    print("{counter}")
```

```diagnostic
error H0403 in counter.huros at line 9, column 9
  cannot edit counter while it is held for editing by bump

   6 |         function bump()
     |                  ^^^^ captures counter for editing
   8 |         tasks.start(move bump)
     |         ^^^^^ tasks now holds bump, and an edit parameter is used until work returns
   9 |         counter += 1
     |         ^^^^^^^ edit needed here

  why: bump may be running on another thread at this point
  help: update counter before starting the task, or make it an atomics.atomic of integer
```

```huros
import threads

function main()
    variable counter = 0
    function work(edit threads.group tasks)
        counter += 1
        function bump()
            counter += 1
        tasks.start(move bump)
    threads.scope(move work)
    print("{counter}")
```

```output
2
```

### Changing a module-level variable {#example-module-variable}

Checked code may only read a module-level variable, and only one of a shareable type, because the compiler cannot see every function that uses it at the same time ([Section 3.2.6](#binding-declarations){.xref}). An atomic changes through read loans, with each operation synchronized.

```huros-reject
variable integer total = 0

function add(integer amount)
    total += amount
```

```diagnostic
error H0801 in total.huros at line 4, column 5
  assigning the module-level variable total requires an unchecked context

   1 | variable integer total = 0
     |                  ^^^^^ declared at module level, where every thread can reach it
   4 |     total += amount
     |     ^^^^^ assigned here

  why: the compiler cannot see which other functions use total at the same time
  help: make total an atomics.atomic of integer, or pass it to add as an edit parameter
```

```huros
import atomics

variable atomics.atomic of integer total = atomics.atomic of integer (0)

function add(integer amount)
    ignore(total.add(amount, atomics.ordering.relaxed))

function main()
    add(2)
    add(3)
    print("{total.load(atomics.ordering.relaxed)}")
```

```output
5
```

### Overlapping edit arguments {#example-aliasing}

```huros-reject
function exchange(edit integer first, edit integer second)
    constant saved = first
    first = second
    second = saved

function swapat(edit array of (integer, 3) values, unsignedinteger i, unsignedinteger j)
    exchange(edit values[i], edit values[j])
```

```diagnostic
error H0404 in exchange.huros at line 7, column 30
  values[i] and values[j] may be the same element

   7 |     exchange(edit values[i], edit values[j])
     |              ^^^^^^^^^^^^^^  ^^^^^^^^^^^^^^ both passed for editing to one call

  why: when i equals j, exchange would receive two edit loans of one place
  help: use values.swapelements(i, j), which is correct when the indices are equal
```

```huros
function swapat(edit array of (integer, 3) values, unsignedinteger i, unsignedinteger j)
    values.swapelements(i, j)

function main()
    variable numbers = [1, 2, 3]
    swapat(edit numbers, 0, 2)
    print("{numbers[0]} {numbers[2]}")
```

```output
3 1
```

### Two editviews of one array {#example-exclusive}

An editview is an exclusive value: it is moved or re-lent, never copied, and a re-lent argument counts as an edit argument for the overlap rule ([Section 5.5](#loans){.xref}). Passing the same editview twice would let `confuse` replace the element that `text` still refers to.

```huros-reject
enumeration Slot
    number(integer value)
    word(string text)

function confuse(editview of Slot first, editview of Slot second)
    match first[0]
        case word(text)
            second[0] = Slot.number(4096)
            print(text)
        else
            pass

function alias(editview of Slot slots)
    confuse(edit slots, edit slots)
```

```diagnostic
error H0404 in alias.huros at line 14, column 25
  slots is re-lent for editing twice in one call

  14 |     confuse(edit slots, edit slots)
     |             ^^^^^^^^^^  ^^^^^^^^^^ both give exclusive access to the same elements

  why: confuse could replace an element through second while reading it through first
  help: split the elements with editsplitat and pass the two halves
```

```huros
enumeration Slot
    number(integer value)
    word(string text)

function confuse(editview of Slot first, editview of Slot second)
    match first[0]
        case word(text)
            second[0] = Slot.number(4096)
            print(text)
        else
            pass

function main()
    variable slots = [Slot.word("hello"), Slot.number(1)]
    constant (front, back) = slots.editsplitat(1)
    confuse(move front, move back)
```

```output
hello
```

### Overlapping ranges {#example-ranges}

A range index lends exactly the elements it selects, so two ranges passed for editing to one call must not share an element ([Section 5.5](#loans){.xref}).

```huros-reject
function shift(editview of integer first, editview of integer second)
    first[0] = second[0]

function main()
    variable values = [1, 2, 3, 4]
    shift(edit values[0 until 3], edit values[2 until 4])
```

```diagnostic
error H0404 in shift.huros at line 6, column 11
  values[0 until 3] and values[2 until 4] share element 2

   6 |     shift(edit values[0 until 3], edit values[2 until 4])
     |           ^^^^^^^^^^^^^^^^^^^^^^  ^^^^^^^^^^^^^^^^^^^^^^ both lent for editing

  why: two editviews of one element would let shift write it through either
  help: pass disjoint ranges, or split values with editsplitat
```

```huros
function shift(editview of integer first, editview of integer second)
    first[0] = second[0]

function main()
    variable values = [1, 2, 3, 4]
    shift(edit values[0 until 2], edit values[2 until 4])
    print("{values[0]}")
```

```output
3
```

### Reading before assignment {#example-uninitialized}

```huros-reject
function boolean ready()
    return false

function main()
    variable integer total
    if ready()
        total = 1
    print("{total}")
```

```diagnostic
error H0501 in total.huros at line 8, column 13
  total may be read before it has a value

   5 |     variable integer total
     |                      ^^^^^ declared without a value
   6 |     if ready()
     |        ^^^^^^^ when this condition is false, total is not assigned
   8 |     print("{total}")
     |             ^^^^^ read here

  help: give total an initial value, or assign it in an else branch
```

```huros
function boolean ready()
    return false

function main()
    variable integer total
    if ready()
        total = 1
    else
        total = 0
    print("{total}")
```

```output
0
```

### Text that outlives its loop iteration {#example-region}

```huros-reject
function main()
    constant items = [1, 2, 3]
    variable label = ""
    for item in items
        label = "item {item}"
    print(label)
```

```diagnostic
error H0408 in label.huros at line 5, column 17
  this text is stored in the result region of the loop body and cannot outlive it

   3 |     variable label = ""
     |              ^^^^^ declared outside the loop
   5 |         label = "item {item}"
     |                 ^^^^^^^^^^^^^ created once per iteration

  why: keeping it would leave one copy per iteration in the region until main returns
  help: build the text in a strings.text with an allocator, or use it inside the loop
```

```huros
import memory
from strings import text

function main()
    constant items = [1, 2, 3]
    variable label = text(memory.heap)
    for item in items
        label.clear()
        label.append("item {item}")
    print(label)
```

```output
item 3
```

### A residual check where none is allowed {#example-forbid}

```huros-reject
pragma checks forbid bounds
function integer increases(view of integer values)
    variable count = 0
    for index in 0 until values.length
        if values[index + 1] > values[index]
            count += 1
    return count
```

```diagnostic
error H0701 in increases.huros at line 5, column 12
  this index needs a run-time bounds check, which pragma checks forbid does not allow

   1 | pragma checks forbid bounds
     | ^^^^^^^^^^^^^^^^^^^^^^^^^^^ run-time bounds checks are forbidden in increases
   5 |         if values[index + 1] > values[index]
     |            ^^^^^^^^^^^^^^^^^ known: index < values.length; index + 1 is not bounded

  help: iterate over 1 until values.length and compare values[index] with values[index - 1]
```

The rejected function also contains a real defect: on the last iteration it reads past the end. The accepted version below has no residual bounds checks; both accesses are proved by the facts `1 <= index` and `index < values.length`. The addition to `count` keeps its overflow check, which `pragma checks forbid bounds` allows.

```huros
pragma checks forbid bounds
function integer increases(view of integer values)
    variable count = 0
    for index in 1 until values.length
        if values[index] > values[index - 1]
            count += 1
    return count
```

### A fact that a later operand removes {#example-condition-order}

The facts of a condition follow its evaluation, so a comparison stops proving an access once a later operand of `and` lends the compared local for editing ([Section 5.10.1](#flow-facts){.xref}).

```huros-reject
function boolean advance(edit unsignedinteger position)
    position += 1000
    return true

pragma checks forbid bounds
function integer peek(view of integer values)
    variable unsignedinteger index = 0
    if index < values.length and advance(edit index)
        return values[index]
    return 0
```

```diagnostic
error H0701 in peek.huros at line 9, column 16
  this index needs a run-time bounds check, which pragma checks forbid does not allow

   5 | pragma checks forbid bounds
     | ^^^^^^^^^^^^^^^^^^^^^^^^^^^ run-time bounds checks are forbidden in peek
   8 |     if index < values.length and advance(edit index)
     |                                          ^^^^^^^^^^ lent for editing after the test
   9 |         return values[index]
     |                ^^^^^^^^^^^^^ no fact bounds index here

  why: the edit loan removes the fact that the comparison added
  help: compare index after the call that changes it
```

```huros
function boolean advance(edit unsignedinteger position)
    position += 1000
    return true

pragma checks forbid bounds
function integer peek(view of integer values)
    variable unsignedinteger index = 0
    if advance(edit index) and index < values.length
        return values[index]
    return 0

function main()
    print("{peek([7])}")
```

```output
0
```

### An overflow at run time {#example-overflow}

The following program is accepted. It prints five lines on standard output and then stops with the trap report on standard error when the counter passes 255.

```huros
function main()
    variable unsignedinteger8 level = 250
    for step in 0 until 10
        level += 1
        print("{step}: {level}")
```

```output
0: 251
1: 252
2: 253
3: 254
4: 255
```

```stderr
trap T0002 in level.huros at line 4, column 9, in function main
  integer overflow: 255 + 1 does not fit in unsignedinteger8
```
