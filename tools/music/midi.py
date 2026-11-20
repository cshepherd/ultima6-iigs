#!/usr/bin/env python3
"""A Standard MIDI File as the converter wants it: its notes, with when
each begins and ends in ticks, and what each channel was set to.

    midi.py FILE.MID ...        print what is in each file

No library: the files are small and plain (format 0 or 1, one tempo).
"""
import collections
import struct
import sys


class Note:
    """hung: the file never ends it (its end is then the file's)."""
    __slots__ = ("start", "end", "channel", "pitch", "velocity", "hung")

    def __init__(self, start, end, channel, pitch, velocity, hung=False):
        self.start, self.end, self.channel, self.pitch, self.velocity = start, end, channel, pitch, velocity
        self.hung = hung

    def __repr__(self):
        return f"Note({self.start}-{self.end} ch{self.channel + 1} {self.pitch} v{self.velocity})"


class Song:
    """ticks: ticks to a quarter note. tempo: microseconds to a quarter
    note (the first one set). notes: sorted by start. programs,
    controllers: {channel: [(tick, value)]} and {channel: {number: [(tick,
    value)]}}. names: {track: name}."""

    def __init__(self):
        self.ticks = 120
        self.tempo = 500000
        self.tempos = []
        self.notes = []
        self.programs = collections.defaultdict(list)
        self.controllers = collections.defaultdict(lambda: collections.defaultdict(list))
        self.names = {}
        self.last = 0

    def seconds(self, tick):
        return tick * self.tempo / self.ticks / 1e6


def _events(track):
    p = tick = running = 0

    def number():
        nonlocal p
        v = 0
        while True:
            c = track[p]
            p += 1
            v = v << 7 | c & 0x7F
            if not c & 0x80:
                return v

    while p < len(track):
        tick += number()
        status = track[p]
        if status & 0x80:
            p += 1
        else:
            status = running
        if status == 0xFF:
            kind = track[p]
            p += 1
            n = number()
            yield tick, "meta", kind, track[p:p + n]
            p += n
        elif status in (0xF0, 0xF7):
            n = number()
            yield tick, "sysex", status, track[p:p + n]
            p += n
        else:
            running = status
            if status & 0xF0 in (0xC0, 0xD0):
                yield tick, status & 0xF0, status & 15, track[p], 0
                p += 1
            else:
                yield tick, status & 0xF0, status & 15, track[p], track[p + 1]
                p += 2


def read(path):
    data = open(path, "rb").read()
    if data[:4] != b"MThd":
        sys.exit(f"midi: {path} is not a MIDI file")
    size, fmt, count, division = struct.unpack(">IHHH", data[4:14])
    if division & 0x8000:
        sys.exit(f"midi: {path} counts time in frames, not beats")
    song = Song()
    song.ticks = division
    p = 8 + size
    events = []
    for track in range(count):
        if data[p:p + 4] != b"MTrk":
            sys.exit(f"midi: {path}: track {track} is missing")
        n = struct.unpack(">I", data[p + 4:p + 8])[0]
        for e in _events(data[p + 8:p + 8 + n]):
            events.append(e + (track,))
        p += 8 + n
    events.sort(key=lambda e: e[0])           # (stable: a track's own order is kept)
    sounding = {}
    for e in events:
        tick, kind = e[0], e[1]
        song.last = max(song.last, tick)
        if kind == "meta":
            if e[2] == 0x51:
                song.tempos.append((tick, int.from_bytes(e[3], "big")))
            elif e[2] == 3:
                song.names[e[-1]] = e[3].decode("latin1").strip()
            continue
        if kind == "sysex":
            continue
        channel, a, b = e[2], e[3], e[4]
        if kind == 0x90 and b:
            if (channel, a) in sounding:      # struck again while it sounds: the first ends here
                start, velocity = sounding.pop((channel, a))
                song.notes.append(Note(start, tick, channel, a, velocity))
            sounding[(channel, a)] = (tick, b)
        elif kind == 0x80 or kind == 0x90:
            if (channel, a) in sounding:
                start, velocity = sounding.pop((channel, a))
                song.notes.append(Note(start, tick, channel, a, velocity))
        elif kind == 0xC0:
            song.programs[channel].append((tick, a))
        elif kind == 0xB0:
            song.controllers[channel][a].append((tick, b))
    for (channel, a), (start, velocity) in sounding.items():
        song.notes.append(Note(start, song.last, channel, a, velocity, hung=True))
    song.notes.sort(key=lambda n: (n.start, n.channel, n.pitch))
    if song.tempos:
        song.tempo = song.tempos[0][1]
        if len({t for _, t in song.tempos}) > 1:
            print(f"midi: {path} changes tempo; only its first is used", file=sys.stderr)
    return song


def main():
    for path in sys.argv[1:]:
        s = read(path)
        print(f"{path}: {len(s.notes)} notes, {s.ticks} ticks a beat, {60e6 / s.tempo:.1f} beats a minute, "
              f"{s.seconds(s.last):.1f} s")
        for c in sorted({n.channel for n in s.notes}):
            notes = [n for n in s.notes if n.channel == c]
            edges = sorted([(n.start, 1) for n in notes] + [(n.end, -1) for n in notes], key=lambda e: (e[0], e[1]))
            most = now = 0
            for _, d in edges:
                now += d
                most = max(most, now)
            print(f"  channel {c + 1:2d}: program {[v for _, v in s.programs[c]]}, {len(notes)} notes "
                  f"{min(n.pitch for n in notes)}-{max(n.pitch for n in notes)}, {most} at once, "
                  f"bank {[v for _, v in s.controllers[c][0]]}, volume {[v for _, v in s.controllers[c][7]]}")


if __name__ == "__main__":
    main()
