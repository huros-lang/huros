# 0013. Where the reference grammar validator and stage 0 differ

Status: accepted in milestone 1. Origin: implementation team, after implementation review cycle 2 of milestone 1.

## Context

`documentation/specification/tools/hurosparse.py` is the reference grammar validator that the PDF build runs on every sample. The conformance suite's generator also runs it on every program it writes (decision 0008), and milestone 2 compares stage 0's lexer with it on generated inputs. The validator is a tool of the specification, not the specification: where it differs from the PDF or the errata, stage 0 follows the PDF and the errata, and the comparison must know each difference in advance, so that a known difference is never taken for a fault of either side.

## Decision

1. Stage 0 follows the PDF and the errata wherever the validator differs from them, and the differential tests of milestone 2 expect each difference listed below. A difference found later is added here, with its input, before the tests accept it.
2. Lexical diagnostics are reported where erratum E29 states, which the PDF leaves open; the validator reports several of them elsewhere, as item 4 lists.
3. The validator differs on these inputs, each checked on the commit that adds this record by running stage 0's `huros check` and the validator's `parse_source` on the input:

| Input | PDF and errata | Stage 0 | Validator |
|---|---|---|---|
| a tab after the first token of a line, as in `function main()` followed by a tab | H0011: rule 1 of Section 2.2 makes a tab H0002 only before the first token, and Section 2.1 makes any other character outside comments, documentation and string literals H0011 | H0011 at the tab | H0002 at the tab |
| an empty documentation block, `documentation` alone on its line before a declaration | H0004: a documentation block has the extent rule of a multi-line comment (Section 2.4), and H0004 covers a documentation block with an empty body (Section 8.13) | H0004 at the word | H0020 at the word |
| a multi-line comment on the line after a continuation operator, outside brackets | accepted: rule 6 of Section 2.3 forbids a multi-line comment only inside brackets, and comments are removed before indentation is computed | accepted by the lexer | H0004 at the word |
| a character from U+0080 to U+009F in a string literal | H0016 (erratum E18) | H0016 at the character | accepted |
| `pair.01` | H0010: the digits after `.` form an integer literal (rule 10 of Appendix A.3), and a decimal literal other than 0 does not start with 0 (Section 2.9.1) | H0010 at the literal | accepted |
| `pair.1e5` | H0010: the integer literal 1 is followed directly by a letter (Section 2.9.1) | H0010 at the literal | H0101 at `e5` |
| documentation at the end of a file, followed by no declaration | H0020 (Section 2.4) | refused with exit status 4 until milestone 4 implements documentation (decision 0010) | H0101 at the end of the file |
| a physical line that holds only a continuing operator, such as `+`, inside a logical line that an operator continues, then a line at the indentation of the first | the logical line ends at that operator: Section 2.2.1 continues it only when the physical line has a token before its last one, so the next line starts a logical line of its own | the lexer ends the logical line there; the parser refuses the operator with exit status 4 until milestone 3, which reports H0101 | continues the logical line and reports H0022 at the next line |

4. The validator reports these codes at other positions than erratum E29: H0001 at column 1 of line 1, wherever the carriage return stands; H0004 for a trailing comment without text, and H0020 for documentation after other tokens, at column 1 of their line; H0014 at the end of the line rather than at the opening quotation mark; and H0019 for an empty format specification at the word `as` rather than where the specification would begin.

## Consequences

- The validator stays unchanged. The specification's sources change only through the specification review cycles, apart from edits that leave every result of the specification's tools the same; the only such edit wrote the dash characters of `tools/lint.py` as escapes (implementation review cycle 2, finding 19), which left each of its tables equal to the one before, as a comparison of the two versions of the module shows.
- The generator lets the validator reject a curated program only with the program's own lexical or syntax code, so a program on which the two give different codes, such as a tab after the first token, is not a curated case; the differential tests of milestone 2 compare stage 0 with the validator outside the suite, with this record's list.

## Goals and sections

G3; Sections 2.1 to 2.9, 8.13 and Appendix A.3; errata E18 and E29.
