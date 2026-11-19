#!/usr/bin/env python3
"""Play the same keys on the ST and on the IIGS and compare what they did.

    play_test.py NAME KEYS [--at X,Y,Z[;...] | --from DIR] [--seed N] [--build DIR]
                 [--keep-st] [--stock]
    play_test.py --all tests/play/scripts.txt [--jobs N] [...]

KEYS is a key script (tools/oracle/keys.py), and after a "|" there may
be a mouse script ("up,up | 5:120,60,1 6:120,60,0": from the fifth time
the game's input loop looks at the mouse the left button is down at
(120, 60), from the sixth it is up). The original game runs in
Hatari with the script in its key buffer (st_frame.py capture), the IIGS
program in MAME with the same script queued (run_game.py); both start from
the same random seed and are read when idle again (the IIGS program at
its stage 3, where it stops after a few idle rounds; the ST as it finishes
a redraw). The game's variables are then compared (compare_state.py
--idle), the two screens, pixel for pixel but for what animates
(compare_screen.py; and on the way the IIGS program has checked its map
view's cache at every redraw, and MAME has watched for a global array
indexed below 0: run_game.py --guard), the outlines of the sprite pictures
the play left
behind (missiles), and every file of the game's SAVEGAME folder, byte for
byte: the objects of areas the party left, and a game saved by the script
(key 0x13 is Ctrl-S). Leaves the ST's snapshot and screen in build/oracle/play-NAME and
the IIGS's screen beside the build's other outputs, as play-NAME.png.

--at: start both from a copy of the saved game with the party there and
not in combat, instead of in the throne room; ";STATE=SLOT" after the
place makes a party member invisible, protected or cursed, ";book" gives
the Avatar a spellbook and reagents (tools/oracle/savegame.py).

--from: start both from a saved game in a folder, which is how one script
plays on from where another stopped: a script that ends by saving (keys
0x13,y) leaves the saved game in BUILD/play-NAME.files, the same bytes
on both machines.

--all: every "name: keys" or "name @x,y,z: keys" line of a file, --jobs N
of them at a time. The IIGS runs with a 16 MHz
accelerator unless --stock is given: what the game does is the same at any
speed, and the runs are shorter.

Exit status 0 if every variable and both screens agree (in every script).
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
PY = [sys.executable, "-I"]


def saved_files(st_files, gs_files):
    """The names of the SAVEGAME files that are not the same on both (in
    capitals: the ST's file system keeps the case the game wrote).

    One byte is left out. An object file is a count and 8-byte records:
    status, 3 bytes of position, type, amount. For an object inside
    another (status & $18) the position is the container's number in two
    bytes, and the third is whatever the game's stack held as it wrote:
    0 or 7 on the ST, by what it had done before; 0 on the IIGS."""
    def folder(path):
        out = {}
        for n in os.listdir(path):
            d = bytearray(open(os.path.join(path, n), "rb").read())
            if n.upper().startswith("OBJBLK"):
                for at in range(2, len(d) - 7, 8):
                    if d[at] & 0x18:
                        d[at + 3] = 0
            out[n.upper()] = bytes(d)
        return out
    a, b = folder(st_files), folder(gs_files)
    names = sorted(set(a) | set(b))
    return [n for n in names if a.get(n) != b.get(n)], len(names)


SPRITES = 0x3AE24, 0x6900        # the ST's sprite pictures: 16 x 256 bytes at [text+$3AE24] + $6900


def sprites(st_dir, path):
    """How the sprite pictures the play left compare (sprite.c GR_33): (slots
    made, slots whose outline is not the ST's). Only the outline: the ST's
    routine misplaces the colours of a tile that does not start at its top
    line, and the IIGS does not (docs/PORTING.md)."""
    import st_frame
    snap = st_frame.Snapshot(st_dir)
    base = snap.longs(SPRITES[0], 1)[0] + SPRITES[1]
    st, gs = snap.ram[base: base + 4096], open(path, "rb").read()
    if not gs:                          # the IIGS made no sprite at all
        return [], []
    # (The ST keeps its sprites in a buffer it also uses for other things:
    # a slot that no longer holds colours 0-15 and $FF, or holds nothing
    # but 0, has been written over since, and says nothing.)
    made = [i for i in range(16) if any(gs[i * 256: i * 256 + 256])
            and any(st[i * 256: i * 256 + 256])
            and all(v == 0xFF or v < 16 for v in st[i * 256: i * 256 + 256])]
    wrong = [i for i in made
             if [v == 0xFF for v in st[i * 256: i * 256 + 256]]
             != [v == 0xFF for v in gs[i * 256: i * 256 + 256]]]
    return made, wrong


def play(args, name, keys, at=None):
    """0 if the two agree after the script. keys: a key script, and after
    a "|" a mouse script (keys.py)."""
    keys, _, mouse = (part.strip() for part in keys.partition("|"))
    mouse_st = ["--mouse", mouse] if mouse else []
    mouse_gs = ["--mouse-script", mouse] if mouse else []
    st = os.path.join(ROOT, "build/oracle", "play-" + name)
    state = os.path.join(args.build, f"play-{name}.json")
    save = []
    if at:
        folder = os.path.join(ROOT, "build/oracle", "save-" + name)
        os.makedirs(folder, exist_ok=True)
        import savegame
        data = os.path.join(args.build, "data")
        for old in os.listdir(folder):
            os.remove(os.path.join(folder, old))
        for fname, content in savegame.variant(data, at).items():
            open(os.path.join(folder, fname), "wb").write(content)
        save = ["--savegame", folder]
    elif args.start:
        save = ["--savegame", args.start]
    st_files, gs_files = os.path.join(st, "files"), os.path.join(args.build, f"play-{name}.files")
    if not (args.keep_st and os.path.exists(os.path.join(st, "st.ram")) and os.path.exists(st_files)):
        r = subprocess.run(PY + [os.path.join(HERE, "st_frame.py"), "capture", st, "--stage", "0",
                                 "--seed", args.seed, "--keys", keys, *mouse_st,
                                 "--files", st_files] + save,
                           capture_output=True, text=True)
        if r.returncode:
            print(f"PLAY {name}: the ST run failed:\n{r.stdout}{r.stderr}")
            return 1
    r = subprocess.run(PY + [os.path.join(ROOT, "tools/run_game.py"), "--build", args.build,
                             "--seed", args.seed, "--stage", "3", "--keys", keys, *mouse_gs,
                             "--wait", "1", "--seconds", args.seconds, "--state", state,
                             "--shot", os.path.join(args.build, f"play-{name}.png"),
                             "--files", gs_files, "--guard", "rw",
                             "--far-dump", "spr_pix:4096:" + os.path.join(args.build, f"play-{name}.spr")]
                       + ([] if args.stock else ["--zip"]) + save
                       + (["--garbage", args.garbage] if args.garbage else []),
                       capture_output=True, text=True)
    stubs = sorted({ln.split("stub: ")[1] for ln in r.stdout.splitlines() if "stub: " in ln})
    stale = [ln.strip() for ln in r.stdout.splitlines() if "view cache: " in ln or "far memory: " in ln]
    reach = [ln.strip() for ln in r.stdout.splitlines() if ln.startswith("guard: ")]
    short = [ln.split("mouse script cut short")[1].strip() for ln in r.stdout.splitlines()
             if "mouse script cut short" in ln]
    if r.returncode and not reach:
        print(r.stdout[-1500:])
        print(f"PLAY {name}: the IIGS run failed")
        return 1
    if reach:                           # run_game.py --guard: a global array indexed below 0
        print("\n".join(reach))
    c = subprocess.run(PY + [os.path.join(HERE, "compare_state.py"), st, state, "--idle"],
                       capture_output=True, text=True)
    if c.returncode:
        sys.stdout.write(c.stdout)
    import compare_screen
    pointer = None
    if short:                           # the ST stopped with its pointer on the screen: where?
        import keys as key_script
        steps = key_script.parse_mouse(mouse)
        left = int(short[0].split(",")[-1].split()[0])
        if 0 < len(steps) - left:
            pointer = steps[len(steps) - left - 1][1:3]
    lines, differ = compare_screen.compare(st, os.path.join(args.build, f"play-{name}.shr"), state,
                                           os.path.join(args.build, "data"), pointer)
    if differ:
        print("\n".join(lines))
    made, wrong = sprites(st, os.path.join(args.build, f"play-{name}.spr"))
    if wrong:
        print(f"sprite pictures {wrong} do not have the ST's outline")
    unequal, nfiles = saved_files(st_files, gs_files)
    if unequal:
        print(f"{len(unequal)} of {nfiles} SAVEGAME files are not the ST's: " + " ".join(unequal[:12]))
    if stale:                           # the program's own checks: src/engine/viewcache.c, every
                                        # pass; far memory taken during play (src/engine/kbd.c)
        print("\n".join(stale))
    ok = c.returncode == 0 and not differ and not wrong and not unequal and not stale and not reach
    print(f"PLAY {name} [{'@' + at + ' ' if at else ''}{keys}{' | ' + mouse if mouse else ''}]: "
          + ("PASS" if ok else "FAIL")
          + (f"  ({len(made)} sprite pictures)" if made else "")
          + (f"  (mouse script cut short {short[0]})" if short else "")
          + (f"  (stubs reached: {', '.join(stubs)})" if stubs else ""))
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("name", nargs="?")
    ap.add_argument("keys", nargs="?")
    ap.add_argument("--all", metavar="FILE")
    ap.add_argument("--jobs", type=int, default=1, metavar="N",
                    help="with --all: N scripts at a time (each is a Hatari run, then a MAME run)")
    ap.add_argument("--at", metavar="X,Y,Z", help="start with the party here, not in combat")
    ap.add_argument("--from", dest="start", metavar="DIR",
                    help="start both from the saved game in DIR (OBJLIST and the object files): the "
                         "files another script left (BUILD/play-NAME.files) after saving, to play on "
                         "from where that one stopped. Not with --at")
    ap.add_argument("--seed", default="0x1235")
    ap.add_argument("--build", default=os.path.join(ROOT, "build"))
    ap.add_argument("--seconds", default="1500")
    ap.add_argument("--keep-st", action="store_true", help="reuse the ST snapshot if it is there")
    ap.add_argument("--stock", action="store_true", help="the IIGS at 2.8 MHz, not 16")
    ap.add_argument("--garbage", metavar="SEED",
                    help="the IIGS's RAM full of pseudo-random bytes at power-on, as on a real one")
    args = ap.parse_args()
    if args.all:
        scripts = []
        for ln in open(args.all):
            if ":" in ln and not ln.startswith("#"):
                head, keys = ln.split(":", 1)
                name, _, at = head.partition("@")
                scripts.append((name.strip(), keys.strip(), at.strip() or None))
    elif args.name and args.keys:
        scripts = [(args.name, args.keys, args.at)]
    else:
        ap.error("give NAME and KEYS, or --all FILE")
    if args.jobs > 1 and len(scripts) > 1:
        # Each script in a process of its own, a few at a time: they share
        # nothing but the build they read. Printed as they finish.
        import concurrent.futures

        def one(script):
            name, keys, at = script
            cmd = PY + [os.path.abspath(__file__), name, keys, "--seed", args.seed, "--build", args.build,
                        "--seconds", args.seconds] + (["--at", at] if at else []) \
                + (["--from", args.start] if args.start else []) \
                + (["--keep-st"] if args.keep_st else []) + (["--stock"] if args.stock else []) \
                + (["--garbage", args.garbage] if args.garbage else [])
            r = subprocess.run(cmd, capture_output=True, text=True)
            return name, r.returncode, r.stdout + r.stderr

        failed = []
        with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
            for name, code, out in pool.map(one, scripts):
                sys.stdout.write(out)
                sys.stdout.flush()
                if code:
                    failed.append(name)
    else:
        failed = [name for name, keys, at in scripts if play(args, name, keys, at)]
    if len(scripts) > 1:
        print(f"PLAY: {len(scripts) - len(failed)} of {len(scripts)} scripts agree"
              + (f"; not {', '.join(failed)}" if failed else ""))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
