#!/usr/bin/env python3
"""The game's initialized tables: the ST program's against this build's.

    compare_data.py [--build DIR] [--decomp DIR] [--extracted DIR] [--all]

The port's game logic is the MS-DOS source; the ST is the reference, and
its tables need not hold the MS-DOS numbers. The decompilation names
some 350 of GAME.PRG's variables after their MS-DOS counterparts, with
types (symbols/GAME.auto.csv). For each one that this build also has,
this compares the value the ST program starts with (read from GAME.PRG
itself) with the one the build starts with (read from fcc's data files,
BUILD/work/*.data.s), element by element: bytes as they are, 16-bit
numbers by value (the ST's are high byte first). The places of the names
in the ST program were worked out by the decompilation's tools, and some
byte tables are not quite where their name is: a byte table found whole
within 16 bytes (64 for one of 6 bytes or more) counts as equal.

Prints each variable that differs, with its first differences; --all
lists the ones compared too. Variables that hold addresses, and ones
either side leaves uninitialized, are not compared. Exit status 1 if any
differ that are not in EXPECTED below (differences looked at and
explained).
"""
import argparse
import csv
import glob
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
TEXT = 28                               # GAME.PRG's header

# name: why the comparison's difference is not one of the games'
EXPECTED = {
    "D_0369": "the decompilation has this name on another variable, the clock's hour",
    "D_0EF2": "the two names are a byte out and swapped: the ST has 1, -1, $1A, $26 there, as here",
    "D_0EF4": "see D_0EF2",
}

SIZES = {"char": 1, "uchar": 1, "short": 2, "ushort": 2}


def build_data(build):
    """{name: bytes or None} of every initialized variable in fcc's data
    files; None where a value is an address."""
    stems = {os.path.splitext(os.path.basename(p))[0]
             for p in glob.glob(os.path.join(ROOT, "src", "**", "*.c"), recursive=True)}
    out = {}
    for path in glob.glob(os.path.join(build, "work", "*.data.s")):
        if os.path.basename(path)[:-len(".data.s")] not in stems:
            continue                    # an earlier build's leftover
        name, data, known = None, bytearray(), True
        for line in open(path):
            m = re.match(r"^(\S+)?\s+(DA|DFB|DS|ADRL|ASC|HEX)\s+(.*?)\s*(;.*)?$", line.rstrip("\n"))
            if not m:
                continue
            label, op, arg = m.group(1), m.group(2), m.group(3)
            if label:
                if name:
                    out[name] = bytes(data) if known else None
                name, data, known = re.sub(r"^_seg_[0-9A-Za-z]+?_(?=[A-Za-z_])", "", label), bytearray(), True
            if op == "DS":
                known = False           # not initialized
            elif op in ("DA", "DFB"):
                for v in arg.split(","):
                    v = v.strip()
                    if re.fullmatch(r"\$[0-9A-Fa-f]+", v):
                        n = int(v[1:], 16)
                    elif re.fullmatch(r"-?\d+", v):
                        n = int(v) & 0xFFFF
                    else:
                        known = False
                        n = 0
                    data += struct.pack("<H", n) if op == "DA" else bytes([n & 0xFF])
            else:
                known = False
        if name:
            out[name] = bytes(data) if known else None
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--build", default=os.path.join(ROOT, "build"))
    ap.add_argument("--decomp", default=os.path.expanduser("~/Desktop/work/ultimavi-decomp"))
    ap.add_argument("--extracted")
    ap.add_argument("--all", action="store_true")
    args = ap.parse_args()
    extracted = args.extracted or os.path.join(args.decomp, "extracted")
    prg = None
    for folder in sorted(os.listdir(extracted)):
        if os.path.isfile(os.path.join(extracted, folder, "GAME.PRG")):
            prg = open(os.path.join(extracted, folder, "GAME.PRG"), "rb").read()
            break
    if prg is None:
        sys.exit("compare_data: no GAME.PRG under " + extracted)
    text_size, data_size = struct.unpack_from(">II", prg, 2)
    ours = build_data(args.build)
    compared, differ, unexpected = 0, 0, 0
    for row in csv.reader(open(os.path.join(args.decomp, "symbols", "GAME.auto.csv"))):
        if len(row) < 3 or not row[2].startswith("data:"):
            continue
        offset, name = int(row[0], 16), row[1]
        m = re.fullmatch(r"data:(\w+)((?:\[\d+\])*)", row[2])
        if not m or m.group(1) not in SIZES or ours.get(name) is None:
            continue
        size = SIZES[m.group(1)]
        count = 1
        for d in re.findall(r"\[(\d+)\]", m.group(2)):
            count *= int(d)
        if offset + size * count > text_size + data_size:
            continue                    # in the ST's bss
        st = prg[TEXT + offset: TEXT + offset + size * count]
        gs = ours[name]
        if len(gs) < size * count:
            # (the build's table is shorter than the ST's type says: compare what there is)
            count = len(gs) // size
        fmt = {1: "B", 2: "H"}[size]
        a = struct.unpack(f">{count}{fmt}", st[:size * count])
        b = struct.unpack(f"<{count}{fmt}", gs[:size * count])
        compared += 1
        bad = [i for i in range(count) if a[i] != b[i]]
        if bad and size == 1 and count >= 4:
            # The names' places in the ST program are worked out, not known,
            # and a byte table after an odd-sized one is easily a byte or two
            # off: the same bytes close by are the same table.
            reach = 16 if count < 6 else 64
            near = prg[TEXT + offset - reach: TEXT + offset + count + reach].find(gs[:count])
            if near >= 0:
                bad = []
                if args.all:
                    print(f"{name:18s} {row[2][5:]:14s} equal, {near - reach:+d} bytes from where the name is")
                continue
        if bad:
            differ += 1
            if name not in EXPECTED:
                unexpected += 1
            print(f"{name:18s} {row[2][5:]:14s} {len(bad)} of {count} differ (ST/IIGS): "
                  + ", ".join(f"[{i}] {a[i]:x}/{b[i]:x}" for i in bad[:6])
                  + (f"   ({EXPECTED[name]})" if name in EXPECTED else ""))
        elif args.all:
            print(f"{name:18s} {row[2][5:]:14s} equal")
    print(f"DATA: {compared} variables compared, {differ} differ"
          + (f", {differ - unexpected} of them explained" if differ != unexpected else ""))
    sys.exit(1 if unexpected else 0)


if __name__ == "__main__":
    main()
