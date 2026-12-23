# 0010. Stage 0 refuses constructs it does not implement yet

Status: accepted in milestone 1. Origin: implementation team.

## Context

Stage 0 is built milestone by milestone. Between milestones it meets programs that use constructs it does not implement yet. Accepting such a construct silently, or rejecting it with a code of the specification, would be a false claim about the program. Until milestone 3 completes the parser, stage 0 also cannot tell a syntax error from the syntax of a construct that it does not know.

## Decision

When stage 0 meets a construct that the current milestone does not implement, or, until milestone 3, syntax that its parser does not know, whether or not the grammar has it, it stops with exit status 4, which Section 8.8 assigns to internal compiler errors, and prints:

```text
internal error in huros 0.1.0 stage 0, phase NAME: CONSTRUCT is not implemented yet
  in FILE at line L, column C
```

The second line is absent for a command, an option or a target, which stands in no source file. Stage 0 never reports a diagnostic code of the specification for such a construct or such syntax, and never generates code for it.

## Consequences

- The conformance runner selects only the tests in scope for the current milestone (decision 0008), so these refusals never count as passes or failures of tests in scope.
- Until milestone 3, a program whose syntax errors only the parser finds ends with exit status 4 and without a code, as a valid program beyond the milestone does.
- The refusals shrink with each milestone, and none remains once stage 0 accepts the complete language.

## Goals and sections

G2, G3; Sections 1.2 and 8.8.
