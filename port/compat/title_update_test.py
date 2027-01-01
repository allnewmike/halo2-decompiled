#!/usr/bin/env python3
"""Test what the game's update 1.5 changes in a multiplayer map (src/game_rules/title_update.cpp), on the made-up map
of title_update_test.cpp. The test supplies the value that port_title_update() normally reads from
HALO2_PORT_TITLE_UPDATE.

    python3 port/compat/title_update_test.py

Needs clang with a 32-bit host C library; no game data."""

import os
import sys
import tempfile
from pathlib import Path

import game_tests
from game_tests import source_tree

SOURCES = (str(Path(__file__).resolve().parent / "title_update_test.cpp"), source_tree.path_of("title_update.cpp"))


def main():
    compiler = game_tests.Compiler()
    with tempfile.TemporaryDirectory() as folder:
        objects = []
        for source in SOURCES:
            objects.append(os.path.join(folder, Path(source).stem + ".o"))
            done = game_tests.run(compiler.command(str(source), folder) + ["-O1", "-c", "-o", objects[-1]])
            if done.returncode:
                sys.exit("FAIL: %s does not compile: %s" % (source, done.stderr[-1500:]))
        image = os.path.join(folder, "title_update_test")
        done = game_tests.run(game_tests.LINK + [*objects, "-lm", "-o", image])
        if done.returncode == 0:
            done = game_tests.run([image])
        print((done.stdout + done.stderr)[-3000:], end="")
        return 1 if done.returncode else 0


if __name__ == "__main__":
    sys.exit(main())
