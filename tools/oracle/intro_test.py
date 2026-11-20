#!/usr/bin/env python3
"""The introduction on the ST and on the IIGS, picture by picture.

    intro_test.py [--build DIR] [--seed N] [--keep-st] [--name NAME] [--fresh] SCRIPT

U.PRG in Hatari (st_intro.py) and the IIGS's Intro in MAME are given the
same script, "N:KEY N:KEY ...": at the N-th time each asks whether a key
is waiting, counted from the step before, a picture of its screen is kept
and KEY is put in its keyboard buffer ("N:-": only the picture; "N:@X,Y,B":
the mouse there with buttons B). Neither has anything else to go by, with
the same seed for their random numbers, so the pictures must be the same,
pixel for pixel, and their palettes the same colours to the three bits a
channel a plain ST shows.

--iigs-only OBJLIST: only the IIGS is run, from the saved game as it is on
the volume (a game in progress), and the OBJLIST it leaves must be the
given file: the script answers "Begin a new one?" with y and then makes
the character another run made on the ST from a fresh saved game.

--timing [--slow] [--paced] [--profile N [--window FROM,TO]]: only the IIGS
is run, and no pictures are taken: how many frames each step took, which
in a scene is how fast it plays (st_intro.py --timing says the same of the
ST), and where the program spent its time, in all of the run or between
two frames of it. --slow: at 2.8 MHz. --paced: with the pictures held back
to the ST's pace, as when it is played; a test's come as fast as they can.

--fresh: both are given a saved game with no Avatar in it yet (the one on
the ST's disks has one, and Create a Character ends with "A game is
already in progress"), and the OBJLIST each leaves, with the new
character in it, must be the same too.

Leaves the ST's pictures in build/oracle/intro-NAME and the IIGS's in
BUILD/intro-NAME, as NN.png. Exit status 0 if all are equal.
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
import st_intro  # noqa: E402
import u6st  # noqa: E402

PY = [sys.executable, "-I"]
READY = 0x5536                          # src/intro/intro.c IN_READY
MAX_STEPS = 96


NO_AVATAR = 0x1C72                      # OBJLIST: the Avatar's portrait + 1, 0 until one is made


def fresh_savegame(build, folder):
    """The staged saved game's files in folder, OBJLIST with no Avatar."""
    src = os.path.join(build, "data", "SAVEGAME")
    os.makedirs(folder)
    for name in os.listdir(src):
        b = bytearray(open(os.path.join(src, name), "rb").read())
        if name.split("#")[0] == "OBJLIST":
            b[NO_AVATAR] = 0
        open(os.path.join(folder, name.split("#")[0]), "wb").write(b)


def iigs_timing(args, steps):
    """Run the Intro with the script, taking no pictures, and print how
    long each step took: frames (60 a second) from the step before, and
    frames an asking, which in a scene is frames a picture drawn. With
    --profile, where the time went."""
    syms = run_game.read_map(os.path.join(args.build, "Intro.map"))
    rel = lambda name: mamerun.REL + (syms[name] & 0xFFFF)      # noqa: E731
    work = tempfile.mkdtemp(prefix="u6intro")
    try:
        vol = os.path.join(work, "ultima6.po")
        shutil.copyfile(os.path.join(args.build, "ultima6.po"), vol)
        words = [args.seed, len(steps) | (0x8000 if args.paced else 0) | (0x4000 if args.music else 0)]
        for n, key, mouse in steps:
            if key is not None:
                words += [n, 0x101, key, 0, 0]
            elif mouse:
                words += [n, 0x102, mouse[0], mouse[1], mouse[2]]
            else:
                words += [n, 0x100, 0, 0, 0]
        test = os.path.join(work, "INTROTEST#060000")
        open(test, "wb").write(struct.pack(f"<{len(words)}H", *words))
        run_game.cadius("ADDFILE", vol, "/ULTIMA6/DATA/", test)
        if args.fresh:
            fresh = os.path.join(work, "fresh")
            fresh_savegame(args.build, fresh)
            only = os.path.join(work, "objlist")
            os.makedirs(only)
            shutil.copyfile(os.path.join(fresh, "OBJLIST"), os.path.join(only, "OBJLIST"))
            run_game.replace_savegame(vol, only, work)
        r = mamerun.run(os.path.join(args.build, "sys-intro.po"), [(rel("intro_state"), READY)], [],
                        args.seconds, 30, find=(syms["gs_sig"] & 0xFFFF, run_game.SIG), card="cffa2",
                        image2=vol, zip=not args.slow, ramsize=args.ram, profile=bool(args.profile),
                        traces=[("step", rel("sg_script_step"))]
                        + ([("song", rel("music_song"))] if args.music else []), wav=args.music,
                        window=tuple(int(v) for v in args.window.split(",")) if args.window else None)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    at = {v: f for f, v in r.get("traces", {}).get("step", [])}
    speed = "2.8 MHz" if args.slow else "with the accelerator"
    print(f"--- {args.name}, {speed}: frames (60 a second) a step, and an asking")
    total_frames = total_polls = 0
    for k, (n, key, mouse) in enumerate(steps):
        if k + 1 in at and k in at:
            frames = at[k + 1] - at[k]
            total_frames += frames
            total_polls += n
            print(f"  step {k:2d}: {n:4d} askings, {frames:5d} frames, {frames / n:6.2f} each"
                  + (f"  (from frame {at[k]})" if args.profile else ""))
    if total_polls:
        print(f"  all: {total_polls} askings, {total_frames} frames ({total_frames / 60:.1f} s), "
              f"{total_frames / total_polls:.2f} each")
    if r.get("status") != "hit":
        print(f"  (the script was not finished: status {r.get('status')}, frame {r.get('frame')})")
    if args.music:
        print("trace music_song: " + " ".join(f"{f}={v}" for f, v in r.get("traces", {}).get("song", [])))
    if args.profile and "bank" in r:
        run_game.profile_report(r, syms, args.profile)
    return 0


def iigs_pictures(args, steps, out):
    """Run the Intro with the script; its pictures as [(pixels, colours)],
    and the OBJLIST it leaves."""
    syms = run_game.read_map(os.path.join(args.build, "Intro.map"))
    rel = lambda name: mamerun.REL + (syms[name] & 0xFFFF)      # noqa: E731
    work = tempfile.mkdtemp(prefix="u6intro")
    try:
        vol = os.path.join(work, "ultima6.po")
        shutil.copyfile(os.path.join(args.build, "ultima6.po"), vol)
        words = [args.seed, len(steps)]
        for n, key, mouse in steps:
            if key is not None:
                words += [n, 1, key, 0, 0]
            elif mouse:
                words += [n, 2, mouse[0], mouse[1], mouse[2]]
            else:
                words += [n, 0, 0, 0, 0]
        test = os.path.join(work, "INTROTEST#060000")
        open(test, "wb").write(struct.pack(f"<{len(words)}H", *words))
        run_game.cadius("ADDFILE", vol, "/ULTIMA6/DATA/", test)
        if args.fresh:
            fresh = os.path.join(work, "fresh")
            fresh_savegame(args.build, fresh)
            only = os.path.join(work, "objlist")
            os.makedirs(only)
            shutil.copyfile(os.path.join(fresh, "OBJLIST"), os.path.join(only, "OBJLIST"))
            run_game.replace_savegame(vol, only, work)
        r = mamerun.run(os.path.join(args.build, "sys-intro.po"), [(rel("intro_state"), READY)],
                        [("log", rel("dbg_log_buf"), run_game.LOG_SIZE), ("len", rel("dbg_log_len"), 2),
                         ("error", rel("intro_error"), 2)],
                        args.seconds, 120, find=(syms["gs_sig"] & 0xFFFF, run_game.SIG), card="cffa2",
                        image2=vol, zip=True, ramsize=args.ram)
        d = {k: bytes.fromhex(v["hex"]) for k, v in r.get("dumps", {}).items()}
        if "log" in d:
            n = struct.unpack("<H", d["len"])[0]
            for line in d["log"][:n].decode("latin1").splitlines():
                print("   ", line)
        if r.get("status") != "hit":
            regs = r.get("regs", {})
            print(f"intro_test: the IIGS's Intro never came to the end of the script (status "
                  f"{r.get('status')}, frame {r.get('frame')}, PC ${regs.get('PB', 0):02X}:{regs.get('PC', 0):04X})")
        pictures = []
        got = os.path.join(work, "got")
        os.makedirs(got)
        for k in range(len(steps)):
            subprocess.run(["cadius", "EXTRACTFILE", vol, f"/ULTIMA6/DATA/INPIC{k:02d}", got + "/"],
                           capture_output=True, text=True, cwd=work)
            names = [f for f in os.listdir(got) if f.upper().startswith(f"INPIC{k:02d}")]
            if not names:
                break
            b = open(os.path.join(got, names[0]), "rb").read()
            pixels = bytearray(64000)
            for i in range(32000):
                pixels[2 * i], pixels[2 * i + 1] = b[i] >> 4, b[i] & 15
            pictures.append((bytes(pixels), struct.unpack("<16H", b[32000:32032])))
        objlist = b""
        subprocess.run(["cadius", "EXTRACTFILE", vol, "/ULTIMA6/DATA/SAVEGAME/OBJLIST", got + "/"],
                       capture_output=True, text=True, cwd=work)
        for f in os.listdir(got):
            if f.upper().startswith("OBJLIST"):
                objlist = open(os.path.join(got, f), "rb").read()
    finally:
        shutil.rmtree(work, ignore_errors=True)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    for k, (pixels, colours) in enumerate(pictures):
        rgb = [bytes(u6st.rgb(c)) for c in colours]
        rows = [b"".join(rgb[c] for c in pixels[y * 320:(y + 1) * 320]) for y in range(200)]
        open(os.path.join(out, f"{k:02d}.png"), "wb").write(u6st.png(320, 200, rows))
    return pictures, objlist


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("script")
    ap.add_argument("--name", default="test")
    ap.add_argument("--build", default=os.path.join(ROOT, "build"))
    ap.add_argument("--seed", type=lambda v: int(v, 0), default=0x1235)
    ap.add_argument("--seconds", type=float, default=1500)
    ap.add_argument("--keep-st", action="store_true", help="reuse the ST's pictures if they are there")
    ap.add_argument("--fresh", action="store_true", help="a saved game with no Avatar yet, for both")
    ap.add_argument("--ram", default="8M", help="the IIGS's memory: MAME -ramsize (2M, 4M, 8M)")
    ap.add_argument("--timing", action="store_true",
                    help="no ST and no pictures: how many frames each step of the script takes on the IIGS")
    ap.add_argument("--slow", action="store_true", help="with --timing: at 2.8 MHz, no accelerator")
    ap.add_argument("--paced", action="store_true",
                    help="with --timing: the pictures no faster than the ST's, as when it is played "
                         "(a test's are as fast as they come)")
    ap.add_argument("--music", metavar="FILE.wav",
                    help="with --timing: have the music played (a test is silent otherwise), keep the "
                         "machine's sound from power-on there and say when which song began")
    ap.add_argument("--profile", type=int, default=0, metavar="N",
                    help="with --timing: the N functions the program counter was most in")
    ap.add_argument("--window", metavar="FROM,TO",
                    help="with --profile: only the frames FROM to TO (a timing run with --profile says "
                         "at which frame each step began)")
    ap.add_argument("--iigs-only", metavar="OBJLIST",
                    help="no ST: run the script on the IIGS alone (what it does that the ST does not: "
                         "a new game over one in progress), and its OBJLIST must be this file")
    args = ap.parse_args()
    steps = st_intro.parse(args.script)
    if len(steps) > MAX_STEPS:
        sys.exit(f"intro_test: {len(steps)} steps; the program takes {MAX_STEPS}")
    st = os.path.join(ROOT, "build", "oracle", "intro-" + args.name)
    if args.timing:
        return iigs_timing(args, steps)
    if args.iigs_only:
        gs, objlist = iigs_pictures(args, steps, os.path.join(args.build, "intro-" + args.name))
        want = open(args.iigs_only, "rb").read()
        ok = len(gs) == len(steps) and objlist == want
        print(f"INTRO {args.name}: {len(gs)} of {len(steps)} pictures taken; OBJLIST "
              + ("as expected" if objlist == want else "NOT as expected") + ": " + ("PASS" if ok else "FAIL"))
        return 0 if ok else 1
    if not (args.keep_st and os.path.exists(os.path.join(st, "00.raw"))):
        work = tempfile.mkdtemp(prefix="u6fresh")
        try:
            more = []
            if args.fresh:
                fresh_savegame(args.build, os.path.join(work, "fresh"))
                more = ["--savegame", os.path.join(work, "fresh")]
            r = subprocess.run(PY + [os.path.join(HERE, "st_intro.py"), "capture", st, "--script", args.script,
                                     "--seed", hex(args.seed)] + more, capture_output=True, text=True)
        finally:
            shutil.rmtree(work, ignore_errors=True)
        print(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-500:])
    gs, objlist = iigs_pictures(args, steps, os.path.join(args.build, "intro-" + args.name))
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
    if args.fresh:
        theirs = os.path.join(st, "OBJLIST")
        if not os.path.exists(theirs):          # the ST left it as it was: so must the IIGS
            a = bytearray(open(os.path.join(args.build, "data", "SAVEGAME", "OBJLIST#060000"), "rb").read())
            a[NO_AVATAR] = 0
            if bytes(a) != objlist:
                bad += 1
                print("OBJLIST: the ST left it as it was, the IIGS did not")
            else:
                print("OBJLIST: left as it was by both (no character was stored)")
        else:
            a = open(theirs, "rb").read()
            differ = [i for i in range(min(len(a), len(objlist))) if a[i] != objlist[i]]
            if len(a) != len(objlist) or differ:
                bad += 1
                print(f"OBJLIST: the ST's is {len(a)} bytes, the IIGS's {len(objlist)}; they differ at "
                      + ", ".join(f"${i:04X}" for i in differ[:12]))
            else:
                print(f"OBJLIST: the same {len(a)} bytes, with \"{a[0xF00:0xF0E].split(bytes(1))[0].decode('latin1')}\" "
                      f"(strength {a[0x901]}, dexterity {a[0xA01]}, intelligence {a[0xB01]}) in it")
    good = max(0, min(count, len(gs)) - bad)
    print(f"INTRO {args.name}: {good} of {count} pictures equal: " + ("FAIL" if bad else "PASS"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
