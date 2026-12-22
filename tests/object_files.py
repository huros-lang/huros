"""
What the runner reads in the files that huros compile writes: the symbols in the index of a
static archive, and the DWARF version of a Windows executable.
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
