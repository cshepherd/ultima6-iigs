#!/usr/bin/env python3
"""The original's ending (END.PRG) in Hatari, stopped at chosen moments.

    st_ending.py capture OUT [--data EXTRACTED] [--days D --months M --years Y]
                             [--seed N] --polls N[,N...]

END.PRG is run as the ST loader runs it after the game, with the time the
quest took as its arguments. It asks whether anything was pressed in one
place, PollInput (text+0x127a), over and over: once for every frame of
its animations and round and round while it waits. That count is the
ending's clock here, as the game's key polls are the game's
(play_test.py): --polls 60,200 lets PollInput say "nothing" 59 times,
takes a picture, and has the sixtieth say "a key"; then the same after
200 more; and so on. A picture is the screen the ST is showing then, with
its palette. The port's ending (src/engine/ending.c) counts its own polls
the same way and is given the same list, so the two can be laid side by
side picture by picture (tools/oracle/ending_test.py).

Its random numbers (the stars) start from the clock: SeedRand15
(text+0x21c2) is given --seed instead (default 0x1235).

OUT/NN.raw is picture NN, 64,000 colour numbers; NN.pal its 16 colours
(big-endian words as the ST's registers hold them); NN.png the same to
look at. The last picture is taken when the program is about to leave.

Needs hatari and m68k-elf binutils, as st_frame.py.
"""
import argparse
import os
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "u6"))
import st_frame  # noqa: E402
import u6st  # noqa: E402

POLL_ENTRY, POLL_EXIT = 0x127A, 0x12B0    # PollInput, and its rts: D0 is its answer
SEED = 0x21C2                             # SeedRand15: the seed arrives in D0
RAM_BYTES = st_frame.RAM_BYTES


def launcher(work, days, months, years):
    """st_frame's RUN.PRG with END.PRG's name and arguments in it."""
    b = bytearray(st_frame.launcher(work))
    line = f"JJS {days} {months} {years}".encode()
    old_name, old_line = b"GAME.PRG\0", b"\x09JJS 0 0 0\0"
    if len(line) != 9:
        sys.exit("st_ending: days, months and years of one digit each, please")
    for old, new in ((old_name, b"END.PRG\0\0"), (old_line, bytes([len(line)]) + line + b"\0")):
        at = b.find(old)
        if at < 0:
            sys.exit("st_ending: run.s is not what this expects")
        b[at:at + len(old)] = new
    return bytes(b)


def hatari(hd, script, vbls, protect=True):
    """(protect: the folder that is the ST's hard disk cannot be written to.)"""
    cmd = ["hatari", "--tos", os.environ.get("TOS_IMAGE") or st_frame.tos_image(), "--machine", "st",
           "--memsize", "2", "--monitor", "rgb", "--sound", "off", "--fast-forward", "yes",
           "--fast-boot", "yes", "--log-level", "error", "--harddrive", hd,
           "--protect-hd", "on" if protect else "off",
           "--parse", script, "--run-vbls", str(vbls), os.path.join(hd, "RUN.PRG")]
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    return subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL, env=env)


def capture(args):
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    for old in os.listdir(out):
        if old[:2].isdigit():
            os.remove(os.path.join(out, old))
    polls = [int(p) for p in args.polls.split(",") if p.strip()]
    prg = open(u6st.find(args.data, "END.PRG"), "rb").read()
    work = tempfile.mkdtemp(prefix="u6end")
    try:
        hd = os.path.join(work, "hd")
        os.makedirs(hd)
        for d in ("disk1", "disk2", "disk3", "disk4"):
            if os.path.isdir(os.path.join(args.data, d)):
                # (not disk 1's AUTO folder: what is in it runs at start-up and waits for a key)
                shutil.copytree(os.path.join(args.data, d), hd, dirs_exist_ok=True,
                                ignore=shutil.ignore_patterns("AUTO"))
        open(os.path.join(hd, "RUN.PRG"), "wb").write(launcher(work, args.days, args.months, args.years))
        # Where is it loaded? One run to see, stopped early.
        first = os.path.join(work, "first.ini")
        ram = os.path.join(work, "first.ram")
        open(first, "w").write(f"b VBL = 600 :once :file {os.path.join(work, 'dump.ini')}\n")
        open(os.path.join(work, "dump.ini"), "w").write(f"savebin {ram} $0 ${RAM_BYTES:x}\nquit 0\n")
        r = hatari(hd, first, 2000)
        if not os.path.exists(ram):
            sys.exit("st_ending: hatari did not run END.PRG:\n" + (r.stdout + r.stderr)[-1500:])
        memory = open(ram, "rb").read()
        # (by PollInput's own code, which has no address in it to relocate)
        sig = prg[28 + POLL_ENTRY:28 + POLL_EXIT + 2]
        at = memory.find(sig)
        if at < 0 or memory.find(sig, at + 1) >= 0:
            sys.exit("st_ending: END.PRG's code is not in memory exactly once")
        text = at - POLL_ENTRY
        # Then the real run: a breakpoint at PollInput's exit for each
        # picture, each setting the next one (Hatari takes only a few new
        # breakpoints at a time; one set while another at the same address
        # is being served is tried there and then, hence the + 1; and it
        # refuses a count of 1, which is a breakpoint with none).
        def count(n):
            return f" :{n}" if n > 1 else ""

        def shot(k):
            # (the vertical blank counter first, for --timing: Hatari prints it)
            return (("e VBL\n" if args.timing else "")
                    + f"savebin {os.path.join(out, f'{k:02d}.ram')} $0 ${RAM_BYTES:x}\n"
                    f"savebin {os.path.join(out, f'{k:02d}.io')} $ff8200 $60\n")

        for k, n in enumerate(polls):
            step = os.path.join(work, f"poll{k}.ini")
            if k + 1 < len(polls):
                after = (f"b pc = ${text + POLL_EXIT:x}{count(polls[k + 1] + 1)} :once :trace "
                         f":file {os.path.join(work, f'poll{k + 1}.ini')}\n")
            else:
                after = ""
            open(step, "w").write(shot(k) + "r d0=1\n" + after)
        seed = os.path.join(work, "seed.ini")
        open(seed, "w").write(f"r d0=${args.seed:x}\n")
        start = os.path.join(work, "start.ini")
        open(start, "w").write(
            f"b pc = ${text + SEED:x} :once :trace :file {seed}\n"
            f"b pc = ${text + POLL_EXIT:x}{count(polls[0])} :once :trace :file {os.path.join(work, 'poll0.ini')}\n")
        r = hatari(hd, start, args.vbls)
        got = [k for k in range(len(polls)) if os.path.exists(os.path.join(out, f"{k:02d}.ram"))]
        if args.timing:
            import re
            vbls = [int(m) for m in re.findall(r"> e VBL\s*\n= [^#\n]*#(\d+) \(dec\)", r.stdout + r.stderr)]
            if vbls:
                print("--- the ST: frames a step, and a look at the keyboard")
                total = 0
                for k in range(1, len(vbls)):
                    frames = vbls[k] - vbls[k - 1]
                    total += frames
                    print(f"  step {k:2d}: {polls[k]:4d} askings, {frames:5d} frames, {frames / polls[k]:6.2f} each")
                print(f"  all: {sum(polls[1:len(vbls)])} askings, {total} frames ({total / 60:.1f} s)")
        if len(got) != len(polls):
            print(f"st_ending: {len(got)} of {len(polls)} pictures before the program ended "
                  f"(or {args.vbls} vertical blanks passed)")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for k in got:
        memory = open(os.path.join(out, f"{k:02d}.ram"), "rb").read()
        io = open(os.path.join(out, f"{k:02d}.io"), "rb").read()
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
    print(f"st_ending: {len(got)} pictures in {out} (END.PRG's code at ${text:06X})")
    return 0 if len(got) == len(polls) else 1


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("capture")
    c.add_argument("out")
    c.add_argument("--data", default=os.path.join(HERE, "..", "..", "..", "ultimavi-decomp", "extracted"))
    c.add_argument("--days", type=int, default=3)
    c.add_argument("--months", type=int, default=2)
    c.add_argument("--years", type=int, default=1)
    c.add_argument("--seed", type=lambda v: int(v, 0), default=0x1235)
    c.add_argument("--polls", required=True)
    c.add_argument("--vbls", type=int, default=60000)
    c.add_argument("--timing", action="store_true", help="print how many frames each step took")
    args = ap.parse_args()
    sys.exit(capture(args))


if __name__ == "__main__":
    main()
