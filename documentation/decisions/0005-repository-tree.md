# 0005. Repository tree

Status: accepted in milestone 1. Origin: given by the project owner; the three additions below were requested by the project owner and placed by the implementation team.

## Context

Section 10.1 gives the tree of the repository and the purpose of each directory.

## Decision

The repository follows the tree of Section 10.1 exactly. Every directory of that tree exists from milestone 1; a directory without content yet holds a `README.md` that states its purpose, quoted from Section 10.1, and the milestone that fills it.

Three additions sit inside directories of the tree, each for a stated reason:

| Addition | Reason |
|---|---|
| `documentation/decisions/` | Holds these decision records, which the project owner asked for. They document how the implementation is built, so they belong with the documentation. |
| `documentation/implementation-review-log.md` | The log of the implementation review cycles, kept beside the specification's own review log. |
| `documentation/specification/errata.md` | The errata of the specification: the open findings of review cycle 21 and every resolution adopted while implementing. It sits with the sources it corrects. |

The specification's sources are unpacked into `documentation/specification/`, where Section 10.1 places "this document's sources and the built PDF": `source/`, `tools/`, `assets/`, `requirements.md`, `review-log.md`, and the PDF `huros-specification-v0.1.pdf`, which is also the default output path of `tools/build.py`.

Stage 0 is a Cargo workspace in `compiler/stage0`, whose crates mirror the phase directories of `compiler/`: `base`, `frontend`, `flow`, `backend` and `driver`. The conformance suite's generator, runner and hand-written inputs are files directly in `tests/` (decision 0008).

## Consequences

No directory is added at the top level besides `.github`, which Section 10.1 already justifies, and `.github` holds only `workflows/`. The files at the top level are `README.md`, `LICENSE` (decision 0014), which readers and tools look for there, and the two that git reads from there: `.gitignore`, and `.gitattributes`, which keeps git from converting a line ending of any file, since the suite and the compiler's tests compare bytes. A check that CI runs and that no directory of the tree is for, such as the check that no file holds the em dash character, is a step of `.github/workflows/ci.yml`.

## Goals and sections

G3; Section 10.1.
