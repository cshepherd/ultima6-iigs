#!/usr/bin/env python3
"""The original's introduction program (U.PRG: the opening scenes, the
main menu, character creation) in Hatari, given keys at chosen moments
and stopped there for a picture.

    st_intro.py capture OUT [--data EXTRACTED] [--seed N] [--vbls N]
                            [--savegame DIR] --script "N:KEY N:KEY ..."

U.PRG asks whether a key is waiting in one place, KBD_hasKey (text+
0x112ce): once for every frame of its animations, and round and round
while it waits. That count is the program's clock here, as PollInput's is
the ending's (st_ending.py): a step "N:KEY" lets KBD_hasKey be asked N - 1
times more with nothing to tell, and at the N-th asking takes a picture of
the screen and puts KEY into the keyboard's buffer, so that the answer is
yes and the program reads that key. The port's introduction counts the
same askings and is given the same script (tools/oracle/intro_test.py).

KEY is a key as tools/oracle/keys.py names them (return, esc, space, up,
a letter, 0x1b ...): the word the ST's keyboard routine would have put in
the buffer. "N:@X,Y,B" instead moves the mouse there with buttons B (1
left, 2 right) and gives no key; "N:-" only takes the picture.

Its random numbers (sparkles, the order of the gypsy's questions) start
from the clock: SeedRand15 (text+0xcdcc) is given --seed instead (default
0x1235). Its mouse pointer is kept off the pictures (MouseShow is made to
do nothing) unless --pointer asks for it, and the clock on the wall of its
first scene, which shows the time of day, is not drawn.

--savegame DIR: the SAVEGAME folder the program finds (character creation
writes the new character into its OBJLIST); OUT/OBJLIST is that file as
the program left it, when it has changed.

OUT/NN.raw is picture NN, 64,000 colour numbers; NN.pal its 16 colours
(big-endian words as the ST's registers hold them); NN.png the same to
look at.

Needs hatari and m68k-elf binutils, as st_frame.py.
"""
import argparse
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "u6"))
import keys as key_script  # noqa: E402
import st_ending  # noqa: E402
import st_frame  # noqa: E402
import u6st  # noqa: E402

SHA256 = "93d9d9de5af1b22e5e86039eeacdc21d9b62892de54a06945d0948c3ccdf0e80"   # U.PRG, 99,456 bytes
HAS_KEY, HAS_KEY_END = 0x112CE, 0x11314   # KBD_hasKey, and KBD_get after it: no address in them
SEED = 0xCDCC                             # SeedRand15: the seed arrives in D0
MOUSE_SHOW = 0xCE0C                       # MouseShow: made to do nothing (--pointer leaves it)
CLOCK = 0x18BE                            # the first scene's clock, which shows the time of day: taken away
EXIT = 0x0FE0                             # exit: the program is leaving
IDLE = 400                                # askings after the last step that mean "waiting" (stage.h SG_IDLE)
KBD_READ, KBD_WRITE, KBD_RING = 0x17898, 0x17899, 0x1B616   # the buffer: two index bytes, 100 words
MOUSE_X, MOUSE_Y, MOUSE_BUTTONS = 0x118F8, 0x118FA, 0x1B604
RAM_BYTES = st_frame.RAM_BYTES


def launcher(work):
    """st_frame's RUN.PRG with U.PRG's name and argument in it."""
    b = bytearray(st_frame.launcher(work))
    for old, new in ((b"GAME.PRG\0", b"U.PRG\0\0\0\0"), (b"\x09JJS 0 0 0\0", b"\x03JJS\0\0\0\0\0\0\0")):
        at = b.find(old)
        if at < 0:
            sys.exit("st_intro: run.s is not what this expects")
        b[at:at + len(old)] = new
    return bytes(b)


def parse(script):
    """[(polls, key word or None, mouse (x, y, buttons) or None)]."""
    steps = []
    for item in script.split():
        n, _, what = item.partition(":")
        if what == "-" or what == "":
            steps.append((int(n), None, None))
        elif what[0] == "@":
            x, y, b = (int(v, 0) for v in what[1:].split(","))
            steps.append((int(n), None, (x, y, b)))
        else:
            steps.append((int(n), key_script.parse(what)[0], None))
    return steps


def capture(args):
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    for old in os.listdir(out):
        if old[:2].isdigit() or old == "OBJLIST":
            os.remove(os.path.join(out, old))
    steps = parse(args.script)
    prg = open(u6st.find(args.data, "U.PRG"), "rb").read()
    work = tempfile.mkdtemp(prefix="u6intro")
    try:
        hd = os.path.join(work, "hd")
        os.makedirs(hd)
        for d in ("disk1", "disk2", "disk3", "disk4"):
            if os.path.isdir(os.path.join(args.data, d)):
                # (not disk 1's AUTO folder: what is in it runs at start-up and waits for a key)
                shutil.copytree(os.path.join(args.data, d), hd, dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns("AUTO"))
        if args.savegame:
            for name in os.listdir(args.savegame):
                shutil.copyfile(os.path.join(args.savegame, name),
                                os.path.join(hd, "SAVEGAME", name.split("#")[0]))
        objlist = os.path.join(hd, "SAVEGAME", "OBJLIST")
        before = open(objlist, "rb").read()
        open(os.path.join(hd, "RUN.PRG"), "wb").write(launcher(work))
        # Where is it loaded? One run to see, stopped early.
        first = os.path.join(work, "first.ini")
        ram = os.path.join(work, "first.ram")
        open(first, "w").write(f"b VBL = 600 :once :file {os.path.join(work, 'dump.ini')}\n")
        open(os.path.join(work, "dump.ini"), "w").write(f"savebin {ram} $0 ${RAM_BYTES:x}\nquit 0\n")
        r = st_ending.hatari(hd, first, 2000)
        if not os.path.exists(ram):
            sys.exit("st_intro: hatari did not run U.PRG:\n" + (r.stdout + r.stderr)[-1500:])
        memory = open(ram, "rb").read()
        sig = prg[28 + HAS_KEY:28 + HAS_KEY_END]
        at = memory.find(sig)
        if at < 0 or memory.find(sig, at + 1) >= 0:
            sys.exit("st_intro: U.PRG's code is not in memory exactly once")
        text = at - HAS_KEY

        # Then the real run: a breakpoint at KBD_hasKey for each step, each
        # setting the next one (Hatari takes only a few new breakpoints at a
        # time; one set while another at the same address is being served
        # is tried there and then, hence the + 1; and it refuses a count of
        # 1, which is a breakpoint with none).
        def count(n):
            return f" :{n}" if n > 1 else ""

        quit = os.path.join(work, "quit.ini")
        open(quit, "w").write("quit 0\n")
        given = 0                       # keys put into the buffer so far
        for k, (n, key, mouse) in enumerate(steps):
            step = os.path.join(work, f"step{k}.ini")
            # (the vertical blank counter, for --timing: Hatari prints it)
            do = "e VBL\n" if args.timing else ""
            do += (f"savebin {os.path.join(out, f'{k:02d}.ram')} $0 ${RAM_BYTES:x}\n"
                   f"savebin {os.path.join(out, f'{k:02d}.io')} $ff8200 $60\n")
            if key is not None:
                slot = given % 100
                given += 1
                do += (f"w ${text + KBD_RING + 2 * slot:x} ${key >> 8:02x} ${key & 255:02x}\n"
                       f"w ${text + KBD_WRITE:x} ${given % 100:02x}\n")
            if mouse:
                x, y, b = mouse
                do += (f"w ${text + MOUSE_X:x} ${x >> 8:02x} ${x & 255:02x}\n"
                       f"w ${text + MOUSE_Y:x} ${y >> 8:02x} ${y & 255:02x}\n"
                       f"w ${text + MOUSE_BUTTONS:x} $00 ${b:02x}\n")
            if k + 1 < len(steps):
                do += (f"b pc = ${text + HAS_KEY:x}{count(steps[k + 1][0] + 1)} :once :trace "
                       f":file {os.path.join(work, f'step{k + 1}.ini')}\n")
            elif args.stop:
                do += "quit 0\n"
            else:
                # on by itself until it ends, or has asked IDLE times more
                do += (f"b pc = ${text + EXIT:x} :once :trace :file {quit}\n"
                       f"b pc = ${text + HAS_KEY:x} :{IDLE + 1} :once :trace :file {quit}\n")
            open(step, "w").write(do)
        seed = os.path.join(work, "seed.ini")
        # (and no pointer on the pictures: the port's is the IIGS's own
        # cursor, which is not part of its screen's memory either)
        open(seed, "w").write(f"r d0=${args.seed:x}\n" + f"w ${text + CLOCK:x} $4e $75\n"
                              + ("" if args.pointer else f"w ${text + MOUSE_SHOW:x} $4e $75\n"))
        start = os.path.join(work, "start.ini")
        open(start, "w").write(
            f"b pc = ${text + SEED:x} :once :trace :file {seed}\n"
            f"b pc = ${text + HAS_KEY:x}{count(steps[0][0])} :once :trace "
            f":file {os.path.join(work, 'step0.ini')}\n")
        # (the program writes the saved game's OBJLIST when a character is made)
        r = st_ending.hatari(hd, start, args.vbls, protect=False)
        got = [k for k in range(len(steps)) if os.path.exists(os.path.join(out, f"{k:02d}.ram"))]
        vbls = []
        if args.timing:
            import re
            vbls = [int(m) for m in re.findall(r"> e VBL\s*\n= [^#\n]*#(\d+) \(dec\)", r.stdout + r.stderr)]
            if len(vbls) != len(steps):
                open(os.path.join(out, "hatari.txt"), "w").write(r.stdout + "\n---\n" + r.stderr)
                print(f"st_intro: {len(vbls)} frame counts for {len(steps)} steps (see hatari.txt)")
        if len(got) != len(steps):
            print(f"st_intro: {len(got)} of {len(steps)} pictures before the program ended "
                  f"(or {args.vbls} vertical blanks passed)")
        after = open(objlist, "rb").read()
        if after != before:
            open(os.path.join(out, "OBJLIST"), "wb").write(after)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    sync_50 = True
    for k in got:
        memory = open(os.path.join(out, f"{k:02d}.ram"), "rb").read()
        io = open(os.path.join(out, f"{k:02d}.io"), "rb").read()
        sync_50 = bool(io[0x0A] & 2)
        base = io[1] << 16 | io[3] << 8
        screen = st_frame.chunky(memory[base:base + 32000])
        pal = struct.unpack(">16H", io[0x40:0x60])
        open(os.path.join(out, f"{k:02d}.raw"), "wb").write(screen)
        open(os.path.join(out, f"{k:02d}.pal"), "wb").write(io[0x40:0x60])
        # (the ST's registers hold 3 bits a channel here: a plain ST)
        rgb = [bytes(((c >> 8 & 7) * 36, (c >> 4 & 7) * 36, (c & 7) * 36)) for c in pal]
        rows = [b"".join(rgb[c] for c in screen[y * 320:(y + 1) * 320]) for y in range(200)]
        open(os.path.join(out, f"{k:02d}.png"), "wb").write(u6st.png(320, 200, rows))
        os.remove(os.path.join(out, f"{k:02d}.ram"))
        os.remove(os.path.join(out, f"{k:02d}.io"))
    if args.timing and len(vbls) == len(steps) and got:
        # $FF820A bit 1: 50 frames a second, else 60
        hz = 50 if open(os.path.join(out, "00.pal"), "rb") and sync_50 else 60
        print(f"--- the ST: frames ({hz} a second) a step, and an asking; and as frames of 60 a second")
        total = polls = 0
        for k in range(1, len(steps)):
            frames = vbls[k] - vbls[k - 1]
            total += frames
            polls += steps[k][0]
            print(f"  step {k:2d}: {steps[k][0]:4d} askings, {frames:5d} frames, "
                  f"{frames / steps[k][0]:6.2f} each  ({frames / steps[k][0] * 60 / hz:6.2f})")
        if polls:
            print(f"  all: {polls} askings, {total} frames ({total / hz:.1f} s), {total / polls:.2f} each "
                  f"({total / polls * 60 / hz:.2f})")
    print(f"st_intro: {len(got)} pictures in {out} (U.PRG's code at ${text:06X})")
    return 0 if len(got) == len(steps) else 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("capture")
    c.add_argument("out")
    c.add_argument("--data", default=os.path.join(HERE, "..", "..", "..", "ultimavi-decomp", "extracted"))
    c.add_argument("--seed", type=lambda v: int(v, 0), default=0x1235)
    c.add_argument("--script", required=True)
    c.add_argument("--savegame", help="a SAVEGAME folder for the program to find")
    c.add_argument("--vbls", type=int, default=60000)
    c.add_argument("--stop", action="store_true",
                   help="end the run at the last step (else: when the program ends, or has asked "
                        "400 times more)")
    c.add_argument("--pointer", action="store_true", help="leave the mouse pointer on the pictures")
    c.add_argument("--timing", action="store_true",
                   help="note the ST's vertical blank count at each step (OUT/hatari.txt)")
    args = ap.parse_args()
    sys.exit(capture(args))


if __name__ == "__main__":
    main()
