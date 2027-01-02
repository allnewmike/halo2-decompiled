"""Turns changed pictures back into the game's formats and puts them into a map.

Start at replace_picture. A picture's place in the map leads to three runs of bytes, for the full, half and quarter
size. Each run also has all the smaller sizes after it. The new runs go to the end of the map, as the old ones are
often in a shared file that other maps use. One more copy of 8 by 8 pixels or so stays in the map for pictures that
are far away or not loaded yet (texture_cache_bitmap_build_texture in the source).
"""
import struct

from pictures import (CUBE, DXT, ELEMENT, ELEMENT_BYTES, ELEMENTS_AT, LINEAR, NONE, NORMALS, PLACE_AT, PLAIN, SIZE_AT,
                      PictureError, _bits, _bytes_needed, _swizzled_places, normal_colors)

SMALL_AT = 0x60  # place among the map's small copies, bytes, format, width and height
SMALL_COPIES_AT = 0x158  # in the header of the map: where they are, and their length
SECTOR = 0x200


def replace_picture(data, found, tag, number, width, height, pixels):
    """Change the picture NUMBER of a bitm tag in DATA, the bytearray of a whole map."""
    count, address = struct.unpack_from('<iI', found.data, tag.place + ELEMENTS_AT)
    at = found.place_of(address, count * ELEMENT_BYTES) if 0 <= number < count else None
    if at is None:
        raise PictureError('the map has no such picture')
    at += number * ELEMENT_BYTES
    old_width, old_height, _, _, kind, form, flags = ELEMENT.unpack_from(data, at + 4)
    if kind == CUBE:
        raise PictureError('this tool cannot change a cube of reflections yet')
    if form == 18:
        raise PictureError('this tool cannot change baked light yet')
    _bytes_needed(old_width, old_height, kind, form, flags)
    if (width, height) != (old_width, old_height):
        raise PictureError(f'it must stay {old_width} by {old_height} pixels, not {width} by {height}')
    sizes = struct.unpack_from('<3i', data, at + SIZE_AT)
    places = struct.unpack_from('<3I', data, at + PLACE_AT)
    chain = [(width, height, pixels)]
    while chain[-1][0] > 1 or chain[-1][1] > 1:
        chain.append(_half(*chain[-1]))
    packed = {}
    for level in range(3):
        if places[level] == NONE or sizes[level] <= 0:
            continue
        run = b''
        for step in range(level, len(chain)):
            if step not in packed:
                packed[step] = encode(*chain[step], form, flags & LINEAR)
            if len(run) + len(packed[step]) > sizes[level]:
                break  # the game's picture has fewer sizes
            run += packed[step]
        struct.pack_into('<I', data, at + PLACE_AT + 4 * level, len(data))
        data += run.ljust((sizes[level] + SECTOR - 1) // SECTOR * SECTOR, b'\0')
    _replace_small_copy(data, at, chain)


def _replace_small_copy(data, at, chain):
    place, size, form, width, height = struct.unpack_from('<IiHHH', data, at + SMALL_AT)
    start, length = struct.unpack_from('<2I', data, SMALL_COPIES_AT)
    for picture in chain:
        if size > 0 and picture[:2] == (width, height) and (form in DXT or form in PLAIN or form == NORMALS):
            small = encode(*picture, form, 0)
            if len(small) <= size and place + size <= length:
                data[start + place:start + place + len(small)] = small


def _half(width, height, pixels):
    """Return the picture at half the size. Each pixel is the mean of up to four."""
    across, down = max(1, width // 2), max(1, height // 2)
    result = bytearray(across * down * 4)
    right, below = (4 if width > 1 else 0), (width * 4 if height > 1 else 0)
    at = 0
    for y in range(down):
        row = y * 2 * width * 4 if height > 1 else 0
        for i in range(row, row + across * (8 if width > 1 else 4), 8 if width > 1 else 4):
            for c in range(i, i + 4):
                result[at] = (pixels[c] + pixels[c + right] + pixels[c + below] + pixels[c + right + below] + 2) // 4
                at += 1
    return across, down, bytes(result)


def encode(width, height, pixels, form, linear):
    """Return the bytes of one size of a picture in one of the game's formats."""
    if form in DXT:
        return _to_dxt(width, height, pixels, form)
    size, number = _numbers(form)
    known, values = {}, []
    for i in range(0, width * height * 4, 4):
        pixel = pixels[i:i + 4]
        if pixel not in known:
            known[pixel] = number(pixel)
        values.append(known[pixel])
    if not linear:
        ordered = [0] * len(values)
        for place, value in zip(_swizzled_places(width, height), values):
            ordered[place] = value
        values = ordered
    packed = struct.pack(f'<{len(values)}{" BH I"[size]}', *values)
    if linear:
        pitch, row = (width * size + 63) // 64 * 64, width * size
        packed = b''.join(packed[i:i + row].ljust(pitch, b'\0') for i in range(0, len(packed), row))
    return packed


def _numbers(form):
    """Return (bytes of a pixel, a function from its red, green, blue and alpha to its number)."""
    def fields(*parts):  # each is (channel, first bit, number of bits)
        return lambda p: sum((p[c] * ((1 << n) - 1) + 127) // 255 << at for c, at, n in parts)
    if form == NORMALS:
        colors = normal_colors()
        return 1, lambda p: min(range(len(colors)), key=lambda i: sum((a - b) ** 2 for a, b in zip(p, colors[i])))
    return PLAIN[form][0], {
        0: lambda p: p[3], 1: lambda p: p[0], 2: lambda p: p[3], 3: lambda p: p[0] | p[3] << 8,
        6: fields((0, 11, 5), (1, 5, 6), (2, 0, 5)), 8: fields((3, 15, 1), (0, 10, 5), (1, 5, 5), (2, 0, 5)),
        9: fields((3, 12, 4), (0, 8, 4), (1, 4, 4), (2, 0, 4)),
        10: fields((3, 24, 8), (0, 16, 8), (1, 8, 8), (2, 0, 8)),
        11: fields((3, 24, 8), (0, 16, 8), (1, 8, 8), (2, 0, 8)),
        22: lambda p: p[0] ^ 0x80 | (p[1] ^ 0x80) << 8}[form]


def _to_dxt(width, height, pixels, form):
    blocks, known = [], {}
    for y in range(0, height, 4):
        lines = [min(y + i, height - 1) * width * 4 for i in range(4)]
        for x in range(0, width, 4):
            if x + 4 <= width:
                raw = b''.join([pixels[line + x * 4:line + x * 4 + 16] for line in lines])
            else:
                raw = b''.join([pixels[line + min(x + i, width - 1) * 4:][:4] for line in lines for i in range(4)])
            if raw not in known:
                known[raw] = _pack_block(raw, form)
            blocks.append(known[raw])
    return b''.join(blocks)


def _pack_block(raw, form):
    """Return 16 pixels as one block: a line of four colors between two ends, and each pixel's choice."""
    alphas, colors = raw[3::4], list(zip(raw[0::4], raw[1::4], raw[2::4]))
    clear = form == 14 and min(alphas) < 128
    seen = [c for c, a in zip(colors, alphas) if a >= 128] if clear else colors
    first, second = _ends(seen or [(0, 0, 0)])
    if clear != (first <= second):
        first, second = second, first
    one, two = _from_565(first), _from_565(second)
    if clear:
        steps = [one, two, [(a + b) // 2 for a, b in zip(one, two)]]
    elif first == second:
        steps = [one]
    else:
        steps = [one, two, [(2 * a + b) // 3 for a, b in zip(one, two)], [(a + 2 * b) // 3 for a, b in zip(one, two)]]
    choices, near = 0, {}
    for i, (color, alpha) in enumerate(zip(colors, alphas)):
        if clear and alpha < 128:
            choices |= 3 << 2 * i
            continue
        if color not in near:
            r, g, b = color
            far = [(r - s[0]) ** 2 + (g - s[1]) ** 2 + (b - s[2]) ** 2 for s in steps]
            near[color] = far.index(min(far))
        choices |= near[color] << 2 * i
    block = struct.pack('<HHI', first, second, choices)
    if form == 15:
        return sum((a * 15 + 127) // 255 << 4 * i for i, a in enumerate(alphas)).to_bytes(8, 'little') + block
    if form == 16:
        return _pack_alphas(alphas) + block
    return block


def _pack_alphas(alphas):
    high, low = max(alphas), min(alphas)
    if high == low:
        return bytes((high, low)) + bytes(6)
    steps = [high, low] + [((7 - i) * high + i * low) // 7 for i in range(1, 7)]
    choice = {a: min(range(8), key=lambda i: abs(steps[i] - a)) for a in set(alphas)}
    return bytes((high, low)) + sum(choice[a] << 3 * i for i, a in enumerate(alphas)).to_bytes(6, 'little')


def _from_565(value):
    return _bits(value, 11, 5), _bits(value, 5, 6), _bits(value, 0, 5)


def _ends(colors):
    """Return the two ends, as 16-bit colors, of the line along which the colors differ most."""
    different = list(set(colors))
    if len(different) == 1:
        return (_to_565(different[0]),) * 2
    mean = [sum(c[i] for c in colors) / len(colors) for i in range(3)]
    apart = [(c[0] - mean[0], c[1] - mean[1], c[2] - mean[2]) for c in colors]
    spread = [[sum(d[i] * d[j] for d in apart) for j in range(3)] for i in range(3)]
    line = max(spread, key=lambda row: sum(v * v for v in row))
    for _ in range(4):
        line = [sum(row[i] * line[i] for i in range(3)) for row in spread]
        length = max(abs(v) for v in line) or 1
        line = [v / length for v in line]
    along = sorted(different, key=lambda c: c[0] * line[0] + c[1] * line[1] + c[2] * line[2])
    return _to_565(along[-1]), _to_565(along[0])


def _to_565(color):
    return (color[0] * 31 + 127) // 255 << 11 | (color[1] * 63 + 127) // 255 << 5 | (color[2] * 31 + 127) // 255
