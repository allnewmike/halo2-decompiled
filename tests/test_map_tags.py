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

import map_file  # noqa: E402
import map_tags  # noqa: E402
import pictures  # noqa: E402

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
    assert {i for i in range(len(old)) if old[i] != new[i]} <= {at, *range(0x2d0, 0x2d4)}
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
    (lambda f: f['magazines'].append(f['magazines'][0]), 'add or remove'),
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
    changes = map_tags.rebuild(tmp_path / 'two')[1]
    assert [c[0] for c in changes] == ['weap:objects\\gun', 'weap:sounds\\bang']
    content['fields']['magazines'][0]['rounds_loaded_maximum'] = 72
    path.write_text(json.dumps(content))
    with pytest.raises(map_tags.MapError, match='another tag'):
        map_tags.rebuild(tmp_path / 'two')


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


@pytest.mark.skipif(not shutil.which('clang++'), reason='needs Clang')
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


def test_the_layouts_match_the_source():
    subprocess.run([sys.executable, str(TOOL / 'make_layouts.py'), '--check'], check=True)
