"""Sets up one folder with the tags of all your maps, and makes mods from it.

    python tools/map_tags/project.py setup maps work              read every map once and write work/tags and work/data
    python tools/map_tags/project.py new work big_guns            start a mod. It holds only what it changes
    python tools/map_tags/project.py list work big_guns rifle     list the tags and pictures with this text in the path
    python tools/map_tags/project.py edit work big_guns battle_rifle.weapon     put a copy of a tag into the mod
    python tools/map_tags/project.py changes work big_guns        list what the mod changes
    python tools/map_tags/project.py reset work big_guns battle_rifle.weapon    drop the mod's copy, so the default counts
    python tools/map_tags/project.py build work big_guns          write the maps with the changes to work/builds/big_guns
    python tools/map_tags/project.py delta work big_guns          write work/big_guns.delta, the mod to share
    python tools/map_tags/project.py play work big_guns --game halo2-port.exe   play the mod folder as it stands

Each map holds its own copy of the tags it uses, such as the battle rifle's. The folder has such a tag once, and build
puts a change into every map that has the tag. README.md beside this file describes the folder.

Start at setup and build. combine makes one tag of the maps' copies, and carry takes a mod's change to one copy.
"""
import argparse
import hashlib
import json
import os
import pathlib
import shutil
import stat
import struct
import subprocess
import sys
import time

from delta import DeltaError, write_delta
from make_pictures import replace_picture
from map_file import HEADER_BYTES, MapError, MapFile, NewRoom, checksum, seal
from map_tags import as_json, picture_path, safe_path, write
from pictures import PictureError, pictures_of
from png_files import PngError, as_png, read_png
from tag_fields import FieldError, TagBytes, matches, read_tag, same, write_tag
from texts import TextError, change_texts, put_texts, tables_of, texts_of

FORMAT = 1
INDEX = 'project.json'
# The endings that Halo 2's own editing kit gives to these groups of tags
ENDINGS = {
    'bipd': 'biped', 'bloc': 'crate', 'char': 'character', 'ctrl': 'device_control', 'eqip': 'equipment',
    'hlmt': 'model', 'itmc': 'item_collection', 'jpt!': 'damage_effect', 'mach': 'device_machine', 'matg': 'globals',
    'mulg': 'multiplayer_globals', 'proj': 'projectile', 'scen': 'scenery', 'scnr': 'scenario', 'styl': 'style',
    'unic': 'multilingual_unicode_string_list', 'vehc': 'vehicle_collection', 'vehi': 'vehicle', 'weap': 'weapon',
}
MAIN_MENU, SHARED, CAMPAIGN_SHARED = 2, 3, 4  # e_map_type
# The shared files have the most tags, and the main menu's copies lack the most, so the first one found is the fullest.
ORDER = {SHARED: 0, CAMPAIGN_SHARED: 1, 1: 2, 0: 3, MAIN_MENU: 4}


class Map:
    """A map file of the player's: its tags, their values and its type."""

    def __init__(self, path):
        self.path, self.name = path, path.stem.lower()
        self.found = MapFile(path.read_bytes())
        if checksum(self.found.data[HEADER_BYTES:]) != self.found.stored_checksum:
            raise MapError('the checksum is wrong. The file is damaged, or somebody changed it')
        self.type = struct.unpack_from('<h', self.found.data, 0x140)[0]
        self.tables = tables_of(self.found.data, self.found)

    def bytes_of(self, tag):
        content = self.found.data[tag.place:tag.place + tag.size]
        return TagBytes(content, tag.address, self.found.tags, self.found.words, self.found.bytes_at)

    def values(self, tag):
        """Return the tag's fields or texts, or None for a group that this tool cannot read."""
        if tag.place is None or tag.group not in ENDINGS:
            return None
        if tag.group == 'unic':
            return texts_of(self.found.data, self.found, self.tables, tag) if self.tables else None
        return read_tag(self.bytes_of(tag), tag.group)


def setup(maps_folder, project, say=print):
    """Write the reference tags and pictures of every map in a folder. A second run also brings the mods up to date."""
    paths = sorted(p for p in maps_folder.glob('*.map') if p.is_file())
    if not paths:
        raise MapError(f'{maps_folder} has no .map files')
    if project.exists() and not (project / INDEX).exists() and any(project.iterdir()):
        raise MapError(f'{project} already has other files in it')
    maps = []
    for path in paths:
        try:
            maps.append(Map(path))
        except MapError as error:
            raise MapError(f'{path}: {error}') from None
    maps.sort(key=lambda m: (ORDER.get(m.type, 5), m.name))
    tags = read_all(maps)
    update_mods(project, tags)
    for name in ('tags', 'data'):
        remove(project / name)
    for path, entry in tags.items():
        write_default(project / path, as_json(entry['content']))
    count, missing = write_pictures(maps, project / 'data')
    write(project / INDEX, as_json({
        'format': FORMAT, 'maps_folder': str(maps_folder.resolve()),
        'maps': {m.name: hashlib.sha256(m.found.data).hexdigest() for m in maps},
        'tags': {path: {k: v for k, v in entry.items() if k != 'content'} for path, entry in sorted(tags.items())}}))
    copies = sum(len(entry['maps']) for entry in tags.values())
    say(f'{len(maps)} maps. {copies} readable copies of tags became {len(tags)} files in {project / "tags"}')
    say(f'{count} pictures in {project / "data"}')
    for why, names in missing.items():
        say(f'{len(names)} pictures left out, such as {names[0]}: {why}')
    different = {path: entry['different'] for path, entry in tags.items() if entry['different']}
    say(f'{len(different)} tags are not the same in every map. {INDEX} lists them under "different"')
    return tags


def read_all(maps):
    """Return {path: {'tag', 'maps', 'different': {map: [fields]}, 'content'}} with one entry for each tag."""
    tags, paths, taken = {}, {}, set()
    for one in maps:
        for tag in one.found.tags:
            values = one.values(tag)
            if values is None:
                continue
            key = (tag.group, tag.name)
            if key not in paths:
                paths[key] = path_of(tag, taken)
                kind = 'texts' if tag.group == 'unic' else 'fields'
                tags[paths[key]] = {'tag': f'{tag.group}:{tag.name}', 'maps': [one.name], 'different': {},
                                    'content': {'tag': f'{tag.group}:{tag.name}', kind: values}}
                continue
            entry = tags[paths[key]]
            kind = 'texts' if tag.group == 'unic' else 'fields'
            different = []
            entry['content'][kind] = combine(entry['content'][kind], values, '', different)
            entry['maps'].append(one.name)
            if different:
                entry['different'][one.name] = different
    return tags


def path_of(tag, taken):
    return safe_path(tag, taken, ENDINGS[tag.group]) + '.json'


def combine(base, other, where, different):
    """Return the base values with the names that only the other map has. Add the fields that really differ to DIFFERENT.
    A map leaves out a link to a tag that it does not have, so a missing name is no difference."""
    if isinstance(base, dict) and isinstance(other, dict):
        return {key: combine(base[key], other[key], f'{where}.{key}'.lstrip('.'), different)
                if key in base and key in other else base.get(key, other.get(key)) for key in base | other}
    if isinstance(base, list) and isinstance(other, list):
        if len(base) == len(other):
            return [combine(a, b, f'{where}[{i}]', different) for i, (a, b) in enumerate(zip(base, other))]
        if base and other:
            different.append(where)
        return base or other
    if base is None or base == [] or not other or same(base, other):
        return other if base is None else base
    if not (isinstance(base, str) and base.endswith('cannot read yet')):
        different.append(where)
    return base


def write_pictures(maps, folder):
    """Write every picture once. Return (number of files, {why not: [names]})."""
    opened = {m.path.name.lower(): m.found.data for m in maps}
    done, taken, written, missing = set(), set(), 0, {}
    for one in maps:
        for tag in one.found.tags:
            if tag.group != 'bitm' or tag.place is None or tag.name in done:
                continue
            path = picture_path(tag, taken)
            whole = True
            for ending, width, height, pixels in pictures_of(one.found, tag, opened.get):
                if width:
                    write_default(folder / f'{path}{ending}.png', as_png(width, height, pixels))
                    written += 1
                else:
                    whole = False
                    missing.setdefault(pixels, []).append(tag.name + ending)
            if whole:
                done.add(tag.name)
    return written, missing


def write_default(path, content):
    """Write a file of the reference folder. Nobody edits those, so they cannot be written by accident."""
    write(path, content)
    path.chmod(stat.S_IREAD | stat.S_IRGRP | stat.S_IROTH)


def remove(folder):
    """Delete a folder that setup made, whose files are read-only."""
    for path in folder.rglob('*') if folder.is_dir() else ():
        if path.is_file():
            path.chmod(stat.S_IREAD | stat.S_IWRITE)
    shutil.rmtree(folder, ignore_errors=True)


def update_mods(project, tags):
    """Give every mod the new reference tags and keep its changes, before setup writes the new reference."""
    for mod in sorted((project / 'mods').glob('*/')):
        for path, entry in tags.items():
            default, mine, content = project / path, mod / path, entry['content']
            if default.exists() and mine.exists():
                old, kind = read(default), 'texts' if 'texts' in content else 'fields'
                write(mine, as_json({**content, kind: carry(old[kind], read(mine)[kind], content[kind], '', [])}))


def load(project):
    path = project / INDEX
    if not path.exists():
        raise MapError(f'{project} is not set up. Run setup first')
    index = read(path)
    if index.get('format') != FORMAT:
        raise MapError(f'{path} is from another version of this tool. Run setup again')
    return index


def read(path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except ValueError as error:
        raise MapError(f'{path}: {error}') from None


def mod_folder(project, name, exists=True):
    """Return the folder of a mod. Its name is one plain folder name."""
    if not name or name in ('.', '..') or any(c in name for c in '\\/:'):
        raise MapError(f'{name!r} cannot be the name of a mod')
    folder = project / 'mods' / name
    if folder.exists() != exists:
        raise MapError(f'there is {"no" if exists else "already a"} mod {name}')
    return folder


def new(project, name):
    """Start an empty mod. Every tag and picture that it does not hold keeps its default."""
    load(project)
    folder = mod_folder(project, name, exists=False)
    for part in ('tags', 'data'):
        (folder / part).mkdir(parents=True)
    return folder


def files_of(project, index):
    """Return the paths of all default tags and pictures."""
    return [*index['tags'], *(p.relative_to(project).as_posix() for p in sorted((project / 'data').rglob('*.png')))]


def short(path):
    return path.removesuffix('.json').removesuffix('.png')


def choose(paths, wanted):
    """Return the path for each text in WANTED: a whole path or its end, such as battle_rifle.weapon."""
    chosen = []
    for text in wanted:
        end = '/' + short(text.replace('\\', '/').strip('/')).lower()
        found = [p for p in paths if ('/' + short(p)).lower().endswith(end)]
        found = [p for p in found if short(p).lower() == end[1:]] or found
        if len(found) != 1:
            raise MapError(f'{text}: ' + ('there is no such tag or picture' if not found else
                                          'say which one: ' + ', '.join(map(short, found[:10]))))
        chosen += found
    return chosen


def show(project, name, text='', say=print):
    """List the mod's view of the tags and pictures: its own copies, and the defaults for the rest."""
    index, folder = load(project), mod_folder(project, name)
    for path in files_of(project, index):
        if text.replace('\\', '/').lower() in path.lower():
            say(f'{"mod    " if (folder / path).exists() else "default"}  {short(path)}')


def edit(project, name, wanted, say=print):
    """Copy defaults into the mod, where they can be changed."""
    index, folder = load(project), mod_folder(project, name)
    for path in choose(files_of(project, index), wanted):
        if not (folder / path).exists():
            (folder / path).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(project / path, folder / path)  # without the read-only mark
        say(folder / path)


def changed_tags(project, index, folder):
    """Return {path: (default content, the mod's content)} for every tag file that differs."""
    changed = {}
    for mine in sorted((folder / 'tags').rglob('*.json')):
        path = mine.relative_to(folder).as_posix()
        if path not in index['tags']:
            raise MapError(f'{mine}: no map has this tag, and this tool cannot add tags yet')
        old, own = read(project / path), read(mine)
        if not isinstance(own, dict) or own.get('tag') != old['tag'] or own.keys() != old.keys():
            raise MapError(f'{mine}: the names "tag" and "{list(old)[1]}" at the start must stay')
        if not same(old, own):
            changed[path] = old, own
    return changed


def changed_pictures(project, folder):
    """Return the mod's own pictures as {name in data: path}. One that equals the default does not count."""
    found = {}
    for path in sorted((folder / 'data').rglob('*.png')):
        name = path.relative_to(folder / 'data').as_posix()
        default = project / 'data' / name
        if not default.exists():
            raise MapError(f'{path}: {project / "data"} has no picture with this name')
        if default.read_bytes() != path.read_bytes():
            found[name] = path
    return found


def differences(old, new, where=''):
    """Yield (field, old value, new value) for the changes of a mod."""
    if isinstance(old, dict) and isinstance(new, dict):
        for key in new:
            if key in old:
                yield from differences(old[key], new[key], f'{where}.{key}'.lstrip('.'))
            else:
                yield f'{where}.{key}'.lstrip('.'), None, new[key]
    elif isinstance(old, list) and isinstance(new, list):
        if len(old) == len(new):
            for number, (a, b) in enumerate(zip(old, new)):
                yield from differences(a, b, f'{where}[{number}]')
        else:
            yield where, f'{len(old)} records', f'{len(new)} records'
    elif not same(old, new):
        yield where, old, new


def changes(project, name, say=print):
    index, folder = load(project), mod_folder(project, name)
    tags, pictures = changed_tags(project, index, folder), changed_pictures(project, folder)
    for path, (old, own) in tags.items():
        say(f'{path}  (in {", ".join(index["tags"][path]["maps"])})')
        for field, before, after in differences(list(old.values())[1], list(own.values())[1]):
            say(f'    {field}: {json.dumps(before, ensure_ascii=False)} -> {json.dumps(after, ensure_ascii=False)}')
    for picture in pictures:
        say(f'data/{picture}')
    if not tags and not pictures:
        say(f'{name} changes nothing yet.')


def reset(project, name, wanted, say=print):
    """Delete the mod's copies of tags and pictures, so that the defaults count again."""
    folder = mod_folder(project, name)
    own = [p.relative_to(folder).as_posix() for part in ('tags', 'data') for p in sorted((folder / part).rglob('*'))
           if p.suffix in ('.json', '.png')]
    for path in choose(own, wanted):
        (folder / path).unlink()
        say(f'{short(path)} has its default again')


def carry(old, new, copy, where, left):
    """Take a mod's change from OLD to NEW over to COPY, one map's values of the same tag, and return them. What does
    not fit this map goes to LEFT as (field, why)."""
    if same(old, new):
        return copy
    if isinstance(old, dict) and isinstance(new, dict) and isinstance(copy, dict):
        result = dict(copy)
        for key, value in new.items():
            path = f'{where}.{key}'.lstrip('.')
            if key in copy and key in old:
                result[key] = carry(old[key], value, copy[key], path, left)
            elif key not in old:
                result[key] = value  # writing it says that there is no such field
            elif not same(old[key], value):
                left.append((path, 'this map does not have it'))
        return result
    if isinstance(old, list) and isinstance(new, list) and isinstance(copy, list):
        if same(old, copy):
            return new
        if len(old) != len(copy):
            left.append((where, f'this map has {len(copy)} records, not {len(old)}'))
            return copy
        if len(old) == len(new):
            return [carry(a, b, c, f'{where}[{i}]', left) for i, (a, b, c) in enumerate(zip(old, new, copy))]
        return [item if pair is None else carry(old[pair], item, copy[pair], f'{where}[{number}]', left)
                for number, (item, pair) in enumerate(zip(new, matches(old, new)))]
    return new


def changed_maps(project, name, only=(), say=print):
    """Yield (Map, bytes of the changed map, copies, number of changes) for each map that a mod changes. copies is as
    write_delta takes them."""
    index, folder = load(project), mod_folder(project, name)
    tags, pictures = changed_tags(project, index, folder), changed_pictures(project, folder)
    only = {one.lower().removesuffix('.map') for one in only}
    for one in sorted(only - index['maps'].keys()):
        raise MapError(f'there is no map {one}. The maps are {", ".join(index["maps"])}')
    by_tag = {old['tag']: (path, old, own) for path, (old, own) in tags.items()}
    drawn = {}
    for picture, path in pictures.items():
        try:
            drawn[picture] = read_png(path.read_bytes())
        except PngError as error:
            raise MapError(f'{path}: {error}') from None
    for map_name, sha256 in index['maps'].items():
        if only and map_name not in only or not (by_tag or drawn):
            continue
        path = next((p for p in pathlib.Path(index['maps_folder']).glob('*.map') if p.stem.lower() == map_name), None)
        if not path:
            raise MapError(f'{index["maps_folder"]} no longer has {map_name}.map')
        one = Map(path)
        if hashlib.sha256(one.found.data).hexdigest() != sha256:
            raise MapError(f'{path} has changed since setup. Run setup again, with the original maps')
        if one.type in (SHARED, CAMPAIGN_SHARED):
            continue  # the game takes only pixels, sounds and models from these files, never their tags
        data, copies, count, left = patch(one, by_tag, drawn)
        for where, why in left:
            say(f'  left as it was in {map_name}: {where}: {why}')
        if count:
            yield one, data, copies, count


def build(project, name, only=(), say=print):
    """Write the maps that a mod changes. Return their paths."""
    made = []
    for one, data, _, count in changed_maps(project, name, only, say):
        made.append(project / 'builds' / name / one.path.name)
        write(made[-1], data)
        say(f'{made[-1]}: {count} changed tags and pictures')
    if not made:
        say('No map has changed.')
    return made


def make_delta(project, name, target, only=(), say=print):
    """Write the .delta file of a mod. It holds only what the mod changes, and where records are copied from."""
    maps = [(one.name, one.found.data, data, copies) for one, data, copies, _ in changed_maps(project, name, only, say)]
    content = write_delta({'name': name}, maps)
    target.parent.mkdir(parents=True, exist_ok=True)
    fresh = target.with_name(target.name + '.new')
    fresh.write_bytes(content)
    for tries_left in range(20, -1, -1):
        try:
            os.replace(fresh, target)  # the game sees the old file or the new one, never half of it
            break
        except PermissionError:  # on Windows, while the game reads the old one
            if not tries_left:
                raise
            time.sleep(0.05)
    say(f'{target}: {len(content):,} bytes, for {", ".join(m[0] for m in maps) or "no map, as nothing has changed"}')
    return target


def state_of(folder):
    """Return what tells whether a file of the mod has changed."""
    state = {}
    for path in folder.rglob('*'):
        try:
            if path.is_file():
                state[path] = path.stat().st_mtime_ns, path.stat().st_size
        except OSError:
            continue  # an editor has just replaced it
    return state


def play(project, name, game=(), only=(), say=print):
    """Keep a .delta file of the mod folder up to date while the game runs. The game reads it again with each map."""
    folder = mod_folder(project, name)
    target = (project / 'builds' / name / 'test.delta').resolve()
    seen, running = state_of(folder), None
    make_delta(project, name, target, only, say)
    if game:
        running = subprocess.Popen([str(part) for part in game], env={**os.environ, 'HALO2_PORT_DELTA': str(target)})
    else:
        say(f'Start the game with the setting HALO2_PORT_DELTA = {target}')
    say('Save a tag or a picture, then start the map again to see it. Ctrl+C ends this.')
    try:
        while running is None or running.poll() is None:
            time.sleep(0.5)
            now = state_of(folder)
            if now != seen:
                seen = now
                try:
                    make_delta(project, name, target, only, say)
                except (MapError, FieldError, PictureError, TextError, OSError) as error:
                    say(f'Not taken over yet: {error}')
    except KeyboardInterrupt:
        pass
    return running.returncode if running and running.poll() is not None else 0


def patch(one, tags, pictures):
    """Return (the bytes of the changed map, [(new place, original place, length)] of copied records, number of changed
    tags and pictures, [(what stays, why)])."""
    found, data, left, count = one.found, bytearray(one.found.data), [], 0
    room = NewRoom(found)
    for tag in found.tags:
        path, old, own = tags.get(f'{tag.group}:{tag.name}', (None, None, None))
        if not path or tag.place is None:
            continue
        kind, skipped = list(old)[1], []
        values = carry(old[kind], own[kind], one.values(tag), '', skipped)
        try:
            if kind == 'texts':
                changed = change_texts(found.data, found, one.tables, tag, values)
            else:
                content = one.bytes_of(tag)
                content.room, content.skipped, room.tag = room, [], tag.slot
                changed = write_tag(content, tag.group, values)
                data[tag.place:tag.place + tag.size] = content.data
                skipped += [(field, f'this map has no {value}') for field, value in content.skipped]
        except (FieldError, TextError) as error:
            raise MapError(f'{path}, in {one.name}: {error}') from None
        count += bool(changed)
        left += [(f'{path} {field}', why) for field, why in skipped]
    room.put_into(data)
    copies = room.copies + put_texts(data, one.tables)
    taken = set()
    for tag in found.tags:
        if tag.group != 'bitm' or tag.place is None:
            continue
        name = picture_path(tag, taken)
        for picture, (width, height, pixels) in pictures.items():
            number = number_of(picture.removesuffix('.png'), name)
            if number is not None:
                try:
                    replace_picture(data, found, tag, number, width, height, pixels)
                except PictureError as error:
                    raise MapError(f'data/{picture}, in {one.name}: {error}') from None
                count += 1
    seal(data, found.data)
    return bytes(data), copies, count, left


def number_of(picture, name):
    """Return which picture of the tag NAME a file is: name, or name_002 for the third. None if it is another tag's."""
    if picture.lower() == name.lower():
        return 0
    start, _, number = picture.rpartition('_')
    return int(number) if start.lower() == name.lower() and len(number) == 3 and number.isdigit() else None


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    commands = parser.add_subparsers(dest='command', required=True)
    one = commands.add_parser('setup', help='read all maps and write the reference tags and pictures')
    one.add_argument('maps', type=pathlib.Path, help="the folder with the game's original maps")
    one.add_argument('project', type=pathlib.Path)
    for name, text in (('new', 'start a mod'), ('list', 'list the tags and pictures, and which the mod has'),
                       ('edit', 'copy a default into the mod'), ('changes', 'list what a mod changes'),
                       ('reset', 'drop copies from the mod, so that the defaults count'), ('build', 'write the maps of a mod'),
                       ('delta', 'write the .delta file of a mod'), ('play', 'play the mod folder as it stands')):
        one = commands.add_parser(name, help=text)
        one.add_argument('project', type=pathlib.Path)
        one.add_argument('mod')
        if name == 'list':
            one.add_argument('text', nargs='?', default='', help='only paths with this text')
        if name in ('edit', 'reset'):
            one.add_argument('tags', nargs='+', help='such as battle_rifle.weapon')
        if name in ('build', 'delta', 'play'):
            one.add_argument('--maps', nargs='+', default=(), help='only these maps, such as lockout')
        if name == 'play':
            one.add_argument('--game', nargs=argparse.REMAINDER, default=(), help='the game and its own options')
    args = parser.parse_args()
    try:
        if args.command == 'setup':
            setup(args.maps, args.project)
        elif args.command == 'new':
            print(f'{new(args.project, args.mod)} is ready. Use edit to put a tag into it')
        elif args.command == 'list':
            show(args.project, args.mod, args.text)
        elif args.command == 'edit':
            edit(args.project, args.mod, args.tags)
        elif args.command == 'changes':
            changes(args.project, args.mod)
        elif args.command == 'reset':
            reset(args.project, args.mod, args.tags)
        elif args.command == 'build':
            build(args.project, args.mod, args.maps)
        elif args.command == 'delta':
            make_delta(args.project, args.mod, args.project / f'{args.mod}.delta', args.maps)
        else:
            sys.exit(play(args.project, args.mod, args.game, args.maps))
    except (MapError, FieldError, PictureError, TextError, DeltaError, OSError) as error:
        sys.exit(f'{type(error).__name__ if isinstance(error, OSError) else "Error"}: {error}')


if __name__ == '__main__':
    main()
