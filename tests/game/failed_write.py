#!/usr/bin/env python3
"""A write that fails in the middle of a save: does the game come through?

    failed_write.py --build BUILD

The party saves (Ctrl-S, Y) and the third write of the save writes nothing,
as if the volume were full (tools/run_game.py --fail-write, a fault put
into src/platform/iigs/pfile.c by the test file). The game's own answer to
that is its "Disk full" question; the script answers S, "save and
continue", and walks on. Then:

- the program's log has the failed write, and the game is still running;
- every file of the saved game is there and whole: each object file is
  its count and that many 8-byte records, OBJLIST has its full length.

IIGS only: there is no way to make the ST's write fail at the same call.
"""
import argparse
import os
import shutil
import struct
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "oracle"))
import savegame  # noqa: E402

KEYS = "left,left,0x13,y,S,right,right"
OBJLIST_SIZE = 7283                     # as the game writes it (the file on the ST's disk is 256 longer)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", default=os.path.join(ROOT, "build"))
    ap.add_argument("--seed", default="0x1235")
    args = ap.parse_args()
    work = os.path.join(args.build, "failed-write")
    shutil.rmtree(work, ignore_errors=True)
    start, files = os.path.join(work, "start"), os.path.join(work, "files")
    os.makedirs(start)
    for name, data in savegame.variant(os.path.join(args.build, "data"), "326,419,0").items():
        open(os.path.join(start, name), "wb").write(data)
    r = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "tools", "run_game.py"),
                        "--build", args.build, "--seed", args.seed, "--stage", "3", "--zip",
                        "--savegame", start, "--keys", KEYS, "--fail-write", "3", "--files", files],
                       capture_output=True, text=True)
    bad = []
    if r.returncode or "GAME: PASS" not in r.stdout:
        print(r.stdout[-1500:])
        bad.append("the game did not come to rest")
    if "disk error: function 6" not in r.stdout:
        bad.append("no write failed")
    names = sorted(os.listdir(files)) if os.path.isdir(files) else []
    blocks = [n for n in names if n.upper().startswith("OBJBLK")]
    if len(blocks) != 69:
        bad.append(f"{len(blocks)} object files, not 69")
    for n in blocks:
        d = open(os.path.join(files, n), "rb").read()
        if len(d) < 2 or struct.unpack(">H", d[:2])[0] * 8 + 2 != len(d):
            bad.append(f"{n} is not whole ({len(d)} bytes)")
    lists = [n for n in names if n.upper() == "OBJLIST"]
    if not lists or os.path.getsize(os.path.join(files, lists[0])) != OBJLIST_SIZE:
        bad.append("OBJLIST is missing or short")
    for b in bad:
        print("failed_write:", b)
    print("FAILED WRITE: " + ("FAIL" if bad else f"PASS  ({len(names)} files whole after it)"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
