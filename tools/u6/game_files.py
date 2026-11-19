#!/usr/bin/env python3
"""The original game files: hash them, and stage them for the IIGS volume.

    game_files.py hash  EXTRACTED                 > tests/fixtures/st_files.sha256
    game_files.py stage EXTRACTED OUT [--baseline tests/fixtures/st_files.sha256]

EXTRACTED is the Atari ST disk extraction (../ultimavi-decomp/extracted:
disk1..disk4). The game's data is disks 2-4 minus the programs, the typed-up
manuals a cracked release added (*.DOC) and the 2-byte files the ST used to
tell which disk is in the drive. Nothing here is ever committed; the
baseline holds names, sizes and SHA-256 only.

stage writes OUT/NAME#060000 (and OUT/SAVEGAME/NAME#060000), the naming
cadius takes file type and aux type from, and OUT/manifest.txt. With
--baseline, a file that is missing or differs from the baseline is an
error: every later test assumes exactly these bytes.
"""
import argparse
import hashlib
import os
import shutil
import sys

DISKS = ("disk2", "disk3", "disk4")
SKIP_EXT = (".PRG", ".DOC")
MARKERS = {"PROGRAM", "PORTRAIT", "PLAYER", "POPULACE"}     # disk identity, 2 bytes each


def game_files(extracted):
    """[(relative name, path)] sorted by name; relative names use '/'."""
    out = {}
    for d in DISKS:
        root = os.path.join(extracted, d)
        if not os.path.isdir(root):
            sys.exit(f"game_files: no {root}")
        for dirpath, _, names in os.walk(root):
            for n in names:
                rel = os.path.relpath(os.path.join(dirpath, n), root).replace(os.sep, "/").upper()
                if rel.endswith(SKIP_EXT) or rel in MARKERS or n.startswith("."):
                    continue
                if rel in out:
                    sys.exit(f"game_files: {rel} is on two disks")
                out[rel] = os.path.join(dirpath, n)
    return sorted(out.items())


def digest(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


def read_baseline(path):
    base = {}
    for line in open(path):
        p = line.split()
        if len(p) == 3 and not line.startswith("#"):
            base[p[2]] = (p[0], int(p[1]))
    return base


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("hash")
    h.add_argument("extracted")
    s = sub.add_parser("stage")
    s.add_argument("extracted")
    s.add_argument("out")
    s.add_argument("--baseline")
    args = ap.parse_args()
    files = game_files(args.extracted)
    if args.cmd == "hash":
        print("# Ultima VI (Atari ST) game data: sha256, size, name. tools/u6/game_files.py hash")
        for rel, path in files:
            print(f"{digest(path)} {os.path.getsize(path):7d} {rel}")
        return
    base = read_baseline(args.baseline) if args.baseline else None
    if base is not None:
        missing = sorted(set(base) - {rel for rel, _ in files})
        if missing:
            sys.exit(f"game_files: missing from {args.extracted}: {', '.join(missing)}")
    shutil.rmtree(args.out, ignore_errors=True)
    os.makedirs(args.out)
    lines, total = [], 0
    for rel, path in files:
        d, size = digest(path), os.path.getsize(path)
        if base is not None and base.get(rel) != (d, size):
            sys.exit(f"game_files: {rel} is not the baseline's file "
                     f"({'not listed' if rel not in base else 'different bytes'})")
        dst = os.path.join(args.out, rel + "#060000")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(path, dst)
        lines.append(f"{d} {size:7d} {rel}\n")
        total += size
    with open(os.path.join(args.out, "manifest.txt"), "w") as f:
        f.writelines(lines)
    print(f"game_files: {len(files)} files, {total} bytes -> {args.out}"
          + (" (baseline matched)" if base is not None else ""))


if __name__ == "__main__":
    main()
