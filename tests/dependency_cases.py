"""
The expectations of the toolchain cases about dependencies (decision 0008): the releases and
placeholders of fetch cases, their lockfiles and vendor folders, and the lines of the
unchecked reports of fetch and audit cases.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

from cases import GenerationError, TestCase
from commands import DEPENDENCY_FAILURE_STATUS
from packages import PLACEHOLDER
from unchecked_reports import PACKAGE_CONTENT, UNSPECIFIED_FIELD

REPOSITORY_NAME = re.compile(r"^[a-z][a-z0-9]*$")
RELEASE_VERSION = re.compile(r"^[0-9]+\.[0-9]+\.[0-9]+$")
PLACEHOLDER_PREFIXES = ("{repository:", "{commit:", "{shortcommit:", "{content:")
ROOT_MANIFEST = "package/huros.toml"
ROOT_LOCKFILE = "package/huros.lock"
LOCKFILE_PLACEHOLDERS = {"repository", "commit", "content"}
FETCH_OPTIONS = {"--locked"}
"""The options that a fetch case may give to huros fetch; the runner gives --vendor to a case with vendor folders."""
SPECIAL_FILE_FIELDS = ("symbolic-links", "undecodable-paths", "executable-files")
UNCHECKED_REASON = re.compile(r'^ *unchecked "((?:[^"\\]|\\.)*)"$')
# The escapes of one character of Section 2.9.4, which the reasons of audit cases may use.
STRING_ESCAPES = {"\\": "\\", '"': '"', "n": "\n", "r": "\r", "t": "\t", "0": "\0", "{": "{", "}": "}"}


def fetch_releases(identifier: str, files: dict[str, str]) -> tuple[dict[str, set[str]], set[str]]:
    """
    The releases of a fetch case, which lie in repositories/NAME/RELEASE, and its packages,
    named NAME@RELEASE or NAME@RELEASE/DIRECTORY. Every manifest of a release states the
    release as its version. A case without repositories has packages in local directories.
    """
    releases: dict[str, set[str]] = {}
    packages: set[str] = set()
    for relative, content in files.items():
        parts = Path(relative).parts
        if parts[0] != "repositories":
            continue
        if len(parts) < 4 or not REPOSITORY_NAME.match(parts[1]) or not RELEASE_VERSION.match(parts[2]):
            raise GenerationError(f"fetch case {identifier}: {relative} is not a file of repositories/NAME/RELEASE")
        releases.setdefault(parts[1], set()).add(parts[2])
        if parts[-1] != "huros.toml":
            continue
        version = tomllib.loads(content)["package"]["version"]
        if version != parts[2]:
            raise GenerationError(f"fetch case {identifier}: {relative} states the version {version}")
        folder = "/".join(parts[3:-1])
        packages.add(f"{parts[1]}@{parts[2]}" + (f"/{folder}" if folder else ""))
    if not any(Path(relative).name == "huros.toml" for relative in files if relative != ROOT_MANIFEST):
        raise GenerationError(f"fetch case {identifier} has no package that its root package could depend on")
    return releases, packages


def check_placeholders(identifier: str, where: str, text: str, kinds: set[str], releases: dict[str, set[str]], packages: set[str]) -> None:
    """Every placeholder of the text is well formed, of a kind allowed there, and names what the case holds."""
    matches = list(PLACEHOLDER.finditer(text))
    if sum(text.count(prefix) for prefix in PLACEHOLDER_PREFIXES) != len(matches):
        raise GenerationError(f"fetch case {identifier}: {where} holds a malformed placeholder")
    for match in matches:
        kind, name, release, folder = match.groups()
        valid = (
            kind in kinds
            and name in releases
            and (release is None) == (kind == "repository")
            and (release is None or release in releases[name])
            and (folder is None or kind == "content")
            and (kind != "content" or match.group(0)[len("{content:"):-1] in packages)
        )
        if not valid:
            raise GenerationError(f"fetch case {identifier}: {where} may not hold {match.group(0)}")


def special_files(entry: dict, files: dict[str, str]) -> dict[str, list[str]]:
    """The fields of a fetch case that list the files a commit holds in a way of its own, each file one of a release and no manifest."""
    fields = {name: entry[name] for name in SPECIAL_FILE_FIELDS if name in entry}
    for path in (path for paths in fields.values() for path in paths):
        if path not in files or not path.startswith("repositories/") or Path(path).name == "huros.toml":
            raise GenerationError(f"fetch case {entry['id']}: {path} is not a file of a release other than a manifest")
    return fields


def vendored_folders(entry: dict, lock: str, releases: dict[str, set[str]], packages: set[str]) -> dict[str, str]:
    """
    The vendor folders of a fetch case, each with the package whose files it holds: one for
    every package of the expected lockfile that has a content hash, since huros fetch --vendor
    copies every dependency but those in local directories (Section 8.11).
    """
    identifier = entry["id"]
    folders = entry["vendored"]
    for folder in folders:
        check_placeholders(identifier, "the name of a vendor folder", folder, {"shortcommit"}, releases, packages)
    hashed = [match.group(0)[len("{content:"):-1] for match in PLACEHOLDER.finditer(lock) if match.group(1) == "content"]
    if sorted(folders.values()) != sorted(hashed):
        raise GenerationError(f"fetch case {identifier}: its vendor folders are not those of the packages with a content hash in its lockfile")
    return folders


def check_files(identifier: str, files: dict[str, str], releases: dict[str, set[str]], packages: set[str]) -> None:
    """
    Placeholders stand only in the manifests of a fetch case, where those of a release name
    repositories only, and in the lockfile that its package has before huros fetch runs.
    """
    for relative, content in files.items():
        if relative == ROOT_LOCKFILE:
            check_placeholders(identifier, relative, content, LOCKFILE_PLACEHOLDERS, releases, packages)
        elif Path(relative).name == "huros.toml":
            kinds = {"repository"} if relative.startswith("repositories/") else {"repository", "commit"}
            check_placeholders(identifier, relative, content, kinds, releases, packages)
        elif any(prefix in content for prefix in PLACEHOLDER_PREFIXES):
            raise GenerationError(f"fetch case {identifier}: {relative} holds a placeholder, which only manifests and the lockfile may hold")


def expect_lockfile(entry: dict, case: TestCase, releases: dict[str, set[str]], packages: set[str]) -> None:
    """Sets the lockfile that huros fetch writes with exit status 0, the vendor folder and the unchecked report."""
    identifier = entry["id"]
    if "code" in entry or "fetch-status" in entry:
        raise GenerationError(f"fetch case {identifier} gives a lockfile, so huros fetch succeeds")
    lock = entry["lock"].lstrip("\n")
    check_placeholders(identifier, "its lockfile", lock, LOCKFILE_PLACEHOLDERS, releases, packages)
    case.files["expected.lock"] = lock
    case.extra["fetch-status"] = 0
    if "vendored" in entry:
        case.extra["vendored"] = vendored_folders(entry, lock, releases, packages)
    if "unchecked" in entry:
        case.extra["unchecked-lines"] = fetched_unchecked_lines(entry, lock, case.files)


def expect_failure(entry: dict, case: TestCase) -> None:
    """Sets the code of the first error of huros fetch and its exit status."""
    identifier = entry["id"]
    if "vendored" in entry or "unchecked" in entry:
        raise GenerationError(f"fetch case {identifier} has vendor folders or an unchecked report but no lockfile")
    if "code" not in entry or entry.get("fetch-status", 0) == 0:
        raise GenerationError(f"fetch case {identifier} needs a lockfile, or a code and an exit status other than 0")
    case.code = entry["code"]
    case.extra["fetch-status"] = entry["fetch-status"]


def fetch_expectations(entry: dict, case: TestCase) -> None:
    """
    Checks the repositories and placeholders of a fetch case and sets its outcome (decision
    0008): the lockfile that huros fetch writes, or the code of its first error.
    """
    releases, packages = fetch_releases(entry["id"], case.files)
    case.extra.update(special_files(entry, case.files))
    check_files(entry["id"], case.files, releases, packages)
    if "fetch-options" in entry:
        options = entry["fetch-options"]
        if not options or not FETCH_OPTIONS.issuperset(options):
            raise GenerationError(f"fetch case {entry['id']} gives the options {options}, which are not options of {sorted(FETCH_OPTIONS)}")
        case.extra["fetch-options"] = options
    if "lock" in entry:
        expect_lockfile(entry, case, releases, packages)
    else:
        expect_failure(entry, case)


def plain_string_value(text: str) -> str:
    """
    The value of the text between the quotation marks of a string literal without
    interpolation that uses only the escapes of one character of Section 2.9.4.
    """
    value = []
    index = 0
    while index < len(text):
        character = text[index]
        if character in "{}":
            raise GenerationError(f"the string {text!r} has interpolation")
        if character != "\\":
            value.append(character)
            index += 1
            continue
        escape = text[index + 1:index + 2]
        if escape not in STRING_ESCAPES:
            raise GenerationError(f"the string {text!r} has an escape that is not one of one character")
        value.append(STRING_ESCAPES[escape])
        index += 2
    return "".join(value)


def report_field(value: str) -> str:
    r"""A field of the unchecked report: a backslash is written \\, a tab \t and a line feed \n (Section 8.5)."""
    return value.replace("\\", "\\\\").replace("\t", "\\t").replace("\n", "\\n")


def unchecked_line(identifier: str, files: dict[str, str], folder: str, item: dict, package: str, version: str, content: str) -> str:
    """
    The line of the unchecked report for an unchecked block of the package in a folder of the
    case (Section 8.5), with the reason that its line of the source gives.
    """
    lines = dict(enumerate(files.get(f"{folder}/{item['file']}", "").split("\n"), start=1))
    match = UNCHECKED_REASON.match(lines.get(item["line"], ""))
    if not match:
        raise GenerationError(f"case {identifier}: line {item['line']} of {folder}/{item['file']} is not an unchecked block with its reason")
    reason = report_field(plain_string_value(match.group(1)))
    return "\t".join((package, version, item["file"], str(item["line"]), UNSPECIFIED_FIELD, content, reason))


def fetched_unchecked_lines(entry: dict, lock: str, files: dict[str, str]) -> list[str]:
    """
    The unchecked report of a fetch case, whose items belong to packages of the expected
    lockfile. The version of a package is its selected release, or its commit where a tag, a
    branch or a commit selects it.
    """
    locked = {table["content"]: table for table in tomllib.loads(lock)["package"] if "content" in table}
    lines = []
    for item in entry["unchecked"]:
        content = "{content:" + item["package"] + "}"
        if content not in locked:
            raise GenerationError(f"fetch case {entry['id']}: its lockfile has no package {item['package']}")
        table = locked[content]
        folder = "repositories/" + item["package"].replace("@", "/")
        lines.append(unchecked_line(entry["id"], files, folder, item, table["name"], table.get("selected", table["commit"]), content))
    return lines


def audit_expectations(entry: dict, case: TestCase) -> None:
    """
    Checks the packages of an audit case and sets its expectations (decision 0008). The last
    table of the package's manifest is [dependencies.NAME], the path ../dependency, so the
    runner can append the audit value to it, and every file of change replaces a file of the
    dependency. Section 8.5 gives no version for a path dependency.
    """
    identifier = entry["id"]
    name = entry["dependency"]
    manifest = case.files[ROOT_MANIFEST]
    tables = [line for line in manifest.split("\n") if line.startswith("[")]
    if tables[-1:] != [f"[dependencies.{name}]"] or tomllib.loads(manifest)["dependencies"][name] != {"path": "../dependency"}:
        raise GenerationError(f"audit case {identifier}: the manifest does not end with [dependencies.{name}], the path ../dependency")
    for relative in case.files:
        if relative.startswith("change/") and "dependency/" + relative.removeprefix("change/") not in case.files:
            raise GenerationError(f"audit case {identifier}: {relative} replaces no file of the dependency")
    case.extra["dependency"] = name
    case.extra["unchecked-lines"] = [
        unchecked_line(identifier, case.files, "dependency", item, name, UNSPECIFIED_FIELD, PACKAGE_CONTENT) for item in entry["unchecked"]
    ]
    # Erratum E32: H0807 ends the command with exit status 3.
    case.extra["audit-status"] = DEPENDENCY_FAILURE_STATUS
