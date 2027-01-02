# Title update 1.5

What the last update for the console changed in the game's program, and how much of it this fork has.
Keep this page current: move a line up as soon as it is confirmed, and say how it was confirmed.
The aim is a game that plays like the updated one, not a program with the same bytes.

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
| Fewer messages, fewer lights and wider margins on a shared screen | in the fork |
| No sign of leaning on a teammate's marker | in the fork |
| System link: what the host refuses, corrections, time limits | in the fork |
| Map pack list `patch_v3.lvl` | checked, not needed |
| Check of the disc maps against changes | not needed |
| Xbox Live ban lists, playlists and messages | not needed |
| The network code for Xbox Live games | not needed |
| Menus and sound | nothing found that changes the game without Xbox Live |

## How it was checked

A comparison byte for byte can't work, because another compiler builds the port. So the update's own machine code and
the fork's compiled function ran side by side in one emulator, on Linux. Both got the same random memory and the same
answers from every function that they call. Then the results, the memory and the calls were compared. With the setting
off some of the same cases had to differ; that shows that the cases reach the change.

| Part | Random cases | Different with the setting on | Different with it off |
| --- | --- | --- | --- |
| Test for walls | 200,000 | 0 | not run; 22,224 were blocked |
| Melee, leaving a vehicle, drawing a weapon | 1,500 each | 0 | 215 to 781 |
| Sword lunge | 4,000 | 1, in the last digit of a number | 309 of 1,500 |
| Lunge while riding | 1,500 | 0 | 618 |
| Items on moving surfaces | 1,500 | 0 | 73 |
| The host's five distance checks | 1,500 each | 0 | 549 to 812 |
| Updates of items | 3,000 | 0 | 823 |
| Updates of weapons | 3,000 | 0 | 823 |
| Corrections of positions | 4,500 | 0 | 319 |
| Handing over the host | 4,000 | 0 | 587 |
| Player timers on the host | 4,000 | 0 | 194 |
| Sending a position again | 500 | 0 | does not read the setting |
| Lights on a shared screen | 1,500 | 0 | 241 |

- The balance and the teleporters were run beside the update's code on the same made-up maps: same values, 41 for the
  balance. The choice of hidden messages agrees with the update's own table for every event.
- All default values of the network code were written by both programs and compared. With the setting on, the two time
  limits below are the only values that change, and both are the update's.
- `port/compat/title_update_test.py` tests most of these parts with the setting on and off.
- Only read, not run beside it: the sign of leaning and the margins of the screen.

The balance and the teleporters were also run on three real maps, Lockout and Beaver Creek from the disc and Terminal
(`triplicate`) from a map pack, with the update's own code and with the fork's. Both left all of a map's tags in memory
the same, byte for byte, with the same 38 values of the balance changed. In Beaver Creek the two teleporter exits moved
too; the other two maps have none that the update moves.

This way can't show how the parts work together. No match on a real map and no game between two machines has
been played with any of it, and nobody has compared pictures.

## Weapon balance

**Confirmed.** One new function, 0x165b30, holds all of it. It runs after a map is loaded (called by 0x11ef70),
only on multiplayer maps, and writes over values in memory. The map files stay as they were. "Entry" is the place in the
multiplayer globals' list of weapons.

| What | On the disc | In 1.5 |
| --- | --- | --- |
| Battle rifle (entry 3), least and greatest spread | 0.3 and 0.6 degrees | 0.1 degree |
| Magnum (entry 0), bullet: minimum, lower and upper damage | 8 each | 5.5 each |
| SMG (entry 1), bullet: lower and upper damage | 4.75 | 4.625 |
| SMG, melee (`strike_melee`): minimum, lower and upper damage | 20, 60, 60 | 55, 75, 75 |
| Rocket launcher (entry 5), melee (`smash_melee`) | 40, 120, 120 | 55, 90, 90 |
| Brute shot (entry 12), melee (`slice_melee`) | 70, 70, 70 | 90, 120, 120 |
| Brute shot, blast | 25, 50, 50 | 30, 60, 60 |
| Plasma rifle (entry 7), barrel's `alternate_damage_scale` | 0.75 | 0.7 |
| Frag grenade (grenade 0), blast: lower and upper damage | 150 | 160 |
| Plasma grenade (grenade 1), blast: lower and upper damage | 120 | 200 |
| Frag grenade, blast radius | 0.75 to 1.75 | 0.5 to 1.75 |
| Plasma grenade, blast radius | 0.75 to 1.5 | 0.5 to 1.75 |
| Both grenades, `direct`, `inner` and `outer_rider_multiplier` | 1, 0.5, 0.5 | 1.5, 0.75, 0.75 |
| Both grenades, `arming_seconds` | 1.5 | 1.3 |
| Plasma grenade, least and greatest fuse time | 1.5 seconds | 0.9 seconds |
| Human turret `h_turret_ap` (entry 7 of the vehicles), `cull_radius` | 0.42 | 0.5 |

The names and the disc's values are **confirmed** on the disc's map Lockout. The
minimum damage of both grenades' blasts is 50 in both versions.

**Confirmed**: weapons share the melee records, so these changes reach more weapons than the three named above. In
Lockout `strike_melee` also belongs to the battle rifle, magnum, shotgun, sniper rifle, needler, plasma pistol, plasma
rifles, carbine and beam rifle; `smash_melee` to many of the same and to the flag, ball and bomb; `slice_melee` to the
energy sword. Which blow of each weapon uses which record was not looked at.

## Moved teleporters

**Confirmed.** A second new function, 0x11f060, moves teleporter ends on two maps, only where they still stand at the
disc's place.

| Map ID | What moves | By |
| --- | --- | --- |
| 100, Beaver Creek | markers 5 and 6, two exits | 0.75 outwards along x |
| 1200 | markers 2 and 3, two entrances | 0.1 down |

**Confirmed** in the list of maps in the disc's `mainmenu.map`: 100 is Beaver Creek. **Open**: 1200 is not on the disc, so
it belongs to a map pack; which map it is was not looked up.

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

**Confirmed.** With more than one player on the screen, 1.5 draws only those lights of the map that carry a certain flag
(`light_should_draw`). It also keeps the wide margins of the screen, 48 and 36, in 480p (progressive), where the disc
uses narrow ones; this part does not depend on the number of players.

**Confirmed** in three maps: 2 of 58 lights in Lockout, 2 of 56 in Beaver Creek and 2 of 55 in Terminal carry the flag,
and both are the flashlight. So on a shared screen
the light of muzzle flashes, plasma and explosions no longer falls on the surroundings.

**Confirmed.** `player_perform_action_requests` no longer shows on a player's marker that the player leans left or
right. Nothing else in the update does it instead.

## The network code

Is this only about Xbox Live? Only in part. 344 network functions have no identical copy in 1.5:

| Folder | Functions | What they are |
| --- | --- | --- |
| `src/network/online` | 95 | Xbox Live: signing in, searching for games, ranks, playlists, messages. Left out; their changes were only looked over |
| `src/network/simulation` | 139 | what the machines of a game tell each other; System link uses it too |
| the rest of `src/network` | 110 | sessions and connections, for both |

Most of the 249 outside the online folder differ only through the compiler.

**Confirmed**, and in the fork. What System link uses too:

| Change in 1.5 | Value |
| --- | --- |
| The host refuses a melee hit, a taken weapon or a touched device of another machine if the two objects are too far apart | more than 2 world units |
| The same for entering a vehicle and turning one over | more than 4 |
| How far a player's own position may be off before the host's word moves the player | 2.5 instead of 3; in a vehicle 7.5 instead of 8 |
| How far a player's machine may move that player at once without the host refusing it | 3 instead of 2; in a vehicle 9 instead of 5 |
| An item that another machine reports at rest no longer hangs on to what it lay on | |
| The host sends each player's position again, even if it has not changed | every 5 seconds |
| A machine that says nothing is dropped | after 4 seconds instead of 10 |
| Time to join a running game | 30 seconds instead of 60 |
| A host that leaves waits for machines that do not have the latest list of players yet, and then chooses the next host | up to 5 seconds |

**Likely**: a machine that stands still for more than 4 seconds, for example while it loads, now drops out of a game where
the disc would have waited. Every machine of a System link game needs the same value of the setting.

**Confirmed**, and left out because only Xbox Live games reach it: the ranks and levels of matchmaking, the end of a
matchmade game when too many machines fail to join, a preferred host (a flag that only Xbox Live sets), passing on
voices, and new counters for statistics. The new buffers for sending a saved game change nothing that a player sees.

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
- **Confirmed.** 0x21b4e0 to 0x21b8d0 compare a SHA-1 checksum of the 12 multiplayer maps of the disc.
- **Confirmed.** In menus, sound, drawing, effects and saved games, what is left after the compiler's differences is the
  lobby, playlists and the friends list of Xbox Live, a loading status in the lobby, the disc error screen, newer
  versions of Microsoft's libraries, and the two changes under "A shared screen".
- **Confirmed.** Functions of the same size with a changed number: a script listed them and each was read. None changes
  the game beyond what stands on this page.

## Blastacular maps

- **Confirmed.** The 1.5 program takes only maps with the build string `02.09.27.09809`, like the port.
- **Confirmed.** Both maps are smaller than the port's limit, by the sizes that halo2-recomp lists.
- **Likely**: they load without any change. Nobody here has the files, so it was not tried.
