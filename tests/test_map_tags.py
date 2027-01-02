"""Test the tool that takes a map apart and puts it together again (tools/map_tags).

made_map writes a small map with the parts that the tool reads. Nothing in it is the game's.
Run pytest tests/test_map_tags.py.
"""
import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

import pytest

TOOL = Path(__file__).resolve().parents[1] / 'tools' / 'map_tags'
sys.path.insert(0, str(TOOL))

import delta  # noqa: E402
import make_pictures  # noqa: E402
import map_file  # noqa: E402
import map_tags  # noqa: E402
import pictures  # noqa: E402
import png_files
import project  # noqa: E402

BASE = map_file.TAG_MEMORY
WEAPON, MAGAZINE = 0x314, 0x5c  # a weapon's record and a magazine's, in bytes
PLACE, FIRST, SECOND, MEMORY = 0x1000, 0xc00, 0x200, 0x4000
GUN_AT, ROUNDS = 0x400, 0xa
GUN = 'tags/objects/gun.weap'


def made_map(names=('objects\\gun', 'sounds\\bang', 'level')):
    """A map with a weapon in the first block, a sound in the second and a section of the level in neither."""
    gun = bytearray(0x400)
    struct.pack_into('<I', gun, 0x12c, 1 << 22 | 1)  # can_dual_wield and a switch without a name
    struct.pack_into('<4sI', gun, 0xfc, b'!dns', 0xe1750001)  # impact_sound
    struct.pack_into('<f', gun, 0x4, 0.1)
    struct.pack_into('<Ii', gun, 0xcc, 10 << 24 | 2, -1)  # pickup_prompt and swap_prompt
    struct.pack_into('<iI', gun, 0x2c0, 1, BASE + GUN_AT + WEAPON)
    struct.pack_into('<h', gun, WEAPON + ROUNDS, 36)
    block = bytearray(FIRST + SECOND)
    struct.pack_into('<IiIiiIi4s', block, 0, BASE + 0x20, 0, BASE + 0x40, -1, -1, 0, 3, b'sgat')
    entries = ((b'paew', 0xe1740000, BASE + GUN_AT, len(gun)),
               (b'!dns', 0xe1750001, BASE + MEMORY - SECOND, 0x80), (b'psbs', 0xe1760002, 0, 0))
    for slot, entry in enumerate(entries):
        struct.pack_into('<4sIII', block, 0x40 + slot * 16, *entry)
    block[GUN_AT:GUN_AT + len(gun)] = gun
    block[FIRST:FIRST + 0x80] = bytes(range(0x80))
    text, places = b'', []
    for name in names:
        places.append(len(text))
        text += name.encode() + b'\0'
    size = PLACE + len(block)
    data = bytearray(size)
    struct.pack_into('<4siI', data, 0, b'daeh', 8, size)
    struct.pack_into('<4I', data, 0x10, PLACE, FIRST, SECOND, MEMORY)
    data[0x120:0x120 + len(map_file.BUILD)] = map_file.BUILD.encode()
    struct.pack_into('<4I', data, 0x2c0, len(names), 0x800, len(text), 0xa00)
    data[0x7fc:0x800] = b'toof'
    data[0x800:0x800 + len(text)] = text
    struct.pack_into(f'<{len(names)}i', data, 0xa00, *places)
    words = (b'', b'right_hand', b'gun_pickup')
    struct.pack_into('<4I', data, 0x164, len(words), 0x40, 0xb00, 0xb40)
    data[0xb40:0xb40 + 22] = b'\0'.join(words)
    struct.pack_into('<3i', data, 0xb00, 0, 1, 12)
    data[PLACE:] = block
    struct.pack_into('<I', data, 0x2d0, map_file.checksum(bytes(data[0x800:])))
    return bytes(data)


@pytest.fixture
def folder(tmp_path):
    (tmp_path / 'made.map').write_bytes(made_map())
    map_tags.unpack(tmp_path / 'made.map', tmp_path / 'made')
    return tmp_path / 'made'


def edit(folder, change):
    path = folder / (GUN + '.json')
    content = json.loads(path.read_text())
    change(content['fields'])
    path.write_text(json.dumps(content))


def test_an_unchanged_folder_gives_the_same_map(folder, tmp_path):
    changes, original = map_tags.pack(folder, tmp_path / 'new.map')
    assert (changes, original) == ([], True)
    assert (tmp_path / 'new.map').read_bytes() == made_map()


def test_a_weapon_reads_as_named_values(folder):
    fields = json.loads((folder / (GUN + '.json')).read_text())['fields']
    assert fields['magazines'][0]['rounds_loaded_maximum'] == 36
    assert fields['impact_sound'] == 'snd!:sounds\\bang'
    assert fields['object.cull_radius'] == 0.1
    assert fields['flags_at_12c']['can_dual_wield'] and fields['flags_at_12c']['bit_0']
    assert (folder / 'tags/sounds/bang.snd!.bin').read_bytes() == bytes(range(0x80))


def test_one_changed_value_changes_its_bytes_and_the_checksum(folder, tmp_path):
    edit(folder, lambda f: f['magazines'][0].update(rounds_loaded_maximum=72))
    changes, original = map_tags.pack(folder, tmp_path / 'new.map')
    assert changes == [('weap:objects\\gun', 'magazines[0].rounds_loaded_maximum', 36, 72)]
    assert not original
    old, new = made_map(), (tmp_path / 'new.map').read_bytes()
    at = PLACE + GUN_AT + WEAPON + ROUNDS
    assert {i for i in range(len(old)) if old[i] != new[i]} <= {at, *range(0x2d0, 0x2d8)}
    assert new[at] == 72
    assert map_file.checksum(new[0x800:]) == struct.unpack_from('<I', new, 0x2d0)[0]


def test_links_and_switches_can_change(folder, tmp_path):
    def change(fields):
        fields['impact_sound'] = None
        fields['detonation_damage'] = 'snd!:sounds\\bang'
        fields['flags_at_12c']['can_dual_wield'] = False
    edit(folder, change)
    map_tags.pack(folder, tmp_path / 'new.map')
    gun = (tmp_path / 'new.map').read_bytes()[PLACE + GUN_AT:]
    assert gun[0xfc:0x104] == b'!dns' + b'\xff' * 4
    assert gun[0x10c:0x114] == b'!dns' + struct.pack('<I', 0xe1750001)
    assert struct.unpack_from('<I', gun, 0x12c)[0] == 1


@pytest.mark.parametrize('change, words', [
    (lambda f: f['magazines'][0].update(rounds_loaded_maximum=40000), 'does not fit'),
    (lambda f: f['magazines'][0].update(rounds_loaded_maximum='many'), 'whole number'),
    (lambda f: f['magazines'][0].update(rounds=1), 'no such field'),
    (lambda f: f.update(magazines=3), 'list of records'),
    (lambda f: f.update(impact_sound='snd!:sounds\\none'), 'no tag'),
    (lambda f: f['flags_at_12c'].pop('can_dual_wield'), 'missing'),
])
def test_a_value_that_cannot_be_written_stops_the_build(folder, tmp_path, change, words):
    edit(folder, change)
    with pytest.raises(map_tags.MapError, match=words):
        map_tags.pack(folder, tmp_path / 'new.map')
    assert not (tmp_path / 'new.map').exists()


def test_words_read_as_words(folder, tmp_path):
    fields = json.loads((folder / (GUN + '.json')).read_text())['fields']
    assert (fields['pickup_prompt'], fields['swap_prompt'], fields['hand_marker_name']) == ('gun_pickup', None, '')
    edit(folder, lambda f: f.update(swap_prompt='right_hand', pickup_prompt=None))
    map_tags.pack(folder, tmp_path / 'new.map')
    new = (tmp_path / 'new.map').read_bytes()
    assert struct.unpack_from('<2I', new, PLACE + GUN_AT + 0xcc) == (0xffffffff, 10 << 24 | 1)


def test_tags_can_share_records(tmp_path):
    """The sound of the made-up map becomes a second weapon whose list leads to the first one's magazine."""
    data = bytearray(made_map())
    gun, length = PLACE + GUN_AT, 0x400
    struct.pack_into('<4sIII', data, PLACE + 0x50, b'paew', 0xe1750001, BASE + GUN_AT + length, length)
    data[gun + length:gun + 2 * length] = data[gun:gun + length]
    struct.pack_into('<I', data, 0x2d0, map_file.checksum(bytes(data[0x800:])))
    (tmp_path / 'two.map').write_bytes(data)
    map_tags.unpack(tmp_path / 'two.map', tmp_path / 'two')
    path = tmp_path / 'two/tags/sounds/bang.weap.json'
    content = json.loads(path.read_text())
    assert content['fields']['magazines'][0]['rounds_loaded_maximum'] == 36
    edit(tmp_path / 'two', lambda f: f['magazines'][0].update(rounds_loaded_maximum=72))
    map_tags.pack(tmp_path / 'two', tmp_path / 'new.map')
    map_tags.unpack(tmp_path / 'new.map', tmp_path / 'new')
    assert [json.loads((tmp_path / 'new' / 'tags' / name).read_text())['fields']['magazines'][0][
        'rounds_loaded_maximum'] for name in ('objects/gun.weap.json', 'sounds/bang.weap.json')] == [72, 36]


def test_records_can_be_added_and_removed(folder, tmp_path):
    edit(folder, lambda f: f['magazines'].append({**f['magazines'][0], 'rounds_loaded_maximum': 99}))
    changes, _ = map_tags.pack(folder, tmp_path / 'new.map')
    assert changes == [('weap:objects\\gun', 'magazines', '1 records', '2 records')]
    new, old = (tmp_path / 'new.map').read_bytes(), made_map()
    # The new records stand at the end of tag memory, and the header asks the game for that much more.
    assert len(new) == len(old) + 0x1000 == struct.unpack_from('<I', new, 8)[0]
    assert struct.unpack_from('<2I', new, 0x18) == (SECOND + 0x1000, MEMORY + 0x1000)
    assert struct.unpack_from('<iI', new, PLACE + GUN_AT + 0x2c0) == (2, BASE + MEMORY)
    map_tags.unpack(tmp_path / 'new.map', tmp_path / 'new')
    fields = json.loads((tmp_path / 'new' / (GUN + '.json')).read_text())['fields']
    assert [m['rounds_loaded_maximum'] for m in fields['magazines']] == [36, 99]
    edit(tmp_path / 'new', lambda f: f['magazines'].pop(0))
    map_tags.pack(tmp_path / 'new', tmp_path / 'last.map')
    map_tags.unpack(tmp_path / 'last.map', tmp_path / 'last')
    fields = json.loads((tmp_path / 'last' / (GUN + '.json')).read_text())['fields']
    assert [m['rounds_loaded_maximum'] for m in fields['magazines']] == [99]


def map_with_texts():
    """The made-up map with the globals tag instead of the sound and a list of texts instead of the level. The list has
    the word gun_pickup in English and German."""
    data, at = bytearray(made_map()), PLACE + FIRST
    data += bytes(0x1000)  # more of the second block, which then starts at the same place
    second = SECOND + 0x1000
    struct.pack_into('<2I', data, 0x18, second, MEMORY)
    start = BASE + MEMORY - second
    struct.pack_into('<4sIII', data, PLACE + 0x50, b'gtam', 0xe1750001, start, 0x400)
    struct.pack_into('<4sIII', data, PLACE + 0x60, b'cinu', 0xe1760002, start + 0x400, 0x34)
    data[at:at + 0x80] = bytes(0x80)
    text = 'Take it\0'.encode() + 'Größe\0'.encode()
    struct.pack_into('<2I', data, 0xc00, 10 << 24 | 2, 0)
    struct.pack_into('<2I', data, 0xc40, 10 << 24 | 2, 8)
    data[0xc80:0xc80 + len(text)] = text
    struct.pack_into('<4I', data, at + 0x188 + 8, 1, len(text), 0xc00, 0xc80)
    struct.pack_into('<4I', data, at + 0x188 + 2 * 0x1c + 8, 1, len(text), 0xc40, 0xc80)
    struct.pack_into('<2h', data, at + 0x410, 0, 1)
    struct.pack_into('<2h', data, at + 0x418, 0, 1)
    struct.pack_into('<I', data, 8, len(data))
    struct.pack_into('<I', data, 0x2d0, map_file.checksum(bytes(data[0x800:])))
    return bytes(data)


def test_texts_can_change(tmp_path):
    (tmp_path / 'made.map').write_bytes(map_with_texts())
    map_tags.unpack(tmp_path / 'made.map', tmp_path / 'made')
    assert map_tags.rebuild(tmp_path / 'made')[1:] == ([], True)
    path = tmp_path / 'made/tags/level.unic.json'
    content = json.loads(path.read_text(encoding='utf-8'))
    assert content['texts'] == {'gun_pickup': {'english': 'Take it', 'german': 'Größe'}}
    content['texts']['gun_pickup']['english'] = 'A much longer text than the one before, 好'
    path.write_text(json.dumps(content))
    changes, _ = map_tags.pack(tmp_path / 'made', tmp_path / 'new.map')
    assert changes == [('unic:level', 'gun_pickup.english', 'Take it', content['texts']['gun_pickup']['english'])]
    map_tags.unpack(tmp_path / 'new.map', tmp_path / 'new')
    assert json.loads((tmp_path / 'new/tags/level.unic.json').read_text(encoding='utf-8')) == content
    for texts, words in (({'english': 'x' * 256}, 'at most 255'), ({'french': 'x'}, 'no such text')):
        content['texts']['gun_pickup'] = texts
        path.write_text(json.dumps(content))
        with pytest.raises(map_tags.MapError, match=words):
            map_tags.rebuild(tmp_path / 'made')


@pytest.fixture
def work(tmp_path):
    """A project of two maps with the same weapon. In the second one it has another speed and lacks its sound."""
    (tmp_path / 'maps').mkdir()
    (tmp_path / 'maps/one.map').write_bytes(made_map())
    data = bytearray(made_map())
    struct.pack_into('<I', data, PLACE + GUN_AT + 0x100, 0xffffffff)
    struct.pack_into('<h', data, PLACE + GUN_AT + WEAPON + ROUNDS, 12)
    struct.pack_into('<I', data, 0x2d0, map_file.checksum(bytes(data[0x800:])))
    (tmp_path / 'maps/two.map').write_bytes(data)
    project.setup(tmp_path / 'maps', tmp_path / 'work')
    project.new(tmp_path / 'work', 'mine')
    project.edit(tmp_path / 'work', 'mine', ['gun.weapon'])
    return tmp_path / 'work'


WEAPON_FILE = 'tags/objects/gun.weapon.json'


def edit_mod(work, change):
    path = work / 'mods/mine' / WEAPON_FILE
    content = json.loads(path.read_text())
    change(content['fields'])
    path.write_text(json.dumps(content))


def gun_in(path):
    found = project.Map(path)
    return found.values(next(t for t in found.found.tags if t.group == 'weap'))


def test_setup_writes_a_shared_tag_once(work):
    entry = json.loads((work / 'project.json').read_text())['tags']
    assert entry == {WEAPON_FILE: {'tag': 'weap:objects\\gun', 'maps': ['one', 'two'],
                                   'different': {'two': ['magazines[0].rounds_loaded_maximum']}}}
    assert not (work / WEAPON_FILE).stat().st_mode & 0o222
    assert (work / 'mods/mine' / WEAPON_FILE).stat().st_mode & 0o200


def test_a_mod_changes_every_map_with_the_tag(work):
    assert project.build(work, 'mine') == []
    edit_mod(work, lambda f: f.update(pickup_prompt=None, impact_sound=None))
    one, two = project.build(work, 'mine')
    assert [gun_in(p)['pickup_prompt'] for p in (one, two)] == [None, None]
    # What the mod does not change stays as each map has it.
    assert [gun_in(p)['magazines'][0]['rounds_loaded_maximum'] for p in (one, two)] == [36, 12]
    assert project.build(work, 'mine', ['two']) == [two]


def test_a_delta_gives_the_maps_that_build_writes(work):
    edit_mod(work, lambda f: f['magazines'].append(f['magazines'][0] | {'rounds_loaded_maximum': 72}))
    built = project.build(work, 'mine')
    data = project.make_delta(work, 'mine', work / 'mine.delta').read_bytes()
    about, maps = delta.read_delta(data)
    assert about == {'name': 'mine'} and list(maps) == ['one', 'two']
    for path in built:
        assert delta.apply(data, path.stem, (work.parent / 'maps' / path.name).read_bytes()) == path.read_bytes()
    # The old magazine is copied from the player's own map, so the file need not hold it.
    assert all(any(kind == delta.COPY for _, _, kind, _ in pieces) for _, _, _, pieces in maps.values())
    assert delta.apply(data, 'three', b'as it was') == b'as it was'


def test_a_delta_is_checked(work):
    edit_mod(work, lambda f: f.update(pickup_prompt=None))
    data = project.make_delta(work, 'mine', work / 'mine.delta').read_bytes()
    with pytest.raises(delta.DeltaError, match='another version'):
        delta.apply(data, 'one', (work.parent / 'maps/two.map').read_bytes())
    with pytest.raises(delta.DeltaError, match='no .delta file'):
        delta.read_delta(b'x' * len(data))
    with pytest.raises(delta.DeltaError, match='damaged'):
        delta.read_delta(data[:70])


def test_two_equal_changes_still_mark_the_map(work):
    data = (work.parent / 'maps/one.map').read_bytes()
    new = bytearray(data)
    new[0x900:0x904] = new[0x910:0x914] = bytes(a ^ 1 for a in data[0x900:0x904])
    assert data[0x900:0x904] == data[0x910:0x914]
    map_file.seal(new, data)
    assert new[0x2d0:0x2d4] == data[0x2d0:0x2d4] and new[0x2d4:0x2d8] != data[0x2d4:0x2d8]


def test_play_follows_the_mod_folder(work, monkeypatch):
    edit_mod(work, lambda f: f.update(pickup_prompt=None))
    path, good = work / 'mods/mine' / WEAPON_FILE, work / 'builds/mine/test.delta'
    text, seen, lines = path.read_text(), [], []

    def next_edit(_):
        seen.append(good.read_bytes())
        if len(seen) == 1:
            path.write_text(text[:100])  # an editor is in the middle of it
        elif len(seen) == 2:
            path.write_text(text.replace('"rounds_loaded_maximum": 36', '"rounds_loaded_maximum": 72'))
        elif len(seen) == 3:
            raise KeyboardInterrupt
    monkeypatch.setattr(project.time, 'sleep', next_edit)
    assert project.play(work, 'mine', say=lines.append) == 0
    assert seen[0] == seen[1] != seen[2]
    assert sum(line.startswith('Not taken over yet: ') for line in lines) == 1


def test_play_starts_the_game_with_the_mod(work):
    show = 'import os; open("seen", "w").write(os.environ["HALO2_PORT_DELTA"])'
    code = f'import os; os.chdir({str(work)!r}); {show}'
    assert project.play(work, 'mine', [sys.executable, '-c', code], say=lambda line: None) == 0
    assert (work / 'seen').read_text() == str(work.resolve() / 'builds/mine/test.delta')


def test_what_a_map_lacks_is_said(work):
    lines = []
    data = bytearray((work.parent / 'maps/two.map').read_bytes())
    struct.pack_into('<4s', data, PLACE + 0x50, b'mtib')  # the second map no longer has the sound
    data[PLACE + FIRST:PLACE + FIRST + 0x80] = bytes(0x80)
    struct.pack_into('<I', data, 0x2d0, map_file.checksum(bytes(data[0x800:])))
    (work.parent / 'maps/two.map').write_bytes(data)
    with pytest.raises(map_file.MapError, match='Run setup again'):
        edit_mod(work, lambda f: f.update(pickup_prompt=None))
        project.build(work, 'mine')
    project.setup(work.parent / 'maps', work)
    edit_mod(work, lambda f: f.update(detonation_damage='snd!:sounds\\bang'))
    project.build(work, 'mine', say=lines.append)
    assert any('this map has no snd!:sounds\\bang' in line for line in lines)


def test_reset_gives_the_default_again(work):
    edit_mod(work, lambda f: f['magazines'][0].update(rounds_loaded_maximum=72))
    lines = []
    project.changes(work, 'mine', lines.append)
    assert lines == [f'{WEAPON_FILE}  (in one, two)', '    magazines[0].rounds_loaded_maximum: 36 -> 72']
    project.reset(work, 'mine', ['gun.weapon'])
    assert not (work / 'mods/mine' / WEAPON_FILE).exists()
    lines.clear()
    project.show(work, 'mine', 'gun', lines.append)
    assert lines == ['default  tags/objects/gun.weapon']
    with pytest.raises(map_file.MapError, match='no such tag'):
        project.edit(work, 'mine', ['pistol.weapon'])


def test_setup_again_keeps_the_mods(work):
    edit_mod(work, lambda f: f['magazines'][0].update(rounds_loaded_maximum=72))
    data = bytearray(made_map())
    struct.pack_into('<I', data, PLACE + GUN_AT + 0xcc, 0xffffffff)
    struct.pack_into('<I', data, 0x2d0, map_file.checksum(bytes(data[0x800:])))
    (work.parent / 'maps/one.map').write_bytes(data)
    (work.parent / 'maps/two.map').unlink()
    project.setup(work.parent / 'maps', work)
    fields = json.loads((work / 'mods/mine' / WEAPON_FILE).read_text())['fields']
    assert (fields['pickup_prompt'], fields['magazines'][0]['rounds_loaded_maximum']) == (None, 72)


@pytest.mark.parametrize('name', ['', '..', 'a/b', 'a\\b', 'c:x', 'mine'])
def test_a_mod_needs_a_plain_new_name(work, name):
    with pytest.raises(map_file.MapError):
        project.new(work, name)


def test_names_cannot_leave_the_folder(tmp_path):
    (tmp_path / 'made.map').write_bytes(made_map(('..\\..\\C:\\gun', 'con\\BANG', 'x')))
    map_tags.unpack(tmp_path / 'made.map', tmp_path / 'made')
    assert (tmp_path / 'made/tags/C_/gun.weap.bin').exists()
    assert (tmp_path / 'made/tags/_con/BANG.snd!.bin').exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ['made', 'made.map']


def test_a_piece_outside_the_folder_is_refused(folder, tmp_path):
    path = folder / 'map.json'
    path.write_text(path.read_text().replace(GUN + '.bin', '../made.map'))
    with pytest.raises(map_tags.MapError, match='outside'):
        map_tags.rebuild(folder)


@pytest.mark.parametrize('at, value, words', [
    (0, b'x', 'not a Halo 2 map'), (0x120, b'1', 'another version'), (8, b'\x01', 'header says'),
    (PLACE + 0x1c, b'x', 'list of tags'), (PLACE + 0x500, b'x', 'checksum')])
def test_a_damaged_map_is_refused(tmp_path, at, value, words):
    data = bytearray(made_map())
    data[at:at + 1] = value
    (tmp_path / 'bad.map').write_bytes(data)
    with pytest.raises(map_tags.MapError, match=words):
        map_tags.unpack(tmp_path / 'bad.map', tmp_path / 'bad')
    assert not (tmp_path / 'bad').exists()


def test_nothing_is_written_over(folder, tmp_path):
    with pytest.raises(map_tags.MapError, match='already has files'):
        map_tags.unpack(tmp_path / 'made.map', folder)
    with pytest.raises(map_tags.MapError, match='already exists'):
        map_tags.pack(folder, tmp_path / 'made.map')


def picture(data, width, height, form, flags=0, kind=0, place=0, files=lambda name: None):
    """Read one made-up picture whose pixels are DATA. Return (width, pixels), or (0, why not)."""
    element = bytearray(pictures.ELEMENT_BYTES)
    struct.pack_into('<hhbBhhH', element, 4, width, height, 1, 0, kind, form, flags)
    struct.pack_into('<I', element, pictures.PLACE_AT, place)
    struct.pack_into('<i', element, pictures.SIZE_AT, len(data))

    class Found:
        pass
    found, tag = Found(), Found()
    found.data = data + struct.pack('<iI', 1, 0)
    found.bytes_at = lambda address, size: bytes(element)
    tag.place = len(data) - pictures.ELEMENTS_AT
    return [(w, pixels) for _, w, _, pixels in pictures.pictures_of(found, tag, files)]


def grays(pixels):
    return list(pixels[::4])


def test_pictures_are_put_in_rows():
    assert grays(picture(bytes(range(8)), 4, 2, 1)[0][1]) == [0, 1, 4, 5, 2, 3, 6, 7]
    linear = bytes((1, 2, 3)) + bytes(61) + bytes((4, 5, 6)) + bytes(61)
    assert grays(picture(linear, 3, 2, 1, pictures.LINEAR)[0][1]) == [1, 2, 3, 4, 5, 6]


def test_compressed_pictures():
    red_to_blue = struct.pack('<HHI', 0xf800, 0x001f, 0b11100100)
    [(_, pixels)] = picture(red_to_blue, 4, 4, 14)
    assert [tuple(pixels[i:i + 4]) for i in range(0, 16, 4)] == [
        (255, 0, 0, 255), (0, 0, 255, 255), (170, 0, 85, 255), (85, 0, 170, 255)]
    clear = struct.pack('<HHI', 0x001f, 0xf800, 3)
    assert picture(clear, 4, 4, 14)[0][1][:4] == bytes(4)
    [(_, pixels)] = picture(bytes((255, 0)) + (0b010_001_000).to_bytes(6, 'little') + red_to_blue, 4, 4, 16)
    assert list(pixels[3:12:4]) == [255, 0, 218]


def test_pictures_say_why_they_are_left_out():
    assert picture(bytes(4), 4, 4, 1) == [(0, 'there are fewer bytes than the picture needs')]
    assert picture(bytes(16), 4, 4, 1, place=2 << 30) == [(0, 'its pixels are in shared.map')]
    assert picture(bytes(16), 4, 4, 1, place=2 << 30, files=lambda name: bytes(16))[0][0] == 4
    assert picture(bytes(16), 4, 4, 1, kind=1)[0][0] == 0


def colors(width, height):
    return b''.join(bytes((x * 255 // (width - 1), y * 255 // (height - 1), 128, 255 - x))
                    for y in range(height) for x in range(width))


def test_png_files_come_back_the_same():
    pixels = colors(16, 8)
    assert png_files.read_png(png_files.as_png(16, 8, pixels)) == (16, 8, pixels)


@pytest.mark.parametrize('kind, values, wanted', [
    (1, (5, 1, 1), (5, 6, 7)), (2, (1, 1, 1), (11, 21, 31)), (3, (5, 0, 0), (10, 15, 22)),
    (4, (0, 0, 0), (10, 20, 30))])
def test_png_rows_with_filters(kind, values, wanted):
    import zlib
    rows = bytes((0, 10, 20, 30, kind, *values))
    data = png_files.MARK
    for name, content in ((b'IHDR', struct.pack('>IIBBBBB', 3, 2, 8, 0, 0, 0, 0)), (b'IDAT', zlib.compress(rows))):
        data += struct.pack('>I', len(content)) + name + content + bytes(4)
    assert grays(png_files.read_png(data)[2]) == [10, 20, 30, *wanted]


def test_a_damaged_png_is_refused():
    good = png_files.as_png(4, 4, bytes(64))
    for bad in (b'', good[:30], good[:45] + bytes(20), good.replace(b'\x08\x06\0\0\0', b'\x10\x06\0\0\0')):
        with pytest.raises(png_files.PngError):
            png_files.read_png(bad)


@pytest.mark.parametrize('form', [0, 1, 2, 3, 6, 8, 9, 10, 11, 17, 22])
def test_plain_formats_keep_their_bytes(form):
    size = pictures.PLAIN[form][0] if form in pictures.PLAIN else 1
    data = b''.join(struct.pack('<I', i * 0x1030507 & 0x00ffffff if form == 10 else i * 0x3010507 & 0xffffffff)[:size]
                    for i in range(64))
    [(_, pixels)] = picture(data, 8, 8, form)
    again = make_pictures.encode(8, 8, pixels, form, 0)
    assert picture(again, 8, 8, form) == [(8, pixels)]


@pytest.mark.parametrize('form', [14, 15, 16])
def test_compressed_formats_stay_close(form):
    pixels = colors(16, 16)
    [(_, after)] = picture(make_pictures.encode(16, 16, pixels, form, 0), 16, 16, form)
    assert sum(abs(a - b) for a, b in zip(pixels, after)) / len(pixels) < 10


def map_with_a_picture():
    """The made-up map with a picture of 8 by 8 pixels instead of the sound, and a small copy of 4 by 4."""
    data, at = bytearray(made_map()), PLACE + FIRST
    struct.pack_into('<4s', data, PLACE + 0x50, b'mtib')
    data[at:at + 0x100] = bytes(0x100)
    struct.pack_into('<I', data, PLACE + 0x5c, 0x100)
    struct.pack_into('<iI', data, at + 0x44, 1, BASE + MEMORY - SECOND + 0x4c)
    element = at + 0x4c
    struct.pack_into('<hhbBhhH', data, element + 4, 8, 8, 1, 0, 0, 1, 8)
    struct.pack_into('<3I', data, element + 0x1c, 0xbc0, 0xffffffff, 0xffffffff)
    struct.pack_into('<3i', data, element + 0x34, 64, 0, 0)
    struct.pack_into('<IiHHHH', data, element + 0x60, 0, 16, 1, 4, 4, 1)
    struct.pack_into('<2I', data, 0x158, 0xb80, 16)
    struct.pack_into('<I', data, 0x2d0, map_file.checksum(bytes(data[0x800:])))
    return bytes(data)


def test_a_changed_picture_goes_into_the_map(tmp_path):
    (tmp_path / 'made.map').write_bytes(map_with_a_picture())
    map_tags.unpack(tmp_path / 'made.map', tmp_path / 'made')
    drawn = b''.join(bytes((i, i, i, 255)) for i in range(64))
    path = tmp_path / 'made' / 'pictures' / 'sounds' / 'bang.png'
    path.parent.mkdir(parents=True)
    path.write_bytes(png_files.as_png(8, 8, drawn))
    changes, original = map_tags.pack(tmp_path / 'made', tmp_path / 'new.map')
    assert (changes, original) == ([('bitm:sounds\\bang', 'picture 0', None, None)], False)
    new = (tmp_path / 'new.map').read_bytes()
    assert len(new) == struct.unpack_from('<I', new, 8)[0] == len(made_map()) + 0x200
    assert new[0xb80:0xb84] == bytes((5, 7, 21, 23))
    assert map_tags.pictures(tmp_path / 'new.map', tmp_path / 'out') == (1, {})
    assert png_files.read_png((tmp_path / 'out/sounds/bang.png').read_bytes())[2] == drawn


@pytest.mark.parametrize('name, width, words', [('bang', 4, 'must stay 8 by 8'), ('bong', 8, 'no picture with')])
def test_a_picture_that_does_not_fit_is_refused(tmp_path, name, width, words):
    (tmp_path / 'made.map').write_bytes(map_with_a_picture())
    map_tags.unpack(tmp_path / 'made.map', tmp_path / 'made')
    path = tmp_path / 'made' / 'pictures' / 'sounds' / (name + '.png')
    path.parent.mkdir(parents=True)
    path.write_bytes(png_files.as_png(width, 8, bytes(width * 32)))
    with pytest.raises(map_file.MapError, match=words):
        map_tags.pack(tmp_path / 'made', tmp_path / 'new.map')


@pytest.mark.skipif(not shutil.which('clang++'), reason='needs Clang')
def test_the_layouts_match_the_source():
    subprocess.run([sys.executable, str(TOOL / 'make_layouts.py'), '--check'], check=True)
