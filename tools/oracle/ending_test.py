#!/usr/bin/env python3
"""The ending on the ST and on the IIGS, picture by picture.

    ending_test.py [--build DIR] [--polls N,N...] [--days D --months M --years Y]
                   [--keep-st] [--through-game]

END.PRG in Hatari (st_ending.py) and the IIGS's Ending in MAME are both
told when "a key is pressed": at the N-th time each asks, for each N of
--polls, and each keeps a picture of its screen at that moment. Neither
has anything else to go by (no clock, no random numbers that show), so
the pictures must be the same, pixel for pixel, and their palettes the
same colours to the three bits a channel a plain ST shows.

The default list presses a key every 150 looks, which lets every stage
finish moving first: 18 presses take the ending from its first panel to
"CONGRATULATIONS" and out.

--through-game: the IIGS is not started in its ending but in the game, at
the end of the quest (the play suite's "codex" script and one key more:
the Vortex Cube used before the Codex, "The Codex has vanished!", a key).
The game must then quit into the ending and tell it how long the quest
took: no time at all in that saved game, so the ST is run with 0 days, 0
months, 0 years, and the last picture says "zero days" on both.

--timing [--slow] [--paced] [--profile N]: only the IIGS is run, and no
pictures are taken: how many frames each step took (st_ending.py --timing
says the same of the ST) and where the program spent its time. --slow: at
2.8 MHz. --paced: with the pictures held back to the ST's pace, as when it
is played; a test's come as fast as they can.

Leaves the ST's pictures in build/oracle/ending and the IIGS's in
BUILD/ending-pictures, as NN.png. Exit status 0 if all are equal.
"""
import argparse
import os
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "mame"))
sys.path.insert(0, os.path.join(ROOT, "tools", "u6"))
import mamerun  # noqa: E402
import run_game  # noqa: E402
import u6st  # noqa: E402

PY = [sys.executable, "-I"]
READY = 0x5536                          # src/ending/ending.c END_READY
DEFAULT = ",".join(["10"] + ["150"] * 19)
# tests/play/scripts.txt "codex", and the key that "The Codex has vanished!" waits for
CODEX_AT = "923,854,0;cube;put=0x18a@921,851;put=0x18c@925,851"
CODEX_KEYS, CODEX_MOUSE = "0x13b,u,space", "3:288,40,1 4:288,40,0"


def iigs_pictures(args, polls, out):
    """Run the Ending with the poll list; its pictures as [(pixels, colours)]."""
    syms = run_game.read_map(os.path.join(args.build, "Ending.map"))
    rel = lambda name: mamerun.REL + (syms[name] & 0xFFFF)      # noqa: E731
    work = tempfile.mkdtemp(prefix="u6end")
    try:
        vol = os.path.join(work, "ultima6.po")
        shutil.copyfile(os.path.join(args.build, "ultima6.po"), vol)
        test = os.path.join(work, "ENDTEST#060000")
        first = (0xFFFF, 0, 0) if args.through_game else (args.days, args.months, args.years)
        open(test, "wb").write(struct.pack(f"<4H{len(polls)}H", *first, len(polls), *polls))
        run_game.cadius("ADDFILE", vol, "/ULTIMA6/DATA/", test)
        image = os.path.join(args.build, "sys-ending.po")
        if args.through_game:
            # The game first: the end of the quest, by the suite's script.
            import keys as key_script
            import savegame
            start = os.path.join(work, "start")
            os.makedirs(start)
            for name, data in savegame.variant(os.path.join(args.build, "data"), CODEX_AT).items():
                open(os.path.join(start, name), "wb").write(data)
            run_game.replace_savegame(vol, start, work)
            run_game.add_test_file(vol, 0x1235, 0, key_script.parse(CODEX_KEYS), work,
                                   key_script.parse_mouse(CODEX_MOUSE))
            image = os.path.join(args.build, "sys.po")
        r = mamerun.run(image, [(rel("end_state"), READY)],
                        [("log", rel("dbg_log_buf"), run_game.LOG_SIZE), ("len", rel("dbg_log_len"), 2),
                         ("error", rel("end_error"), 2)],
                        args.seconds, 120, find=(syms["gs_sig"] & 0xFFFF, run_game.SIG), card="cffa2",
                        image2=vol, zip=True)
        d = {k: bytes.fromhex(v["hex"]) for k, v in r.get("dumps", {}).items()}
        if "log" in d:
            n = struct.unpack("<H", d["len"])[0]
            for line in d["log"][:n].decode("latin1").splitlines():
                print("   ", line)
        if r.get("status") != "hit":
            print(f"ending_test: the IIGS's Ending never finished (status {r.get('status')}, "
                  f"frame {r.get('frame')})")
        pictures = []
        got = os.path.join(work, "got")
        os.makedirs(got)
        for k in range(len(polls)):
            subprocess.run(["cadius", "EXTRACTFILE", vol, f"/ULTIMA6/DATA/ENDPIC{k:02d}", got + "/"],
                           capture_output=True, text=True, cwd=work)
            names = [f for f in os.listdir(got) if f.upper().startswith(f"ENDPIC{k:02d}")]
            if not names:
                break
            b = open(os.path.join(got, names[0]), "rb").read()
            pixels = bytearray(64000)
            for i in range(32000):
                pixels[2 * i], pixels[2 * i + 1] = b[i] >> 4, b[i] & 15
            pictures.append((bytes(pixels), struct.unpack("<16H", b[32000:32032])))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    for k, (pixels, colours) in enumerate(pictures):
        rgb = [bytes(u6st.rgb(c)) for c in colours]
        rows = [b"".join(rgb[c] for c in pixels[y * 320:(y + 1) * 320]) for y in range(200)]
        open(os.path.join(out, f"{k:02d}.png"), "wb").write(u6st.png(320, 200, rows))
    return pictures


def iigs_timing(args, polls):
    """Run the Ending with the poll list, taking no pictures, and print how
    long each step took: frames (60 a second) from the step before."""
    syms = run_game.read_map(os.path.join(args.build, "Ending.map"))
    rel = lambda name: mamerun.REL + (syms[name] & 0xFFFF)      # noqa: E731
    work = tempfile.mkdtemp(prefix="u6end")
    try:
        vol = os.path.join(work, "ultima6.po")
        shutil.copyfile(os.path.join(args.build, "ultima6.po"), vol)
        test = os.path.join(work, "ENDTEST#060000")
        flagged = [p | 0x8000 for p in polls]           # (no picture)
        open(test, "wb").write(struct.pack(f"<4H{len(polls)}H", args.days, args.months, args.years,
                                           len(polls) | (0x8000 if args.paced else 0)
                                           | (0x4000 if args.music else 0), *flagged))
        run_game.cadius("ADDFILE", vol, "/ULTIMA6/DATA/", test)
        r = mamerun.run(os.path.join(args.build, "sys-ending.po"), [(rel("end_state"), READY)], [],
                        args.seconds, 30, find=(syms["gs_sig"] & 0xFFFF, run_game.SIG), card="cffa2",
                        image2=vol, zip=not args.slow, profile=bool(args.profile),
                        traces=[("step", rel("cine_script_step"))]
                        + ([("song", rel("music_song"))] if args.music else []), wav=args.music)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    at = {v: f for f, v in r.get("traces", {}).get("step", [])}
    print(f"--- the ending, {'2.8 MHz' if args.slow else 'with the accelerator'}: frames a step, and a look "
          "at the keyboard")
    total = 0
    for k in range(1, len(polls)):
        if k + 1 in at and k in at:
            frames = at[k + 1] - at[k]
            total += frames
            print(f"  step {k:2d}: {polls[k]:4d} askings, {frames:5d} frames, {frames / polls[k]:6.2f} each")
    print(f"  all: {sum(polls[1:])} askings, {total} frames ({total / 60:.1f} s)")
    if r.get("status") != "hit":
        print(f"  (the script was not finished: status {r.get('status')}, frame {r.get('frame')})")
    if args.music:
        print("trace music_song: " + " ".join(f"{f}={v}" for f, v in r.get("traces", {}).get("song", [])))
    if args.profile and "bank" in r:
        run_game.profile_report(r, syms, args.profile)
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", default=os.path.join(ROOT, "build"))
    ap.add_argument("--polls", default=DEFAULT)
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--months", type=int, default=2)
    ap.add_argument("--years", type=int, default=1)
    ap.add_argument("--seconds", type=float, default=1500)
    ap.add_argument("--keep-st", action="store_true", help="reuse the ST's pictures if they are there")
    ap.add_argument("--timing", action="store_true",
                    help="no ST and no pictures: how many frames each step takes on the IIGS")
    ap.add_argument("--slow", action="store_true", help="with --timing: at 2.8 MHz, no accelerator")
    ap.add_argument("--paced", action="store_true",
                    help="with --timing: the pictures no faster than the ST's, as when it is played")
    ap.add_argument("--music", metavar="FILE.wav",
                    help="with --timing: have the music played (a test is silent otherwise), keep the "
                         "machine's sound from power-on there and say when which song began")
    ap.add_argument("--profile", type=int, default=0, metavar="N",
                    help="with --timing: the N functions the program counter was most in")
    ap.add_argument("--through-game", action="store_true",
                    help="start the IIGS in the game at the end of the quest, not in the ending")
    args = ap.parse_args()
    if args.through_game:
        args.days = args.months = args.years = 0
    polls = [int(p) for p in args.polls.split(",")]
    if args.timing:
        return iigs_timing(args, polls)
    st = os.path.join(ROOT, "build", "oracle", "ending")
    if not (args.keep_st and os.path.exists(os.path.join(st, "00.raw"))):
        r = subprocess.run(PY + [os.path.join(HERE, "st_ending.py"), "capture", st, "--polls", args.polls,
                                 "--days", str(args.days), "--months", str(args.months),
                                 "--years", str(args.years)], capture_output=True, text=True)
        print(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-500:])
    gs = iigs_pictures(args, polls, os.path.join(args.build, "ending-pictures"))
    count = len([f for f in os.listdir(st) if f.endswith(".raw")])
    bad = 0
    if len(gs) != count:
        print(f"the ST made {count} pictures, the IIGS {len(gs)}")
        bad += 1
    for k in range(min(count, len(gs))):
        a = open(os.path.join(st, f"{k:02d}.raw"), "rb").read()
        pal = struct.unpack(">16H", open(os.path.join(st, f"{k:02d}.pal"), "rb").read())
        pixels, colours = gs[k]
        differ = [i for i in range(64000) if a[i] != pixels[i]]
        # a plain ST's registers: three bits a channel, the top three of the IIGS's four
        shade = [c for c in range(16) if (pal[c] & 0x777) != (colours[c] >> 1 & 0x777)]
        if differ or shade:
            bad += 1
            rows = sorted({i // 320 for i in differ})
            cols = sorted({i % 320 for i in differ})
            print(f"picture {k:02d}: {len(differ)} pixels differ"
                  + (f" (rows {rows[0]}-{rows[-1]}, columns {cols[0]}-{cols[-1]})" if differ else "")
                  + (f"; colours {shade} differ" if shade else ""))
    print(f"ENDING: {min(count, len(gs)) - bad if bad <= min(count, len(gs)) else 0} of {count} pictures "
          f"equal: " + ("FAIL" if bad else "PASS"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
