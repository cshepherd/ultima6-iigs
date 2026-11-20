#!/usr/bin/env python3
"""A SoundFont (.sf2) read for what mid2mod.py takes from it: a preset's
zones (which keys each plays, at what pitch its sample was recorded, where
the sample loops) and the samples themselves, 16 bits.

    sf2.py FILE.sf2                 its presets
    sf2.py FILE.sf2 PRESET [BANK]   one preset's zones

Only what is needed: no modulators, and of the generators the key and
velocity ranges, the root key and tuning, the loop mode, the sample's
offsets and the volume envelope's times.
"""
import struct
import sys

GEN = {  # SoundFont 2.01 generator numbers
    "start": 0, "end": 1, "loop_start": 2, "loop_end": 3, "start_coarse": 4, "end_coarse": 12,
    "attack": 34, "hold": 35, "decay": 36, "sustain": 37, "release": 38,
    "instrument": 41, "key_range": 43, "vel_range": 44, "loop_start_coarse": 45,
    "attenuation": 48, "loop_end_coarse": 50, "coarse": 51, "fine": 52, "sample": 53, "mode": 54,
    "scale": 56, "root": 58,
}
NAME = {v: k for k, v in GEN.items()}


class Zone:
    """One sample of a preset and where it is used. lo, hi: its keys.
    root: the key the sample was recorded at, with `cents` more. start,
    end, loop_start, loop_end: places in the file's sample data (loop 0
    0 if it does not loop). rate: samples a second."""

    def __repr__(self):
        return (f"Zone(keys {self.lo}-{self.hi}, root {self.root}{self.cents:+d}c, {self.end - self.start} samples "
                f"at {self.rate}, loop {self.loop_start - self.start}-{self.loop_end - self.start}, {self.name!r})")


class SoundFont:
    def __init__(self, path):
        self.path = path
        self.f = open(path, "rb")
        head = self.f.read(12)
        if head[:4] != b"RIFF" or head[8:] != b"sfbk":
            sys.exit(f"sf2: {path} is not a SoundFont")
        size = struct.unpack("<I", head[4:8])[0]
        self.smpl = (0, 0)
        tables = {}
        at = 12
        while at < size + 8:
            self.f.seek(at)
            cid, n = struct.unpack("<4sI", self.f.read(8))
            if cid == b"LIST":
                kind = self.f.read(4)
                p = at + 12
                while p < at + 8 + n:
                    self.f.seek(p)
                    sub, m = struct.unpack("<4sI", self.f.read(8))
                    if kind == b"sdta" and sub == b"smpl":
                        self.smpl = (p + 8, m)
                    elif kind == b"pdta":
                        tables[sub] = self.f.read(m)
                    p += 8 + m + (m & 1)
            at += 8 + n + (n & 1)
        t = tables
        self.phdr = [struct.unpack("<20sHHHIII", t[b"phdr"][i:i + 38]) for i in range(0, len(t[b"phdr"]), 38)]
        self.pbag = [struct.unpack("<HH", t[b"pbag"][i:i + 4]) for i in range(0, len(t[b"pbag"]), 4)]
        self.pgen = [struct.unpack("<Hh", t[b"pgen"][i:i + 4]) for i in range(0, len(t[b"pgen"]), 4)]
        self.inst = [struct.unpack("<20sH", t[b"inst"][i:i + 22]) for i in range(0, len(t[b"inst"]), 22)]
        self.ibag = [struct.unpack("<HH", t[b"ibag"][i:i + 4]) for i in range(0, len(t[b"ibag"]), 4)]
        self.igen = [struct.unpack("<Hh", t[b"igen"][i:i + 4]) for i in range(0, len(t[b"igen"]), 4)]
        self.shdr = [struct.unpack("<20sIIIIIBbHH", t[b"shdr"][i:i + 46]) for i in range(0, len(t[b"shdr"]), 46)]

    @staticmethod
    def _text(b):
        return b.split(b"\0")[0].decode("latin1").strip()

    def presets(self):
        """[(bank, preset, name)], without the end marker."""
        return sorted((p[2], p[1], self._text(p[0])) for p in self.phdr[:-1])

    @staticmethod
    def _gens(gens, first, last):
        out = {}
        for number, amount in gens[first:last]:
            out[number] = amount
        return out

    @staticmethod
    def _range(amount):
        return amount & 0xFF, amount >> 8 & 0xFF

    def zones(self, preset, bank=0):
        """The zones of a preset, by key."""
        out = []
        for i, p in enumerate(self.phdr[:-1]):
            if p[1] != preset or p[2] != bank:
                continue
            for b in range(p[3], self.phdr[i + 1][3]):
                pg = self._gens(self.pgen, self.pbag[b][0], self.pbag[b + 1][0])
                if GEN["instrument"] not in pg:
                    continue
                k = pg[GEN["instrument"]]
                glob = {}
                for z in range(self.inst[k][1], self.inst[k + 1][1]):
                    ig = self._gens(self.igen, self.ibag[z][0], self.ibag[z + 1][0])
                    if GEN["sample"] not in ig:
                        glob = ig               # the instrument's own settings, for all its zones
                        continue
                    g = dict(glob)
                    g.update(ig)
                    s = self.shdr[g[GEN["sample"]]]
                    zone = Zone()
                    zone.name = self._text(s[0])
                    zone.lo, zone.hi = self._range(g.get(GEN["key_range"], 0x7F00))
                    plo, phi = self._range(pg.get(GEN["key_range"], 0x7F00))
                    zone.lo, zone.hi = max(zone.lo, plo), min(zone.hi, phi)
                    zone.vel = self._range(g.get(GEN["vel_range"], 0x7F00))
                    zone.root = g[GEN["root"]] if g.get(GEN["root"], -1) >= 0 else s[6]
                    zone.cents = (s[7] + g.get(GEN["fine"], 0) + 100 * g.get(GEN["coarse"], 0)
                                  + pg.get(GEN["fine"], 0) + 100 * pg.get(GEN["coarse"], 0))
                    zone.rate = s[5]
                    zone.start = s[1] + g.get(GEN["start"], 0) + 32768 * g.get(GEN["start_coarse"], 0)
                    zone.end = s[2] + g.get(GEN["end"], 0) + 32768 * g.get(GEN["end_coarse"], 0)
                    looped = g.get(GEN["mode"], 0) & 3 in (1, 3)
                    zone.loop_start = s[3] + g.get(GEN["loop_start"], 0) + 32768 * g.get(GEN["loop_start_coarse"], 0)
                    zone.loop_end = s[4] + g.get(GEN["loop_end"], 0) + 32768 * g.get(GEN["loop_end_coarse"], 0)
                    if not looped:
                        zone.loop_start = zone.loop_end = zone.start
                    zone.gens = {NAME.get(n, n): a for n, a in g.items()}
                    zone.sample = g[GEN["sample"]]
                    zone.kind = s[9]
                    if zone.lo <= zone.hi:
                        out.append(zone)
        return sorted(out, key=lambda z: (z.lo, z.vel))

    def read(self, start, count):
        """`count` samples from `start`, signed 16-bit."""
        import array
        self.f.seek(self.smpl[0] + 2 * start)
        data = array.array("h")
        data.frombytes(self.f.read(2 * count))
        if sys.byteorder == "big":
            data.byteswap()
        return data


def main():
    font = SoundFont(sys.argv[1])
    if len(sys.argv) < 3:
        for bank, preset, name in font.presets():
            print(f"{bank:3d}:{preset:03d} {name}")
        return
    bank = int(sys.argv[3]) if len(sys.argv) > 3 else 0
    for zone in font.zones(int(sys.argv[2]), bank):
        print(zone, {k: v for k, v in zone.gens.items() if k in ("attack", "hold", "decay", "sustain", "release",
                                                                "attenuation", "mode", "scale")}, "vel", zone.vel)


if __name__ == "__main__":
    main()
