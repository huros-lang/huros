"""
The toolchain cases of the conformance suite: the vectors of Sections 8.5 and 8.9 to 8.12,
and the packages of tests/curated.toml that a procedure of decision 0008 checks.
"""

from __future__ import annotations

import tomllib

from cases import CURATED_BASE_FIELDS, PACKAGE, GenerationError, Milestone, TestCase, curated_base, refuse_unread_fields
from command_cases import (
    OUTPUT_PROPERTIES, accepted_targets, command_status_expectations, compile_output_expectations, foreign_program_expectations,
    reproducible_output_expectations, targets_list_expectations, unchecked_report_expectations,
)
from dependency_cases import audit_expectations, fetch_expectations
from packages import content_hash
from specification import Block, parse_program

CONTENT_HASH_VECTOR = {
    "huros.toml": '[package]\nname = "hello"\nversion = "1.0.0"\n',
    "source/main.huros": 'function main()\n    print("hello")\n',
}
"""The files of the content-hash test vector, which Section 8.11 describes in prose."""
PACKAGE_FIELDS = {*CURATED_BASE_FIELDS, "target", "procedure", "files"}
PROCEDURE_FIELDS = {
    "manifest-reads": set(),
    "package-run": {"profile", "stdout"},
    "command-statuses": {"command-statuses", "standard-input"},
    "compile-output": {"profile", "output", *OUTPUT_PROPERTIES},
    "reproducible-output": {"profile", "output"},
    "foreign-program": {"profile", "output", "foreign-program", "stdout"},
    "targets-list": {"targets"},
    "unchecked-report": {"unchecked-lines"},
    "fetch": {
        "lock", "code", "fetch-options", "fetch-status", "vendored", "unchecked", "symbolic-links", "undecodable-paths", "executable-files",
    },
    "audit": {"dependency", "unchecked"},
}
"""The fields that the entry of a package may give for each procedure, beside those of PACKAGE_FIELDS."""
EXPECTATIONS = {
    "command-statuses": command_status_expectations,
    "compile-output": compile_output_expectations,
    "reproducible-output": reproducible_output_expectations,
    "foreign-program": foreign_program_expectations,
    "targets-list": targets_list_expectations,
    "unchecked-report": unchecked_report_expectations,
    "fetch": fetch_expectations,
    "audit": audit_expectations,
}
"""What checks the fields of a procedure and sets them in its case; the other procedures take them as they are."""


def content_hash_case(entry: dict) -> TestCase:
    refuse_unread_fields("curated case content-hash-vector", entry, {*CURATED_BASE_FIELDS, "content-hash"}, "the vector of Section 8.11")
    computed = content_hash({path: content.encode("utf-8") for path, content in CONTENT_HASH_VECTOR.items()})
    if computed != entry["content-hash"]:
        raise GenerationError(f"the content hash of the vector is {computed}, Section 8.11 says {entry['content-hash']}")
    case = curated_base(entry)
    case.hold_package(CONTENT_HASH_VECTOR)
    case.extra["content-hash"] = computed
    case.extra["procedure"] = "content-hash"
    return case


def lockfile_case(blocks: list[Block]) -> TestCase:
    lock = [block for block in blocks if block.language == "lock"]
    if len(lock) != 1:
        raise GenerationError(f"expected one lockfile sample, found {len(lock)}")
    text = lock[0].code
    keys = [[entry.get(name, "").encode("utf-8") for name in ("source", "directory", "line")] for entry in tomllib.loads(text)["package"]]
    if keys != sorted(keys):
        raise GenerationError("the lockfile sample of Section 8.12 is not in the canonical order")
    return TestCase(
        identifier="lockfile-canonical",
        category="toolchain",
        kind="toolchain",
        milestone=Milestone.TOOLCHAIN,
        title="The canonical text of the lockfile of Section 8.12",
        origin=f"documentation/specification/source/chapters/{lock[0].chapter}:{lock[0].line}",
        section=lock[0].section,
        files={"huros.lock": text},
        source="huros.lock",
        extra={"procedure": "lockfile-canonical"},
    )


def manifest_case(entry: dict, blocks: list[Block]) -> TestCase:
    """The package whose manifest is the annotated one of Section 8.9, with the files of the entry that this manifest needs."""
    manifest = [block for block in blocks if block.language == "toml"]
    if len(manifest) != 1:
        raise GenerationError(f"expected one manifest sample, found {len(manifest)}")
    files = {"package/huros.toml": manifest[0].code, **entry["files"]}
    if len(files) != len(entry["files"]) + 1:
        raise GenerationError(f"curated case {entry['id']} gives the manifest that Section 8.9 gives")
    return curated_package_case({**entry, "files": files})


def targets_list_case(entry: dict, data: dict) -> TestCase:
    """The package in which huros targets lists every target identifier of the matrix."""
    if "targets" in entry:
        raise GenerationError(f"curated case {entry['id']} gives the target identifiers that Section 8.10 gives")
    return curated_package_case({**entry, "targets": accepted_targets(data)})


def report_checks_case(entry: dict, blocks: list[Block], cases: list[TestCase]) -> TestCase:
    refuse_unread_fields("curated case report-checks", entry, {*CURATED_BASE_FIELDS, "manifest", "library", "parse"}, "the report of Section 8.5")
    forbid = next((case for case in cases if case.identifier == "example-forbid-1"), None)
    if forbid is None:
        raise GenerationError("the rejected sample of Section 5.12 that report-checks uses is missing")
    increases = forbid.files[forbid.source]
    first, rest = increases.split("\n", 1)
    if first != "pragma checks forbid bounds":
        raise GenerationError("the sample of example-forbid no longer starts with its pragma line")
    outputs = [
        following for index, block in enumerate(blocks) if block.language == "console" and "--report checks" in block.code
        for following in blocks[index + 1:index + 2] if following.language == "output"
    ]
    if len(outputs) != 1:
        raise GenerationError("expected one output block after the huros check --report checks command")
    parse = entry["parse"]
    from_line_41 = parse.split("\n")[40:]
    if not from_line_41 or from_line_41[0].find("count + width") != 19:
        raise GenerationError("parse.huros must have count + width at line 41, column 20")
    for name, text in (("increases.huros", rest), ("parse.huros", parse), ("library.huros", entry["library"])):
        parse_program(f"report-checks: {name}", text)
    case = curated_base(entry)
    case.hold_package({
        "huros.toml": entry["manifest"].lstrip("\n"),
        "source/library.huros": entry["library"].lstrip("\n"),
        "source/increases.huros": rest,
        "source/parse.huros": parse.lstrip("\n"),
    })
    case.stdout = outputs[0].code
    case.extra["procedure"] = "report-checks"
    return case


def curated_package_case(entry: dict) -> TestCase:
    """
    A toolchain case of packages whose files the entry gives, under the case's directory,
    checked by a procedure of decision 0008 on the package in the folder package.
    """
    case = curated_base(entry)
    case.source = PACKAGE
    case.target = entry.get("target", "")
    procedure = entry["procedure"]
    if procedure not in PROCEDURE_FIELDS:
        raise GenerationError(f"curated case {entry['id']} names the procedure {procedure}, which decision 0008 does not have")
    refuse_unread_fields(f"curated case {entry['id']}", entry, PACKAGE_FIELDS | PROCEDURE_FIELDS[procedure], f"the procedure {procedure}")
    if "package/huros.toml" not in entry["files"]:
        raise GenerationError(f"curated case {entry['id']} has no manifest package/huros.toml")
    for relative, content in entry["files"].items():
        content = content.lstrip("\n")
        if relative.endswith(".huros"):
            parse_program(f"curated case {entry['id']}", content)
        case.files[relative] = content
    case.extra["procedure"] = procedure
    if "profile" in entry:
        case.extra["profile"] = entry["profile"]
    if "stdout" in entry:
        case.stdout = entry["stdout"]
    if procedure in EXPECTATIONS:
        EXPECTATIONS[procedure](entry, case)
    return case
