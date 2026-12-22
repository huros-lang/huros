"""
The procedures of the toolchain cases (decision 0008). Each runs the compiler in the case's
package, with HUROS_CACHE set to an empty folder of the case's own and with a git
configuration that converts line endings.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import tomllib
from pathlib import Path

from commands import COMPILE_TIMEOUT_SECONDS, DEPENDENCY_FAILURE_STATUS, RUN_TIMEOUT_SECONDS, CaseFailure, decode, execute, expect_status
from expectations import compare_stdout, expect_accepted, expect_first_error, read_text, text_diff
from packages import (
    DEPENDENCY_CONTENT, MANIFEST, UNSPECIFIED_FIELD, VENDOR_DIRECTORY, UnhashablePaths, build_repositories, check_vendor_folder, content_hash,
    git, package_files, substitute,
)

LOCKFILE = "huros.lock"
# The fields of a line of the unchecked report, which tabs separate (Section 8.5).
UNCHECKED_REPORT_FIELDS = ("package", "version", "file", "line", "kind", "content hash", "reason")
GENERATOR_PROCEDURES = {
    "lockfile-canonical": "the generator checks the canonical order of the lockfile; the lockfile writer's tests compare their output with it",
}
"""
Procedures that the generator performs on the case's data when it writes the case, so the
runner reports the case as skipped with this reason (decision 0008).
"""
LINE_ENDING_CONVERSION = ("core.autocrlf", "true")
"""
The setting that the compiler's own git commands see in every toolchain case: it converts
line endings in a checkout, which changes neither a content hash nor a vendored file, since
both are made of the bytes that git stores (Section 8.11).
"""


def procedure_report_checks(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """huros check --report checks accepts the package and writes the expected report."""
    result = execute([compiler, "check", "--report", "checks", "--color", "never"], package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_accepted(result, "huros check --report checks", case)
    compare_stdout(case, directory, decode(result.stdout, "standard output"))


def procedure_manifest_reads(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """
    huros check --offline reads every field of the manifest and, with an empty cache, stops at
    the first dependency it cannot fetch: exit status 3 and H1006 in huros.toml.
    """
    result = execute([compiler, "check", "--offline", "--color", "never"], package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_status(result, "huros check --offline", DEPENDENCY_FAILURE_STATUS)
    expect_first_error(decode(result.stderr, "compiler standard error"), "H1006", "huros.toml")


def procedure_content_hash(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """
    The package, committed to a local git repository, is fetched as a dependency of another
    package, and the lockfile records the content hash that the case gives (Section 8.11).
    """
    git(["init", "--quiet"], package)
    git(["add", "--all"], package)
    git(["commit", "--quiet", "--message", "The package of the content-hash vector"], package)
    commit = git(["rev-parse", "HEAD"], package)
    with (package / MANIFEST).open("rb") as stream:
        name = tomllib.load(stream)["package"]["name"]
    consumer = package.parent / "consumer"
    (consumer / "source").mkdir(parents=True)
    (consumer / MANIFEST).write_text(
        f'[package]\nname = "consumer"\nversion = "1.0.0"\n\n[dependencies]\n'
        f'{name} = {{ git = "{package.resolve().as_uri()}", commit = "{commit}" }}\n',
        encoding="utf-8",
    )
    (consumer / "source" / "main.huros").write_text("function main()\n    pass\n", encoding="utf-8")
    result = execute([compiler, "fetch", "--color", "never"], consumer, COMPILE_TIMEOUT_SECONDS, environment)
    expect_status(result, "huros fetch", 0)
    try:
        with (consumer / LOCKFILE).open("rb") as stream:
            entries = tomllib.load(stream).get("package", [])
    except (OSError, tomllib.TOMLDecodeError) as error:
        raise CaseFailure(f"huros fetch wrote no lockfile that can be read: {error}") from error
    recorded = [entry.get("content") for entry in entries if entry.get("name") == name]
    if recorded != [case["content-hash"]]:
        raise CaseFailure(f"the lockfile records the content hashes {recorded} for {name}, expected {case['content-hash']}")


def check_lockfile(written: Path, expected: str) -> None:
    """The lockfile that huros fetch wrote is the expected text byte for byte."""
    try:
        actual = written.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise CaseFailure(f"huros fetch wrote no lockfile that can be read: {error}") from error
    if actual != expected:
        raise CaseFailure("the lockfile is not expected.lock", text_diff(expected, actual, LOCKFILE))


def check_vendored_build(compiler: str, package: Path, folder: str, environment: dict[str, str]) -> None:
    """
    huros compile builds the package from the vendor folder when neither the repositories nor
    a cached copy exist, and stops with H1005 once a file of a vendored package has changed
    (Section 8.11), with the exit status of a dependency that could not be verified.
    """
    shutil.rmtree(package.parent / "git")
    cache = Path(environment["HUROS_CACHE"])
    shutil.rmtree(cache)
    cache.mkdir()
    built = execute([compiler, "compile", "--color", "never"], package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_status(built, "huros compile from the vendor folder", 0)
    with (package / VENDOR_DIRECTORY / folder / MANIFEST).open("ab") as manifest:
        manifest.write(b"\n")
    changed = execute([compiler, "compile", "--color", "never"], package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_status(changed, "huros compile after a vendored file changed", DEPENDENCY_FAILURE_STATUS)
    expect_first_error(decode(changed.stderr, "compiler standard error"), "H1005", None)


def procedure_fetch(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """
    The releases of the case's repositories are committed to local git repositories, and
    huros fetch resolves the package's dependencies (Sections 8.11 and 8.12). It exits with
    the case's fetch-status; then its first error has the case's code, or, for a case without
    a code, the lockfile it writes is expected.lock byte for byte. A case with vendored, which
    names each vendor folder and the package whose files it holds, runs huros fetch --vendor,
    and the vendor folder is checked too. In a case with unchecked-lines, they are the
    unchecked report of the package.
    """
    work = package.parent
    unhashable = UnhashablePaths(
        links={work / name for name in case.get("symbolic-links", [])},
        undecodable={work / name for name in case.get("undecodable-paths", [])},
    )
    commits, contents = build_repositories(work, unhashable)
    for manifest in package.rglob(MANIFEST):
        manifest.write_text(substitute(read_text(manifest), work, commits, contents), encoding="utf-8", newline="\n")
    vendored = {substitute(folder, work, commits, contents): contents[name] for folder, name in case.get("vendored", {}).items()}
    options = ["--vendor"] if vendored else []
    result = execute([compiler, "fetch", *options, "--color", "never"], package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_status(result, "huros fetch", case["fetch-status"])
    if "code" in case:
        expect_first_error(decode(result.stderr, "compiler standard error"), case["code"], None)
        return
    check_lockfile(package / LOCKFILE, substitute(read_text(directory / "expected.lock"), work, commits, contents))
    if "unchecked-lines" in case:
        expected = [substitute(line, work, commits, contents) for line in case["unchecked-lines"]]
        check_unchecked_lines(unchecked_report(compiler, package, environment), expected)
    if vendored:
        check_vendor_folder(package / VENDOR_DIRECTORY, vendored)
        check_vendored_build(compiler, package, min(vendored), environment)


def unchecked_report(compiler: str, package: Path, environment: dict[str, str]) -> list[str]:
    """The lines that huros check --report unchecked writes for a package."""
    result = execute([compiler, "check", "--report", "unchecked", "--color", "never"], package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_status(result, "huros check --report unchecked", 0)
    return decode(result.stdout, "standard output").removesuffix("\n").split("\n")


def check_unchecked_lines(lines: list[str], expected: list[str]) -> None:
    """The lines of an unchecked report have the fields of the expected lines, in order, and any text for UNSPECIFIED_FIELD."""
    if len(lines) != len(expected):
        raise CaseFailure(f"the unchecked report has {len(lines)} lines, expected {len(expected)}", "\n".join(lines))
    for line, expected_line in zip(lines, expected):
        fields = line.split("\t")
        if len(fields) != len(UNCHECKED_REPORT_FIELDS):
            raise CaseFailure(f"a line of the unchecked report has {len(fields)} fields, Section 8.5 gives {len(UNCHECKED_REPORT_FIELDS)}", line)
        wrong = [
            name for name, field, expected_field in zip(UNCHECKED_REPORT_FIELDS, fields, expected_line.split("\t"))
            if expected_field not in (field, UNSPECIFIED_FIELD)
        ]
        if wrong:
            raise CaseFailure(f"a line of the unchecked report has another {' and '.join(wrong)}", f"expected {expected_line!r}\nactual   {line!r}")


def procedure_audit(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """
    huros check --report unchecked lists the items of the dependency in the folder dependency
    as the case's unchecked-lines give them (Sections 5.11 and 8.5). The audit value of those
    lines, appended to the last table of the package's manifest, [dependencies.NAME], lets
    huros compile build the package; once the files of change replace the dependency's, the
    build stops with H0807 and the case's audit-status.
    """
    dependency = package.parent / "dependency"
    lines = [line for line in unchecked_report(compiler, package, environment) if line.split("\t", 1)[0] == case["dependency"]]
    content = content_hash(package_files(dependency))
    check_unchecked_lines(lines, [line.replace(DEPENDENCY_CONTENT, content, 1) for line in case["unchecked-lines"]])
    audit = "sha256:" + hashlib.sha256("".join(f"{line}\n" for line in lines).encode("utf-8")).hexdigest()
    with (package / MANIFEST).open("a", encoding="utf-8", newline="\n") as manifest:
        manifest.write(f'audit = "{audit}"\n')
    built = execute([compiler, "compile", "--color", "never"], package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_status(built, "huros compile with the audit value of the report", 0)
    shutil.copytree(package.parent / "change", dependency, dirs_exist_ok=True)
    changed = execute([compiler, "compile", "--color", "never"], package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_status(changed, "huros compile after the dependency changed", case["audit-status"])
    expect_first_error(decode(changed.stderr, "compiler standard error"), "H0807", None)


def procedure_test_passes(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """huros test compiles and runs the package's tests and documentation examples, and all pass."""
    result = execute([compiler, "test", "--color", "never"], package, COMPILE_TIMEOUT_SECONDS + RUN_TIMEOUT_SECONDS, environment)
    expect_status(result, "huros test", 0)


def procedure_package_run(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """huros run, with the profile that the case names, runs the package and prints the expected output."""
    profile = ["--profile", case["profile"]] if "profile" in case else []
    result = execute([compiler, "run", *profile, "--color", "never"], package, COMPILE_TIMEOUT_SECONDS + RUN_TIMEOUT_SECONDS, environment)
    expect_status(result, "huros run", 0)
    compare_stdout(case, directory, decode(result.stdout, "standard output"))


PROCEDURES = {
    "report-checks": procedure_report_checks,
    "manifest-reads": procedure_manifest_reads,
    "content-hash": procedure_content_hash,
    "test-passes": procedure_test_passes,
    "package-run": procedure_package_run,
    "fetch": procedure_fetch,
    "audit": procedure_audit,
}


def converting_line_endings(environment: dict[str, str]) -> dict[str, str]:
    """An environment whose git commands also have LINE_ENDING_CONVERSION, after the settings that GIT_CONFIG_COUNT already gives."""
    index = int(environment.get("GIT_CONFIG_COUNT", "0"))
    key, value = LINE_ENDING_CONVERSION
    return {**environment, "GIT_CONFIG_COUNT": str(index + 1), f"GIT_CONFIG_KEY_{index}": key, f"GIT_CONFIG_VALUE_{index}": value}


def run_toolchain(compiler: str, case: dict, directory: Path, work: Path) -> None:
    procedure = PROCEDURES.get(case.get("procedure", ""))
    if procedure is None:
        raise CaseFailure(f"the runner has no procedure {case.get('procedure')!r}")
    cache = work / "cache"
    cache.mkdir()
    environment = converting_line_endings({**os.environ, "HUROS_CACHE": str(cache)})
    procedure(compiler, case, directory, work / case["source"], environment)
