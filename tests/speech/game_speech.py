#!/usr/bin/env python3
"""The FM Towns' voices in the game, heard: two conversations on the
emulated IIGS with the speech's volume as a third disk.

    game_speech.py [--build BUILD] [--volume U6SPEECH.hdv] [--keep DIR]

1. Lord British, the party before his throne: his greeting must start
   when it is printed, from the right place in his script (its first
   offset, as build/speech/speech-matches.json has it), and what the
   machine plays must be that line: its loudness rising and falling as
   the clip's does, at the clip's own length, and its wave the clip's,
   piece by piece (which it is only at the right pitch).
2. The play suite's talk32 (tests/play/scripts.txt): one line after
   another, every one of them a line of script 32's, and none started
   before the one before had played to its end.
3. Lord British again, no key after the first: the pause after his
   greeting must go on by itself once the greeting has been spoken (by
   3/4 s after it, bgspeech.c AUTO_AFTER, and not 2 s), and the pause
   after the words that follow, which have no voice, must not.

The volume (default BUILD/speech/U6SPEECH-TEST.hdv, `make
speech-test-volume`: these characters only) is copied for each run, as
GS/OS may write to it. The battery RAM is BUILD/gsos/slot5.rtc (slot 5
"Your Card", for the disk card the volume is on).
"""
import argparse
import array
import json
import math
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "oracle"))
sys.path.insert(0, os.path.join(ROOT, "tools", "speech"))
import hfs  # noqa: E402
import savegame  # noqa: E402

RATE = 8000                             # what both sounds are compared at
LORD_BRITISH = ("307,349,0", "t,up,return,space")


def run(args, work, name, at, keys, wait, traces=()):
    """The game with music and speech on; (its output, the recording)."""
    folder = os.path.join(work, "save-" + name)
    os.makedirs(folder)
    for f, content in savegame.variant(os.path.join(args.build, "data"), at).items():
        open(os.path.join(folder, f), "wb").write(content)
    volume = os.path.join(work, name + ".hdv")
    shutil.copyfile(args.volume, volume)
    heard = os.path.join(work, name + ".wav")
    r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "run_game.py"), "--build", args.build,
                        "--music", "--seed", "0x1235", "--savegame", folder, "--keys", keys,
                        "--wait", str(wait), "--speech", volume, "--wav", heard,
                        "--trace", "speech_last", "--trace", "speech_script",
                        *[a for t in traces for a in ("--trace", t)],
                        "--dump", "speech_error:2", "--dump", "speech_state:2"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return r.stdout + r.stderr, heard


def trace(out, name):
    m = re.search(rf"^trace {name}: (.*)$", out, re.M)
    return [(int(f), int(v)) for f, v in re.findall(r"(\d+)=(\d+)", m.group(1))] if m else []


def dump(out, name):
    m = re.search(rf"^{name}: \w+ = (\d+)", out, re.M)
    return int(m.group(1)) if m else None


def clip_of(volume, script, start):
    """The sound of the line of `script` that begins at `start`, as it is
    on the volume, at RATE as 16-bit numbers."""
    f = hfs.Volume(open(volume, "rb").read()).files()[f"S{script:03d}"]
    count = struct.unpack_from("<H", f, 6)[0]
    for k in range(count):
        s, _, at, n = struct.unpack_from("<HHLL", f, 12 + 12 * k)
        if s == start:
            raw = subprocess.run(["sox", "-t", "u8", "-r", "11001", "-c", "1", "-", "-t", "s16", "-r", str(RATE), "-"],
                                 input=f[at:at + n], capture_output=True, check=True).stdout
            a = array.array("h")
            a.frombytes(raw)
            return a
    return None


def recording(path, start, seconds):
    """The two channels a stereo card hears (MAME's 2 and 3), together, from
    `start` seconds on, at RATE."""
    raw = subprocess.run(["sox", path, "-t", "s16", "-c", "1", "-", "remix", "2,3", "trim", str(start),
                          str(seconds), "rate", str(RATE)], capture_output=True, check=True).stdout
    a = array.array("h")
    a.frombytes(raw)
    return a


def corr(a, b):
    n = min(len(a), len(b))
    if n < 2:
        return 0.0
    a, b = a[:n], b[:n]
    ma, mb = sum(a) / n, sum(b) / n
    num = sum((x - ma) * (y - mb) for x, y in zip(a, b))
    den = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    return num / den if den else 0.0


def envelope(x, frame=80):
    return [math.sqrt(sum(v * v for v in x[i:i + frame]) / frame) for i in range(0, len(x) - frame, frame)]


def lines_of(matches, npc):
    return {r["st"]["text_from"]: r for r in matches if r["npc_id"] == npc and r["match"]["status"] != "unmatched"}


def case_lord_british(args, work, matches):
    out, heard = run(args, work, "lb", *LORD_BRITISH, 30)
    started = trace(out, "speech_last")[1:]
    first = min(lines_of(matches, 5))
    if dump(out, "speech_state") != 1:
        return f"no speech: the volume was not found ({out.strip().splitlines()[-1] if out.strip() else ''})"
    if not started or started[0][1] != first:
        return f"his greeting did not start (lines started: {started})"
    frame = started[0][0]
    want = clip_of(args.volume, 5, first)
    got = recording(heard, frame / 60 - 1.0, len(want) / RATE + 2.0)
    ew, eg = envelope(want), envelope(got)
    best, lag = max((corr(ew, eg[k:]), k) for k in range(0, max(1, len(eg) - len(ew))))
    stretched = {}
    for s in (0.95, 1.05):
        st = [ew[int(i / s)] for i in range(int(len(ew) * s)) if int(i / s) < len(ew)]
        stretched[s] = max(corr(st, eg[k:]) for k in range(max(0, lag - 30), lag + 30) if k + len(st) <= len(eg))
    pieces = []
    for t in range(0, len(want) - 1600, 3200):
        piece = want[t:t + 1600]
        if max(abs(v) for v in piece) < 500:
            continue
        k = lag * 80 + t
        pieces.append(max(corr(piece, got[k + d:k + d + 1600]) for d in range(-80, 81) if k + d >= 0))
    pieces.sort()
    middle = pieces[len(pieces) // 2] if pieces else 0.0
    good = best >= 0.85 and best > max(stretched.values()) + 0.2 and middle >= 0.6
    print(f"   Lord British's greeting started at frame {frame}, {lag / 100 - 1:+.2f} s from then in the "
          f"recording; its loudness agrees {best:.2f} with the clip's (at 5% shorter or longer "
          f"{stretched[0.95]:.2f}, {stretched[1.05]:.2f}); its wave, in pieces of 0.2 s, {middle:.2f} "
          f"(the middle one): " + ("as it should be" if good else "NOT IT"))
    return None if good else "the greeting is not what the machine played"


def case_queue(args, work, matches):
    line = next(l for l in open(os.path.join(ROOT, "tests", "play", "scripts.txt")) if l.startswith("talk32 "))
    m = re.match(r"talk32 @([^:]*): (.*)", line.strip())
    at, keys = m.group(1), m.group(2)
    out, _ = run(args, work, "talk32", at, keys, 90)
    mine = lines_of(matches, 32)
    started = trace(out, "speech_last")[1:]
    scripts = [v for _, v in trace(out, "speech_script")]
    bad, end = [], None
    for frame, start in started:
        r = mine.get(start)
        if r is None:
            bad.append(f"frame {frame}: {start} is no line of script 32's")
            continue
        if end is not None and frame < end - 3:
            bad.append(f"frame {frame}: {r['towns']['cue']} began {(end - frame) / 60:.2f} s before the one before ended")
        end = frame + (r["speech"]["seconds"] or 0) * 60
    print(f"   talk32: {len(started)} lines spoken, of script {sorted(set(scripts) - {65535})}; "
          + ("none over another" if not bad else "; ".join(bad)))
    if len(started) < 3:
        return f"only {len(started)} lines spoken"
    return "; ".join(bad) or None


def case_auto(args, work, matches):
    out, _ = run(args, work, "auto", LORD_BRITISH[0], "t,up,return,space", 30, traces=("_bgspeech_waiting",))
    started = trace(out, "speech_last")[1:]
    waits = trace(out, "_bgspeech_waiting")[1:]
    first = min(lines_of(matches, 5))
    if not started or started[0][1] != first:
        return f"his greeting did not start (lines started: {started})"
    ends = (started[0][0] + lines_of(matches, 5)[first]["speech"]["seconds"] * 60)
    on = [f for f, v in waits if v == 1 and f > started[0][0]]
    off = [f for f, v in waits if v == 0 and on and f > on[0]]
    if not on or not off:
        return f"no pause after the greeting went on by itself (pauses: {waits})"
    late = (off[0] - ends) / 60
    still = waits[-1][1] == 1 and waits[-1][0] > off[0]
    good = 0.7 <= late <= 2.0 and still
    print(f"   auto: the greeting spoken from frame {started[0][0]} to about {ends:.0f}; its pause went on by "
          f"itself at {off[0]} ({late:+.2f} s); the next, after words with no voice, "
          + ("waits" if still else "did NOT wait") + ": " + ("as it should be" if good else "NOT IT"))
    return None if good else "the pause after a spoken line did not go on as it should"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", default=os.path.join(ROOT, "build"))
    ap.add_argument("--volume")
    ap.add_argument("--keep", metavar="DIR", help="keep the recordings and saved games here")
    args = ap.parse_args()
    args.volume = args.volume or os.path.join(args.build, "speech", "U6SPEECH-TEST.hdv")
    matches = json.load(open(os.path.join(args.build, "speech", "speech-matches.json")))["matches"]
    work = args.keep or tempfile.mkdtemp(prefix="u6speech")
    os.makedirs(work, exist_ok=True)
    try:
        failures = [f for f in (case_lord_british(args, work, matches), case_queue(args, work, matches),
                                case_auto(args, work, matches)) if f]
    finally:
        if not args.keep:
            shutil.rmtree(work, ignore_errors=True)
    print("SPEECH: " + ("PASS" if not failures else "FAIL: " + "; ".join(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
