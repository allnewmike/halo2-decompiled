"""Turns the bytes of a tag into named values and puts changed values back.

layouts.json has the fields of each group (make_layouts.py). Start at read_tag and write_tag.
A value in a tag file is a number, a list of numbers, a set of named switches, the "group:name" of another tag, a
word, or a list of records. null means no tag or no word.
"""
import json
import math
import pathlib
import struct

NONE = 0xffffffff
LAYOUTS = json.loads(pathlib.Path(__file__).with_name('layouts.json').read_text(encoding='utf-8'))
NUMBERS = {'u8': 'B', 'i8': 'b', 'u16': 'H', 'i16': 'h', 'u32': 'I', 'i32': 'i', 'f32': 'f'}
SIZES = {'tag': 8, 'tag_index': 4, 'text': 4}


class FieldError(Exception):
    """A tag file has a value that cannot be written. The text says where and why."""


class TagBytes:
    """The bytes of one tag, which can be changed. Addresses inside the tag lead to places in its bytes."""

    def __init__(self, data, address, tags, words=None, read_elsewhere=lambda address, size: None):
        """tags is the list of all Tag records of the map, for the names of other tags. words is {number: word}.
        read_elsewhere returns bytes of the map outside the tag, or None."""
        self.data, self.address, self.read_elsewhere = bytearray(data), address, read_elsewhere
        self.changed_lists = []  # (field, address) of every list with a changed record
        self.names = {t.datum: f'{t.group}:{t.name}' for t in tags}
        self.words, self.word_numbers = words or {}, {}
        for number, word in self.words.items():
            self.word_numbers.setdefault(word, number)
        self.numbers = {}
        for tag in tags:
            self.numbers.setdefault(f'{tag.group}:{tag.name}', tag)


def read_tag(tag, group):
    """Return {field: value} for the whole tag, or None if layouts.json does not have the group."""
    layout = LAYOUTS['groups'].get(group)
    return _read(tag, layout, 0) if layout else None


def write_tag(tag, group, values):
    """Put the changed values into the tag's bytes. Return [(field, old value, new value)]. A value that equals what the
    bytes already say leaves them alone."""
    changes = []
    _write(tag, LAYOUTS['groups'][group], 0, values, '', changes)
    return changes


def _read(tag, layout, base):
    if base + layout['size'] > len(tag.data):
        raise FieldError('the tag is shorter than its fields')
    return {f['name']: _get(tag, f, base + f['at']) for f in layout['fields']}


def _items(tag, field, at):
    """Return (number of records, the bytes that hold them, the place of the first there, their layout).
    Tags with equal records share one copy, so the bytes can be those of another tag. They are None if the source does
    not say what the records are or if the map does not have them."""
    count, address = struct.unpack_from('<iI', tag.data, at)
    layout = LAYOUTS['structures'].get(field.get('of'))
    if count <= 0 or not layout:
        return count, None, 0, layout
    place, size = address - tag.address, count * layout['size']
    if 0 <= place <= len(tag.data) - size:
        return count, tag, place, layout
    data = tag.read_elsewhere(address, size)
    return count, data and _copy(tag, data, address), 0, layout


def _copy(tag, data, address):
    """Return other bytes of the map with the same names for its tags."""
    other = TagBytes(data, address, [], None, tag.read_elsewhere)
    other.names, other.numbers = tag.names, tag.numbers
    other.words, other.word_numbers = tag.words, tag.word_numbers
    return other


def _get(tag, field, at):
    kind = field['type']
    if kind == 'list':
        count, source, place, layout = _items(tag, field, at)
        if count and not source:
            return f'{count} records that this tool cannot read yet'
        return [_read(source, layout, place + i * layout['size']) for i in range(count)]
    if 'count' in field:
        size = SIZES.get(kind) or struct.calcsize(NUMBERS[kind])
        single = {k: v for k, v in field.items() if k != 'count'}
        return [_get(tag, single, at + i * size) for i in range(field['count'])]
    if kind in ('tag', 'tag_index'):
        number = struct.unpack_from('<I', tag.data, at + (4 if kind == 'tag' else 0))[0]
        return None if number == NONE else tag.names.get(number, f'unknown tag {number:#010x}')
    if kind == 'text':
        number = struct.unpack_from('<I', tag.data, at)[0]
        return None if number == NONE else tag.words.get(number, f'unknown word {number:#010x}')
    value = struct.unpack_from('<' + NUMBERS[kind], tag.data, at)[0]
    if 'bits' in field:
        named = {name: bool(value >> bit & 1) for name, bit in field['bits'].items()}
        width = 8 * struct.calcsize(NUMBERS[kind])
        # A switch without a name shows only while it is on.
        return named | {f'bit_{b}': True for b in range(width) if value >> b & 1 and b not in field['bits'].values()}
    return _short(value) if kind == 'f32' else value


def _short(value):
    """Return the shortest decimal number that gives the same 32-bit float, or text for no number."""
    if not math.isfinite(value):
        return str(value)
    for digits in range(1, 10):
        text = float(f'{value:.{digits}g}')
        if _fits_float(text) and struct.pack('<f', text) == struct.pack('<f', value):
            return text
    return value


def _fits_float(value):
    try:
        struct.pack('<f', value)
    except OverflowError:
        return False
    return True


def _write(tag, layout, base, values, where, changes):
    if not isinstance(values, dict):
        raise FieldError(f'{where.rstrip(".") or "fields"}: expected named values')
    fields = {f['name']: f for f in layout['fields']}
    for name, value in values.items():
        if name not in fields:
            raise FieldError(f'{where}{name}: there is no such field')
        _put(tag, fields[name], base + fields[name]['at'], value, where + name, changes)


def _put(tag, field, at, value, where, changes):
    old, kind = _get(tag, field, at), field['type']
    if _same(old, value):
        return
    if kind == 'list':
        _, source, place, layout = _items(tag, field, at)
        if not isinstance(old, list):
            raise FieldError(f'{where}: this tool cannot change these records yet')
        if old and source is not tag:
            raise FieldError(f'{where}: these records belong to another tag, so this tool cannot change them here')
        if not isinstance(value, list) or len(value) != len(old):
            raise FieldError(f'{where}: this tool cannot add or remove records yet. The map has {len(old)}')
        tag.changed_lists.append((where, struct.unpack_from('<I', tag.data, at + 4)[0]))
        for number, item in enumerate(value):
            _write(tag, layout, place + number * layout['size'], item, f'{where}[{number}].', changes)
        return
    if 'count' in field:
        if not isinstance(value, list) or len(value) != field['count']:
            raise FieldError(f'{where}: expected a list of {field["count"]} values')
        size = SIZES.get(kind) or struct.calcsize(NUMBERS[kind])
        single = {k: v for k, v in field.items() if k != 'count'}
        for number, item in enumerate(value):
            _put(tag, single, at + number * size, item, f'{where}[{number}]', changes)
        return
    if kind in ('tag', 'tag_index'):
        _put_link(tag, kind, at, value, where)
    elif kind == 'text':
        if value is not None and (not isinstance(value, str) or value not in tag.word_numbers):
            raise FieldError(f'{where}: the map has no word {value!r}, and this tool cannot add words yet')
        struct.pack_into('<I', tag.data, at, NONE if value is None else tag.word_numbers[value])
    elif 'bits' in field:
        struct.pack_into('<' + NUMBERS[kind], tag.data, at, _bits(field, value, where))
    else:
        _put_number(tag, kind, at, value, where)
    changes.append((where, old, value))


def _same(old, new):
    """Compare without taking true for 1."""
    return json.dumps(old, sort_keys=True) == json.dumps(new, sort_keys=True) or (
        type(old) in (int, float) and type(new) in (int, float) and old == new)


def _put_link(tag, kind, at, value, where):
    other = None if value is None else tag.numbers.get(value)
    if value is not None and not other:
        raise FieldError(f'{where}: the map has no tag {value!r}')
    number = other.datum if other else NONE
    if kind == 'tag':
        # The group stays in an empty reference, as the map's own empty ones have it.
        if other:
            tag.data[at:at + 4] = other.group.encode('latin-1')[::-1]
        at += 4
    struct.pack_into('<I', tag.data, at, number)


def _bits(field, value, where):
    width, total = 8 * struct.calcsize(NUMBERS[field['type']]), 0
    places = field['bits'] | {f'bit_{b}': b for b in range(width) if b not in field['bits'].values()}
    if not isinstance(value, dict):
        raise FieldError(f'{where}: expected named switches')
    missing = [name for name in field['bits'] if name not in value]
    if missing:
        raise FieldError(f'{where}.{missing[0]}: this switch is missing. Write true or false')
    for name, on in value.items():
        if name not in places or not isinstance(on, bool):
            raise FieldError(f'{where}.{name}: expected a known switch with true or false')
        total |= on << places[name]
    return total


def _put_number(tag, kind, at, value, where):
    if kind == 'f32' and isinstance(value, str) and value in ('nan', 'inf', '-inf'):
        value = float(value)
    wanted = (int, float) if kind == 'f32' else int
    if isinstance(value, bool) or not isinstance(value, wanted):
        raise FieldError(f'{where}: expected a {"number" if kind == "f32" else "whole number"}, not {value!r}')
    try:
        struct.pack_into('<' + NUMBERS[kind], tag.data, at, value)
    except (struct.error, OverflowError):
        raise FieldError(f'{where}: {value} does not fit there') from None
