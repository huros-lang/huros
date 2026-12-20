#!/usr/bin/env python3
"""
Runs the conformance suite against a Huros compiler.

Usage:
    python3 tests/run.py --compiler PATH [--milestone N] [--target IDENTIFIER]
                         [--filter TEXT] [--jobs N] [--log FILE] [--keep DIRECTORY]

A case is in scope when its milestone is at most --milestone. A case in scope is
skipped, and reported with the reason, when it needs a target or a capability that the
target configuration in tests/targets does not provide, or when its procedure is one that
the generator checks instead of the runner. Every other case in scope must pass; the exit
status is 1 when any fails (decision 0008).

Programs are compiled into the default output folder of Section 8.2, compiled in the
source root, and the compiler's standard error must hold exactly the warnings that the
case lists in compiler-warnings. Toolchain cases run the procedure that their test.toml
names, with HUROS_CACHE set to an empty folder of the case's own.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import difflib
import hashlib
import os
import re
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path

TESTS = Path(__file__).resolve().parent
CATEGORIES = ("lexical", "syntax", "types", "safety", "semantics", "library", "toolchain")
COMPILE_TIMEOUT_SECONDS = 300
RUN_TIMEOUT_SECONDS = 60
EXPECTED_FILES = ("test.toml", "expected.stdout", "expected.stderr", "expected.diagnostic", "expected.lock")
OUTPUT_FOLDER = "compiled"
DEFAULT_PROFILE = "debug"
DIAGNOSTIC_HEADER = re.compile(r"^(?:error|warning) [HW][0-9]{4} in .+ at line [0-9]+, column [0-9]+$")
DIAGNOSTIC_DETAIL_INDENT = " "
DEPENDENCY_FAILURE_STATUS = 3
MANIFEST = "huros.toml"
LOCKFILE = "huros.lock"
# The directories directly in a package's directory that its content hash leaves out (Section 8.11).
UNHASHED_DIRECTORIES = ("compiled", "vendor")
PLACEHOLDER = re.compile(r"\{(repository|commit|content):([a-z][a-z0-9]*)(?:@([0-9]+\.[0-9]+\.[0-9]+)(?:/([^{}\s]+))?)?\}")
"""
The placeholders of fetch cases (decision 0008): {repository:NAME}, the file address of the
case's git repository NAME; {commit:NAME@RELEASE}, the commit of a release of it; and
{content:NAME@RELEASE} or {content:NAME@RELEASE/DIRECTORY}, the content hash of the package at
the root of that release or in that directory.
"""
# A line of the unchecked report: package, version, file, line, kind of item, content hash and reason (Section 8.5).
UNCHECKED_REPORT_FIELDS = 7
GENERATOR_PROCEDURES = {
    "lockfile-canonical": "the generator checks the canonical order of the lockfile; the lockfile writer's tests compare their output with it",
}
"""
Procedures that the generator performs on the case's data when it writes the case, so the
runner reports the case as skipped with this reason (decision 0008).
"""
GIT_SETTINGS = [
    "-c", "user.name=Huros conformance suite",
    "-c", "user.email=suite@huros.invalid",
    "-c", "commit.gpgsign=false",
    "-c", "tag.gpgsign=false",
    "-c", "core.autocrlf=false",
    "-c", "init.defaultBranch=main",
]
"""
The settings of the git commands of the content-hash and fetch procedures, which make their
commits and tags whatever the user's git configuration says: the content hash covers the
files alone (Section 8.11), so neither the identity nor the time changes the result.
"""


@dataclass
class Outcome:
    case: str
    status: str  # "pass", "fail" or "skip"
    reason: str = ""
    details: str = ""


class CaseFailure(Exception):
    """A case did not behave as its expectations state."""

    def __init__(self, reason: str, details: str = ""):
        super().__init__(reason)
        self.reason = reason
        self.details = details


def load_target(identifier: str) -> dict:
    path = TESTS / "targets" / f"{identifier}.toml"
    if not path.is_file():
        raise SystemExit(f"no target configuration {path}")
    with path.open("rb") as stream:
        configuration = tomllib.load(stream)
    if configuration.get("target") != identifier:
        raise SystemExit(f"{path} names the target {configuration.get('target')!r}")
    return configuration


def discover() -> list[Path]:
    return sorted(path.parent for category in CATEGORIES for path in (TESTS / category).rglob("test.toml"))


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8") if path.is_file() else ""


def text_diff(expected: str, actual: str, label: str) -> str:
    lines = difflib.unified_diff(
        expected.splitlines(keepends=True), actual.splitlines(keepends=True),
        fromfile=f"expected {label}", tofile=f"actual {label}",
    )
    return "".join(lines)


def describe_status(returncode: int) -> str:
    if returncode < 0:
        try:
            return f"signal {signal.Signals(-returncode).name}"
        except ValueError:
            return f"signal {-returncode}"
    return f"exit status {returncode}"


def execute(command: list[str], cwd: Path, timeout: int, environment: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            command, cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, timeout=timeout, check=False,
            env=environment,
        )
    except subprocess.TimeoutExpired as error:
        raise CaseFailure(f"timed out after {timeout} s: {' '.join(command)}") from error
    except OSError as error:
        raise CaseFailure(f"cannot run {command[0]}: {error}") from error


def decode(data: bytes, label: str) -> str:
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise CaseFailure(f"{label} is not valid UTF-8") from error


def compiler_command(compiler: str, verb: str, source: Path, case: dict) -> list[str]:
    command = [compiler, verb, str(source), "--color", "never"]
    if case.get("target"):
        command += ["--target", case["target"]]
    return command


def diagnostic_headers(stderr: str) -> list[str] | None:
    """
    The headers of the diagnostics that a compiler's standard error holds, in order, or None
    when it holds anything else: every line must be a header of Section 8.13, an indented
    line of the diagnostic above it, or empty, and the first line must be a header.
    """
    lines = stderr.splitlines()
    if lines and not DIAGNOSTIC_HEADER.match(lines[0]):
        return None
    headers = []
    for line in lines:
        if DIAGNOSTIC_HEADER.match(line):
            headers.append(line)
        elif line and not line.startswith(DIAGNOSTIC_DETAIL_INDENT):
            return None
    return headers


def expect_accepted(result: subprocess.CompletedProcess, what: str, case: dict) -> None:
    """
    The compiler accepted the program, and its standard error holds exactly the warnings that
    the case lists, each a header of Section 8.13 without its severity word, in order, and
    nothing else.
    """
    stderr = decode(result.stderr, "compiler standard error")
    if result.returncode != 0:
        raise CaseFailure(f"{what} ended with {describe_status(result.returncode)}, expected exit status 0", stderr)
    expected = [f"warning {warning}" for warning in case.get("compiler-warnings", [])]
    headers = diagnostic_headers(stderr)
    if headers is None:
        raise CaseFailure(f"{what} printed text that is not a diagnostic", stderr)
    if headers != expected:
        raise CaseFailure(f"{what} printed the diagnostics {headers}, expected {expected}", stderr)


def compare_stdout(case: dict, directory: Path, stdout: str) -> None:
    if case.get("stdout") == "exact":
        expected = read_text(directory / "expected.stdout")
        if stdout != expected:
            raise CaseFailure("standard output differs", text_diff(expected, stdout, "standard output"))


def compare_output(case: dict, directory: Path, stdout: str, stderr: str) -> None:
    compare_stdout(case, directory, stdout)
    mode = case.get("stderr", "any")
    if mode == "exact":
        expected = read_text(directory / "expected.stderr")
        if stderr != expected:
            raise CaseFailure("standard error differs", text_diff(expected, stderr, "standard error"))
    elif mode == "prefix":
        expected = read_text(directory / "expected.stderr")
        if not stderr.startswith(expected):
            raise CaseFailure("standard error does not begin with the expected lines", text_diff(expected, stderr, "standard error"))
    elif mode == "empty" and stderr:
        raise CaseFailure("standard error is not empty", stderr)
    elif mode == "pattern":
        first = stderr.split("\n", 1)[0]
        if not re.search(case["stderr-pattern"], first):
            raise CaseFailure(f"the first line of standard error does not match {case['stderr-pattern']}", stderr)


def executable_name(source: Path) -> str:
    if source.is_dir():
        with (source / "huros.toml").open("rb") as stream:
            return tomllib.load(stream)["package"]["name"]
    return source.stem


def compile_and_run(compiler: str, case: dict, directory: Path, work: Path, target: str) -> None:
    source = work / case["source"]
    source_root = source if source.is_dir() else source.parent
    result = execute(compiler_command(compiler, "compile", source, case), work, COMPILE_TIMEOUT_SECONDS)
    expect_accepted(result, "huros compile", case)
    executable = source_root / OUTPUT_FOLDER / target / DEFAULT_PROFILE / executable_name(source)
    if not executable.is_file():
        raise CaseFailure(f"huros compile succeeded but wrote no executable at {executable.relative_to(work)}")
    run = execute([str(executable)], work, RUN_TIMEOUT_SECONDS)
    stdout = decode(run.stdout, "standard output")
    stderr = decode(run.stderr, "standard error")
    if case["kind"] == "trap":
        if run.returncode != -signal.SIGABRT:
            raise CaseFailure(f"the program ended with {describe_status(run.returncode)}, expected the abort signal", stderr)
    elif run.returncode != 0:
        raise CaseFailure(f"the program ended with {describe_status(run.returncode)}, expected exit status 0", stderr)
    compare_output(case, directory, stdout, stderr)


def check_rejected(compiler: str, case: dict, directory: Path, work: Path) -> None:
    source = work / case["source"]
    verb = case.get("command", "check")
    result = execute(compiler_command(compiler, verb, source, case), work, COMPILE_TIMEOUT_SECONDS)
    stderr = decode(result.stderr, "compiler standard error")
    if result.returncode != 1:
        raise CaseFailure(f"huros {verb} ended with {describe_status(result.returncode)}, expected exit status 1", stderr)
    if case["kind"] == "reject":
        expected = read_text(directory / "expected.diagnostic")
        if stderr != expected:
            raise CaseFailure("the diagnostic differs", text_diff(expected, stderr, "diagnostic"))
        return
    expect_first_error(stderr, case["code"], case.get("file", Path(case["source"]).name))


def expect_first_error(stderr: str, code: str, file: str | None) -> None:
    """
    The first error of standard error has the code, and is in the file when one is given. A
    file in the cache, such as a dependency's manifest, has no name that the specification fixes.
    """
    where = ".+" if file is None else re.escape(file)
    pattern = re.compile(rf"^error {code} in {where} at line [0-9]+, column [0-9]+$")
    first_error = next((line for line in stderr.split("\n") if line.startswith("error ")), "")
    if not pattern.match(first_error):
        raise CaseFailure(f"the first error is not {code}" + ("" if file is None else f" in {file}"), stderr)


def expect_status(result: subprocess.CompletedProcess, what: str, status: int) -> None:
    if result.returncode != status:
        stderr = result.stderr.decode("utf-8", errors="replace")
        raise CaseFailure(f"{what} ended with {describe_status(result.returncode)}, expected exit status {status}", stderr)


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


def git(arguments: list[str], cwd: Path) -> str:
    result = execute(["git", *GIT_SETTINGS, *arguments], cwd, COMPILE_TIMEOUT_SECONDS)
    expect_status(result, f"git {arguments[0]}", 0)
    return decode(result.stdout, "git output").strip()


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


def content_hash(files: dict[str, bytes]) -> str:
    """The content hash of Section 8.11 of files named by their paths relative to the package's directory."""
    digest = hashlib.sha256()
    for path in sorted(files, key=lambda name: name.encode("utf-8")):
        content = files[path]
        digest.update(path.encode("utf-8") + b"\x00" + struct.pack("<Q", len(content)) + content)
    return "sha256:" + digest.hexdigest()


def package_files(directory: Path) -> dict[str, bytes]:
    """
    The files of a package on disk that its content hash covers (Section 8.11): the regular
    files below its directory, outside every .git directory and outside the compiled and
    vendor directories directly in it.
    """
    files = {}
    for path in directory.rglob("*"):
        parts = path.relative_to(directory).parts
        if ".git" in parts or (len(parts) > 1 and parts[0] in UNHASHED_DIRECTORIES) or not path.is_file():
            continue
        files["/".join(parts)] = path.read_bytes()
    return files


def release_order(release: Path) -> tuple[int, ...]:
    return tuple(int(part) for part in release.name.split("."))


def substitute(text: str, work: Path, commits: dict[str, str], contents: dict[str, str]) -> str:
    """Replaces the placeholders of a fetch case with the values of its repositories under work."""

    def value(match: re.Match) -> str:
        kind, name, release, directory = match.groups()
        if kind == "repository":
            return (work / "git" / name).as_uri()
        key = f"{name}@{release}" + (f"/{directory}" if directory else "")
        known = commits if kind == "commit" else contents
        if key not in known:
            raise CaseFailure(f"the case names the {kind} of {key}, which its repositories do not hold")
        return known[key]

    return PLACEHOLDER.sub(value, text)


def replace_working_tree(release: Path, repository: Path, work: Path) -> None:
    """Replaces the files of a repository's working tree with those of a release, with the placeholders of its manifests replaced."""
    for entry in repository.iterdir():
        if entry.name == ".git":
            continue
        if entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()
    for path in release.rglob("*"):
        if not path.is_file():
            continue
        destination = repository / path.relative_to(release)
        destination.parent.mkdir(parents=True, exist_ok=True)
        if path.name == MANIFEST:
            destination.write_text(substitute(read_text(path), work, {}, {}), encoding="utf-8", newline="\n")
        else:
            shutil.copyfile(path, destination)


def build_repositories(work: Path) -> tuple[dict[str, str], dict[str, str]]:
    """
    Commits each release of repositories/NAME/RELEASE to a new git repository git/NAME, in the
    order of the versions, and tags it vRELEASE (Section 8.11). Returns the commit of each
    release and the content hash of each package of each release, keyed as the placeholders
    name them.
    """
    commits: dict[str, str] = {}
    contents: dict[str, str] = {}
    for releases in sorted((work / "repositories").iterdir()):
        repository = work / "git" / releases.name
        repository.mkdir(parents=True)
        git(["init", "--quiet"], repository)
        for release in sorted(releases.iterdir(), key=release_order):
            key = f"{releases.name}@{release.name}"
            replace_working_tree(release, repository, work)
            git(["add", "--all"], repository)
            git(["commit", "--quiet", "--message", f"Release {release.name}"], repository)
            git(["tag", f"v{release.name}"], repository)
            commits[key] = git(["rev-parse", "HEAD"], repository)
            for manifest in release.rglob(MANIFEST):
                folder = manifest.parent.relative_to(release).as_posix()
                package = key if folder == "." else f"{key}/{folder}"
                contents[package] = content_hash(package_files(repository / folder))
    return commits, contents


def procedure_fetch(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """
    The releases of the case's repositories are committed to local git repositories, and
    huros fetch resolves the package's dependencies (Sections 8.11 and 8.12). It exits with
    the case's fetch-status; then its first error has the case's code, or, for a case without
    a code, the lockfile it writes is expected.lock byte for byte.
    """
    work = package.parent
    commits, contents = build_repositories(work)
    for manifest in package.rglob(MANIFEST):
        manifest.write_text(substitute(read_text(manifest), work, commits, contents), encoding="utf-8", newline="\n")
    result = execute([compiler, "fetch", "--color", "never"], package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_status(result, "huros fetch", case["fetch-status"])
    if "code" in case:
        expect_first_error(decode(result.stderr, "compiler standard error"), case["code"], None)
        return
    expected = substitute(read_text(directory / "expected.lock"), work, commits, contents)
    try:
        written = (package / LOCKFILE).read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise CaseFailure(f"huros fetch wrote no lockfile that can be read: {error}") from error
    if written != expected:
        raise CaseFailure("the lockfile is not expected.lock", text_diff(expected, written, LOCKFILE))


def check_unchecked_lines(lines: list[str], expected: list[str], content: str) -> None:
    """
    The unchecked report's lines of one package, in order: each has the seven fields of
    Section 8.5, the file, line and reason of its expected entry, which separates them by
    tabs, and the content hash of the whole package. The version and the kind of item are
    not compared: Section 8.5 gives no version for a path dependency and no spelling for kinds.
    """
    if len(lines) != len(expected):
        raise CaseFailure(f"the unchecked report has {len(lines)} lines of the dependency, expected {len(expected)}", "\n".join(lines))
    for line, entry in zip(lines, expected):
        fields = line.split("\t")
        if len(fields) != UNCHECKED_REPORT_FIELDS:
            raise CaseFailure(f"a line of the unchecked report has {len(fields)} fields, Section 8.5 gives {UNCHECKED_REPORT_FIELDS}", line)
        file, number, reason = entry.split("\t", 2)
        if (fields[2], fields[3], fields[5], fields[6]) != (file, number, content, reason):
            raise CaseFailure(
                "a line of the unchecked report differs from the case",
                f"expected file {file!r}, line {number}, content {content} and reason {reason!r}\nactual line {line!r}",
            )


def procedure_audit(compiler: str, case: dict, directory: Path, package: Path, environment: dict[str, str]) -> None:
    """
    huros check --report unchecked lists the items of the dependency in the folder dependency
    as the case's unchecked-lines give them (Sections 5.11 and 8.5). The audit value of those
    lines, appended to the last table of the package's manifest, [dependencies.NAME], lets
    huros compile build the package; once the files of change replace the dependency's, the
    build stops with H0807 and the case's audit-status.
    """
    dependency = package.parent / "dependency"
    report = execute([compiler, "check", "--report", "unchecked", "--color", "never"], package, COMPILE_TIMEOUT_SECONDS, environment)
    expect_status(report, "huros check --report unchecked", 0)
    stdout = decode(report.stdout, "standard output")
    lines = [line for line in stdout.split("\n") if line.split("\t", 1)[0] == case["dependency"]]
    check_unchecked_lines(lines, case["unchecked-lines"], content_hash(package_files(dependency)))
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


def run_toolchain(compiler: str, case: dict, directory: Path, work: Path) -> None:
    procedure = PROCEDURES.get(case.get("procedure", ""))
    if procedure is None:
        raise CaseFailure(f"the runner has no procedure {case.get('procedure')!r}")
    cache = work / "cache"
    cache.mkdir()
    environment = {**os.environ, "HUROS_CACHE": str(cache)}
    procedure(compiler, case, directory, work / case["source"], environment)


def remove_work_directory(work: Path) -> None:
    """Removes a case's work directory; a failure is reported on standard error and does not fail the case."""
    try:
        shutil.rmtree(work)
    except OSError as error:
        print(f"warning: cannot remove the work directory {work}: {error}", file=sys.stderr)


def run_case(compiler: str, directory: Path, target: str, keep: Path | None) -> None:
    with (directory / "test.toml").open("rb") as stream:
        case = tomllib.load(stream)
    work = Path(tempfile.mkdtemp(prefix="huros-case-"))
    try:
        for path in directory.rglob("*"):
            if path.is_file() and path.parent == directory and path.name in EXPECTED_FILES:
                continue
            destination = work / path.relative_to(directory)
            if path.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, destination)
        kind = case["kind"]
        if kind == "check":
            result = execute(compiler_command(compiler, "check", work / case["source"], case), work, COMPILE_TIMEOUT_SECONDS)
            expect_accepted(result, "huros check", case)
        elif kind in ("run", "trap"):
            compile_and_run(compiler, case, directory, work, target)
        elif kind in ("reject", "reject-code"):
            check_rejected(compiler, case, directory, work)
        elif kind == "toolchain":
            run_toolchain(compiler, case, directory, work)
        else:
            raise CaseFailure(f"the runner has no procedure for cases of kind {kind!r}")
    finally:
        if keep is not None:
            shutil.copytree(work, keep / directory.relative_to(TESTS), dirs_exist_ok=True)
        remove_work_directory(work)


def selection(directory: Path, milestone: int, configuration: dict, filter_text: str) -> tuple[bool, str]:
    """Whether a case is in scope, and the reason to skip it if it cannot run here."""
    name = str(directory.relative_to(TESTS))
    if filter_text and filter_text not in name:
        return False, ""
    with (directory / "test.toml").open("rb") as stream:
        case = tomllib.load(stream)
    if case["milestone"] > milestone:
        return False, ""
    if case.get("procedure") in GENERATOR_PROCEDURES:
        return True, GENERATOR_PROCEDURES[case["procedure"]]
    if case.get("target") and case["target"] not in configuration.get("targets", []):
        return True, f"needs the target {case['target']}"
    missing = [item for item in case.get("requires", []) if item not in configuration.get("capabilities", [])]
    if missing:
        return True, f"needs {', '.join(missing)}"
    return True, ""


def main() -> int:
    arguments = argparse.ArgumentParser(description=__doc__.split("\n\n")[0].strip())
    arguments.add_argument("--compiler", required=True, help="path of the huros executable under test")
    arguments.add_argument("--milestone", type=int, default=10, help="run the cases of this milestone and every earlier one")
    arguments.add_argument("--target", default="x86_64-unknown-linux-gnu", help="target configuration in tests/targets")
    arguments.add_argument("--filter", default="", help="run only cases whose path contains this text")
    arguments.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    arguments.add_argument("--log", type=Path, help="write the full log, with the details of failures, to this file")
    arguments.add_argument("--keep", type=Path, help="keep the work directory of every case under this directory")
    options = arguments.parse_args()
    compiler = shutil.which(options.compiler) or options.compiler
    if not Path(compiler).is_file():
        print(f"no compiler at {options.compiler}", file=sys.stderr)
        return 2
    compiler = str(Path(compiler).resolve())
    configuration = load_target(options.target)
    outcomes: list[Outcome] = []
    selected: list[Path] = []
    for directory in discover():
        in_scope, skip_reason = selection(directory, options.milestone, configuration, options.filter)
        if not in_scope:
            continue
        name = str(directory.relative_to(TESTS))
        if skip_reason:
            outcomes.append(Outcome(name, "skip", skip_reason))
        else:
            selected.append(directory)
    started = time.monotonic()

    def attempt(directory: Path) -> Outcome:
        name = str(directory.relative_to(TESTS))
        try:
            run_case(compiler, directory, options.target, options.keep)
        except CaseFailure as failure:
            return Outcome(name, "fail", failure.reason, failure.details)
        return Outcome(name, "pass")

    with concurrent.futures.ThreadPoolExecutor(max_workers=max(options.jobs, 1)) as pool:
        outcomes.extend(pool.map(attempt, selected))
    outcomes.sort(key=lambda outcome: outcome.case)
    counts = {status: sum(1 for outcome in outcomes if outcome.status == status) for status in ("pass", "fail", "skip")}
    lines = []
    for outcome in outcomes:
        line = f"{outcome.status.upper()} {outcome.case}" + (f": {outcome.reason}" if outcome.reason else "")
        lines.append(line)
        if outcome.status != "pass":
            print(line)
    summary = (
        f"milestone {options.milestone}, target {options.target}: {counts['pass']} passed, {counts['fail']} failed, "
        f"{counts['skip']} skipped, of {len(outcomes)} cases in scope ({time.monotonic() - started:.1f} s)"
    )
    print(summary)
    if options.log:
        details = [f"--- {outcome.case}\n{outcome.details}" for outcome in outcomes if outcome.status == "fail" and outcome.details]
        options.log.write_text("\n".join(lines + [summary, ""] + details) + "\n", encoding="utf-8")
    return 1 if counts["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
