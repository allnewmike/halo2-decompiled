#!/usr/bin/env python3
"""Test what the game's update 1.5 changes: in a multiplayer map (src/game_rules/title_update.cpp), on the made-up map
of title_update_test.cpp, in what units do, in title_update_actions_test.cpp, and in network games, in
title_update_network_test.cpp. The tests supply the value that port_title_update() normally reads from
HALO2_PORT_TITLE_UPDATE.

    python3 port/compat/title_update_test.py

Needs clang with a 32-bit host C library; no game data."""

import os
import sys
import tempfile
from pathlib import Path

import game_tests
from game_tests import source_tree

HERE = Path(__file__).resolve().parent

# Each test with the sources of the game that it runs.
TESTS = (
    (HERE / "title_update_test.cpp", "title_update.cpp"),
    (HERE / "title_update_actions_test.cpp", "unit_actions.cpp", "biped_lunge_and_ragdoll.cpp"),
    (HERE / "title_update_network_test.cpp", "title_update.cpp", "simulation_damage_events_apply.cpp",
     "simulation_object_correction_choice.cpp", "network_tuning_defaults.cpp", "simulation_entity_table.cpp",
     "simulation_entity_create.cpp"),
)


def run_test(compiler, folder, test, game_sources):
    """Build and run one test. Return 1 if it fails, or 0."""
    objects = []
    for source in (test, *map(source_tree.path_of, game_sources)):
        objects.append(os.path.join(folder, Path(source).stem + ".o"))
        done = game_tests.run(compiler.command(str(source), folder) + ["-O1", "-c", "-o", objects[-1]])
        if done.returncode:
            sys.exit("FAIL: %s does not compile: %s" % (source, done.stderr[-1500:]))
    image = os.path.join(folder, test.stem)
    done = game_tests.run(game_tests.LINK + [*objects, "-lm", "-o", image])
    if done.returncode == 0:
        done = game_tests.run([image])
    print((done.stdout + done.stderr)[-3000:], end="")
    if done.returncode < 0:
        print("FAIL: %s ended with signal %d" % (test.stem, -done.returncode))
    return 1 if done.returncode else 0


def main():
    compiler = game_tests.Compiler()
    with tempfile.TemporaryDirectory() as folder:
        return max([run_test(compiler, folder, test, sources) for test, *sources in TESTS])


if __name__ == "__main__":
    sys.exit(main())
