"""
What the runner reads in the files that huros compile writes: the symbols in the index of a
static archive, the DWARF version of a Windows executable, and the functions that a
WebAssembly module exports.
"""

from __future__ import annotations

import struct

from commands import CaseFailure

ARCHIVE_MAGIC = b"!<arch>\n"
# The header of an archive's member: its name, times, owners and mode, its size in decimal digits and an end mark.
ARCHIVE_MEMBER = struct.Struct("16s32s10s2s")
ARCHIVE_INDEX_NAME = b"/"
# The index holds the number of its symbols, one offset for each as an integer of the same form, and the names, each ended by a zero byte.
INDEX_INTEGER = struct.Struct(">I")
DEBUG_INFORMATION = b".debug_info"
# In a Windows executable, the offset of this field gives the offset of the signature PE\0\0.
SIGNATURE_OFFSET_FIELD = 0x3C
SIGNATURE = b"PE\0\0"
# The file header after the signature: its section count, the offset and count of its symbols, and the size of the optional header.
FILE_HEADER = struct.Struct("<2xH4xIIH2x")
SYMBOL_LENGTH = 18
# A section's header: its name, or a slash and the offset of its name in the string table, and the size and offset of its bytes.
SECTION_HEADER = struct.Struct("<8s8xII16x")
# A unit's header in the 32-bit format of DWARF begins with the unit's length, and the version follows it.
UNIT_HEADER = struct.Struct("<4xH")
# A WebAssembly module begins with this mark and version; its sections follow, each with its number, its length and its bytes.
MODULE_START = b"\0asm\x01\0\0\0"
EXPORT_SECTION = 7
# What follows the name of an exported function, before the function's number.
FUNCTION_KIND = b"\0"


def archive_symbols(archive: bytes) -> list[str]:
    """The symbols in the index of a static archive, which is its first member in the format of System V."""
    try:
        name, _, size, _ = ARCHIVE_MEMBER.unpack_from(archive, len(ARCHIVE_MAGIC))
        if not archive.startswith(ARCHIVE_MAGIC) or name.rstrip() != ARCHIVE_INDEX_NAME:
            raise CaseFailure("the file is not a static archive that begins with an index of its symbols")
        start = len(ARCHIVE_MAGIC) + ARCHIVE_MEMBER.size
        index = archive[start:start + int(size)]
        (count,) = INDEX_INTEGER.unpack_from(index)
        *symbols, _ = index[INDEX_INTEGER.size * (1 + count):].split(b"\0")
        if len(symbols) < count:
            raise CaseFailure(f"the index of the static archive ends after {len(symbols)} of its {count} symbols")
        return [symbol.decode("utf-8") for symbol in symbols[:count]]
    except (struct.error, ValueError) as error:
        raise CaseFailure(f"the index of the static archive cannot be read: {error}") from error


def executable_section(executable: bytes, name: bytes) -> bytes:
    """The bytes of a section of a Windows executable; a name longer than eight bytes lies in the string table after the symbols."""
    (signature,) = struct.unpack_from("<I", executable, SIGNATURE_OFFSET_FIELD)
    if executable[signature:signature + len(SIGNATURE)] != SIGNATURE:
        raise CaseFailure("the file is not a Windows executable")
    header = signature + len(SIGNATURE)
    sections, symbols, symbol_count, optional_header = FILE_HEADER.unpack_from(executable, header)
    first = header + FILE_HEADER.size + optional_header
    for section in range(first, first + sections * SECTION_HEADER.size, SECTION_HEADER.size):
        found, size, start = SECTION_HEADER.unpack_from(executable, section)
        found = found.rstrip(b"\0")
        if found.startswith(b"/"):
            entry = symbols + symbol_count * SYMBOL_LENGTH + int(found[1:])
            found = executable[entry:executable.index(b"\0", entry)]
        if found == name:
            return executable[start:start + size]
    raise CaseFailure(f"the executable has no section {name.decode()}")


def dwarf_version(executable: bytes) -> int:
    """The DWARF version in the header of the first unit of a Windows executable's debug information."""
    try:
        (version,) = UNIT_HEADER.unpack_from(executable_section(executable, DEBUG_INFORMATION))
        return version
    except (struct.error, ValueError) as error:
        raise CaseFailure(f"the debug information of the executable cannot be read: {error}") from error


class ModuleReader:
    """Reads the parts of a WebAssembly module, or of one of its sections, one after the other."""

    def __init__(self, content: bytes) -> None:
        self.content = content
        self.position = 0

    def at_end(self) -> bool:
        return self.position == len(self.content)

    def take(self, length: int) -> bytes:
        part = self.content[self.position:self.position + length]
        if len(part) < length:
            raise CaseFailure("the WebAssembly module ends inside one of its parts")
        self.position += length
        return part

    def number(self) -> int:
        """An unsigned integer of seven bits in each byte, the lowest first, where the high bit marks every byte but the last."""
        value = shift = 0
        while True:
            (byte,) = self.take(1)
            value |= (byte & 0x7F) << shift
            if byte < 0x80:
                return value
            shift += 7


def exported_functions(module: bytes) -> list[str]:
    """The names under which a WebAssembly module exports functions."""
    if not module.startswith(MODULE_START):
        raise CaseFailure("the file is not a WebAssembly module")
    sections = ModuleReader(module[len(MODULE_START):])
    while not sections.at_end():
        (section,) = sections.take(1)
        content = sections.take(sections.number())
        if section == EXPORT_SECTION:
            return function_names(ModuleReader(content))
    raise CaseFailure("the WebAssembly module exports nothing")


def function_names(exports: ModuleReader) -> list[str]:
    """The names of the functions in a section of exports: their count, and for each its name, its kind and its number."""
    names = []
    for _ in range(exports.number()):
        name, kind, _ = exports.take(exports.number()), exports.take(1), exports.number()
        if kind == FUNCTION_KIND:
            names.append(name)
    try:
        return [name.decode("utf-8") for name in names]
    except UnicodeDecodeError as error:
        raise CaseFailure(f"the exports of the WebAssembly module cannot be read: {error}") from error
