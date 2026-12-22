"""
The git commands of the conformance suite, and the git configuration that they and the git
commands of the compiler under test see. Nothing of it comes from the user or the system, so
no case depends on the machine that runs it (decision 0008).
"""

from __future__ import annotations

import os
from pathlib import Path

from commands import COMPILE_TIMEOUT_SECONDS, decode, execute, expect_status

# Every variable that changes what git does, such as GIT_DIR and GIT_CONFIG_COUNT, begins with this.
GIT_VARIABLE_PREFIX = "GIT_"
NOTHING_FROM_THE_MACHINE = {
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_SYSTEM": os.devnull,
    "GIT_ATTR_NOSYSTEM": "1",
    "GIT_TEMPLATE_DIR": "",
}
"""
The variables that keep git from reading the configuration of the user and the system, the
attributes of the system, and the files, such as hooks, that git init copies into a new
repository.
"""
NO_FILES_OF_THE_USER = {"core.excludesFile": os.devnull, "core.attributesFile": os.devnull}
"""The settings for which git reads a file in the user's folder even when no configuration names one."""
SUITE_SETTINGS = {"user.name": "Huros conformance suite", "user.email": "suite@huros.invalid", "init.defaultBranch": "main"}
"""
The settings of the suite's own commands. The content hash covers the files alone (Section
8.11), so neither the identity nor the time of a commit changes the result of a case.
"""


def git_environment(environment: dict[str, str], settings: dict[str, str]) -> dict[str, str]:
    """An environment in which git has these settings and no other that the given environment or the machine makes."""
    kept = {name: value for name, value in environment.items() if not name.startswith(GIT_VARIABLE_PREFIX)}
    given = {**NO_FILES_OF_THE_USER, **settings}
    configuration = {"GIT_CONFIG_COUNT": str(len(given))}
    for index, (key, value) in enumerate(given.items()):
        configuration[f"GIT_CONFIG_KEY_{index}"] = key
        configuration[f"GIT_CONFIG_VALUE_{index}"] = value
    return {**kept, **NOTHING_FROM_THE_MACHINE, **configuration}


def git_bytes(arguments: list[str], cwd: Path, standard_input: bytes | None = None) -> bytes:
    environment = git_environment(dict(os.environ), SUITE_SETTINGS)
    result = execute(["git", *arguments], cwd, COMPILE_TIMEOUT_SECONDS, environment, standard_input)
    expect_status(result, f"git {arguments[0]}", 0)
    return result.stdout


def git(arguments: list[str], cwd: Path, standard_input: bytes | None = None) -> str:
    return decode(git_bytes(arguments, cwd, standard_input), "git output").strip()
