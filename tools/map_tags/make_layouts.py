"""Makes layouts.json, which says where each field of a tag stands, from the structures in the game's own source.

    python tools/map_tags/make_layouts.py            write layouts.json
    python tools/map_tags/make_layouts.py --check    exit 1 if layouts.json no longer matches the source

Only somebody who changes a structure or adds a group needs this. It needs Clang (CLANG names another one).
The tool for players reads the finished file.

Start at GROUPS. It names the structures of each group of tags. Clang says where their members are, and
fields_of turns that into fields. Bytes without a name in the source get no field.
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
OUTPUT = pathlib.Path(__file__).with_name('layouts.json')

# The structures of a group in order. Each one is used from where the one before it ends, because the later views
# repeat the earlier fields as unnamed bytes.
GROUPS = {
    'weap': ['s_item_definition', 's_weapon_definition', 's_first_person_weapon_definition'],
}
SOURCES = [
    'include/objects/object_tag_definitions.h',
    'include/maps/structure_geometry.h',
    'include/weapons/weapon_definition.h',
    'src/weapons/weapons.cpp',
    'src/cameras/first_person_users.cpp',
]
NUMBERS = {
    'byte': 'u8', 'unsigned char': 'u8', 'char': 'i8', 'signed char': 'i8', 'bool': 'u8',
    'short': 'i16', 'word': 'u16', 'unsigned short': 'u16',
    'long': 'i32', 'int': 'i32', 'dword': 'u32', 'unsigned long': 'u32', 'real': 'f32', 'float': 'f32',
}
SIZES = {'u8': 1, 'i8': 1, 'u16': 2, 'i16': 2, 'u32': 4, 'i32': 4, 'f32': 4, 'tag': 8, 'tag_index': 4, 'list': 8}
UNNAMED = re.compile(r'(unknown|pad_?)[0-9a-f]*$')
MEMBER = re.compile(r'^\s*(\d+)(?::(\d+)-(\d+))? \|( +)(.*)$')


def clang_dump():
    """Return Clang's list of the members of every structure in SOURCES."""
    folders = [str(p) for p in sorted((ROOT / 'include').rglob('*')) if p.is_dir()]
    with tempfile.TemporaryDirectory() as scratch:
        source = pathlib.Path(scratch) / 'layouts.cpp'
        # Definitions inside a .cpp file are copied out, as the whole file needs the rest of the game.
        text = ['#include "base_definitions.h"', '#include "layout_checks.h"']
        for name in SOURCES:
            if name.endswith('.h'):
                text.append(f'#include "{ROOT / name}"')
        for name in SOURCES:
            if name.endswith('.cpp'):
                text += structures_in(ROOT / name)
        source.write_text('\n'.join(text) + '\n')
        run = subprocess.run(
            [os.environ.get('CLANG', 'clang++'), '-fsyntax-only', '-w', '-target', 'i686-pc-windows-msvc',
             '-fms-extensions', '-isystem' + str(ROOT / 'port' / 'compat'), *('-I' + f for f in folders),
             '-Xclang', '-fdump-record-layouts-complete', str(source)],
            capture_output=True, text=True)
    if run.returncode:
        sys.exit(run.stderr)
    return run.stdout


WANTED_IN_CPP = {
    's_weapon_firing_effect': ['k_firing_effect_count'], 's_ammo_conversion_entry': [],
    's_first_person_weapon_definition': [],
}


def structures_in(path):
    """Return the text of the WANTED_IN_CPP structures of a .cpp file, each with the unnamed enum its sizes need."""
    text = path.read_text()
    found = []
    for name, constants in WANTED_IN_CPP.items():
        match = re.search(rf'^struct {name}\n\{{.*?^\}};', text, re.M | re.S)
        if not match:
            continue
        for constant in constants:
            found.append(re.search(rf'^enum\n\{{[^}}]*\b{constant}\b[^}}]*\}};', text, re.M).group())
        found.append(match.group())
    return found


def read_dump(dump):
    """Return {structure: (size, lines)}. A line is (depth, offset, first bit, last bit, type and name)."""
    structures = {}
    for part in dump.split('*** Dumping AST Record Layout')[1:]:
        lines = []
        for line in part.splitlines():
            match = MEMBER.match(line)
            if match:
                at, first, last, indent, text = match.groups()
                lines.append((len(indent) // 2, int(at), first and int(first), last and int(last), text.rstrip()))
        size = re.search(r'\[sizeof=(\d+)', part)
        if lines and size:
            structures[lines[0][4].split(' ', 1)[1]] = (int(size.group(1)), lines[1:])
    return structures


def members_of(lines):
    """Yield (path, offset, type, count, bits) for every plain member, looking through nested structures.
    bits is None, or the place of a bit field in its storage."""
    path = {}
    for number, (depth, at, first, last, text) in enumerate(lines):
        kind, _, name = text.rpartition(' ')
        if re.match(r'(struct|union) .*\((anonymous|unnamed) at ', text):
            named = re.match(r'.*\)\s+(\w+)$', text)
            kind, name = 'struct', named.group(1) if named else ''
        above = [path[d] for d in range(1, depth) if path.get(d)]
        path[depth] = name
        nested = number + 1 < len(lines) and lines[number + 1][0] > depth
        if nested:
            continue
        array = re.search(r'\[(\d+)\]$', kind)
        kind = re.sub(r'\[\d+\]$', '', kind)
        kind = re.sub(r'^(struct|union|const) ', '', kind)
        if first is None:
            yield above + [name], at, kind, int(array.group(1)) if array else None, None
        else:
            yield above + [name], at, text.split(' ')[0], None, (first, last)


def raw_fields(name, structures, before=0):
    """Return the fields of a structure at or after the offset BEFORE, which can overlap where the source has a union."""
    size, lines = structures[name]
    lines = merge_links(lines)
    fields, flags = [], {}
    for path, at, kind, count, bits in members_of(lines):
        if at < before:
            continue
        if bits:
            # Clang counts the bits from their own byte. Put those of one word together again.
            group = flags.setdefault(tuple(path[:-1]), {'at': at, 'bits': {}, 'type': NUMBERS[kind]})
            if path[-1] and path[-1] != kind:
                group['bits'][path[-1]] = (at - group['at']) * 8 + bits[0]
            continue
        label = '.'.join(path).removesuffix('.n')  # the numbers of a point3f
        if UNNAMED.match(path[-1]) or 'bytes' in path[-1] or 'fields' in path[-1]:
            continue
        if kind.endswith('*'):
            fields.append({'name': label, 'at': at, 'type': 'pointer', 'of': kind[:-1].strip().removeprefix('struct ')})
        elif kind == 's_tag_reference':
            fields.append({'name': label, 'at': at, 'type': 'tag'})
        elif kind == 's_tag_array':
            fields.append({'name': label, 'at': at, 'type': 'list'})
        elif kind in NUMBERS:
            type_ = 'tag_index' if kind == 'long' and is_tag_index(path[-1]) else NUMBERS[kind]
            fields.append({'name': label, 'at': at, 'type': type_})
        elif kind in structures:
            for index in range(count or 1):
                inner, _ = raw_fields(kind, structures)
                where = f'{label}[{index}]' if count else label
                fields += [{**f, 'name': f'{where}.{f["name"]}', 'at': at + index * structures[kind][0] + f['at']}
                           for f in inner]
            continue
        else:
            sys.exit(f'{name}.{label}: no rule for the type {kind!r}')
        if count:
            fields[-1]['count'] = count
    for path, group in flags.items():
        if group['bits']:
            fields.append({'name': '.'.join([*path, f'flags_at_{group["at"]:03x}']), 'at': group['at'],
                           'type': group['type'], 'bits': group['bits']})
    return fields, size


def merge_links(lines):
    """Leave out the members of references and arrays, which count as one field each."""
    kept, skip = [], None
    for line in lines:
        if skip is not None and line[0] > skip:
            continue
        skip = line[0] if re.match(r'struct s_tag_(reference|array) \w+$', line[4]) else None
        kept.append(line)
    return kept


def is_tag_index(name):
    """The source has many references as the index alone, without the group before it."""
    return name.endswith(('_index', '_effect', '_sound')) and not name.endswith(('_marker_index', '_message_index'))


def width(field):
    size = 4 if field['type'] == 'pointer' else SIZES[field['type']]
    return size * field.get('count', 1)


def fields_of(name, structures, before=0):
    """Return (fields, size) without overlaps. Of two views of the same bytes, named bits win, then the wider one."""
    fields, size = raw_fields(name, structures, before)
    fields = join_lists(fields)
    chosen, used = [], set()
    for field in sorted(fields, key=lambda f: ('bits' not in f, -width(f), f['at'])):
        place = set(range(field['at'], field['at'] + width(field)))
        if not place & used:
            used |= place
            chosen.append(field)
    return sorted(chosen, key=lambda f: f['at']), size


def join_lists(fields):
    """Turn a count and the pointer after it into one list."""
    by_place = {f['at']: f for f in fields if f['name'].endswith('_count') and f['type'] == 'i32'}
    result = []
    for field in fields:
        if field['type'] != 'pointer':
            result.append(field)
            continue
        count = by_place.get(field['at'] - 4)
        if not count:
            sys.exit(f'{field["name"]}: a pointer without a count before it')
        result.remove(count)
        result.append({'name': field['name'], 'at': field['at'] - 4, 'type': 'list', 'of': field['of']})
    return result


def make_layouts():
    structures = read_dump(clang_dump())
    layouts = {'groups': {}, 'structures': {}}
    waiting = []
    for group, names in GROUPS.items():
        fields, end = [], 0
        for name in names:
            more, size = fields_of(name, structures, end)
            fields += more
            end = size
        layouts['groups'][group] = {'size': end, 'fields': fields}
        waiting += [f['of'] for f in fields if 'of' in f]
    while waiting:
        name = waiting.pop()
        if name not in layouts['structures']:
            fields, size = fields_of(name, structures)
            layouts['structures'][name] = {'size': size, 'fields': fields}
            waiting += [f['of'] for f in fields if 'of' in f]
    return layouts


def as_text(layouts):
    """One field per line, so that a change in the source shows as a small change here."""
    def record(body):
        rows = ',\n'.join('   ' + json.dumps(f) for f in body['fields'])
        return f'{{"size": {body["size"]}, "fields": [\n{rows}]}}'
    parts = []
    for part in ('groups', 'structures'):
        rows = ',\n'.join(f'  {json.dumps(k)}: {record(v)}' for k, v in sorted(layouts[part].items()))
        parts.append(f' "{part}": {{\n{rows}}}')
    return '{\n' + ',\n'.join(parts) + '\n}\n'


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--check', action='store_true', help='compare only')
    check = parser.parse_args().check
    text = as_text(make_layouts())
    if not check:
        OUTPUT.write_text(text)
    elif OUTPUT.read_text() != text:
        sys.exit('layouts.json does not match the source. Run tools/map_tags/make_layouts.py.')


if __name__ == '__main__':
    main()
