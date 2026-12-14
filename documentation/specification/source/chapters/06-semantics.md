# Program semantics {#semantics}

## Evaluation order {#evaluation-order}

Huros fixes the order of evaluation so that a program has one meaning on every target. (G2, G3)

- Operands of binary operators are evaluated left to right. `and` and `or` evaluate their right operand only when the left operand does not decide the result.
- The arguments of a call are evaluated left to right after the callee expression, and the receiver of a method call is evaluated first. Loans for the call are created after all arguments are evaluated ([Section 5.5](#loans){.xref}).
- In an assignment, the index expressions of the target place are evaluated first, then the value, then the old value of the place is destroyed and the new value stored. A compound assignment evaluates the target place once.
- The holes of an interpolated string are evaluated left to right, each completely, before any text of the literal is formatted ([Section 2.9.5](#interpolation){.xref}). The elements of tuple and array literals, and the positional and named arguments of a type call, are evaluated in the order written. In an index expression `a[i]`, `a` is evaluated before `i`.
- The fallback of `else` is evaluated only when the left operand is absent or failed.
- Integer and floating-point expressions are evaluated in the order written; the compiler does not reassociate them, except floating-point operations under `pragma floatingpoint relaxed`.

## Initialization and destruction {#initialization}

**Definite initialization.** A local declared without an initializer must be assigned on every path before it is read (`H0501`). A `constant` declared without an initializer may be assigned exactly once on every path (`H0502`), which allows a constant to be computed by an `if` or `match` without making it a variable. A structure is constructed with all of its fields at once, so a partially constructed structure never exists. `memory.uninitialized of T` provides storage that is filled later; reading it is unchecked.

```huros
function string sizename(integer bytes)
    constant string name
    if bytes < 1024
        name = "small"
    elseif bytes < 1048576
        name = "medium"
    else
        name = "large"
    return name
```

**Cleanup.** A module may declare `function cleanup(edit T value)` for a structure or enumeration type T that it declares. When a value of T is destroyed, its cleanup function runs, then its fields are destroyed. A type with a cleanup function is not copyable. A cleanup function cannot fail and cannot be called directly; it runs exactly once for each value that is destroyed. Because the language calls it on its own, it may not be an `unchecked function` (`H0330`).

**Order.** Local values are destroyed in reverse order of declaration when their block ends, after the block's deferred statements have run and before the block's result region storage is released ([Section 5.7](#result-regions){.xref}). Temporaries are destroyed at the end of the statement that created them, in reverse order of creation, before the statement's storage is released. Fields are destroyed in reverse declaration order, and array elements from the last to the first. A moved value is not destroyed by its old place ([Section 5.4](#ownership){.xref}).

**Ending a value without cleanup.** `memory.forget(take T value)` ends a value without running its cleanup function. It is checked code, because skipping cleanup can leak resources but cannot make memory unsafe.

**Traps.** When a program traps, no cleanup function and no deferred statement runs; the operating system reclaims the process's resources ([Section 6.13](#traps){.xref}).

**Module-level values.** Module-level variables and constants are never destroyed: when `main` returns, the process ends without running their cleanup functions, so a thread that is still running, such as a detached one, never sees one destroyed.

## Error handling {#errors}

Errors are values. A function that can fail declares the error type with `fails`; any type may be an error type, and an enumeration is the usual choice. `fail expression` ends the function with that error. There are no exceptions, and no unwinding tables are generated. (G1, G3)

A call of a failable function must be handled at the call site; leaving it unhandled is error `H0306`. It is handled by one of the forms below, or by any other use of its value as an `outcome of (T, E)`, such as testing it with `is` or passing it to `ignore`.

| Form | Effect |
|---|---|
| `try call` | On failure, the enclosing function fails with the same error. The enclosing function's error type must be the same type, or an enumeration with exactly one variant whose single payload has the callee's error type, in which case the error is wrapped in that variant. |
| `must call` | On failure, the program traps with `T0004`; the trap report includes the error's text when its type is `printable`. |
| `call else fallback` | On failure, the fallback is used; the error is discarded. |
| `constant result = call` | The value has type `outcome of (T, E)`. Every bound outcome must be used, whether it comes from a failable call or from any other expression, such as the item of a loop (`H0307`). |
| `match call` | Cases `success(value)` and `failure(error)` handle both outcomes. |

The same forms apply to optional values: `try` returns `none` from a function whose result type is optional, `must` traps on `none`, and `else` supplies a value. In a function that declares `fails E`, `try` cannot be applied to an optional because there is no error value to report; `else fail` supplies one.

A function's `from` clause covers its error value as well as its result, so an error may carry a view of an argument. An error value follows every rule for results: in a function with a `from` clause its anchors must be static or covered by the clause, as for the result (`H0415`), and only a function without a clause may report a fresh error, whose storage belongs to the calling statement, so the region is not released along a path that reports it ([Section 5.7](#result-regions){.xref}).

```huros
import strings

enumeration ConfigError
    missingseparator
    badnumber(strings.parseerror cause)

function integer readport(string line) fails ConfigError
    constant parts = strings.splitonce(line, "=") else fail ConfigError.missingseparator
    constant port = try strings.parseinteger(parts.1)
    return port

function main()
    constant port = readport("port=8080") else 80
    print("port {port}")
```

```output
port 8080
```

`try strings.parseinteger(...)` wraps the `strings.parseerror` into `ConfigError.badnumber`, because that is the only variant of `ConfigError` whose payload has that type.

**Cost.** A failable function returns its result and a discriminant together, in registers when they fit. Handling a failure costs one branch on the discriminant at each call site, which is what a hand-written error code costs. (G1)

**`main`.** The entry of a hosted program is the function `main`, which has no parameters and the result type `nothing`, usually by omitting it, which rule 6 of [Section 4.17](#inference){.xref} then infers; a program reads its arguments and environment through the `process` module. `main` may declare `fails E`. When it returns, the process exits with status 0; if it fails, the program writes `error:` followed by the error's text to standard error, when E is `printable`, and exits with status 1; `process.exit` ends the process with any other status. A `main` with parameters or with another result type is error `H0323`.

## Pattern matching {#pattern-semantics}

The subject of a `match` is evaluated once. When the subject is a place, payload bindings are read loans of the matched parts; `match edit place` makes them edit loans; when the subject is a temporary value, bindings receive the parts by ownership. Cases are tried in order. A guard is evaluated only when its patterns match, and may refer to the bindings, which are read loans of the matched parts while it runs, whatever the subject; parts move into bindings by ownership only once the guard holds, so a case whose guard is false takes nothing and a later case can bind the same parts.

Exhaustiveness is decided at compile time for enumerations, `boolean`, optionals, outcomes, tuples of these, and integer types, counting only cases without a guard: a guarded case covers no value, because its guard may be false. A `match` without `else` whose unguarded cases do not cover every value of its subject, or whose subject has any other type, is error `H0305`, which names one value that is not covered. So `case true if amount > 0` and `case false` do not cover a `boolean`. A case that no value can reach is warning `W0314`.

## Closures {#closures}

A nested function, and an anonymous function, may use local names of the enclosing function. Each such use is a **capture**. Captures are loans by default: a variable that the closure only reads is captured by a read loan, and a variable it assigns or edits is captured by an edit loan. The `take` clause instead captures the named variables by ownership: a copyable value is copied and any other value is moved into the closure. (G3)

A closure is a value. Its anchor set is the set of its captured loans together with the anchors of the values it owns, so the ordinary rules of [Chapter 5](#safety){.xref} decide where it may go: a closure that captures loans can be called, passed to a function and stored in a local, but cannot outlive the variables it captures. A closure that captures nothing by loan and owns only unanchored values satisfies `unanchored` and may be stored anywhere, and, when it is also `sendable`, sent to another thread ([Section 6.8](#concurrency){.xref}).

A closure that assigns or edits a variable it captured, by loan or by ownership, is an **editing closure**. Calling it requires edit access to it, so a function that accepts one declares the parameter in `edit` or `take` mode, and two editing closures over the same variable cannot be alive at the same time ([Section 5.12](#example-race){.xref}). An editing closure cannot be coerced to an erased function type, whose values are copyable ([Section 4.11](#function-types){.xref}).

A nested function's name is in scope in the rest of the enclosing block after its declaration, but not in its own body or before it, so nested functions are never recursive and never call each other in a cycle; a recursive helper is declared at module level, where it captures nothing (`H0201`). A variable captured by ownership belongs to the closure's state and is destroyed with the closure, so inside the closure it counts as a local for what may refer to it: no loan of it may be stored outside the closure or returned from it. It also outlives each call of the closure, so it may not receive a loan of a call's locals or parameters, or a fresh value ([Section 5.6](#anchors){.xref}). A closure may move a captured variable only when it captures that variable by ownership, through its `take` clause; moving a variable captured by a loan is error `H0421`. A closure that moves out of a variable it owns, or out of part of one, is a **consuming closure**. Calling it consumes it: the call needs the closure by ownership and leaves the place that held it empty, so it runs at most once and a second call is error `H0401`. A consuming closure cannot be coerced to an erased function type (`H0418`). A closure is copyable when it is neither editing nor consuming and all its captures are copyable.

**Call capability.** Every callable value has one of three call capabilities: a consuming closure is called by **ownership**, an editing closure through **edit access**, and every other closure and every function value through a **read loan**, any number of times. A bound by a function type states the capability that generic code may use. `F is function R (P)` lets the generic body call F through a read loan; `F is edit function R (P)` lets it call F only through edit access; `F is take function R (P)` lets it call F only by ownership, which consumes F. A callable satisfies a bound that asks for no more than its own capability: every callable satisfies a `take function` bound, every callable that is not consuming satisfies an `edit function` bound, and only callables that are neither editing nor consuming satisfy a plain `function` bound. The generic body is checked against its bound: it calls F only with the access the bound allows, and it passes F on only to parameters whose bounds ask for no more. A violation of either check is error `H0418`, so the capability of a closure is respected through any number of generic calls.

Each closure has its own type, a structure holding its captures. A generic function whose parameter is bounded by a function type is specialised for each closure, so the call is direct and can be inlined. The erased form `function R (P)` is two addresses, the code and the closure's state, and its calls are indirect. When a function returns one of its nested closures as an erased value, on its own or as part of a returned value, the closure's state is placed in the caller's result region ([Section 5.7](#result-regions){.xref}). Releasing region storage destroys nothing, so a closure that owns a value with a cleanup function, as a capture or inside one, cannot be returned as an erased value in either way (`H0418`); `memory.box` holds a closure for longer. No closure ever allocates on the heap implicitly. (G1)

```huros
function function integer (integer) makeadder(integer amount)
    function add(integer value) take amount
        return value + amount
    return add

function main()
    constant addfive = makeadder(5)
    print("{addfive(10)}")
```

```output
15
```

## Generics and conformance {#generic-semantics}

**Checking.** A generic declaration is checked once, at its definition, against the bounds in its `where` clause or type parameter list. Only the operations those bounds provide may be applied to values of a type parameter. Each use of a generic declaration checks its bounds against the type arguments, at the site of the use; for `plain`, which includes the visibility of fields, that site decides the result ([Section 4.17](#generics){.xref}).

**Exclusive type arguments.** How a `read`-mode argument is passed depends on its type: a copyable value is copied, an exclusive value, which is an edit loan, an editview or an `editdynamic` value, is moved or re-lent, and any other value is passed by a read loan ([Section 5.5](#loans){.xref}). A generic body is checked once, without knowing which case applies to a type parameter. A type parameter that is the type of a parameter in `read` mode written without a mode, in the generic declaration or in a function type of its bounds, therefore does not accept an exclusive type argument, and an interface whose required functions take the conforming type that way is not satisfied by an exclusive type; either is error `H0301`. A parameter written with `read` before its type is in the same mode as one written without a mode ([Section 3.2.1](#function-declarations){.xref}), so the rule covers both spellings. Inside a generic body, a type parameter that the rule does not restrict and that no `copyable` bound excludes from being exclusive may stand for an exclusive type; giving a value of it, or the parameter as a type argument, where another function's restricted type parameter is expected is error `H0301` at the generic declaration, so whether a body is accepted never depends on how it is instantiated. Otherwise generic code could pass one exclusive value twice, as [Section 5.12](#example-generic-exclusive){.xref} shows.

**Specialisation.** Each combination of type and value arguments used in the program produces one specialised copy of the declaration. Identical machine code produced for different arguments may be merged by the linker. No type information exists at run time.

**Conformance.** A type X satisfies an interface I when, for each required function of I that has no default body, a function with the same name and a matching signature (with X substituted for the conforming type) is declared in the module that declares X or in the module that declares I. Signatures match only when their `from` clauses agree. A requirement with a `from` clause is satisfied only by a function that also has one, naming only parameters at positions that the requirement's clause names; such a function cannot return a fresh value. A requirement without a `from` clause is satisfied only by a function without one. Generic code and calls through `dynamic` values place a result by the requirement's signature, so this agreement is what keeps them from losing either a dependency or a fresh value's owner ([Section 5.12](#example-conformance-from){.xref}). A required `unchecked function` is satisfied only by an unchecked function, and a required function that is not unchecked only by a function that is not, so the language never calls an unchecked function on its own, through an operator, an interpolation, a loop or a hash collection; conforming to an interface with unchecked requirements is itself audited. Required functions with default bodies use the default when no such function exists. Associated types are determined by matching the signatures. Functions declared in any third module are never considered, which makes conformance **coherent**: whether X satisfies I, and through which functions, is the same in every module of every program. Two candidate functions for one requirement are error `H0308`; a third-module function that would otherwise satisfy a requirement is reported with error `H0901` to explain why it does not count.

**Operators.** An operator applied to values of a declared type calls the function of the corresponding prelude interface: `+` calls `add`, `-` calls `subtract`, `*` calls `multiply`, `/` calls `divide`, `%` calls `remainder`, unary `-` calls `negate`, `==` and `!=` call `equals`, and `<`, `<=`, `>` and `>=` call `compare`. Bitwise operators apply only to integer and vector types.

**Names.** Within one module, two functions may share a name only if their first parameter types, with each function's type parameters standing for any type, do not unify, so `f(list of T x)` and `f(list of integer x)` may not (`H0205`). A call selects among them by the type of its first argument, so that a module can declare `compare` for each of several types without any other form of overloading: it selects the function whose first parameter type that type matches without a coercion, of which there is at most one, and otherwise the one function whose first parameter it reaches by an implicit coercion of [Section 4.18](#conversions){.xref}; a call that reaches none, or several, is error `H0301`. So the prelude declares `format` for arrays and for views, and an array selects the first, and `hashing` declares `feed` for `integer` and for `optional of integer`, and an `integer` selects the first. When the type of the first argument comes only from the call's context, as for a literal, the argument takes the default type of rule 5 of [Section 4.17](#inference){.xref} for the selection, so `hashing.feed(42, edit state)` selects the function for `integer`. Functions named `create` are the one exception: a module declares at most one `create` per type it declares, it is selected by its result type, and it is called only through type calls (`H0326`; [Section 3.4](#calls){.xref}).

## Compile-time evaluation {#compile-time}

A module-level constant whose value depends on itself, through other constants of any module of the package, is error `H0321`. The following are evaluated at compile time: initializers of module-level constants and variables, default values of parameters and fields, array lengths and other value arguments of generic types, explicit enumeration values, conditions of `pragma when`, arguments of `staticassert`, and the operand of `compiletime(expression)`.

The compile-time evaluator executes the checked program representation with the same semantics as the target: integer widths, layout and `target` properties are those of the compilation target. It supports every checked operation. It rejects unchecked operations, foreign calls, thread creation, input and output other than `embedfile`, and reads of module-level variables (`H0316`). A trap during compile-time evaluation is error `H0318`, which reports the trap code and the evaluation path. Evaluation is limited to 100 million operations per declaration by default (`build.compiletimelimit`); exceeding the limit is error `H0317`. Evaluation is deterministic, so compile-time results do not depend on the host machine. The value of a module-level constant, and of `compiletime(...)` inside a function, becomes read-only static data, together with every block of storage that the value refers to, such as the temporary array behind a view of an array literal or text built by interpolation, so `constant view of integer primes = [2, 3, 5]` refers to static storage. Because that data is read-only, the value may not have interior mutability or contain an exclusive value (`H0314`). The initial value of a module-level variable becomes writable static data and may have interior mutability. `regionview` cannot be evaluated at compile time (`H0316`). A value that holds the address of a module-level function, such as a `foreignfunction` or `hardware.handler` value, evaluates to a relocation that the linker fills in.

**Configuration conditions.** A configuration condition is an expression built only from literals, the properties of the `target` module, the variants of the enumerations those properties have, written without their type name as in `target.os == windows`, and the operators `and`, `or`, `not`, `==` and `!=`; it may name nothing else, so it can be evaluated before any other name is resolved. The resolver evaluates every condition first, using the properties of the compilation target, and then resolves only the declarations and branches that the conditions select. `pragma when condition` before a declaration includes the declaration only when the condition holds. An `if` statement whose condition is a configuration condition has its unselected branches parsed but not resolved or type-checked, so they may name declarations that exist only on other targets.

```huros
pragma linkname "getpid"
pragma when target.os != windows
foreign function integer32 systemprocessid()

function integer32 currentprocess()
    if target.os == windows
        return 0
    else
        unchecked "getpid has no preconditions"
            return systemprocessid()
```

## Concurrency and parallelism {#concurrency}

Huros programs run on operating-system threads created by the `threads` module. There are no coroutines and no runtime scheduler (G1); parallel work, structured or not, is expressed with ordinary functions and closures checked by the rules of [Chapter 5](#safety){.xref}.

**Thread-safety properties.** The compiler derives two properties for every type.

- **sendable**: a value can be moved to another thread, or an edit loan of it can be used by another thread.
- **shareable**: read loans of a value can be used by several threads at the same time.

The properties are derived as follows.

- Scalars and `string` are sendable and shareable.
- A structure, tuple, array, optional or enumeration is sendable or shareable when all its components are, so the properties of a generic type follow from its type arguments.
- `read T` and `view of T` are sendable and shareable when T is shareable. `edit T` and `editview of T` are sendable when T is sendable, and are never shareable.
- A closure is sendable when all its captures are, and shareable when all its captures are shareable and it is not an editing closure. An erased function value is neither ([Section 4.11](#function-types){.xref}).
- `dynamic of I` is a read loan, so like `read T` it is sendable and shareable only when the interface I requires its conforming type to be shareable, as in `interface job of T where T is shareable`. `editdynamic of I` is sendable when I requires `sendable`, and is never shareable. `memory.box of (dynamic of I, A)` owns its value, so it is sendable when I requires `sendable` and A is sendable.
- Pointers are neither.

**Types built on pointers.** The compiler cannot derive either property for a type that holds pointers, such as a container that owns its elements through an allocator. Such a type states the property with `pragma assume`, which is an unchecked assertion listed in the audit report. `pragma assume sendable "reason"` asserts that the type is sendable whenever all its type arguments are sendable, and likewise for `shareable`. Another condition is written after `when` as pairs of a type parameter and a property: `pragma assume shareable when T sendable "reason"` makes the type shareable whenever its argument T is sendable. The library's types that hold pointers or system handles have the following properties; all other library types derive theirs from their components. Every condition in the table covers all type arguments of its type, except where the row names fewer and states why.

| Types | Sendable when | Shareable when |
|---|---|---|
| `collections.list`, `map`, `set`, `deque`, `priorityqueue`, `fixedlist`, `pool`; `memory.box`; `memory.uninitialized`; `strings.text`; `io.bufferedreader`, `io.bufferedwriter` | all type arguments are sendable | all type arguments are shareable |
| `memory.cell` | `T` is sendable | never, since it changes through read loans |
| `memory.arena` | always | never, since it allocates through read loans |
| `memory.shared` | never | never |
| `memory.atomicshared` | `T` is sendable and shareable, and `A` is sendable | the same |
| `memory.heapallocator`, `memory.fallibleheapallocator`, `atomics.atomic` | always | always |
| `sync.mutex` | `T` is sendable | `T` is sendable |
| `sync.sender`, `sync.receiver` | `T` and `A` are sendable, because the endpoint destroyed last releases the buffer through `A` on its own thread | the same |
| `sync.readwritelock` | `T` is sendable | `T` is sendable and shareable, because several readers use the value at the same time |
| `sync.condition`, `sync.barrier`, `sync.semaphore`, `sync.once` | always, given their bounds | always, given their bounds |
| `sync.guard`, `sync.readguard`, `sync.writeguard`, `threads.group` | never: they belong to the thread that created them | never |
| `threads.handle` | `R` is sendable | `R` is sendable |
| `io.stream`, `io.poller`, `filesystem.file`, `filesystem.directorylisting`, `network.tcplistener`, `network.tcpstream`, `network.udpsocket`, `process.child`, `hardware.register` | always | always, since every function that changes them takes an edit loan |
| `gpu.device`, `gpu.devicebuffer`, `gpu.kernelmodule` | never: they are used on the thread that opened the device | never |

**Threads.**

- `threads.spawn(task)` runs a closure on a new thread and returns a handle, which is passed to `threads.wait` for the result or to `threads.detach`; a handle destroyed without either waits for its thread to finish. The closure and its result must be `sendable` and `unanchored`, because the new thread may outlive the caller's locals and its result region ends with it.
- `threads.join(first, second)` runs two closures in parallel and returns when both have finished. Because it returns only after both have finished, the closures may hold loans of the caller's locals; they need only be `sendable`.
- `threads.scope(body)` passes a group to `body`; closures started with `group.start(task)` may hold loans of anything that outlives the `scope` call, and all of them have finished when `scope` returns.
- `threads.parallelfor(range, body)` calls `body` for each index of a range on several threads; `body` must be `shareable`.

```huros
import threads

function integer total(view of integer values)
    variable sum = 0
    for value in values
        sum += value
    return sum

function main()
    constant numbers = [4, 8, 15, 16, 23, 42]
    constant halves = numbers.splitat(3)
    variable leftsum = 0
    variable rightsum = 0
    function sumleft()
        leftsum = total(halves.0)
    function sumright()
        rightsum = total(halves.1)
    threads.join(move sumleft, move sumright)
    print("{leftsum + rightsum}")
```

```output
108
```

The two closures edit different variables and read shared, immutable views, so the call is accepted. If both edited `leftsum`, the second closure would be rejected with `H0403`, as in [Section 5.12](#example-race){.xref}.

**Memory model.** A program without data races, which every checked program is, whose atomic operations all use the ordering `sequential`, behaves as if the operations of all threads were interleaved in some order consistent with each thread's program order. With weaker orderings, a program has exactly the behaviours that LLVM's memory model allows for those orderings: its non-atomic accesses are ordered by the happens-before relation that the atomic operations and fences induce, so in a program without data races every non-atomic read sees the last write before it in that order, while atomic operations may show results that no interleaving gives, as two threads that each store to one variable and then load the other can both load the old values. Atomic operations take an ordering from `atomics.ordering`: `relaxed`, `acquire`, `release`, `acquirerelease` and `sequential`, with the semantics of LLVM's monotonic, acquire, release, acq_rel and seq_cst orderings. Fences are `atomics.fence(ordering)`. Atomic types exist for integers up to 64 bits, `boolean` and pointers on every target that can provide them, which [Appendix B](#feasibility){.xref} records as an assumption for every target in the matrix, and for 128-bit integers where `target.hasfeature("atomic128")` holds. The BPF targets provide only 32-bit and 64-bit atomics, for integers and pointers, without minimum and maximum, as [Appendix B](#feasibility){.xref} records. A program that uses an atomic type or operation its target cannot provide is rejected with `H0207`. (G4)

**Thread-local storage.** A module-level variable declared with `pragma threadlocal` has one instance per thread. It follows the rule for all module-level variables ([Section 3.2.6](#binding-declarations){.xref}): checked code may only read it and lend it for reading, and only when its type is shareable, because a signal or interrupt handler running on the same thread reaches the same instance. Each instance ends when its thread ends, so a loan of a thread-local variable, or of any part of it, counts as a loan of a local in every function: it is never returned (rule R7, `H0407`) and never stored into a place rooted in a parameter or a captured variable (rule R8, `H0416`), and so it never outlives the calls on its own thread. Per-thread state that checked code changes is kept in locals and passed as parameters; `pragma threadlocal` serves unchecked code such as allocator caches.

**Event-driven input and output.** `io.poller` waits for readiness of many sockets and files at once. A server keeps the state of each connection in an ordinary structure and advances it when the poller reports readiness. This is how servers handle many connections without coroutines (G6).

**GPU kernels.** A function with `pragma callingconvention ptxkernel` compiled for the `nvptx64-nvidia-cuda` target is a GPU kernel. Every GPU thread runs the kernel with the same arguments. Kernel parameters are views of shareable types, which all threads read, values of plain copyable types such as a scale factor, which every thread receives a copy of, and `gpu.outputview of T` in `take` mode, whose only element access, `mine()`, returns the element at the thread's global index; a kernel parameter of any other type is error `H0809`. The global index is the thread's position in the whole launch, counting through all three dimensions of the block and of the grid, so distinct threads of one launch have distinct global indices and write distinct elements. Launching a kernel from host code is an unchecked call, since the host compiler cannot verify the kernel's signature across the device boundary; its obligations include that the memory of each output does not overlap the memory of any other argument ([Section 9.27](#library-gpu){.xref}). Under those obligations, data races between GPU threads are excluded by construction. Shared block memory is reached only through unchecked operations of the `gpu` module, because its safety depends on barrier placement that the compiler does not verify.

## Modules, packages and visibility {#modules}

A **[module]{.ix}** is one source file. A **[package]{.ix}** is a directory with a manifest ([Section 8.7](#manifest){.xref}); its modules live in the `source` directory. The path of a module is the package name followed by its directory path within `source` and its file name, joined by dots: `source/net/http.huros` in the package `web` is `web.net.http`.

The first word of an import path is a standard library module, a dependency named in the manifest, or the current package's own name. A package name that equals a standard library module, and a dependency name that equals a standard library module or the package's own name, are error `H0206` when the manifest is read, so an import path always has one meaning.

A declaration is visible only inside its module unless it is marked `export`. Fields are exported individually. Enumeration variants and interface members are visible wherever their declaration is. A package may list modules in `package.private`; other packages cannot import those modules (`H0203`). `export from module import name` re-exports a name.

Modules of one package may import each other in cycles, because every module's interface consists of declared signatures. Packages form an acyclic graph (`H0204`). There are no module initializers: every module-level value is computed at compile time, so the order of modules has no effect at run time.

A name is looked up in the enclosing blocks from the innermost outward, then among the module's declarations, then among imported names, then in the prelude. Two declarations of one name in one scope are error `H0205`, except functions whose first parameter types do not unify ([Section 6.6](#generic-semantics){.xref}).

## Foreign function interface {#ffi}

A `foreign` declaration describes a function or variable that the linker resolves to code or data outside Huros. Calling a foreign function, using it as a function value, and using a foreign variable require an unchecked context. A foreign declaration is itself an audited unchecked construct, together with its `pragma library`: linking a library runs its initializers and may replace symbols even when no declared function is called, so the audit report lists every foreign declaration, and `build.unchecked = "deny"` rejects it (`H0802`).

- `pragma linkname` gives the symbol name; without it the Huros name is used.
- `pragma callingconvention` gives the convention; foreign functions default to `system`, the target's standard convention for calls between separately compiled languages, such as the System V convention on Linux, the Microsoft x64 convention on Windows and AAPCS64 on 64-bit Arm.
- `pragma library` names a library to link; `pragma variadic` passes extra arguments with the target's variadic convention.

Only **foreign-compatible** types may appear in foreign signatures (`H0803`): integers of widths 8, 16, 32 and 64, `integer` and `unsignedinteger`, `float32` and `float64`, `boolean`, `pointer of T`, `optional of pointer of T`, structures with `pragma layout system` whose fields are foreign-compatible, enumerations with a representation, and `foreignfunction of S` and `optional of foreignfunction of S` for callbacks.

**Callbacks.** `foreignfunction of S`, where S is a function type whose parameter and result types are foreign-compatible, is the address of a module-level Huros function declared with `pragma callingconvention system` and that signature, one address in size. The function's name converts to it where a `foreignfunction of S` is expected, which is an unchecked operation, because the value is meant for foreign code that will call it later ([Section 5.11](#unchecked){.xref}): its obligation is that foreign code calls it only with valid arguments, on a thread that A2 of [Section 5.2](#safety-boundary){.xref} describes, and, when the call can interrupt other code, such as a signal handler, that the function and everything it calls use only operations that are safe at that moment, which excludes allocators, locks and `print`, and allocation in the result region unless the function has `pragma region` ([Section 5.7](#result-regions){.xref}). `optional of foreignfunction of S` represents a callback that may be absent, with zero as `none`. Both are copyable.

**Code at run-time addresses.** A `foreignfunction of S` is also how Huros calls code whose address it learns only at run time: a function of a library that the program loads itself, an entry of a table that firmware or a driver provides, or a BPF helper. In an unchecked context, `foreignfunction of S.fromaddress(value)` makes one from an address, and a call written like any other, `f(arguments)` for a constant, variable or parameter f of type `foreignfunction of S`, calls the code with the signature S and the `system` convention. Both are unchecked operations ([Section 5.11](#unchecked){.xref}): the address is the entry of code with exactly that signature and convention, or on BPF targets the number of a kernel helper with that signature ([Section 6.12](#hardware){.xref}), and the code behaves as A2 requires. Checked code may hold and copy these values but not call them; it calls Huros functions by name or through ordinary function values. A structure with `pragma layout system` may have fields of type `foreignfunction of S` and `optional of foreignfunction of S`, so a table of entries that firmware or a driver provides is declared as an ordinary structure and read through a pointer. To call an entry, the program binds it to a name first, since `table.entry(arguments)` calls a function named `entry`. The following function writes text through the console output protocol of the system table that UEFI firmware passes to the entry function, declaring each table only up to the member it uses:

```huros
pragma layout system
structure tableheader
    unsignedinteger64 signature
    unsignedinteger32 revision
    unsignedinteger32 headersize
    unsignedinteger32 checksum
    unsignedinteger32 reserved

pragma layout system
structure textoutput
    foreignfunction of (function unsignedinteger (pointer of textoutput, boolean)) reset
    foreignfunction of (function unsignedinteger (pointer of textoutput,
            pointer of unsignedinteger16)) outputstring

pragma layout system
structure systemtable
    tableheader header
    unsignedinteger firmwarevendor
    unsignedinteger32 firmwarerevision
    unsignedinteger consoleinhandle
    unsignedinteger consolein
    unsignedinteger consoleouthandle
    optional of pointer of textoutput consoleout

documentation
    Writes text to the firmware console and returns its status; none without a console.
    safety table is the system table the firmware passed in, and text ends with a zero
unchecked function optional of unsignedinteger writeconsole(pointer of systemtable table,
        view of unsignedinteger16 text)
    unchecked "the safety field guarantees the table, its console and the final zero"
        constant output = table.load().consoleout else return none
        constant write = output.load().outputstring
        return write(output, text.start)
```

Members that the program does not use, or that may be zero, are declared as `unsignedinteger` or optional pointers, so that loading the table never produces an invalid pointer.

Text crosses the boundary explicitly: `strings.zeroterminated(text)` returns a fresh copy with a terminating zero byte, and the unchecked function `strings.fromzeroterminated(address)` reads one back and validates its encoding.

A Huros function becomes callable from foreign code when it is exported, has `pragma linkname`, which on a definition is an audited assumption pragma ([Section 5.11](#unchecked){.xref}), and `pragma callingconvention system`, and uses only foreign-compatible types. A trap inside it ends the process; no unwinding crosses the boundary. Called on a thread that the program did not create, such a function, like a callback, has a result region only when it has `pragma region` ([Section 5.7](#result-regions){.xref}).

```huros
pragma linkname "write"
pragma callingconvention system
foreign function integer systemwrite(integer32 descriptor, pointer of unsignedinteger8 data,
        unsignedinteger count)

function integer writestandardoutput(view of unsignedinteger8 bytes)
    if bytes.length == 0
        return 0
    unchecked "bytes is a valid view, so start and length describe readable memory"
        return systemwrite(1, bytes.start, bytes.length)
```

## Allocators {#allocators}

Huros has no implicit allocator. Every type that allocates is constructed with an **[allocator]{.ix}** value, and the allocator's type determines what happens when memory runs out. (G1)

- An allocator is a value of a type that satisfies `memory.allocator`, which declares an associated type `failure` and the functions `allocate`, `release` and `resize`. Implementing it requires unchecked code.
- `memory.heap` is the operating system's heap. Its failure type is `never`: exhaustion traps with `T0012`, so growth operations on containers that use it need no error handling.
- `memory.fallibleheap` is the same heap with failure type `memory.outofmemory`.
- `memory.arena` hands out memory from a buffer provided by the caller and releases it all at once; its failure type is `memory.outofmemory`. Containers refer to an arena through a read loan, so they cannot outlive it.

Containers take the allocator type as a type parameter with `memory.heapallocator` as its default, so `list of integer` is a list that uses the heap. A growth operation has the clause `fails A.failure`; with the heap that clause is `fails never` and the call needs no handling, while with an arena or a fallible heap the caller handles `memory.outofmemory`. Freestanding programs have no heap and use arenas and pools over static buffers.

```huros
import memory
from collections import list

function integer sumsquares(integer count) fails memory.outofmemory
    variable storage = array of (unsignedinteger8, 4096) (0)
    constant arena = memory.arena(edit storage)
    variable squares = list of integer (read arena)
    for value in 0 until count
        try squares.append(value * value)
    variable total = 0
    for square in squares
        total += square
    return total
```

Ownership graphs that are not trees use explicit library types: `memory.box` owns one heap value, `memory.shared` and `memory.atomicshared` count references for values that have several owners, and `collections.pool` stores values addressed by handles, which is the usual representation of graphs, scene trees and entity systems.

## Freestanding programs and hardware access {#hardware}

A target is **hosted** when it has an operating system and **freestanding** otherwise ([Section 8.8](#target-names){.xref}). A freestanding program has no `main`; its entry point is a function with `pragma entry`, no parameters and the result type `never`, and it must declare a trap handler with `pragma traphandler` (`H0808`). The targets with their own program model, at the end of this section, change these two rules. Modules of the hosted layer are unavailable ([Section 9.1](#library-layers){.xref}).

**Start-up code, memory map and vector table.** The support package of every freestanding target ([Section 7.9](#cross-compilation){.xref}) names a **reference board** and provides, for it, a linker script that describes the board's memory regions and start-up code that the toolchain links with the program. On a processor that starts by reading a vector table, such as the Cortex-M family, the start-up code provides the first entries of that table, which on Cortex-M processors are the initial stack pointer and the reset entry, the start-up routine. The rest of the table, up to the length that the support package records for the board, is the program's vector array described below, which the compiler completes with default entries; without such an array, every remaining entry is a default entry. A default entry calls the trap handler with trap `T0009` and the message `unexpected interrupt`. On any other processor the start-up routine is placed at the reset address. It sets the stack pointer from the linker script, copies initialized data, clears zero-initialized data and calls the entry function. A program for another board names its linker script with the manifest field `build.linkerscript`. A program that handles interrupts provides the rest of the vector table as a module-level constant array of `hardware.handler` values with `pragma section "vectors"`, an assumption pragma, which every linker script places right after the entries that the start-up code provides; on Cortex-M processors those are the initial stack pointer and the reset entry, so the array begins with the non-maskable interrupt. `hardware.handler(name)` is the only way to use a function with the `interrupt` calling convention as a value, and `hardware.defaulthandler()` fills the entries without one. An array longer than the rest of the board's table, or a second constant in the `vectors` section, is error `H0813`. A program that brings its own start-up code sets `build.startup = "none"` and declares a `naked` start-up function with `pragma linkname` of the reset symbol, as the `hardware` module's start-up functions do.

The following module counts timer ticks on a Cortex-M processor, whose system timer is entry 15 of the table, the fourteenth after the two that the start-up code provides.

```huros
import atomics
import hardware

variable atomics.atomic of unsignedinteger32 ticks = atomics.atomic of unsignedinteger32 (0)

pragma callingconvention interrupt
function systemtick()
    ignore(ticks.add(1, atomics.ordering.relaxed))

pragma section "vectors"
constant array of (hardware.handler, 14) vectors = [
    hardware.defaulthandler(), hardware.defaulthandler(), hardware.defaulthandler(),
    hardware.defaulthandler(), hardware.defaulthandler(), hardware.defaulthandler(),
    hardware.defaulthandler(), hardware.defaulthandler(), hardware.defaulthandler(),
    hardware.defaulthandler(), hardware.defaulthandler(), hardware.defaulthandler(),
    hardware.defaulthandler(), hardware.handler(systemtick)
]
```

**Other cores.** The result region, the stack limit and the trap stack of a freestanding program are per-core state, kept in a block that the processor's thread pointer register addresses: `tp` on RISC-V, the thread ID register of the exception level the program runs at on Arm64, such as `TPIDR_EL1`, and the `GS` base on x86-64. The start-up code sets up the block of the core that runs it. Another core is started only by unchecked code, typically a write to the device register that releases the core, and its obligation is that the new core gets a stack and a block of its own, in the layout that the support package documents, before it runs checked code, and that every atomic width the program uses is native on the target, since the fallback that disables interrupts keeps out only other code on the same core ([Section 9.11](#library-atomics){.xref}). Processors without such a register, such as the Cortex-M family, keep the block where the support package of the board places it: at a fixed address on a board with one core, and, on a board whose cores can each read their own number from a register, such as the core identification register of the RP2040, in an array of blocks indexed by that number, which costs one more load at each access of the block, that is at each stack comparison and each allocation in the region. Only on a board whose cores cannot tell themselves apart does Huros code run on one core.

**Targets with their own program model.** Four kinds of freestanding target differ from the model above.

- **WebAssembly without a system** (`wasm32-unknown-unknown`, `wasm64-unknown-unknown` and `wasm32v1-none`). A module has no trap handler and may have several entry functions, which the host calls: each function with `pragma entry` is exported under its own name, and its parameters and result are integers, floating-point values or nothing, so any values the host passes are valid. A foreign function with `pragma library` is imported from the host module of that name. A trap executes the `unreachable` instruction, which ends the host's call, and the host reports it. The result region is a block of linear memory, and the stack comparison applies as on every WebAssembly target. Tests and examples run in a harness module whose entry function `run` calls the test or example, and whose `report` passes the address and length of the text to the function `report` imported from the host module `huros`; the test runner provides that function, which prints the text, and calls `run`.
- **BPF** (`bpfel-unknown-none` and `bpfeb-unknown-none`). A program is a function with `pragma entry` that takes the kernel's context as `pointer of unsignedinteger8` and returns `integer64`, with `pragma section` naming its program type, such as `"socket"`; a loader outside Huros attaches it. Reading the context is an unchecked pointer operation and the section pragma is an assumption pragma, so the audit report lists every BPF program, and the kernel's verifier checks the code again when it is loaded. Every function a program calls is inlined into it, and a trap is lowered to returning -1 from the program, so there is no trap handler; recursion and calls through function values are error `H0812`. There is no result region, with or without `pragma region`, so an allocation in the region is error `H0408`, and there is no stack comparison: the compiler limits a program's stack to 512 bytes, which the kernel's verifier accepts on every kernel version and processor, and rejects a program whose stack use could exceed that once its code is generated (`H0812`, [Section 7.4](#flow-analyses){.xref}). The verifier also requires loops that it can bound, which the compiler does not check, so the kernel may refuse to load a program the compiler accepted. Kernel helpers and maps are reached from unchecked code. `foreignfunction of S.fromaddress(n)`, where n is the number of a kernel helper, gives a value whose call is compiled as a call of that helper, as helper 1 looks up an element of a map. A map is a module-level variable with `pragma section ".maps"` whose type is a structure with the system layout that describes the map in the form that the kernel's loader library reads from the program's BTF type information, which LLVM produces from the debug information that the compiler always emits for BPF targets: each number, such as the kind of map or the largest number of entries, is a field of type `optional of pointer of array of (integer32, n)`, where n is the number; the key and value types K and V are fields of type `optional of pointer of K` and `optional of pointer of V`; every field is `none`; and the debug information describes an optional pointer as a pointer. A program passes the variable's address, from `addressof`, to the helpers, and the loader replaces that address with the map it creates. Each test is wrapped in a program that calls it and returns 0, so a trap makes the program return -1; the runner loads the program with the kernel's test-run facility, and the test passes when the result is 0. Documentation examples are compiled but not run, since a program has no way to write text.
- **UEFI** (`x86_64-unknown-uefi`, `aarch64-unknown-uefi` and `i686-unknown-uefi`). The entry function takes two parameters, `pointer of unsignedinteger8 image` and `pointer of unsignedinteger8 systemtable`, which the firmware passes, and has either the result type `never` or `unsignedinteger`, the status that it returns to the firmware when it ends. The `system` convention is the one the UEFI specification gives each processor: the Microsoft x64 convention on x86-64, AAPCS64 on 64-bit Arm, and on 32-bit x86 the convention that passes arguments on the stack and has the caller remove them. Firmware services are entries of the tables the firmware passes, called through `foreignfunction` values ([Section 6.10](#ffi){.xref}); the harness of the support package reports through the system table's text output protocol in this way, and the firmware shows the text on its console.
- **GPU** (`nvptx64-nvidia-cuda`). A kernel module has no entry function and no trap handler. Its kernels are launched by a host program through the `gpu` module ([Section 6.8](#concurrency){.xref}), and a trap in a kernel ends the launch ([Section 6.13](#traps){.xref}). A kernel module has no result region, whatever `build.resultregion` or `pragma region` says, so an allocation in the region in kernel code is error `H0408` and no two GPU threads ever share a region top. Kernel code, a kernel and every function it calls, may neither recurse nor call through a function value (`H0809`), so the stack use of each thread is fixed when the driver compiles the module; the driver gives every thread of a launch a stack of at least that size, and kernel code makes no stack comparison.

**Device registers.** `hardware.register of T` performs volatile loads and stores of a device register. Creating one from an address is unchecked; using it is checked ([Section 5.11](#unchecked){.xref}). Because its stores are checked, the obligation of creating one includes that no value that checked code can store through it makes the device or the processor access memory, change memory protection or the vector table, or start execution on a core. Registers that can do so, such as DMA address and start registers, memory protection and vector table offset registers and core release registers, are not made into `register` values; they are written with unchecked volatile stores ([Section 9.2](#builtins){.xref}).

**Interrupts.** A function with `pragma callingconvention interrupt` is an interrupt handler on targets that define one; `pragma section` places vector tables. An interrupt handler without `pragma region`, together with every function that it reaches through direct calls without passing through a function with `pragma region`, is **[handler code]{.ix}**. Handler code may not allocate in the result region, since it can interrupt an allocation of the code it interrupts, and may not call through a function value or a `dynamic` value, whose callee the compiler cannot see (`H0408`). A handler with `pragma region` runs with a region in its own stack frame and may create fresh values ([Section 5.7](#result-regions){.xref}). The trap handler is not handler code: it never returns, so nothing it overwrites in the region of the code that trapped is used again. A handler shares data with the code it interrupts through module-level variables, so the rule of [Section 3.2.6](#binding-declarations){.xref} applies to it unchanged: in checked code it reads shareable variables and changes atomics, and any other access is unchecked.

**Instruction set features.** `pragma targetfeature` compiles one function for additional features. Such a function may be called from code compiled without those features, or used there as a function value, only inside the true branch of a **feature test**, a condition made of `simd.supports("feature")` calls and `target.hasfeature("feature")` terms joined only by `and`, which therefore implies every feature it names, or where `target.hasfeature("feature")` holds at compile time (`H0704`). A condition that joins a feature with `or`, such as `simd.supports("avx2") or n > 8`, is not a feature test.

```huros
import simd

pragma when target.architecture == x64
pragma targetfeature "avx2"
function integer32 sumwide(view of integer32 values)
    variable integer32 total = 0
    for value in values
        total += value
    return total

function integer32 sumall(view of integer32 values)
    if target.architecture == x64
        if simd.supports("avx2")
            return sumwide(values)
    variable integer32 total = 0
    for value in values
        total += value
    return total
```

**Inline assembly.** `assembly(template, operands...)` emits target instructions inside an unchecked block. The template is a string literal without interpolation (`H0101`), in which `\{0\}`, `\{1\}` and so on, written with the escaped braces of [Section 2.9.4](#string-literals){.xref}, name the operands in order; the compiler turns them into LLVM's operand references and escapes every other character that LLVM's template syntax treats specially. Operands are `input(value, constraint)`, `output(place, constraint)` and `inputoutput(place, constraint)`, where the constraint names a register class (`"register"`, `"vector"`) or a specific register. `clobbers(...)` lists registers and `"memory"` the code changes without declaring, and `options(...)` takes `"pure"`, `"nomemory"`, `"readonly"`, `"nostack"`, `"preservesflags"` and `"noreturn"`. The form maps directly to LLVM inline assembly.

```huros
pragma when target.architecture == x64
function unsignedinteger64 timestamp()
    variable unsignedinteger32 low = 0
    variable unsignedinteger32 high = 0
    unchecked "rdtsc writes only eax and edx, which are declared as outputs"
        assembly("rdtsc", output(low, "eax"), output(high, "edx"),
            options("nomemory", "nostack"))
    return (unsignedinteger64(high) << 32) | unsignedinteger64(low)
```

## Traps {#traps}

A **trap** ends the program at the operation that cannot proceed. No deferred statement or cleanup function runs.

| Code | Cause |
|---|---|
| `T0001` | An index or range outside the bounds of an array, view or string. |
| `T0002` | Integer overflow, including negation and division of the signed minimum. |
| `T0003` | Division or remainder by zero. |
| `T0004` | `must` applied to `none` or to a failure. |
| `T0005` | The result region is exhausted. |
| `T0006` | The stack is exhausted. |
| `T0007` | `assert` or `debugassert` received `false`, or a documented precondition of a library function does not hold. |
| `T0008` | `unreachable()` was reached. |
| `T0009` | `trap(message)` was called. |
| `T0010` | A shift amount is not less than the bit width. |
| `T0011` | A string offset is not on a character boundary. |
| `T0012` | A resource whose exhaustion is defined to trap could not be obtained: memory from an allocator whose failure type is `never`, or a new thread. |

**Hosted targets.** The trap path writes standard output that is buffered and not being written by another thread, then writes a report to standard error: the code, the source location and function, a message, and a backtrace when debug information is present. It then ends the process abnormally: by raising the abort signal on POSIX systems, by a fail-fast exception on Windows, and with the WebAssembly `unreachable` instruction on WebAssembly targets. A trap in any thread ends the whole process.

**Freestanding targets.** The trap path calls the function declared with `pragma traphandler`, passing a `diagnostics.trapinfo` with the code, the location and a static message. The handler has result type `never`; it typically records the information and resets the device.

**Stack exhaustion.** On hosted targets the trap path for a stack overflow runs on an alternate stack that every thread installs when it starts, as a signal stack on POSIX systems and through the stack the system guarantees for exception handling on Windows, so the report can be written even though the thread's own stack is full. On WebAssembly targets the trap path is the `unreachable` instruction, which needs no stack. On freestanding targets with a trap handler, the trap path first disables interrupts, then switches to a separate **trap stack** and sets the stack limit a reserve above that stack's real end, described below, so the trap handler and every function it calls keep their ordinary entry comparisons, made against the trap stack; no function is compiled without the comparison. The support package's linker script places the trap stack, 1 KiB by default, which the manifest field `build.trapstack` changes. The compiler computes the handler's largest possible stack use from the call graph after code generation ([Section 7.4](#flow-analyses){.xref}), which for this reason may contain neither recursion nor calls through function values, and rejects a handler that could need more than the trap stack, or whose calls can reach `hardware.enableinterrupts` or `hardware.restoreinterrupts`, which would let maskable interrupts nest on the trap stack (`H0811`). The limit of the ordinary stack lies a **reserve** above its real end, which holds only what is pushed below the limit before the trap path switches stacks: for each level of interrupt nesting that the processor allows, its exception frame and the registers that an interrupt function saves before its comparison, and once the entry of the trap path. Each support package records that size for its processor; on Cortex-M processors with floating-point state the exception frame alone is 104 bytes, plus 4 for alignment. Disabling interrupts does not mask every exception: on Cortex-M processors the non-maskable interrupt and a hard fault can still occur while the handler runs. The trap stack therefore has a reserve of the same kind below its own limit, holding one exception frame for each such exception, and the handler of such an exception, when it interrupts the trap handler, makes its entry comparison against the trap stack; if its frame does not fit, its trap is a trap during a trap.

**A trap during a trap.** A trap that occurs while the trap path or the trap handler is running does not call the handler again. On hosted targets the process ends abnormally at once, without a report; on freestanding targets the processor stops in a loop with interrupts disabled. So no trap, including a second stack overflow, can recurse past the end of the stack.

**GPU kernels.** A trap in a kernel executes the processor's trap instruction, which ends the whole launch; the host learns of it when `gpu.synchronize` reports `launchfailed` with the driver's error code. Kernel modules therefore declare no trap handler.

**Tests.** `huros test` runs each test in its own process on hosted targets, so a trap fails one test and the others still run ([Section 8.4](#tool-test){.xref}).
