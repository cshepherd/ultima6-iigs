#!/usr/bin/env python3
"""Bring files of the MS-DOS source into src/game, once each.

    import_pc.py DECOMP name...        e.g. import_pc.py ../ultimavi-decomp seg_101C.c obj.h

The files come from DECOMP/reference/u6-decompiled/SRC (Ergonomy Joe's
reconstruction of the MS-DOS GAME.EXE, which the ST program was built from
the same source as). Only the line endings change here (CR LF to LF). What
fcc or the IIGS then needs is edited by hand in src/game, each change
marked with a comment holding "IIGS:", so that

    diff <(tr -d '\\r' < SRC/seg_101C.c) src/game/seg_101C.c

shows exactly how far a file has moved from the reference. A file that is
already in src/game is never overwritten.
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    src = os.path.join(sys.argv[1], "reference/u6-decompiled/SRC")
    dst = os.path.join(ROOT, "src/game")
    os.makedirs(dst, exist_ok=True)
    names = {n.lower(): n for n in os.listdir(src)}
    for want in sys.argv[2:]:
        have = names.get(want.lower())
        if not have:
            sys.exit(f"import_pc: no {want} in {src}")
        out = os.path.join(dst, want)
        if os.path.exists(out):
            print(f"import_pc: {want} is already there, left alone")
            continue
        data = open(os.path.join(src, have), "rb").read().replace(b"\r\n", b"\n")
        open(out, "wb").write(data)
        print(f"import_pc: {want}, {data.count(10)} lines")


if __name__ == "__main__":
    main()
