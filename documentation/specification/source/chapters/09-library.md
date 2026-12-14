# Builtins and standard library {#library}

## Library layers {#library-layers}

The library has three layers. Each module belongs to one layer and may depend only on modules of its own layer or of a lower layer. A program that imports a module its target does not provide is rejected with error `H0207`, so a freestanding build never fails at link time because of a missing operating system. (G4, G6)

- **Core** is always present. It contains the prelude and the compile-time `target` module, both of which every module can use without an import. It uses no operating system and never allocates on the heap or through an allocator; the exceptions are `print` and `printerror`, which exist only on hosted targets. Interpolation and `regionview` place fresh values in the result region ([Section 5.7](#result-regions){.xref}), which is not an allocator.
- **Freestanding** modules need only memory and the processor. They are available on every target, including firmware, kernels, UEFI applications, GPU kernels and WebAssembly without a system interface. Functions in them that need an operating system, such as the heap allocator, say so in their entries.
- **Hosted** modules need an operating system: files, sockets, processes, threads, clocks and standard streams. They are available on every hosted target ([Section 8.8](#target-names){.xref}); on WebAssembly with WASI they are available to the extent the WASI version provides the underlying interfaces, and the remaining functions report `io.error.unsupported`, or, when they cannot fail, are unavailable (`H0207`) or give the value that their entry states, as each module's availability line says. Interfaces of the operating system that these modules do not cover are reached through foreign declarations ([Section 6.10](#ffi){.xref}).

<!-- generate: layering-diagram -->

<!-- generate: module-overview-table -->

## Builtins {#builtins}

The **prelude** declares the composite type constructors (`view`, `editview`, `array`, `tuple`, `optional`, `outcome`, `pointer`, `vector`, `dynamic`, `editdynamic`, `foreignfunction`, `range`), the enumeration `order` with the variants `less`, `equal` and `greater`, the type `formatter` used by `printable`, the standard interfaces of [Section 9.4](#standard-interfaces){.xref}, and the builtin functions below. Builtins that are not ordinary functions, because they change how their operand is evaluated or need compiler support, are marked as forms.

<!-- generate: builtins-table -->

**Operations on sequences.** Arrays, views, editviews and strings have the following prelude members, called with member syntax. An array place is coerced to a view, and an editable array place to an editview, where the signature expects one ([Section 4.18](#conversions){.xref}). None of them allocates, and all of them can be evaluated at compile time except `start` and `address`, whose values are addresses.

| Member | Signature | Semantics | Failure modes | Cost |
|---|---|---|---|---|
| `length` | property `unsignedinteger length` of arrays, views, editviews and strings | the number of elements, or of bytes for a string | none | constant |
| `start` | property `pointer of T start` of views, editviews and strings | the address of the first element, never zero, even for an empty view | none | constant |
| `bytes` | property `view of unsignedinteger8 bytes` of strings | the text as bytes | none | constant |
| `first`, `last` | `function optional of read T first(view of T items) from items where T is type` | the first or the last element | `none` when empty | constant |
| `splitat` | `function tuple of (view of T, view of T) splitat(view of T items, unsignedinteger index) from items where T is type` | the elements before and from `index` | `T0001` when `index` exceeds the length | constant |
| `editsplitat` | `function tuple of (editview of T, editview of T) editsplitat(editview of T items, unsignedinteger index) from items where T is type` | the same as two disjoint editviews, which may be edited independently and in parallel | `T0001` as above | constant |
| `swapelements` | `function swapelements(editview of T items, unsignedinteger first, unsignedinteger second) where T is type` | exchanges two elements; correct when the indices are equal | `T0001` for an index out of range | constant |
| `fill` | `function fill(editview of T items, T value) where T is copyable` | sets every element to a copy of `value` | none | linear |
| `copyfrom` | `function copyfrom(editview of T items, view of T source) where T is copyable` | copies `source`, which has the same length | `T0001` for different lengths | linear |
| `contains`, `find` | `function optional of unsignedinteger find(view of T items, read T value) where T is equatable` | whether an equal element exists, and the index of the first one | none | linear |
| `sortelements` | `function sortelements(editview of T items) where T is ordered` | a stable sort in place, without allocation | none | n log n comparisons and at most n log squared n element moves |
| `address` | property `unsignedinteger address` of pointers | the address as an integer | none | constant |
| `takevalue` | `function optional of T takevalue(edit optional of T place) where T is type` | the value, leaving `none` in the place | none | constant |

`contains` has the signature of `find` with result type `boolean`, and `last` that of `first`. None of these members allocates; all are checked code, so none has safety notes; and all except `start` and `address` can be evaluated at compile time.

**Operations on pointers.** A `pointer of T` has the following prelude members. All of them except `address` are unchecked, with the obligations of [Section 5.11](#unchecked){.xref}; none allocates, none can be evaluated at compile time, and each costs one instruction or a few.

| Member | Signature | Semantics | Obligation |
|---|---|---|---|
| `address` | property `unsignedinteger address` | the address as an integer | none; checked |
| `load` | `unchecked function T load(pointer of T place) where T is copyable` | a copy of the value at the address | the address is aligned for T and holds a valid, initialized T that no live loan forbids reading |
| `store` | `unchecked function store(pointer of T place, take T value) where T is type` | writes `value` at the address without destroying what was there | the address is aligned for T, writable, and not reached by a live loan; a write into a local follows the rule of [Section 5.11](#unchecked){.xref} |
| `volatileload`, `volatilestore` | as `load` and `store` | the same as a volatile access of exactly the width of T, never merged, split or removed | as `load` and `store`; the address may be a device address |
| `offset` | `unchecked function pointer of T offset(pointer of T place, integer count) where T is type` | the address `count` elements of T further, which may be negative | the result lies within the same allocation, or one element past its end |
| `fromaddress` | `unchecked function pointer of T fromaddress(unsignedinteger value) where T is type`, called as `pointer of T.fromaddress(value)` | the pointer with that address | `value` is not zero, and is aligned for T when the pointer is used |

**Foreign function values.** A `foreignfunction of S` has one prelude member, `unchecked function foreignfunction of S fromaddress(unsignedinteger value)`, called as `foreignfunction of S.fromaddress(value)`, which gives the value with that address. A value is called like a function, in an unchecked context. Both obligations are those of [Section 5.11](#unchecked){.xref}, and [Section 6.10](#ffi){.xref} shows a call through a firmware table.

**Examples of the prelude.** The first program uses the builtins that check, stop or evaluate at compile time; the branches that would call `trap` and `unreachable` do not run.

```huros
function main()
    constant unsignedinteger8 top = 255
    print("{wrapping(top + 1)} {saturating(top + 1)} {checked(top + 1) is none}")
    staticassert(unsignedinteger8.bits == 8, "a byte has eight bits")
    assert(top > 0, "top is positive")
    debugassert(top == 255)
    printerror("a note on standard error")
    constant limit = compiletime(unsignedinteger32.maximum / 2)
    print("{limit}")
    if top < 10
        trap("top is too small")
    match top % 2
        case 0
            print("even")
        case 1
            print("odd")
        else
            unreachable()
```

```output
0 255 true
2147483647
odd
```

```stderr
a note on standard error
```

The second program uses the value builtins and the members of sequences and optionals.

```huros
function main()
    variable numbers = [5, 3, 9, 1]
    print("{minimum(numbers[0], numbers[1])} {maximum(numbers[2], numbers[3])}")
    variable left = 1
    variable right = 2
    swap(edit left, edit right)
    constant old = replace(edit numbers[1], 4)
    print("{left} {right} {old}")
    numbers.sortelements()
    print("{numbers[0]} {numbers[3]}")
    print("{numbers.contains(9)} {numbers.find(5) else 99}")
    if constant head = numbers.first()
        print("first {head}")
    if constant tail = numbers.last()
        print("last {tail}")
    constant copy = regionview(4, 0)
    copy.copyfrom(numbers)
    print("{copy[2]}")
    copy.fill(7)
    print("{copy[2]} {numbers[2]}")
    variable optional of integer slot = 8
    if constant taken = slot.takevalue()
        print("{taken} {slot is none}")
```

```output
3 9
2 1 3
1 9
true 2
first 1
last 9
5
7 5
8 true
```

The third program uses the unchecked members of pointers and views, each under a stated reason.

```huros
function main()
    variable integer cell = 5
    constant numbers = [10, 20, 30]
    constant view of integer all = numbers
    constant place = addressof(cell)
    unchecked "place is the address of cell, a live local; all has three elements"
        place.store(6)
        print("{place.load()}")
        place.volatilestore(7)
        print("{place.volatileload()}")
        print("{uncheckedelement(all, 2)}")
        constant tail = view of integer.fromparts(all.start.offset(1), 2)
        print("{tail.length} {tail[1]}")
    print("{cell}")
```

```output
6
7
30
2 30
7
```


## Type properties {#type-properties}

A type followed by a member name gives a property of the type. All of them are evaluated at compile time except the conversion functions, whose arguments may be run-time values and which cost a few instructions, and the two unchecked constructors, which cost nothing beyond building the value. None of them allocates.

<!-- generate: type-property-table -->

```huros
structure Pair
    unsignedinteger8 tag
    unsignedinteger32 value

function main()
    print("{Pair.size} {Pair.alignment} {Pair.offset(value)}")
    print("{integer16.bits} {integer8.minimum} {unsignedinteger16.maximum}")
    print("{Pair.name} {integer32.name}")
    constant clamped = unsignedinteger8.saturate(300)
    constant rounded = integer.nearest(2.5)
    constant low = unsignedinteger8.truncate(260)
    print("{clamped} {rounded} {low}")
    print("{unsignedinteger8.convert(300) is none}")
```

```output
8 4 0
16 -128 65535
Pair integer32
255 2 4
true
```

`Pair` uses the Huros layout, which places `value` first because its alignment is larger, so `value` is at offset 0, `tag` at offset 4, and the size, 5, is rounded up to the alignment, 4.

## Standard interfaces {#standard-interfaces}

The prelude declares the interfaces that the language itself relies on. The compiler derives `copyable`, `sendable`, `shareable`, `unanchored` and `plain`; they have no functions, and a program cannot declare conformance to them. Only `sendable` and `shareable` can be asserted, with `pragma assume` ([Section 6.8](#concurrency){.xref}); `copyable`, `unanchored` and `plain` are always derived.

```huros
export interface equatable of T
    function boolean equals(T first, T second)

export interface ordered of T where T is equatable
    function order compare(T first, T second)

export interface printable of T
    function format(T value, edit formatter output)
    function debugformat(T value, edit formatter output)
        format(value, edit output)

export interface iterable of C
    type item
    type position
    function position begin(C collection)
    function optional of item next(C collection, edit position state) from collection

export interface editable of C
    type item
    type position
    function position beginedit(edit C collection)
    function optional of item nextedit(edit C collection, edit position state) from collection

export interface consumable of C
    type item
    type remainder
    function remainder consume(take C collection) from collection
    function optional of item nextowned(edit remainder rest)

export interface addable of T
    function T add(T first, T second)

export interface subtractable of T
    function T subtract(T first, T second)

export interface multipliable of T
    function T multiply(T first, T second)

export interface divisible of T
    function T divide(T first, T second)
    function T remainder(T first, T second)

export interface negatable of T
    function T negate(T value)
```

**Formatting values.** `formatter` is the destination of `format` and `debugformat`: the text being built by an interpolation, by `print` or by a writer. The prelude gives it three functions, which are everything a type needs to implement `printable`.

| Signature | Semantics | Allocation | Failure modes | Cost | Compile time |
|---|---|---|---|---|---|
| `function write(edit formatter output, string text)` | Appends `text`. | in the destination: the result region for an interpolation, the buffer for `print` and writers | none | linear in the length of `text` | yes |
| `function writecharacter(edit formatter output, character value)` | Appends one character, encoded in UTF-8. | as `write` | none | constant | yes |
| `function writevalue(edit formatter output, T value) where T is printable` | Appends the text of `value`, formatted without format words, by calling its `format` function. | as `write`, and whatever `format` of T allocates | those of `format` of T | that of `format` of T | when `format` of T can be |

The format words that apply to every type, `width`, `left`, `right`, `center` and `debug`, are handled by the formatter: `debug` calls `debugformat` instead of `format`, and padding is added around the text the function writes. When a hole asks for right or centered alignment, the formatter needs the length of the text before it writes it. For a type whose formatting the prelude provides, it knows the length without building the text in the region: a `string` or `character` gives it directly, or in one pass for the `quoted` and `debug` forms, and a number is formatted into a buffer on the stack, whose size the compiler computes from the number's type and the hole's format words. For a type whose `format` or `debugformat` is written in Huros, the text is already built in the result region of the enclosing statement ([Section 2.9.5](#interpolation){.xref}), where the formatter measures it. No other storage is used. The other format words apply only to numbers, strings and characters, as [Section 2.9.5](#interpolation){.xref} lists, and are error `H0311` on any other type.

```huros
structure Point
    integer x
    integer y

function format(Point value, edit formatter output)
    output.writecharacter("(")
    output.writevalue(value.x)
    output.write(", ")
    output.writevalue(value.y)
    output.writecharacter(")")

function main()
    constant corner = Point(x = 3, y = -4)
    print("{corner} and [{corner as width 10 right}]")
```

```output
(3, -4) and [   (3, -4)]
```

A `for` loop over a subject of type `Collection` uses `iterable` (`for x in c`), `editable` (`for edit x in c`) or `consumable` (`for x in move c`). The loop holds a read loan, an edit loan or ownership of the subject for its whole duration, which is what rejects iterator invalidation ([Section 5.12](#example-iterator){.xref}). Because `next` returns items derived from the collection rather than from the position, the items of a read iteration may be kept for as long as the collection is held.

```huros
import collections
import memory

function main()
    variable numbers = collections.list of integer (memory.heap)
    numbers.append(1)
    numbers.append(2)
    for edit number in numbers
        number *= 10
    for number in numbers
        print("{number}")
    for number in move numbers
        print("{number + 1}")
```

```output
10
20
11
21
```

**Closed interfaces.** The following interfaces have no functions, so structural conformance cannot apply to them: each is satisfied exactly by the types listed, a program cannot add a type to one, and each gives generic code the operations listed. `atomicvalue`, `vectorelement` and `registervalue` are declared in their modules; the others are prelude interfaces.

| Interface | Satisfied exactly by | Operations available in generic code |
|---|---|---|
| `integral` | every integer type | integer literals, the arithmetic, bitwise and shift operators, comparisons, and the type properties of integers ([Section 9.3](#type-properties){.xref}) |
| `byteintegral` | the integer types of 8, 16, 32, 64 and 128 bits, `integer` and `unsignedinteger` | as `integral` |
| `floatingpoint` | every floating-point type | floating-point literals, the arithmetic operators, comparisons, and the type properties of floating-point types |
| `numeric` | every integer and floating-point type | integer literals, the arithmetic operators, comparisons, `T.convert` and `T.nearest` |
| `atomicvalue` | integers of widths 8, 16, 32 and 64, `integer`, `unsignedinteger`, `boolean` and pointers to unanchored types, and 128-bit integers where `target.hasfeature("atomic128")` holds | copying; the operations of `atomics` |
| `vectorelement` | the lane types of `vector` ([Section 4.14](#vector-types){.xref}) | copying; the operations of `simd` |
| `registervalue` | the types listed in `hardware` | copying; the operations of `hardware` |

**Conformances of the built-in types.** The built-in types satisfy the prelude interfaces through functions that the prelude and the `hashing` module declare.

| Types | Interfaces |
|---|---|
| integer types | `equatable`, `ordered`, `printable`, `hashing.hashable`, `addable`, `subtractable`, `multipliable`, `divisible`, and `negatable` for signed types |
| floating-point types | `equatable`, by IEEE equality; `ordered`, by the IEEE total order ([Section 4.19](#arithmetic){.xref}); `printable`, `addable`, `subtractable`, `multipliable`, `divisible` and `negatable`; not `hashing.hashable` |
| `boolean` | `equatable`, `ordered` with `false` before `true`, `printable`, `hashing.hashable` |
| `character` | `equatable`, `ordered` by scalar value, `printable`, `hashing.hashable` |
| `string` | `equatable`, `ordered` by bytes, `printable`, `hashing.hashable` |
| tuples, arrays and optionals | `equatable`, `ordered` (element by element, with `none` first) and `hashing.hashable` when all their components are; `printable` when all their components are |
| structures and enumerations | only through functions their own module declares ([Section 6.6](#generic-semantics){.xref}) |

`hashing.hashable`, `memory.allocator`, `io.reader` and `io.writer` are declared in their modules.

**Text of the built-in types.** Integers print in decimal, with a leading `-` when negative. A finite floating-point value prints from its **shortest digits**: the shortest string of decimal digits d1 to dn, with an exponent E, such that d1.d2...dn times 10 to the power E reads back as the same value of its type, choosing among strings of that length the one nearest the exact value, and of two equally near the one whose last digit is even. When E is from -5 to 16 the value is written in positional notation: the digits with the decimal point placed by E, zeros added between the point and the digits or after the digits as needed, and `.0` added when no digit follows the point, as in `2500.0`, `0.1` and `0.00001`. Otherwise it is written as d1, then a point and d2 to dn when there is more than one digit, then `e` and E in decimal with a `-` when negative, as in `1e17`, `1.5e-7` and `5e-324`. Zero prints `0.0`; a negative value, negative zero included, has a leading `-`; NaN prints `nan` whatever its sign and payload; and the infinities print `inf` and `-inf`. The format word `scientific` writes the shortest digits in the second form whatever E is, `precision` N rounds the value to N significant digits, to nearest with ties to even, and writes them in the form that E selects, and `fixed` N writes exactly N digits after the point, rounded in the same way, in positional notation. `boolean` prints `true` or `false`, a `string` its text and a `character` the character. An array or view prints its elements in brackets separated by a comma and a space, as `[1, 2, 3]`, and a tuple its elements in parentheses the same way, as `(1, true)`. A present optional prints its value and an absent one prints `none`. The `debug` format word prints a `string` or a `character` in quotation marks with the escapes of [Section 2.9.4](#string-literals){.xref}, an optional as `present(value)` or `none`, and every other built-in type as without it.

## Conventions of the reference {#library-conventions}

Each module below lists its types, its constants and its functions. A type entry shows the declaration with its exported fields, variants and members; private fields are omitted, so a type whose fields are all private is shown by its first line alone. Every function entry gives:

- the **signature**, which conforms to the grammar of [Appendix A](#grammar){.xref};
- the **semantics**;
- **errors**: the failures reported through `fails`, and the traps the function can cause;
- **complexity** in time, with n the number of elements involved;
- **allocation**: whether and through which allocator the function allocates, and whether its result is placed in the caller's result region;
- **safety**: the loans the function holds and any obligation on the caller;
- a runnable **example**. An example is the body of `main` in a module that imports the documented module. When it also uses other modules, its label names them, and the module imports them as well. Its expected output follows it. An example without an output prints nothing, or prints what depends on the machine that runs it, such as whether a GPU, a processor feature or a particular system is present; `huros test` then checks only that it compiles and runs without a trap.

Functions declared `unchecked function` list their obligations under safety, and may be called only from unchecked code ([Section 5.11](#unchecked){.xref}).

A module's constants are listed with their declarations and meanings, followed by one example that uses every one of them. Reading a constant cannot fail, costs nothing at run time and allocates nothing, and no constant needs safety notes.

`huros test` runs an example only on targets where every function it calls is available, as the module's availability line states; on other targets it compiles the example only if every name it uses exists there, and does not run it.

**Examples that need a board or a GPU.** An example of a function that exists only on freestanding targets is labelled as run in the **freestanding harness**: its statements replace the body of `example` in the program below, which is compiled with `build.resultregion = 4096` and run by `huros test` on the reference board of the target ([Section 8.4](#tool-test){.xref}). The program writes its output to the board's serial port through `report`, and the expected output is what appears there. The support package of each freestanding target provides `sendbyte` for its reference board; the listing below is the harness for `thumbv7em-none-eabihf`, whose reference board is the MPS2 board with a Cortex-M4 processor that QEMU provides as `mps2-an386`. On the targets with their own program model ([Section 6.12](#hardware){.xref}), the support package provides a harness with the same `report` and `example`: on WebAssembly without a system, `report` calls the host's imported `report` and Node calls the entry function `run`; on UEFI, `report` writes to the firmware's console; on BPF, examples are compiled but not run.

<!-- generate: freestanding-harness -->

An example of a function that exists only inside GPU kernels is a module fragment that declares a kernel. `huros test` compiles it for `nvptx64-nvidia-cuda` and, on a machine with a GPU, launches it with one block of 32 threads through a generated host program, which gives each `view` and `outputview` parameter a zero-filled buffer of 32 elements and fails the test if the launch or the kernel fails.

<!-- generate: library-reference -->
