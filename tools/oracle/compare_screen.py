#!/usr/bin/env python3
"""Compare the IIGS's screen with the ST's after the same play.

    compare_screen.py ST_DIR IIGS.shr IIGS_STATE.json [--data DIR]

ST_DIR: a snapshot folder of st_frame.py (st.ram, st_screen.raw).
IIGS.shr and IIGS_STATE.json: what run_game.py --shot and --state wrote.

The two machines are read at rest but not at the same moment, so what
animates may be at another step, and is left out:
  - a map cell showing a tile that changes picture by itself (ANIMDATA's
    tiles, the shores, tiles with an animated overlay);
  - a map cell whose list of object tiles is not the same on both (people
    step on the spot);
  - one character cell outside the map: the prompt's spinning cursor;
  - under a spell that negates magic (SpellFx[13]), the hundred dots
    the game scatters over the map at random at every redraw
    (C_0A33_09CE, colour 8 drawn in exclusive-or): a pixel whose two
    colours differ by exactly that.
Every other pixel of the 320x200 screen must be equal.

Exit status 0 if so.
"""
import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools", "u6"))
import st_frame  # noqa: E402
import state_vars  # noqa: E402
import u6st  # noqa: E402


def cell_tiles(state, cell):
    """The tiles drawn in a map cell: the ground, then its objects."""
    out = [state["Tile_11x11"][cell]]
    i, n = state["Obj_11x11"][cell], 0
    while i and n < 256:
        out.append(state["D_D5DC"][i] & 0x7FF)
        i = state["D_E5E0"][i]
        n += 1
    return out


def compare(st_dir, shr_path, state_path, data, pointer=None):
    """(lines to print, 0 if equal where it must be). pointer: (x, y) of
    the ST's mouse pointer if it may be on its screen (a mouse script cut
    short stops the ST between redraws, where the pointer is drawn; the
    IIGS always takes its own off): pixels within a pointer's size of it
    are not compared."""
    st_screen = open(os.path.join(st_dir, "st_screen.raw"), "rb").read()
    shr = open(shr_path, "rb").read()
    gs = json.load(open(state_path))
    st = state_vars.from_st(st_frame.Snapshot(st_dir))
    tiles, anim = u6st.Tiles(data), u6st.AnimData(data)
    moving = (set(anim.tile[:anim.count])
              | set(range(u6st.SHORE_FIRST, u6st.SHORE_FIRST + len(u6st.SHORE_SOURCE)))
              | {t for t in range(u6st.NTILES) if tiles.masktype[t] & u6st.HAS_ANIM})
    storm = bool(st["SpellFx"][13] and gs["SpellFx"][13])
    view, text, dots = {}, {}, 0
    for y in range(200):
        for x in range(320):
            b = shr[y * 160 + (x >> 1)]
            b = b & 15 if x & 1 else b >> 4
            if b != st_screen[y * 320 + x]:
                if pointer and -16 <= x - pointer[0] < 24 and -16 <= y - pointer[1] < 24:
                    continue
                if 8 <= x < 168 and 8 <= y < 168:
                    if storm and b ^ st_screen[y * 320 + x] == 8:
                        dots += 1
                        continue
                    view[(x >> 4, y >> 4)] = view.get((x >> 4, y >> 4), 0) + 1
                else:
                    text[(x >> 3, y >> 3)] = text.get((x >> 3, y >> 3), 0) + 1
    lines, bad, skipped = [], 0, 0
    for (cx, cy), n in sorted(view.items()):
        a, b = cell_tiles(st, cy * 11 + cx), cell_tiles(gs, cy * 11 + cx)
        if a != b or any(t in moving for t in a):
            skipped += 1
            continue
        bad += 1
        lines.append(f"map cell ({cx},{cy}), tiles {a}: {n} pixels differ")
    if len(text) > 1:
        bad += 1
        lines.append("outside the map, pixels differ in the character cells "
                     + " ".join(f"({x},{y})" for x, y in sorted(text)))
    lines.append(f"SCREEN: {'equal' if not bad else 'NOT equal'} outside {skipped} animated map "
                 f"cells{' and the cursor' if text else ''}"
                 + (f" and {dots} pixels of the storm of dots" if storm else ""))
    return lines, bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("st_dir")
    ap.add_argument("shr")
    ap.add_argument("state")
    ap.add_argument("--data", default=os.path.join(ROOT, "build", "data"))
    args = ap.parse_args()
    lines, bad = compare(args.st_dir, args.shr, args.state, args.data)
    print("\n".join(lines))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
