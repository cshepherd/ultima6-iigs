#!/usr/bin/env python3
"""A converted tune played on the IIGS by NinjaTracker's player, and what
comes out of the machine set beside what the module should sound like.

    ntp_test.py --build BUILD --song U6-HORNP [--seconds 30] [--player FILE] [--keep OUT.m4a]
                [--reserve BYTES]
    ntp_test.py --build BUILD --song U6-THEME --cost [--slow]

MAME boots GS/OS into tests/music/ntp_main.c, which loads the player
(BUILD/music/ntpplayer: ninjatrackerp.s assembled as it is, for $0F0000)
and BUILD/music/SONG.ntp and plays it, while MAME records the machine's
sound (--keep: the two channels a stereo card hears, as a sound file). The same module is played on this machine by tools/music/modplay.py.
Both recordings are cut into fifths of a second and each piece measured
for how much of each of the twelve notes of the scale is in it; with the
two lined up, the pieces must agree: the same notes at the same times,
about as loud beside each other. (Not the same sound: the chip's is its
own. Nor quite the same tempo: the player's clock is an oscillator of the
sound chip, which cannot be set to every rate, so the two are lined up
again every ten seconds and the difference is reported; more than one
percent fails.) It is the one check that has the whole chain in it: the module, the
converter's NTP file, the player's reading of it and its tables of
pitches.

--reserve: the last BYTES of the sound chip's 64 KB are the game's, for
sound effects and speech, and the music is to leave them alone. The test
program fills them with a pattern before the player is given the tune
and counts, when the tune has been played and stopped, the bytes that
are something else: any, and the test fails.

--cost: nothing is compared. The test program is run twice, with the tune
and without, and says how many times it got round its waiting loop in
the same number of seconds: the difference is the part of the machine's
time the player takes. --slow: at 2.8 MHz (everything else here is run
with a 16 MHz accelerator, as the game's tests are).
"""
import argparse
import array
import math
import operator
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "mame"))
sys.path.insert(0, os.path.join(ROOT, "tools", "music"))
import mamerun  # noqa: E402
import modplay  # noqa: E402
import run_game  # noqa: E402

PLAYING, STOPPED = 0x5501, 0x6511
PIECE = 0.2                             # seconds
STRETCH = 10                            # seconds: lined up afresh that often
LOW, HIGH = 36, 96                      # the notes listened for (C2 to B6)
RATE = 8000


def mono(path):
    """A sound file as floats at RATE (or near it), both sides together."""
    w = wave.open(path, "rb")
    n, channels, rate = w.getnframes(), w.getnchannels(), w.getframerate()
    data = array.array("h")
    data.frombytes(w.readframes(n))
    step = max(1, rate // RATE)
    out = []
    width = channels * step
    for i in range(0, len(data) - width + 1, width):
        out.append(sum(data[i:i + width]) / width)
    return out, rate / step


def keep(heard, path, start):
    """MAME's recording as a sound file one can listen to: it has nine
    channels (the speaker and the sound chip's eight, of which a stereo
    card hears the first two), from power-on. The two, from `start`
    seconds on; through ffmpeg if the name is not a .wav's."""
    w = wave.open(heard, "rb")
    channels, rate = w.getnchannels(), w.getframerate()
    w.setpos(min(w.getnframes(), int(start * rate)))
    data = array.array("h")
    data.frombytes(w.readframes(w.getnframes()))
    pair = array.array("h", bytes(4 * (len(data) // channels)))
    first = 1 if channels >= 3 else 0
    pair[0::2] = data[first::channels]
    pair[1::2] = data[first + 1::channels] if channels >= 2 else data[first::channels]
    plain = path if path.lower().endswith(".wav") else path + ".tmp.wav"
    out = wave.open(plain, "wb")
    out.setnchannels(2)
    out.setsampwidth(2)
    out.setframerate(rate)
    out.writeframes(pair.tobytes())
    out.close()
    if plain != path:
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-i", plain, "-af",
                        "loudnorm=I=-16:TP=-1.5", "-ar", "44100", "-b:a", "112k", path], check=True)
        os.remove(plain)


_tables = {}


def chroma(samples, rate, start=0.0):
    """For each piece of the sound from `start` on: how much of each of
    the twelve notes is in it (the piece against a sine and a cosine at
    every semitone)."""
    size = int(PIECE * rate)
    if (size, rate) not in _tables:
        made = []
        for p in range(LOW, HIGH):
            w = 2 * math.pi * 440.0 * 2 ** ((p - 69) / 12) / rate
            c = [math.cos(w * i) for i in range(size)]
            d = [math.sin(w * i) for i in range(size)]
            made.append((p % 12, c, d, sum(c), sum(d)))
        _tables[(size, rate)] = made
    out = []
    at = int(start * rate)
    while at + size <= len(samples):
        piece = samples[at:at + size]
        mean = sum(piece) / size
        vector = [0.0] * 12
        for note, c, d, sc, sd in _tables[(size, rate)]:
            a = sum(map(operator.mul, piece, c)) - mean * sc
            b = sum(map(operator.mul, piece, d)) - mean * sd
            vector[note] += a * a + b * b
        out.append(vector)
        at += size
    return out


def alike(a, b):
    """How alike two pieces are, 0 to 1, by what notes are in them."""
    dot = sum(x * y for x, y in zip(a, b))
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na and nb else 0.0


def agreement(theirs, rate, ours, our_rate, start, seconds):
    """How well a recording of the machine (`theirs`, in which the tune
    began `start` seconds in) agrees over `seconds` with the module as it
    should sound (`ours`): the mean and the worst of its stretches, how
    much faster the machine is (a part of 1), and how loud it was."""
    # MAME records from power-on: the tune began at `start`, give or
    # take. The player's clock is the sound chip's and not quite the
    # module's (half a percent fast at 120 beats a minute), so the two
    # are lined up afresh for every ten seconds: the lag at which their
    # notes agree best, a second either way to begin with and then near
    # where the last stretch was.
    expected = chroma(ours, our_rate)
    # (a piece in which the module is all but silent, between plucked
    # notes or at the tune's end, has no notes to agree on: left out)
    usual = sorted(sum(v) for v in expected)[len(expected) // 2]
    sounding = [sum(v) > usual * 0.001 for v in expected]
    span = int(STRETCH / PIECE)
    lag = 0.0
    tries = [k * 0.05 for k in range(-20, 21)]
    scores, lags = [], []
    for first in range(0, min(len(expected), int((seconds - 2) / PIECE)), span):
        at = first * PIECE
        best = (-1.0, lag)
        for d in tries:
            begin = start + at + lag + d
            if begin < 0:
                continue
            got = chroma(theirs[int(begin * rate):int((begin + STRETCH) * rate) + 1], rate)
            n = min(len(got), span, len(expected) - first, int((seconds - at) / PIECE))
            pieces = [k for k in range(n) if sounding[first + k]]
            if len(pieces) < span // 3:
                continue
            score = sum(alike(got[k], expected[first + k]) for k in pieces) / len(pieces)
            if score > best[0]:
                best = (score, lag + d)
        if best[0] < 0:
            continue
        lag = best[1]
        tries = [k * 0.04 for k in range(-4, 5)]
        scores.append(best[0])
        lags.append((at, lag))
    mean = sum(scores) / len(scores) if scores else 0.0
    worst = min(scores) if scores else 0.0
    drift = 0.0
    if len(lags) > 2:
        mx = sum(a for a, _ in lags) / len(lags)
        my = sum(b for _, b in lags) / len(lags)
        drift = sum((a - mx) * (b - my) for a, b in lags) / sum((a - mx) ** 2 for a, _ in lags)
    first, last = int(start * rate), int((start + seconds) * rate)
    loud = math.sqrt(sum(v * v for v in theirs[first:last]) / max(1, len(theirs[first:last])))
    return mean, worst, drift, loud


def module_sound(mod, work):
    """A module as it should sound, as mono() gives a recording."""
    want = os.path.join(work, "want.wav")
    left, right = modplay.Module(mod).render(22050)
    modplay.write_wav(want, left, right, 22050)
    return mono(want)


def play(args, music, ntp, syms, rel, silent, work=None):
    """The test program run on the tune: MAME's result, what it dumped,
    and (if `work` is a folder to record in) the recording's path."""
    own = work or tempfile.mkdtemp(prefix="u6ntp")
    try:
        vol = os.path.join(own, "ultima6.po")
        shutil.copyfile(os.path.join(args.build, "ultima6.po"), vol)
        for name, src in (("NTPPLAYER#060000", args.player), ("SONG.NTP#060000", ntp)):
            shutil.copyfile(src, os.path.join(own, name))
            # (the game's volume has the player already, if it has music: this one in its place)
            subprocess.run(["cadius", "DELETEFILE", vol, "/ULTIMA6/DATA/" + name.split("#")[0], "--quiet"],
                           capture_output=True)
            run_game.cadius("ADDFILE", vol, "/ULTIMA6/DATA/", os.path.join(own, name))
        page = (65536 - args.reserve) // 256 if args.reserve and "ntp_marked" in syms else 0
        open(os.path.join(own, "NTPTEST#060000"), "wb").write(struct.pack("<HHH", args.seconds, page, silent))
        run_game.cadius("ADDFILE", vol, "/ULTIMA6/DATA/", os.path.join(own, "NTPTEST#060000"))
        heard = os.path.join(own, "heard.wav") if work else None
        r = mamerun.run(os.path.join(music, "sys-ntp.po"), [(rel("ntp_state"), STOPPED)],
                        [("error", rel("ntp_error"), 2), ("log", rel("dbg_log_buf"), run_game.LOG_SIZE),
                         ("len", rel("dbg_log_len"), 2)]
                        + ([("marked", rel("ntp_marked"), 2)] if page else [])
                        + ([("spins", rel("ntp_spins"), 4)] if "ntp_spins" in syms else []),
                        args.seconds + 120, 30, find=(syms["gs_sig"] & 0xFFFF, run_game.SIG), card="cffa2",
                        image2=vol, zip=not args.slow, ramsize=args.ram, wav=heard,
                        triggers={"playing": (rel("ntp_state"), PLAYING)})
        d = {k: bytes.fromhex(v["hex"]) for k, v in r.get("dumps", {}).items()}
        return r, d, heard
    finally:
        if not work:
            shutil.rmtree(own, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", default=os.path.join(ROOT, "build"))
    ap.add_argument("--song", default="U6-HORNP")
    ap.add_argument("--seconds", type=int, default=30)
    ap.add_argument("--player", help="the player's binary (BUILD/music/ntpplayer)")
    ap.add_argument("--keep", metavar="WAV", help="keep the machine's recording here")
    ap.add_argument("--ram", default="8M")
    ap.add_argument("--cost", action="store_true", help="what part of the machine's time the player takes")
    ap.add_argument("--slow", action="store_true", help="at 2.8 MHz")
    ap.add_argument("--reserve", type=int, default=0,
                    help="bytes at the top of the sound chip's memory that must be as they were afterwards")
    args = ap.parse_args()
    music = os.path.join(args.build, "music")
    args.player = args.player or os.path.join(music, "ntpplayer")
    ntp = os.path.join(music, args.song + ".ntp")
    mod = os.path.join(music, args.song + ".mod")
    syms = run_game.read_map(os.path.join(music, "ntptest.map"))
    rel = lambda name: mamerun.REL + (syms[name] & 0xFFFF)      # noqa: E731
    if not os.path.exists(args.player):
        sys.exit(f"ntp_test: no player at {args.player} (--player)")
    if args.cost:
        spins = []
        for silent in (1, 0):
            r, d, _ = play(args, music, ntp, syms, rel, silent)
            if r.get("status") != "hit" or "spins" not in d:
                print(f"NTP {args.song}: the test program did not run through: FAIL")
                return 1
            spins.append(struct.unpack("<L", d["spins"])[0])
        share = 1.0 - spins[1] / max(1, spins[0])
        print(f"NTP {args.song}, {'2.8 MHz' if args.slow else '16 MHz'}: in {args.seconds} s the machine got round "
              f"its loop {spins[0]} times in silence and {spins[1]} with the tune playing: the player takes "
              f"{share * 100:.1f}% of its time")
        return 0
    work = tempfile.mkdtemp(prefix="u6ntp")
    try:
        r, d, heard = play(args, music, ntp, syms, rel, 0, work)
        if "log" in d:
            for line in d["log"][:struct.unpack("<H", d["len"])[0]].decode("latin1").splitlines():
                print("   ", line)
        error = struct.unpack("<H", d["error"])[0] if "error" in d else 0xFFFF
        if r.get("status") != "hit" or error:
            dead = [line.strip() for line in r.get("text", []) if line.strip()]
            print(f"NTP {args.song}: the IIGS did not play it through and stop (status {r.get('status')}, "
                  f"error ${error:04X}" + (f"; on its screen: {dead[0]}" if dead else "") + "): FAIL")
            return 1
        page = (65536 - args.reserve) // 256 if args.reserve and "ntp_marked" in syms else 0
        if page and struct.unpack("<H", d["marked"])[0]:
            print(f"NTP {args.song}: {struct.unpack('<H', d['marked'])[0]} bytes of the sound chip's memory from "
                  f"${page * 256:04X} up, which the music was to leave alone, were changed: FAIL")
            return 1
        began = (r.get("triggers", {}).get("playing") or [0])[0]
        if args.keep:
            keep(heard, args.keep, began / 60.0)
        theirs, rate = mono(heard)
        ours, our_rate = module_sound(mod, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    mean, worst, drift, loud = agreement(theirs, rate, ours, our_rate, began / 60.0, args.seconds)
    good = mean >= 0.85 and worst >= 0.70 and abs(drift) <= 0.01 and loud > 50
    print(f"NTP {args.song}: the IIGS played it for {args.seconds} s and stopped; in stretches of {STRETCH} s it "
          f"agrees {mean:.2f} on average with the module as it should sound (the worst {worst:.2f}), and is "
          f"{-drift * 100:+.2f}% the faster; loudness {loud:.0f}"
          + (f"; the sound chip's memory from ${page * 256:04X} up is as it was" if page else "")
          + ": " + ("PASS" if good else "FAIL"))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
