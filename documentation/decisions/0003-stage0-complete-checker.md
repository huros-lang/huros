# 0003. Stage 0 implements the complete checker

Status: accepted in milestone 1. Origin: given by the project owner.

## Context

Compiling the stage 1 sources alone would not need every rule of Chapter 5, since correct sources pass the rules that reject nothing in them. The safety model of Chapter 5 is the riskiest part of the design: its soundness argument is a proof outline that has not been mechanised (Section 5.8).

## Decision

Stage 0 implements the complete checker: the resolver, the type checker and inference of Chapters 4 and 6, and every rule of Chapter 5 (R1 to R12, anchors and the outer root, result regions and their placement, flow facts with the widening of Section 5.10.1, effect summaries and stack bounds of Section 7.4). It is tested against the whole conformance suite long before stage 1 exists.

## Consequences

- The checker is written twice, once in stage 0 and once in stage 1. Stage 1 ports a design that the suite has already exercised.
- By the end of milestone 5, stage 0 is checked against every rejected sample of the specification, those of Section 5.12 included, and against every rejected program of the specification's review log that needs only the checker, so defects in the rules are found while the design can still change cheaply. As the scope of decision 0008 says, the rejected programs that need a package manifest follow in milestone 8 and those for another target in milestone 10, and the worked examples of Section 5.12 that run or trap follow in milestones 6 and 7.

## Goals and sections

G2, G3, G5; Chapters 4 to 6, Sections 7.3 and 7.4.
