#!/usr/bin/env python3
"""A MIDI file as an Amiga module (.MOD), made to go on to NinjaTracker's
NTP format and the Apple IIGS's sound chip.

    mid2mod.py FILE.MID OUT.mod [--sf2 FILE.sf2] [--name NAME] [--row TICKS] [--speed N] [--once]
                               [--tracks N] [--program CHANNEL=TIMBRE] [--reserve BYTES]
    mid2mod.py --grid FILE.MID      what beat the file's notes keep

What it does with a file:

- *The beat.* These files were played into a sequencer, not written: the
  notes are a few ticks early or late, and the beat they keep is not the
  one the file claims. So the row of the module is found from the notes
  (the spacing T at which the starts of the notes line up best), and a
  note that is within three ticks of a row is put on it. A row is `speed`
  of the tracker's ticks; a note between rows is delayed by ticks (effect
  ED). The tempo (effect F) makes a row last what T ticks of the file do.
- *Voices.* A tracker's track plays one note at a time, so a channel that
  has n notes at once gets n tracks. A note goes to the track of its
  channel that has been silent longest.
- *Instruments.* With --sf2, a SoundFont of the Roland MT-32, they are
  the patches the game itself plays the tune with (the SONGS table),
  each cut down to a short beginning and a loop for every half octave
  or more it is played in (sampler.py); all of a tune's together must
  fit the sound chip's 64 KB less what is kept free at its top for
  sound effects and speech. Without, they are made, not sampled (waves.py),
  for each octave a note falls in, by the file's General MIDI programs.
  Either way an instrument's rise and fall is the tracker's: volume
  slides and settings (effects A and C), a cut where a held note ends
  (EC), and a little vibrato on a long note of a made wind (4).
- *The end.* The last row jumps back to the first (effect B), so the tune
  goes round; --once stops it there instead (F00).

The module keeps to what NinjaTracker's converter (ntpconverter.php) puts
in the sound chip's own memory, nothing streamed: loops of a power of two
in length, by themselves (one oscillator a track) or after a head (two),
and sounds played once. Periods are within ProTracker's three octaves or
a little outside; more than nine tracks are marked "nnCH" as FastTracker
does.
"""
import argparse
import cmath
import collections
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import midi  # noqa: E402
import waves  # noqa: E402

# What the converter's table has for six octaves; index 24 is 428.
PERIODS = [
    1712, 1616, 1524, 1440, 1356, 1280, 1208, 1140, 1076, 1016, 960, 906,
    856, 808, 762, 720, 678, 640, 604, 570, 538, 508, 480, 453,
    428, 404, 381, 360, 339, 320, 302, 285, 269, 254, 240, 226,
    214, 202, 190, 180, 170, 160, 151, 143, 135, 127, 120, 113,
    107, 101, 95, 90, 85, 80, 75, 71, 67, 63, 60, 56,
    53, 50, 47, 45, 42, 40, 37, 35, 33, 31, 30, 28,
]
LOW, HIGH = 12, 47                      # ProTracker's own: 856 to 113
SNAP = 3.0                              # ticks of the file a note may be off its row and still be on it

# The tunes of Ultima VI as u6midi has them: the name for the IIGS, and
# the row their notes keep, in ticks of the file (found with --grid; it is
# refined a little for each file) with the speed that suits it. `programs`
# puts another instrument on a channel (1 to 16) than the file's own.
#
# `mt32`: what the game itself has on each channel, as u6midi/README.TXT
# lists it: the Roland MT-32's patch number (0 to 127, in the MT-32's own
# order, which is the order of the presets of a SoundFont of it). With
# --sf2 these are the instruments, cut from the SoundFont (sampler.py);
# without, the file's General MIDI programs are, made by waves.py.
SONGS = {
    "U6-THEME": dict(name="THEME", row=28.82, speed=6,      # 125 beats a minute, as a tracker counts
                     mt32={2: 26, 3: 51, 4: 25, 5: 28}),    # Syn Brass 3, Pizzicato, Syn Brass 2, Syn Bass 1
    "U6-BOOT":  dict(name="BOOTUP", row=30.0, speed=6,
                     mt32={2: 38, 3: 39}),                  # Warm Bell, Funny Vox
    "U6-INTRO": dict(name="INTRO", row=30.0, speed=6,
                     mt32={2: 62, 3: 61, 4: 56, 5: 118, 6: 118}),   # Elec Gtr 2 and 1, Contrabass, Taiko Rim twice
    "U6-CREAT": dict(name="CREATE", row=30.0, speed=6,
                     mt32={2: 7, 3: 2, 4: 34}),             # Honkytonk, Acou Piano 3, Chorale
    "U6-FORES": dict(name="FOREST", row=30.0, speed=6,
                     mt32={2: 60, 3: 61}),                  # Guitar 2, Elec Gtr 1
    "U6-HORNP": dict(name="HORNPIPE", row=25.69, speed=6,
                     mt32={2: 88, 3: 61, 4: 60}),           # Trumpet 1, Elec Gtr 1, Guitar 2
    "U6-MELEE": dict(name="MELEE", row=30.0, speed=6,
                     mt32={2: 50, 3: 27, 4: 19, 5: 17}),    # Str Sect 3, Syn Brass 4, Clavi 1, Harpsi 2
    "U6-STONE": dict(name="STONES", row=30.0, speed=6,
                     mt32={2: 7, 3: 33}),                   # Honkytonk, Harmo Pan
    "U6-DUNG":  dict(name="DUNGEON", row=20.0, speed=4,
                     mt32={2: 38, 3: 114, 4: 56}),          # Warm Bell, Deep Snare, Contrabass
    "U6-BRIT":  dict(name="BRITANNIA", row=20.0, speed=4,
                     mt32={2: 13}),                         # Pipe Organ 2
    "U6-GARG":  dict(name="GARGOYLE", row=20.0, speed=4,
                     mt32={2: 39, 3: 6, 9: 6}),             # Funny Vox, Elec Piano 4 (which the file has on 9)
    "U6-END":   dict(name="ENDGAME", row=20.0, speed=4,
                     mt32={2: 39, 3: 13, 4: 51, 5: 95}),    # Funny Vox, Pipe Organ 2, Pizzicato, Brass Sect 1
}


# ---- the beat ----

def strength(starts, t):
    """How well the starts line up every t ticks (1: all of them), and
    where in a period they fall."""
    z = sum(cmath.exp(2j * math.pi * s / t) for s in starts) / len(starts)
    return abs(z), (cmath.phase(z) / (2 * math.pi) * t) % t


def refine(starts, about):
    """The spacing near `about` at which the starts line up best, and its phase."""
    best = (0.0, about, 0.0)
    t = about * 0.985
    while t <= about * 1.015:
        r, phase = strength(starts, t)
        if r > best[0]:
            best = (r, t, phase)
        t += about * 0.0002
    return best


def show_grid(path):
    song = midi.read(path)
    starts = [n.start for n in song.notes]
    found = []
    t = 4.0
    while t < 64:
        found.append((strength(starts, t)[0], t))
        t += 0.01
    peaks = [f for i, f in enumerate(found[1:-1], 1) if f[0] > found[i - 1][0] and f[0] >= found[i + 1][0]
             and f[0] > 0.5]
    print(f"{path}: {len(starts)} notes, {song.ticks} ticks a beat at {60e6 / song.tempo:.1f} beats a minute")
    for r, t in sorted(peaks, key=lambda f: -f[1])[:10]:
        ms = song.seconds(t) * 1000
        print(f"  every {t:6.2f} ticks ({ms:6.1f} ms): {r:.2f}"
              + (f"   speed 6 at {15000 / ms:.1f} beats a minute, speed 4 at {10000 / ms:.1f}" if r > 0.7 else ""))


# ---- instruments ----
#
# An instrument, for the conversion: sample(pitch) is the sample a note
# of that pitch plays, as (name, bytes, where its loop begins or None,
# the MIDI note it sounds at period 428); env() is how loud the note is
# to be, tick by tick; `rings`: its samples are played once, to their end
# whatever the note's length; `folds`: a note outside ProTracker's three
# octaves is played an octave or two away (drums).

class Synth:
    """A timbre of waves.py."""

    def __init__(self, timbre):
        self.name = timbre
        self.t = waves.TIMBRES[timbre]
        self.rings = self.folds = self.t["kind"] == "drum"
        self.vibrato = self.t["vibrato"]
        self.gain = self.t["gain"]

    def sample(self, pitch):
        band = 0 if self.rings else waves.band_of(pitch)
        data, base, looped = waves.sample(self.name, band)
        return (f"{self.name} {band}" if band else self.name, data, 0 if looped else None, base)

    def env(self, level, tick_ms, pitch):
        return Env(self.t, level, tick_ms)

    def lasts(self, pitch):
        """Seconds a note of it sounds if nothing stops it (one that rings)."""
        data, base, _ = waves.sample(self.name, 0)
        return len(data) / (waves.C_RATE * 2 ** ((pitch - base) / 12.0))


class Patch:
    """A patch of the MT-32, cut from a SoundFont: a sample for every
    stretch of the keyboard it is played on (sampler.py)."""

    def __init__(self, number, name):
        self.number = number
        self.name = name
        self.samples = {}               # the note a sample is for: sampler.Sampled
        self.keys = {}                  # and the notes it plays: (lowest, highest)
        self.rings = False
        self.folds = False
        self.vibrato = None
        self.gain = 1.0

    def nearest(self, pitch):
        for key, (low, high) in self.keys.items():
            if low <= pitch <= high:
                return self.samples[key]
        return self.samples[min(self.samples, key=lambda k: abs(k - pitch))]

    def sample(self, pitch):
        s = self.nearest(pitch)
        # (its name says which recording it is, and after a space how many
        # samples a cycle of it has: modplay.py reads the pitch from that)
        return (f"{self.name[:13]}.{s.key} {s.cycle}", s.data, s.loop, s.base)

    def env(self, level, tick_ms, pitch):
        return PatchEnv(self.nearest(pitch), level, tick_ms, pitch)

    def lasts(self, pitch):
        s = self.nearest(pitch)
        return len(s.data) / (waves.C_RATE * 2 ** ((pitch - s.base) / 12.0))


def cover(pitches, reach):
    """Notes to make samples for, so that every pitch is within `reach`
    semitones of one."""
    out = []
    for p in sorted(pitches):
        if not out or p > out[-1] + reach:
            out.append(min(p + reach, max(pitches)))
    return out


def fits(lengths, room=256):
    """Whether instruments of these lengths go into the first `room` pages
    (of 256 bytes) of the sound chip's memory the way NinjaTracker's
    converter puts them there: the largest first, each at the first free
    multiple of the power of two, in pages, that holds it."""
    used = [False] * room
    for n in sorted(lengths, reverse=True):
        pages = (n + 255) // 256
        align = 1
        while align < pages:
            align *= 2
        if align > 128:
            return False
        for at in range(0, room, align):
            if at + pages <= room and not any(used[at:at + pages]):
                for k in range(at, at + pages):
                    used[k] = True
                break
        else:
            return False
    return True


POWERS = (256, 512, 1024, 2048, 4096, 8192, 16384, 32768)


def chip_lengths(patches):
    """What the converter will make of the patches' samples: a head and a
    loop apart, and eight bytes more on anything not a power of two."""
    out = []
    for patch in patches:
        for s in patch.samples.values():
            parts = [len(s.data)] if s.loop is None else [s.loop, len(s.data) - s.loop]
            out += [n if n in POWERS else n + 8 for n in parts]
    return out


# How a tune's patches are cut, from the most there could be to the
# least that will do: (how far a note may be from the one its sample is
# of, in semitones; bytes of a sample's beginning; of its loop; of a
# sound played once). The first that fits is taken. At 3 semitones the
# samples are the SoundFont's own recordings, one for every half octave.
# The sizes are powers of two: the sound chip's memory is given out in
# those, and anything else leaves holes.
CUTS = (
    (3, 8192, 4096, 8192), (3, 4096, 4096, 8192), (3, 4096, 2048, 8192), (5, 4096, 2048, 8192),
    (7, 4096, 2048, 8192), (5, 2048, 2048, 4096), (7, 2048, 2048, 4096), (9, 2048, 2048, 4096),
    (9, 2048, 1024, 4096), (12, 2048, 1024, 4096), (12, 1024, 1024, 4096), (12, 1024, 512, 2048),
)


def make_patches(font, song, notes, mt32, reserve, say=None):
    """{channel: Patch} for the channels of `mt32` that have notes, their
    samples cut (CUTS) so that all of them go into the sound chip's memory
    below its last `reserve` bytes, as the converter fills it. (What is
    above is never touched by the player: it is the game's, for sound
    effects and speech.)"""
    import sampler
    room = (65536 - reserve) // 256
    names = {preset: name for bank, preset, name in font.presets() if bank == 0}
    pitches = collections.defaultdict(set)
    for n in notes:
        if n.channel + 1 in mt32:
            pitches[mt32[n.channel + 1]].add(n.pitch)
    for reach, head, loop, once in CUTS:
        patches = {}
        for preset, played in sorted(pitches.items()):
            patch = Patch(preset, names.get(preset, f"patch{preset}").replace(" ", ""))
            if reach == 3:              # the recordings as they are
                for z in font.zones(preset):
                    if any(z.lo <= p <= z.hi for p in played):
                        patch.keys[z.root] = (z.lo, z.hi)
            else:
                for key in cover(played, reach):
                    patch.keys[key] = (key - reach, key + reach)
            for key in patch.keys:
                patch.samples[key] = sampler.make(font, preset, key, head, loop, once, name=patch.name)
            patch.rings = all(s.loop is None for s in patch.samples.values())
            patches[preset] = patch
        lengths = chip_lengths(patches.values())
        if fits(lengths, room) and sum(len(p.samples) for p in patches.values()) <= 31:
            break
    else:
        sys.exit(f"mid2mod: the patches do not fit below the {reserve} bytes kept free, however they are cut")
    # how loud each is beside the loudest, as the SoundFont has them
    # (not less than a third: the recordings' levels are not the game's)
    most = max(s.loud for p in patches.values() for s in p.samples.values())
    for patch in patches.values():
        mean = sum(s.loud for s in patch.samples.values()) / len(patch.samples)
        patch.gain = max(0.35, min(1.0, mean / most))
    if say is not None:
        say.append(f"MT-32 patches from the SoundFont, {sum(lengths)} bytes of the sound chip's memory "
                   f"(a sample for every {2 * reach} semitones, {head} bytes of beginning and a loop of {loop}): "
                   + ", ".join(f"{p.name} x{len(p.samples)} at {p.gain:.2f}" for p in patches.values()))
    return {channel: patches[preset] for channel, preset in mt32.items() if preset in patches}


_synths = {}


def instrument_at(song, channel, tick, override, patches):
    if patches and channel + 1 in patches:
        return patches[channel + 1]
    if override and channel + 1 in override:
        timbre = override[channel + 1]
    else:
        program = 0
        for at, value in song.programs.get(channel, ()):
            if at <= tick or program == 0:
                program = value
        bank = 0
        for at, value in song.controllers[channel][0]:
            if at <= tick or bank == 0:
                bank = value
        timbre = waves.VARIATIONS.get((program, bank), waves.PROGRAMS[program])
    if timbre not in _synths:
        _synths[timbre] = Synth(timbre)
    return _synths[timbre]


def timbre_at(song, channel, tick, override):
    """(for modplay.py's check: the name of the made instrument a channel has)"""
    return instrument_at(song, channel, tick, override, None).name


def level_of(song, channel, velocity, gain):
    """A note's full volume, 0 to 64."""
    volume = 127
    for _, value in song.controllers[channel][7]:
        volume = value
    v = 64.0 * (velocity / 100.0) ** 1.5 * (volume / 127.0) ** 1.5 * gain
    return max(4, min(64, int(round(v))))


# ---- envelopes ----

class Env:
    """A made instrument's loudness through a note, in the tracker's ticks."""

    def __init__(self, t, full, tick_ms):
        self.t, self.full, self.ms = t, full, tick_ms
        self.drum = t["kind"] == "drum"
        self.start = max(1, int(round(full * t["start"]))) if t["attack"] else full
        self.release = 0 if self.drum else int(math.ceil(t["release"] / tick_ms))

    def held(self, ticks):
        """Volume `ticks` after the note began, while it is held."""
        t = self.t
        ms = ticks * self.ms
        if t["attack"] and ms < t["attack"]:
            return self.start + (self.full - self.start) * ms / t["attack"]
        if t["half"]:
            part = t["sustain"] + (1.0 - t["sustain"]) * 0.5 ** ((ms - t["attack"]) / t["half"])
            return self.full * part
        return float(self.full)

    def at(self, ticks, length):
        """Volume `ticks` after the note began, for a note `length` long."""
        if self.drum or ticks <= length:
            return self.held(ticks)
        if not self.release:
            return 0.0
        return max(0.0, self.held(length) * (1.0 - (ticks - length) / self.release))


class PatchEnv(Env):
    """A sampled instrument's: its head plays as it was recorded (sooner
    over at a higher note); after it the loop is held at what the
    recording did from there on."""

    def __init__(self, sampled, full, tick_ms, pitch):
        self.s, self.full, self.ms = sampled, full, tick_ms
        self.drum = sampled.loop is None
        self.start = max(1, int(round(full * sampled.head_level)))
        self.release = 0 if self.drum else int(math.ceil(sampled.release_ms / tick_ms))
        self.head_ms = sampled.loop_ms / 2 ** ((pitch - sampled.key) / 12.0)

    def held(self, ticks):
        ms = ticks * self.ms
        if self.drum or ms <= self.head_ms:
            return float(self.start)
        return self.full * self.s.level(ms - self.head_ms)


def commands(speed, now, wanted, free):
    """The commands a row might carry, as (effect, parameter, a small
    price for having one at all): none; a volume near what is wanted; a
    slide either way; a cut at a tick."""
    yield (0, 0, 0.0)
    if not free:
        return
    for v in {int(wanted), min(64, int(wanted) + 1), 0}:
        yield (0xC, v, 0.5)
    for x in range(1, 16):
        yield (0xA, x << 4, 0.5)
        yield (0xA, x, 0.5)
    for x in range(1, speed):
        yield (0xE, 0xC0 | x, 0.5)


def step(command, tick, volume, first):
    """The volume after tick `tick` of a row with this command (`first`:
    the tick the command's row, or its note, begins at)."""
    effect, parameter = command[0], command[1]
    if effect == 0xC:
        return parameter if first else volume
    if effect == 0xA:
        if tick == 0:
            return volume
        return max(0, min(64, volume + (parameter >> 4) - (parameter & 15)))
    if effect == 0xE:
        return 0 if tick >= (parameter & 15) else volume
    return volume


# ---- the conversion ----

class Voice:
    def __init__(self, channel):
        self.channel = channel
        self.notes = []                 # (start, end, pitch, instrument, level) in tracker ticks
        self.held_to = -1               # the last note's end
        self.silent_at = -1             # and its tail's
        self.last_row = -1


def convert(path, out, name=None, row=None, speed=None, once=False, most_tracks=31, programs=None,
            report=False, font=None, reserve=16384):
    song = midi.read(path)
    stem = os.path.splitext(os.path.basename(path))[0].upper()
    known = SONGS.get(stem, {})
    name = name or known.get("name", stem)[:20]
    about = row or known.get("row")
    speed = speed or known.get("speed", 6)
    programs = programs or known.get("programs")
    if not song.notes:
        sys.exit(f"mid2mod: {path} has no notes")
    starts = [n.start for n in song.notes]
    if not about:
        sys.exit(f"mid2mod: {path}: give --row (see --grid)")
    fit, t_row, phase = refine(starts, about)
    tick = t_row / speed                # one of the tracker's, in the file's
    tick_ms = song.seconds(tick) * 1000.0
    bpm = int(round(2500.0 / tick_ms))
    if not 32 <= bpm <= 255:
        sys.exit(f"mid2mod: {path}: a row of {t_row:.2f} ticks at speed {speed} wants tempo {bpm}")

    # The file's ticks to the tracker's: on a row if it is near one.
    origin = phase + math.floor((min(starts) - phase + SNAP) / t_row) * t_row

    def place(t, early=True):
        rel = t - origin
        r = round(rel / t_row)
        if abs(rel - r * t_row) <= SNAP:
            return r * speed
        return int(round(rel / tick)) if early else int(math.ceil(rel / tick - 0.25))

    # A note struck again within a few ticks of its own start is one
    # stroke, and a note of a tick or two is a slip of the sequencer.
    notes = [n for n in song.notes if n.end - n.start >= 3]
    dropped = len(song.notes) - len(notes)
    # Where the tune ends: the recording was stopped some time after the
    # music was, and a note that had stuck is only let go there (twenty
    # seconds on, in one file). The end is the end of the last notes
    # proper, and a note held more than four beats past the last start
    # is cut to it.
    last_start = max(n.start for n in notes)
    proper = [n.end for n in notes if n.end <= last_start + 4 * song.ticks]
    finish = max(proper) if proper else max(n.end for n in notes)
    overlong = 0
    for n in notes:
        if n.end > finish:
            n.end = finish
            overlong += 1

    said = []
    patches = None
    if font is not None and known.get("mt32"):
        patches = make_patches(font, song, notes, known["mt32"], reserve, said)

    voices = []
    by_channel = collections.defaultdict(list)
    stolen = 0
    worst = 0.0
    for n in notes:
        start = max(0, place(n.start))
        end = max(start + 1, place(n.end, early=False))
        worst = max(worst, abs(song.seconds(n.start - origin - start * tick)) * 1000.0)
        timbre = instrument_at(song, n.channel, n.start, programs, patches)
        level = level_of(song, n.channel, n.velocity, timbre.gain)
        r = start // speed
        mine = by_channel[n.channel]
        free = [v for v in mine if v.held_to <= start and v.last_row < r]
        if free:
            # the one whose last note has died away, longest ago; else the one that has had longest to
            voice = min(free, key=lambda v: (v.silent_at > start, v.silent_at))
        elif len(voices) < most_tracks:
            voice = Voice(n.channel)
            mine.append(voice)
            voices.append(voice)
        else:
            able = [v for v in mine if v.last_row < r] or [v for v in voices if v.last_row < r]
            if not able:
                stolen += 1
                continue
            voice = min(able, key=lambda v: v.held_to)
            stolen += 1
            if voice.notes and voice.notes[-1][1] > start:      # (its note is cut short)
                last = voice.notes[-1]
                voice.notes[-1] = (last[0], start) + last[2:]
        env = timbre.env(level, tick_ms, n.pitch)
        voice.notes.append((start, end, n.pitch, timbre, level))
        voice.held_to = end
        voice.silent_at = end + env.release
        if timbre.rings:                # (it sounds until it is over)
            voice.silent_at = max(end, start + int(timbre.lasts(n.pitch) * 1000.0 / tick_ms))
        voice.last_row = r

    # Tracks: a channel's voices side by side, and the two sides of the
    # stereo evenly loaded (the player puts tracks 1, 4, 5, 8... on one
    # side and 2, 3, 6, 7... on the other).
    order = sorted(voices, key=lambda v: (v.channel, voices.index(v)))
    sides = [[], []]
    for v in order:
        side = 0 if len(sides[0]) <= len(sides[1]) else 1
        sides[side].append(v)
    tracks = []
    for i in range(len(order)):
        side = 0 if i % 4 in (0, 3) else 1
        pick = sides[side] or sides[1 - side]
        tracks.append(pick.pop(0))
    count = len(tracks)

    # Samples: one for each sample of an instrument in use. Its own volume
    # is the one most of its notes begin at; another note's is set beside
    # the note.
    begin = collections.defaultdict(collections.Counter)
    for voice in tracks:
        for start, end, pitch, timbre, level in voice.notes:
            begin[timbre.sample(pitch)[0]][timbre.env(level, tick_ms, pitch).start] += 1
    numbers = {}
    samples = []                        # (name, bytes, volume, where it loops from or None)

    def sample_for(timbre, pitch):
        label, data, loop, base = timbre.sample(pitch)
        if label not in numbers:
            volume = begin[label].most_common(1)[0][0]
            numbers[label] = (len(samples) + 1, base, volume)
            samples.append((label, data, volume, loop))
        return numbers[label]

    # Cells: grid[track][row] = [sample, period, effect, parameter].
    # (as long as its last note and what follows it, and a whole number of
    # beats, four rows at speed 6: it goes round)
    last_tick = max(v.silent_at for v in tracks)
    rows = (last_tick + speed - 1) // speed
    beat = max(1, 24 // speed)
    rows = max(beat, (rows + beat - 1) // beat * beat)
    grid = [dict() for _ in tracks]
    late = 0

    def cell(t, r):
        return grid[t].setdefault(r, [0, 0, 0, 0])

    # (row 0 carries the speed and the tempo, the last row the way out:
    # their effect columns are spoken for first, on tracks that can spare them)
    taken = {}

    def reserve(r, effect, parameter):
        for t in reversed(range(count)):
            if (t, r) in taken:
                continue
            delayed = any(s // speed == r and s % speed for s, *_ in tracks[t].notes)
            if not delayed:
                taken[(t, r)] = (effect, parameter)
                return
        sys.exit("mid2mod: no room for the tempo: every track's first row is in use")

    reserve(0, 0xF, speed)
    reserve(0, 0xF, bpm)
    reserve(rows - 1, 0xF if once else 0xB, 0)
    if once:
        # (speed 0 on the last row would stop before it sounds: a row more)
        del taken[[k for k in taken if k[1] == rows - 1][0]]
        rows += 1
        reserve(rows - 1, 0xF, 0)

    for t, voice in enumerate(tracks):
        for i, (start, end, pitch, timbre, level) in enumerate(voice.notes):
            env = timbre.env(level, tick_ms, pitch)
            number, base, now = sample_for(timbre, pitch)
            index = 24 + pitch - base
            while timbre.folds and index > HIGH:
                index -= 12
            while timbre.folds and index < LOW:
                index += 12
            if not 0 <= index < len(PERIODS):
                sys.exit(f"mid2mod: note {pitch} of {timbre.name} is out of a module's reach")
            r, sub = divmod(start, speed)
            c = cell(t, r)
            c[0], c[1] = number, PERIODS[index]
            following = voice.notes[i + 1][0] if i + 1 < len(voice.notes) else None
            length = end - start
            if sub:
                c[2], c[3] = 0xE, 0xD0 | sub
                late += 1
            # The volume from here on, row by row, until the note has died
            # away or the next one's row: for each row the one command
            # (none, a volume, a slide, a cut) that keeps the track nearest
            # its instrument's curve, tick for tick.
            # (`now`: what the tracker has, the sample's own volume to begin with)
            q = r
            vib = timbre.vibrato
            while not env.drum:
                if q > r and following is not None and following // speed <= q:
                    break
                if q >= rows:
                    break
                base = q * speed
                want = [env.at(base + k - start, length) for k in range(speed)]
                if q > r and now == 0 and not any(want):
                    break
                begins = sub if q == r else 0       # (before that tick it is the note before, or nothing)
                best = None
                free = (q > r or not sub) and (t, q) not in taken
                for command in commands(speed, now, want[begins], free):
                    volume, cost = now, command[2]
                    for k in range(begins, speed):
                        volume = step(command, k, volume, k == begins)
                        cost += (volume - want[k]) ** 2
                    if best is None or cost < best[0]:
                        best = (cost, command, volume)
                _, command, now = best
                if command[0]:
                    c = cell(t, q)
                    c[2], c[3] = command[0], command[1]
                elif free and vib and (base - start) * tick_ms >= vib[0] and base + speed - start <= length:
                    c = cell(t, q)
                    c[2], c[3] = 0x4, vib[1] << 4 | vib[2]
                q += 1

    for (t, r), (effect, parameter) in taken.items():
        c = cell(t, r)
        c[2], c[3] = effect, parameter

    if len(samples) > 31:
        sys.exit(f"mid2mod: {path} wants {len(samples)} samples; a module has 31")

    # What was written, played back in the head: each track's volume tick
    # by tick as the commands leave it, beside what its instrument's curve
    # asks for. `off` is the most they differ (of 64), `stuck` the longest
    # a track goes on sounding when it should be silent, in ticks.
    off = stuck = run = 0
    volumes = {number: volume for number, _, volume in numbers.values()}
    for t, voice in enumerate(tracks):
        have = 0
        k = -1                          # the note that is sounding
        run = 0
        for r in range(rows):
            s_, period, effect, parameter = grid[t].get(r, (0, 0, 0, 0))
            for sub in range(speed):
                g = r * speed + sub
                if period and sub == (parameter & 15 if effect == 0xE and parameter >> 4 == 0xD else 0):
                    have = volumes[s_]
                    k += 1
                if effect == 0xC and sub == 0:
                    have = min(64, parameter)
                if effect == 0xE and parameter >> 4 == 0xC and sub == (parameter & 15):
                    have = 0
                if effect == 0xA and sub:
                    have = max(0, min(64, have + (parameter >> 4) - (parameter & 15)))
                if k < 0:
                    continue
                start, end, pitch, timbre, level = voice.notes[k]
                env = timbre.env(level, tick_ms, pitch)
                if env.drum:
                    continue
                want = env.at(g - start, end - start)
                off = max(off, abs(have - want))
                run = run + 1 if want <= 0.0 and have > 4 else 0
                stuck = max(stuck, run)

    # ---- the file ----
    patterns = []
    order_list = []
    seen = {}
    for p in range((rows + 63) // 64):
        body = bytearray()
        for r in range(p * 64, p * 64 + 64):
            for t in range(count):
                s, period, effect, parameter = grid[t].get(r, (0, 0, 0, 0))
                body += bytes([(s & 0xF0) | (period >> 8 & 0x0F), period & 0xFF,
                               (s & 0x0F) << 4 | (effect & 0x0F), parameter & 0xFF])
        body = bytes(body)
        if body not in seen:
            seen[body] = len(patterns)
            patterns.append(body)
        order_list.append(seen[body])
    if len(order_list) > 128:
        sys.exit(f"mid2mod: {path} is {len(order_list)} patterns long; a module has 128")
    head = bytearray(name.encode("ascii", "replace")[:20].ljust(20, b"\0"))
    for i in range(31):
        if i < len(samples):
            label, data, volume, loop = samples[i]
            words = len(data) // 2
            head += label.encode("ascii")[:22].ljust(22, b"\0")
            if loop is None:            # played once
                head += struct.pack(">HBBHH", words, 0, volume, 0, 1)
            else:                       # a head (or none) and the loop after it
                head += struct.pack(">HBBHH", words, 0, volume, loop // 2, words - loop // 2)
        else:
            head += bytes(22) + struct.pack(">HBBHH", 0, 0, 0, 0, 1)
    head += bytes([len(order_list), 127]) + bytes(order_list).ljust(128, b"\0")
    head += b"M.K." if count == 4 else (f"{count}CHN" if count < 10 else f"{count:02d}CH").encode("ascii")
    with open(out, "wb") as f:
        f.write(bytes(head))
        for body in patterns:
            f.write(body)
        for _, data, _, _ in samples:
            f.write(data)

    info = dict(name=name, tracks=count, rows=rows, patterns=len(patterns), positions=len(order_list),
                samples=len(samples), sample_bytes=sum(len(s[1]) for s in samples), notes=len(notes),
                dropped=dropped, stolen=stolen, late=late, bpm=bpm, speed=speed, row=t_row, fit=fit,
                worst_ms=worst, seconds=rows * speed * tick_ms / 1000.0, off=off, stuck=stuck,
                timbres=sorted({k.rsplit(" ", 1)[0].split(".")[0] for k in numbers}), size=os.path.getsize(out))
    if report:
        print(f"{os.path.basename(path)} -> {out}: \"{name}\", {count} tracks, {rows} rows "
              f"({info['seconds']:.1f} s) in {len(patterns)} patterns, speed {speed} at {bpm}")
        print(f"   a row is {t_row:.2f} of the file's ticks (the notes keep it to {fit:.2f}); "
              f"{late} of {len(notes)} notes between rows, none more than {worst:.0f} ms from where it was"
              + (f"; {dropped} slips left out" if dropped else "")
              + (f"; {overlong} stuck past the end, cut to it" if overlong else "")
              + (f"; {stolen} notes had no track free" if stolen else ""))
        for line in said:
            print("   " + line)
        print(f"   {len(samples)} samples, {info['sample_bytes']} bytes: " + ", ".join(info["timbres"])
              + f"; a track's loudness is never more than {off:.0f} of 64 from its instrument's curve"
              + (f", and sounds no more than {stuck} ticks past its time" if stuck else ""))
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("midi")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--grid", action="store_true", help="print the beats the file's notes keep, and stop")
    ap.add_argument("--name", help="the module's title (20 letters)")
    ap.add_argument("--row", type=float, help="ticks of the file to a row (it is refined by 1.5%% either way)")
    ap.add_argument("--speed", type=int, help="the tracker's ticks to a row (6)")
    ap.add_argument("--once", action="store_true", help="stop at the end; else it goes round")
    ap.add_argument("--tracks", type=int, default=31, help="no more tracks than this (31)")
    ap.add_argument("--program", action="append", default=[], metavar="CHANNEL=TIMBRE",
                    help="another instrument on a channel (waves.py has their names)")
    ap.add_argument("--sf2", metavar="FILE",
                    help="a SoundFont of the MT-32: the tune's own patches (the SONGS table's) are cut "
                         "from it, in place of the made instruments")
    ap.add_argument("--reserve", type=int, default=16384,
                    help="with --sf2: bytes at the top of the sound chip's 65,536 that the samples leave "
                         "alone, for sound effects and speech (16384: $C000 up)")
    args = ap.parse_args()
    if args.grid:
        return show_grid(args.midi)
    if not args.out:
        ap.error("the module to write is missing")
    programs = {}
    for item in args.program:
        channel, timbre = item.split("=")
        if timbre not in waves.TIMBRES:
            ap.error(f"no instrument {timbre}: " + ", ".join(sorted(waves.TIMBRES)))
        programs[int(channel)] = timbre
    font = None
    if args.sf2:
        import sf2
        font = sf2.SoundFont(args.sf2)
    convert(args.midi, args.out, args.name, args.row, args.speed, args.once, args.tracks, programs or None,
            report=True, font=font, reserve=args.reserve)


if __name__ == "__main__":
    main()
