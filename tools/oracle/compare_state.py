#!/usr/bin/env python3
"""Compare the game's variables on the IIGS with the ST's.

    compare_state.py ST_SNAPSHOT_DIR IIGS_STATE.json [--idle] [--only NAME,...]
                     [--skip NAME,...] [--show N]

ST_SNAPSHOT_DIR is from tools/oracle/st_frame.py capture; IIGS_STATE.json
from tools/run_game.py --state. Both must have been taken at the same
point of the same run: the same --stage and --seed. For every variable in
tools/oracle/state_vars.py, prints how many elements differ and the first
N of them (index: ST value, IIGS value). Exit status 1 if any differ.

--idle: for two snapshots taken while the game waits for a command, at
moments that cannot be made the same. Waiting, the game animates: actors
change frame, and it draws random numbers to do so. So the type/frame
words are compared on the type alone, and the view's tile list and the
random seed are left out.
"""
import argparse
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import st_frame  # noqa: E402
import state_vars  # noqa: E402


def draws(seed, first=0x1235, limit=2000000):
    """How many random numbers lead from the test's first seed to this
    one (osi.c OSI_rand: seed * 65539), or "?"."""
    s = first | 1
    for n in range(limit):
        if s == seed:
            return n
        s = s * 65539 & 0xFFFFFFFF
    return "?"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("st")
    ap.add_argument("iigs")
    ap.add_argument("--only")
    ap.add_argument("--skip")
    ap.add_argument("--show", type=int, default=6)
    ap.add_argument("--idle", action="store_true")
    args = ap.parse_args()
    st = state_vars.from_st(st_frame.Snapshot(args.st))
    gs = json.load(open(args.iigs))
    only = set(args.only.split(",")) if args.only else None
    skip = set(args.skip.split(",")) if args.skip else set()
    if args.idle:
        skip |= {"D_D5DC", "osi_seed"}
        for name in ("ObjShapeType", "OrigShapeType"):
            st[name] = [v & 0x3FF for v in st[name]]
            gs[name] = [v & 0x3FF for v in gs[name]]
    # A position is three bytes, and what is not on the map (carried, held,
    # inside something) has in the first two the number of what holds it.
    # The third is then whatever the stack held when the object was last
    # read back from an object file: the ST's writer never sets it (0, 2
    # or 7 have been seen), the IIGS's writes 0, and nothing reads it
    # (docs/PORTING.md). So for those only the two bytes are compared.
    if "ObjPos" in st and "ObjPos" in gs and "ObjStatus" in gs:
        for side in (st, gs):
            side["ObjPos"] = [v & 0xFFFF if status & 0x18 else v
                              for v, status in zip(side["ObjPos"], side["ObjStatus"])]
    bad = same = 0
    for name, _, kind, count, _ in state_vars.VARS:
        if (only and name not in only) or name in skip:
            continue
        if name not in gs:
            print(f"{name:14s} not in the IIGS state")
            continue
        diff = [(i, a, b) for i, (a, b) in enumerate(zip(st[name], gs[name])) if a != b]
        if not diff:
            same += 1
            continue
        bad += 1
        fmt = "%06x" if kind == "coord" else "%x"
        some = ", ".join(f"[{i:#x}] {fmt % a}/{fmt % b}" for i, a, b in diff[:args.show])
        print(f"{name:14s} {len(diff):5d} of {count} differ (ST/IIGS): {some}")
    # The random seed as each game first found no key waiting: after the
    # script and before the idle animation, which draws numbers as often
    # as there is time, has drawn any. Only if both runs kept it.
    seed_file = os.path.join(args.st, "st_seed_idle.bin")
    if args.idle and os.path.exists(seed_file) and "osi_seed_idle" in gs and not only:
        a = struct.unpack(">I", open(seed_file, "rb").read(4))[0]
        b = gs["osi_seed_idle"][0]
        if a == b:
            same += 1
        else:
            bad += 1
            print(f"random seed after the last key differs (ST/IIGS): {a:08x}/{b:08x}: "
                  f"{draws(a)} numbers drawn / {draws(b)}")
    print(f"STATE: {same} variables equal, {bad} differ")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
