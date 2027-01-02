"""port/runtime/delta_checks.py: the made-up map and the mods over it for deltas_test.cpp.

make_delta_folder makes them before each run, with the tool's own writer (tools/map_tags/delta.py). The maps that the
mods should give lie beside the original under other names, so that the test reads both through the game's calls."""

from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path += [str(ROOT / "port"), str(ROOT / "tools/map_tags")]
import delta  # noqa: E402
import test_discs  # noqa: E402

STEM = "deltas_test"
CONTENT = 0x9000                # the original's length after its header
COPIED = [(0xa010, 0x1004, 0x300), (0xb000, 0x9000, 0x800)]   # (place in the longer map, in the original, length)


def changed(old, seed, longer):
    """Return OLD with a few other bytes, some at its very start and end, and LONGER bytes more that begin as zeros."""
    new, dice = bytearray(old) + bytes(longer), random.Random(seed)
    new[0x2d4:0x2d8] = dice.randbytes(4)                         # as the tool marks a map's header
    for place, length in ((0x800, 1), (0x1fff, 2), (0x3000, 0x1800), (len(old) - 1, 1)):
        new[place:place + length] = bytes(byte ^ 0x55 for byte in new[place:place + length])
    if longer:
        for place, source, length in COPIED:
            new[place:place + length] = old[source:source + length]
        new[0xa100] ^= 1                                         # one new byte in the middle of a copy
        new[-1] = 7
    return bytes(new)


def make_delta_folder(root, stem):
    if stem != STEM:
        return
    old = test_discs.made_map(CONTENT, 1)
    long, short = changed(old, 1, 0x3000), changed(old, 2, 0)
    files = {"default.xbe": b"XBEH", "maps/own.map": old, "maps/long.map": long, "maps/short.map": short}
    test_discs.make_folder(root / "copy", files)
    test_discs.make_image(root / "disc.iso", files)
    for name, original, new, copies in (("long", old, long, COPIED), ("short", old, short, ()),
                                        ("other", short, old, ())):
        (root / (name + ".delta")).write_bytes(delta.write_delta({"name": name}, [("own", original, new, copies)]))
    (root / "cut.delta").write_bytes((root / "long.delta").read_bytes()[:-1])
