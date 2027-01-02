# Edit the tags of Halo 2's maps

A Halo 2 map file holds tags: the weapons, vehicles, sounds and other records that the game reads.
This tool writes them as files from your own copy of the game, and makes new maps from the files you changed.
It needs Python 3.9 or later and nothing else.

To get the maps out of a disc image, use [xiso_extract.py](../xiso_extract.py).

## Make a mod

    python tools/map_tags/project.py setup maps work
    python tools/map_tags/project.py new work big_guns
    python tools/map_tags/project.py list work big_guns rifle
    python tools/map_tags/project.py edit work big_guns battle_rifle.weapon
    python tools/map_tags/project.py changes work big_guns
    python tools/map_tags/project.py reset work big_guns battle_rifle.weapon
    python tools/map_tags/project.py build work big_guns

`setup` reads every map in the folder `maps` once. The folder `work` then has:

| Folder | What is in it |
| --- | --- |
| `tags/` | the default of every tag that this tool can read. Read-only |
| `data/` | the default pictures as PNG files. Read-only |
| `mods/big_guns/` | the tags and pictures that the mod changes, in the same folders. Edit these |
| `builds/big_guns/` | the new maps |

A mod holds only its own copies. `edit` puts one there, `reset` deletes it again, and `list` shows all tags and which
of them the mod has. Everything else keeps its default.

The folders below `tags/` are the game's own, and the endings are those of Halo 2's editing kit, such as
`tags/objects/weapons/rifle/battle_rifle/battle_rifle.weapon.json`.

Every map holds its own copy of the tags it uses. `tags/` has each tag once, and `build` puts a change into every map
with that tag. It writes only the maps that change, and never touches the originals.

- A map has no link to a tag that it lacks. The default file has the links of all maps together.
- A few tags really differ between maps. `project.json` lists them and the fields under `different`. `build` changes
  only what the mod changes, so the rest stays as each map has it.
- If a change does not fit a map, such as a weapon that the map does not have, `build` says so and leaves it out there.
- Run `setup` again when you have more maps. Your mods keep their changes.

Keep a copy of the original maps before you put changed ones in the game's `maps` folder.

## Play a mod without building maps

    python tools/map_tags/project.py play work big_guns --game halo2-port.exe

`play` starts the game with the mod folder as it stands. Each time you save a tag or a picture, it takes the change over.
To see it, start the map again. Your maps stay as they are, and no map is built.

`--game` takes the game's own options after the program. Without it, `play` names the file to set as `HALO2_PORT_DELTA`
in the game's settings. `--maps lockout` before it leaves out other maps, which is quicker.

## Share a mod

    python tools/map_tags/project.py delta work big_guns

This writes `work/big_guns.delta`. It has only the mod's own values, texts and pictures, and nothing else of the maps.
Players name it in the game's setting `HALO2_PORT_DELTA` and use their own maps.

- It works for the maps that you ran `setup` with. Other maps stay as they are for the player.
- The player's maps must be the same version as yours. If not, the game says so in its log and leaves them alone.
- The game takes one `.delta` file at a time.

## Take one map apart

    python tools/map_tags/map_tags.py unpack lockout.map lockout
    python tools/map_tags/map_tags.py changes lockout
    python tools/map_tags/map_tags.py pack lockout new/lockout.map
    python tools/map_tags/map_tags.py pictures lockout.map pictures

This writes all of one map, including the parts that nobody has described yet.
An unchanged folder gives the same map, byte for byte. The tool never writes over a map.

**Share your changes, not the folders or the maps.** They hold parts of the game.

## What is in the folder of one map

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
| `.itmc`, `.vehc` | what a weapon or vehicle spot in a level gives, and how often |
| `.scnr` | a level: where players start, weapon and vehicle spots, starting weapons, objects, goals, fog |
| `.scen`, `.bloc`, `.mach`, `.ctrl` | objects of a level: scenery, crates, machines such as doors, switches |
| `.mulg` | match rules: team colors, events and their messages and sounds, where players appear |
| `.matg` | rules for everything: running speed, grenades, falling, materials, armor against damage |
| `.unic` | the texts that the game shows, in each language |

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

You can add and remove records of a list, such as weapon spots. Copy one and change it. New records and records that
another tag uses too get a new place at the end of the map's tags, so a change reaches only the tag you edit.
A text can have up to 255 characters.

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
- Add a tag or a text.
- Move a tag to another map.
- Show sounds or models as files that other programs open.
- Use a word, such as the name of a marker, that the map does not have yet.
- Read every list. One that nobody has described yet reads as `3 records that this tool cannot read yet`.

## How it knows the fields

[make_layouts.py](make_layouts.py) asks Clang where the members of the game's structures are and writes
[layouts.json](layouts.json). To add a group of tags, name its structures in `GROUPS` there. Where the source
has several partial structures for one record, `VIEWS` puts them together.
The tests are in [test_map_tags.py](../../tests/test_map_tags.py). They use a made-up map.

## References

| Project | License | What this tool has from it |
| --- | --- | --- |
| [halo2-decompiled](https://github.com/kirklandsig/halo2-decompiled) by kirklandsig and contributors | GPL-3.0-or-later | the structures and names of the fields, the map header, the list of tags and the checksum |
| [Assembly](https://github.com/XboxChaos/Assembly) by XboxChaos and contributors | GPL-3.0 | the place of the list of tag names in the map header (`H2X_Layouts_Core.xml`), and the names of the groups of tags (`H2V_GroupNames.xml`) |

The fields were also compared with Assembly's definitions of the same tags (`Plugins/Halo2`, by XZodia, Lord Zedd,
Iron_Forge and others). Some of the record sizes in `VIEWS` are from there, checked against real maps.
