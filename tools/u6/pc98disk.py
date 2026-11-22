#!/usr/bin/env python3
"""The PC-98 edition's disks (.hdm: a 1.2 MB floppy's sectors, FAT12 with
1,024-byte sectors) listed, or their files copied out.

    pc98disk.py list DISK.hdm...
    pc98disk.py extract DISK.hdm... --out DIR      (DIR/<disk name>/<path>)

Only the boot sector's own figures are used (sector size, FAT, root), so
any FAT12 floppy image of the kind reads the same. The files are the
game's: they go under build/, never into the repository."""
import argparse
import os
import struct
import sys


class Fat12:
    def __init__(self, data):
        self.data = data
        (self.sector, self.per_cluster, reserved, fats, self.root_entries, total, _media,
         per_fat) = struct.unpack_from("<HBHBHHBH", data, 11)
        if self.sector not in (512, 1024) or not self.per_cluster or not fats:
            raise ValueError("not a FAT12 disk")
        self.fat = data[reserved * self.sector:(reserved + per_fat) * self.sector]
        self.root_at = (reserved + fats * per_fat) * self.sector
        self.data_at = self.root_at + (self.root_entries * 32 + self.sector - 1) // self.sector * self.sector
        self.cluster = self.sector * self.per_cluster

    def next(self, c):
        v = struct.unpack_from("<H", self.fat, c * 3 // 2)[0]
        return v >> 4 if c & 1 else v & 0xFFF

    def chain(self, c):
        seen = set()
        while 2 <= c < 0xFF0 and c not in seen:
            seen.add(c)
            yield c
            c = self.next(c)

    def read(self, first, size):
        out = b"".join(self.data[self.data_at + (c - 2) * self.cluster:self.data_at + (c - 1) * self.cluster]
                       for c in self.chain(first))
        return out if size is None else out[:size]

    def entries(self, raw):
        for i in range(0, len(raw) - 31, 32):
            e = raw[i:i + 32]
            if e[0] == 0:
                break
            if e[0] == 0xE5 or e[11] == 0x0F or e[11] & 8:       # deleted, long name, volume label
                continue
            name = e[0:8].decode("latin1").rstrip()
            ext = e[8:11].decode("latin1").rstrip()
            if name in (".", ".."):
                continue
            yield (name + ("." + ext if ext else ""), e[11], struct.unpack_from("<H", e, 26)[0],
                   struct.unpack_from("<L", e, 28)[0])

    def walk(self, raw=None, path=""):
        raw = self.data[self.root_at:self.root_at + self.root_entries * 32] if raw is None else raw
        for name, attr, first, size in self.entries(raw):
            full = path + name
            if attr & 0x10:
                yield from self.walk(self.read(first, None), full + "/")
            else:
                yield full, self.read(first, size)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=("list", "extract"))
    ap.add_argument("disks", nargs="+")
    ap.add_argument("--out")
    args = ap.parse_args()
    for disk in args.disks:
        fs = Fat12(open(disk, "rb").read())
        label = os.path.splitext(os.path.basename(disk))[0]
        print(f"{disk}: {fs.sector}-byte sectors")
        for path, body in fs.walk():
            if args.command == "list":
                print(f"  {len(body):8d}  {path}")
            else:
                dest = os.path.join(args.out, label, path)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                open(dest, "wb").write(body)
    return 0


if __name__ == "__main__":
    sys.exit(main())
