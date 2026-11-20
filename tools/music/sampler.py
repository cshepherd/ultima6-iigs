#!/usr/bin/env python3
"""Instruments taken from a SoundFont of the Roland MT-32, cut down to
what the IIGS's sound chip can hold (mid2mod.py --sf2).

The SoundFont has every MT-32 patch as recordings of single notes, half
an octave apart, seconds long, at 32,000 samples a second in 16 bits: two
megabytes a patch. A tune's instruments together get about fifty thousand
bytes of 8 bits. So of a recording this keeps:

- its *beginning*, where a sound is most itself (the pluck, the breath,
  the brass's blare), as it is: the "head";
- then a *loop*: a short stretch of the note as it has settled, a whole
  number of its cycles and a power of two in bytes, which the chip plays
  round and round for as long as the note is held;
- and how loud the recording is as it goes on (a piano dies away, a bell
  rings), which becomes the tracker's volume commands after the head.

Everything is resampled so that one cycle of the note is a power of two
of samples (8 to 256, by its octave, as waves.py has its own tables): the
loop is then seamless at a power of two, the note is in tune with the
module's periods, and it plays at 11 to 22 thousand samples a second.
The loop begins at a zero crossing and its end is faded into what came
before it began, so going round does not click. A sound with no loop in
the SoundFont (a plucked string, a drum) is kept as it is, to be played
once, shortened if it must be.

    sampler.py FILE.sf2 PRESET KEY [OUT.wav]   one instrument, described (and heard)
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sf2  # noqa: E402
import waves  # noqa: E402

FRAME = 160                             # samples of the SoundFont to a measure of loudness: 5 ms
FRAME_MS = 5.0


class Sampled:
    """data: signed bytes. loop: where the loop begins in it (None: it is
    played once). base: the MIDI note it sounds at period 428. key: the
    note the recording is of. loop_ms: where in the recording the loop
    was taken. levels: how loud the note should be every 5 ms of the
    recording from there on, as a part of its full volume: 1 throughout
    for a note that holds, falling for one that dies away, rising to 1
    if the loop was taken before the note had swelled. head_level: the
    same for the head (which has its own rise and fall in it). release_ms:
    how fast it may die when the note ends. loud: its peak beside full
    scale, to set it against the tune's other instruments."""

    def __init__(self):
        self.name = ""
        self.data = b""
        self.loop = None
        self.base = 60
        self.key = 60
        self.levels = [1.0]
        self.head_level = 1.0
        self.loop_ms = 0.0
        self.release_ms = 80.0
        self.loud = 1.0
        self.cycle = 32

    def level(self, ms):
        """...`ms` after the loop was taken."""
        i = int(ms / FRAME_MS)
        return self.levels[min(max(i, 0), len(self.levels) - 1)]

    def describe(self):
        kind = "played once" if self.loop is None else f"head {self.loop}, loop {len(self.data) - self.loop}"
        return (f"{self.name}: {len(self.data)} bytes ({kind}), a recording of note {self.key}, "
                f"{self.cycle} samples to the cycle, loop taken {self.loop_ms:.0f} ms in")


def _pair(zones, key):
    """The zone (or the two sides of it) that plays `key`."""
    hit = [z for z in zones if z.lo <= key <= z.hi]
    if not hit:
        hit = sorted(zones, key=lambda z: abs((z.lo + z.hi) / 2 - key))[:1]
        hit = [z for z in zones if (z.lo, z.hi) == (hit[0].lo, hit[0].hi)]
    return hit[:2]


def _mono(font, pair, most):
    """The recording as one list of floats (both sides together), from its
    first sound on, `most` samples at the longest."""
    count = min(most + 4000, min(z.end - z.start for z in pair))
    sides = [font.read(z.start, count) for z in pair]
    if len(sides) == 2:
        x = [(a + b) * 0.5 for a, b in zip(sides[0], sides[1])]
    else:
        x = [float(v) for v in sides[0]]
    peak = max(abs(v) for v in x) or 1.0
    first = next((i for i, v in enumerate(x) if abs(v) > peak * 0.01), 0)
    first = max(0, first - 8)
    return x[first:first + most], first, peak


def _levels(x):
    out = []
    for i in range(0, len(x) - FRAME + 1, FRAME):
        s = 0.0
        for v in x[i:i + FRAME]:
            s += v * v
        out.append(math.sqrt(s / FRAME))
    return out or [0.0]


def _timecents(v, default):
    return 2.0 ** (v / 1200.0) if v is not None else default


def _lag(x, at, about, width):
    """The spacing near `about` samples at which x repeats itself best
    from `at` on (within 2 percent), and how well (1: exactly)."""
    best = (-1.0, about)
    lo, hi = int(about * 0.98), int(math.ceil(about * 1.02))
    a = x[at:at + width]
    ea = sum(v * v for v in a) or 1.0
    for lag in range(lo, hi + 1):
        b = x[at + lag:at + lag + width]
        if len(b) < width:
            break
        r = sum(p * q for p, q in zip(a, b)) / math.sqrt(ea * (sum(v * v for v in b) or 1.0))
        if r > best[0]:
            best = (r, lag)
    return best


def _resample(x, step, count):
    """`count` samples of x taken every `step` of its own (a sinc with a
    Hann window: nothing above half the new rate comes through)."""
    cut = min(1.0, 1.0 / step) * 0.92
    reach = int(math.ceil(10 / cut))
    out = []
    n = len(x)
    for i in range(count):
        p = i * step
        centre = int(p)
        s = 0.0
        for k in range(centre - reach + 1, centre + reach + 1):
            if 0 <= k < n:
                d = p - k
                t = d * cut
                if abs(t) < 1e-9:
                    w = 1.0
                else:
                    w = math.sin(math.pi * t) / (math.pi * t)
                w *= 0.5 + 0.5 * math.cos(math.pi * d / reach)
                s += x[k] * w
        out.append(s * cut)
    return out


def _bytes(y, peak):
    scale = 124.0 / peak
    return bytes(int(round(max(-127, min(127, v * scale)))) & 0xFF for v in y)


def make(font, preset, key, head_bytes=3000, loop_bytes=2048, once_bytes=8192, bank=0, name=None):
    """The instrument for notes about `key` of a preset: at most
    head_bytes of its beginning and a loop of loop_bytes (a power of two),
    or once_bytes of a sound that does not loop."""
    zones = font.zones(preset, bank)
    if not zones:
        sys.exit(f"sampler: the SoundFont has no preset {bank}:{preset}")
    pair = _pair(zones, key)
    zone = pair[0]
    rate = zone.rate
    cycle = waves.band_of(key)          # samples to the cycle, for this octave
    pitch = zone.root + zone.cents / 100.0
    period = rate / (440.0 * 2 ** ((pitch - 69) / 12))     # of the recording, in its samples
    step = period / cycle               # the recording's samples to one of ours
    s = Sampled()
    s.name = name or zone.name.split(" 0")[0].replace(" ", "")
    s.key = zone.root
    s.cycle = cycle
    s.base = waves.base_of(cycle)
    gens = zone.gens
    s.release_ms = max(30.0, min(350.0, 1000.0 * _timecents(gens.get("release"), 0.08)))
    looped = zone.loop_end > zone.loop_start and zone.loop_end - zone.loop_start < 0.9 * (zone.end - zone.start)
    if len(pair) == 2 and not (pair[1].loop_end > pair[1].loop_start
                               and pair[1].loop_end - pair[1].loop_start < 0.9 * (pair[1].end - pair[1].start)):
        looped = False

    if not looped:
        x, _, peak = _mono(font, pair, int(once_bytes * step) + 64)
        count = min(once_bytes, int(len(x) / step))
        count -= count & 1
        # (a few bytes short of a power of two: all of that, with silence)
        whole = 256
        while whole < count:
            whole *= 2
        y = _resample(x, step, count)
        fade = min(count // 4, 400)     # (to nothing at its end)
        for i in range(fade):
            y[count - 1 - i] *= i / fade
        if whole - count <= whole // 8:
            y += [0.0] * (whole - count)
        s.data = _bytes(y, max(abs(v) for v in y) or 1.0)
        s.loud = peak / 32768.0
        s.levels = [1.0]
        return s

    # How loud the recording is as it goes on: its own loudness, and what
    # the SoundFont's volume envelope does to it (a piano's recording is
    # short and ends in a loop; the envelope is what lets it die away).
    span = min(zone.end - zone.start, rate * 8)
    x, skipped, peak = _mono(font, pair, span)
    own = _levels(x)
    top = max(own) or 1.0
    loop_from = max(0, zone.loop_start - zone.start - skipped)
    loop_to = max(loop_from + FRAME, zone.loop_end - zone.start - skipped)
    in_loop = own[loop_from // FRAME:max(loop_from // FRAME + 1, loop_to // FRAME)] or own[-1:]
    settled = sum(in_loop) / len(in_loop)
    hold = _timecents(gens.get("hold"), 0.0)
    decay = _timecents(gens.get("decay"), 0.0)          # seconds for 96 dB
    floor = gens.get("sustain", 0) / 10.0               # dB down
    levels = []
    for i in range(int(12000 / FRAME_MS)):
        t = i * FRAME_MS / 1000.0
        at = i * FRAME
        v = own[i] if at < loop_from and i < len(own) else settled
        down = 0.0
        if t > hold and decay > 0.005 and floor > 0:
            down = min(floor, (t - hold) / decay * 96.0)
        elif t > hold and floor > 0:
            down = floor
        levels.append(v / top * 10 ** (-down / 20.0))
    # (smoothed over 60 ms: two voices of a patch beating against each
    # other are not its loudness)
    smooth = []
    for i in range(len(levels)):
        part = levels[max(0, i - 6):i + 7]
        smooth.append(sum(part) / len(part))
    levels = smooth

    # The head: as much of the beginning as there is room for; the loop
    # begins where it ends.
    # (a little under what was asked: where the loop begins is moved to a
    # zero crossing, and the converter adds eight bytes of its own)
    head = max(head_bytes - cycle - 8, cycle * 2, 64)
    cycles = max(1, loop_bytes // cycle)
    loop = cycles * cycle
    # (never past what was recorded before its own loop ends)
    most = int((len(x) - 64) / step) - loop - 64
    head = max(cycle * 2, min(head, most))
    # the true length of the loop in the recording: where it repeats best
    at = int(head * step)
    r, lag = _lag(x, at, cycles * period, min(len(x) - at - int(cycles * period * 1.03) - 1, int(period * 8) + 64))
    if r > 0.85:
        step = lag / loop
    count = head + loop + cycle
    y = _resample(x, step, count)
    # begin the loop where the wave goes up through nothing
    best = None
    for i in range(max(cycle, head - cycle), min(head + cycle, len(y) - loop - 1)):
        if y[i - 1] < 0 <= y[i]:
            if best is None or abs(i - head) < abs(best - head):
                best = i
    if best is not None:
        head = best
    if head & 1:                        # (a module counts in words)
        y = y[1:]
        head -= 1
    body = y[:head + loop]
    fade = min(loop // 4, 256, head)
    for k in range(fade):
        i = head + loop - fade + k
        w = (k + 1) / (fade + 1)
        body[i] = body[i] * (1 - w) + body[i - loop] * w
    body[head] = 0.0
    s.data = _bytes(body, max(abs(v) for v in body) or 1.0)
    s.loop = head
    s.loop_ms = head * step / rate * 1000.0
    s.loud = peak / 32768.0
    # (the tracker's part: the recording's loudness from where the loop
    # was taken, beside what it was there)
    first = min(len(levels) - 1, int(s.loop_ms / FRAME_MS))
    there = levels[first] or 1e-6
    later = levels[min(len(levels) - 1, first + int(1500 / FRAME_MS))]
    out = []
    if later < 0.5 * there:
        # it dies away: never louder again than it has been
        low = 1.0
        for v in levels[first:]:
            low = min(low, v / there)
            out.append(low)
    else:
        # it holds: up to its settled loudness, if it is not there yet, and then there
        full = max(settled / top, there)
        high = there / full
        s.head_level = high
        for v in levels[first:first + int(1500 / FRAME_MS)]:
            high = max(high, min(1.0, v / full))
            if high >= 0.97:
                high = 1.0
            out.append(high)
        out.append(1.0)
    s.levels = out
    return s


def main():
    if len(sys.argv) < 4:
        sys.exit(__doc__)
    font = sf2.SoundFont(sys.argv[1])
    s = make(font, int(sys.argv[2]), int(sys.argv[3]))
    print(s.describe())
    print(f"   the head at {s.head_level:.2f} of full; after it, each 100 ms:",
          " ".join(f"{s.level(t):.2f}" for t in range(0, 2001, 100)))
    if len(sys.argv) > 4:
        import struct
        import wave
        rate = int(440.0 * 2 ** ((s.key - 69) / 12) * s.cycle)       # as the note it was recorded at
        data = [v - 256 if v > 127 else v for v in s.data]
        out = data[:s.loop] if s.loop is not None else data
        if s.loop is not None:
            loop = data[s.loop:]
            for k in range(int(rate * 1.5 / len(loop)) + 1):
                gain = s.level(k * len(loop) / rate * 1000.0) / s.head_level
                out += [v * gain for v in loop]
        w = wave.open(sys.argv[4], "wb")
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", max(-32000, min(32000, int(v * 150)))) for v in out))
        w.close()


if __name__ == "__main__":
    main()
