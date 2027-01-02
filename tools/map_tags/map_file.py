"""Reads where the tags of a Halo 2 (Xbox) map file stand.

Start at MapFile. include/maps/map_tags_and_load_progress.h in the game's source describes the same parts: the header
(s_cache_header), the list of tags after it (s_cache_tags_header) and how an address becomes a place in the file.

Everything in a map file is checked before use, as a file can be cut short or changed.
"""
import struct
import zlib

HEADER_BYTES = 0x800
VERSION = 8
BUILD = '02.09.27.09809'  # the only build whose maps the game loads (src/saves/version_compatibility.cpp)
TAG_MEMORY = 0x80061000  # k_cache_tag_memory_base_address
LENGTH_AT = 8  # the length of the file, in its header
CHECKSUM_AT = 0x2d0
MARK_AT = 0x2d4  # unused in the original maps
TAGS_HEADER = struct.Struct('<IiIiiIi4s')
TAG_ENTRY = struct.Struct('<4sIII')
NONE = 0xffffffff


class MapError(Exception):
    """The file is no map that this tool can read. The text says why."""


class Tag:
    """One tag: its slot in the list, its group such as 'weap', its name, and its bytes' address and length.
    place is where the bytes stand in the file, or None for a tag whose bytes are not in the two tag blocks."""

    def __init__(self, slot, group, datum, name, address, size, place):
        self.slot, self.group, self.datum, self.name = slot, group, datum, name
        self.address, self.size, self.place = address, size, place


def checksum(data):
    """Return the game's checksum of a map's bytes after the header (src/base/checksum_mmx.cpp).
    The bytes' length is a multiple of 16, as the game pads a map to whole sectors of 0x200 bytes."""
    if len(data) % 16:
        raise MapError('the length of the file is not a whole number of sectors')
    # Exclusive-or all 32-bit words by folding one long number in half again and again.
    words = 1
    while words * 4 < len(data):
        words *= 2
    value = int.from_bytes(data, 'little')
    while words > 1:
        words //= 2
        value = (value >> (32 * words)) ^ (value & ((1 << (32 * words)) - 1))
    return value


def seal(data, original):
    """Put the length, the checksum and a mark into the header of a map that was changed from ORIGINAL. The game's
    checksum stays the same if, say, two equal values change alike. By the mark the port tells such maps apart and sees
    that its copy of a map is old (port_copies_compare, port/runtime/map_copies.c). The game itself never looks at it."""
    if len(data) != len(original):
        struct.pack_into('<I', data, LENGTH_AT, len(data))
    content = bytes(data[HEADER_BYTES:])
    struct.pack_into('<I', data, CHECKSUM_AT, checksum(content))
    if data != original:
        struct.pack_into('<I', data, MARK_AT, zlib.crc32(content) or 1)


class MapFile:
    """The bytes of a map file (data), the tags in it (tags) and its words (words: {number in a tag: word})."""

    def __init__(self, data):
        self.data = data
        if len(data) < HEADER_BYTES or data[:4] != b'daeh' or data[0x7fc:0x800] != b'toof':
            raise MapError('this is not a Halo 2 map file')
        version, length = struct.unpack_from('<iI', data, 4)
        self.build = self._text(0x120, 0x140)
        if version != VERSION or self.build != BUILD:
            raise MapError(f'this map is for another version of the game (build {self.build!r}, not {BUILD})')
        if length != len(data):
            raise MapError(f'the file has {len(data)} bytes, but its header says {length}')
        self.place, self.first, self.second, self.memory = struct.unpack_from('<4I', data, 0x10)
        if self.first + self.second > self.memory or self.place + self.first + self.second > len(data):
            raise MapError('the blocks of tags do not fit into the file')
        self.stored_checksum = struct.unpack_from('<I', data, CHECKSUM_AT)[0]
        self.tags = self._read_tags()
        self.words = self._read_words()

    def _text(self, start, end):
        return self.data[start:end].split(b'\0')[0].decode('latin-1')

    def place_of(self, address, size):
        """Return where SIZE bytes at ADDRESS in the game's memory stand in the file, or None if they are not there."""
        offset, second_at = address - TAG_MEMORY, self.memory - self.second
        if offset < 0 or size < 0:
            return None
        if offset + size <= self.first:
            return self.place + offset
        if offset >= second_at and offset + size <= self.memory:
            return self.place + self.first + offset - second_at
        return None

    def bytes_at(self, address, size):
        """Return SIZE bytes at ADDRESS in the game's memory, or None if the blocks lack them."""
        place = self.place_of(address, size)
        return None if place is None else self.data[place:place + size]

    def _names(self, count):
        """Return the names of the tags in order. The header has the number, place and length of their list."""
        number, names_at, length, places_at = struct.unpack_from('<4I', self.data, 0x2c0)
        if number != count or names_at + length > len(self.data) or places_at + 4 * number > len(self.data):
            raise MapError('the list of tag names does not fit the tags')
        names = []
        for start in struct.unpack_from(f'<{number}i', self.data, places_at):
            end = self.data.find(b'\0', names_at + start, names_at + length) if 0 <= start < length else -1
            names.append(self.data[names_at + start:end].decode('latin-1') if end >= 0 else '')
        return names

    def _read_words(self):
        """Return the map's words, such as names of markers and messages. Tags refer to a word by a number: the place
        in this map's list, with the word's length in the highest byte."""
        count, length, places_at, texts_at = struct.unpack_from('<4I', self.data, 0x164)
        if places_at + 4 * count > len(self.data) or texts_at + length > len(self.data) or count > 0xffff:
            raise MapError('the list of words does not fit into the file')
        words = {}
        for index, start in enumerate(struct.unpack_from(f'<{count}i', self.data, places_at)):
            end = self.data.find(b'\0', texts_at + start, texts_at + length) if 0 <= start < length else -1
            if 0 <= end - texts_at - start <= 0xff:
                word = self.data[texts_at + start:end].decode('latin-1')
                words[len(word) << 24 | index] = word
        return words

    def _read_tags(self):
        at = self.place_of(TAG_MEMORY, TAGS_HEADER.size)
        if at is None:
            raise MapError('the map has no tags')
        _, _, entries, _, _, _, count, mark = TAGS_HEADER.unpack_from(self.data, at)
        entries_at = self.place_of(entries, count * TAG_ENTRY.size) if 0 < count <= 0x7fff else None
        if mark != b'sgat' or entries_at is None:
            raise MapError('the list of tags is damaged')
        names, tags = self._names(count), []
        for slot in range(count):
            group, datum, address, size = TAG_ENTRY.unpack_from(self.data, entries_at + slot * TAG_ENTRY.size)
            if datum == NONE:
                continue
            if datum & 0xffff != slot:
                raise MapError(f'tag {slot} has the number of another tag')
            place = self.place_of(address, size) if address and size else None
            tags.append(Tag(slot, group[::-1].decode('latin-1'), datum, names[slot], address, size, place))
        return tags


class NewRoom:
    """Room for new records at the end of a map's tag memory. The game reserves as much as the header says."""

    def __init__(self, found):
        self.found, self.start, self.data, self.users = found, TAG_MEMORY + found.memory, bytearray(), None
        self.tag = None  # the slot of the tag that changes now
        self.copies = []  # (place in the new map, place in the original, length) of records copied from the original

    def is_shared(self, address):
        """Return whether a tag other than the current one has ADDRESS in its bytes, such as that of a shared list."""
        if self.users is None:
            self.users = {}
            for tag in self.found.tags:
                if tag.place is not None:
                    content = self.found.data[tag.place:tag.place + tag.size // 4 * 4]
                    for number in set(struct.unpack(f'<{len(content) // 4}I', content)):
                        if self.found.place_of(number, 1):
                            self.users.setdefault(number, set()).add(tag.slot)
        return bool(self.users.get(address, set()) - {self.tag})

    def add(self, size):
        address = self.start + len(self.data)
        self.data += bytes(size + -size % 16)
        return address

    def copied(self, address, original, size):
        """Note that SIZE bytes at ADDRESS come from the address ORIGINAL, so that a .delta need not hold them."""
        place = self.found.place_of(original, size)
        if place is not None:
            self.copies.append((len(self.found.data) + address - self.start, place, size))

    def put(self, address, content):
        at = address - self.start
        self.data[at:at + len(content)] = content

    def put_into(self, data):
        """Make the second block of tags longer. It is the last part of a map, so nothing else moves."""
        if not self.data:
            return
        found = self.found
        if found.place + found.first + found.second != len(data):
            raise MapError('the tags are not at the end of this map, so it has no room for new records')
        self.data += bytes(-len(self.data) % 0x1000)
        data += self.data
        struct.pack_into('<2I', data, 0x18, found.second + len(self.data), found.memory + len(self.data))
