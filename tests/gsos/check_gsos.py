#!/usr/bin/env python3
"""Boot a GS/OS probe image in headless MAME and judge its results.
The GS/OS Loader picks the probe's banks, so the map's
addresses are only offsets: the data segment is found by gs_sig at its
offset in a bank (mamerun.run(find=...)), and gs_val, gs_stage, gs_magic
are read from that bank. Cases as tests/common/cases.py reads them.
"""
import argparse
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "common"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools", "mame"))
import mamerun  # noqa: E402
import shr  # noqa: E402
from cases import read_cases, read_map  # noqa: E402

SIG = 0x55364753                          # include/gsos.h GS_SIG


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--cases", required=True)
    ap.add_argument("--magic", type=lambda s: int(s, 0), required=True)
    ap.add_argument("--seconds", type=float, default=120)
    ap.add_argument("--shot", help="PNG of the Super Hi-Res screen at the end")
    # GS/OS 6.0.1 does not get past its start in MAME with the Apple II
    # SCSI Card; with a CFFA 2.0 it boots.
    ap.add_argument("--card", default="cffa2", help="slot 7 disk card (MAME's name)")
    ap.add_argument("--image2", help="a second volume (copied: the probe writes to it)")
    args = ap.parse_args()

    syms = read_map(args.map)
    cases = read_cases(args.cases)
    rel = lambda name: mamerun.REL + (syms[name] & 0xFFFF)     # noqa: E731
    dumps = [("val", rel("gs_val"), 4 * len(cases)), ("stage", rel("gs_stage"), 2),
             ("magic", rel("gs_magic"), 2), ("shr", 0xE12000, 0x8000)]
    image2 = None
    if args.image2:
        work = tempfile.mkdtemp(prefix="gsprobe")
        image2 = os.path.join(work, "vol2.po")
        shutil.copyfile(args.image2, image2)
    r = mamerun.run(args.image, waits=[(rel("gs_magic"), args.magic)], dumps=dumps,
                    seconds=args.seconds, settle=30, find=(syms["gs_sig"] & 0xFFFF, SIG),
                    card=args.card, image2=image2)
    if image2:
        shutil.rmtree(work)
    if r["status"] == "no-output":
        print(r.get("mame_output", ""))
        sys.exit("check_gsos: MAME produced no result")
    if args.shot:
        png, _ = shr.render(bytes.fromhex(r["dumps"]["shr"]["hex"]))
        open(args.shot, "wb").write(png)
        print(f"SHR screen written to {args.shot}")
    if "bank" not in r:
        print(f"probe data segment not found (status {r['status']}, frame {r['frame']}); "
              f"PC ${r['regs'].get('PB', 0):02X}:{r['regs'].get('PC', 0):04X}")
        print("PROBE: FAIL (not loaded)")
        sys.exit(1)
    print(f"data segment at ${r['bank']:02X}:0000 (found at frame {r['bank_frame']})")
    got = struct.unpack(f"<{len(cases)}I", bytes.fromhex(r["dumps"]["val"]["hex"]))
    stage = struct.unpack("<H", bytes.fromhex(r["dumps"]["stage"]["hex"]))[0]
    finished = struct.unpack("<H", bytes.fromhex(r["dumps"]["magic"]["hex"]))[0] == args.magic
    fails = 0
    for i, ((name, want), v) in enumerate(zip(cases, got)):
        if not finished and i > stage:
            mark = "not run"
        elif not finished and i == stage:
            mark = "CRASHED HERE?"
            fails += 1
        elif want is None:
            mark = "info"
        elif v == want:
            mark = "ok"
        else:
            mark = f"FAIL (want 0x{want:X})"
            fails += 1
        print(f"{i:3d} {name:22s} 0x{v:08X}  {mark}")
    print(f"finished: {finished}, frames: {r['frame']}")
    ok = finished and fails == 0
    print("PROBE: " + ("PASS" if ok else f"FAIL ({fails} case failures)"))
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
