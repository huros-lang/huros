# Lexical structure {#lexical}

## Source text {#source-text}

A Huros source file is a sequence of Unicode scalar values encoded in UTF-8. A byte order mark at the start of the file is ignored. Lines end with a line feed (U+000A) or a carriage return followed by a line feed; a carriage return in any other position is error `H0001`. Source files use the extension `.huros`, and each file is one module ([Section 6.9](#modules){.xref}).

Outside comments, documentation text and string literals, the only characters that may appear are ASCII letters, ASCII digits, the underscore, the space, and the operator characters listed in [Section 2.10](#operator-tokens){.xref}. Any other character is error `H0011`. (G3)

## Lines, indentation and blocks {#lines}

A **physical line** is the text between two line ends. A **logical line** is one physical line, or several physical lines joined by the continuation rules below. A physical line that contains only spaces is blank and is ignored.

The **[indentation]{.ix}** of a logical line is the number of space characters before its first token on its first physical line. The following rules apply.

1. Indentation consists of spaces only. A tab character before the first token of a line is error `H0002`. Tab characters may appear inside comment and documentation text, and nowhere else.
2. The first logical line of a file has indentation zero.
3. A **block** is the sequence of logical lines that follows a block header and is indented exactly four spaces more than the header. An increase of any other amount is error `H0003`.
4. A block ends at the first logical line whose indentation is smaller than the block's indentation. That line must have the indentation of an enclosing block; otherwise it is error `H0005`.
5. Every block contains at least one statement. An empty block is written with the statement `pass`.

The block headers are the lines that begin a function, structure, enumeration or interface declaration, `if`, `elseif`, `else`, `while`, `for`, `repeat`, `match`, `case`, `unchecked`, and `defer` with nothing after it on the line. There is no single-line block form: a block always starts on the line after its header. (G3)

```huros
function integer classify(integer value)
    if value < 0
        return -1
    elseif value == 0
        pass
    else
        return 1
    return 0
```

### Continuation lines {#continuation}

A logical line continues onto the next physical line in two situations.

- **Inside brackets.** While a parenthesis or square bracket opened on the logical line is still open, line ends are ignored. Indentation inside brackets is not significant.
- **After an operator.** When the last token of a physical line (ignoring a trailing comment) is a binary operator symbol, an assignment operator, a comma, or one of the words `and`, `or`, `to`, `until`, `else` and `is`, and the line has at least one token before it, the logical line continues. Each continuation line must be indented more than the first line of the logical line; otherwise it is error `H0022`.

```huros
import math

function integer weightedtotal(integer first, integer second, integer third)
    constant total = first * 3 +
            second * 2 +
            third
    return math.clamp(
        total,
        0,
        1000
    )
```

A file that ends inside an open bracket or after a continuation operator is error `H0023`. (G3, G6)

## Comments {#comments}

The keyword `comment` introduces every **[comment]{.ix}**. Comment text is not tokenized and may contain any character, including tabs, quotation marks and braces. Comments are removed before indentation is computed and have no effect on the program. There are three forms.

```huros
comment This is a single line comment

comment
    This is a comment that
    takes multiple lines

function integer answer() comment a trailing comment after a signature
    return 42
```

The forms are distinguished by these rules, applied to each physical line outside string literals:

1. When the word `comment` appears as a token, the remainder of the physical line, with leading spaces removed, is its text. The word is reserved, so this can never be confused with an identifier; an identifier that merely contains the letters, such as `commentcount`, is a different word.
2. **Single-line form.** `comment` is the first token of the line and text follows it on the same line. The whole line is a comment.
3. **Trailing form.** `comment` follows other tokens on the line and text follows it. The tokens before it form the line; the text is a comment. A signature line followed by a trailing comment is still a block header.
4. **Multi-line form.** `comment` is the only token on its line. The comment body is every following physical line that is blank or indented more than the `comment` line, up to the first non-blank line indented the same or less. The body must contain at least one non-blank line; an empty body is error `H0004`.
5. A trailing `comment` with no text after it is error `H0004`. This rule removes the only possible ambiguity: without it, the indented lines after `function f() comment` could be either the comment body or the function body.
6. Inside brackets only the single-line and trailing forms may appear. A multi-line comment that starts inside brackets is error `H0004`.
7. Lines are read once, from the top of the file. Inside the text of a comment, including a multi-line body, neither `comment` nor `documentation` begins anything, and the same holds inside documentation text ([Section 2.4](#documentation){.xref}).

## Documentation {#documentation}

**[Documentation]{.ix}** is text attached to a declaration. It feeds editor hover and completion, and `huros document` turns it into reference pages ([Section 8.6](#tool-document){.xref}). It has a single-line form, `documentation` followed by text on the same line, and a block form, `documentation` alone on its line followed by an indented body, with the same extent rule as a multi-line comment.

Documentation attaches to the declaration that follows it: a module-level declaration, a nested function, a structure field, an enumeration variant or an interface member. Pragma lines may stand between the documentation and the declaration. Documentation that is not followed by a declaration at the same indentation is error `H0020`.

The text of a documentation body has a small fixed format.

- The first paragraph is the **summary**. Editors show it in completion lists and hover.
- A line that begins with one of the field words below starts a field. The field continues on following lines until a blank line or another field word. Field words are recognised only in lowercase, only as the first word of a line, and only at the body's own indentation, so a summary that begins with `Returns` is text, and so is a line of an example that begins with `output`. The `example` and `output` fields consist of the lines indented beyond the field word, blank lines included, and end at the first line back at the body's indentation. A text line that must begin with a field word in lowercase starts with a backslash, which is not shown: `\see` begins a line with the word `see`.
- Text between two backquote characters is shown as code. A line that begins with a hyphen and a space is a list item.

| Field | Form | Meaning and check |
|---|---|---|
| `parameter` | `parameter name text` | Describes a parameter. The name must be a parameter of the declaration (`H0024`). |
| `returns` | `returns text` | Describes the result. |
| `fails` | `fails text` | Describes when each error is reported. Allowed only on declarations with a `fails` clause. |
| `complexity` | `complexity text` | Time and space complexity. |
| `allocates` | `allocates text` | Which allocator is used and when. |
| `safety` | `safety text` | The obligations a caller must meet. Required on every `unchecked` function (`H0806`). |
| `example` | `example`, then an indented block of Huros code | Compiled and run by `huros test`. |
| `output` | `output`, then an indented block of text | The exact standard output of the preceding example; `huros test` compares it. |
| `see` | `see qualified.name` | A cross-reference, resolved like an identifier. |

```huros
documentation
    Returns the greeting for a name.
    parameter name the person to greet
    returns a new string in the caller's result region
    example
        print(greet("Ana"))
    output
        Hello Ana
export function string greet(string name)
    return "Hello {name}"
```

## Identifiers {#identifiers}

An **[identifier]{.ix}** is a single word made of ASCII letters, ASCII digits and underscores that does not start with a digit.

```ebnf
identifier = ( letter | "_" ) { letter | digit | "_" } ;   (* not a reserved word *)
letter     = "A" | ... | "Z" | "a" | ... | "z" ;
digit      = "0" | ... | "9" ;
```

Identifiers are case-sensitive: `Count`, `count` and `COUNT` are three names. `x12`, `HHFH_DDHD`, `hhh_dsw`, `_cache`, `Point3`, `_` and `__1` are identifiers; `12x` is a malformed number (`H0010`). Identifiers are limited to ASCII so that two names that look identical are identical, and no normalisation step is needed to compare them; [Section 1.5](#goal-conflicts){.xref} records this as a decision (G3). Text in any script may appear in strings, comments and documentation.

**Collision rules.** The exact spellings of the keywords ([Section 2.6](#keywords){.xref}), the aliases ([Section 2.8](#aliases){.xref}) and the reserved type names ([Section 2.7](#reserved-types){.xref}) are reserved and cannot be used as identifiers. Reservation is by exact spelling: `Match`, `Type` and `READ` are ordinary identifiers. Because every reserved word is lowercase, a reader can classify a word at a glance: a lowercase word from the tables is reserved, every other word is a name. Warning `W0101` reports an identifier that differs from a reserved word only by letter case, so code bases can avoid such names without the language forbidding them.

**Naming convention.** Keywords, builtins, type names, standard library modules, functions and methods are **flatlowercase**: all lowercase with words joined and no separators, as in `unsignedinteger8`, `elseif` and `readwritelock`. This is a convention for the language and library surface. The compiler does not apply it to programs.

**Prelude names.** The names declared by the prelude ([Section 9.2](#builtins){.xref}), such as `print`, `view` and `optional`, are not reserved. A declaration may reuse one. Warning `W0205` reports a module-level declaration that hides a prelude function, type or constant other than a member of an interface; parameters, locals and the functions that satisfy an interface's requirements, such as a `format` that makes a type `printable`, never produce it, because they hide nothing that the rest of the module would otherwise mean.

## Keywords {#keywords}

Huros has 49 keywords. The starting inventory of twenty words was reviewed one by one: all twenty were kept, and four of them (`else`, `until`, `from`, `as`) gained a second, related use. Twenty-nine words were added. Each row states the decision and the goal it serves.

<!-- generate: keyword-table -->

## Reserved type names {#reserved-types}

The **reserved type names** are the names of the scalar types: `boolean`, `character`, `string`, `integer`, `unsignedinteger`, `float16`, `bfloat16`, `float32`, `float64`, `float128`, `nothing` and `never`, and `integer` or `unsignedinteger` followed by a width. The aliases `int` and `uint` followed by a width are listed separately in [Section 2.8](#aliases){.xref}. A width is decimal digits without a leading zero, from 2 to 128 for a signed type and from 1 to 128 for an unsigned type. Only the words with a valid width are reserved; any other word of the same form, such as `integer200`, `int1`, `uint256` or `int08`, is an ordinary identifier, for which warning `W0102` notes the resemblance to a type name. The composite type constructors (`view`, `editview`, `array`, `tuple`, `optional`, `outcome`, `pointer`, `vector`, `dynamic`, `editdynamic`, `foreignfunction` and `range`) are prelude names, not reserved words, so that common variable names such as `view` remain available. Types are described in [Chapter 4](#types){.xref}.

## Aliases {#aliases}

Some reserved words are long enough that a short spelling helps when typing. Each official **[alias]{.ix}** below is a second spelling of exactly one canonical word. The lexer replaces an alias by its canonical word before parsing, so an alias can appear wherever its canonical word can. This document always uses the canonical forms. `huros format` keeps an author's spelling unless `--canonical` is given.

<!-- generate: alias-table -->

**The aliases are unambiguous.** The argument has four steps.

1. The alias set, the keyword set and the set of reserved type names, the productions `alias`, `keyword` and `reserved-type-name` of [Appendix A](#grammar){.xref}, are pairwise disjoint, so no word is both an alias and a canonical word.
2. The mapping from alias to canonical word is a function: each alias has exactly one canonical word. `float` maps to `float64`, and the families `int` followed by digits and `uint` followed by digits map digit-for-digit to `integer` and `unsignedinteger` followed by the same digits.
3. Words are formed by the longest run of letters, digits and underscores, so `int`, `int32`, `interface` and `integer` are always four different words; no alias can match a prefix of another word.
4. Each alias belongs to the same grammatical category as its canonical word (keyword to keyword, type name to type name). Replacing every alias in a token sequence by its canonical word therefore yields a token sequence with the same parse.

## Literals {#literals}

### Integer literals {#integer-literals}

An **integer literal** is written in decimal, hexadecimal (`0x`), octal (`0o`) or binary (`0b`). An underscore may separate two digits for readability. A decimal literal other than `0` does not start with `0`, which is error `H0010`, so a reader never has to guess whether a leading zero means octal. A literal followed directly by a letter or underscore is error `H0010`.

```huros-fragment
constant decimal = 1_000_000
constant mask = 0xFF_FF
constant mode = 0o755
constant flags = 0b1010_0001
```

An integer literal has no type of its own; it takes the integer type its context requires and must lie within that type's range, otherwise it is error `H0309`. [Section 4.17](#inference){.xref} lists the positions that give a literal its type; without one it has type `integer`. A minus sign applied to a literal forms a negative literal for this check, so `integer8 low = -128` is accepted.

### Floating-point literals {#float-literals}

A **floating-point literal** has a decimal point with digits on both sides, an exponent, or both: `1.5`, `2.0e-3`, `6e23`. A hexadecimal form with a binary exponent gives exact values: `0x1.8p3` is 12.0. A floating-point literal denotes the value of its context type nearest to the written number, rounding to even on ties. A literal that would round to infinity, or to zero from a non-zero value, is error `H0309`. Without an expected type it has type `float64`.

### Boolean and absence literals {#other-literals}

`true` and `false` are the values of `boolean`. `none` is the absent value of every optional type and takes its type from context.

### String literals {#string-literals}

A **[string literal]{.ix}** is text between double quotation marks on a single physical line. Its value is a `string` that refers to static storage, unless it contains interpolation. A string literal may not contain control characters; they are written as escapes.

| Escape | Meaning |
|---|---|
| `\\` | backslash |
| `\"` | quotation mark |
| `\n`, `\r`, `\t` | line feed, carriage return, tab |
| `\0` | the zero character |
| `\{`, `\}` | literal braces |
| `\x` followed by two hexadecimal digits | the ASCII character with that code, from `00` to `7F` |
| `\u{` hexadecimal digits `}` | the Unicode scalar value with that code, one to six digits |

Any other escape is error `H0017`. A brace that is not escaped starts or ends interpolation; a closing brace without an opening brace is error `H0015`.

### Interpolation {#interpolation}

**[Interpolation]{.ix}** inserts the text of a value into a string. A hole is an expression between braces, optionally followed by `as` and a format specification: `"total {count}"`, `"{address as hex width 8 zeropad}"`. The expression in a hole is an ordinary expression and may itself contain string literals. An empty hole is error `H0018`.

Interpolation is validated entirely at compile time: the expression in each hole is parsed and type-checked like any other expression, its type must satisfy the `printable` interface ([Section 9.4](#standard-interfaces){.xref}), and every format word must apply to that type. A literal with at least one hole produces a new `string` in the result region of the enclosing statement ([Section 5.7](#result-regions){.xref}); when the string is passed straight to `print`, `printerror` or a writer and every hole has a type whose formatting the prelude provides, such as a number, a `string` or a character, the string is never built: the text is formatted directly into the destination, which runs no program code, allocates nothing in the result region, even for a hole with `right` or `center` alignment, and so has no `region` check ([Section 5.10.2](#residual-checks){.xref}). When any hole's type has a `format` or `debugformat` written in Huros, the string is always built completely in the result region first, after every hole has been evaluated ([Section 6.1](#evaluation-order){.xref}), so that code never runs while the destination is being written or its lock is held.

| Format words | Applies to | Effect |
|---|---|---|
| `decimal`, `hex`, `upperhex`, `octal`, `binary` | integers | The base. `decimal` is the default. No base prefix is printed. |
| `fixed` N | floating-point | Exactly N digits after the decimal point. |
| `precision` N | floating-point | N significant digits. |
| `scientific` | floating-point | One digit before the point and an exponent. |
| `width` N | all | Minimum width in Unicode scalar values, padded with spaces. |
| `left`, `right`, `center` | all | Alignment within the width. Numbers default to `right`, all other values to `left`. |
| `zeropad` | integers, floating-point | Pads with zeros after the sign instead of spaces. |
| `sign` | integers, floating-point | Always prints the sign. |
| `debug` | all | The structural form produced by the type's `debugformat` function. |
| `quoted` | `string`, `character` | Adds quotation marks and writes escapes for control characters. |

A format word that does not apply to the hole's type, two base words, or two alignment words in one hole are error `H0311`. Without format words, integers print in decimal, and floating-point values print their shortest digits, in positional notation with at least one digit after the decimal point, as in `2500.0` and `0.1`, or with an exponent for very large and very small values, as in `1e17`; [Section 9.4](#standard-interfaces){.xref} gives the exact rule.

### Characters and bytes {#character-literals}

There is no separate character literal syntax. A string literal that contains exactly one Unicode scalar value has type `character` when its context requires a `character`. A string literal that contains exactly one ASCII character has type `unsignedinteger8` when its context requires an `unsignedinteger8`; its value is the character's code. Any other combination is error `H0301`.

```huros-fragment
constant character initial = "H"
constant unsignedinteger8 separator = ","
if separator == ","
    print("comma")
```

```output
comma
```

## Operators and punctuation {#operator-tokens}

The symbol tokens are the operators and the four kinds of brackets and separators. Every other piece of syntax is a word. (G3)

| Group | Tokens |
|---|---|
| Arithmetic | `+` `-` `*` `/` `%` |
| Comparison | `==` `!=` `<` `<=` `>` `>=` |
| Bitwise | `&` <code>&#124;</code> `^` `~` `<<` `>>` |
| Assignment | `=` `+=` `-=` `*=` `/=` `%=` `&=` <code>&#124;=</code> `^=` `<<=` `>>=` |
| Grouping, calls and indexing | `(` `)` `[` `]` |
| Member access and lists | `.` `,` |
| String delimiters, inside string literals only | `"` `{` `}` |

The words `and`, `or`, `not`, `is`, `to`, `until`, `else`, `try`, `must`, `move`, `read` and `edit` are also operators. Their precedence is given in [Section 3.5](#precedence){.xref}.
