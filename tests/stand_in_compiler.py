"""
Stand-ins for the compiler that the tests of the runner run: Python scripts written into a
temporary folder, so these tests need no Huros compiler.
"""

from __future__ import annotations

import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

from cases import toml_string

HOST = "x86_64-unknown-linux-gnu"


def write_test_toml(directory: Path, fields: dict) -> None:
    lines = []
    for key, value in fields.items():
        if isinstance(value, list):
            rendered = "[" + ", ".join(toml_string(item) for item in value) + "]"
        elif isinstance(value, str):
            rendered = toml_string(value)
        else:
            rendered = str(value)
        lines.append(f"{key} = {rendered}")
    (directory / "test.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_executable(folder: Path, script: str) -> Path:
    """A stand-in compiler: an executable Python script."""
    path = folder / "stand-in-huros"
    path.write_text(f"#!{sys.executable}\n{script}", encoding="utf-8")
    path.chmod(0o755)
    return path


def write_stand_in(folder: Path, body: str) -> Path:
    """A stand-in compiler with this body, which finds the modules os and sys imported."""
    return write_executable(folder, "import os, sys\n" + textwrap.dedent(body))


class StandInCompilerCase(unittest.TestCase):
    """A test of the runner against a stand-in compiler, with a folder of its own."""

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name)

    def tearDown(self):
        self.folder.cleanup()

    def case_directory(self, fields: dict, files: dict[str, str]) -> Path:
        directory = self.root / "case"
        directory.mkdir()
        write_test_toml(directory, fields)
        for relative, content in files.items():
            (directory / relative).parent.mkdir(parents=True, exist_ok=True)
            (directory / relative).write_text(content, encoding="utf-8")
        return directory
