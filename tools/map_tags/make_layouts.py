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
    'bipd': ['s_biped_definition'],
    'char': ['s_character_definition'],
    'eqip': ['s_item_definition', 's_pickup_equipment_tag'],
    'hlmt': ['s_model_tag_view'],
    'itmc': ['s_item_collection'],
    'jpt!': ['s_damage_definition'],
    'proj': ['s_projectile_definition'],
    'styl': ['s_ai_style'],
    'vehi': ['s_vehicle_tag_definition'],
    'weap': ['s_item_definition', 's_weapon_definition', 's_first_person_weapon_definition'],
}
HEADERS = [
    'include/ai/actor_firing_patterns.h',
    'include/ai/behaviors/actor_behavior.h',
    'include/ai/behaviors/actor_behavior_cover_triggers.h',
    'include/ai/behaviors/actor_behavior_evasion.h',
    'include/ai/behaviors/slot_handler.h',
    'include/ai/character_tag_accessors.h',
    'include/ai/squads/actor_styles.h',
    'include/ai/swarms/swarm.h',
    'include/characters/units.h',
    'include/main/game_loop.h',
    'include/maps/structure_geometry.h',
    'include/objects/model_tag.h',
    'include/objects/object_attachment.h',
    'include/objects/object_regions.h',
    'include/objects/object_tag_definitions.h',
    'include/physics/physics_part_tables.h',
    'include/vehicles/vehicle_ground_forces.h',
    'include/vehicles/vehicle_tag_definition.h',
    'include/weapons/damage.h',
    'include/weapons/damage_screen_response.h',
    'include/weapons/equipment.h',
    'include/weapons/projectile_datum.h',
    'include/weapons/projectile_impact_rules.h',
    'include/weapons/weapon_definition.h',
]
# Structures that the source defines inside a .cpp file, in an order that Clang can read. A name after a structure is
# a constant that its sizes need.
IN_CPP = {
    'src/weapons/weapons.cpp': [('s_weapon_firing_effect', 'k_firing_effect_count'), ('s_ammo_conversion_entry',)],
    'src/cameras/first_person_users.cpp': [('s_first_person_weapon_definition',)],
    'src/objects/object_base_type.cpp': [('s_tint_choice',), ('s_tint_function',), ('s_tint_set',)],
    'src/objects/render_model_nodes_and_permutations.cpp': [
        ('s_model_variant_alternative',), ('s_model_variant_permutation',)],
    'src/maps/resource_requests.cpp': [('s_predicted_resource',)],
    'src/weapons/damage.cpp': [('s_damage_node',)],
    'src/vehicles/vehicles.cpp': [('s_vehicle_torque_curve',), ('s_vehicle_gear',)],
    'src/characters/unit_object_type.cpp': [('s_powered_seat',)],
    'src/game_rules/multiplayer_starting_weapons.cpp': [('s_weighted_choice',)],
    'src/game_rules/game_engine_shared_rules.cpp': [('s_item_collection',)],
    'src/ai/actor_aim_and_gaze.cpp': [('s_actor_looking_properties',)],
    'src/ai/behaviors/actor_behavior_taunt.cpp': [('s_character_taunt_settings',)],
    'src/ai/behaviors/actor_behavior_vehicle_board.cpp': [('s_character_boarding_settings',)],
    'src/ai/movement/actor_path_following.cpp': [('s_character_idle_animation_settings',)],
    'src/ai/squads/squad_management.cpp': [('s_character_substitution_chances',)],
}
# What the records of a list are, where the source says so only in a comment or in the code that reads them.
RECORDS = {
    's_object_definition': {
        'ai_properties': 's_object_ai_properties', 'functions': 's_object_function_definition',
        'attachments': 's_attachment_definition', 'widgets': 'tag', 'tint_sets': 's_tint_set',
        'preload_list': 's_predicted_resource'},
    's_unit_struct_definition': {
        'new_hud_interfaces': 'tag', 'powered_seats': 's_powered_seat', 'weapons': 'tag',
        'seats': 's_unit_seat_definition'},
    's_unit_seat_definition': {'new_hud_interfaces': 'tag'},
    's_unit_definition_camera': {'camera_tracks': 'tag'},
    's_item_definition': {'bitmaps': 'tag'},
    # The source's structure is only the start of each of these records.
    's_vehicle_physics_definition': {'geometry': 'unknown'},
    's_biped_struct_definition': {'contact_points': 'text'},
    's_projectile_definition': {'material_responses': 's_projectile_material_response'},
    's_first_person_weapon_definition': {'preload_list': 's_predicted_resource'},
    's_character_definition': {
        'general_settings': 's_actor_creation_definition', 'vitality_settings': 's_character_vitality_settings',
        'substitution_chances': 's_character_substitution_chances', 'situation_entries': 's_sight_range_settings',
        'looking_settings': 's_actor_looking_properties', 'movement_settings': 's_character_movement_view',
        'player_stare_delays': 's_player_stare_delays', 'vehicle_settings': 's_character_boarding_settings',
        'taunt_settings': 's_character_taunt_settings', 'weapons': 's_character_weapon_settings',
        'weapon_firing_patterns': 's_character_weapon_firing_patterns', 'grenades': 's_character_grenade_settings',
        'vehicle_entries': 's_character_vehicle_entry'},
}
# The source numbers these lists of a character. The comment in s_character_definition names them. The crouch
# settings are missing, as the source describes only the first 12 of their 16 bytes.
STYLE_BLOCKS = [
    ('swarm', 's_character_swarm_settings'), ('wait', 's_character_wait_range'), ('crouch', None),
    ('melee', 's_character_melee_settings'), ('evasion', 's_character_evade_settings'),
    ('cover', 's_character_cover_thresholds'), ('retreat', 's_character_retreat_settings'),
    ('tracking', 's_character_tracking_settings'), ('search', 's_character_search_settings'),
    ('idle_animation', 's_character_idle_animation_settings'),
]
# Records that are a single value
SINGLE = {
    'tag': {'size': 8, 'fields': [{'name': 'tag', 'at': 0, 'type': 'tag'}]},
    'text': {'size': 4, 'fields': [{'name': 'text', 'at': 0, 'type': 'text'}]},
    'long': {'size': 4, 'fields': [{'name': 'value', 'at': 0, 'type': 'i32'}]},
}
NUMBERS = {
    'byte': 'u8', 'unsigned char': 'u8', 'char': 'i8', 'signed char': 'i8', 'bool': 'u8',
    'short': 'i16', 'word': 'u16', 'unsigned short': 'u16',
    'long': 'i32', 'int': 'i32', 'dword': 'u32', 'unsigned long': 'u32', 'real': 'f32', 'float': 'f32',
}
SIZES = {'u8': 1, 'i8': 1, 'u16': 2, 'i16': 2, 'u32': 4, 'i32': 4, 'f32': 4, 'tag': 8, 'tag_index': 4, 'text': 4,
         'list': 8}
LISTS = {'s_tag_array', 's_character_block', 's_tag_data', 's_function_data'}
TEXTS = {
    'name', 'label', 'message', 'damage_group', 'damage_group_b', 'model_variant', 'default_model_variant',
    'model_variant_override', 'required_model_variant', 'animation_weapon_class', 'animation_weapon_type',
    'delay_effect_marker', 'child_attachment_marker',
}
NO_TAGS = {'region_index', 'affected_part_index'}
UNNAMED = re.compile(r'(unknown|pad_?)[0-9a-f]*$')
MEMBER = re.compile(r'^\s*(\d+)(?::(\d+)-(\d+))? \|( +)(.*)$')


def clang_dump():
    """Return Clang's list of the members of every structure in SOURCES."""
    folders = [str(p) for p in sorted((ROOT / 'include').rglob('*')) if p.is_dir()]
    with tempfile.TemporaryDirectory() as scratch:
        source = pathlib.Path(scratch) / 'layouts.cpp'
        # Definitions inside a .cpp file are copied out, as the whole file needs the rest of the game.
        text = ['#include "base_definitions.h"', '#include "layout_checks.h"']
        text += [f'#include "{ROOT / name}"' for name in HEADERS]
        for name, wanted in IN_CPP.items():
            text += structures_in(ROOT / name, wanted)
        source.write_text('\n'.join(text) + '\n')
        run = subprocess.run(
            [os.environ.get('CLANG', 'clang++'), '-fsyntax-only', '-w', '-target', 'i686-pc-windows-msvc',
             '-fms-extensions', '-isystem' + str(ROOT / 'port' / 'compat'), *('-I' + f for f in folders),
             '-Xclang', '-fdump-record-layouts-complete', str(source)],
            capture_output=True, text=True)
    if run.returncode:
        sys.exit(run.stderr)
    return run.stdout


def structures_in(path, wanted):
    """Return the text of some structures of a .cpp file, each after the unnamed enum its sizes need."""
    text = path.read_text()
    found = []
    for name, *constants in wanted:
        for constant in constants:
            found.append(re.search(rf'^enum\n\{{[^}}]*\b{constant}\b[^}}]*\}};', text, re.M).group())
        found.append(re.search(rf'^(struct|union) {name}\n\{{.*?^\}};', text, re.M | re.S).group())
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


def members_of(lines, owner):
    """Yield (path, structure, offset, type, count, bits) for every plain member, looking through nested structures.
    bits is None, or the place of a bit field in its storage."""
    path, owners = {}, {0: owner}
    for number, (depth, at, first, last, text) in enumerate(lines):
        kind, _, name = text.rpartition(' ')
        if re.match(r'(struct|union) .*\((anonymous|unnamed) at ', text):
            named = re.match(r'.*\)\s+(\w+)$', text)
            kind, name = 'struct', named.group(1) if named else ''
        elif name == '(base)' or text.endswith(' (base)'):
            kind, name = text.removesuffix(' (base)'), ''
        above = [path[d] for d in range(1, depth) if path.get(d)]
        path[depth] = name
        nested = number + 1 < len(lines) and lines[number + 1][0] > depth
        inside = re.match(r'(?:struct|class|union) (\w+)$', kind)
        owners[depth] = inside.group(1) if inside else owners[depth - 1]
        if nested:
            continue
        owner = owners[depth - 1]
        array = re.search(r'\[(\d+)\]$', kind)
        kind = re.sub(r'\[\d+\]$', '', kind)
        kind = re.sub(r'^(struct|union|const) ', '', kind)
        if first is None:
            yield above + [name], owner, at, kind, int(array.group(1)) if array else None, None
        else:
            yield above + [name], owner, at, text.split(' ')[0], None, (first, last)


def raw_fields(name, structures, before=0):
    """Return the fields of a structure at or after the offset BEFORE, which can overlap where the source has unions."""
    size, lines = structures[name]
    lines = merge_links(lines)
    fields, flags = [], {}
    for path, owner, at, kind, count, bits in members_of(lines, name):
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
            of = RECORDS.get(owner, {}).get(path[-1]) or kind[:-1].strip().removeprefix('struct ')
            fields.append({'name': label, 'at': at, 'type': 'pointer', 'of': of})
        elif kind == 's_tag_reference':
            fields.append({'name': label, 'at': at, 'type': 'tag'})
        elif kind in LISTS and path[-1] == 'style_blocks':
            fields += [as_list(part, at + 8 * i, of) for i, (part, of) in enumerate(STYLE_BLOCKS)]
            continue
        elif kind in LISTS:
            fields.append(as_list(label, at, RECORDS.get(owner, {}).get(path[-1])))
        elif kind in NUMBERS:
            type_ = NUMBERS[kind]
            if kind == 'long':
                type_ = 'tag_index' if is_tag_index(path[-1]) else 'text' if is_text(path[-1]) else type_
            if type_ == 'tag_index' and owner != 's_predicted_resource':
                type_, at = 'tag', at - 4  # the group stands before it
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
        skip = line[0] if re.match(r'struct (s_tag_reference|%s)(\[\d+\])? \w+$' % '|'.join(LISTS), line[4]) else None
        kept.append(line)
    return kept


def is_tag_index(name):
    """The source has many references as the index alone, with unnamed bytes for the group before it."""
    return name not in NO_TAGS and name.endswith(('_index', '_effect', '_sound', '_material')) and \
        not name.endswith(('_marker_index', '_message_index'))


def is_text(name):
    """Names and messages are numbers of words in the map's own table."""
    return name.endswith(('_name', '_label', '_prompt', '_message')) or name in TEXTS


def as_list(name, at, of):
    return {'name': name, 'at': at, 'type': 'list', **({'of': of} if of else {})}


def width(field):
    size = 4 if field['type'] == 'pointer' else SIZES[field['type']]
    return size * field.get('count', 1)


def fields_of(name, structures, before=0):
    """Return (fields, size) without overlaps. Of two views of the same bytes, named bits win, then the wider one."""
    fields, size = raw_fields(name, structures, before)
    fields = join_lists(fields, structures)
    chosen, used = [], set()
    for field in sorted(fields, key=lambda f: ('bits' not in f, -width(f), f['at'])):
        place = set(range(field['at'], field['at'] + width(field)))
        if not place & used:
            used |= place
            chosen.append(field)
    return sorted(chosen, key=lambda f: f['at']), size


def join_lists(fields, structures):
    """Turn a count and the pointer after it into one list. The source leaves some counts without a name."""
    by_place = {f['at']: f for f in fields if f['type'] == 'i32'}
    result = []
    for field in fields:
        if field['type'] != 'pointer':
            result.append(field)
            continue
        count = by_place.get(field['at'] - 4)
        if count:
            result.remove(count)
        name = re.sub(r'\.(values|address)$', '', field['name'])
        known = field['of'] in SINGLE or field['of'] in structures
        result.append(as_list(name, field['at'] - 4, field['of'] if known else None))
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
            if name in SINGLE:
                layouts['structures'][name] = SINGLE[name]
                continue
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
