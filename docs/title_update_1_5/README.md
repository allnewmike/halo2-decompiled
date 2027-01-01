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

`HALO2_PORT_TITLE_UPDATE=1` turns on everything below that is in the fork. It is off by default
([settings](../../port/docs/settings.md)). The balance, the teleporters, the wall test and the choice of hidden messages
are in [title_update.cpp](../../src/game_rules/title_update.cpp). The small fixes stand in the functions that they
change; search for `port_title_update` and `title_update_`.

| Part of the update | State |
| --- | --- |
| Weapon balance | in the fork |
| Moved teleporters on two maps | in the fork |
| No taking of items through walls | in the fork |
| Six small fixes to sword, vehicles, weapons and items | in the fork |
| Fewer messages when players share a screen | in the fork |
| Map pack list `patch_v3.lvl` | checked, not needed |
| Check of the disc maps against changes | not needed |
| Xbox Live ban lists, playlists and messages | not needed |
| Changes to the network code | not in the fork, mostly not read |
| Menus, sound, drawing and effects | only counted, not read |

How it was checked, all on Linux:

- The balance and the teleporters were run beside the update's own machine code on the same made-up maps: same values,
  41 for the balance.
- The wall test was run beside the update's own machine code on 200,000 random cases: 22,224 blocked, 0 different.
- The choice of hidden messages gives the same answer as the update's own table for every event.
- `port/compat/title_update_test.py` tests these parts and four of the small fixes, with the setting on and off. The
  fixes for a lunge while riding and for moving surfaces were only compiled and compared by reading.
- No real map has been played with any of it yet.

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

## Taking items through walls

**Confirmed.** 0xc6920 is a new test. While a player looks for something to take, and again when a player touches an
item, it draws six lines from the biped's head and feet to the item. If the level itself blocks all of them, the player
can't take it. Only multiplayer games have it. Objects and the level's placed pieces of geometry don't count as walls.
**Likely**: this is the fix for taking a flag through a wall.

## Small fixes

**Confirmed**, each read in the 1.5 program. What the player notices is **likely**. Addresses are the disc's.

| Function | Change in 1.5 | Where it applies |
| --- | --- | --- |
| `biped_lunge_step` 0x1eb8a0 | a sword lunge ends if its target is more than 5 world units away | everywhere |
| `biped_tick_movement_and_animation` 0xdd360 | a lunge ends as soon as the biped rides in something | everywhere |
| `unit_action_draw_weapon` 0xe8720 | drawing a weapon forgets the target of the one before. **Likely** this stops a lunge with a target that another weapon had | everywhere |
| `unit_action_melee_attack` 0xe9ed0 | no melee while the unit leaves a vehicle | multiplayer |
| `unit_action_vehicle_exit_update` 0xeaeb0 | leaving a vehicle ends at once if the unit has no vehicle or seat any more | multiplayer |
| `item_update_motion` 0x10b850 | an item that hits a moving surface at 3 or more world units per second bounces as on any other surface | everywhere |

## A shared screen

**Confirmed.** With two or more players on one console, some events of a multiplayer game are only heard and no longer
written on the screen (`game_engine_event_present_response`, 0x19e890 on the disc):

- kills, for the teams of the two players; the killer and the victim still read them
- time left, points left to win, and a lead taken, lost or tied
- boarding a vehicle
- Oddball: the ball is picked up
- King of the Hill: the hill is controlled or contested
- Juggernaut: there is a new juggernaut

The messages that name each item a player takes are left out too (0x191ec4 and 0x191fab on the disc).

## Map packs: patch_v3.lvl

**Confirmed**, read at 0x1a5520, 0x1a5590 and 0x1a5770. For map packs the update reads `patch_v3.lvl` instead of
`patch.lvl`. The file starts with its type, 3, and the number of its records. Each record has 0x2d400 bytes:

| Offset | Content |
| --- | --- |
| 0x0 | type, 3 |
| 0x4 | checksum of the record, taken with this field at zero |
| 0x8 | kind, 1 |
| 0xc | path of the map |
| 0x10c | a number that `patch.lvl` does not have; its meaning is open |
| 0x110 | map ID |
| 0x114 | unknown |
| 0x118 | names |
| 0x358 | descriptions |
| 0xc58 | place in the list |
| 0xc5c | flags |
| 0xc60 | teams |
| 0xc70 | picture |

So it is `patch.lvl` with one number put in after the path. The port does not know this layout for certain, but it does
not need it: it makes the entry from the map file itself. Nine maps of a pack that came with such a file load that way.

## The changed functions

Of the disc's 11,326 game functions, 792 have no identical copy in 1.5; about 270 of these differ only in numbers or
registers. [changed_functions.csv](changed_functions.csv) lists them by the disc's addresses, with how alike they are.

- **Confirmed.** In the folders for AI, characters, weapons, vehicles, objects, players, physics, game rules, cameras
  and scripts, the functions whose size changed were read. Most are only put together differently by the compiler. What
  is left is listed above and here.
- **Confirmed.** `player_configuration_verify` (0x14e7b0) now chooses the player model for multiplayer: 1 and 3 give 3,
  anything else gives 2. The disc does this in three later places, with the same result for valid choices.
- **Confirmed.** `game_engine_update_player_timers` makes the host mark each player's unit for sending every 5 seconds.
  It only concerns network games and is not in the fork.
- **Open.** `player_perform_action_requests` no longer sets two states of the marker above a player in multiplayer.
  It may do so elsewhere.
- **Confirmed.** 0x21b4e0 to 0x21b8d0 compare a SHA-1 checksum of the 12 multiplayer maps of the disc.
- **Open.** The 344 functions of the network code, and menus, sound, drawing, effects and saved games. Their changed
  functions were counted, and only the ones named above were read.
- **Open.** A function of the same size can still hold a changed number. Those were compared by a script alone.

## Blastacular maps

- **Confirmed.** The 1.5 program takes only maps with the build string `02.09.27.09809`, like the port.
- **Confirmed.** Both maps are smaller than the port's limit, by the sizes that halo2-recomp lists.
- **Likely**: they load without any change. Nobody here has the files, so it was not tried.
