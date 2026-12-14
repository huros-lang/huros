# Types {#types}

## Overview {#type-overview}

Every expression has a type known at compile time. Structures and enumerations are nominal: two declarations with the same fields are different types. Tuples, arrays, views, optionals, outcomes and function types are structural: two uses with the same arguments are the same type. There is no subtyping; the only implicit conversions are the coercions listed in [Section 4.18](#conversions){.xref}. (G2, G3)

Types fall into the following families.

| Family | Types | Section |
|---|---|---|
| Scalars | `boolean`, `character`, the integer and floating-point types | [4.2](#primitive-types){.xref} |
| Text | `string` | [4.4](#text-types){.xref} |
| Unit and empty | `nothing`, `never` | [4.5](#unit-types){.xref} |
| Declared | structures, enumerations | [4.6](#structure-types){.xref}, [4.7](#enumeration-types){.xref} |
| Sequences | `array of (T, N)`, `view of T`, `editview of T` | [4.8](#sequence-types){.xref} |
| Ranges | `range of T` | [4.9](#range-types){.xref} |
| Products and sums | `tuple of (...)`, `optional of T`, `outcome of (T, E)` | [4.9](#tuple-types){.xref}, [4.10](#optional-types){.xref} |
| Callables | function types and closures | [4.11](#function-types){.xref} |
| Access | `read T`, `edit T` | [4.12](#loan-types){.xref} |
| Machine | `pointer of T`, `vector of (T, N)` | [4.13](#pointer-types){.xref}, [4.14](#vector-types){.xref} |
| Dispatch | `dynamic of I`, `editdynamic of I` | [4.15](#dynamic-types){.xref} |

## Primitive types {#primitive-types}

All widths are exact on every target. Alignment is given for the Huros layout ([Section 4.20](#layout){.xref}); under `pragma layout system` the target's ABI alignment applies instead.

| Type | Width in bits | Signedness | Alignment in bytes | Representation | Literal syntax | Values |
|---|---|---|---|---|---|---|
| `boolean` | 8 | none | 1 | 0 is false, 1 is true; other bit patterns are invalid | `true`, `false` | two |
| `character` | 32 | unsigned | 4 | a Unicode scalar value | a one-character string literal where a character is expected | U+0000 to U+D7FF and U+E000 to U+10FFFF |
| `integer8` | 8 | signed | 1 | two's complement | integer literal | -128 to 127 |
| `integer16` | 16 | signed | 2 | two's complement | integer literal | -32768 to 32767 |
| `integer32` | 32 | signed | 4 | two's complement | integer literal | -2^31 to 2^31 - 1 |
| `integer64` | 64 | signed | 8 | two's complement | integer literal | -2^63 to 2^63 - 1 |
| `integer128` | 128 | signed | 16 | two's complement | integer literal | -2^127 to 2^127 - 1 |
| `integer`N, 2 to 128 | N | signed | storage size | two's complement in N bits, sign-extended into its storage | integer literal | -2^(N-1) to 2^(N-1) - 1 |
| `unsignedinteger8` | 8 | unsigned | 1 | binary | integer literal | 0 to 255 |
| `unsignedinteger16` | 16 | unsigned | 2 | binary | integer literal | 0 to 65535 |
| `unsignedinteger32` | 32 | unsigned | 4 | binary | integer literal | 0 to 2^32 - 1 |
| `unsignedinteger64` | 64 | unsigned | 8 | binary | integer literal | 0 to 2^64 - 1 |
| `unsignedinteger128` | 128 | unsigned | 16 | binary | integer literal | 0 to 2^128 - 1 |
| `unsignedinteger`N, 1 to 128 | N | unsigned | storage size | binary in N bits, zero-extended into its storage | integer literal | 0 to 2^N - 1 |
| `integer` | address width | signed | address width in bytes | two's complement | integer literal | as `integer32` or `integer64` |
| `unsignedinteger` | address width | unsigned | address width in bytes | binary | integer literal | as `unsignedinteger32` or `unsignedinteger64` |
| `float16` | 16 | sign bit | 2 | IEEE 754 binary16 | floating-point literal | finite values, infinities, NaN |
| `bfloat16` | 16 | sign bit | 2 | 1 sign, 8 exponent and 7 fraction bits | floating-point literal | as above |
| `float32` | 32 | sign bit | 4 | IEEE 754 binary32 | floating-point literal | as above |
| `float64` | 64 | sign bit | 8 | IEEE 754 binary64 | floating-point literal | as above |
| `float128` | 128 | sign bit | 16 | IEEE 754 binary128 | floating-point literal | as above |

The **storage size** of an integer of width N is the smallest of 1, 2, 4, 8 and 16 bytes that holds N bits. In a structure with `pragma layout bits` the integer occupies exactly N bits. A stored integer whose extension bits disagree with its value is invalid; checked code cannot create one.

On targets whose hardware lacks an operation for a type (for example `float128` arithmetic on processors other than POWER9 and later and z/Architecture, `float16` arithmetic on many processors, or 64-bit division on 32-bit microcontrollers), the operation is performed by routines in the runtime support library. The result is identical; only the speed differs. (G1, G4)

## The convenience types {#convenience-types}

`integer` and `unsignedinteger` have the width of an address on the target: 64 bits on 64-bit targets and 32 bits on 32-bit targets, including `arm64_32`. They are the types of lengths, indices and sizes, because those quantities are bounded by the address space; making them wider would cost every index operation on 32-bit hardware (G1). `integer` is distinct from `integer64` even where the widths agree, so every conversion between `integer` and a fixed-width type is written the same way on every target, and `T(x)` is accepted only where it is exact for both widths ([Section 4.18](#conversions){.xref}). Conversions are therefore checked the same way on every target. The checks that do depend on the address width are those that use sizes, layouts or compile-time values, because compile-time evaluation uses the widths of the compilation target ([Section 6.7](#compile-time){.xref}): a literal that does not fit `integer` is error `H0309`, and a compile-time computation that overflows or fails a `staticassert` is error `H0318`; the sizes compared by a reinterpretation (`H0301`); whether a type has padding, and so whether it is plain, which decides overlay fields (`H0322`) and the element types of GPU buffers; and every type whose length or other value argument is computed from a size, such as `array of (unsignedinteger8, integer.size)`. Overflow traps on every target, so a computation that fits in 64 bits but not in 32 traps on the 32-bit target instead of producing a different value.

The alias `float` names `float64` on every target ([Section 2.8](#aliases){.xref}). Integer literals without an expected type have type `integer`, and floating-point literals have type `float64` ([Section 4.17](#inference){.xref}).

## Text {#text-types}

A **`string`** is an immutable view of UTF-8 encoded text: an address and a length in bytes. Every `string` value holds valid UTF-8; literals are validated by the compiler and conversions from bytes are validated at run time (`strings.fromutf8`). A `string` refers to storage it does not own: static storage for a literal, the storage of another value for a substring, or the result region for text created by interpolation or returned by a function ([Section 5.7](#result-regions){.xref}). It is copyable and its validity is tracked by anchors ([Section 5.6](#anchors){.xref}). Owned, growable text is the library type `strings.text`.

`s.length` is the length in bytes. `s.bytes` is the same text as a `view of unsignedinteger8`. `s[a until b]` is the substring between two byte offsets; an offset that is not on a character boundary traps with `T0011`. Equality compares bytes, and ordering is lexicographic by bytes, which is also the order of Unicode scalar values.

A **`character`** is one Unicode scalar value.

## Nothing and never {#unit-types}

`nothing` has exactly one value and occupies no storage. An exported function, an interface member or a foreign function declared without a result type returns `nothing`; in any other function an omitted result type is inferred, and it is `nothing` when no `return` carries a value ([Section 4.17](#inference){.xref}). `never` has no values; a function whose result type is `never` does not return, and an expression of type `never` may be used where any type is expected. `trap` and `process.exit` have result type `never`.

## Structures {#structure-types}

A structure value owns its fields. A structure is **copyable**, meaning that assignment and argument passing copy it bit for bit, when every field is copyable and its module declares no `cleanup` function for it ([Section 6.2](#initialization){.xref}). Edit loans, editviews and `editdynamic` values are never copyable, because each grants exclusive access ([Section 5.5](#loans){.xref}). Types with interior mutability, as [Section 5.6](#anchors){.xref} defines it, are never copyable either, because a copy would read a value that another thread may be changing; and neither is `hardware.register`, which has no interior mutability, because a copy would make a second handle for the same register. A type that contains any of these is not copyable. Otherwise a structure is moved, and leaving a named place requires `move`. Copying is never expensive by surprise: warning `W0302` reports an implicit copy of a value larger than 256 bytes. A structure or enumeration that contains itself by value, directly or through structures, enumerations, tuples, arrays or optionals, would have no finite size and is error `H0320`; a pointer, a `memory.box` or a `collections.pool` handle breaks the cycle. (G1, G2)

## Enumerations {#enumeration-types}

An enumeration value is exactly one of its variants. The set of variants is closed, and a `match` over an enumeration without `else` must handle every variant. A value can be created only by naming a variant or by `E.convert(n)` for an enumeration with a representation, which returns `none` for a number that is not a declared value. Reinterpreting memory as an enumeration requires `unchecked`. Invalid enumeration states are therefore unrepresentable in checked code. (G2)

## Arrays, views and editviews {#sequence-types}

`array of (T, N)` holds exactly N elements of T inline; N is a compile-time constant. An array is created by an array literal with exactly N elements, such as `[1, 2, 3]`, or by a type call with one argument, `array of (T, N) (value)`, which creates an array whose N elements are copies of `value`; T must then be copyable. `view of T` is a read-only window onto a contiguous sequence of T stored elsewhere, and `editview of T` is a window through which the elements may be modified. A view is copyable; an editview is not, because two copies would be two exclusive windows onto the same elements.

| Operation | Applies to | Result |
|---|---|---|
| `s.length` | arrays, views, editviews, `string` | number of elements, `unsignedinteger` |
| `s[i]` | arrays, views, editviews | the element place; `i` has any unsigned integer type and must be in range ([Section 5.10](#reconciliation){.xref}) |
| `s[a until b]`, `s[a to b]` | arrays, views, editviews, `string` | a view, editview or string of the range |
| `array of (T, N) (value)` | arrays of a copyable T | an array of N copies of `value` |
| `for x in s` | arrays, views, editviews, `string` | elements, or characters for `string` |

An array, `collections.list` or `collections.fixedlist` place passed where a view is expected is coerced to a view of its elements, and a `strings.text` place where a `string` is expected is coerced to a `string` of its contents. An editable array, `collections.list` or `collections.fixedlist` place passed where an editview is expected is coerced to an editview ([Section 4.18](#conversions){.xref}). A `strings.text` place is never coerced to an editview: its bytes change only through the functions of the `strings` module, which keep them valid UTF-8. The library collections whose elements are contiguous, `collections.list` and `collections.fixedlist`, provide indexing by declaring the functions `elements` and `editelements`, which return a view and an editview; indexing such a value indexes that view. Other collections are reached through their own functions.

## Ranges {#range-types}

`range of T` is the type of `a until b` and `a to b` when T is an integer type or `character`; the two bounds have type T ([Section 4.17](#inference){.xref}). A range is copyable and holds its bounds and whether the upper bound is included. It is iterable, yielding each value from the lower bound upward, where a range of characters skips the surrogate code points U+D800 to U+DFFF, which are not characters, both when iterating and as a pattern, and a range whose upper end lies below its lower bound is empty, so `5 until 2` yields nothing. A range of an unsigned integer type used as an index of an array, view, editview or string selects the elements or bytes in it, and the selection must lie within the length (`T0001`).

## Tuples {#tuple-types}

`tuple of (A, B, ...)` holds two or more values. A tuple literal is a parenthesized list of at least two expressions. Elements are selected with `.0`, `.1` and so on, or split by a declaration such as `constant (low, high) = bounds`.

## Optional and outcome {#optional-types}

`optional of T` has two variants: `present(T)`, which holds a value of T, and `none`. A value of T is coerced to `optional of T` where the optional is expected, and a `match` on an optional uses the patterns `present(name)` and `none`. The contained value is reached with a binding condition, `match`, `try`, `must` or `else` ([Section 6.3](#errors){.xref}); there is no other way to read it, so an absent value is never used as a present one. (G2)

`outcome of (T, E)` is the result of calling a function declared with `fails E` without handling the failure at the call. It has the variants `success(T)` and `failure(E)`.

## Function types and closures {#function-types}

`function Result (First, Second)` is the type of a callable value that takes arguments of types First and Second and returns Result. Parameter types may carry modes, as in `function (edit Buffer)`, and the type may carry a `fails` clause.

Every nested function and anonymous function that captures variables is a **closure** with its own anonymous type ([Section 6.5](#closures){.xref}). A closure satisfies the bound written as its function type, so generic code that accepts `F where F is function boolean (read T, read T)` is specialised for each closure and the call can be inlined. A closure is also coerced to the erased form `function Result (First, Second)`, which is two addresses: the code and the closure's captured state. An erased function value depends on the storage of the closure it came from, so it is tracked by anchors like any other loan. Only a closure that is not an editing closure can be coerced to its erased form ([Section 6.5](#closures){.xref}), so an erased function value never grants exclusive access: it is copyable and can be called through a read loan. Because its type does not show what the closure captured, an erased function value is neither sendable nor shareable; code that passes closures to other threads uses a generic parameter, which keeps the closure's own type. A function declared at module level is a value of function type that captures nothing and depends on no storage.

**Functions that need more than their type shows.** An `unchecked function`, an unchecked member of an interface and a `foreign` function become function values only in an unchecked context, whose obligation then covers every call made through the value; naming one anywhere else other than as the callee of a direct call, including passing it for a bound that is a function type, is error `H0801` ([Section 5.11](#unchecked){.xref}). A function with a calling convention other than `huros` becomes a function value through an adapter that the compiler generates with the `huros` convention, so every call through a function value uses the convention its type implies; interrupt and kernel functions never become values ([Section 6.12](#hardware){.xref}), and `foreignfunction` values follow [Section 6.10](#ffi){.xref}. A function type has no `from` clause, so a call through a function value gives its result the conservative anchors of [Section 5.6](#anchors){.xref}.

## Loans {#loan-types}

`read T` and `edit T` are the types of **[loans]{.ix data-term="loan"}**: temporary access to a value of type T stored in a place owned by someone else. A parameter written `edit Buffer target` has the loan type `edit Buffer`. Loan types may also appear as the result type of a function with a `from` clause, as the type of a local `constant`, as the type of a field, and as a type argument, as in `optional of read Entry`. A loan is used like the value it refers to: fields are selected through it, operators apply to the referent, and a copyable referent is copied when a value is needed. An `edit` loan may be assigned to, which replaces the referent. A loan is never null and never outlives its place ([Chapter 5](#safety){.xref}).

A read loan of a place that holds an edit loan gives read access only, as `read T` does ([Section 5.5](#loans){.xref}). A `read` loan of a `read` loan is the inner loan itself: `read read T` is `read T`, so a parameter of type A in the default `read` mode, with A a loan type `read T`, receives that loan. This is what lets a loan type such as `read memory.arena` satisfy an interface whose functions take the conforming type in `read` mode ([Section 9.10](#library-memory){.xref}).

## Pointers {#pointer-types}

`pointer of T` is a machine address that is never zero. Pointers may be created, copied, compared and converted to `unsignedinteger` in checked code with `addressof(place)` and `p.address`. Reading or writing through a pointer, offsetting it and creating one from an integer require `unchecked` ([Section 5.11](#unchecked){.xref}). `optional of pointer of T` represents a nullable address with zero as `none`, which is the form used in foreign signatures. (G4)

## Vectors {#vector-types}

`vector of (T, N)` holds N lanes of T and maps to the target's vector registers. N is a power of two from 2 to 64 and the total size is at most 64 bytes; T is an integer type of width 8, 16, 32 or 64, `float16`, `float32`, `float64` or `boolean`. Operators apply lane by lane. Floating-point vector `+`, `-`, `*`, `/` and negation follow IEEE 754 per lane. Integer vector `+`, `-`, `*` and negation must be written inside `wrapping(...)` or `saturating(...)`, because vector units do not report overflow per lane and a trap would need several extra instructions for every operation (`H0312`); each lane then has the result that form gives a scalar. `/` on integer vectors and `%` on any vector are not defined (`H0312`), because few vector units divide integers and a zero divisor or an overflow in any lane would need a test of every lane. `<<` and `>>` shift every lane by one amount, a scalar of an unsigned integer type, under the rules for scalars and for `wrapping` and `saturating` ([Section 4.19](#arithmetic){.xref}), so the amount is tested once per operation, not per lane. `&`, `|`, `^` and `~` apply to integer vectors lane by lane. Comparisons, selection, shuffles and reductions are functions of the `simd` module. A target without vector registers executes vector operations lane by lane with the same results. (G1, G4)

## Dynamic interface values {#dynamic-types}

`dynamic of I` is a read loan of a value of some type that satisfies the interface I, together with the address of that type's table of functions for I; `editdynamic of I` is the edit form. Calls through it are indirect. A value is coerced to `dynamic of I` where one is expected, and an edit loan of a value, written `edit place` for a named place, to `editdynamic of I`. An interface can be used dynamically when each of its required functions takes the conforming type exactly once, as the first parameter, in `read` or `edit` mode, mentions neither the conforming type anywhere else, its result included, nor an associated type of the interface, and has no type parameters of its own, so that every call through the table has a type known without the conforming type; `dynamic of I` for any other interface is error `H0327`.

Owning a value of unknown type uses `memory.box of (dynamic of I, A)`. A `memory.box of (T, A)` whose T satisfies I is coerced to it where it is expected; the conversion moves the box and keeps its anchors. The box stores the address of the value and of T's table for I, and the table also records T's size, alignment and cleanup function, so destroying the box destroys the value and releases its block correctly. It is a form of its own, not an instance of the generic `box of (T, A)` with T equal to `dynamic of I`: its `contents` function returns `dynamic of I` from the box and its `editcontents` function returns `editdynamic of I` from the box, with the same costs as those of `box`. Because the boxed value's type is not known, the box is anchored unless both A and the interface allow otherwise: it is unanchored when A is unanchored and I requires its conforming type to be `unanchored`, as in `interface job of T where T is unanchored`, and the coercion then requires T to be unanchored. (G6)

## Generics and interfaces {#generics}

A generic declaration has type parameters, value parameters, or both. Types declare them with `of` after the name; functions declare them in the `where` clause, where every type parameter of a function must appear.

```huros
structure Ring of (T, unsignedinteger capacity)
    array of (T, capacity) slots
    unsignedinteger start
    unsignedinteger count

function T firstof(view of T values, T fallback) where T is copyable
    if values.length == 0
        return fallback
    return values[0]

function unsignedinteger capacityof(read Ring of (T, capacity) ring) where T is type,
        capacity is unsignedinteger
    return capacity
```

A **bound** follows `is` in a `where` clause and is one of the following.

| Bound | Meaning |
|---|---|
| `type` | Any type. |
| an interface, possibly with arguments | The type satisfies the interface; for a hypothetical interface `convertible` with one parameter after the conforming type, `T is convertible of string` means `convertible` with T as its conforming type and `string` as its next argument. |
| a function type, optionally after `edit` or `take` | The type is callable with that signature: through a read loan, through edit access with `edit`, or once by ownership with `take` ([Section 6.5](#closures){.xref}). |
| a scalar type such as `unsignedinteger` | The parameter is a compile-time value of that type. |

Several bounds are joined with `and`. Inside the generic declaration, the associated types of a bound interface are written as properties of the parameter, as in `Collection.item`. The compiler derives five interfaces for every type: **copyable** ([Section 4.6](#structure-types){.xref}), **sendable** and **shareable** ([Section 6.8](#concurrency){.xref}), **unanchored**, which holds when no value of the type can depend on any storage except static storage ([Section 5.6](#anchors){.xref}), and **plain**, which holds for a type at a place in the program when every bit pattern of the type's size is a valid value, the type has no padding bytes, and every field of it, at every level, is visible at that place ([Section 5.11](#unchecked){.xref}). Plain is the one derived interface that depends on where it is checked: a bound `T is plain` is assumed inside the generic declaration and checked at each instantiation, in the module where the instantiation is written, so generic code never sees through a private field that the code instantiating it cannot see.

Generic code is checked once, against its bounds, at its declaration, so an error inside a generic function is reported where it is written and not at a distant use. Each instantiation is compiled separately for its type arguments; there is no run-time type information and no boxing. (G1, G3)

## Type inference {#inference}

Type inference in Huros is local: it never crosses a function boundary except through declared signatures.

1. **Local bindings.** A `constant` or `variable` without a type has the type of its initializer. When the initializer is a named place reached through a loan, such as an `edit` parameter, the binding has the type of the referent: a copyable referent is copied, and binding a loan of it is written `read place` or `edit place`. When the initializer is a call, or any other expression that is not a named place, and its type is a loan type, the binding holds the loan itself, so `constant slot = output.mine()` binds the edit loan that `mine` returns, and `slot = 5` writes through it ([Section 3.3.1](#assignment){.xref}).
2. **Expected types.** An expression in one of the following positions has an **expected type**: the initializer of a binding with a declared type; the default value of a parameter or a field, which expects the declared type; the value given to an enumeration variant, which expects the enumeration's representation type; an argument, which expects its parameter's type; the value of a `return`, which expects the declared result type; the operand of `fail`, which expects the error type that the function declares with `fails`; the fallback of `else`, which expects the type of the value that the left operand gives when it has one, T for an `optional of T` or the result type of a failable call; the value of an assignment, which expects the type of the target; an element of an array literal, which expects the element type of the array or view type expected of the literal; an element of a tuple literal, which expects the corresponding element type of the tuple type expected of the literal; a pattern, which expects the type of the `match` subject; and the positions of rules 3 and 4. The expected type decides the type of literals, `none`, array literals, unqualified variant names, the parameter types of anonymous functions and the omitted trailing type arguments of type calls, so in `numbers.find(5) else 99`, where `find` gives an `optional of unsignedinteger`, the literal 99 is an `unsignedinteger`. An expression whose type cannot be determined is error `H0310`.
3. **Operands.** The two operands of an arithmetic, bitwise or comparison operator other than a shift, and the two sides of `is`, have one type. When the type of one operand is determined without an expected type, the other operand expects it: in `values.length == 0` the literal is an `unsignedinteger`, in `index - 1` it has the type of `index`, and in `target.os != windows` the name `windows` is a variant of the type of `target.os`. When neither is determined, both expect the expected type of the whole expression if the operator is arithmetic or bitwise, and otherwise both take the defaults of rule 5. The amount of `<<` and `>>` is typed on its own, and a literal amount is an `unsignedinteger`.
4. **Indices and ranges.** An index expects `unsignedinteger`, so `values[0]` is accepted; an index whose type is determined otherwise must be an unsigned integer type. The two bounds of a range are typed like the operands of rule 3; a range whose expected type is `range of T` gives both bounds the expected type T, so `0 until 100` passed for a `range of unsignedinteger` has `unsignedinteger` bounds, and a range used as an index expects `unsignedinteger` bounds.
5. **Defaults.** An integer literal without an expected type is `integer`, a floating-point literal is `float64`, and a string literal is `string`.
6. **Result types.** A function that is not exported, not an interface member and not foreign may omit its result type. Its result type is then the type of the values of its `return` statements, which must all have the same type, or `nothing` when no `return` carries a value; `main` and nested functions follow this rule, and the result type of `main` must come out as `nothing` (`H0323`, [Section 6.3](#errors){.xref}). In an exported function, an interface member and a foreign function, an omitted result type means `nothing` and is never inferred, so the signature alone fixes the type; returning a value from such a function is error `H0304`, as is an exported constant without a type. A function that is part of a recursive cycle of calls within its module must state its result type (`H0303`), because its type would otherwise depend on itself. `fails` and `from` clauses are never inferred.
7. **Generic arguments.** At a call of a generic function, type arguments are found by matching parameter types against argument types from left to right, skipping the arguments whose types need an expected type, such as literals, `none` and anonymous functions; those arguments are then typed with the parameter types found, and the expected result type is used last. As soon as a type parameter F bounded by a function type is determined, as the type of a closure, a function value or a named function, the parameter types, result type and `fails` type of its bound are matched against those of that callable, which determines the type parameters that occur in the bound before any skipped argument is typed. So in `threads.spawn(move compute)`, where `compute` is a closure that returns an `integer`, `F` is the closure's type and `R` is `integer`, and `testing.expectfailure` finds its `E` from the error type of the closure it receives. An anonymous function given for a parameter whose type is a type parameter F bounded by a function type takes its parameter types from that bound, with the type arguments found so far substituted, and F is then the type of the resulting closure; this is how `people.sort(function(first, second) first.age < second.age)` is typed. A type parameter that is still undetermined, and that occurs in the types of skipped arguments, takes the types that rule 5 gives those arguments, which must agree and satisfy its bounds; so `print("comma")` prints a `string` and `math.absolute(-5)` works on an `integer`. A parameter still undetermined after that is error `H0310`. Explicit type arguments, as in `f of integer (...)` or `f of (integer, string) (...)`, give the type parameters in the order of the `where` clause; when fewer are given than the function has, the rest are inferred by these rules.
8. **Separate compilation.** Inference never needs another module's function bodies: everything an importer relies on is a declared signature recorded in the module's interface file ([Section 7.10](#interface-files){.xref}). The inferred result type of a non-exported function is never visible outside its module, so changing it cannot affect another module.

## Conversions {#conversions}

Huros performs no implicit numeric conversion. Every conversion between numeric types is written, and its name states what happens to values that do not fit.

| Form | Applies to | Behaviour |
|---|---|---|
| `T(x)` | conversions that preserve every value of the source type on every target | The value unchanged. Any other use is error `H0302`. |
| `T.convert(x)` | all numeric pairs, integers to `character`, integers to enumerations with a representation | `optional of T`: the same value, or `none` if it cannot be represented exactly. |
| `T.truncate(x)` | integer to integer | The low N bits of the two's complement value. |
| `T.truncate(x)` | floating-point to integer | Rounds toward zero, saturates at the bounds of T, and maps NaN to 0. |
| `T.saturate(x)` | integer to integer | The value clamped to the range of T. |
| `T.nearest(x)` | to a floating-point type | The nearest representable value, ties to even; values beyond the range become infinities. |
| `T.nearest(x)` | floating-point to integer | Rounds to nearest with ties to even, saturates at the bounds of T, and maps NaN to 0. |

`T(x)` is accepted when the conversion is exact for every value, judged for both possible widths of `integer` and `unsignedinteger`: `integer64(i)` and `float64(i32)` are accepted, while `integer(i64)` and `float64(i64)` are not. `unsignedinteger8(flag)` converts a boolean to 0 or 1, and `unsignedinteger32(c)` converts a character to its scalar value.

The complete list of implicit coercions follows. No other conversion happens without being written.

1. Literal typing ([Section 2.9](#literals){.xref}).
2. A value of T to `optional of T`.
3. An expression of type `never` to any type.
4. An array, list or fixed list place, or an array literal, to a view of its contents; a text place to a `string` of its contents; and an editable array, list or fixed list place, written `edit place`, to an editview ([Section 3.4.3](#access-markers){.xref}). A text place is never coerced to an editview. A view of an array literal refers to a temporary that lives until the end of the statement.
5. An `editview of T` to a `view of T`, and an `edit T` loan to a `read T` loan.
6. A closure to its erased function type, a value whose type satisfies I to `dynamic of I`, an edit loan of such a value, written `edit place` for a named place, to `editdynamic of I`, and a `memory.box of (T, A)` whose T satisfies I to `memory.box of (dynamic of I, A)`.
7. A loan of a copyable type to a copy of its referent where a value is needed, including an interpolation hole and an argument whose parameter type is a type parameter, where the copy is made before the bounds are checked, so `print("{value}")` with `value` an `edit integer` prints the integer.

## Arithmetic and overflow {#arithmetic}

Arithmetic operators apply to two operands of the same numeric type and produce that type. `+`, `-` and `*` on integers produce the mathematical result when it is in range and otherwise trap with `T0002`. Division `/` rounds toward zero and `%` gives a remainder with the sign of the dividend; a zero divisor traps with `T0003`, and the signed minimum divided by -1 traps with `T0002`. The remainder of the signed minimum divided by -1 is 0, since it fits the type, in plain code and inside each of the three forms below; because the remainder instructions of some processors fault on that pair, the code generator tests for a divisor of -1 when the divisor is not a constant. Negating the signed minimum traps with `T0002`. Negation is not defined on unsigned types (`H0301`).

`<<` and `>>` shift by an amount of any unsigned integer type; an amount equal to or greater than the bit width traps with `T0010`. Shifts are bit operations: bits shifted out are discarded, `>>` on signed types copies the sign bit, and `>>` on unsigned types inserts zeros. `&`, `|`, `^` and `~` apply to integers of the same type.

Three builtin forms change the overflow behaviour of every operator written directly inside them. They do not affect functions called from inside them.

| Form | `+ - *` and negation | Division | Shift amount out of range |
|---|---|---|---|
| `wrapping(e)` | modulo 2^N | minimum divided by -1 gives minimum, and its remainder 0; zero divisor traps | the amount is reduced modulo the width |
| `saturating(e)` | clamped to the range of the type | minimum divided by -1 gives maximum, and its remainder 0; zero divisor traps | traps |
| `checked(e)` | the whole form yields `none` | the whole form yields `none`, except that the remainder of minimum divided by -1 is 0 | the whole form yields `none` |

`checked(e)` has type `optional of T` where T is the type of e.

```huros
function unsignedinteger32 hash(view of unsignedinteger8 bytes)
    variable unsignedinteger32 state = 2166136261
    for byte in bytes
        state = wrapping((state ^ unsignedinteger32(byte)) * 16777619)
    return state
```

Floating-point operations follow IEEE 754 with rounding to nearest, ties to even. They never trap: division by zero gives an infinity or NaN, and NaN compares unequal to everything, including itself. The comparison operators on floating-point values are the IEEE comparisons. The `compare` function that makes floating-point types `ordered`, which generic code and sorting use, is the IEEE total order instead: negative NaNs, negative infinity, the negative numbers, negative zero, positive zero, the positive numbers, positive infinity, positive NaNs. It differs from the operators only for NaN and the zeros, and it gives every value a place, so sorting never depends on NaN handling. Because of this difference, generic code bounded by `equatable` and `ordered` may not assume that `compare` gives `equal` exactly when `equals` gives `true`. `%` on floating-point values gives the remainder of division truncated toward zero. Floating-point operations are not reassociated or contracted unless `pragma floatingpoint relaxed` is in effect.

The compiler removes an overflow check when it proves the operation cannot overflow, using the facts of [Section 5.10](#reconciliation){.xref}; the result is the same either way. (G1, G2)

## Memory layout {#layout}

### Size and alignment {#size-alignment}

The size of a scalar is its storage size, and its alignment in the Huros layout equals its size. A `string`, a view, an editview and an erased function value are two addresses with address alignment: for the first three, the address of the first element or byte, then the length; for an erased function value, the code, then the state. A loan, a pointer and a `dynamic` value are one, one and two addresses. `nothing` has size 0. An array of N elements of T has size N times the stride of T, where the stride is the size of T rounded up to its alignment, and the alignment of T. `T.size`, `T.alignment` and `T.offset(field)` give these values as compile-time constants ([Section 9.3](#type-properties){.xref}).

### Structure layouts {#structure-layouts}

`pragma layout` selects one of five algorithms. The Huros layout is the default.

| Layout | Field order | Padding | Alignment | Loans of fields |
|---|---|---|---|---|
| `huros` | decreasing alignment, ties in declaration order | to each field's alignment; size rounded up to the structure's alignment | largest field alignment | allowed |
| `system` | declaration order | as the target's ABI specifies | as the target's ABI specifies | allowed |
| `packed` | declaration order | none | 1 | not allowed for fields with alignment above 1 (`H0412`), so such a field may not have a type that has, or contains, a type with a cleanup function, which destruction would lend (`H0322`) |
| `bits` | declaration order, from bit 0 | none; total width rounded up to 8, 16, 32, 64 or 128 bits | the size of that integer | not allowed (`H0412`) |
| `overlay` | every field at offset 0 | size is the largest field size rounded up to the largest alignment | largest field alignment | allowed; the fields overlap each other |

The Huros layout is fully specified and minimises padding without the programmer reordering fields (G1, G4). Given the sizes and alignments of its field types, it is the same for every conforming compiler on a given target, and every field type has a fully specified size and alignment except an enumeration without a representation ([Section 4.21.3](#enumeration-layout){.xref}). The `system` layout matches the platform's foreign function ABI and is required for structures passed to foreign code. In the `bits` layout the structure behaves as one unsigned integer of the rounded width, stored in the target's byte order; the first field occupies the least significant bits. Its fields must be integers, `boolean` (one bit) or enumerations with a representation, and unused bits must be declared as explicit fields (`H0322`). In the `overlay` layout every field must be plain, and every field of its type must be visible in the module that declares the overlay ([Section 5.11](#unchecked){.xref}), so the bytes read through any field form a valid value of it and no private invariant of another module can be forged (`H0322`). For the same reason a field type of an overlay may not contain a type parameter, whose replacements the declaring module cannot see into (`H0322`). An overlay value is constructed by naming exactly one field; the bytes that field does not cover are set to zero, so every byte is always initialized. Reading, assigning and lending any field is then checked code, the fields of one value overlap each other for the loan rules, and an overlay has nothing to destroy.

<!-- generate: layout-figures -->

### Enumeration layout {#enumeration-layout}

An enumeration has a discriminant followed by storage for the largest payload. With `pragma representation`, the discriminant has the given integer type and is at offset 0, and a payload-free enumeration is exactly that integer. Without it, the layout of an enumeration is implementation-defined: a compiler may, for example, store the discriminant in bits that no payload value uses, so programs that depend on the layout use `pragma representation`. The enumeration layout in the figures above is that of the reference compiler, which places the smallest unsigned integer type that can number the variants first. The following representations are guaranteed for every compiler: `optional of T` has the size and representation of T, with `none` as the all-zero address, when T is a `pointer`, a loan, a view, an editview, a `string`, an erased function value, a `dynamic` value, a `foreignfunction` or `memory.box`. These guarantees let foreign signatures use `optional of pointer of T` for nullable addresses and `optional of foreignfunction of S` for callbacks that may be absent. (G4)
