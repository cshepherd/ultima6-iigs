#!/usr/bin/env python3
"""A module made by mid2mod.py, looked at and listened to on this machine.

    modplay.py FILE.mod                     what is in it
    modplay.py FILE.mod --wav OUT.wav       played into a sound file
    modplay.py FILE.mod --against FILE.MID  every note of the MIDI file must be in it

Plays what mid2mod.py writes and no more: notes, the effects 4 (vibrato),
A (volume slide), B (jump), C (volume), EC (cut), ED (delay) and F (speed
and tempo), samples looped from their start or played once. The tracks
are on the two sides as NinjaTracker's player puts them (1, 4, 5, 8... on
one, 2, 3, 6, 7... on the other).

--against is the check of the conversion: the module's notes, read back
out of its patterns, are set beside the MIDI file's. Each pitch must have
the same notes in the same order in both, and no note may be more than
30 ms from where the file has it, once the module's tempo (a whole
number) is allowed for.
"""
import argparse
import math
import os
import struct
import sys
import wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import midi  # noqa: E402
import waves  # noqa: E402

CLOCK = 7093789.2
SINE = [0, 24, 49, 74, 97, 120, 141, 161, 180, 197, 212, 224, 235, 244, 250, 253,
        255, 253, 250, 244, 235, 224, 212, 197, 180, 161, 141, 120, 97, 74, 49, 24]


class Module:
    def __init__(self, path):
        b = open(path, "rb").read()
        self.name = b[:20].split(b"\0")[0].decode("ascii", "replace")
        tag = b[1080:1084].decode("ascii", "replace")
        if tag == "M.K.":
            self.tracks = 4
        elif tag[1:] == "CHN":
            self.tracks = int(tag[0])
        elif tag[2:] == "CH":
            self.tracks = int(tag[:2])
        else:
            sys.exit(f"modplay: {path}: not a module this knows ({tag!r})")
        self.samples = [None]
        for i in range(31):
            h = b[20 + 30 * i:50 + 30 * i]
            words, fine, volume, start, loop = struct.unpack(">HBBHH", h[22:])
            # (loop: how long the loop is, 0 if it is played once; from: where it begins)
            self.samples.append(dict(name=h[:22].split(b"\0")[0].decode("ascii", "replace"),
                                     length=words * 2, volume=volume, loop=loop * 2 if loop > 1 else 0,
                                     start=start * 2))
        count = b[950]
        self.order = list(b[952:952 + count])
        patterns = max(b[952:1080]) + 1
        size = self.tracks * 64 * 4
        self.patterns = []
        p = 1084
        for _ in range(patterns):
            rows = []
            for r in range(64):
                row = []
                for t in range(self.tracks):
                    c = b[p:p + 4]
                    p += 4
                    row.append(((c[0] & 0xF0) | c[2] >> 4, (c[0] & 0x0F) << 8 | c[1], c[2] & 0x0F, c[3]))
                rows.append(row)
            self.patterns.append(rows)
        for s in self.samples[1:]:
            raw = b[p:p + s["length"]]
            p += s["length"]
            s["data"] = [v - 256 if v > 127 else v for v in raw]
        self.size = len(b)

    def rows(self):
        """Every row as it is played, once through: (position, row, cells),
        until the jump back or the stop."""
        for position, pattern in enumerate(self.order):
            for r, row in enumerate(self.patterns[pattern]):
                yield position, r, row
                if any(e in (0xB, 0xD) or (e == 0xF and v == 0) for _, _, e, v in row):
                    return

    def notes(self):
        """[(seconds, pitch, track, sample name)] of every note, by the
        samples' names (mid2mod's: a timbre and its band)."""
        speed, tempo = 6, 125
        t = 0.0
        out = []
        for _, _, row in self.rows():
            for _, _, e, v in row:
                if e == 0xF and v:
                    if v < 0x20:
                        speed = v
                    else:
                        tempo = v
            tick = 2.5 / tempo
            for track, (s, period, e, v) in enumerate(row):
                if period and s:
                    name = self.samples[s]["name"]
                    timbre, _, band = name.rpartition(" ")
                    base = waves.base_of(int(band)) if timbre else waves.TIMBRES[name]["base"]
                    pitch = base + round(12 * math.log2(428.0 / period))
                    delay = v & 15 if e == 0xE and v >> 4 == 0xD else 0
                    out.append((t + delay * tick, pitch, track, name))
            t += speed * tick
        return out, t

    def render(self, rate=22050, separation=1.0):
        """(left, right) lists of floats, one pass through the tune."""
        speed, tempo = 6, 125
        left, right = [], []
        tracks = [dict(sample=None, pos=0.0, period=0, volume=0, vib=0, on=False, pending=None, cut=-1,
                       effect=0, value=0) for _ in range(self.tracks)]
        carry = 0.0
        for _, _, row in self.rows():
            for _, _, e, v in row:
                if e == 0xF and v:
                    if v < 0x20:
                        speed = v
                    else:
                        tempo = v
            for tr, (s, period, e, v) in zip(tracks, row):
                tr["effect"], tr["value"] = e, v
                tr["pending"] = None
                tr["cut"] = -1
                delay = v & 15 if e == 0xE and v >> 4 == 0xD else 0
                if e == 0xE and v >> 4 == 0xC:
                    tr["cut"] = v & 15
                if period and s:
                    tr["pending"] = (delay, self.samples[s], period)
                elif e == 0xC:
                    tr["volume"] = min(64, v)
                if not (e == 0x4):
                    tr["vib"] = tr["vib"]       # (the place in the wave is kept; the pitch goes back)
            for tick in range(speed):
                samples = 2.5 / tempo * rate + carry
                n = int(samples)
                carry = samples - n
                l = [0.0] * n
                r = [0.0] * n
                for i, tr in enumerate(tracks):
                    if tr["pending"] and tr["pending"][0] == tick:
                        _, smp, period = tr["pending"]
                        tr["sample"], tr["period"], tr["pos"], tr["on"] = smp, period, 0.0, True
                        tr["volume"] = smp["volume"]
                        if tr["effect"] == 0xC:
                            tr["volume"] = min(64, tr["value"])
                        tr["pending"] = None
                    if tr["cut"] == tick:
                        tr["volume"] = 0
                    e, v = tr["effect"], tr["value"]
                    period = tr["period"]
                    if tick and e == 0xA:
                        tr["volume"] = max(0, min(64, tr["volume"] + (v >> 4) - (v & 15)))
                    if e == 0x4:
                        if tick:
                            tr["vib"] = (tr["vib"] + (v >> 4)) & 63
                        d = SINE[tr["vib"] & 31] * (v & 15) >> 7
                        period += -d if tr["vib"] & 32 else d
                    if not tr["on"] or not tr["volume"] or not period:
                        if tr["on"] and period:
                            tr["pos"] += CLOCK / (2 * period) / rate * n    # (it goes on, unheard)
                        continue
                    smp = tr["sample"]
                    data, length, step = smp["data"], smp["length"], CLOCK / (2 * period) / rate
                    gain = tr["volume"] / 64.0
                    pos = tr["pos"]
                    if smp["loop"] and not smp["start"]:
                        mask = length - 1
                        out = [data[int(pos + k * step) & mask] * gain for k in range(n)]
                    elif smp["loop"]:   # a head, then the loop
                        first, mask = smp["start"], smp["loop"] - 1
                        out = [data[int(p) if p < first else first + (int(p - first) & mask)] * gain
                               for p in (pos + k * step for k in range(n))]
                    else:
                        out = [data[int(pos + k * step)] * gain if pos + k * step < length else 0.0
                               for k in range(n)]
                        if pos + n * step >= length:
                            tr["on"] = False
                    tr["pos"] = pos + n * step
                    side = l if i % 4 in (0, 3) else r
                    other = r if side is l else l
                    for k in range(n):
                        side[k] += out[k]
                    if separation < 1.0:
                        part = (1.0 - separation) / 2
                        for k in range(n):
                            other[k] += out[k] * part
                            side[k] -= out[k] * part
                left += l
                right += r
        return left, right


def write_wav(path, left, right, rate):
    peak = max(max(abs(v) for v in left), max(abs(v) for v in right), 1.0)
    scale = 30000.0 / peak
    frames = bytearray()
    for a, b in zip(left, right):
        frames += struct.pack("<hh", int(a * scale), int(b * scale))
    with wave.open(path, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))


def against(module, path):
    """The module's notes beside the MIDI file's. For each pitch the two
    must have the same notes in the same order (a drum's by the name of
    the note alone: one outside the module's three octaves is played an
    octave or two away). The times need not be the file's own: mid2mod
    puts a note on its beat and the tempo is a whole number, so the
    module's time is fitted to the file's by a straight line, and what is
    left over is how far each note has been moved. Returns (pitches that
    do not match, how many notes, the most a note is off in seconds, how
    much faster the module is than the file)."""
    import mid2mod
    song = midi.read(path)
    have, _ = module.notes()
    theirs, mine = {}, {}
    # (a made drum is known by its sample's name; a module of sampled
    # patches has none)
    made = any(name in waves.TIMBRES for _, _, _, name in have)
    for n in song.notes:
        if n.end - n.start < 3:
            continue
        timbre = mid2mod.timbre_at(song, n.channel, n.start, mid2mod.SONGS.get(
            os.path.splitext(os.path.basename(path))[0].upper(), {}).get("programs"))
        drum = made and waves.TIMBRES[timbre]["kind"] == "drum"
        theirs.setdefault(("drum", n.pitch % 12) if drum else n.pitch, []).append(song.seconds(n.start))
    for t, pitch, _, name in have:
        drum = name in waves.TIMBRES and waves.TIMBRES[name]["kind"] == "drum"
        mine.setdefault(("drum", pitch % 12) if drum else pitch, []).append(t)
    wrong = []
    pairs = []
    for key in sorted(set(theirs) | set(mine), key=str):
        a, b = sorted(theirs.get(key, [])), sorted(mine.get(key, []))
        if len(a) != len(b):
            wrong.append((key, len(a), len(b)))
        pairs += list(zip(a, b))
    n = len(pairs)
    mx = sum(a for a, _ in pairs) / n
    my = sum(b for _, b in pairs) / n
    slope = sum((a - mx) * (b - my) for a, b in pairs) / sum((a - mx) ** 2 for a, _ in pairs)
    worst = max(abs((b - my) - slope * (a - mx)) for a, b in pairs)
    return wrong, n, worst, 1.0 / slope - 1.0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("module")
    ap.add_argument("--wav", help="play it into this file")
    ap.add_argument("--rate", type=int, default=22050)
    ap.add_argument("--separation", type=float, default=1.0,
                    help="how far apart the two sides are: 1 as the IIGS has them, 0 one sound")
    ap.add_argument("--against", metavar="MIDI", help="check its notes against this file's")
    args = ap.parse_args()
    m = Module(args.module)
    notes, seconds = m.notes()
    used = [s for s in m.samples[1:] if s["length"]]
    print(f"{args.module}: \"{m.name}\", {m.tracks} tracks, {len(m.order)} positions, {len(m.patterns)} patterns, "
          f"{len(notes)} notes, {seconds:.1f} s, {m.size} bytes")
    print("   samples: " + ", ".join(
        f"{s['name']} (" + (f"{s['start']}+{s['loop']}" if s['start'] else f"{s['length']}{'' if s['loop'] else ', once'}")
        + ")" for s in used))
    status = 0
    if args.against:
        wrong, count, worst, faster = against(m, args.against)
        good = not wrong and worst <= 0.030
        print(f"   against {os.path.basename(args.against)}: {count} notes, pitch for pitch in the same order; "
              f"none moved more than {worst * 1000:.0f} ms; the module is {faster * 100:+.2f}% the faster"
              + (": PASS" if good else ": FAIL"))
        for key, a, b in wrong[:8]:
            print(f"      {key}: {a} in the file, {b} in the module")
        status = 0 if good else 1
    if args.wav:
        left, right = m.render(args.rate, args.separation)
        write_wav(args.wav, left, right, args.rate)
        print(f"   {args.wav}: {len(left) / args.rate:.1f} s")
    return status


if __name__ == "__main__":
    sys.exit(main())
