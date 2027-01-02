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
STRINGS = {'chars': 'latin-1', 'wide': 'utf-16-le'}  # text inside the tag, up to a zero
SIZES = {'tag': 8, 'tag_index': 4, 'text': 4}


class FieldError(Exception):
    """A tag file has a value that cannot be written. The text says where and why."""


class TagBytes:
    """The bytes of one tag, which can be changed. Addresses inside the tag lead to places in its bytes."""

    def __init__(self, data, address, tags, words=None, read_elsewhere=lambda address, size: None):
        """tags is the list of all Tag records of the map, for the names of other tags. words is {number: word}.
        read_elsewhere returns bytes of the map outside the tag, or None."""
        self.data, self.address, self.read_elsewhere = bytearray(data), address, read_elsewhere
        self.room = None  # a map_file.NewRoom for lists that cannot stay where they are
        self.skipped = None  # [(field, value)] collects names that the map lacks, which otherwise are an error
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
    other.room, other.skipped = tag.room, tag.skipped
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
    if kind in STRINGS:
        return tag.data[at:at + field['size']].decode(STRINGS[kind], 'replace').split('\0')[0]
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
    if same(old, value):
        return
    if kind == 'list':
        _put_list(tag, field, at, old, value, where, changes)
        return
    if 'count' in field:
        if not isinstance(value, list) or len(value) != field['count']:
            raise FieldError(f'{where}: expected a list of {field["count"]} values')
        size = SIZES.get(kind) or struct.calcsize(NUMBERS[kind])
        single = {k: v for k, v in field.items() if k != 'count'}
        for number, item in enumerate(value):
            _put(tag, single, at + number * size, item, f'{where}[{number}]', changes)
        return
    missing = (kind in ('tag', 'tag_index') and isinstance(value, str) and value not in tag.numbers) or (
        kind == 'text' and isinstance(value, str) and value not in tag.word_numbers)
    if missing and tag.skipped is not None:
        tag.skipped.append((where, value))
        return
    if kind in ('tag', 'tag_index'):
        _put_link(tag, kind, at, value, where)
    elif kind == 'text':
        if value is not None and (not isinstance(value, str) or value not in tag.word_numbers):
            raise FieldError(f'{where}: the map has no word {value!r}, and this tool cannot add words yet')
        struct.pack_into('<I', tag.data, at, NONE if value is None else tag.word_numbers[value])
    elif kind in STRINGS:
        _put_string(tag, field, at, value, where)
    elif 'bits' in field:
        struct.pack_into('<' + NUMBERS[kind], tag.data, at, _bits(field, value, where))
    else:
        _put_number(tag, kind, at, value, where)
    changes.append((where, old, value))


def _put_list(tag, field, at, old, value, where, changes):
    """Write the records of a list. They get a new place if their number changes or if another tag uses them too."""
    count, source, place, layout = _items(tag, field, at)
    if not isinstance(old, list) or not layout:
        raise FieldError(f'{where}: this tool cannot change these records yet')
    if not isinstance(value, list) or not all(isinstance(item, dict) for item in value):
        raise FieldError(f'{where}: expected a list of records')
    size, address = layout['size'], struct.unpack_from('<I', tag.data, at + 4)[0]
    if source is tag and len(value) == len(old) and not (tag.room and tag.room.is_shared(address)):
        for number, item in enumerate(value):
            _write(tag, layout, place + number * size, item, f'{where}[{number}].', changes)
        return
    if not tag.room:
        raise FieldError(f'{where}: there is no room for these records')
    pairs = matches(old, value)
    # A new record starts as a copy of the last one, as some of its bytes have no name yet.
    models = [pair if pair is not None else len(old) - 1 for pair in pairs]
    data = b''.join(bytes(source.data[place + m * size:place + (m + 1) * size]) if old else bytes(size) for m in models)
    original, address = address, tag.room.add(len(data)) if data else 0
    for number, model in enumerate(models if old else ()):
        tag.room.copied(address + number * size, original + model * size, size)
    records = _copy(tag, data, address)
    for number, item in enumerate(value):
        made = [] if pairs[number] is None or len(value) != len(old) else changes
        _write(records, layout, number * size, item, f'{where}[{number}].', made)
    tag.room.put(address, records.data)
    struct.pack_into('<iI', tag.data, at, len(value), address)
    if len(value) != len(old):
        changes.append((where, f'{len(old)} records', f'{len(value)} records'))


def matches(old, new):
    """Return, for each record of NEW, the number of the record of OLD that it comes from, or None for an added one."""
    if len(old) == len(new):
        return list(range(len(new)))
    free, pairs = list(range(len(old))), []
    for item in new:
        found = next((i for i in free if same(old[i], item)), None)
        pairs.append(found)
        if found is not None:
            free.remove(found)
    if len(new) <= len(old):
        # Nothing was added, so the rest are changed records in their old order.
        for number, pair in enumerate(pairs):
            if pair is None:
                pairs[number] = free.pop(0)
    return pairs


def same(old, new):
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


def _put_string(tag, field, at, value, where):
    try:
        content = value.encode(STRINGS[field['type']])
    except (AttributeError, UnicodeEncodeError):
        raise FieldError(f'{where}: {value!r} cannot stand there as text') from None
    space, end = field['size'], b'\0' * (2 if field['type'] == 'wide' else 1)
    if '\0' in value or len(content) + len(end) > space:
        raise FieldError(f'{where}: this text is too long. There is room for {space // len(end) - 1} characters')
    tag.data[at:at + space] = content.ljust(space, b'\0')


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
