# 0013. Where the reference grammar validator and stage 0 differ

Status: accepted in milestone 1. Origin: implementation team, after implementation review cycle 2 of milestone 1.

## Context

`documentation/specification/tools/hurosparse.py` is the reference grammar validator that the PDF build runs on every sample. The conformance suite's generator also runs it on every program it writes (decision 0008), and milestone 2 compares stage 0's lexer with it on generated inputs. The validator is a tool of the specification, not the specification: where it differs from the PDF or the errata, stage 0 follows the PDF and the errata, and the comparison must know each difference in advance, so that a known difference is never taken for a fault of either side.

## Decision

1. Stage 0 follows the PDF and the errata wherever the validator differs from them, and the differential tests of milestone 2 expect each difference listed below. A difference found later is added here, with its input, before the tests accept it.
2. Lexical diagnostics are reported where erratum E29 states, which the PDF leaves open; the validator reports several of them elsewhere, as item 4 lists.
3. The validator differs on these inputs, each checked on the commit that adds its row by running stage 0's `huros check` and the validator's `parse_source` on the input; the rows from `comment` with a tab-indented body onwards were found by the differential fuzzing of implementation review cycle 5, those of the member numbers with an underscore by implementation review cycle 6, and the rows from `"{as}"` onwards while planning milestone 2:

| Input | PDF and errata | Stage 0 | Validator |
|---|---|---|---|
| a tab after the first token of a line, as in `function main()` followed by a tab | H0011: rule 1 of Section 2.2 makes a tab H0002 only before the first token, and Section 2.1 makes any other character outside comments, documentation and string literals H0011 | H0011 at the tab | H0002 at the tab |
| an empty documentation block, `documentation` alone on its line before a declaration | H0004: a documentation block has the extent rule of a multi-line comment (Section 2.4), and H0004 covers a documentation block with an empty body (Section 8.13) | H0004 at the word | H0020 at the word |
| a multi-line comment on the line after a continuation operator, outside brackets | accepted: rule 6 of Section 2.3 forbids a multi-line comment only inside brackets, and comments are removed before indentation is computed | accepted by the lexer | H0004 at the word |
| a character from U+0080 to U+009F in a string literal | H0016 (erratum E18) | H0016 at the character | accepted |
| a member number whose first digit is 0 and is followed by another digit, such as `pair.01` | H0010: the digits after `.` form an integer literal (rule 10 of Appendix A.3), which is a decimal literal (Appendix A.2), and a decimal literal other than 0 does not start with 0 (Section 2.9.1) | H0010 at the literal | accepted |
| a member number directly followed by a letter, such as `pair.1e5`, `pair.1x` or `pair.0x1` | H0010: a literal followed directly by a letter is malformed (Section 2.9.1) | H0010 at the literal | H0101 at the letter |
| a member number with an underscore that does not separate two digits, such as `pair.1_` or `pair.1__0`, or with one after a first digit 0, such as `pair.0_1` | H0010: an underscore only separates two digits, a literal followed directly by one is malformed, and a decimal literal other than 0 does not start with 0 (Section 2.9.1) | H0010 at the literal | H0101 at the underscore |
| a member number whose underscores separate digits, such as `pair.1_0` | accepted by the grammar: a decimal literal may hold such underscores (Appendix A.1), so this names member 10 | the lexer accepts it; the parser refuses member access with exit status 4 until milestone 3 | H0101 at the underscore |
| documentation that no declaration at its indentation follows: at the end of a file, before a statement, or after the last field of a structure | H0020 (Section 2.4) | refused with exit status 4 until milestone 4 implements documentation (decision 0010) | H0101 at the end of the file, at the statement, or at the end of the block |
| a physical line that holds only a continuing operator, such as `+`, inside a logical line that an operator continues, then a line at the indentation of the first, or the end of the file | the logical line ends at that operator: Section 2.2.1 continues it only when the physical line has a token before its last one, so the next line starts a logical line of its own | the lexer ends the logical line there; the parser refuses the operator with exit status 4 until milestone 3, which reports H0101 | continues the logical line and reports H0022 at the next line, or H0023 at the start of the logical line when the file ends there |
| `comment` alone on its line, then a body line indented with a tab | H0004 at the word: indentation consists of spaces only (Section 2.2, rule 1), so the line is not indented more than `comment`, which leaves the body empty (Section 2.3, rule 4); the tab is then H0002 on the next line | H0004 at the word | accepted |
| `documentation` alone on its line, then a body line indented with a tab | H0004 at the word, by the extent rule of a multi-line comment (Section 2.4) | H0004 at the word | accepted |
| a line that starts with a tab, after the first line of the body of a multi-line comment or documentation block, whether or not the line holds more than the tab | H0002 at the tab: only a line of spaces is blank and indentation consists of spaces only (Section 2.2), so the line ends the body, and a tab before the first token of a line is H0002 | H0002 at the tab | accepted |
| `0_1` | H0010: a decimal literal other than 0 does not start with 0, and the underscore only separates two digits (Section 2.9.1) | H0010 at the literal | accepted |
| `1é` | H0011 at `é`: a letter is an ASCII letter (Section 2.5), so the literal is not followed by a letter, and `é` may not appear outside comments, documentation and string literals (Section 2.1) | H0011 at `é` | H0010 at `1` |
| `é` outside a string literal | H0011 (Section 2.1) | H0011 at `é` | ends with `AttributeError` |
| a hole whose first token is `as`, such as `"{as hex}"` or `"{as as}"` | H0101 at `as`: the hole is not empty, so it is not H0018 (Section 2.9.5), but the grammar requires an expression before `as` (Appendix A.1) | the lexer accepts the hole; the parser refuses string interpolation with exit status 4 until milestone 3, which reports H0101 | ends with `IndexError` |
| a hole that holds only `as`, `"{as}"` | H0101 at `as`, for the same reason | as for the row above | H0019 at `as` |
| an indented first logical line, such as `function main()` after four spaces or two | H0005: no block encloses it (Section 2.2, rule 2, and erratum E36) | H0005 at the first token | H0101 at column 1 for four spaces, H0003 at the first token for any other amount |
| a closing bracket whose innermost open bracket is of the other kind, such as `[1, 2)` | H0021 (erratum E37) | H0021 at the closing bracket | H0101 at that bracket, or H0021 at a later one that then closes nothing, as in `(1]` followed by a line that holds `)` |
| a closing bracket in a hole that no bracket of the hole opens, such as `"{a)}"` | H0021: the brackets of a hole are matched within it (erratum E37) | H0021 at the bracket | H0011 at the closing brace |
| a hole that ends inside an open bracket, such as `"{(a}"` | H0101: the brace ends the hole (erratum E37) | H0101 at the brace | H0011 at the brace |
| an `as` inside brackets in a hole, such as `"{f(x as hex)}"` | H0101 at `as`: no expression holds it (Appendix A.2), and a format specification follows the whole expression (Appendix A.1) | the lexer keeps it as a word of the expression; the parser refuses string interpolation with exit status 4 until milestone 3, which reports H0101 | H0101 at column 0 of the line: it begins the format specification at that `as` |
| a bracket in a format specification that nothing there closes or opens, such as `"{a as hex)}"` | H0019 at the bracket (erratum E29) | the lexer accepts the hole until milestone 2, which reports H0019; the parser refuses string interpolation with exit status 4 | H0011 at the closing brace |
| `comment` or `documentation` alone on its line, then a body of spaces and other white space, such as a tab after four spaces or, for documentation, U+2028 | the body is not empty: only a line of spaces is blank (Section 2.2), and the body needs one line that is not (Section 2.3, rule 4) | accepted by the lexer | H0004 at `comment`, H0020 at `documentation` |
| a digit outside ASCII, such as `²` or `٣`, outside a string literal | H0011 (Section 2.1) | H0011 at the character | H0010 at the character, or ends with `AttributeError` when it follows `.` |

4. The validator reports these codes at other positions than erratum E29: H0001 at column 1 of line 1, wherever the carriage return stands; H0004 for a trailing comment without text, and H0020 for documentation after other tokens, at the first token of their line rather than at the word; H0014 at the end of the line rather than at the opening quotation mark; and H0019 for an empty format specification at the word `as` rather than where the specification would begin.

## Consequences

- The validator stays unchanged. The specification's sources change only through the specification review cycles, apart from edits that leave every result of the specification's tools the same. Two such edits were made. One wrote the dash characters of `tools/lint.py` as escapes (implementation review cycle 2, finding 19), which left each of its tables equal to the one before, as a comparison of the two versions of the module shows. The other removed a parameter of the validator that no statement read and turned a comment of `tools/highlight.py` into a docstring (implementation review cycle 7, finding 14); both versions of the validator give the same result for every source file of the conformance suite.
- The generator lets the validator reject a program of the suite only with the program's own lexical or syntax code, or with the other code that the program's entry names as `validator-code` for an input of this list (decision 0008). The differential tests of milestone 2 compare stage 0 with the validator outside the suite, with this record's list.

## Goals and sections

G3; Sections 2.1 to 2.9, 8.13 and Appendices A.1 and A.3; errata E18, E29, E36 and E37.
