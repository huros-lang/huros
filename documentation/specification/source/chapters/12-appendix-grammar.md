# Grammar {#grammar .appendix}

This appendix is the authoritative grammar of Huros. The reference validator used to check every sample in this document implements these productions one for one. Notation: `=` defines a production, `|` separates alternatives, `[ x ]` is optional, `{ x }` repeats zero or more times, terminals are in double quotes, and `(* ... *)` is commentary.

## Lexical grammar {#lexical-grammar}

```ebnf
line-end          = "\n" | "\r\n" ;
identifier        = ( letter | "_" ) { letter | digit | "_" } ;
                    (* is not a reserved word *)
letter            = "A" | ... | "Z" | "a" | ... | "z" ;
digit             = "0" | ... | "9" ;
reserved-word     = keyword | alias | reserved-type-name ;
keyword           = "function" | "return" | "if" | "elseif" | "else" | "for" | "in"
                  | "while" | "repeat" | "until" | "to" | "break" | "continue" | "match"
                  | "case" | "pass" | "defer" | "structure" | "enumeration" | "interface"
                  | "type" | "constant" | "variable" | "foreign" | "unchecked" | "import"
                  | "export" | "from" | "as" | "fails" | "fail" | "try" | "must" | "read"
                  | "edit" | "take" | "move" | "and" | "or" | "not" | "is" | "of" | "where"
                  | "true" | "false" | "none" | "comment" | "documentation" | "pragma" ;
alias             = "int" | "uint" | "bool" | "char" | "const" | "var" | "struct" | "enum"
                  | "float" | "int" width | "uint" width ;
reserved-type-name = "boolean" | "character" | "string" | "integer" | "unsignedinteger"
                  | "float16" | "bfloat16" | "float32" | "float64" | "float128"
                  | "nothing" | "never" | "integer" width | "unsignedinteger" width ;
width             = nonzero-digit { digit } ;
                    (* 2 to 128 after "integer" and "int"; 1 to 128 after "unsignedinteger"
                       and "uint" *)
decimal-digits    = digit { digit } ;
integer-literal   = decimal-literal | hex-literal | octal-literal | binary-literal ;
decimal-literal   = "0" | nonzero-digit { [ "_" ] digit } ;
nonzero-digit     = "1" | ... | "9" ;
hex-digit         = digit | "A" | ... | "F" | "a" | ... | "f" ;
octal-digit       = "0" | ... | "7" ;
hex-literal       = "0x" hex-digit { [ "_" ] hex-digit } ;
octal-literal     = "0o" octal-digit { [ "_" ] octal-digit } ;
binary-literal    = "0b" ( "0" | "1" ) { [ "_" ] ( "0" | "1" ) } ;
float-literal     = decimal-literal "." digit-run [ exponent ] | decimal-literal exponent
                  | "0x" hex-digit { [ "_" ] hex-digit } "." hex-digit { [ "_" ] hex-digit }
                    "p" [ "+" | "-" ] decimal-digits ;
digit-run         = digit { [ "_" ] digit } ;
exponent          = ( "e" | "E" ) [ "+" | "-" ] decimal-digits ;
string-literal    = '"' { string-character | escape | interpolation } '"' ;
                    (* on one physical line *)
string-character  = (* any Unicode scalar value except '"', "\", "{", "}"
                       and control characters *) ;
escape            = "\" ( "\" | '"' | "n" | "r" | "t" | "0" | "{" | "}"
                        | "x" octal-digit hex-digit | "u{" hex-digit [ hex-digit [ hex-digit
                          [ hex-digit [ hex-digit [ hex-digit ] ] ] ] ] "}" ) ;
                    (* the digits of \u{...} must form a Unicode scalar value *)
interpolation     = "{" expression [ "as" format-word { format-word } ] "}" ;
format-word       = "decimal" | "hex" | "upperhex" | "octal" | "binary" | "scientific"
                  | "left" | "right" | "center" | "zeropad" | "sign" | "debug" | "quoted"
                  | ( "width" | "fixed" | "precision" ) decimal-literal ;
symbol            = "+" | "-" | "*" | "/" | "%" | "==" | "!=" | "<" | "<=" | ">" | ">="
                  | "&" | "|" | "^" | "~" | "<<" | ">>" | "=" | "+=" | "-=" | "*=" | "/="
                  | "%=" | "&=" | "|=" | "^=" | "<<=" | ">>=" | "(" | ")" | "[" | "]"
                  | "." | "," ;
```

**Layout.** The procedure of [Section 2.2](#lines){.xref} first scans the physical lines once, from the top, outside string literals: where the word `comment` or `documentation` begins a comment or a documentation line or block, everything that the form claims, the rest of the line or the indented body ([Section 2.3](#comments){.xref}, [Section 2.4](#documentation){.xref}), is set aside, and inside it neither word begins anything, so a line that starts with `documentation` in a comment body is comment text and the word `comment` in documentation is ordinary text. The procedure then removes comments, joins continuation lines, and produces the tokens `NEWLINE` at the end of each logical line, `INDENT` where a logical line is indented four spaces more than the previous one, and `DEDENT` for each block that ends. A documentation line or block ([Section 2.4](#documentation){.xref}) becomes a single `DOCUMENTATION` token. Immediately after the symbol `.`, digits form a decimal literal and never a floating-point literal, so `pair.0.1` selects element 0 and then element 1. Spaces between tokens are not significant, except as indentation at the start of a line; "followed by" in the rules below means the next token, whatever spaces separate the two. The syntactic grammar is written over these tokens.

## Syntactic grammar {#syntactic-grammar}

```ebnf
module            = { module-pragma } { [ when-line ] import-line } { declaration-item } ;
when-line         = "pragma" "when" configuration-condition NEWLINE ;
module-pragma     = "pragma" "module" identifier { pragma-argument } NEWLINE ;
pragma-line       = "pragma" identifier
                    ( configuration-condition | { pragma-argument } ) NEWLINE ;
                    (* the condition form is used by "when" only *)
pragma-argument   = identifier | reserved-type-name | integer-literal | float-literal
                  | plain-string | "none" | "true" | "false" | "type" | "must" ;
import-line       = "import" module-path [ "as" identifier ] NEWLINE
                  | [ "export" ] "from" module-path "import" import-item
                    { "," import-item } NEWLINE ;
module-path       = identifier { "." identifier } ;
import-item       = identifier [ "as" identifier ] ;

declaration-item  = { DOCUMENTATION NEWLINE | pragma-line }
                    [ "export" ] [ "unchecked" ] declaration ;
declaration       = function-declaration | structure-declaration | enumeration-declaration
                  | interface-declaration | type-declaration | binding-declaration NEWLINE
                  | foreign-declaration ;

function-declaration = function-header NEWLINE [ block ] ;
function-header   = "function" [ type ] identifier "(" [ parameter { "," parameter } ] ")"
                    [ "take" identifier { "," identifier } ]
                    [ "from" source-path { "," source-path } ]
                    [ "fails" type ]
                    [ where-clause ] ;
parameter         = [ "take" ] type identifier [ "=" expression ] ;
                    (* a leading read or edit in its type is the mode of Section 3.2.1 *)
source-path       = identifier { "." identifier } ;
where-clause      = "where" constraint { "," constraint } ;
constraint        = identifier "is" bound { "and" bound } ;
bound             = "type" | [ "take" ] type ;   (* "take" only before a function type *)

structure-declaration = "structure" identifier [ generic-parameters ] [ where-clause ] NEWLINE
                    INDENT member { member } DEDENT ;
member            = { DOCUMENTATION NEWLINE | pragma-line }
                    ( "pass" | [ "export" ] type identifier [ "=" expression ] ) NEWLINE ;
generic-parameters = "of" ( identifier
                    | "(" generic-parameter { "," generic-parameter } ")" ) ;
generic-parameter = identifier [ "=" type ] | type identifier [ "=" expression ] ;

enumeration-declaration = "enumeration" identifier [ generic-parameters ] [ where-clause ]
                    NEWLINE INDENT variant { variant } DEDENT ;
variant           = { DOCUMENTATION NEWLINE | pragma-line }
                    identifier [ "(" variant-field { "," variant-field } ")" ]
                    [ "=" expression ] NEWLINE ;
variant-field     = type [ identifier ] ;

interface-declaration = "interface" identifier generic-parameters [ where-clause ] NEWLINE
                    INDENT interface-member { interface-member } DEDENT ;
interface-member  = { DOCUMENTATION NEWLINE | pragma-line }
                    ( "type" identifier NEWLINE | "pass" NEWLINE
                    | [ "unchecked" ] function-header NEWLINE [ block ] ) ;

type-declaration  = "type" identifier [ generic-parameters ] [ where-clause ]
                    "=" type NEWLINE ;
binding-declaration = ( "constant" | "variable" ) binding-target [ "=" expression ] ;
binding-target    = [ type ] identifier | "(" identifier { "," identifier } ")" ;
foreign-declaration = "foreign" ( function-header
                    | ( "variable" | "constant" ) type identifier ) NEWLINE ;

type              = [ "read" | "edit" ] plain-type ;
plain-type        = function-type | named-type ;
named-type        = ( reserved-type-name | qualified-name ) [ "of" type-arguments ] ;
qualified-name    = identifier { "." identifier } ;
type-arguments    = type | "(" type-argument { "," type-argument } ")" ;
type-argument     = type | expression ;
function-type     = "function" [ plain-type ]
                    "(" [ function-type-parameter { "," function-type-parameter } ] ")"
                    [ "fails" type ] ;
function-type-parameter = [ "take" ] type ;

block             = INDENT statement { statement } DEDENT ;
statement         = simple-statement NEWLINE | if-statement | while-statement | for-statement
                  | repeat-statement | match-statement | unchecked-statement | defer-block
                  | [ DOCUMENTATION NEWLINE ] function-declaration | pragma-line ;
simple-statement  = binding-declaration | expression [ assignment-operator expression ]
                  | "return" [ expression ] | ( "break" | "continue" ) [ identifier ]
                  | "fail" expression | "pass"
                  | "defer" expression [ assignment-operator expression ] ;
assignment-operator = "=" | "+=" | "-=" | "*=" | "/=" | "%=" | "&=" | "|=" | "^="
                  | "<<=" | ">>=" ;
condition         = expression | ( "constant" | "variable" ) binding-target "=" expression ;
if-statement      = "if" condition NEWLINE block { "elseif" condition NEWLINE block }
                    [ "else" NEWLINE block ] ;
while-statement   = "while" condition [ "as" identifier ] NEWLINE block ;
for-statement     = "for" [ "edit" ] ( identifier | "(" identifier { "," identifier } ")" )
                    "in" expression [ "as" identifier ] NEWLINE block ;
repeat-statement  = "repeat" [ "as" identifier ] NEWLINE block "until" expression NEWLINE ;
match-statement   = "match" expression NEWLINE INDENT case-clause { case-clause }
                    [ "else" NEWLINE block ] DEDENT ;
case-clause       = "case" pattern { "or" pattern } [ "if" expression ] NEWLINE block ;
unchecked-statement = "unchecked" plain-string NEWLINE block ;
defer-block       = "defer" NEWLINE block ;

pattern           = "none" | "true" | "false"
                  | plain-string [ ( "to" | "until" ) plain-string ]
                  | number-pattern [ ( "to" | "until" ) number-pattern ]
                  | qualified-name [ "(" pattern { "," pattern } ")" ]
                  | "(" pattern "," pattern { "," pattern } ")" ;
                    (* the name _ inside parentheses is the wildcard of Section 3.6 *)
number-pattern    = [ "-" ] integer-literal ;

expression        = logical [ "else" fallback ] ;
fallback          = "return" [ expression ] | ( "break" | "continue" ) [ identifier ]
                  | "fail" expression | expression ;
logical           = negation [ "and" negation { "and" negation }
                             | "or" negation { "or" negation } ] ;
negation          = "not" negation | comparison ;
comparison        = range [ comparison-operator range | "is" ( "none" | qualified-name ) ] ;
comparison-operator = "==" | "!=" | "<" | "<=" | ">" | ">=" ;
range             = operation [ ( "to" | "until" ) operation ] ;
operation         = unary bitwise-tail | arithmetic ;
bitwise-tail      = "&" unary { "&" unary } | "|" unary { "|" unary }
                  | "^" unary { "^" unary } | ( "<<" | ">>" ) unary ;
arithmetic        = term { ( "+" | "-" ) term } ;
term              = unary { ( "*" | "/" | "%" ) unary } ;
unary             = ( "-" | "~" ) unary | prefix ;
prefix            = ( "try" | "must" ) prefix
                  | ( "move" | "read" | "edit" ) postfix | postfix ;
postfix           = primary { "(" [ argument { "," argument } ] ")" | "[" expression "]"
                            | "." ( identifier | decimal-literal ) | "of" type-arguments } ;
argument          = [ identifier "=" ] expression ;
primary           = integer-literal | float-literal | string-literal
                  | "true" | "false" | "none" | identifier | reserved-type-name
                  | "(" expression { "," expression } ")"
                  | "[" [ expression { "," expression } ] "]"
                  | "function" [ plain-type ]
                    "(" [ lambda-parameter { "," lambda-parameter } ] ")" expression ;
lambda-parameter  = identifier | parameter ;
configuration-condition = expression ;   (* restricted as in Section 6.7 *)
plain-string      = string-literal ;     (* without interpolation *)
```

## Disambiguation rules {#disambiguation}

The productions above are ambiguous in a few places when read as a context-free grammar. The following rules resolve each case; every one needs at most two tokens of lookahead after a type, so the grammar can be parsed by recursive descent without backtracking over statements.

1. **Function headers.** If the token after `function` is an identifier immediately followed by `(`, that identifier is the name and the result type is omitted. Otherwise a type is read first, and the identifier before `(` is the name.
2. **Binding targets.** In `constant` and `variable`, an identifier followed by `=` or by the end of the line is the name; otherwise a type is read first.
3. **Type arguments.** Inside a parenthesized list of type arguments, an argument that can be read as a type followed by `,` or `)` is a type; otherwise it is an expression. Names are resolved afterwards, so `array of (T, capacity)` is accepted whether `capacity` is a type or a constant. A function type used as the single, unparenthesized argument of `of` must be parenthesized.
4. **Operations.** In `operation`, the first operator after the first operand decides: `&`, `|`, `^`, `<<` or `>>` selects `bitwise-tail`, anything else selects `arithmetic`. An arithmetic operator after a bitwise operation, or a bitwise operator after an arithmetic one, is error `H0104`. The prefix operators belong to the same families: `~` is bitwise and `-` is arithmetic, except that a `-` followed directly by a numeric literal forms a negative literal. So `~a + b`, `-a & b` and `-~a` are error `H0104`, while `mask & -1`, `(~a) + b` and `(-a) & b` are accepted. Mixing `and` and `or` is `H0102`; a second comparison operator is `H0103`.
5. **`else` and `until`.** `else` as the first token of a logical line belongs to an `if` or `match` statement; anywhere else it is the fallback operator. `until` as the first token of a logical line ends a `repeat` statement; anywhere else it forms a range.
6. **Assignments.** A simple statement that starts with an expression is an assignment if an assignment operator follows the expression; the expression must then denote a place.
7. **Patterns.** A top-level name in a case is a variant; inside parentheses, a name is a variant if the expected type has a variant of that name, and otherwise a binding ([Section 3.6](#patterns){.xref}).
8. **Pragma attachment.** A pragma line immediately before a declaration, including a nested function, attaches to it; a pragma line at the start of a block that is not followed by a nested function applies to the block ([Section 3.7](#pragmas){.xref}).
9. **Trailing comments.** A trailing `comment` must have text after it, so the indented lines that follow a block header are always its block ([Section 2.3](#comments){.xref}).
10. **Member numbers.** Digits that follow the symbol `.` form an integer literal and never a floating-point literal, so `pair.0.1` is the tokens `pair`, `.`, `0`, `.`, `1` and selects element 1 of element 0 ([Section A.1](#lexical-grammar){.xref}).
11. **Members of type arguments.** In an expression such as `view of T.fromparts(p, n)`, the unparenthesized type argument after `of` is read as a qualified name, `T.fromparts`. Names are resolved afterwards: when the qualified name, or a part of it that ends before its last component, does not resolve to a type, the type argument ends at the longest part that does, and the remaining components select members of the whole type. So `view of T.fromparts(p, n)` calls the member `fromparts` of `view of T`, while `list of memory.layout (allocator)` constructs a list of the library type `memory.layout`.
12. **Function statements.** A statement whose first token is `function` is a `function-declaration`, never an expression statement that starts with an anonymous function. A line such as `function f(x) x + 1` is therefore a function header followed by stray tokens, error `H0101`, and not an anonymous function whose result type is `f`; an anonymous function used as a statement on its own would have no effect anyway.
