"""Turns the pictures (bitm tags) of a map into PNG files.

Start at pictures_of, which gives the pixels of one tag. include/rendering/bitmap_sequences.h in the game's source
describes a picture (s_bitmap_element) and the formats, and src/rendering/bitmap_pixels.cpp reads the same pixels.
Pixels come out as rows of red, green, blue and alpha bytes.
"""
import pathlib
import re
import struct
import zlib

ELEMENT = struct.Struct('<hhbBhhH')  # width, height, depth, flags, type, format, flags
ELEMENT_BYTES, ELEMENTS_AT = 0x74, 0x44
PLACE_AT, SIZE_AT = 0x1c, 0x34
LINEAR = 0x10
FLAT, VOLUME, CUBE = 0, 1, 2
NONE = 0xffffffff
# The top two bits of a place say which file has the bytes.
FILES = [None, 'mainmenu.map', 'shared.map', 'single_player_shared.map']
DXT = {14: 8, 15: 16, 16: 16}  # bytes of a block of 4 by 4 pixels
NORMALS = 17
ROOT = pathlib.Path(__file__).resolve().parents[2]


class PictureError(Exception):
    """A picture that this tool cannot read. The text says why."""


def _bits(value, at, count):
    """Return COUNT bits of VALUE stretched to the range 0 to 255."""
    top = (1 << count) - 1
    return ((value >> at & top) * 255 + top // 2) // top


def _color(alpha, red, green, blue):
    """Return a reader for 16-bit pixels. Each argument is (first bit, number of bits), or None for full alpha."""
    return lambda v: bytes((_bits(v, *red), _bits(v, *green), _bits(v, *blue), _bits(v, *alpha) if alpha else 255))


def _signed(value):
    return (value & 0xff) ^ 0x80


# Format: (bytes of a pixel, the pixel's number to its four bytes)
PLAIN = {
    0: (1, lambda v: bytes((255, 255, 255, v))),
    1: (1, lambda v: bytes((v, v, v, 255))),
    2: (1, lambda v: bytes((v, v, v, v))),
    3: (2, lambda v: bytes((v & 255, v & 255, v & 255, v >> 8))),
    6: (2, _color(None, (11, 5), (5, 6), (0, 5))),
    8: (2, _color((15, 1), (10, 5), (5, 5), (0, 5))),
    9: (2, _color((12, 4), (8, 4), (4, 4), (0, 4))),
    10: (4, lambda v: bytes((v >> 16 & 255, v >> 8 & 255, v & 255, 255))),
    11: (4, lambda v: bytes((v >> 16 & 255, v >> 8 & 255, v & 255, v >> 24))),
    18: (1, lambda v: bytes((v, v, v, 255))),  # its colors are in another tag, so this shows the numbers as grays
    22: (2, lambda v: bytes((_signed(v), _signed(v >> 8), 255, 255))),
}


def normal_colors():
    """Return the game's fixed colors for bump maps, which the source has as a table."""
    text = (ROOT / 'src' / 'rendering' / 'bitmap_pixels.cpp').read_text(encoding='utf-8')
    table = re.search(r'g_bitmap_normal_palette_table\[\w+\] =\s*\{(.*?)\};', text, re.S).group(1)
    return [PLAIN[11][1](int(number, 16)) for number in re.findall(r'0x[0-9a-f]+', table)]


def _from_dxt(data, width, height, form):
    """Return the pixels of blocks of 4 by 4 pixels."""
    size, known, across = DXT[form], {}, max(1, (width + 3) // 4)
    rows = [[] for _ in range(max(4, height))]
    for down in range(max(1, (height + 3) // 4)):
        for block in range(across):
            at = (down * across + block) * size
            raw = data[at:at + size]
            four = known.get(raw)
            if four is None:
                four = known[raw] = _block(raw, form)
            for line in range(4):
                rows[down * 4 + line].append(four[line])
    return b''.join(b''.join(row)[:width * 4] for row in rows[:height])


def _block(raw, form):
    """Return the four rows of one block."""
    first, second, picks = struct.unpack('<HHI', raw[-8:])
    one, two = PLAIN[6][1](first)[:3], PLAIN[6][1](second)[:3]
    if form != 14 or first > second:
        colors = [one, two, bytes((2 * a + b) // 3 for a, b in zip(one, two)),
                  bytes((a + 2 * b) // 3 for a, b in zip(one, two))]
        alphas = [255] * 16
    else:
        colors = [one, two, bytes((a + b) // 2 for a, b in zip(one, two)), bytes(3)]
        alphas = [0 if picks >> 2 * i & 3 == 3 else 255 for i in range(16)]
    if form == 15:
        bits = int.from_bytes(raw[:8], 'little')
        alphas = [(bits >> 4 * i & 15) * 17 for i in range(16)]
    elif form == 16:
        high, low, bits = raw[0], raw[1], int.from_bytes(raw[2:8], 'little')
        if high > low:
            steps = [high, low] + [((7 - i) * high + i * low) // 7 for i in range(1, 7)]
        else:
            steps = [high, low] + [((5 - i) * high + i * low) // 5 for i in range(1, 5)] + [0, 255]
        alphas = [steps[bits >> 3 * i & 7] for i in range(16)]
    pixels = [colors[picks >> 2 * i & 3] + bytes((alphas[i],)) for i in range(16)]
    return [b''.join(pixels[i:i + 4]) for i in range(0, 16, 4)]


def _swizzled_places(width, height):
    """Return the place of each pixel, row by row, where the bits of column and row alternate until the shorter side
    runs out (bitmap_get_swizzled_offsets in the source)."""
    columns, rows, bit, out = [0] * width, [0] * height, 0, 1
    while 1 << bit < max(width, height):
        for side, places in ((width, columns), (height, rows)):
            if 1 << bit < side:
                for i in range(side):
                    places[i] |= (i >> bit & 1) * out
                out <<= 1
        bit += 1
    return [row | column for row in rows for column in columns]


def _from_plain(data, width, height, form, linear):
    size, read = PLAIN.get(form) or (1, normal_colors().__getitem__)
    if linear:
        pitch = (width * size + 63) // 64 * 64
        data = b''.join(data[row * pitch:row * pitch + width * size] for row in range(height))
    values = struct.unpack_from(f'<{width * height}{" BH I"[size]}', data)
    known = {v: read(v) for v in set(values)}
    if linear:
        return b''.join([known[v] for v in values])
    return b''.join([known[values[place]] for place in _swizzled_places(width, height)])


def pictures_of(found, tag, files):
    """Yield (ending of the name, width, height, pixels) for each picture of a bitm tag, or (ending, 0, 0, why not).
    files returns the bytes of the map file with a name, or None."""
    count, address = struct.unpack_from('<iI', found.data, tag.place + ELEMENTS_AT)
    elements = found.bytes_at(address, count * ELEMENT_BYTES) if count > 0 else b''
    if elements is None:
        raise PictureError('the list of pictures is outside the tag')
    for number in range(len(elements) // ELEMENT_BYTES):
        ending = f'_{number:03}' if count > 1 else ''
        element = elements[number * ELEMENT_BYTES:][:ELEMENT_BYTES]
        width, height, _, _, kind, form, flags = ELEMENT.unpack_from(element, 4)
        try:
            data = _largest(found, element, files)
            faces = 6 if kind == CUBE else 1
            needed = _bytes_needed(width, height, kind, form, flags)
            for face in range(faces):
                part = data[face * (len(data) // faces):][:len(data) // faces]
                if len(part) < needed:
                    raise PictureError('there are fewer bytes than the picture needs')
                pixels = _from_dxt(part, width, height, form) if form in DXT else \
                    _from_plain(part, width, height, form, flags & LINEAR)
                yield ending + (f'_side{face}' if faces > 1 else ''), width, height, pixels
        except PictureError as error:
            yield ending, 0, 0, str(error)


def _bytes_needed(width, height, kind, form, flags):
    """Return the bytes of the picture at full size. Everything is checked here, as a map can be damaged."""
    if kind not in (FLAT, CUBE):
        raise PictureError('it has several layers, which this tool cannot show yet')
    if not (0 < width <= 4096 and 0 < height <= 4096):
        raise PictureError(f'its size is {width} by {height}')
    if form in DXT:
        return ((width + 3) // 4) * ((height + 3) // 4) * DXT[form]
    if form not in PLAIN and form != NORMALS:
        raise PictureError(f'this tool does not know its format, number {form}')
    size = PLAIN[form][0] if form in PLAIN else 1
    if flags & LINEAR:
        return (width * size + 63) // 64 * 64 * (height - 1) + width * size
    if width & (width - 1) or height & (height - 1):
        raise PictureError(f'a size of {width} by {height} does not fit its order of pixels')
    return width * height * size


def _largest(found, element, files):
    """Return the bytes of a picture at full size, from the map or the shared file that has them."""
    place, size = struct.unpack_from('<I', element, PLACE_AT)[0], struct.unpack_from('<i', element, SIZE_AT)[0]
    if place == NONE or size <= 0:
        raise PictureError('the map has no pixels for it')
    name = FILES[place >> 30]
    data = files(name) if name else found.data
    if data is None:
        raise PictureError(f'its pixels are in {name}')
    place &= 0x3fffffff
    if place + size > len(data):
        raise PictureError('its pixels are outside the file')
    return data[place:place + size]


def as_png(width, height, pixels):
    """Return a PNG file with red, green, blue and alpha."""
    def chunk(name, content):
        return struct.pack('>I', len(content)) + name + content + struct.pack('>I', zlib.crc32(name + content))
    rows = b''.join(b'\0' + pixels[i:i + width * 4] for i in range(0, len(pixels), width * 4))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(rows, 6)) + chunk(b'IEND', b''))
