"""Writes and reads a .delta file: what a mod changes in the maps, without any of the maps' own bytes.

The game lays the file over the player's maps as it reads them (port/runtime/delta_file.c). For each map the file has
pieces. A piece is either new bytes or a place in the original map to copy from, such as the old records of a list
that became longer. All numbers are 32-bit and little-endian:

    the mark 'H2DELTA1', the number of maps, the place and length of a JSON text about the mod
    per map: its name (32 bytes), the checksum and length of the original, the length of the new map, the number of
             its first piece and how many it has
    per piece: its place in the new map, its length, its kind (0 new bytes, 1 a copy), and where the bytes stand:
             in this file or in the original map

The pieces of a map are in order and do not overlap. Bytes that no piece gives are those of the original map.
Start at write_delta. apply does what the game does, for the tests.
"""
import json
import struct

MARK = b'H2DELTA1'
HEAD = struct.Struct('<8s3I')
MAP = struct.Struct('<32s5I')
PIECE = struct.Struct('<4I')
CHECKSUM_AT = 0x2d0
NEW, COPY = 0, 1
NEAR = 8  # differences this close together become one piece, as a piece takes 16 bytes itself
BLOCK = 4096


class DeltaError(Exception):
    """A .delta file that cannot be used. The text says why."""


def write_delta(about, maps):
    """Return the bytes of a .delta file. ABOUT is a dictionary of texts about the mod. MAPS has for each changed map
    (name, original bytes, new bytes, [(new place, original place, length)]), the last being the copies."""
    rows, pieces, contents = [], [], bytearray()
    for name, old, new, copies in maps:
        first = len(pieces)
        for place, size, source in pieces_of(old, new, copies):
            if source is None:
                pieces.append([place, size, NEW, len(contents)])
                contents += new[place:place + size]
            else:
                pieces.append([place, size, COPY, source])
        rows.append((name.lower().encode('latin-1'), struct.unpack_from('<I', old, CHECKSUM_AT)[0], len(old), len(new),
                     first, len(pieces) - first))
    text = json.dumps(about, ensure_ascii=False).encode('utf-8')
    text_at = HEAD.size + MAP.size * len(rows) + PIECE.size * len(pieces)
    start = text_at + len(text)
    for piece in pieces:
        piece[3] += start if piece[2] == NEW else 0
    return b''.join([HEAD.pack(MARK, len(rows), text_at, len(text)), *(MAP.pack(*r) for r in rows),
                     *(PIECE.pack(*p) for p in pieces), text, contents])


def pieces_of(old, new, copies=()):
    """Yield (place, length, place in OLD or None) for everything that NEW has beside or instead of OLD's bytes."""
    for at in range(0, min(len(old), len(new)), BLOCK):
        size = min(BLOCK, len(old) - at, len(new) - at)
        if old[at:at + size] != new[at:at + size]:
            yield from ((place, length, None) for place, length in different(old, at, new, at, size))
    at = len(old)
    for place, source, size in sorted(copies):
        if place < at or place + size > len(new):
            raise DeltaError('the copied records overlap')
        yield from added(new, at, place)
        end = place
        for start, length in different(old, source, new, place, size):
            if start > end:
                yield end, start - end, source + end - place
            yield start, length, None
            end = start + length
        if end < place + size:
            yield end, place + size - end, source + end - place
        at = place + size
    yield from added(new, at, len(new))


def added(new, start, end):
    """Yield the pieces between two places after the original's end. The game reads zeros where there is none."""
    for at in range(start, end, BLOCK):
        size = min(BLOCK, end - at)
        if any(new[at:at + size]):
            yield at, size, None


def different(old, old_at, new, new_at, size):
    """Yield (place in NEW, length) for each run of bytes that differs from as many bytes of OLD."""
    start = last = None
    for i in range(size):
        if old[old_at + i] != new[new_at + i]:
            if start is not None and i - last > NEAR:
                yield new_at + start, last - start + 1
                start = None
            start, last = i if start is None else start, i
    if start is not None:
        yield new_at + start, last - start + 1


def read_delta(data):
    """Return (the texts about the mod, {map name: (checksum, old length, new length, pieces)})."""
    try:
        mark, count, text_at, text_size = HEAD.unpack_from(data)
        if mark != MARK:
            raise DeltaError('this is no .delta file')
        maps = {}
        for number in range(count):
            name, checksum, old, new, first, many = MAP.unpack_from(data, HEAD.size + MAP.size * number)
            at = HEAD.size + MAP.size * count + PIECE.size * first
            pieces = [PIECE.unpack_from(data, at + PIECE.size * i) for i in range(many)]
            maps[name.rstrip(b'\0').decode('latin-1')] = checksum, old, new, pieces
        return json.loads(data[text_at:text_at + text_size]), maps
    except (struct.error, ValueError):
        raise DeltaError('this .delta file is damaged') from None


def apply(data, name, old):
    """Return the new map for an original map, or the original if the file does not change it."""
    maps = read_delta(data)[1]
    if name.lower() not in maps:
        return old
    checksum, length, new_length, pieces = maps[name.lower()]
    if (struct.unpack_from('<I', old, CHECKSUM_AT)[0], len(old)) != (checksum, length):
        raise DeltaError(f'the .delta file was made for another version of {name}.map')
    new = bytearray(old[:new_length].ljust(new_length, b'\0'))
    for place, size, kind, source in pieces:
        new[place:place + size] = (old if kind == COPY else data)[source:source + size]
    return bytes(new)
