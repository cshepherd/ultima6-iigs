#!/usr/bin/env python3
"""The instruments of the converted music (mid2mod.py): made here, not
sampled, so that nothing in a module is anybody else's recording.

Each is built for the Apple IIGS's sound chip as the NinjaTracker player
drives it. A wave that is nothing but a loop, of a length that is a power
of two (256 to 32,768), plays on one oscillator; anything else takes two.
So a sustained instrument is a table of whole cycles of a tone, added up
from its harmonics, and its loudness over the note is the tracker's
business (mid2mod's volume commands), not the sample's.

One table cannot serve every octave: played high it would step through
its samples faster than the chip puts them out, played low it would be a
staircase. So a timbre is a set of tables, one for each octave ("band"),
with 8 to 256 samples to the cycle, and a note uses the one that brings
it out at 11 to 22 thousand samples a second. Every note then lies within
one octave of periods, the ordinary ProTracker range, and has all the
harmonics that fit below half its rate. The brightness of a timbre is set
by frequency, not by harmonic number, so it is the same in every band.

Drums are short recordings of themselves, played once.
"""
import math
import random

RATE0 = 16000.0             # the rate a band's notes play at, give or take half an octave
C_RATE = 7093789.2 / (2 * 428)      # samples a second at period 428 (a PAL Amiga's C-2)
BANDS = (8, 16, 32, 64, 128, 256)   # samples to the cycle


def band_of(pitch):
    """The band (samples to the cycle) for a MIDI note."""
    f = 440.0 * 2 ** ((pitch - 69) / 12)
    s = 2 ** round(math.log2(RATE0 / f))
    return max(BANDS[0], min(BANDS[-1], s))


def base_of(samples_per_cycle):
    """The MIDI note a table sounds at period 428. (32 samples to the
    cycle: 259 Hz, which is taken for middle C; everything is then 18
    cents flat of concert pitch together.)"""
    return 60 + round(12 * math.log2(32 / samples_per_cycle))


# ---- spectra: the strength of harmonic n, which lies at f Hz ----

def _low(f, cut, order=2):
    return 1.0 / (1.0 + (f / cut) ** order)


def _peak(f, at, width):
    return math.exp(-((f - at) / width) ** 2)


def _resonance(f, at, width):
    return 1.0 / (1.0 + ((f - at) / width) ** 2)


def s_brass(n, f):          # trumpet, horn: a full set of harmonics, strongest about 1.2 kHz
    return (1.0 / n) * (1 + 1.6 * _peak(f, 1200, 700)) * _low(f, 3200)


def s_synbrass(n, f):       # a sawtooth through a filter, half open
    return (1.0 / n) * _low(f, 4200)


def s_strings(n, f):
    return (1.0 / n) * (1 + 0.5 * _peak(f, 2500, 900)) * _low(f, 3800)


def s_organ(n, f):          # principal pipes: octaves and fifths
    stops = {1: 1.0, 2: 0.85, 3: 0.55, 4: 0.6, 6: 0.3, 8: 0.35, 12: 0.12, 16: 0.12}
    return stops.get(n, 0.0) * _low(f, 6000)


def s_clarinet(n, f):       # odd harmonics
    return ((1.0 if n & 1 else 0.06) / n) * (1 + 0.6 * _peak(f, 1500, 500)) * _low(f, 2800)


def s_oboe(n, f):           # nasal: little fundamental, two bumps above it
    return (0.25 / n + _peak(f, 1100, 450) + 0.45 * _peak(f, 2900, 600)) * _low(f, 4500) / math.sqrt(n)


def s_flute(n, f):
    return {1: 1.0, 2: 0.32, 3: 0.11, 4: 0.05, 5: 0.02}.get(n, 0.0)


def s_ocarina(n, f):
    return {1: 1.0, 2: 0.08, 3: 0.12, 5: 0.02}.get(n, 0.0)


def s_choir(n, f):          # "aah": a voice's three resonances
    source = 1.0 / n ** 1.4
    return source * (0.05 + _resonance(f, 700, 110) + 0.6 * _resonance(f, 1150, 130)
                     + 0.25 * _resonance(f, 2600, 200)) * 8


def s_vox(n, f):            # the MT-32's "Funny Vox": rounder, "ooh"
    source = 1.0 / n ** 1.3
    return source * (0.05 + _resonance(f, 420, 90) + 0.5 * _resonance(f, 850, 120)
                     + 0.12 * _resonance(f, 2400, 220)) * 8


def s_guitar(n, f):         # plucked a fifth of the way along the string
    return (1.0 / n) * abs(math.sin(n * math.pi / 5.3)) * _low(f, 2600)


def s_steel(n, f):          # steel strings: brighter
    return (1.0 / n ** 0.8) * abs(math.sin(n * math.pi / 7.1)) * _low(f, 4500)


def s_harpsi(n, f):
    return (1.0 / n ** 0.55) * abs(math.sin(n * math.pi / 9.3)) * _low(f, 5500)


def s_piano(n, f):
    return (1.0 / n ** 1.15) * (1 + 0.4 * _peak(f, 900, 500)) * _low(f, 3200)


def s_epiano(n, f):         # an electric piano: nearly a sine, with a chime in it
    return {1: 1.0, 2: 0.28, 3: 0.10, 4: 0.07, 7: 0.06, 10: 0.03}.get(n, 0.0)


def s_pizz(n, f):
    return (1.0 / n) * _low(f, 1800)


def s_bass(n, f):           # a string bass
    return (1.0 / n ** 1.2) * _low(f, 900)


def s_synbass(n, f):
    return (1.0 / n) * _low(f, 1500)


def s_pad(n, f):            # "Atmosphere": soft, hollow
    return (1.0 / n ** 1.3) * (1 + 0.8 * _peak(f, 1800, 700)) * _low(f, 3000)


BELL = ((1.0, 1.0), (2.0, 0.55), (2.41, 0.22), (3.0, 0.30), (4.52, 0.16), (5.33, 0.12), (6.77, 0.07))


# ---- tables ----

def _finish(samples, loud):
    """Signed bytes of a wave: as loud as `loud` (its root mean square,
    of 127) if its peaks let it be."""
    peak = max(abs(v) for v in samples) or 1.0
    rms = math.sqrt(sum(v * v for v in samples) / len(samples)) or 1.0
    scale = min(loud / rms, 124.0 / peak)
    return bytes(int(round(max(-127, min(127, v * scale)))) & 0xFF for v in samples)


def loop(spectrum, samples_per_cycle, ensemble=0, bell=None, loud=46, seed=7):
    """A table of whole cycles. ensemble: 0 one voice (256 bytes, or as
    many as a cycle takes); 2 or 3: voices a cycle of the table apart, in
    4,096 bytes, which beat against each other a few times a second like
    several players. bell: partials that are not harmonics, [(ratio,
    strength)], instead of a spectrum."""
    s = samples_per_cycle
    length = 4096 if (ensemble or bell) else max(256, s)
    cycles = length // s
    f0 = RATE0 / s
    rng = random.Random(seed * 1000 + s)
    parts = []                          # (cycles in the table, strength, phase)
    voices = [(0, 1.0)]
    if ensemble >= 2:
        voices.append((1, 0.85))
    if ensemble >= 3:
        voices.append((-1, 0.85))
    most = length * 0.47
    for apart, weight in voices:
        if bell:
            for ratio, a in bell:
                c = round(ratio * (cycles + apart))
                if 0 < c < most and ratio * f0 < 7000:
                    parts.append((c, a * weight, rng.random() * 2 * math.pi))
            continue
        count = max(1, s // 2 - 1)
        for n in range(1, count + 1):
            a = spectrum(n, n * f0)
            c = n * (cycles + apart)
            if a > 1e-4 and c < most:
                # (phases that keep the peaks low: Schroeder's; a second
                # voice's are its own)
                phase = -math.pi * n * (n - 1) / count if apart == 0 else rng.random() * 2 * math.pi
                parts.append((c, a * weight, phase))
    out = [0.0] * length
    step = 2 * math.pi / length
    for c, a, phase in parts:
        w = c * step
        for i in range(length):
            out[i] += a * math.sin(w * i + phase)
    return _finish(out, loud)


def drum(length, tone, tone_to, glide_ms, ring_ms, partials=((1.0, 1.0),), noise=0.0, noise_ms=40.0,
         noise_cut=3000.0, loud=40, seed=3):
    """A drum, to be played once: `length` bytes at C_RATE. A tone that
    falls from `tone` to `tone_to` Hz in glide_ms and dies away in ring_ms
    (with partials, [(ratio, strength)]), and a burst of noise."""
    rng = random.Random(seed)
    out = []
    phases = [0.0] * len(partials)
    low = 0.0
    k = 1.0 - math.exp(-2 * math.pi * noise_cut / C_RATE)
    for i in range(length):
        t = i / C_RATE * 1000.0         # ms
        f = tone_to + (tone - tone_to) * math.exp(-t / glide_ms)
        v = 0.0
        for j, (ratio, a) in enumerate(partials):
            phases[j] += 2 * math.pi * f * ratio / C_RATE
            v += a * math.sin(phases[j]) * math.exp(-t / (ring_ms / (1 + 0.6 * j)))
        low += k * (rng.uniform(-1, 1) - low)
        v += noise * low * 3 * math.exp(-t / noise_ms)
        fade = min(1.0, (length - i) / 64.0)    # (to nothing at its end: no click)
        out.append(v * fade * min(1.0, i / 4.0 + 0.25))
    return _finish(out, loud)


# ---- the instruments ----
#
# kind "loop": spectrum (or bell), ensemble. An envelope in milliseconds,
# which mid2mod turns into volume commands: `attack` to full; `half`, the
# time in which it falls by half while held (0: it does not), toward
# `sustain` (a part of full); `release` to nothing after the note ends.
# `start`: the part of full it begins at. vibrato: (after ms, speed, depth)
# for a held note, the tracker's effect 4.
# kind "drum": a function making (bytes, the MIDI note it is at period
# 428); played at any pitch like the rest.

def _loop(spectrum=None, ensemble=0, bell=None, attack=0, start=1.0, half=0, sustain=1.0, release=60,
          vibrato=None, gain=1.0, loud=46):
    return dict(kind="loop", spectrum=spectrum, ensemble=ensemble, bell=bell, attack=attack, start=start,
                half=half, sustain=sustain, release=release, vibrato=vibrato, gain=gain, loud=loud)


def _drum(make, base, gain=1.0):
    return dict(kind="drum", make=make, base=base, gain=gain, attack=0, start=1.0, half=0, sustain=1.0,
                release=0, vibrato=None)


TIMBRES = {
    "brass":    _loop(s_brass, attack=35, start=0.55, half=900, sustain=0.8, release=70),
    "horn":     _loop(s_brass, attack=60, start=0.45, release=90, gain=0.9),
    "synbrass": _loop(s_synbrass, ensemble=2, attack=30, start=0.6, half=1200, sustain=0.75, release=80),
    "strings":  _loop(s_strings, ensemble=3, attack=140, start=0.3, release=160),
    "organ":    _loop(s_organ, ensemble=2, attack=15, start=0.8, release=50),
    "clarinet": _loop(s_clarinet, attack=40, start=0.5, release=70, vibrato=(350, 5, 2)),
    "oboe":     _loop(s_oboe, attack=40, start=0.5, release=70, vibrato=(300, 5, 2)),
    "flute":    _loop(s_flute, attack=60, start=0.4, release=90, vibrato=(250, 5, 3), gain=1.1),
    "ocarina":  _loop(s_ocarina, attack=40, start=0.5, release=80, vibrato=(300, 5, 2), gain=1.1),
    "choir":    _loop(s_choir, ensemble=3, attack=160, start=0.25, release=220),
    "vox":      _loop(s_vox, ensemble=2, attack=90, start=0.35, release=160),
    "guitar":   _loop(s_guitar, half=420, sustain=0.0, release=90),
    "steel":    _loop(s_steel, ensemble=2, half=520, sustain=0.0, release=110),
    "harpsi":   _loop(s_harpsi, half=380, sustain=0.0, release=70),
    "piano":    _loop(s_piano, half=550, sustain=0.0, release=110),
    "honky":    _loop(s_piano, ensemble=2, half=520, sustain=0.0, release=110),
    "epiano":   _loop(s_epiano, half=600, sustain=0.15, release=120),
    "pizz":     _loop(s_pizz, half=130, sustain=0.0, release=60),
    "bass":     _loop(s_bass, half=700, sustain=0.35, release=70, gain=1.15),
    "synbass":  _loop(s_synbass, half=500, sustain=0.5, release=60, gain=1.1),
    "bell":     _loop(bell=BELL, half=650, sustain=0.0, release=350),
    "pad":      _loop(s_pad, ensemble=3, attack=60, start=0.5, half=1500, sustain=0.45, release=300),
    # a kettledrum at D2 (73 Hz): its partials are not quite harmonics
    "timpani":  _drum(lambda: drum(8192, 78.0, 73.4, 30.0, 520.0, ((1.0, 1.0), (1.5, 0.5), (1.99, 0.3), (2.44, 0.15)),
                                   noise=0.5, noise_ms=25.0, noise_cut=900.0), 38, gain=1.2),
    # a big drum struck on its rim: a thud, and the stick
    "taiko":    _drum(lambda: drum(4096, 150.0, 98.0, 18.0, 230.0, ((1.0, 1.0), (1.6, 0.35)),
                                   noise=0.9, noise_ms=18.0, noise_cut=2500.0), 43, gain=1.2),
    "bassdrum": _drum(lambda: drum(4096, 110.0, 49.0, 22.0, 300.0, ((1.0, 1.0),),
                                   noise=0.4, noise_ms=12.0, noise_cut=700.0), 31, gain=1.3),
    "snare":    _drum(lambda: drum(4096, 220.0, 175.0, 12.0, 120.0, ((1.0, 0.7), (1.59, 0.3)),
                                   noise=1.4, noise_ms=110.0, noise_cut=3800.0), 55, gain=1.1),
}

# General MIDI programs (0-127) to timbres; (program, bank) for the GS
# variations these files use.
PROGRAMS = {
    0: "piano", 1: "piano", 2: "piano", 3: "honky", 4: "piano", 5: "piano", 6: "harpsi", 7: "harpsi",
    8: "bell", 9: "bell", 10: "bell", 11: "bell", 12: "bell", 13: "bell", 14: "bell", 15: "harpsi",
    16: "organ", 17: "organ", 18: "organ", 19: "organ", 20: "organ", 21: "clarinet", 22: "clarinet", 23: "clarinet",
    24: "guitar", 25: "steel", 26: "guitar", 27: "steel", 28: "guitar", 29: "steel", 30: "steel", 31: "steel",
    32: "bass", 33: "bass", 34: "bass", 35: "bass", 36: "synbass", 37: "synbass", 38: "synbass", 39: "synbass",
    40: "strings", 41: "strings", 42: "strings", 43: "bass", 44: "strings", 45: "pizz", 46: "harpsi", 47: "timpani",
    48: "strings", 49: "strings", 50: "strings", 51: "strings", 52: "choir", 53: "vox", 54: "vox", 55: "strings",
    56: "brass", 57: "brass", 58: "horn", 59: "brass", 60: "horn", 61: "brass", 62: "synbrass", 63: "synbrass",
    64: "oboe", 65: "oboe", 66: "oboe", 67: "oboe", 68: "oboe", 69: "oboe", 70: "clarinet", 71: "clarinet",
    72: "flute", 73: "flute", 74: "flute", 75: "flute", 76: "flute", 77: "flute", 78: "ocarina", 79: "ocarina",
    80: "clarinet", 81: "synbrass", 82: "flute", 83: "flute", 84: "steel", 85: "vox", 86: "synbrass", 87: "synbass",
    88: "pad", 89: "pad", 90: "pad", 91: "choir", 92: "pad", 93: "pad", 94: "pad", 95: "pad",
    96: "pad", 97: "pad", 98: "bell", 99: "pad", 100: "bell", 101: "pad", 102: "bell", 103: "pad",
    104: "steel", 105: "steel", 106: "steel", 107: "harpsi", 108: "bell", 109: "oboe", 110: "strings", 111: "oboe",
    112: "bell", 113: "bell", 114: "bell", 115: "taiko", 116: "taiko", 117: "taiko", 118: "taiko", 119: "pad",
}
for _p in range(120, 128):
    PROGRAMS[_p] = "pad"
VARIATIONS = {
    (116, 8): "bassdrum",       # GS: Concert Bass Drum
    (25, 8): "steel",           # GS: 12-string guitar (it has its chorus already)
    (38, 127): "epiano",        # the MT-32's own list (bank 127): an electric piano, in the Gargoyles' tune
}

_made = {}


def sample(timbre, samples_per_cycle=0):
    """(signed bytes, the MIDI note at period 428, looped?) of a timbre's
    table for a band, or of a drum. Made once."""
    t = TIMBRES[timbre]
    key = (timbre, samples_per_cycle if t["kind"] == "loop" else 0)
    if key not in _made:
        if t["kind"] == "drum":
            _made[key] = (t["make"](), t["base"], False)
        else:
            _made[key] = (loop(t["spectrum"], samples_per_cycle, t["ensemble"], t["bell"], t["loud"],
                               seed=sum(map(ord, timbre))),
                          base_of(samples_per_cycle), True)
    return _made[key]


if __name__ == "__main__":
    for name in TIMBRES:
        if TIMBRES[name]["kind"] == "drum":
            data, base, _ = sample(name)
            print(f"{name:9s} drum   {len(data):5d} bytes, at note {base}")
        else:
            sizes = [len(sample(name, s)[0]) for s in BANDS]
            print(f"{name:9s} loops  {sizes} bytes for {list(BANDS)} samples to the cycle")
