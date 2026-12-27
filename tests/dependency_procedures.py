"""
The procedures of the toolchain cases about dependencies (decision 0008): how huros fetches,
locks, vendors and verifies them (Sections 8.11 and 8.12), and their audit (Section 8.5).
"""

from __future__ import annotations

import hashlib
import shutil
import tomllib
from pathlib import Path

from commands import COMPILE_TIMEOUT_SECONDS, DEPENDENCY_FAILURE_STATUS, CaseFailure, decode, execute, expect_status
from expectations import expect_first_error, read_text, text_diff
from git_commands import git
from packages import (
    MANIFEST, VENDOR_DIRECTORY, SpecialFiles, build_repositories, check_vendor_folder, content_hash, package_files, substitute,
)
from unchecked_reports import PACKAGE_CONTENT, check_unchecked_lines, unchecked_report

LOCKFILE = "huros.lock"


def recorded_hashes(lockfile: Path, name: str) -> list[str]:
    """The content hashes that a lockfile records for the package of this name."""
    try:
        packages = tomllib.loads(read_text(lockfile))["package"]
        return [package["content"] for package in packages if package["name"] == name]
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise CaseFailure(f"huros fetch wrote no lockfile that can be read: {error}") from error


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
    recorded = recorded_hashes(consumer / LOCKFILE, name)
    if recorded != [case["content-hash"]]:
        raise CaseFailure(f"the lockfile records the content hashes {recorded} for {name}, expected {case['content-hash']}")


def check_lockfile(written: Path, expected: str) -> None:
    """The lockfile that huros fetch wrote is the expected text byte for byte."""
    try:
        actual = read_text(written)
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
    huros fetch, with the case's fetch-options, resolves the package's dependencies (Sections
    8.11 and 8.12), whether or not the package has a lockfile already. It exits with the
    case's fetch-status; then its first error has the case's code, or, for a case without
    a code, the lockfile it writes is expected.lock byte for byte. A case with vendored, which
    names each vendor folder and the package whose files it holds, runs huros fetch --vendor,
    and the vendor folder is checked too; any other case leaves none. In a case with
    unchecked-lines, they are the unchecked report of the package.
    """
    work = package.parent
    special = SpecialFiles(
        links={work / name for name in case.get("symbolic-links", [])},
        undecodable={work / name for name in case.get("undecodable-paths", [])},
        executables={work / name for name in case.get("executable-files", [])},
    )
    commits, contents = build_repositories(work, special)
    for file in (*package.rglob(MANIFEST), *package.glob(LOCKFILE)):
        file.write_text(substitute(read_text(file), work, commits, contents), encoding="utf-8", newline="\n")
    vendored = {substitute(folder, work, commits, contents): contents[name] for folder, name in case.get("vendored", {}).items()}
    options = [*case.get("fetch-options", []), *(["--vendor"] if vendored else [])]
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
    elif (package / VENDOR_DIRECTORY).exists():
        raise CaseFailure("huros fetch wrote a vendor folder without --vendor, and every build would use it")


def procedure_audit(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """
    huros check --report unchecked lists the items of the dependency in the folder dependency
    as the case's unchecked-lines give them (Sections 5.11 and 8.5). The audit value of those
    lines, appended to the last table of the package's manifest, [dependencies.NAME], lets
    huros compile build the package; once the files of change replace the dependency's, the
    build stops with H0807 and the case's audit-status.
    """
    dependency = package.parent / "dependency"
    lines = [line for line in unchecked_report(compiler, package, environment) if line.partition("\t")[0] == case["dependency"]]
    content = content_hash(package_files(dependency))
    check_unchecked_lines(lines, [line.replace(PACKAGE_CONTENT, content) for line in case["unchecked-lines"]])
    audit = "sha256:" + hashlib.sha256("".join(f"{line}\n" for line in lines).encode("utf-8")).hexdigest()
    with (package / MANIFEST).open("a", encoding="utf-8", newline="\n") as manifest:
        manifest.write(f'audit = "{audit}"\n')
    built = execute([compiler, "compile", "--color", "never"], package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_status(built, "huros compile with the audit value of the report", 0)
    shutil.copytree(package.parent / "change", dependency, dirs_exist_ok=True)
    changed = execute([compiler, "compile", "--color", "never"], package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_status(changed, "huros compile after the dependency changed", case["audit-status"])
    expect_first_error(decode(changed.stderr, "compiler standard error"), "H0807", None)
