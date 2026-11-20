#!/usr/bin/env python3
"""The IIGS's battery RAM with slot 5 set to "Your Card", made by the
machine itself: MAME runs tests/gsos/bram_main.c (WriteBParam, so the
checksum is the ROM's) and keeps the battery RAM it leaves.

    bram.py BRAM.po BRAM.map OUT.rtc
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import mamerun  # noqa: E402
import run_game  # noqa: E402


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    image, map_path, out = sys.argv[1:]
    syms = run_game.read_map(map_path)
    rel = lambda name: mamerun.REL + (syms[name] & 0xFFFF)      # noqa: E731
    r = mamerun.run(image, [(rel("bram_state"), 0x5501)],
                    [("before", rel("bram_before"), 2), ("after", rel("bram_after"), 2)],
                    120, 60, find=(syms["gs_sig"] & 0xFFFF, run_game.SIG), card="cffa2", bram_out=out)
    d = {k: int.from_bytes(bytes.fromhex(v["hex"]), "little") for k, v in r.get("dumps", {}).items()}
    if r.get("status") != "hit" or not os.path.exists(out):
        sys.exit(f"bram: slot 5 was not set (status {r.get('status')}, {d})")
    b = open(out, "rb").read()
    print(f"{out}: slot 5 was {d.get('before')}, is {d.get('after')} (battery RAM byte $25 = {b[0x25]}, "
          f"checksum {b[0xfc:].hex()})")


if __name__ == "__main__":
    main()
