"""Takes a Halo 2 (Xbox) map file apart into tag files, and puts a changed folder back together as a map.

    python tools/map_tags/map_tags.py unpack lockout.map lockout       write the folder lockout
    python tools/map_tags/map_tags.py changes lockout                  list what you have changed
    python tools/map_tags/map_tags.py pack lockout new/lockout.map     write a new map
    python tools/map_tags/map_tags.py pictures lockout.map pictures    write the map's pictures as PNG files

README.md beside this file says what the folder holds. It holds parts of the game: share your changes, not the folder.
Python 3.9 or later, and nothing else. Start at unpack and pack.
"""
import argparse
import hashlib
import json
import pathlib
import re
import struct
import sys

from make_pictures import replace_picture
from map_file import CHECKSUM_AT, HEADER_BYTES, MapError, MapFile, NewRoom, checksum
from pictures import PictureError, pictures_of
from png_files import PngError, as_png, read_png
from tag_fields import FieldError, TagBytes, read_tag, write_tag
from texts import TextError, change_texts, put_texts, tables_of, texts_of

FORMAT = 1
INDEX = 'map.json'
PICTURES = 'pictures'  # the folder for changed pictures, below the map's
LENGTH_AT = 8  # the length of the file, in its header
# Names that Windows keeps for devices, with any ending
DEVICES = re.compile(r'(con|prn|aux|nul|com\d|lpt\d)(\.|$)', re.I)


def safe_path(tag, taken, ending=''):
    """Return the path of a tag's files below tags/, without .json or .bin. The map's names use \\ between folders. A name
    can have characters that a file cannot, or lead out of the folder."""
    parts = [re.sub(r'[^\w !#$%&\'()+,.=@\[\]^{}~-]', '_', p, flags=re.A).strip(' .') for p in tag.name.split('\\')]
    parts = ['_' + p if DEVICES.match(p) else p for p in parts if p] or [f'tag_{tag.slot}']
    path = 'tags/' + '/'.join(parts) + '.' + (ending or re.sub(r'[^\w!+]', '_', tag.group, flags=re.A).strip())
    if path.lower() in taken:
        path += f'.{tag.slot}'
    taken.add(path.lower())
    return path


def unpack(map_path, folder):
    """Write the folder for a map. Return (number of tags, number of readable tag files)."""
    data = map_path.read_bytes()
    found = MapFile(data)
    if checksum(data[HEADER_BYTES:]) != found.stored_checksum:
        raise MapError('the checksum is wrong. The file is damaged, or somebody changed it')
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise MapError(f'{folder} already has files in it')
    taken, tags, pieces, readable = set(), [], [], 0
    placed = sorted((t for t in found.tags if t.place is not None), key=lambda t: t.place)
    done = 0
    for tag in placed:
        if tag.place < done:
            raise MapError(f'the tag {tag.name} overlaps the one before it')
        if tag.place > done:
            pieces.append({'file': f'rest/{done:08x}.bin', 'size': tag.place - done})
        path = safe_path(tag, taken)
        pieces.append({'file': path + '.bin', 'size': tag.size, 'tag': tag.slot})
        done = tag.place + tag.size
    if done < len(data):
        pieces.append({'file': f'rest/{done:08x}.bin', 'size': len(data) - done})
    at = 0
    by_slot, tables = {t.slot: t for t in found.tags}, tables_of(data, found)
    for piece in pieces:
        content = data[at:at + piece['size']]
        write(folder / piece['file'], content)
        at += piece['size']
        if 'tag' in piece:
            tag = by_slot[piece['tag']]
            if tag.group == 'unic':
                name, values = 'texts', texts_of(data, found, tables, tag) if tables else None
            else:
                name, values = 'fields', read_tag(
                    TagBytes(content, tag.address, found.tags, found.words, found.bytes_at), tag.group)
            if values is not None:
                write(folder / (piece['file'].removesuffix('.bin') + '.json'),
                      as_json({'tag': f'{tag.group}:{tag.name}', name: values}))
                readable += 1
    tags = [{'slot': t.slot, 'group': t.group, 'name': t.name} for t in found.tags]
    write(folder / INDEX, as_json({'format': FORMAT, 'map': map_path.name, 'sha256': hashlib.sha256(data).hexdigest(),
                                   'pieces': pieces, 'tags': tags}))
    return len(tags), readable


def pictures(map_path, folder, only=''):
    """Write the pictures whose names contain ONLY. Return (number of files, {why not: [names]}).
    Shared pixels come from mainmenu.map and shared.map in the map's own folder."""
    found, opened = MapFile(map_path.read_bytes()), {}
    if folder.exists() and (not folder.is_dir() or any(folder.iterdir())):
        raise MapError(f'{folder} already has files in it')

    def files(name):
        if name not in opened:
            path = map_path.with_name(name)
            opened[name] = MapFile(path.read_bytes()).data if path.exists() else None
        return opened[name]
    taken, written, missing = set(), 0, {}
    for tag in found.tags:
        if tag.group != 'bitm' or tag.place is None:
            continue
        path = picture_path(tag, taken)
        if only.lower() not in tag.name.lower():
            continue
        for ending, width, height, pixels in pictures_of(found, tag, files):
            if width:
                write(folder / f'{path}{ending}.png', as_png(width, height, pixels))
                written += 1
            else:
                missing.setdefault(pixels, []).append(tag.name + ending)
    return written, missing


def write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)


def as_json(value):
    return (json.dumps(value, indent=1, ensure_ascii=False) + '\n').encode('utf-8')


def rebuild(folder):
    """Return (the bytes of the map, [(tag, field, old value, new value)], whether the map is the original).
    A changed list that other tags share gets a copy of its own, so those tags keep their values."""
    index = json.loads((folder / INDEX).read_text(encoding='utf-8'))
    if index.get('format') != FORMAT:
        raise MapError(f'{folder / INDEX} is from another version of this tool')
    data = bytearray()
    for piece in index['pieces']:
        content = piece_path(folder, piece).read_bytes()
        if len(content) != piece['size']:
            raise MapError(f'{piece["file"]} has {len(content)} bytes, not {piece["size"]}. '
                           'This tool cannot change the length of a tag yet')
        data += content
    found = MapFile(bytes(data))
    by_slot, at, changes = {t.slot: t for t in found.tags}, 0, []
    tables, room = tables_of(found.data, found), NewRoom(found)
    for piece in index['pieces']:
        path = piece_path(folder, piece).with_suffix('.json')
        if 'tag' in piece and path.exists():
            tag = by_slot[piece['tag']]
            content = TagBytes(data[at:at + piece['size']], tag.address, found.tags, found.words, found.bytes_at)
            content.room, room.tag = room, tag.slot
            try:
                values = json.loads(path.read_text(encoding='utf-8'))
                if tag.group == 'unic':
                    changed = change_texts(found.data, found, tables, tag, values['texts'])
                else:
                    changed = write_tag(content, tag.group, values['fields'])
            except (FieldError, TextError, ValueError, KeyError) as error:
                raise MapError(f'{path}: {error}') from None
            data[at:at + piece['size']] = content.data
            changes += [(f'{tag.group}:{tag.name}', *change) for change in changed]
        at += piece['size']
    size = len(data)
    room.put_into(data)
    put_texts(data, tables)
    changes += put_pictures(data, found, folder / PICTURES)
    if len(data) != size:
        struct.pack_into('<I', data, LENGTH_AT, len(data))
    struct.pack_into('<I', data, CHECKSUM_AT, checksum(bytes(data[HEADER_BYTES:])))
    return bytes(data), changes, hashlib.sha256(data).hexdigest() == index['sha256']


def put_pictures(data, found, folder):
    """Put every PNG file of FOLDER into the map. The names are those that the pictures command gives. Return the
    changes, without values."""
    if not folder.is_dir():
        return []
    paths, taken, changes = {}, set(), []
    for tag in found.tags:
        if tag.group == 'bitm' and tag.place is not None:
            paths[picture_path(tag, taken).lower()] = tag
    for path in sorted(folder.rglob('*.png')):
        name = path.relative_to(folder).as_posix().removesuffix('.png').lower()
        tag, number = paths.get(name), 0
        if not tag and re.search(r'_\d{3}$', name):
            tag, number = paths.get(name[:-4]), int(name[-3:])
        if not tag:
            raise MapError(f'{path}: the map has no picture with this name')
        try:
            replace_picture(data, found, tag, number, *read_png(path.read_bytes()))
        except (PictureError, PngError) as error:
            raise MapError(f'{path}: {error}') from None
        changes.append((f'bitm:{tag.name}', f'picture {number}', None, None))
    return changes


def picture_path(tag, taken):
    return safe_path(tag, taken).removeprefix('tags/').removesuffix('.bitm')


def piece_path(folder, piece):
    """Return the path of a piece. map.json can come from somebody else, so the path must stay in the folder."""
    path = folder / piece['file']
    if folder.resolve() not in path.resolve().parents:
        raise MapError(f'{piece["file"]} is outside {folder}')
    return path


def pack(folder, map_path):
    """Write the map of a folder. Return (changes, whether the map is the original)."""
    if map_path.exists():
        raise MapError(f'{map_path} already exists. This tool never writes over a map')
    data, changes, original = rebuild(folder)
    write(map_path, data)
    return changes, original


def say_changes(changes, original):
    for tag, field, old, new in changes:
        print(f'{tag}  {field}' + ('' if old is None and new is None else f': {json.dumps(old)} -> {json.dumps(new)}'))
    if original:
        print('The same as the original map, byte for byte.')
    elif not changes:
        print('A .bin file differs from the original map.')


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    commands = parser.add_subparsers(dest='command', required=True)
    one = commands.add_parser('unpack', help='write a folder of tag files')
    one.add_argument('map', type=pathlib.Path)
    one.add_argument('folder', type=pathlib.Path)
    two = commands.add_parser('pack', help='write a new map from the folder')
    two.add_argument('folder', type=pathlib.Path)
    two.add_argument('map', type=pathlib.Path)
    three = commands.add_parser('changes', help='list the changes in the folder')
    three.add_argument('folder', type=pathlib.Path)
    four = commands.add_parser('pictures', help="write a map's pictures as PNG files")
    four.add_argument('map', type=pathlib.Path)
    four.add_argument('folder', type=pathlib.Path)
    four.add_argument('--only', default='', help='only pictures with this text in the name, such as battle_rifle')
    args = parser.parse_args()
    try:
        if args.command == 'unpack':
            tags, readable = unpack(args.map, args.folder)
            print(f'{tags} tags, {readable} of them as readable .json files, in {args.folder}')
        elif args.command == 'pictures':
            written, missing = pictures(args.map, args.folder, args.only)
            print(f'{written} pictures in {args.folder}')
            for why, names in missing.items():
                print(f'{len(names)} left out, such as {names[0]}: {why}')
        elif args.command == 'pack':
            say_changes(*pack(args.folder, args.map))
        else:
            say_changes(*rebuild(args.folder)[1:])
    except (MapError, FieldError, PictureError, TextError, OSError) as error:
        sys.exit(f'{type(error).__name__ if isinstance(error, OSError) else "Error"}: {error}')


if __name__ == '__main__':
    main()
