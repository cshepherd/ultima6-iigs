#!/usr/bin/env python3
"""Boot the game under GS/OS in headless MAME and report what it did.

    run_game.py [--build DIR] [--seed N] [--stage N] [--shot FILE.png]
                [--expect-screen SCREEN.raw [--window X0,Y0,X1,Y1]]
                [--selftest SUMS] [--quit] [--key SECONDS:KEYS]...
                [--dump NAME[:LEN]]... [--far-dump NAME:LEN:FILE]... [--state OUT.json]
                [--seconds N]
                [--profile N] [--ram 8M]

BUILD/sys.po (System 6 with the game as its startup program) boots with a
copy of BUILD/ultima6.po as the second drive. The Loader picks the game's
banks, so its data segment is found by gs_sig, and names from the map
(BUILD/Ultima6.map) are read at their offsets in that bank. u6_state
becomes U6_READY at the game's first idle moment, or at the end of a
start-up stage (src/engine/main.c). --key input starts --wait seconds
after that, and the log, the named variables and the screen are read
--after seconds after the last key (with no keys: at --wait).

--seed, --stage: written to DATA/U6TEST on the volume copy. The seed
starts the game's random numbers (0: from the clock); the stage stops the
start-up at a fixed point (1: saved game loaded; 2: ready for the first
command; 0: play; 3: play, then freeze after a few idle rounds, so that
what is read is not half way through a redraw, checking the map view's
cache at every redraw on the way; 4: the same without the checking, for
timing).
--expect-screen: the screen must equal SCREEN.raw (320x200 colour
numbers, as tools/oracle/st_frame.py writes them) inside --window
(default the map window, 8,8,168,168), and the palette and scan-line
control bytes must be the game's.
--keys: a key script (tools/oracle/keys.py), also in DATA/U6TEST: the game
finds all of it waiting, so it runs the same whatever the machine's speed,
and the same script can be given to the ST (tools/oracle/st_frame.py).
--expect NAME=VALUE, --expect-not: a 16-bit variable of the game must, or
must not, hold a value at the end.
--state: the game's variables named in tools/oracle/state_vars.py, read
from memory (far tables through their pointers), written as JSON for
tools/oracle/compare_state.py.
--selftest: first press T, which runs the program's self-test
(src/engine/selftest.c; only when a stage stopped the start-up): no tile
may draw differently in assembly and in C, and each tile's sums must be
those in SUMS (tools/u6/tiles.py sums). Everything is then read after the
test instead.
--quit: then press a key. The program must shut down without an error
(u6_state U6_DONE), and GS/OS must carry on: with its startup program gone
it puts up its program launcher, a 640-mode desktop.
Exit status 0 only if every check asked for passed.
"""
import argparse
import bisect
import os
import json
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(HERE, "mame"))
sys.path.insert(0, os.path.join(HERE, "u6"))
sys.path.insert(0, os.path.join(ROOT, "tests", "common"))
import mamerun  # noqa: E402
import shr  # noqa: E402
import u6st  # noqa: E402
from cases import read_map  # noqa: E402

SIG = 0x55364753                          # include/gsos.h GS_SIG
READY, TESTED, DONE = 0x5536, 0x7E57, 0x6511     # src/engine/main.c
LOG_SIZE = 4096


def check_screen(raw, expect, window):
    """Problems (strings) comparing the SHR dump with an expected screen."""
    bad = []
    pal = struct.unpack_from("<16H", raw, 0x7E00)
    if tuple(pal) != u6st.PALETTE:
        bad.append("palette 0 is not the game's: " + " ".join(f"{c:03x}" for c in pal))
    if any(raw[0x7D00:0x7DC8]):
        bad.append("a scan line is not 320 mode / palette 0")
    x0, y0, x1, y1 = window
    cells = {}
    for y in range(y0, y1):
        for x in range(x0, x1):
            b = raw[y * 160 + (x >> 1)]
            if (b & 15 if x & 1 else b >> 4) != expect[y * 320 + x]:
                cells[(x >> 4, y >> 4)] = cells.get((x >> 4, y >> 4), 0) + 1
    if cells:
        bad.append(f"{sum(cells.values())} of {(x1 - x0) * (y1 - y0)} pixels in "
                   f"({x0},{y0})-({x1},{y1}) differ from the expected screen")
        print("differing pixels by 16x16 cell:")
        for r in range(y0 >> 4, (y1 + 15) >> 4):
            print(" ".join(f"{cells.get((c, r), 0):3d}" for c in range(x0 >> 4, (x1 + 15) >> 4)))
    return bad


# Keys that MAME's "natural keyboard" cannot type on this machine, pressed
# by name instead: --key 1:<down> or --key 2:"<apple>a".
KEY_FIELDS = {
    "up": (":macadb:KEY3", "Up Arrow"), "down": (":macadb:KEY3", "Down Arrow"),
    "left": (":macadb:KEY3", "Left Arrow"), "right": (":macadb:KEY3", "Right Arrow"),
    "esc": (":macadb:KEY3", "Esc"), "space": (":macadb:KEY3", "Space"),
    "return": (":macadb:KEY2", "Return"), "apple": (":macadb:KEY3", "Command / Open Apple"),
}
KEY_FIELDS.update({f"kp{n}": (":macadb:KEY5", f"Keypad {n}") for n in range(10)})


def key_events(at, keys, trigger):
    """Input events for a --key string: <name> presses a named key for 6
    frames (<apple> holds until the string's end), other text is typed."""
    out, held, i = [], [], 0
    while i < len(keys):
        if keys[i] == "<" and ">" in keys[i:]:
            name = keys[i + 1:keys.index(">", i)]
            i = keys.index(">", i) + 1
            if name not in KEY_FIELDS:
                sys.exit(f"run_game: no key <{name}>; there are {' '.join(sorted(KEY_FIELDS))}")
            port, field = KEY_FIELDS[name]
            out.append({"at": at, "press": field, "port": port, "value": 1, "after": trigger})
            if name == "apple":
                held.append((port, field))
                at += 4
            else:
                out.append({"at": at + 6, "press": field, "port": port, "value": 0, "after": trigger})
                at += 20
        else:
            j = keys.find("<", i)
            j = len(keys) if j < 0 else j
            out.append({"at": at, "coded": keys[i:j], "after": trigger})
            at += 20 * (j - i)
            i = j
    for port, field in held:
        out.append({"at": at, "press": field, "port": port, "value": 0, "after": trigger})
    return out, at


def profile_report(r, syms, most):
    """Print where a run's program counter was, a sample a frame, by
    function (r: mamerun.run's result with profile=True; syms: the
    program's map)."""
    funcs = sorted((a, name) for name, a in syms.items()
                   if not ("_L" in name and name.startswith("_"))
                   and not name.startswith("ozunid_")       # the assembler's own
                   and not name.endswith(("_stkok", "_stkovf")))
    addrs = [a for a, _ in funcs]
    per, total = {}, 0
    for a, count in r.get("profile", {}).items():
        a = int(a, 16)
        # The map's banks are nominal: data $02, then the code segments
        # from $03 in load order. The Loader gives the segments
        # consecutive banks in file order: the first code segment, the
        # data, then the other code segments.
        bank, data = a >> 16, r["bank"]
        if bank == data:
            bank = 0x02
        elif bank == data - 1:
            bank = 0x03
        elif data < bank < data + 30:
            bank = 0x03 + bank - data
        nominal = bank << 16 | a & 0xFFFF
        i = bisect.bisect_right(addrs, nominal) - 1
        name = funcs[i][1] if i >= 0 and nominal >> 16 == funcs[i][0] >> 16 else f"${a:06x}"
        per[name] = per.get(name, 0) + count
        total += count
    print(f"--- profile: {total} samples (1 a frame)")
    for name, count in sorted(per.items(), key=lambda kv: -kv[1])[:most]:
        print(f"{count:6d} {100 * count / max(total, 1):5.1f}%  {name}")


def cadius(*args, cwd=None, missing_ok=False):
    if args[0] == "ADDFILE" and os.path.getsize(args[3]) >= 512 \
            and not any(open(args[3], "rb").read(512)):
        # (tools/cadius_strict.sh says why)
        sys.exit(f"run_game: {args[3]} starts with 512 zero bytes: GS/OS would misread its empty blocks")
    r = subprocess.run(["cadius", *args, "--quiet"], capture_output=True, text=True, cwd=cwd)
    if missing_ok and "Can't get file from Image" in r.stdout:
        return                          # (it was not there: nothing to delete)
    if r.returncode or "Error :" in r.stdout:
        sys.exit(f"run_game: cadius {' '.join(args[:1])} failed:\n" + (r.stdout + r.stderr)[-1500:])


def replace_savegame(volume, folder, work):
    """The files of folder in place of the volume's SAVEGAME files of the
    same names (or beside them: SOUNDPREFS, which only a player makes)."""
    for name in sorted(os.listdir(folder)):
        staged = os.path.join(work, name + "#060000")
        shutil.copyfile(os.path.join(folder, name), staged)
        cadius("DELETEFILE", volume, f"/ULTIMA6/DATA/SAVEGAME/{name}", missing_ok=True)
        cadius("ADDFILE", volume, "/ULTIMA6/DATA/SAVEGAME/", staged)


def extract_savegame(volume, folder, work):
    """The volume's SAVEGAME files into folder, under their plain names."""
    out = os.path.join(work, "files")
    os.makedirs(os.path.join(out, "SAVEGAME"))      # (cadius wants it there already;
    # and it makes an empty copy of the path under the current directory:
    # let that be the work folder)
    cadius("EXTRACTFOLDER", volume, "/ULTIMA6/DATA/SAVEGAME", out + "/", cwd=work)
    shutil.rmtree(folder, ignore_errors=True)
    os.makedirs(folder)
    for root, _, names in os.walk(out):
        for name in names:
            if name != "_FileInformation.txt":
                shutil.copyfile(os.path.join(root, name), os.path.join(folder, name.split("#")[0]))


def add_test_file(volume, seed, stage, codes, work, mouse=(), fail_write=0):
    """DATA/U6TEST on the volume: seed, stage, a count and the key codes,
    a count and the mouse script's steps (time, x, y, buttons), and which
    of the game's writes is to fail (0: none)."""
    path = os.path.join(work, "U6TEST#060000")
    open(path, "wb").write(struct.pack(f"<HHH{len(codes)}H", seed, stage, len(codes), *codes)
                           + struct.pack(f"<H{4 * len(mouse)}H", len(mouse),
                                         *(v for step in mouse for v in step))
                           + struct.pack("<H", fail_write))
    cadius("ADDFILE", volume, "/ULTIMA6/DATA/", path)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", default=os.path.join(ROOT, "build"),
                    help="the build tree: sys.po, ultima6.po and Ultima6.map (default build)")
    ap.add_argument("--image", help="instead of BUILD/sys.po")
    ap.add_argument("--data-volume", help="instead of BUILD/ultima6.po")
    ap.add_argument("--map", help="instead of BUILD/Ultima6.map")
    ap.add_argument("--seconds", type=float, default=420)
    ap.add_argument("--dump", action="append", default=[], metavar="NAME[:LEN]")
    ap.add_argument("--far-dump", action="append", default=[], metavar="NAME:LEN:FILE",
                    help="LEN bytes of the memory the pointer NAME points to, written to FILE "
                         "(empty if the pointer is null)")
    ap.add_argument("--shot", metavar="FILE.png", help="the screen at the end, as PNG (and .shr)")
    ap.add_argument("--key", action="append", default=[], metavar="SECONDS:KEYS",
                    help="type KEYS, SECONDS after --wait; <up> <down> <left> <right> <esc> "
                         "<return> <space> <kp1>..<kp9> press that key, <apple> holds Open-Apple")
    ap.add_argument("--savegame", metavar="DIR",
                    help="files to put in the volume's SAVEGAME folder first "
                         "(tools/oracle/savegame.py)")
    ap.add_argument("--files", metavar="DIR",
                    help="copy the volume's SAVEGAME folder here afterwards")
    ap.add_argument("--keys", metavar="SCRIPT",
                    help="keys the game finds waiting, e.g. down,down,l,return "
                         "(tools/oracle/keys.py); U6_READY then comes after the last")
    ap.add_argument("--wait", type=float, default=0.5, metavar="SECONDS",
                    help="how long after U6_READY keys start, or with no keys everything "
                         "is read (default 0.5)")
    ap.add_argument("--guard", choices=("w", "rw"),
                    help="watch the bank after the data segment's for writes (w), and for reads "
                         "by code elsewhere too (rw, slow): what a negative index into a global "
                         "array does in fcc's code. Each place in the code is listed once, "
                         "and any is a failure")
    ap.add_argument("--garbage", type=lambda v: int(v, 0), metavar="SEED",
                    help="fill RAM with pseudo-random bytes before the system starts: a real "
                         "IIGS does not hand over zeroed memory as MAME does")
    ap.add_argument("--fail-write", type=int, default=0, metavar="N",
                    help="the game's N-th write to a file fails as if the volume were full, "
                         "once (src/platform/iigs/pfile.c)")
    ap.add_argument("--mouse-script", metavar="STEPS",
                    help="a mouse for the game's input loop, \"N:X,Y,B ...\" (tools/oracle/keys.py "
                         "parse_mouse): the same clicks at the same moments as the ST is given")
    ap.add_argument("--mouse", action="append", default=[], metavar="SECONDS:X,Y[:click[=FRAMES]]",
                    help="move the pointer to (X, Y), and click there if asked")
    ap.add_argument("--mouse-frames", type=int, default=900,
                    help="frames a --mouse move is given (a step every 6)")
    ap.add_argument("--sample", action="append", default=[], metavar="NAME|0xADDR:LEN:FRAMES",
                    help="read LEN bytes at a variable or an address once a frame for the last "
                         "FRAMES frames before the end, and print each value seen and how often "
                         "(is the pointer on the screen all the time? 0xE12000 is the screen)")
    ap.add_argument("--after", type=float, default=2, metavar="SECONDS",
                    help="with --key: how long after the last key everything is read")
    ap.add_argument("--seed", type=lambda v: int(v, 0), default=0)
    ap.add_argument("--stage", type=int, default=0)
    ap.add_argument("--wav", metavar="FILE",
                    help="keep the machine's sound from power-on there (MAME's -wavwrite: the speaker "
                         "and the sound chip's eight channels)")
    ap.add_argument("--trace", action="append", default=[], metavar="NAME",
                    help="a 16-bit variable: every frame at which it changed, and to what")
    ap.add_argument("--speech", metavar="VOLUME.hdv",
                    help="the speech's HFS volume as a third disk (on a card in slot 5)")
    ap.add_argument("--speech-card", default="cffa2", choices=("cffa2", "scsi", "hsscsi"),
                    help="slot 5's card for it: the CFFA2 (GS/OS reads only 32 MB of a volume there); "
                         "MAME's SCSI cards give GS/OS no disk (scsi: it does not start; hsscsi: no "
                         "device, with or without Apple's SCSI drivers)")
    ap.add_argument("--music", action="store_true",
                    help="have the music played (a run with a test file is silent otherwise: "
                         "src/engine/main.c TEST_MUSIC)")
    ap.add_argument("--quiet-tunes", action="store_true",
                    help="with --music: every song the silent tune, the player running for the sound "
                         "effects alone (src/engine/main.c TEST_QUIET)")
    ap.add_argument("--expect-screen", metavar="SCREEN.raw")
    ap.add_argument("--window", default="8,8,168,168", metavar="X0,Y0,X1,Y1")
    ap.add_argument("--state", metavar="OUT.json")
    ap.add_argument("--expect", action="append", default=[], metavar="NAME=VALUE",
                    help="the 16-bit variable NAME must hold VALUE at the end")
    ap.add_argument("--expect-not", action="append", default=[], metavar="NAME=VALUE",
                    help="... must not hold VALUE")
    ap.add_argument("--selftest", metavar="SUMS")
    ap.add_argument("--quit", action="store_true")
    ap.add_argument("--profile", type=int, metavar="N", default=0,
                    help="sample the PC every frame; print the N functions with most samples")
    ap.add_argument("--profile-from", type=int, metavar="FRAME", default=0,
                    help="with --profile: only count samples from this frame on "
                         "(the status line gives the frame a run ended at)")
    ap.add_argument("--ram", default="8M", help="MAME -ramsize (2M, 4M, 8M)")
    ap.add_argument("--zip", action="store_true",
                    help="a 16 MHz ZipGS accelerator instead of the stock 2.8 MHz")
    args = ap.parse_args()
    args.image = args.image or os.path.join(args.build, "sys.po")
    args.data_volume = args.data_volume or os.path.join(args.build, "ultima6.po")
    args.map = args.map or os.path.join(args.build, "Ultima6.map")

    syms = read_map(args.map)
    rel = lambda name: mamerun.REL + (syms[name] & 0xFFFF)      # noqa: E731
    far_dumps = []                              # read through a pointer
    dumps = [("log", rel("dbg_log_buf"), LOG_SIZE), ("len", rel("dbg_log_len"), 2),
             ("error", rel("u6_error"), 2), ("shr", 0xE12000, 0x8000)]
    checks = [(e.partition("=")[0], int(e.partition("=")[2], 0), True) for e in args.expect] \
        + [(e.partition("=")[0], int(e.partition("=")[2], 0), False) for e in args.expect_not]
    dumps += [("x_" + name, rel(name), 2) for name, _, _ in checks]
    state_vars = None
    if args.state:
        sys.path.insert(0, os.path.join(HERE, "oracle"))
        import state_vars
        dumps.append(("x_seed_idle", rel("osi_seed_idle"), 4))
    want = []
    for d in args.dump:
        name, _, n = d.partition(":")
        want.append((name, int(n or 2)))
        dumps.append((name, rel(name), int(n or 2)))
    far_files = []
    for d in args.far_dump:
        name, n, path = d.split(":", 2)
        far_dumps.append(("far_" + name, rel(name), int(n, 0)))
        dumps.append(("ptr_" + name, rel(name), 4))
        far_files.append((name, path))
    if args.selftest:
        dumps += [("st_bad", rel("st_bad"), 2), ("st_first", rel("st_first"), 2),
                  ("st_drawn", rel("st_drawn"), 2)]
        far_dumps.append(("st_sum", rel("st_sum"), 4 * u6st.NTILES))
    # Everything is read while the game sits waiting (at U6_READY, or at
    # U6_TESTED after the self-test): once it has quit, its memory is
    # someone else's.
    phase, at_state = ("tested", TESTED) if args.selftest else ("ready", READY)
    inputs = [{"at": 30, "key": "t", "after": "ready"}] if args.selftest else []
    # Keys are typed from --wait seconds after the ready point; everything
    # is read --after seconds after the last of them (or at --wait, with
    # no keys).
    first = max(1, int(args.wait * 60))
    last = first
    for k in args.key:
        t, _, keys = k.partition(":")
        events, end = key_events(first + int(float(t) * 60), keys, phase)
        inputs += events
        last = max(last, end)
    for m in args.mouse:
        t, where, *click = m.split(":")
        x, y = (int(v) for v in where.split(","))
        start = first + int(float(t) * 60)
        # 6 frames a step (mamerun), from wherever the pointer is
        inputs.append({"at": start, "seek": [x, y, rel("mouse_x"), rel("mouse_y")],
                       "frames": args.mouse_frames, "after": phase})
        end = start + args.mouse_frames
        if click:
            # the button down for 30 frames, or for click=N frames (2: let go
            # before the game can have looked twice)
            held = int(click[0].partition("=")[2] or 30)
            inputs += [{"at": end, "button": 1, "after": phase},
                       {"at": end + held, "button": 0, "after": phase}]
            end += held + 10
        last = max(last, end)
    if args.key or args.mouse:
        last += int(args.after * 60)
    samples = []
    for k, sm in enumerate(args.sample):
        what, n, frames = sm.split(":")
        addr = int(what, 0) if what[:2].lower() == "0x" else rel(what)
        samples.append((what, int(frames)))
        inputs += [{"at": last - int(frames) + f, "dump": [f"sample{k}_{f}", addr, int(n, 0)],
                    "after": phase} for f in range(int(frames))]
    inputs += [{"at": last, "dump": list(d), "after": phase} for d in dumps]
    inputs += [{"at": last, "idump": list(d), "after": phase} for d in far_dumps]
    if state_vars:
        inputs += [{"at": last, how: [name, addr, n], "after": phase}
                   for how, name, addr, n in state_vars.dumps(syms, rel)]
    if args.quit:
        inputs.append({"at": last + 30, "key": " ", "after": phase})
    # The end: 2 s after the last input; --quit instead waits for U6_DONE,
    # then lets GS/OS settle for 15 s.
    guard = None
    if args.guard:
        # The bank after the data segment's holds the second code segment
        # (nominal bank $04 in the map): as far as its last symbol.
        top = max((a & 0xFFFF for a in syms.values() if a >> 16 == 0x04), default=0)
        # From the program's first log line on: before that the Loader and
        # the start-up code are writing the segment.
        guard = (0, top, 1 if args.guard == "rw" else 0, rel("dbg_log_len"))
    work = tempfile.mkdtemp(prefix="u6run")
    vol = os.path.join(work, "ultima6.po")      # a copy: the game writes its log there
    shutil.copyfile(args.data_volume, vol)
    if args.savegame:
        replace_savegame(vol, args.savegame, work)
    codes = []
    if args.keys:
        sys.path.insert(0, os.path.join(HERE, "oracle"))
        import keys as key_script
        codes = key_script.parse(args.keys)
    steps = []
    if args.mouse_script:
        sys.path.insert(0, os.path.join(HERE, "oracle"))
        import keys as key_script
        steps = key_script.parse_mouse(args.mouse_script)
    if args.seed or args.stage or codes or steps or args.fail_write or args.music:
        add_test_file(vol, args.seed, args.stage | (0x8000 if args.music else 0)
                      | (0x4000 if args.music and args.quiet_tunes else 0), codes, work, steps,
                      args.fail_write)
    try:
        r = mamerun.run(args.image, [(rel("u6_state"), DONE if args.quit else at_state)],
                        [("state", rel("u6_state"), 2), ("after", 0xE12000, 0x8000),
                         ("endlog", rel("dbg_log_buf"), LOG_SIZE), ("endlen", rel("dbg_log_len"), 2)],
                        args.seconds, 900 if args.quit else last + 120,
                        triggers={"ready": (rel("u6_state"), READY),
                                  "tested": (rel("u6_state"), TESTED)}, inputs=inputs,
                        traces=[("state", rel("u6_state")), ("error", rel("u6_error"))]
                        + [("t_" + name, rel(name)) for name in args.trace], wav=args.wav,
                        image3=args.speech, card3=args.speech_card,
                        bram_in=os.path.join(args.build, "gsos", "slot5.rtc") if args.speech else None,
                        find=(syms["gs_sig"] & 0xFFFF, SIG), card="cffa2", image2=vol,
                        profile=bool(args.profile), ramsize=args.ram, zip=args.zip,
                        garbage=args.garbage, guard=guard,
                        window=(args.profile_from, 10 ** 9) if args.profile_from else None)
        if args.files:
            extract_savegame(vol, args.files, work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if r["status"] == "no-output":
        print(r.get("mame_output", ""))
        sys.exit("run_game: MAME produced no result")
    if "bank" not in r:
        sys.exit(f"run_game: the game's data segment never appeared (status {r['status']}, "
                 f"frame {r['frame']}, PC ${r['regs'].get('PB', 0):02X}:{r['regs'].get('PC', 0):04X})")
    d = {k: bytes.fromhex(v["hex"]) for k, v in r["dumps"].items()}
    states = [v for _, v in r.get("traces", {}).get("state", [])]
    print(f"status {r['status']} at frame {r['frame']}; data segment in bank ${r['bank']:02X}; "
          f"u6_state went {' '.join(f'${s:04X}' for s in states)}")
    if "log" not in d:
        # It never got there: say where it is and what it logged.
        regs = r["regs"]
        print(f"--- stopped at PC ${regs.get('PB', 0):02X}:{regs.get('PC', 0):04X} "
              f"(the map's code banks are nominal: data ${r['bank']:02X} is map $02), "
              f"S ${regs.get('S', 0):04X}, D ${regs.get('D', 0):04X}, DB ${regs.get('DB', 0):02X}")
        if "endlog" in d:
            n = struct.unpack("<H", d["endlen"])[0]
            print("--- log so far")
            sys.stdout.write(d["endlog"][:min(n, LOG_SIZE)].decode("latin1"))
        if args.shot and "after" in d:
            png, _ = shr.render(d["after"])
            open(args.shot, "wb").write(png)
            print(f"screen -> {args.shot}")
        text = [t for t in r.get("text", []) if t.strip() and set(t.strip()) != {"@"}]
        if text:
            print("--- text screen\n" + "\n".join(text))
        sys.exit("run_game: the game never reached " + ("U6_TESTED" if args.selftest else "U6_READY"))
    error = struct.unpack("<H", d["error"])[0]
    n = struct.unpack("<H", d["len"])[0]
    print("--- log")
    sys.stdout.write(d["log"][:n].decode("latin1"))
    for name, size in want:
        b = d[name]
        print(f"{name}: {b.hex()}" + (f" = {int.from_bytes(b, 'little')}" if size <= 4 else ""))
    for name in args.trace:
        print(f"trace {name}: " + " ".join(f"{f}={v}" for f, v in r.get("traces", {}).get("t_" + name, [])))
    if args.profile:
        profile_report(r, syms, args.profile)
    for k, (what, frames) in enumerate(samples):
        seen = {}
        for f in range(frames):
            v = d.get(f"sample{k}_{f}")
            if v is not None:
                seen[v] = seen.get(v, 0) + 1
        print(f"{what}: {len(seen)} values in {sum(seen.values())} frames")
        for v, count in sorted(seen.items(), key=lambda kv: -kv[1])[:6]:
            print(f"  {count:5d}  {v.hex()}")
    if args.shot:
        png, lines640 = shr.render(d["shr"])
        open(args.shot, "wb").write(png)
        open(os.path.splitext(args.shot)[0] + ".shr", "wb").write(d["shr"])
        print(f"screen -> {args.shot}" + (f" ({lines640} lines in 640 mode)" if lines640 else ""))
    bad = []
    if error:
        bad.append(f"the game recorded error ${error:04X}")
    for name, value, equal in checks:
        got = struct.unpack("<H", d["x_" + name])[0]
        print(f"{name} = {got}")
        if (got == value) != equal:
            bad.append(f"{name} is {got}; it must {'be' if equal else 'not be'} {value}")
    if args.expect_screen:
        bad += check_screen(d["shr"], open(args.expect_screen, "rb").read(),
                            tuple(int(v) for v in args.window.split(",")))
    for name, path in far_files:            # (an empty file for a null pointer)
        null = not any(d["ptr_" + name][:3])
        open(path, "wb").write(b"" if null else d["far_" + name])
        print(f"{name} -> {path}" + (" (a null pointer: empty)" if null else ""))
    if args.state:
        state = state_vars.decode(d)
        state["osi_seed_idle"] = [struct.unpack("<I", d["x_seed_idle"])[0]]
        json.dump(state, open(args.state, "w"))
        print(f"state -> {args.state}")
    if args.selftest:
        u16 = lambda name: struct.unpack("<H", d[name])[0]      # noqa: E731
        print(f"--- self-test: {u16('st_drawn')} drawings, {u16('st_bad')} differ between assembly and C")
        if u16("st_bad"):
            bad.append(f"{u16('st_bad')} tile drawings differ between assembly and C "
                       f"(first: tile {u16('st_first')})")
        want_sums = open(args.selftest, "rb").read()
        wrong = [t for t in range(u6st.NTILES) if d["st_sum"][4 * t:4 * t + 4] != want_sums[4 * t:4 * t + 4]]
        print(f"--- self-test: {u6st.NTILES - len(wrong)} of {u6st.NTILES} tiles drawn as the host decodes them")
        if wrong:
            bad.append(f"{len(wrong)} tiles are not drawn as the host decodes them (first: tile {wrong[0]})")
    if args.quit:
        if [s for s in states if s in (READY, DONE)] != [READY, DONE]:
            bad.append("no clean quit: u6_state never became U6_DONE")
        if any(v for _, v in r.get("traces", {}).get("error", [])):
            bad.append("an error was recorded while shutting down")
        scbs = d["after"][0x7D00:0x7DC8]
        if not all(b & 0x80 for b in scbs):
            bad.append("15 s after the quit GS/OS is not showing a 640-mode desktop")
        if args.shot:
            png, _ = shr.render(d["after"])
            after = os.path.splitext(args.shot)[0] + "-after-quit.png"
            open(after, "wb").write(png)
            print(f"screen after the quit -> {after}")
    if r.get("guard"):
        names = sorted((a, n) for n, a in syms.items()
                       if not (n.startswith("_") and "_L" in n) and not n.startswith("ozunid_"))
        addrs = [a for a, _ in names]
        for kind, pc, addr, value, frame in r["guard"]:
            pc = int(pc, 16)
            # (the code's bank, as the profile works it out: see there)
            bank, data = pc >> 16, r["bank"]
            nominal = (0x02 if bank == data else 0x03 if bank == data - 1 else 0x03 + bank - data) << 16 \
                | pc & 0xFFFF
            i = bisect.bisect_right(addrs, nominal) - 1
            where = names[i][1] if i >= 0 and names[i][0] >> 16 == nominal >> 16 else "?"
            offset = int(addr, 16) & 0xFFFF
            j = bisect.bisect_right(addrs, 0x020000 + offset + 0x400) - 1
            near = names[j][1] if j >= 0 and names[j][0] >> 16 == 2 else "?"
            print(f"guard: {'write' if kind == 'w' else 'read'} at ${addr} from ${pc:06x} ({where}), "
                  f"frame {frame}: an index below 0? The data segment has {near} near ${offset:04x}")
        bad.append(f"{len(r['guard'])} places in the code reach into the bank after the data segment")
    for b in bad:
        print("FAIL: " + b)
    print("GAME: " + ("PASS" if not bad else f"FAIL ({len(bad)})"))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
