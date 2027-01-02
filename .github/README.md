# Delta Works

Delta Works is going to be two things: a tool to edit Halo 2, and a runtime that plays what you made. It is a fork of
the [Halo 2 decompilation](https://github.com/kirklandsig/halo2-decompiled), which turned the original Xbox game back
into source code.

**The first part of the tool is here.** It [edits the tags of your own maps](../tools/map_tags/README.md). The rest of this
page describes the plan.

## The plan

Halo 2 keeps its weapons, vehicles, characters, maps, pictures and sounds in records called tags, packed into the map
files on the disc. Delta Works is meant to open them up:

- **The tool** takes the files of your own disc apart into tags and assets that you can edit, combine or replace.
- **The runtime** is the game's engine, built from this source. It takes a mod and makes it playable.
- **Scripts** let a mod add rules of its own, in Lua. They react to what happens in a match and call the engine's own
  functions. They work beside the game's own script language, not in place of it.

The tool and the runtime need the same groundwork: to work out and write down how each kind of tag is built. The first
goal is to change how the existing maps play. Scripts are planned for multiplayer only for now.

**Delta Works is for Windows and Linux only.** That goes for the tool and the runtime.

## Where it fits

The main project keeps the game as it was on the disc, and asks that new features live in projects of their own. Delta
Works is such a project. It follows the main project's code and adds the tool and the runtime.

**A mod is something you make with Delta Works**, not a copy of its code. It holds changed tags and assets, and scripts if
it needs them. The result plays in the runtime. You don't need to change or build the engine's source code for that.

Whatever is added here stays off until you turn it on. Without it, the game plays like the original.

## Where it stands

- **The base** is the main project's code, with one addition.
- **[The tool](../tools/map_tags/README.md)** reads 19 kinds of tags from your maps, such as weapons, vehicles, levels,
  match rules and texts, and most pictures. You change them in a mod folder, and then play that, share it as one
  `.delta` file or build new maps. Sounds, models and many other kinds of tags are missing.
- **The runtime** is the main project's port, which here also takes a `.delta` file and plays your own maps with the mod.
- **Scripts** are not here yet.
- **[Title update 1.5](../docs/title_update_1_5/README.md)** is that addition: an early recreation of the last update
  that the Xbox game got. It changes weapon balance, teleporters, and how some things play, also over system link.
  It was compared with the update's own code, but nobody has played it on a real map yet.

## What comes next

1. A first proof: take tags out of an existing map, change how it plays, and run it.
2. Map more kinds of tags, and let the tool handle them and their assets.
3. Let the runtime load more than one mod.
4. Let a mod run scripts in a multiplayer match.
5. Combine and replace tags and assets to make new experiences.

Beside that, title update 1.5 still has to be played on real maps and between two machines, and the two maps of the
Blastacular pack have to be tried.

## Contributions to the main project

allnewmike made the port's [settings window](https://github.com/kirklandsig/halo2-decompiled/pull/2572) for Windows, with
its [pages of keys](https://github.com/kirklandsig/halo2-decompiled/pull/2584) and its
[update and start buttons](https://github.com/kirklandsig/halo2-decompiled/pull/2588), and a
[fix for the picture on Intel graphics](https://github.com/kirklandsig/halo2-decompiled/pull/2569). Work like that goes to
the main project, not here.

## Credit and license

The decompilation and the port are the work of [kirklandsig](https://github.com/kirklandsig) and
[everyone who took part](../README.md#the-community). The patch in
[halo2-recomp](https://github.com/dalves408/halo2-recomp) made it possible to read title update 1.5.

References for the work on the tags:

- The source of the [main project](https://github.com/kirklandsig/halo2-decompiled), which shows how the game reads them.
- [Assembly](https://github.com/XboxChaos/Assembly) by XboxChaos and contributors (GPL 3). From it we know where a map
  keeps the list of its tag names. We also compared our weapon fields with its definition for Halo 2, by XZodia and Lord
  Zedd, and copied nothing from that.

This list grows with the work.

The license is [GPL-3.0-or-later](../README.md#license), like the main project's. You need your own copy of the game;
none of its data is here. Delta Works is not affiliated with Microsoft, Bungie or 343 Industries, and the main project
does not run it.

## References

| Project | License | What is used |
| --- | --- | --- |
| [halo2-decompiled](https://github.com/kirklandsig/halo2-decompiled) by kirklandsig and contributors | GPL-3.0-or-later | the base: the game's source, with the structures and names of the tags' fields |
| [Assembly](https://github.com/XboxChaos/Assembly) by XboxChaos and contributors | GPL-3.0 | the place of the tag names in a map, names of tag groups, and its tag definitions (by XZodia, Lord Zedd, Iron_Forge and others) to compare with |
