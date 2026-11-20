#!/usr/bin/env python3
"""The FM Towns' sound effects in the game, heard: three runs on the
emulated IIGS with the speech's volume (which has them, SFX) as a third
disk.

    game_sfx.py [--build BUILD] [--volume U6SPEECH.hdv] [--keep DIR]

1. A spell, light ("In Lor"), cast as the play suite's `spell` does: its
   words must start, and then the sound of its casting; and what the
   machine plays must be the syllables "In" and "Lor" one after the
   other (their loudness rising and falling as theirs do), then the
   casting.
2. A clock two steps away: it must tick, again and again, and each tick
   be heard where it was started, the tick's own wave (or the tock's, the
   same a little lower).
3. Two fountains, two and three steps away: the fountain's sound must
   start, and still be the one looping after more than twice its length
   (the player has no loop of its own: bgsfx.c puts its pointer back),
   with no gap in it.
4. The player's switches: Open-Apple-S by the fountains turns them off,
   and SOUNDPREFS says so; a SOUNDPREFS that says so keeps them off from
   the start, and Open-Apple-S turns them on again; Open-Apple-V and Lord
   British says nothing; Open-Apple-N and the silent tune plays, the
   fountains still heard. And the effects-only volume (`make sfx-volume`):
   the fountains heard from it.

The songs are the silent tune in these runs (but Open-Apple-N's) (run_game.py --quiet-tunes),
so what is heard is the effects alone. The volume (default
BUILD/speech/U6SPEECH-TEST.hdv, `make speech-test-volume`) is copied for
each run, as GS/OS may write to it.
"""
import argparse
import array
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "oracle"))
sys.path.insert(0, os.path.join(ROOT, "tools", "speech"))
import game_speech as gs  # noqa: E402
import hfs  # noqa: E402
import savegame  # noqa: E402

RATE = 22050                            # what is compared at (a click's sound is mostly high)
WORDS = 0xFFFE                          # bgsfx.c: sfx_last for a spell's words
SFX2 = 0x80


def run(args, work, name, at, keys, wait, prefs=None, volume=None, quiet=True, traces=(), wav=True):
    """The game with the effects on; (its output, the recording). prefs: a
    SOUNDPREFS to find in the saved game's folder; the folder as the game
    left it is then in WORK/after-NAME."""
    folder = os.path.join(work, "save-" + name)
    os.makedirs(folder)
    for f, content in savegame.variant(os.path.join(args.build, "data"), at).items():
        open(os.path.join(folder, f), "wb").write(content)
    if prefs is not None:
        open(os.path.join(folder, "SOUNDPREFS"), "wb").write(prefs)
    disk = os.path.join(work, name + ".hdv")
    shutil.copyfile(volume or args.volume, disk)
    heard = os.path.join(work, name + ".wav")
    cmd = [sys.executable, os.path.join(ROOT, "tools", "run_game.py"), "--build", args.build,
           "--music", *(["--quiet-tunes"] if quiet else []), "--seed", "0x1235", "--savegame", folder,
           "--wait", str(wait), "--speech", disk, "--files", os.path.join(work, "after-" + name),
           *(["--wav", heard] if wav else []), "--trace", "sfx_played", "--trace", "sfx_last", "--trace", "sfx_looping",
           *[a for t in traces for a in ("--trace", t)],
           "--dump", "sfx_error:2", "--dump", "sfx_state:2", "--dump", "speech_state:2"]
    if keys:
        cmd += ["--keys", keys]
    r = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return r.stdout + r.stderr, heard


def sounds(volume):
    """The volume's SFX: {(library, n): its bytes (11,001 Hz, unsigned)}."""
    f = hfs.Volume(open(volume, "rb").read()).files()["SFX"]
    _, _, n1, n2, _, _ = struct.unpack_from("<4sHHHHH", f, 0)
    out = {}
    for i in range(n1 + n2):
        at, n, rate, _ = struct.unpack_from("<LLHH", f, 14 + 12 * i)
        if n:
            out[(1, i) if i < n1 else (2, i - n1)] = (f[at:at + n], rate)
    return out


def recording(path, start, seconds, rate=RATE):
    """game_speech's recording, at RATE."""
    raw = subprocess.run(["sox", path, "-t", "s16", "-c", "1", "-", "remix", "2,3", "trim", str(max(0, start)),
                          str(seconds), "rate", str(rate)], capture_output=True, check=True).stdout
    a = array.array("h")
    a.frombytes(raw)
    return a


def envelope(x):
    return gs.envelope(x, RATE // 100)


def as_heard(data, rate_in=11001, rate_out=RATE):
    raw = subprocess.run(["sox", "-t", "u8", "-r", str(rate_in), "-c", "1", "-", "-t", "s16", "-r", str(rate_out), "-"],
                         input=data, capture_output=True, check=True).stdout
    a = array.array("h")
    a.frombytes(raw)
    return a


def starts(out):
    """[(frame, sound)] for each sound started (sfx_played going up)."""
    played = gs.trace(out, "sfx_played")
    last = gs.trace(out, "sfx_last")
    result = []
    for frame, _ in played[1:]:
        now = [v for f, v in last if f <= frame]
        result.append((frame, now[-1] if now else None))
    return result


def best_match(piece, got, at, reach):
    """The best correlation of `piece` with `got` near sample `at`."""
    return max((gs.corr(piece, got[k:k + len(piece)]), k) for k in range(max(0, at - reach), at + reach, 2)
               if k + len(piece) <= len(got))


def case_spell(args, work, fx):
    line = next(l for l in open(os.path.join(ROOT, "tests", "play", "scripts.txt")) if l.startswith("spell "))
    m = re.match(r"spell @([^:]*): (.*)", line.strip())
    keys = ",".join(k for k in m.group(2).split(",") if k not in ("down", "0x13b"))   # (cast, no more)
    out, heard = run(args, work, "spell", m.group(1), keys, 30)
    if gs.dump(out, "sfx_state") != 1:
        return f"no sound effects (sfx_error {gs.dump(out, 'sfx_error')})"
    st = starts(out)
    words = [f for f, s in st if s == WORDS]
    cast = [f for f, s in st if s == SFX2 + 6 and words and f >= words[0]]
    if not words or not cast:
        return f"the words and the casting did not start (started: {st})"
    gap = round(200 * 11001 / fx[(2, 16)][1])
    composed = fx[(2, 16)][0] + b"\x80" * gap + fx[(2, 19)][0]          # In, Lor
    want = as_heard(composed)
    got = recording(heard, words[0] / 60 - 0.5, len(want) / RATE + 1.5)
    ew, eg = envelope(want), envelope(got)
    best, lag = max((gs.corr(ew, eg[k:]), k) for k in range(0, max(1, len(eg) - len(ew))))
    cast_want = as_heard(fx[(2, 6)][0])          # (the whole of it: its first second is much of a level)
    got2 = recording(heard, cast[0] / 60 - 0.5, len(cast_want) / RATE + 1.5)
    e2w, e2g = envelope(cast_want), envelope(got2)
    best2, _ = max((gs.corr(e2w, e2g[k:]), k) for k in range(0, max(1, len(e2g) - len(e2w))))
    good = best >= 0.8 and best2 >= 0.8
    print(f"   light: the words started at frame {words[0]}, the casting at {cast[0]}; the words' loudness "
          f"agrees {best:.2f} with In and Lor's, {lag / 100 - 0.5:+.2f} s from then; the casting's "
          f"{best2:.2f}: " + ("as it should be" if good else "NOT IT"))
    return None if good else "the spell's words or casting are not what the machine played"


def case_clock(args, work, fx):
    out, heard = run(args, work, "clock", "302,350,0", "", 40)
    if gs.dump(out, "sfx_state") != 1:
        return f"no sound effects (sfx_error {gs.dump(out, 'sfx_error')})"
    ticks = [f for f, s in starts(out) if s == 1]
    if len(ticks) < 4:
        return f"the clock ticked {len(ticks)} times (started: {starts(out)[:10]})"
    tick = as_heard(fx[(1, 1)][0])
    tock = as_heard(fx[(1, 1)][0], 11001 * 14000 // 16000)     # (made for 16,000 Hz, played as if for 14,000)
    got = recording(heard, 0, ticks[-1] / 60 + 1.0)
    scores = []
    for f in ticks[:12]:
        at = int(f / 60 * RATE)
        scores.append(max(best_match(tick, got, at, RATE // 12)[0], best_match(tock, got, at, RATE // 12)[0]))
    scores.sort()
    middle = scores[len(scores) // 2]
    good = middle >= 0.6
    print(f"   clock: {len(ticks)} ticks started (frames {ticks[:6]}...); each heard there as the tick or "
          f"the tock: {middle:.2f} (the middle one of {len(scores)}): " + ("as it should be" if good else "NOT IT"))
    return None if good else "the clock's ticks are not what the machine played"


def case_fountain(args, work, fx):
    out, heard = run(args, work, "fountain", "306,376,0", "", 50)
    if gs.dump(out, "sfx_state") != 1:
        return f"no sound effects (sfx_error {gs.dump(out, 'sfx_error')})"
    looping = gs.trace(out, "sfx_looping")
    began = [f for f, v in looping if v == SFX2 + 34]
    if not began:
        return f"the fountain did not start (sfx_looping: {looping[:6]})"
    after = [(f, v) for f, v in looping if f > began[0]]
    loop = fx[(2, 34)][0]
    seconds = len(loop) / 11001
    span = 2.2 * seconds
    if after and after[0][0] < began[0] + span * 60:
        return f"the fountain stopped at frame {after[0][0]} ({after[0][1]})"
    got = recording(heard, began[0] / 60, span + 0.5)
    eg = envelope(got[RATE // 2:])
    quiet = max(eg) * 0.05
    longest, run_ = 0, 0
    for v in eg:
        run_ = run_ + 1 if v < quiet else 0
        longest = max(longest, run_)
    # Its wave, past the first copy's end: each piece of 0.1 s where it
    # belongs in the loop (within 0.1 s: where it started is known to a
    # frame, and the chip's rate is not quite the sound's), against
    # somewhere it does not (1.3 s on). A fountain is a noise, quiet here:
    # the two differ by how much, not by being near 1 and 0.
    low = 8000
    got8 = recording(heard, began[0] / 60, span + 0.5, low)
    want = as_heard(loop * 3, rate_out=low)
    n, w = len(loop) / 11001 * low, low // 10
    right, wrong = [], []
    for t in range(int(n) + low // 4, len(got8) - w, low // 4):
        piece = got8[t:t + w]
        for where, scores in ((t % n, right), ((t + 1.3 * low) % n, wrong)):
            k = int(where)
            scores.append(max(gs.corr(piece, want[d:d + w]) for d in range(max(0, k - low // 10), k + low // 10, 2)))
    right.sort()
    wrong.sort()
    mr, mw = right[len(right) // 2], wrong[len(wrong) // 2]
    good = longest * 0.01 < 0.05 and mr >= 0.3 and mw <= 0.6 * mr
    print(f"   fountain: looping from frame {began[0]}, still after {span:.1f} s ({span / seconds:.1f} times its "
          f"length), the longest quiet {longest * 0.01:.2f} s; past the first copy its wave is the loop's where "
          f"it should be {mr:.2f}, somewhere else {mw:.2f} (the middle of {len(right)} pieces): "
          + ("as it should be" if good else "NOT IT"))
    return None if good else "the fountain is not what the machine played, or it broke off"


PREFS = b"U6PF\x01\x00"                 # soundprefs.c, then the word of what is off
OFF_MUSIC, OFF_SFX, OFF_VOICES = 1, 2, 4
FOUNTAIN = "306,376,0"
NO_LOOP = 0xFFFF


def prefs_after(work, name):
    try:
        b = open(os.path.join(work, "after-" + name, "SOUNDPREFS"), "rb").read()
    except OSError:
        return None
    return struct.unpack_from("<H", b, 6)[0] if len(b) == 8 and b.startswith(PREFS) else "bad"


def case_switches(args, work, fx):
    """Open-Apple-S, -V, -N (0x11F, 0x12F, 0x131: Alt with S, V, N), and what
    they leave in SOUNDPREFS; then the effects-only volume, U6SPEECH-SFX."""
    bad = []

    def say(what, good):
        print(f"   switches: {what}: " + ("as it should be" if good else "NOT IT"))
        if not good:
            bad.append(what)

    out, _ = run(args, work, "fx-off", FOUNTAIN, "0x11f", 20, wav=False)
    looping = gs.trace(out, "sfx_looping")
    say(f"Open-Apple-S by the fountains: nothing looping at the end ({looping[-1:]}), "
        f"SOUNDPREFS {prefs_after(work, 'fx-off')}",
        looping and looping[-1][1] == NO_LOOP and prefs_after(work, "fx-off") == OFF_SFX)

    out, _ = run(args, work, "fx-kept", FOUNTAIN, "", 20, prefs=PREFS + struct.pack("<H", OFF_SFX), wav=False)
    looping = gs.trace(out, "sfx_looping")
    say(f"effects off in SOUNDPREFS: the fountains never heard ({looping})",
        gs.dump(out, "sfx_state") == 1 and all(v == NO_LOOP for _, v in looping))

    out, _ = run(args, work, "fx-on", FOUNTAIN, "0x11f", 20, prefs=PREFS + struct.pack("<H", OFF_SFX), wav=False)
    looping = gs.trace(out, "sfx_looping")
    say(f"and Open-Apple-S again: they are ({looping[-1:]}), SOUNDPREFS {prefs_after(work, 'fx-on')}",
        any(v == SFX2 + 34 for _, v in looping) and prefs_after(work, "fx-on") == 0)

    out, _ = run(args, work, "voices-off", gs.LORD_BRITISH[0], "0x12f," + gs.LORD_BRITISH[1], 20,
                 traces=("speech_last", "speech_said"), wav=False)
    said = gs.trace(out, "speech_said")
    say(f"Open-Apple-V, then Lord British: no line spoken ({said}), SOUNDPREFS "
        f"{prefs_after(work, 'voices-off')}",
        gs.dump(out, "speech_state") == 1 and said and all(v == said[0][1] for _, v in said)
        and prefs_after(work, "voices-off") == OFF_VOICES)

    out, _ = run(args, work, "music-off", FOUNTAIN, "0x131", 20, quiet=False, traces=("music_song",), wav=False)
    songs = gs.trace(out, "music_song")
    say(f"Open-Apple-N: the silent tune at the end ({songs[-3:]}), the fountains still heard, "
        f"SOUNDPREFS {prefs_after(work, 'music-off')}",
        songs and songs[-1][1] == 14 and any(v == SFX2 + 34 for _, v in gs.trace(out, "sfx_looping"))
        and prefs_after(work, "music-off") == OFF_MUSIC)

    only = os.path.join(args.build, "speech", "U6SPEECH-SFX.hdv")
    if not os.path.exists(only):
        say("the effects-only volume (make sfx-volume) is not there", False)
    else:
        out, _ = run(args, work, "sfx-volume", FOUNTAIN, "", 20, volume=only, wav=False)
        say(f"the effects-only volume: the fountains heard ({gs.trace(out, 'sfx_looping')[:3]})",
            any(v == SFX2 + 34 for _, v in gs.trace(out, "sfx_looping")))
    return "; ".join(bad) or None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", default=os.path.join(ROOT, "build"))
    ap.add_argument("--volume")
    ap.add_argument("--keep", metavar="DIR", help="keep the recordings and saved games here")
    ap.add_argument("--case", action="append", choices=("spell", "clock", "fountain", "switches"))
    args = ap.parse_args()
    args.volume = args.volume or os.path.join(args.build, "speech", "U6SPEECH-TEST.hdv")
    fx = sounds(args.volume)
    work = args.keep or tempfile.mkdtemp(prefix="u6sfx")
    os.makedirs(work, exist_ok=True)
    cases = {"spell": case_spell, "clock": case_clock, "fountain": case_fountain, "switches": case_switches}
    try:
        failures = [f for f in (cases[c](args, work, fx) for c in (args.case or cases)) if f]
    finally:
        if not args.keep:
            shutil.rmtree(work, ignore_errors=True)
    print("SFX: " + ("PASS" if not failures else "FAIL: " + "; ".join(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
