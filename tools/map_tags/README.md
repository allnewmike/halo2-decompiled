# Take a map apart and put it back together

A Halo 2 map file holds tags: the weapons, vehicles, sounds and other records that the game reads.
This tool writes them as files from your own copy of the game, and makes a new map from the files you changed.
It needs Python 3.9 or later and nothing else.

    python tools/map_tags/map_tags.py unpack lockout.map lockout
    python tools/map_tags/map_tags.py changes lockout
    python tools/map_tags/map_tags.py pack lockout new/lockout.map
    python tools/map_tags/map_tags.py pictures lockout.map pictures

To get the maps out of a disc image, use [xiso_extract.py](../xiso_extract.py).
An unchanged folder gives the same map, byte for byte. The tool never writes over a map.
Keep a copy of the original map before you put a changed one in the game's `maps` folder.

**Share your changes, not the folder or the map.** Both hold parts of the game.

## What is in the folder

| File | What it is |
| --- | --- |
| `tags/…/battle_rifle.weap.json` | the tag as named values. Edit this one |
| `tags/…/battle_rifle.weap.bin` | the tag's own bytes, including those nobody has named yet |
| `pictures/` | your changed pictures. Make this folder yourself |
| `rest/` | the parts of the map outside its tags, such as streamed pictures, models and sounds |
| `map.json` | the order of the pieces, and the list of all tags |

Each tag has a `.bin` file. These kinds of tag also have a `.json` file:

| Ending | What it describes |
| --- | --- |
| `.weap` | weapons: ammunition, rate of fire, spread |
| `.proj` | projectiles: speed, range, fuse, what they do on impact |
| `.jpt!` | damage: amount, radius, how it shakes the camera |
| `.vehi` | vehicles: speed, gears, seats, wheels |
| `.bipd` | bodies of players and characters: jump, camera height, size, flinching |
| `.hlmt` | models: health, shields, what can break, and which shape, skeleton and animations they use |
| `.char` | computer-controlled characters: health, senses, aim, grenades, boarding |
| `.styl` | fighting styles of those characters |
| `.eqip` | pickups such as grenades and powerups |
| `.itmc` | what a pickup spot in a level gives, and how often |

`pack` starts from the `.bin` files and writes each value of the `.json` file that differs. A tag file looks like this:

```json
{
 "tag": "weap:objects\\weapons\\example",
 "fields": {
  "impact_sound": "snd!:sounds\\example",
  "flags_at_12c": {"can_dual_wield": true},
  "magazines": [{"initial_rounds": 90, "rounds_loaded_maximum": 30}]
 }
}
```

The names come from the game's source, where for example
[weapon_definition.h](../../include/weapons/weapon_definition.h) says what each one does.

Tags with equal records can share one copy in the map. `changes` and `pack` name the other tags that a change reaches.
Records that belong to another tag can be read but not changed.

## Pictures

`pictures` writes the map's textures at full size as PNG files. Add `--only battle_rifle` for those with that text in
their name. Most pixels are in `mainmenu.map` and `shared.map`, so keep these two in the same folder as the map.

- The game often uses the alpha channel for something else, such as shine. Such a picture looks see-through in a viewer.
- A name that ends in `_side0` to `_side5` is one side of a cube of reflections.
- The level's baked light (`lightmap`) shows as grays, because its colors are in another tag.

To change a picture, edit its PNG file and put it under `pictures/` in the unpacked folder with the path and name it
had. `pack` then puts it into the new map. Put only the pictures you changed there, as each one makes the map larger
and the game's compressed formats lose a little. The size in pixels must stay the same.

## What it cannot do yet

- Change a cube of reflections, baked light or a picture with layers, or the size of a picture.

- Add or remove records, such as a second magazine, or change the length of a tag.
- Move a tag to another map.
- Show sounds or models as files that other programs open.
- Use a word, such as the name of a marker, that the map does not have yet.
- Read every list. One that nobody has described yet reads as `3 records that this tool cannot read yet`.

## How it knows the fields

[make_layouts.py](make_layouts.py) asks Clang where the members of the game's structures are and writes
[layouts.json](layouts.json). To add a group of tags, name its structures in `GROUPS` there.
The tests are in [test_map_tags.py](../../tests/test_map_tags.py). They use a made-up map.

## References

| Project | License | What this tool has from it |
| --- | --- | --- |
| [halo2-decompiled](https://github.com/kirklandsig/halo2-decompiled) by kirklandsig and contributors | GPL-3.0-or-later | the structures and names of the fields, the map header, the list of tags and the checksum |
| [Assembly](https://github.com/XboxChaos/Assembly) by XboxChaos and contributors | GPL-3.0 | the place of the list of tag names in the map header (`H2X_Layouts_Core.xml`) |

The fields were also compared with Assembly's definitions of the same tags (`Plugins/Halo2`, by XZodia, Lord Zedd,
Iron_Forge and others). Nothing was copied from those files.
