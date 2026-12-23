# 0014. The license of the repository

Status: accepted in milestone 1. Origin: the project owner asked for a license and left the choice to the implementation team.

## Context

The repository is public, but it had no license. Apart from viewing and forking it on GitHub, nobody besides its owner had permission to use, change or share what it holds. The license also matters for the programs that people build with Huros: the compiler links parts of the runtime support library into them (Section 7.11), and from milestone 7 on parts of the standard library as well. Stage 1 links LLVM as a library (Section 7.5), which is under the Apache License 2.0 with the LLVM exceptions.

## Decision

Everything in the repository, the specification included, is under the Apache License 2.0 with the LLVM exceptions. Its SPDX identifier is `Apache-2.0 WITH LLVM-exception`. The file `LICENSE` at the top level holds the complete text without a change. The placeholders for a year and a name in it belong to the appendix of the license, which shows how to write a notice.

What speaks against the usual alternatives:

| License | Reason |
|---|---|
| Apache License 2.0 alone | Its Section 4 asks that the license and its notices go with every copy, compiled ones included. Everyone who shares a program built with Huros would have to add them, because the program contains parts of the libraries. The first LLVM exception removes this for the parts that the compiler puts into a program. |
| MIT or BSD | Their notice has to go with every copy as well, and they have no express patent license. The Apache License has one from every contributor. |
| GPL or LGPL | A program that contains parts of the libraries would have to meet their conditions, unless a further exception lifts them. |

The second LLVM exception settles a possible conflict with version 2 of the GPL, so programs under that license can use the libraries.

## Consequences

- Anyone may use, change and share Huros, in closed and commercial software too. Copies of Huros itself keep the license and its notices, and changed files say that they were changed. A program built with Huros needs neither.
- A contribution is under the same license, unless its author states otherwise (Section 5 of the license).
- No file of the repository carried the notice of another project when this was decided. A file that comes from one keeps that project's license and notice, and is added only when that license allows it.
- The toolchain that milestone 10 packages contains LLVM, so the text of LLVM's license goes with it.

## Goals and sections

Sections 7.5, 7.11 and 10.1. No goal of Section 1.4 is about the license.
