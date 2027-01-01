# Title update 1.5

What the last update for the console changed in the game's program, and how much of it this fork has.
Keep this page current: move a line up as soon as it is confirmed, and say how it was confirmed.

- **Confirmed**: read in the 1.5 program, or checked as the line says.
- **Likely**: follows from the code, but nobody has seen it in the running game.
- **Open**: not looked at, or a guess.

Compared were the program on the disc (`default.xbe`, SHA-256 starting 03215919) and the same one after the update
(21b207e7, the checksum that [halo2-recomp](https://github.com/dalves408/halo2-recomp) also lists). Neither belongs in
this repository. Addresses are from the 1.5 program unless a line says otherwise.

## What this fork has

`HALO2_PORT_TITLE_UPDATE=1` turns on the weapon balance and the moved teleporters in multiplayer maps. It is off by
default ([settings](../../port/docs/settings.md)). The code is in [title_update.cpp](../../src/game_rules/title_update.cpp).

| Part of the update | State |
| --- | --- |
| Weapon balance | in the fork, behind the setting |
| Moved teleporters on two maps | in the fork, behind the setting |
| Line of sight for taking things | not in the fork |
| Map pack list `patch_v3.lvl` | not checked |
| Check of the disc maps against changes | not needed |
| Xbox Live ban lists, playlists and messages | not needed |
| The other changed functions | not sorted yet |

The two parts were compared with the update's own machine code, run on the same made-up maps on Linux: both wrote the
same values, 41 for the balance. No real map has been played with them yet.

## Weapon balance

**Confirmed.** One new function, 0x165b30, holds all of it. It runs after a map is loaded (called by 0x11ef70),
only on multiplayer maps, and writes over values in memory. The map files stay as they were. "Entry" is the place in the
multiplayer globals' list of weapons.

| What | New value | Is the name sure? |
| --- | --- | --- |
| Battle rifle (entry 3), least and greatest spread | 0.1 degree | confirmed |
| Magnum (entry 0), bullet: minimum, lower and upper damage | 5.5 each | confirmed |
| SMG (entry 1), bullet: lower and upper damage | 4.625 each | confirmed, read from the map Turf |
| SMG, melee: minimum, lower and upper damage | 55, 75, 75 | confirmed, read from the map Turf |
| Rocket launcher (entry 5), melee | 55, 90, 90 | confirmed |
| Plasma rifle (entry 7), barrel's `alternate_damage_scale` | 0.7 | confirmed, read from the map Turf |
| Brute shot (entry 12), melee | 90, 120, 120 | likely |
| Brute shot, blast | 30, 60, 60 | likely |
| Frag grenade (grenade 0), blast | 50, 160, 160 | likely |
| Plasma grenade (grenade 1), blast | 50, 200, 200 | likely |
| Both grenades, blast radius | 0.5 to 1.75 | |
| Both grenades, `direct`, `inner` and `outer_rider_multiplier` | 1.5, 0.75, 0.75 | |
| Both grenades, `arming_seconds` | 1.3 | |
| Plasma grenade, least and greatest fuse time | 0.9 seconds | likely |
| Entry 7 of the list of vehicles, `cull_radius` | 0.5 | open: which vehicle |

**Open.** The disc's values of these fields, which would show how big each change is. A real map has them.

## Moved teleporters

**Confirmed.** A second new function, 0x11f060, moves teleporter ends on two maps, only where they still stand at the
disc's place.

| Map ID | What moves | By |
| --- | --- | --- |
| 100 | markers 5 and 6, two exits | 0.75 outwards along x |
| 1200 | markers 2 and 3, two entrances | 0.1 down |

**Open.** Which maps these IDs are.

## Other changes

- **Confirmed.** 0x21b4e0 to 0x21b8d0 compare a SHA-1 checksum of the 12 multiplayer maps of the disc.
- **Confirmed.** For map packs the update reads `patch_v3.lvl` instead of `patch.lvl`.
- **Confirmed.** 0xc6920 is a new line-of-sight test, called twice while a player looks for something to take.
  **Likely**: it stops players from taking a flag through a wall.
- **Confirmed.** Of the disc's 11,326 game functions, 792 have no identical copy in 1.5; about 270 of these differ only
  in numbers or registers. [changed_functions.csv](changed_functions.csv) lists them by the disc's addresses, with how
  alike they are.
  **Open**: which of them really behave differently. Many only look rearranged by the compiler, and 344 are network code.

## Blastacular maps

- **Confirmed.** The 1.5 program takes only maps with the build string `02.09.27.09809`, like the port.
- **Confirmed.** Both maps are smaller than the port's limit, by the sizes that halo2-recomp lists.
- **Likely**: they load without any change. Nobody here has the files, so it was not tried.
