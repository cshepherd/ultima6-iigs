#!/usr/bin/env python3
"""Files read out of a CD image: an ISO 9660 volume in a BIN/CUE pair of
one MODE1/2352 track (the FM Towns Ultima VI disc is that), or in a plain
.iso of 2,048-byte sectors.

    iso.py IMAGE                  every file: its sector, length and path
    iso.py IMAGE PATH OUT         one file out
    iso.py IMAGE --all OUTDIR     all of them (PATH/NAME under OUTDIR)

IMAGE is the .bin, the .iso or the .cue (whose FILE line names the .bin).
Only what the directory records say is used: names as they are there,
upper case, less the ";1" of a version.
"""
import os
import re
import struct
import sys


class Disc:
    def __init__(self, path):
        if path.lower().endswith(".cue"):
            text = open(path, encoding="latin1").read()
            m = re.search(r'FILE\s+"([^"]+)"', text)
            if not m:
                sys.exit(f"iso: no FILE line in {path}")
            if not re.search(r"TRACK\s+01\s+MODE1/2352", text):
                sys.exit(f"iso: {path}: track 1 is not MODE1/2352")
            path = os.path.join(os.path.dirname(path), m.group(1))
        self.path = path
        self.f = open(path, "rb")
        head = self.f.read(16)
        # a raw sector begins with the twelve bytes of sync
        self.raw = head[:12] == b"\x00" + b"\xff" * 10 + b"\x00"
        self.sector, self.skip = (2352, 16) if self.raw else (2048, 0)
        pvd = self.read_sectors(16, 1)
        if pvd[:6] != b"\x01CD001":
            sys.exit(f"iso: {path}: no ISO 9660 volume descriptor at sector 16")
        self.volume = pvd[40:72].decode("ascii", "replace").strip()
        self.root = self._record(pvd[156:190])

    def read_sectors(self, first, count):
        out = bytearray()
        for n in range(first, first + count):
            self.f.seek(n * self.sector + self.skip)
            out += self.f.read(2048)
        return bytes(out)

    @staticmethod
    def _record(r):
        extent, size = struct.unpack("<L", r[2:6])[0], struct.unpack("<L", r[10:14])[0]
        name = r[33:33 + r[32]]
        return dict(extent=extent, size=size, dir=bool(r[25] & 2), name=name)

    def listdir(self, d):
        data = self.read_sectors(d["extent"], (d["size"] + 2047) // 2048)
        at, out = 0, []
        while at < len(data):
            n = data[at]
            if n == 0:                  # (records do not cross a sector: on to the next)
                at = (at // 2048 + 1) * 2048
                continue
            e = self._record(data[at:at + n])
            at += n
            if e["name"] in (b"\x00", b"\x01"):
                continue
            e["name"] = e["name"].decode("ascii", "replace").split(";")[0].rstrip(".")
            out.append(e)
        return out

    def walk(self, d=None, prefix=""):
        """(path, record) of every file."""
        for e in self.listdir(d or self.root):
            path = prefix + e["name"]
            if e["dir"]:
                yield from self.walk(e, path + "/")
            else:
                yield path, e

    def find(self, path):
        want = path.strip("/").upper()
        for p, e in self.walk():
            if p.upper() == want:
                return e
        return None

    def read(self, e):
        return self.read_sectors(e["extent"], (e["size"] + 2047) // 2048)[:e["size"]]


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    disc = Disc(sys.argv[1])
    if len(sys.argv) == 2:
        total = 0
        for path, e in disc.walk():
            print(f"{e['extent']:7d} {e['size']:10d}  {path}")
            total += e["size"]
        print(f"volume {disc.volume}: {total} bytes of files")
    elif sys.argv[2] == "--all":
        for path, e in disc.walk():
            out = os.path.join(sys.argv[3], path)
            os.makedirs(os.path.dirname(out), exist_ok=True)
            open(out, "wb").write(disc.read(e))
    else:
        e = disc.find(sys.argv[2])
        if not e:
            sys.exit(f"iso: no {sys.argv[2]} on the disc")
        open(sys.argv[3], "wb").write(disc.read(e))


if __name__ == "__main__":
    main()
