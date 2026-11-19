#!/usr/bin/env python3
"""Where two runs first ask for a different random number.

    rand_trace.py ST_TRACE IIGS_LOG [--snapshot DIR] [--context N]

When a play script leaves the two games in different states
(play_test.py), the quickest way to the cause is the first random number
one of them drew and the other did not: the game draws one for nearly
everything, and both draw the same until something differs.

ST_TRACE: what `st_frame.py capture ... --trace-rand FILE` wrote: Hatari's
dump of the stack at every call of the ST's OSI_rand.
IIGS_LOG: the IIGS program's own list, which it keeps at test stage 3
(src/game/osi.c osi_rand_log: the two arguments of each of its first 8192
draws): `run_game.py --stage 3 ... --far-dump osi_rand_log:32768:FILE`.
Both runs must have had the same seed, keys and saved game.

Prints the first draw whose range differs, with a few around it, and for
the ST's the address the call came from (as an offset into GAME.PRG's
text, to look up in ../ultimavi-decomp: with --snapshot, the folder of
the same capture, the offset is exact; else the usual load address is
assumed). After the script's last key both go on drawing for the idle
animation, as often as each has time: a difference out there means
nothing, and the IIGS's list simply ends (0, 0).

Exit status 0 if no draw differs before the IIGS's list ends.
"""
import argparse
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

USUAL_TEXT = 0x1B56E                    # where GAME.PRG's text loads under EmuTOS, 2 MB


def st_draws(path):
    """[(return address, lo, hi)] from Hatari's memory dumps: the first
    line of each block is the stack at the call."""
    out, prev = [], None
    for line in open(path, errors="replace"):
        m = re.match(r"^([0-9A-F]{8}): ((?:[0-9a-f]{2} ){16})", line)
        if not m:
            prev = None
            continue
        at = int(m.group(1), 16)
        if prev is None or at != prev + 16:
            b = bytes(int(x, 16) for x in m.group(2).split())
            out.append(struct.unpack(">IHH", b[:8]))
        prev = at
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("st_trace")
    ap.add_argument("iigs_log")
    ap.add_argument("--snapshot", metavar="DIR")
    ap.add_argument("--context", type=int, default=5)
    args = ap.parse_args()
    text = USUAL_TEXT
    if args.snapshot:
        import st_frame
        text = st_frame.Snapshot(args.snapshot).text
    st = st_draws(args.st_trace)
    raw = open(args.iigs_log, "rb").read()
    gs = [struct.unpack_from("<HH", raw, 4 * i) for i in range(len(raw) // 4)]
    while gs and gs[-1] == (0, 0):
        gs.pop()
    n = min(len(st), len(gs))
    for i in range(n):
        if st[i][1:] != gs[i]:
            print(f"draw {i}: the ST asks for {st[i][1]}..{st[i][2]}, the IIGS for {gs[i][0]}..{gs[i][1]}")
            for k in range(max(0, i - args.context), min(n, i + args.context + 1)):
                print(f"  {k:5d}  ST {st[k][1]:5d}..{st[k][2]:<5d} from text+${st[k][0] - text:05x}"
                      f"   IIGS {gs[k][0]:5d}..{gs[k][1]:<5d}" + ("   <--" if st[k][1:] != gs[k] else ""))
            sys.exit(1)
    print(f"rand_trace: the first {n} draws ask for the same ranges "
          f"(ST {len(st)} in all, IIGS {len(gs)})")


if __name__ == "__main__":
    main()
