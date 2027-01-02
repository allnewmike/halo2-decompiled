"""Reads and writes PNG files as rows of red, green, blue and alpha bytes, with nothing but Python's own library.

Reads 8-bit files without interlacing, which is what picture editors write by default.
"""
import struct
import zlib

MARK = b'\x89PNG\r\n\x1a\n'
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}  # by the file's color type
LARGEST = 4096


class PngError(Exception):
    """The file is no PNG file that this tool can read. The text says why."""


def as_png(width, height, pixels):
    """Return a PNG file with red, green, blue and alpha."""
    def chunk(name, content):
        return struct.pack('>I', len(content)) + name + content + struct.pack('>I', zlib.crc32(name + content))
    rows = b''.join(b'\0' + pixels[i:i + width * 4] for i in range(0, len(pixels), width * 4))
    return (MARK + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(rows, 6)) + chunk(b'IEND', b''))


def read_png(data):
    """Return (width, height, pixels)."""
    parts = _chunks(data)
    if len(parts.get(b'IHDR', b'')) != 13 or b'IDAT' not in parts:
        raise PngError('this is not a PNG file')
    width, height, depth, kind, _, _, interlaced = struct.unpack('>IIBBBBB', parts[b'IHDR'])
    if depth != 8 or kind not in CHANNELS or interlaced:
        raise PngError('save it as an 8-bit PNG without interlacing')
    if not (0 < width <= LARGEST and 0 < height <= LARGEST):
        raise PngError(f'its size is {width} by {height}')
    size = CHANNELS[kind]
    wanted = height * (width * size + 1)
    try:
        rows = zlib.decompressobj().decompress(parts[b'IDAT'], wanted)
    except zlib.error:
        rows = b''
    if len(rows) != wanted:
        raise PngError('the file is damaged')
    plain = _without_filters(rows, width * size, height, size)
    return width, height, _four_channels(plain, kind, parts.get(b'PLTE', b''), parts.get(b'tRNS', b''))


def _chunks(data):
    """Return {name: content}, with the contents of chunks of one name joined."""
    if data[:8] != MARK:
        raise PngError('this is not a PNG file')
    parts, at = {}, 8
    while at + 12 <= len(data):
        length, name = struct.unpack_from('>I4s', data, at)
        parts.setdefault(name, []).append(data[at + 8:at + 8 + length])
        at += 12 + length
    return {name: b''.join(content) for name, content in parts.items()}


def _without_filters(rows, pitch, height, size):
    """Undo the filter of each row, which stores a byte as its difference from bytes to the left and above."""
    done, above = [], bytearray(pitch)
    for number in range(height):
        start = number * (pitch + 1)
        kind, row = rows[start], bytearray(rows[start + 1:start + 1 + pitch])
        if kind == 1:
            for i in range(size, pitch):
                row[i] = row[i] + row[i - size] & 255
        elif kind == 2:
            row = bytearray([a + b & 255 for a, b in zip(row, above)])
        elif kind == 3:
            for i in range(pitch):
                row[i] = row[i] + ((row[i - size] if i >= size else 0) + above[i]) // 2 & 255
        elif kind == 4:
            for i in range(pitch):
                left, corner = (row[i - size], above[i - size]) if i >= size else (0, 0)
                up = above[i]
                to_left, to_up, to_corner = abs(up - corner), abs(left - corner), abs(left + up - 2 * corner)
                near = left if to_left <= to_up and to_left <= to_corner else up if to_up <= to_corner else corner
                row[i] = row[i] + near & 255
        elif kind:
            raise PngError('the file is damaged')
        done.append(row)
        above = row
    return b''.join(done)


def _four_channels(plain, kind, palette, clear):
    if kind == 6:
        return plain
    if kind == 3:
        if plain and max(plain) * 3 + 3 > len(palette):
            raise PngError('the file is damaged')
        alphas = clear.ljust(256, b'\xff')
        colors = [palette[i * 3:i * 3 + 3] + alphas[i:i + 1] for i in range(len(palette) // 3)]
        return b''.join([colors[i] for i in plain])
    if clear:
        raise PngError('save it with a full alpha channel')
    size = CHANNELS[kind]
    result = bytearray(b'\xff') * (len(plain) // size * 4)
    for channel in range(3):
        result[channel::4] = plain[channel if kind == 2 else 0::size]
    if kind == 4:
        result[3::4] = plain[1::2]
    return bytes(result)
