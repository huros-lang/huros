"""
The packages of the toolchain cases (decision 0008): their content hashes and vendor folders
(Section 8.11), the placeholders that their files hold, and the git repositories that the
runner builds from their releases.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import struct
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from commands import COMPILE_TIMEOUT_SECONDS, CaseFailure, decode, execute, expect_status

MANIFEST = "huros.toml"
VENDOR_DIRECTORY = "vendor"
GIT_ATTRIBUTES = ".gitattributes"
VENDOR_ATTRIBUTES = b"* -text -filter -ident -working-tree-encoding\n"
"""The attributes file that huros fetch --vendor writes into the vendor folder (Section 8.11)."""
# The directories directly in a package's directory that its content hash leaves out (Section 8.11).
UNHASHED_DIRECTORIES = ("compiled", VENDOR_DIRECTORY)
SHORT_COMMIT_LENGTH = 12
PLACEHOLDER = re.compile(r"\{(repository|commit|shortcommit|content):([a-z][a-z0-9]*)(?:@([0-9]+\.[0-9]+\.[0-9]+)(?:/([^{}\s]+))?)?\}")
"""
The placeholders of fetch cases (decision 0008): {repository:NAME}, the file address of the
case's git repository NAME; {commit:NAME@RELEASE}, the commit of a release of it;
{shortcommit:NAME@RELEASE}, the first twelve digits of that commit, which name the vendor
folder of a branch or commit dependency; and {content:NAME@RELEASE} or
{content:NAME@RELEASE/DIRECTORY}, the content hash of the package at the root of that release
or in that directory.
"""
UNSPECIFIED_FIELD = "{any}"
"""
Stands in an expected line of the unchecked report for a field that Section 8.5 leaves open:
the spelling of the kind of an item, and the version of a path dependency.
"""
# Stands in an expected line of an audit case for the content hash of the dependency.
DEPENDENCY_CONTENT = "{content}"
SYMBOLIC_LINK_MODE = "120000"
REGULAR_FILE_MODE = "100644"
INVALID_UTF8_BYTE = b"\xff"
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


def git_bytes(arguments: list[str], cwd: Path, standard_input: bytes | None = None) -> bytes:
    result = execute(["git", *GIT_SETTINGS, *arguments], cwd, COMPILE_TIMEOUT_SECONDS, standard_input=standard_input)
    expect_status(result, f"git {arguments[0]}", 0)
    return result.stdout


def git(arguments: list[str], cwd: Path, standard_input: bytes | None = None) -> str:
    return decode(git_bytes(arguments, cwd, standard_input), "git output").strip()


def content_hash(files: dict[str, bytes]) -> str:
    """The content hash of Section 8.11 of files named by their paths relative to the package's directory."""
    digest = hashlib.sha256()
    for path in sorted(files, key=lambda name: name.encode("utf-8")):
        content = files[path]
        digest.update(path.encode("utf-8") + b"\x00" + struct.pack("<Q", len(content)) + content)
    return "sha256:" + digest.hexdigest()


def is_hashed(file: PurePosixPath) -> bool:
    """
    Whether the content hash of a package covers the file at this path relative to the
    package's directory: every file outside each .git directory and outside the compiled and
    vendor directories directly in the package (Section 8.11), except the .gitattributes
    files (erratum E35).
    """
    folders = file.parent.parts
    if ".git" in folders or (folders and folders[0] in UNHASHED_DIRECTORIES):
        return False
    return file.name != GIT_ATTRIBUTES


def package_files(directory: Path) -> dict[str, bytes]:
    """The files on disk of a package in a local directory or a vendor folder that its content hash covers."""
    files = {PurePosixPath(path.relative_to(directory).as_posix()): path for path in directory.rglob("*") if path.is_file()}
    return {str(file): path.read_bytes() for file, path in files.items() if is_hashed(file)}


def committed_files(repository: Path, commit: str, directory: PurePosixPath) -> dict[str, bytes]:
    """The files of a package in a directory of a commit that its content hash covers, with the bytes that git stores for them."""
    files = {}
    for entry in git_bytes(["ls-tree", "-r", "-z", "--full-tree", commit], repository).split(b"\0")[:-1]:
        description, path = entry.split(b"\t", 1)
        blob = decode(description, "git output").split(" ")[2]
        file = PurePosixPath(decode(path, "a path of a release"))
        if file.is_relative_to(directory) and is_hashed(file.relative_to(directory)):
            files[str(file.relative_to(directory))] = git_bytes(["cat-file", "blob", blob], repository)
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
        known = contents if kind == "content" else commits
        if key not in known:
            raise CaseFailure(f"the case names the {kind} of {key}, which its repositories do not hold")
        return known[key][:SHORT_COMMIT_LENGTH] if kind == "shortcommit" else known[key]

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
            destination.write_text(substitute(path.read_text(encoding="utf-8"), work, {}, {}), encoding="utf-8", newline="\n")
        else:
            shutil.copyfile(path, destination)


def stage_blob(repository: Path, mode: str, content: bytes, path: bytes) -> None:
    """Gives a path of a repository's next commit this mode and content, whatever the working tree holds."""
    blob = git(["hash-object", "-w", "--stdin"], repository, content)
    git(["update-index", "-z", "--index-info"], repository, f"{mode} blob {blob}\t".encode("utf-8") + path + b"\0")


@dataclass
class UnhashablePaths:
    """
    The files of a fetch case's releases that a commit holds as what no package may contain
    (Section 8.11): each file of links as a symbolic link to the path that the file gives, and
    each file of undecodable under its path with a byte appended that UTF-8 does not have.
    They reach the commit through git's index, so the case's directory and the repository's
    working tree hold only files that every file system has.
    """

    links: set[Path]
    undecodable: set[Path]

    def in_release(self, release: Path) -> bool:
        return any(path.is_relative_to(release) for path in self.links | self.undecodable)

    def stage(self, release: Path, repository: Path) -> None:
        for path in sorted(self.links | self.undecodable):
            if not path.is_relative_to(release):
                continue
            name = path.relative_to(release).as_posix()
            if path in self.links:
                stage_blob(repository, SYMBOLIC_LINK_MODE, path.read_bytes().strip(), name.encode("utf-8"))
            else:
                git(["rm", "--quiet", "--cached", "--", name], repository)
                stage_blob(repository, REGULAR_FILE_MODE, path.read_bytes(), name.encode("utf-8") + INVALID_UTF8_BYTE)


def build_repositories(work: Path, unhashable: UnhashablePaths) -> tuple[dict[str, str], dict[str, str]]:
    """
    Commits each release of repositories/NAME/RELEASE to a new git repository git/NAME, in the
    order of the versions, and tags it vRELEASE (Section 8.11). Returns the commit of each
    release and the content hash of each package of each release that has one, keyed as the
    placeholders name them.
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
            unhashable.stage(release, repository)
            git(["commit", "--quiet", "--message", f"Release {release.name}"], repository)
            git(["tag", f"v{release.name}"], repository)
            commits[key] = git(["rev-parse", "HEAD"], repository)
            if unhashable.in_release(release):
                continue
            for manifest in release.rglob(MANIFEST):
                folder = PurePosixPath(manifest.parent.relative_to(release).as_posix())
                package = f"{key}/{folder}" if folder.parts else key
                contents[package] = content_hash(committed_files(repository, commits[key], folder))
    return commits, contents


def check_vendor_folder(vendor: Path, expected: dict[str, str]) -> None:
    """
    The vendor folder holds one folder for each name expected, whose files have the content
    hash given with the name, and the attributes file of Section 8.11, the only one below it
    (erratum E35).
    """
    found = sorted(path.name for path in vendor.iterdir()) if vendor.is_dir() else []
    if found != sorted([GIT_ATTRIBUTES, *expected]):
        raise CaseFailure(f"the vendor folder holds {', '.join(found) or 'nothing'}, expected {GIT_ATTRIBUTES} and {', '.join(sorted(expected))}")
    attributes = [path.relative_to(vendor).as_posix() for path in vendor.rglob(GIT_ATTRIBUTES)]
    if attributes != [GIT_ATTRIBUTES]:
        raise CaseFailure(f"the vendor folder holds the attributes files {', '.join(sorted(attributes))}, expected only its own")
    if (vendor / GIT_ATTRIBUTES).read_bytes() != VENDOR_ATTRIBUTES:
        raise CaseFailure(f"{VENDOR_DIRECTORY}/{GIT_ATTRIBUTES} does not hold the line of Section 8.11")
    for folder, content in sorted(expected.items()):
        actual = content_hash(package_files(vendor / folder))
        if actual != content:
            raise CaseFailure(f"the files of {VENDOR_DIRECTORY}/{folder} have the content hash {actual}, expected {content}")
