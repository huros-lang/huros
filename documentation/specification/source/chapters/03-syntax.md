# Syntax {#syntax}

This chapter describes each construct with examples. The complete grammar is in [Appendix A](#grammar){.xref}; where the two differ, the appendix is authoritative.

## Module structure {#module-structure}

A module is one source file. Its parts appear in a fixed order: module pragmas, then import lines, then declarations. A module pragma (`pragma module ...`) or an import after the first declaration is error `H0101`; the pragmas of declarations appear among the declarations ([Section 3.7](#pragmas){.xref}). An import line may be preceded by `pragma when` and a configuration condition, which includes the import only when the condition holds, so a module for both hosted and freestanding targets can import a hosted module for its hosted declarations ([Section 6.7](#compile-time){.xref}). (G3, G6)

```huros
pragma module checks forbid bounds

import collections
import memory as allocation
from strings import text

export function integer count(view of integer values)
    return integer.convert(values.length) else 0
```

An import line names a module path whose first word is a standard library module, a dependency named in the manifest, or the name of the current package ([Section 6.9](#modules){.xref}).

| Form | Effect |
|---|---|
| `import collections` | Makes the module available as `collections`. |
| `import network as net` | Makes the module available as `net`. |
| `from collections import list, map` | Makes the exported names `list` and `map` available without qualification. |
| `from collections import list as sequence` | As above, under a new name. |
| `export from parser import parse` | Imports `parse` and re-exports it from the current module. |

## Declarations {#declarations}

### Functions {#function-declarations}

A **[function]{.ix}** declaration has a header and a body. The header has the form

```ebnf
function-header = "function" [ type ] identifier "(" [ parameters ] ")"
                  [ "take" names ] [ "from" source-paths ]
                  [ "fails" type ] [ "where" constraints ] ;
```

The result type comes before the name, as in the seed sample. When the word after `function` is an identifier immediately followed by `(`, it is the name and the result type is omitted; otherwise a type is read first. An omitted result type is inferred, except in an exported function, an interface member and a foreign function, where it means `nothing` ([Section 4.17](#inference){.xref}).

A **parameter** is an optional mode, a type, a name and an optional default value. The mode states how the function accesses the argument ([Section 5.5](#loans){.xref}).

| Mode | Spelled | Meaning |
|---|---|---|
| read | omitted, or `read` | Shared access for the duration of the call. The callee cannot modify the argument or keep it. |
| edit | `edit` | Exclusive access for the duration of the call. The callee may modify the argument in place but cannot keep it. |
| take | `take` | Ownership moves to the callee. |

Writing `read` before a parameter's type only states the default mode: `read X name` and `X name` declare the same parameter, passed as [Section 5.5](#loans){.xref} describes for its type, and the function types `function (read X)` and `function (X)` are the same type. A parameter whose type is a loan type, such as `A allocator` with `A` equal to `read memory.arena`, receives the loan ([Section 4.13](#loan-types){.xref}).

A default value must be a compile-time constant, and parameters with defaults follow all parameters without defaults (`H0324`).

The clauses after the parameter list are optional and appear in this order:

- `take` names local variables or parameters that a nested function captures by ownership ([Section 6.5](#closures){.xref}). A parameter that holds a loan of a copyable value is captured as a copy of the value; naming one that holds a loan of a value that is not copyable is error `H0421`, because the function does not own that value.
- `from` names the parameters, or fields of parameters, that a returned loan or view is derived from ([Section 5.6](#anchors){.xref}).
- `fails` names the error type the function may report ([Section 6.3](#errors){.xref}).
- `where` declares and constrains type parameters ([Section 4.16](#generics){.xref}).

```huros
structure Parser
    string source
    unsignedinteger position

enumeration ParseError
    unexpectedend
    unexpectedcharacter(character found)

function view of integer firsthalf(view of integer values) from values
    return values[0 until values.length / 2]

function T largest(view of T values) fails ParseError where T is ordered and copyable
    if values.length == 0
        fail ParseError.unexpectedend
    variable result = values[0]
    for value in values
        if value > result
            result = value
    return result
```

A function declared `unchecked function` may be called, or used as a function value, only inside an `unchecked` block, because its caller must meet preconditions the compiler cannot check ([Section 5.11](#unchecked){.xref}, [Section 4.12](#function-types){.xref}). Its body is checked like any other body, so its own unchecked operations also need `unchecked` blocks.

A function without a body is allowed only as a required member of an interface and in a `foreign` declaration (`H0325`).

**Anonymous functions** are expressions of the form `function`, an optional result type, a parameter list and a single expression. Parameter types may be omitted when the expected function type supplies them.

```huros
from collections import list

structure Person
    string name
    integer age

function sortbyage(edit list of Person people)
    people.sort(function(first, second) first.age < second.age)
```

### Structures {#structure-declarations}

A **[structure]{.ix}** declares a product type with named fields. A field has a type, a name and an optional default value that must be a compile-time constant. Fields are visible only inside the declaring module unless marked `export`. A structure with no fields contains the single statement `pass`.

```huros
export structure Point
    export float64 x = 0.0
    export float64 y = 0.0

structure Marker
    pass

structure Pair of (A, B)
    A first
    B second

function Point origin()
    return Point(x = 0.0, y = 0.0)
```

A structure is constructed with a **type call**: the type name followed by arguments that name each field. Fields with defaults may be omitted. A generic structure declares its type parameters with `of`, a single name or a parenthesized list. A parameter written with a type, as in `of (T, unsignedinteger capacity)`, is a compile-time value parameter. A parameter may have a default, as in `of (T, A = memory.heapallocator)`; a type written with fewer arguments than parameters uses the defaults of the trailing parameters. In a type call, omitted trailing arguments are first inferred from the call's arguments and the expected type, and the defaults apply only to those that remain undetermined ([Section 3.4.2](#calls){.xref}).

### Enumerations {#enumeration-declarations}

An **[enumeration]{.ix}** declares a closed set of variants. A variant may carry a payload of positional fields, each with a type and an optional name. A variant without a payload may be given an explicit integer value when the enumeration has a representation pragma.

```huros
enumeration Shape
    circle(float64 radius)
    rectangle(float64 width, float64 height)
    empty

pragma representation unsignedinteger8
enumeration Color
    red = 1
    green = 2
    blue = 4

function float64 area(Shape shape)
    match shape
        case circle(radius)
            return 3.14159 * radius * radius
        case rectangle(width, height)
            return width * height
        case empty
            return 0.0
```

A variant is written `Shape.circle(1.5)`, or `circle(1.5)` where the expected type is known to be `Shape`.

### Interfaces {#interface-declarations}

An **[interface]{.ix}** names a set of required functions and associated types. The name after `of` stands for the conforming type. A required function may have a default body.

```huros
interface measurable of T
    type unit
    function unit measure(T value)
    function string describe(T value)
        return "measurable value"
```

Conformance is structural: a type satisfies an interface when functions with the required signatures exist in the module that declares the type or in the module that declares the interface ([Section 6.6](#generic-semantics){.xref}).

### Type aliases {#type-declarations}

`type` gives a second name to a type. The alias and the original are the same type.

```huros
type Matrix = array of (array of (float32, 4), 4)
type Entry of V = tuple of (string, V)
```

### Constants and variables {#binding-declarations}

`constant` declares a name that is never reassigned. `variable` declares a name that may be reassigned and edited. A loan is never rebound, so a `constant` of type `edit T` can still be assigned to: the assignment writes the referent ([Section 3.3.1](#assignment){.xref}). Either may give a type, an initializer, or both; a declaration without an initializer must give a type and is then subject to definite initialization ([Section 6.2](#initialization){.xref}). A tuple value may be split into names.

```huros-fragment
constant integer32 limit = 64
variable integer32 count = 0
variable string label
constant (quotient, remainder) = (17 / 5, 17 % 5)
label = "items"
count += limit
```

At module level, the initializer of a `constant` or `variable` is evaluated at compile time. A module-level `constant` is placed in read-only storage, so its type must give read access only: it may not have interior mutability ([Section 5.6](#anchors){.xref}) or contain an exclusive value, that is, an edit loan, an editview or an `editdynamic` value ([Section 5.5](#loans){.xref}); otherwise the declaration is error `H0314`. A module-level constant is never moved out of, because read-only storage cannot record that it is empty: a value of a type that is not copyable is used through read loans (`H0419`). A module-level `variable` is placed in writable storage, so its initial value may have interior mutability.

**Module-level variables.** Every thread, every interrupt handler and every signal handler can name a module-level `variable`, and the compiler cannot see all the functions that use it at a given time. The type of a module-level variable must therefore be unanchored ([Section 5.6](#anchors){.xref}), so that nothing stored in it can refer to storage that ends (`H0417`). Checked code may only read a module-level variable and lend it for reading, and only when its type is shareable ([Section 6.8](#concurrency){.xref}). Types such as `atomics.atomic of integer` and `sync.mutex of T` are shareable and change only through their own synchronized functions, which take read loans, so they are the usual types of module-level variables. Assigning a module-level variable, lending it for editing, moving out of it, and any use of one whose type is not shareable require an `unchecked` context ([Section 5.11](#unchecked){.xref}). The rule is the same for variables with `pragma threadlocal` and inside interrupt handlers, and a loan of a thread-local variable also counts as a loan of a local, because its instance ends with its thread ([Section 6.8](#concurrency){.xref}).

### Foreign declarations {#foreign-declarations}

`foreign` declares a function or variable defined outside Huros. The declaration has no body. Calls and accesses require an `unchecked` context ([Section 6.10](#ffi){.xref}).

```huros
pragma linkname "write"
pragma callingconvention system
foreign function integer systemwrite(integer32 descriptor, pointer of unsignedinteger8 data,
        unsignedinteger count)
```

## Statements {#statements}

### Assignment and expression statements {#assignment}

An assignment stores a value into a place: a variable, a field, an element, or the referent of an `edit` loan. Loans are never rebound: assigning to a place whose type is `edit T`, whether a local, a parameter or a field, writes the referent, so `constant slot = edit numbers[1]` followed by `slot = 50` stores 50 into `numbers[1]`, and assigning to a place whose type is `read T` is error `H0409`, because it can neither write the referent nor rebind the loan. A view, editview, `string`, `dynamic` or function value held in a `variable` is replaced by assignment, which changes what the variable refers to and not the storage it referred to. Compound assignments `+=`, `-=`, `*=`, `/=`, `%=`, `&=`, `|=`, `^=`, `<<=` and `>>=` apply the operator and store the result. Assignment is a statement and produces no value. (G3)

An expression used as a statement must be a call, possibly under `try`, `must` or `else`. A call whose result type is neither `nothing` nor `never`, and whose result is not used, is error `H0307`; a call to a failable function whose failure is not handled is error `H0306`.

### Conditionals {#conditionals}

`if`, `elseif` and `else` select one block. A condition is a `boolean` expression or a **binding condition**: `constant` or `variable`, a name, `=` and an expression of optional or outcome type. The block runs when the value is present (or successful), with the name bound to the contained value. As in `match` ([Section 6.4](#pattern-semantics){.xref}), when the expression is a place, `constant` binds a read loan of the contained value and `variable` an edit loan, which needs mutable access to the place; when it is a temporary, the name receives the contained value by ownership. The target may also be a parenthesized list of names when the contained value is a tuple, as in `while constant (name, count) = stock.next(edit position)`; each name then binds one element in the same way. A binding condition therefore never moves out of a place.

```huros
from collections import map

function describe(map of (string, integer) stock, string item)
    if constant count = stock.find(item)
        print("{item}: {count}")
    elseif item == ""
        print("no item given")
    else
        print("{item} is not stocked")
```

### Loops {#loops}

`while` repeats its block while a condition holds; it accepts binding conditions. `repeat` runs its block, then evaluates the condition after `until` and repeats while the condition is false. Names declared in the body of a `repeat` are visible in its `until` condition.

`for` iterates over an iterable value ([Section 9.4](#standard-interfaces){.xref}). Arrays, views, editviews and strings are iterated directly, without the interfaces, and the loop variable is a read loan of each element, or a character of a string ([Section 4.8](#sequence-types){.xref}). Any other subject is iterated through its `iterable` conformance, and the loop variable has its item type: a read loan of each element for a list, the value itself for a range, a `string` for a splitter and a tuple for a map. `for edit` makes it an edit loan of each element, directly for arrays and editviews and through the `editable` conformance otherwise, and iterating over `move` of a value consumes the value and binds each element by ownership; a temporary subject whose type is consumable but not iterable, such as a directory listing, is consumed in the same way. A parenthesized list of names splits tuple elements.

```huros
from collections import map

function demonstrateloops(edit array of (integer, 4) values, map of (string, integer) totals)
    for edit value in values
        value *= 2
    for (name, total) in totals
        print("{name} {total}")
    for index in 0 until values.length
        print("{index}: {values[index]}")
    variable attempts = 0
    repeat
        constant done = attempts >= 3
        attempts += 1
    until done
```

A loop may be labelled with `as` and a name. `break` leaves the innermost loop or the labelled loop; `continue` ends the current iteration: in a `while` loop it goes to the next test of the condition, in a `for` loop to the next element, and in a `repeat` loop to the `until` condition, as reaching the end of the body does. A name that a `repeat` condition uses must therefore be initialized at every `continue` of that loop (`H0501`).

```huros
function boolean containszero(view of array of (integer, 3) rows)
    variable found = false
    for row in rows as scan
        for cell in row
            if cell == 0
                found = true
                break scan
    return found
```

### Match {#match-statement}

`match` evaluates its subject once and runs the block of the first `case` whose pattern matches and whose guard, if any, is true. Alternatives in one case are separated by `or`. An `else` block runs when no case matches. A `match` without `else` must cover every value of its subject with cases that have no guard, which is decided for enumerations, `boolean`, optionals, outcomes, tuples of these and integer types ([Section 6.4](#pattern-semantics){.xref}); a case with a guard covers no value for this purpose, since its guard may be false, and a match over a subject of any other type needs `else`. A violation is error `H0305`, so some block always runs.

```huros
function string label(integer code)
    match code
        case 0
            return "zero"
        case 1 to 9
            return "digit"
        case -1 or -2
            return "small negative"
        else
            return "other"
```

### Exits {#exits}

`return` ends the function, with a value unless the result type is `nothing`. `fail` ends the function by reporting an error ([Section 6.3](#errors){.xref}). `break` and `continue` are described with loops.

**Reaching the end of a function.** A path through a body ends at `return`, at `fail`, at a call or other expression of type `never`, such as `trap(message)`, or at a loop that never completes, which is a `while` whose condition is the literal `true` and whose body has no `break` that leaves it. An `if` with an `else`, or a `match`, which always runs one of its blocks, ends every path through it when each of its blocks does, and an `unchecked` block when its body does; an `if` without an `else` never does. In a function whose result type is not `nothing`, the end of the body must be unreachable, so every path ends in one of these ways; in a function whose result type is `never`, in addition, no `return` may appear. A violation of either rule is error `H0328`. A function whose result type is inferred and whose end is reachable has the result type `nothing`, so none of its `return` statements may carry a value ([Section 4.17](#inference){.xref}).

### Defer {#defer}

`defer` schedules a statement, or an indented block, to run when control leaves the enclosing block by any path: falling off the end, `return`, `break`, `continue`, `fail` or `try`. Deferred statements run in the reverse order of their `defer` statements, before the block's local values are destroyed. A deferred statement may not leave itself: a `return`, `fail` or `try`, an `else` fallback that exits, or a `break` or `continue` of a loop outside the deferred statement, is error `H0329`, so running deferred statements never starts a second exit; loops inside a deferred statement may use `break` and `continue`. They do not run when the program traps. A deferred statement is checked as if it were written at every point where it runs, so it cannot use a value that has been moved by then.

```huros
pragma linkname "close"
pragma callingconvention system
foreign function integer32 systemclose(integer32 descriptor)

function useboth(integer32 first, integer32 second)
    defer
        unchecked "both descriptors are open and owned by this function"
            ignore(systemclose(second))
            ignore(systemclose(first))
    print("working")
```

### Unchecked blocks {#unchecked-statement}

`unchecked` followed by a string literal and a block marks code in which the operations listed in [Section 5.11](#unchecked){.xref} are allowed. The string states why the block is sound; an empty string is error `H0805`. The string must not contain interpolation.

### Empty statement {#pass}

`pass` does nothing. It is the only statement in an empty block.

## Expressions {#expressions}

### Primary expressions {#primary-expressions}

Literals, names, parenthesized expressions, tuple literals such as `(count, name)`, array literals such as `[1, 2, 3]`, and anonymous functions are primary expressions. A reserved type name, or a name bound to a type, is a primary expression when it is called or has a property selected.

### Calls and construction {#calls}

A call lists positional arguments, then named arguments of the form `name = value`. Arguments are evaluated from left to right. Loans for `read` and `edit` arguments are created after all argument values have been computed, immediately before control enters the callee, so `items.append(items.length)` is accepted ([Section 5.5](#loans){.xref}).

A function named `length` whose only parameter is a read loan of a collection is called as a property, `c.length`, without parentheses, the same way as the length of arrays, views and strings; it is the only property that a program can declare. The prelude's other properties, `start`, `bytes` and `address`, and the type properties of [Section 9.3](#type-properties){.xref}, are written the same way. A call of the form `x.f(arguments)` calls `f(x, arguments)`, and `x.f of T (arguments)`, with explicit type arguments, calls `f of T (x, arguments)`. The name `f` is looked up first among the functions of the module that declares the type of `x`. When that module declares a function named `f`, the call is resolved among those functions alone, and a call that none of them accepts is error `H0301`; only when it declares none is `f` looked up among the names in scope. The receiver `x` is passed in the mode of the first parameter of `f` without a marker. When that parameter is in `take` mode, `x` is a named place and its type is not copyable, the call would move `x` without a visible marker, so the method form is error `H0413` and the call is written `f(move x, arguments)`; a temporary receiver is moved as any temporary is. Among the arguments of calls, this receiver, a temporary passed to an `edit` parameter ([Section 3.4.3](#access-markers){.xref}) and the place operands of `assembly` ([Section 6.12](#hardware){.xref}) are the only ones whose mode is not written. Outside calls, loans are also made without a marker by a closure that captures a variable ([Section 6.5](#closures){.xref}), by the `variable` form of a binding condition ([Section 3.3.2](#conditionals){.xref}), and by the call of a cleanup function in `edit` mode when a value is destroyed ([Section 6.2](#initialization){.xref}). (G3)

A **[type call]{.ix}** constructs a value: `Point(x = 1.0, y = 2.0)` builds a structure, and a type whose module declares an exported function named `create` returning that type is constructed by that function, as in `list of integer (memory.heap)`. Trailing type arguments that are omitted are inferred from the arguments and the expected type; defaults apply only to those that remain undetermined, so `list of integer (read arena)` is a list whose allocator type is `read memory.arena`.

### Access markers {#access-markers}

`read`, `edit` and `move` apply to a place.

- `read place` creates a read loan. It is needed to bind a loan to a name, as in `constant first = read people[0]`, and to pass a loan as a value to a parameter whose type is a loan type or a type parameter, as in `list of integer (read arena)`, where the allocator type becomes `read memory.arena`.
- `edit place` creates an edit loan. It is required for every named place passed to an `edit` parameter, and it binds a loan to a name, as in `constant slot = edit grid[row][column]`. A temporary, such as the result of a call, may be passed to an `edit` parameter without a marker; it is destroyed at the end of the statement. The marker is also required, whatever the mode of the parameter, when a named array, list or fixed list place is passed where an `editview` is expected: `edit place` then makes an edit loan of the place for the call, from which the editview is coerced ([Section 4.18](#conversions){.xref}). A missing marker is error `H0414`. The receiver of a method call is the exception: it is passed without a marker, and when it is coerced to an editview the call makes the edit loan for it exactly as `edit receiver` would ([Section 3.4.2](#calls){.xref}).
- `move place` transfers ownership out of the place, which becomes empty. It is required whenever a value of a type that cannot be copied leaves a named place, except in a `return` statement.

```huros
from strings import text
import memory

function keep(take text value)
    print(value)

function main()
    variable message = text(memory.heap)
    message.append("hello")
    keep(move message)
    variable numbers = [4, 5, 6]
    constant slot = edit numbers[1]
    slot = 50
    print("{numbers[1]}")
```

```output
hello
50
```

### Error and absence operators {#error-operators}

`try expression` returns the error or absence to the caller. `must expression` traps with code `T0004` on error or absence. `expression else fallback` evaluates the fallback instead. The fallback may be an expression of the same type, or one of `return`, `break`, `continue` and `fail` with their operands. These forms apply to values of optional and outcome types and to calls of failable functions ([Section 6.3](#errors){.xref}).

### Operators {#operators}

Arithmetic, bitwise and comparison operators apply to the types listed in [Section 4.19](#arithmetic){.xref}. Two rules remove the usual precedence puzzles: an arithmetic operator and a bitwise operator, or two different bitwise operators, cannot appear in one expression without parentheses (`H0104`), where the prefix `~` counts as bitwise and the prefix `-` as arithmetic; and `and` and `or` cannot be mixed without parentheses (`H0102`). Comparisons do not chain (`H0103`). `x is name` tests whether an enumeration, optional or outcome value is the named variant, and `x is none` tests for absence.

`a to b` and `a until b` form inclusive and half-open ranges of integers or characters. A range used as an index selects a view.

## Operator precedence and associativity {#precedence}

The table lists operators from the strongest binding to the weakest.

| Level | Operators | Associativity | Notes |
|---|---|---|---|
| 1 | call `f(...)`, index `a[...]`, member `a.b`, type arguments `t of ...` | left | postfix |
| 2 | `move`, `read`, `edit` | prefix | operand is a place |
| 3 | `try`, `must` | prefix | apply to the whole postfix expression that follows |
| 4 | `-` (negation), `~` (complement) | prefix | `~` counts as bitwise and `-` as arithmetic for the mixing rule; `-` before a literal forms a negative literal |
| 5 | `*`, `/`, `%` | left | arithmetic |
| 6 | `+`, `-` | left | arithmetic |
| 5 and 6 | `&`, <code>&#124;</code>, `^` chains; `<<`, `>>` | left; shifts do not associate | bitwise; a bitwise operation may not share an expression with arithmetic or with another bitwise operator |
| 7 | `to`, `until` | none | ranges |
| 8 | `==`, `!=`, `<`, `<=`, `>`, `>=`, `is` | none | comparisons do not chain |
| 9 | `not` | prefix | |
| 10 | `and` chains, `or` chains | left | `and` and `or` do not mix |
| 11 | `else` | right | fallback |

Assignment and compound assignment are statements, not operators, so they have no precedence.

## Patterns {#patterns}

A **[pattern]{.ix}** appears after `case`. The forms are:

- an integer, string, `true` or `false` literal, which matches equal values;
- a range of integer or single-character string literals with `to` or `until`;
- `none`, which matches an absent optional, and `present(subpattern)`, which matches a present one;
- a variant name, optionally followed by parenthesized subpatterns for its payload;
- a parenthesized list of at least two subpatterns, which matches a tuple;
- inside parentheses, the name `_`, which matches any value and binds nothing, and may appear any number of times.

At the top level of a case, a name always denotes a variant of the subject's type; a name that is not a variant is error `H0201`. Inside parentheses, a name that denotes a variant of the expected payload type is a variant pattern, `_` matches anything, and any other name binds the corresponding value. A name other than `_` may be bound at most once in one alternative (`H0205`), and a name bound in one alternative of an `or` pattern must be bound in every alternative with the same type. A guard, written `if` and a condition after the patterns, is evaluated only when the patterns match.

## Pragmas {#pragmas}

A **[pragma]{.ix}** line has the form `pragma` name arguments. The set of pragma names is fixed. Each pragma has a scope that determines where it may appear and what it applies to.

- **Module scope.** `pragma module` followed by another pragma name and its arguments applies that pragma to every declaration in the module. It must appear before every import and declaration.
- **Declaration scope.** A pragma line immediately before a declaration, possibly among other pragma and documentation lines, applies to that declaration.
- **Block scope.** A pragma line at the start of a block, not followed by a nested function, applies to the rest of the block.

A pragma argument is a name, a type name, a literal or one of the reserved words `none`, `true`, `false`, `type` and `must` ([Appendix A](#grammar){.xref}). A pragma in a position its scope does not allow, an unknown pragma name, or an invalid argument is error `H0101`.

| Pragma | Scope | Arguments | Effect |
|---|---|---|---|
| `module` | module | a module-capable pragma (`checks`, `floatingpoint`) and its arguments | Applies the pragma to every declaration of the module. |
| `checks` | module, function, block | `forbid` or `allow`, then optional kinds: `bounds`, `overflow`, `division`, `shift`, `slice`, `region`, `stack`, `must` | `forbid` makes every residual run-time check of the listed kinds in scope a compile-time error `H0701`; with no kinds listed, it applies to all eight. `allow` cancels an enclosing `forbid` for the listed kinds, or all eight, within its own scope; the innermost pragma for a kind decides, a block's over its function's and a function's over its module's. `stack` covers the entry comparison of [Section 5.2](#safety-boundary){.xref}, and `must` covers every `must` in scope. No code generation change. |
| `floatingpoint` | module, function, block | `strict` (default) or `relaxed` | `relaxed` permits reassociation, contraction to fused multiply-add, reciprocal approximation, approximate library functions and ignoring the sign of zero. It never permits assuming that values are not NaN or infinite. |
| `inline` | function | `always`, `never` or `hint` | Requests or forbids inlining; `always` is an error if inlining is impossible (recursion, address taken). |
| `cold` | function | none | Marks the function rarely executed; branches to calls of it are laid out as unlikely. |
| `optimize` | function | `speed`, `size` or `none` | Overrides the profile's optimization goal for this function. |
| `targetfeature` | function | a string of comma-separated features | Compiles the function for additional instruction set features. Calls from code without those features are allowed only under a matching feature test ([Section 6.12](#hardware){.xref}); otherwise error `H0704`. |
| `linkname` | function, module variable, module constant, foreign declaration | a string | Sets the exact symbol name; an assumption pragma on a definition in Huros. |
| `linkage` | function, module variable, module constant | `internal`, `external` or `weak` | Sets symbol linkage; `weak` is an assumption pragma. |
| `section` | function, module variable, module constant | a string | Places the symbol in the named object file section; an assumption pragma on a definition in Huros. |
| `alignment` | structure, field, module variable, module constant | a power of two | Raises the minimum alignment. |
| `layout` | structure | `huros` (default), `system`, `packed`, `bits` or `overlay` | Selects the field layout algorithm ([Section 4.20](#layout){.xref}). |
| `representation` | enumeration | an integer type name | Fixes the discriminant type; a payload-free enumeration then has the representation of that integer. |
| `callingconvention` | function, foreign function | `huros`, `system`, `sysv64`, `win64`, `aapcs`, `aapcsvfp`, `stdcall`, `fastcall`, `vectorcall`, `interrupt` or `ptxkernel` | Selects the calling convention ([Section 6.10](#ffi){.xref}). |
| `naked` | function | none | Emits no prologue or epilogue. The body must be one `unchecked` block holding only `assembly` forms (`H0804`). |
| `entry` | function | none | The program entry of a freestanding executable, with no parameters and the result type `never`, or the signature that [Section 6.12](#hardware){.xref} gives for its target (`H0323`). |
| `traphandler` | function | none | The function a freestanding program runs on a trap, with the signature `function never name(diagnostics.trapinfo information)` (`H0323`; [Section 6.13](#traps){.xref}). |
| `stackcheck` | function | `on` or `off` | Controls the stack limit comparison on targets without guard pages; `off` is an unchecked assertion listed in the audit report. |
| `region` | function | a positive integer literal, a number of bytes | The function runs with a result region of its own, a block of that many bytes in its stack frame, which takes the place of its thread's region from entry to exit; the function may not return or report a fresh value (`H0408`). It lets callbacks on threads without a region, and interrupt and signal handlers, create fresh values ([Section 5.7](#result-regions){.xref}). |
| `test` | function | none | Registers a test for `huros test`; the function is omitted from other builds. |
| `when` | any declaration, import line | a configuration condition | Includes the declaration or import only when the condition holds ([Section 6.7](#compile-time){.xref}). |
| `deprecated` | any exported declaration | a string | Uses produce warning `W0901` with the message. |
| `threadlocal` | module variable | none | One instance of the variable per thread. |
| `library` | foreign declaration | a string | Links the named library. |
| `variadic` | foreign function | none | Arguments after the declared ones use the target's variadic convention. |
| `assume` | structure | `sendable` or `shareable`; optionally `when` followed by pairs of a type parameter and a property; then a string reason | Asserts a thread-safety property the compiler cannot derive, by default whenever every type argument has it ([Section 6.8](#concurrency){.xref}); listed in the audit report. |
| `likely`, `unlikely` | block of a branch | none | Branch weight information for the enclosing conditional. |
| `unroll` | block of a loop body | a count, `full` or `never` | Loop unrolling request. |
| `vectorize` | block of a loop body | `on` or `off` | Loop vectorization request; never changes results. |

The pragmas fall into four groups. `checks`, `inline`, `cold`, `optimize`, `deprecated`, `likely`, `unlikely`, `unroll` and `vectorize`, together with `linkage internal` or `external`, never change what a checked program computes: they affect code generation, symbols or diagnostics, or make the compiler reject more programs. `module`, `when`, `test`, `layout`, `alignment`, `representation`, `threadlocal`, `floatingpoint`, `naked`, `entry`, `traphandler`, `targetfeature`, `callingconvention` and `region` are part of the meaning of the program and are specified with the constructs they affect; under the rules stated there, none of them weakens the memory safety guarantee. `library`, `variadic` and `linkname` on a foreign declaration belong to foreign declarations, which are audited unchecked constructs ([Section 6.10](#ffi){.xref}). The **assumption pragmas**, `assume`, `stackcheck off`, and `linkname`, `linkage weak` and `section` on a definition in Huros, are unchecked assertions that the audit report lists ([Section 5.11](#unchecked){.xref}). A function with the `interrupt` or `ptxkernel` calling convention is called only by the hardware or the driver, so a direct call of one, or its use as a value other than as the argument of `hardware.handler` ([Section 6.12](#hardware){.xref}), is error `H0810`. The language calls some functions on its own: the functions that satisfy interface requirements, through operators, interpolation, loops, hash collections and generic code, cleanup functions and `create` functions. None of them may have `pragma targetfeature` (`H0704`) or the `interrupt` or `ptxkernel` calling convention (`H0810`), because those calls are made without a feature test and with the ordinary calling convention. (G1, G2, G4)
