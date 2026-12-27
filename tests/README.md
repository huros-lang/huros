# Conformance suite

The conformance suite of Section 10.1: accepted programs with their exact expected output, rejected programs with their exact expected diagnostics, trap tests with their trap codes, library tests, toolchain tests and per-target run configurations. Decision 0008 (`documentation/decisions/0008-conformance-suite.md`) defines its format, how it is generated and which milestone each case belongs to.

| Path | Contents | Written by |
|---|---|---|
| `lexical/`, `syntax/`, `types/`, `safety/`, `semantics/`, `library/`, `toolchain/` | one directory per case | `generate.py` |
| `targets/` | how cases run on each target, and the capabilities each target provides | hand |
| `curated.toml` | programs and packages the specification describes in prose only, overrides of generated cases, and a disposition for every finding of the specification's review log | hand |
| `rules.toml` | the rules of the specification and its errata that name a code, and those without one that a case shows, each with these cases, and the programs of the rules that no other case shows | hand |
| `generate.py` | the generator, with its modules `cases.py`, `specification.py`, `sample_cases.py`, `library_cases.py`, `capabilities.py`, `declaration_warnings.py`, `result_regions.py`, `toolchain_cases.py`, `command_cases.py`, `dependency_cases.py`, `review_log.py`, `program_cases.py`, `counterexamples.py` and `rules.py` | hand |
| `run.py` | the runner, with its modules `commands.py`, `git_commands.py`, `expectations.py`, `procedures.py`, `dependency_procedures.py`, `object_files.py`, `packages.py` and `unchecked_reports.py` | hand |
| `test_generator.py`, `test_cases.py`, `test_review_log.py`, `test_program_cases.py`, `test_counterexamples.py`, `test_rules.py`, `test_toolchain_cases.py` | the unit tests of the generator | hand |
| `test_runner.py`, `test_expectations.py`, `test_packages.py`, `test_procedures.py`, `test_command_procedures.py` | the unit tests of the runner, its expectations, its packages and its toolchain procedures | hand |
| `test_records.py` | the unit tests that compare this file and decision 0008 with the scripts and the cases | hand |
| `stand_in_compiler.py`, `stand_in_resolver.py` | what those tests run in place of a compiler; the resolver is a second implementation of the dependency rules | hand |

Generate the suite, or check that the committed suite is current:

```bash
python3 tests/generate.py
```

```bash
python3 tests/generate.py --check
```

The generator imports the specification's build tools, which need PyYAML and Beautiful Soup.

Run every case up to a milestone against a compiler. Programs are compiled into the default output folder of Section 8.2, and the compiler may print only the warnings a case lists in `compiler-warnings`; toolchain cases run the procedure their `test.toml` names, with `HUROS_CACHE` set to an empty folder of their own and with a git configuration that converts line endings and holds nothing of the machine's. A case that needs a target or a capability that the target configuration lacks is reported as skipped, with the reason:

```bash
python3 tests/run.py --compiler compiler/stage0/target/release/huros --milestone 1
```

Test the generator and the runner themselves, from the repository root. These tests need git and a C compiler with the name `cc`:

```bash
python3 -m unittest discover -s tests -p "test_*.py"
```
