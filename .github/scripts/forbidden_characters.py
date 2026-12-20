"""
Fails when a file of the repository holds the em dash character, U+2014, which the project's
writing rules forbid everywhere. Every file that git tracks, or would track, is read as bytes,
except PDF files, whose text is compressed.

Usage, from the repository root:
    python3 .github/scripts/forbidden_characters.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

FORBIDDEN_CHARACTERS = {"\u2014": "em dash"}
SKIPPED_SUFFIXES = (".pdf",)


def repository_files() -> list[Path]:
    listed = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"], capture_output=True, check=True,
    ).stdout
    return [Path(name) for name in listed.decode("utf-8", errors="surrogateescape").split("\0") if name]


def occurrences(path: Path) -> list[str]:
    """Each place of a forbidden character in the file, as PATH:LINE: what."""
    data = path.read_bytes()
    found = []
    for character, name in FORBIDDEN_CHARACTERS.items():
        encoded = character.encode("utf-8")
        index = data.find(encoded)
        while index >= 0:
            found.append(f"{path}:{data.count(b'\n', 0, index) + 1}: the {name} character U+{ord(character):04X}")
            index = data.find(encoded, index + len(encoded))
    return found


def main() -> int:
    found = []
    files = [path for path in repository_files() if path.suffix not in SKIPPED_SUFFIXES and path.is_file()]
    for path in files:
        found.extend(occurrences(path))
    for line in found:
        print(line, file=sys.stderr)
    print(f"{len(found)} forbidden characters in {len(files)} files")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
