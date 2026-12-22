# Conformance suite

The conformance suite of Section 10.1: accepted programs with their exact expected output, rejected programs with their exact expected diagnostics, trap tests with their trap codes, library tests, toolchain tests and per-target run configurations. Decision 0008 (`documentation/decisions/0008-conformance-suite.md`) defines its format, how it is generated and which milestone each case belongs to.

| Path | Contents | Written by |
|---|---|---|
| `lexical/`, `syntax/`, `types/`, `safety/`, `semantics/`, `library/`, `toolchain/` | one directory per case | `generate.py` |
| `targets/` | how cases run on each target, and the capabilities each target provides | hand |
| `curated.toml` | programs and packages the specification describes in prose only, overrides of generated cases, and a disposition for every finding of the specification's review log | hand |
| `generate.py` | the generator | hand |
| `run.py` | the runner | hand |
| `commands.py`, `packages.py` | the runner's modules: the commands it runs, and the packages, repositories and vendor folders of the toolchain cases | hand |
| `test_scripts.py` | the unit tests of the generator and the runner | hand |
| `stand_in_resolver.py` | the stand-in for `huros fetch` that those tests run, a second implementation of the dependency rules | hand |

Generate the suite, or check that the committed suite is current:

```bash
python3 tests/generate.py
```

```bash
python3 tests/generate.py --check
```

The generator imports the specification's build tools, which need PyYAML and Beautiful Soup.

Run every case up to a milestone against a compiler. Programs are compiled into the default output folder of Section 8.2, and the compiler may print only the warnings a case lists in `compiler-warnings`; toolchain cases run the procedure their `test.toml` names, with `HUROS_CACHE` set to an empty folder of their own and with a git configuration that converts line endings. A case that needs a target or a capability that the target configuration lacks is reported as skipped, with the reason:

```bash
python3 tests/run.py --compiler compiler/stage0/target/release/huros --milestone 1
```

Test the generator and the runner themselves, from the repository root:

```bash
python3 -m unittest discover -s tests -p test_scripts.py
```
