"""
A stand-in for the huros command that fetches, vendors, verifies and reports dependencies as
Sections 8.5, 8.11 and 8.12 and errata E7, E8, E32, E35 and E53 state. The tests of the
runner's content-hash and fetch procedures run it in place of a compiler. The expected
lockfiles and vendor folders of the suite are thereby checked against a second reading of the
rules, so this file shares no code with the runner or the generator.

Usage, in a package's directory:
    stand-in fetch [--vendor] [--locked] [--color never]
    stand-in compile [--color never]
    stand-in check --report unchecked [--color never]

It serves the dependencies that the suite's cases have, and stops at any other: versions,
tags, branches and commits in the manifests of the root and of fetched packages, path
dependencies inside fetched packages, and local directories whose packages depend on no
others than such directories. The package may have a lockfile already. HUROS_CACHE names an
empty folder, which it leaves empty.
compile verifies the vendor folder and builds nothing.
The report lists the unchecked blocks of dependencies from git, each written on one line with
its reason.
"""

from __future__ import annotations

import hashlib
import json
import os
import posixpath
import re
import struct
import subprocess
import sys
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import NoReturn

PROGRAM_ERROR_STATUS = 1
DEPENDENCY_FAILURE_STATUS = 3
LOCKFILE = "huros.lock"
PACKAGE_FIELDS = {"name", "version", "kind", "huros", "private"}
PACKAGE_KINDS = ("executable", "library")
REVISION_KINDS = ("version", "tag", "branch", "commit")
LOCK_FIELDS = ("name", "source", "directory", "line", "requested", "selected", "tag", "branch", "commit", "content")
SYMBOLIC_LINK_MODE = b"120000"
VENDOR = Path("vendor")
UNCHECKED_BLOCK = re.compile(r' *unchecked "(.*)"')


def fail(code: str, status: int = DEPENDENCY_FAILURE_STATUS) -> NoReturn:
    """Ends as an error of a dependency does (errata E32 and E53). The runner compares only the code, so the place is a stand-in too."""
    sys.stderr.write(f"error {code} in huros.toml at line 1, column 1\n")
    sys.exit(status)


def numbers(version: str) -> tuple[int, ...]:
    parts = [int(part) for part in version.split(".")]
    return tuple(parts + [0] * (3 - len(parts)))


def compatibility_line(version: tuple[int, ...]) -> str:
    major, minor, _ = version
    return str(major) if major else f"0.{minor}"


def dependency_manifest(text: str) -> dict:
    """The manifest of a dependency, in which text that is no TOML is H1001, an unknown field H1002 and an invalid value H1003."""
    try:
        manifest = tomllib.loads(text)
    except tomllib.TOMLDecodeError:
        fail("H1001")
    if not manifest["package"].keys() <= PACKAGE_FIELDS:
        fail("H1002")
    if manifest["package"].get("kind", "executable") not in PACKAGE_KINDS:
        fail("H1003")
    return manifest


def is_covered(path: str) -> bool:
    """Whether a content hash covers the file at this path below a package's directory."""
    *folders, name = path.split("/")
    return name != ".gitattributes" and ".git" not in folders and folders[:1] not in (["compiled"], ["vendor"])


def content_hash(files: dict[str, bytes]) -> str:
    text = b"".join(
        path + b"\0" + struct.pack("<Q", len(content)) + content
        for path, content in sorted((path.encode(), content) for path, content in files.items())
    )
    return "sha256:" + hashlib.sha256(text).hexdigest()


# The source, directory and compatibility line of a package, which identify it (Section 8.12); the root package has none.
Identity = tuple[str, ...]
ROOT: Identity = ()


@dataclass(frozen=True)
class Request:
    """A dependency of the package requester on the package in a directory of a git repository, "" for the repository's root."""

    requester: Identity
    address: str
    directory: str
    kind: str
    revision: str


@dataclass
class Package:
    """A package of the graph: its manifest, its table in the lockfile and, when it comes from git, its files."""

    manifest: dict
    lock: dict[str, str]
    files: dict[str, bytes] = field(default_factory=dict)

    def identity(self) -> Identity:
        return self.lock["source"], self.lock.get("directory", ""), self.lock["line"]


class Repository:
    """A clone without a working tree, so that every file is read with the bytes that git stores."""

    def __init__(self, address: str, folder: Path):
        subprocess.run(["git", "clone", "--quiet", "--bare", address, str(folder)], check=True)
        self.folder = folder

    def git(self, *arguments: str) -> bytes:
        return subprocess.run(["git", "-C", str(self.folder), *arguments], capture_output=True, check=True).stdout

    def commit(self, revision: str) -> str:
        return self.git("rev-parse", "--verify", f"{revision}^{{commit}}").decode().strip()

    def releases(self) -> dict[tuple[int, ...], str]:
        return {numbers(tag.removeprefix("v")): tag for tag in self.git("tag", "--list").decode().split()}

    def files(self, commit: str, directory: str) -> dict[str, bytes]:
        """The files of a package that its content hash covers; a symbolic link and a path that is not UTF-8 are H1008."""
        prefix = f"{directory}/" if directory else ""
        files = {}
        for entry in self.git("ls-tree", "-r", "-z", commit).split(b"\0")[:-1]:
            description, name = entry.split(b"\t", 1)
            if not name.startswith(prefix.encode()):
                continue
            try:
                path = name.decode()
            except UnicodeDecodeError:
                fail("H1008")
            if description.startswith(SYMBOLIC_LINK_MODE):
                fail("H1008")
            if is_covered(path.removeprefix(prefix)):
                files[path.removeprefix(prefix)] = self.git("cat-file", "blob", f"{commit}:{path}")
        return files


class Resolver:
    """
    Resolves the dependencies of a root manifest from clones that it keeps in a folder. A
    branch keeps the commit that the lockfile records for it (Section 8.11).
    """

    def __init__(self, clones: Path, recorded: dict[Identity, dict[str, str]]):
        self.clones = clones
        self.recorded = recorded
        self.repositories: dict[str, Repository] = {}

    def repository(self, address: str) -> Repository:
        if address not in self.repositories:
            self.repositories[address] = Repository(address, self.clones / str(len(self.repositories)))
        return self.repositories[address]

    def package(self, address: str, directory: str, commit: str, selection: dict[str, str]) -> Package:
        files = self.repository(address).files(commit, directory)
        manifest = dependency_manifest(files["huros.toml"].decode())
        lock = {
            "name": manifest["package"]["name"], "source": f"git+{address}", "directory": directory,
            "line": compatibility_line(numbers(manifest["package"]["version"])), **selection,
            "commit": commit, "content": content_hash(files),
        }
        return Package(manifest, lock, files)

    def pinned_commit(self, request: Request, pin: Request) -> str:
        """The commit of a pin for the package of a request: for a branch the recorded one, if there is one."""
        for (source, directory, _), table in self.recorded.items():
            if (source, directory) == (f"git+{request.address}", request.directory) and pin.kind == "branch" and table.get("branch") == pin.revision:
                return table["commit"]
        return self.repository(request.address).commit(pin.revision)

    def select(self, request: Request, requests: set[Request]) -> Package:
        """
        The package of a request. A tag, branch or commit is a pin, and one of the root decides
        for its repository; one of another package beside a third package's request is H1004.
        Without a pin a request selects, for its repository and its compatibility line, the
        lowest release at or above the highest minimum of all requests.
        """
        repository = self.repository(request.address)
        rivals = [other for other in requests if other.address == request.address]
        pins = [other for other in rivals if other.kind != "version"]
        if any(pin.requester != ROOT for pin in pins) and len({other.requester for other in rivals}) > 1:
            fail("H1004")
        if pins:
            pin, = (request,) if request in pins else pins
            selection = {} if pin.kind == "commit" else {pin.kind: pin.revision}
            return self.package(request.address, request.directory, self.pinned_commit(request, pin), selection)
        line = compatibility_line(numbers(request.revision))
        requested = max((other.revision for other in rivals if compatibility_line(numbers(other.revision)) == line), key=numbers)
        releases = repository.releases()
        selected = min(release for release in releases if release >= numbers(requested) and compatibility_line(release) == line)
        selection = {"requested": requested, "selected": ".".join(map(str, selected))}
        return self.package(request.address, request.directory, repository.commit(releases[selected]), selection)

    def inner_packages(self, package: Package) -> list[Package]:
        """Erratum E8: the packages that a package's path dependencies name in its repository, at the same commit."""
        packages = []
        for dependency in package.manifest.get("dependencies", {}).values():
            if "path" not in dependency:
                continue
            directory = posixpath.normpath(posixpath.join(package.lock["directory"], dependency["path"]))
            if directory.startswith(".."):
                fail("H1003")
            address = package.lock["source"].removeprefix("git+")
            packages.append(self.package(address, "" if directory == "." else directory, package.lock["commit"], {}))
        return packages

    def reach(self, package: Package, requests: set[Request], trail: tuple[Identity, ...] = ()) -> list[Package]:
        """A package and those that it depends on, by paths or by these requests, directly and through others; a cycle is H0204."""
        if package.identity() in trail:
            fail("H0204")
        own_requests = git_requests(package.manifest, package.identity()) & requests
        nearest = [*self.inner_packages(package), *(self.select(request, requests) for request in own_requests)]
        return [package, *(reached for inner in nearest for reached in self.reach(inner, requests, (*trail, package.identity())))]

    def resolve(self, root: dict) -> list[Package]:
        """Erratum E7: the least fixed point of the requests, which keep counting once made."""
        requests = git_requests(root, ROOT)
        while True:
            packages = [package for request in requests for package in self.reach(self.select(request, requests), requests)]
            added = {request for package in packages for request in git_requests(package.manifest, package.identity())} - requests
            if not added:
                return packages
            requests |= added


def git_requests(manifest: dict, requester: Identity) -> set[Request]:
    requests = set()
    for dependency in manifest.get("dependencies", {}).values():
        if "git" in dependency:
            kind, = (kind for kind in REVISION_KINDS if kind in dependency)
            requests.add(Request(requester, dependency["git"], dependency.get("directory", ""), kind, dependency[kind]))
    return requests


def local_packages(manifest: dict, trail: tuple[str, ...] = (".",)) -> list[Package]:
    """The packages in local directories that the package in the last directory of the trail reaches; a cycle among them is H0204."""
    packages = []
    for dependency in manifest.get("dependencies", {}).values():
        if "path" not in dependency:
            continue
        directory = posixpath.normpath(posixpath.join(trail[-1], dependency["path"]))
        if directory in trail:
            fail("H0204")
        inner = dependency_manifest(Path(directory, "huros.toml").read_text(encoding="utf-8"))
        lock = {
            "name": inner["package"]["name"], "source": f"path+{directory}", "line": compatibility_line(numbers(inner["package"]["version"])),
        }
        package = Package(inner, lock)
        if git_requests(inner, package.identity()):
            raise NotImplementedError(f"a dependency from git of the local package {directory}")
        packages += [package, *local_packages(inner, (*trail, directory))]
    return packages


def recorded_tables() -> dict[Identity, dict[str, str]]:
    """The tables of the lockfile that the package has already, by the packages that they identify; text that is no TOML is H1001."""
    if not Path(LOCKFILE).exists():
        return {}
    try:
        tables = tomllib.loads(Path(LOCKFILE).read_text(encoding="utf-8"))["package"]
    except tomllib.TOMLDecodeError:
        fail("H1001", PROGRAM_ERROR_STATUS)
    return {(table["source"], table.get("directory", ""), table["line"]): table for table in tables}


def verify_fetched(packages: list[Package], recorded: dict[Identity, dict[str, str]]) -> None:
    """A package whose content hash is not the one that the lockfile records for the same commit is H1005."""
    for package in packages:
        table = recorded.get(package.identity(), {})
        if table.get("commit") == package.lock.get("commit") and table.get("content") != package.lock.get("content"):
            fail("H1005")


def lockfile_text(packages: list[Package]) -> str:
    """The canonical text of Section 8.12, with one table for each source, directory and compatibility line."""
    tables = {package.identity(): package.lock for package in packages}
    text = "# Written by huros fetch. Edit the manifest instead of this file.\nversion = 1\n"
    for identity in sorted(tables, key=lambda identity: [part.encode() for part in identity]):
        fields = ((name, tables[identity].get(name)) for name in LOCK_FIELDS)
        text += "\n[[package]]\n" + "".join(f"{name} = {json.dumps(value)}\n" for name, value in fields if value)
    return text


def write_lockfile(text: str, locked: bool) -> None:
    """With --locked, a lockfile that is missing or would change is H1007."""
    if locked and not (Path(LOCKFILE).exists() and Path(LOCKFILE).read_text(encoding="utf-8") == text):
        fail("H1007", PROGRAM_ERROR_STATUS)
    Path(LOCKFILE).write_text(text, encoding="utf-8", newline="\n")


def vendor_folder(lock: dict[str, str]) -> Path:
    selection = lock.get("selected") or lock.get("tag") or lock["commit"][:12]
    return VENDOR / f"{lock['name']}-{selection}"


def write_vendor_folder(packages: list[Package]) -> None:
    for package in packages:
        for path, content in package.files.items():
            destination = vendor_folder(package.lock) / path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(content)
    (VENDOR / ".gitattributes").write_bytes(b"* -text -filter -ident -working-tree-encoding\n")


def verify_vendor_folder() -> None:
    """A build from the vendor folder recomputes the content hash of every package in it; a mismatch is H1005."""
    for lock in recorded_tables().values():
        if "content" not in lock:
            continue
        folder = vendor_folder(lock)
        files = {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*") if path.is_file()}
        if content_hash({path: content for path, content in files.items() if is_covered(path)}) != lock["content"]:
            fail("H1005")


def fetched_packages(root: dict, recorded: dict[Identity, dict[str, str]]) -> list[Package]:
    with tempfile.TemporaryDirectory() as clones:
        return Resolver(Path(clones), recorded).resolve(root)


def root_manifest() -> dict:
    """The manifest of the package, which has the main file of its kind (Section 8.9), so no compiler can miss it."""
    manifest = tomllib.loads(Path("huros.toml").read_text(encoding="utf-8"))
    main = "library" if manifest["package"].get("kind") == "library" else "main"
    if not Path(f"source/{main}.huros").is_file():
        raise FileNotFoundError(f"source/{main}.huros")
    return manifest


def report_unchecked() -> None:
    """The unchecked report of Section 8.5, ordered by package, file path and line."""
    root = root_manifest()
    if local_packages(root):
        raise NotImplementedError("the unchecked report of a local package")
    items = []
    for package in fetched_packages(root, recorded_tables()):
        version = package.lock.get("selected", package.lock["commit"])
        for path, content in package.files.items():
            for line, text in enumerate(content.decode().split("\n"), 1):
                if block := UNCHECKED_BLOCK.fullmatch(text):
                    items.append((package.lock["name"], path, line, version, package.lock["content"], block.group(1)))
    for name, path, line, version, content, reason in sorted(items):
        print("\t".join((name, version, path, str(line), "unchecked block", content, reason)))


def fetch(vendor: bool, locked: bool) -> None:
    root = root_manifest()
    recorded = recorded_tables()
    packages = fetched_packages(root, recorded) + local_packages(root)
    verify_fetched(packages, recorded)
    write_lockfile(lockfile_text(packages), locked)
    if vendor:
        write_vendor_folder(packages)


if __name__ == "__main__":
    if any(Path(os.environ["HUROS_CACHE"]).iterdir()):
        raise NotImplementedError("a cache that holds packages")
    if sys.argv[1] == "fetch":
        fetch(vendor="--vendor" in sys.argv, locked="--locked" in sys.argv)
    elif sys.argv[1] == "compile":
        verify_vendor_folder()
    elif sys.argv[1:4] == ["check", "--report", "unchecked"]:
        report_unchecked()
    else:
        raise NotImplementedError(f"huros {sys.argv[1]}")
