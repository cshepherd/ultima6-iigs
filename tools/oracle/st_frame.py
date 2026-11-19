#!/usr/bin/env python3
"""The original game as the reference: run GAME.PRG in Hatari, take a
snapshot, and compare with it.

    st_frame.py capture OUT [--data EXTRACTED] [--stage N] [--seed N] [--keys SCRIPT]
                            [--mouse STEPS]
                            [--savegame DIR] [--files DIR] [--trace-rand FILE]
                            [--vbls N] [--limit N]
    st_frame.py compare OUT --view VIEW.raw
    st_frame.py shores OUT --data STAGED
    st_frame.py info    OUT

capture: GAME.PRG and its files go in a GEMDOS drive folder with RUN.PRG
(tools/oracle/run.s), a launcher that starts the game as the ST loader
does. Hatari (EmuTOS, a 2 MB ST, no sound, as fast as it will go) runs it
twice. The first run stops after N vertical blanks (default 4000: the game
has long since drawn its screen and is waiting for a command) only to
learn where the game's code was loaded. The second stops at the point
--stage names and saves
    OUT/st.ram         all 2 MB of RAM
    OUT/st.io          $FF8200-$FF825F: the video base and the palette
    OUT/st_screen.raw  the screen as 320x200 colour numbers
    OUT/st_screen.png  the same, to look at
Stages, the same as the IIGS program's (src/game/seg_0903.c GameMain):
    0  at rest: the game has asked for a key and found none four times
       (text+0x363c2), so any key script is used up and what it started
       is over, and DrawMapArea has then just copied the map view to the
       screen (text+0x1318, before it shows the mouse pointer again): the
       screen is exactly what the game's variables say. --limit: how many
       vertical blanks to wait for that
    1  in main, the saved game loaded (text+0x31a2e)
    2  in main, ready for the first command (text+0x31a68)
--seed: the game seeds its random numbers from the clock; with a seed,
OSI_randomize's argument is replaced by it (a breakpoint at text+0x352
sets D0), so that the run can be repeated, here and on the IIGS.
--keys (stage 0): a key script (tools/oracle/keys.py) written into the
game's key ring buffer as it reaches stage 2's point, before it asks for
its first key; the snapshot is then of the game idle again after obeying
them, and capture fails if any is left unread.
--mouse (stage 0): a mouse script (keys.py parse_mouse), "N:X,Y,B ...":
on the N-th time the game's input loop reads the mouse (text+0x4f1a) its
position and buttons are set, as if the keyboard processor had reported
them; the game is not taken to be at rest before the last step, unless
it has asked for a key 400 times in vain: some clicks leave it waiting
for a key where the script's count does not go on.
--savegame DIR: the files in DIR replace those of the same name in the
game's SAVEGAME folder (tools/oracle/savegame.py).
--files DIR: the SAVEGAME folder as the game left it is copied to DIR.
--trace-rand FILE: Hatari's debugger prints the stack at every call of
OSI_rand (text+0x32a) into FILE: who asked, and for what range
(tools/oracle/rand_trace.py reads it).
Nothing is typed and the mouse is not moved. The palette registers are
checked against u6st.PALETTE (a plain ST keeps the top 3 bits of each
channel).

compare: the 160x160 map window of the ST's screen against VIEW.raw, a
176x176 rendering of the same view buffers (tools/u6/scene.py render
--st-ram OUT). Every pixel must match.

Other tools read the snapshot through Snapshot (scene.py --st-ram): the
game's variables are at its text base, found by a string in its code, plus
their offsets in ../ultimavi-decomp (symbols/GAME*.csv).

Needs hatari and m68k-elf binutils (as, objcopy).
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
import u6st  # noqa: E402

RAM_BYTES = 0x200000
SIG_OFFSET, SIG = 0x3238E, b"maptiles.ega\0objtiles.ega\0"     # in the tile loader's code

# Offsets from GAME.PRG's text start (../ultimavi-decomp/symbols).
OBJ_11X11, D_E5E0, TILE_11X11, D_D5DC = 0x3FB00, 0x3FB79, 0x3FC7A, 0x3FD6C
TILE_PTRS = 0x3AE3E                       # 2048 pointers to tile records
OBJ_BASE, MAP_BASE = 0x3AE28, 0x323D0     # where OBJTILES and MAPTILES were read to
ANIM_FRAME = 0x3D8DE                      # the overlay frame, 0-7
VIEW_SHOWN = 0x1318                       # DrawMapArea, just after the copy to the screen
STAGE_PC = {1: 0x31A2E, 2: 0x31A68}       # main: game loaded; ready for a command
RAND = 0x32A                              # OSI_rand: return address, then lo and hi, on the stack
RANDOMIZE = 0x352                         # OSI_randomize: the seed arrives in D0
KBD_READ, KBD_WRITE, KBD_RING = 0x3D9BC, 0x3D9BD, 0x475DE   # ring buffer: 2 index bytes, 100 words
MOUSE_STUCK = 400                         # empty key polls after which a mouse script is given up
MOUSE_INPUT = 0x4F1A                      # CON_waitInput's call to read the mouse, once a round
MOUSE_RAW_X, MOUSE_RAW_Y, MOUSE_RAW_BUTTONS = 0x3703C, 0x3703E, 0x475CC   # words; buttons: 2 left, 1 right
IDLE_POLL = 0x363C2                       # in the key routine: no key waiting, about to say so
KBD_DRAIN_BRANCH = 0x363A8                # beq.s over "take every key, keep the last" (keys.py)


def tos_image():
    for root in ("/opt/homebrew/share/hatari", "/usr/local/share/hatari", "/usr/share/hatari"):
        if os.path.isfile(os.path.join(root, "tos.img")):
            return os.path.join(root, "tos.img")
    cellar = "/opt/homebrew/Cellar/hatari"
    if os.path.isdir(cellar):
        for v in sorted(os.listdir(cellar), reverse=True):
            p = os.path.join(cellar, v, "share/hatari/tos.img")
            if os.path.isfile(p):
                return p
    sys.exit("st_frame: no EmuTOS image (tos.img) found; set TOS_IMAGE")


def launcher(work):
    """RUN.PRG's bytes."""
    obj, raw = os.path.join(work, "run.o"), os.path.join(work, "run.bin")
    for cmd in (["m68k-elf-as", "-m68000", os.path.join(HERE, "run.s"), "-o", obj],
                ["m68k-elf-objcopy", "-O", "binary", obj, raw]):
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            sys.exit(f"st_frame: {' '.join(cmd)}:\n{r.stderr}")
    text = open(raw, "rb").read()
    # GEMDOS header: magic, text, data, bss, symbols, 0, flags, "no relocation"
    return struct.pack(">HIIIIIIH", 0x601A, len(text), 0, 0, 0, 0, 0, 1) + text


def chunky(screen):
    """An ST low-resolution screen (32,000 bytes) as 320x200 colour numbers."""
    out = bytearray(320 * 200)
    for y in range(200):
        for g in range(20):
            at = y * 160 + g * 8
            w = [screen[at + 2 * p] << 8 | screen[at + 2 * p + 1] for p in range(4)]
            for x in range(16):
                c = 0
                for p in range(4):
                    c |= (w[p] >> (15 - x) & 1) << p
                out[y * 320 + g * 16 + x] = c
    return out


class Snapshot:
    def __init__(self, folder):
        self.ram = open(os.path.join(folder, "st.ram"), "rb").read()
        self.io = open(os.path.join(folder, "st.io"), "rb").read()
        at = self.ram.find(SIG)
        if at < 0 or self.ram.find(SIG, at + 1) >= 0:
            sys.exit("st_frame: the game's code is not in the snapshot exactly once")
        self.text = at - SIG_OFFSET

    def bytes(self, offset, n):
        return self.ram[self.text + offset: self.text + offset + n]

    def words(self, offset, n):
        return list(struct.unpack(f">{n}H", self.bytes(offset, 2 * n)))

    def longs(self, offset, n):
        return list(struct.unpack(f">{n}I", self.bytes(offset, 4 * n)))

    def screen(self):
        base = self.io[1] << 16 | self.io[3] << 8
        return chunky(self.ram[base: base + 32000])

    def palette(self):
        return struct.unpack(">16H", self.io[0x40:0x60])

    def view(self):
        """(Tile_11x11, Obj_11x11, D_D5DC, D_E5E0) as scene.py holds a view."""
        return (self.words(TILE_11X11, 121), list(self.bytes(OBJ_11X11, 121)),
                self.words(D_D5DC, 256), list(self.bytes(D_E5E0, 256)))

    def frame(self):
        return self.bytes(ANIM_FRAME, 1)[0] & 7

    def pictures(self, index):
        """{tile: the tile whose picture it shows now}, for every tile that
        GR_4B has pointed elsewhere. index: TILEINDX's 2048 words."""
        obj, mapb = self.longs(OBJ_BASE, 1)[0], self.longs(MAP_BASE, 1)[0]
        home = [obj + v * 16 if v < 0x5FFF else mapb + v - 0x6000 for v in index]
        back = {p: t for t, p in enumerate(home)}
        now = self.longs(TILE_PTRS, u6st.NTILES)
        if any(p not in back for p in now):
            sys.exit("st_frame: a tile pointer in the snapshot is no tile's record")
        return {t: back[p] for t, p in enumerate(now) if back[p] != t}


def hatari(hd, condition, saves, vbls, seed_at=None, seed=0, pokes=None, protect=True, then=None,
           trace=None, defer=False):
    """Run the game until the debugger condition holds (and after it, if
    given, the condition `then`), then save the (file, address, length)
    ranges and quit. seed_at: the address of OSI_randomize, where D0 is
    set to seed on the way. pokes: (address reached, [(address, bytes)]):
    memory written on the way. protect: the game cannot write to its disk.
    vbls: when to give up. trace: (address, file): the stack is dumped at
    every arrival at the address, and all Hatari printed goes to the file.
    defer: the breakpoint for `condition` is not set at the start: the
    caller's pokes set it when the time has come (it runs then.ini, in the
    folder beside hd)."""
    work = os.path.dirname(hd)
    hit, start = os.path.join(work, "hit.ini"), os.path.join(work, "start.ini")
    for f, _, _ in saves:
        if os.path.exists(f):
            os.remove(f)
    open(hit, "w").write("".join(f"savebin {f} ${a:x} ${n:x}\n" for f, a, n in saves) + "quit 0\n")
    if then:
        second = os.path.join(work, "then.ini")
        open(second, "w").write(f"b {then} :once :file {hit}\n")
        lines = [] if defer else [f"b {condition} :once :file {second}\n"]
    else:
        lines = [f"b {condition} :once :file {hit}\n"]
    if seed_at is not None:
        setd0 = os.path.join(work, "seed.ini")
        open(setd0, "w").write(f"r d0=${seed:x}\n")
        lines.insert(0, f"b pc = ${seed_at:x} :once :trace :file {setd0}\n")
    if pokes:
        at, writes, more = pokes
        poke = os.path.join(work, "poke.ini")
        open(poke, "w").write("".join(
            f"w ${a + i:x} " + " ".join(f"${v:02x}" for v in data[i:i + 16]) + "\n"
            for a, data in writes for i in range(0, len(data), 16)) + more)
        lines.insert(0, f"b pc = ${at:x} :once :trace :file {poke}\n")
    if trace:
        randini = os.path.join(work, "trace.ini")
        open(randini, "w").write("m a7\n")
        lines.insert(0, f"b pc = ${trace[0]:x} :trace :quiet :file {randini}\n")
    if os.environ.get("ST_FRAME_DEBUG"):    # for digging: a file of debugger commands, run first
        lines.insert(0, open(os.environ["ST_FRAME_DEBUG"]).read())
    open(start, "w").write("".join(lines))
    cmd = ["hatari", "--tos", os.environ.get("TOS_IMAGE") or tos_image(), "--machine", "st",
           "--memsize", "2", "--monitor", "rgb", "--sound", "off", "--fast-forward", "yes",
           "--fast-boot", "yes", "--log-level", "error", "--harddrive", hd,
           "--protect-hd", "on" if protect else "off",
           "--parse", start, "--run-vbls", str(vbls), os.path.join(hd, "RUN.PRG")]
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy")
    r = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL, env=env)
    if trace:
        open(trace[1], "w").write(r.stdout + r.stderr)
    if not all(os.path.exists(f) for f, _, _ in saves):
        sys.exit(f"st_frame: hatari never reached \"{condition}\":\n" + (r.stdout + r.stderr)[-2000:])


def capture(args):
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    work = tempfile.mkdtemp(prefix="u6st")
    try:
        hd = os.path.join(work, "hd")
        os.makedirs(hd)
        for d in ("disk2", "disk3", "disk4"):
            shutil.copytree(os.path.join(args.data, d), hd, dirs_exist_ok=True)
        open(os.path.join(hd, "RUN.PRG"), "wb").write(launcher(work))
        if args.savegame:
            for name in os.listdir(args.savegame):
                shutil.copyfile(os.path.join(args.savegame, name), os.path.join(hd, "SAVEGAME", name))
        ram, io = os.path.join(out, "st.ram"), os.path.join(out, "st.io")
        saves = [(ram, 0, RAM_BYTES), (io, 0xFF8200, 0x60)]
        hatari(hd, f"VBL = {args.vbls}", saves, args.vbls + 2000)
        text = Snapshot(out).text
        then = None
        if args.stage:
            condition = f"pc = ${text + STAGE_PC[args.stage]:x}"
        else:
            # At rest: the game has asked for a key and found none for the
            # fourth time (so every key of a script is used up, and what
            # the last one started is over), and then finished a redraw.
            condition = f"pc = ${text + IDLE_POLL:x} :4"
            then = f"pc = ${text + VIEW_SHOWN:x}"
        pokes = None
        steps = []
        if args.mouse:
            import keys as key_script
            steps = key_script.parse_mouse(args.mouse)
        seed_file = os.path.join(out, "st_seed_idle.bin")
        if os.path.exists(seed_file):
            os.remove(seed_file)
        if not args.stage:
            # As the game gets to its loop: the keys into its buffer, and a
            # breakpoint for the first time it finds none waiting, to keep
            # the random seed as it is then (after the script, before the
            # idle animation draws numbers of its own).
            first = os.path.join(work, "first.ini")
            open(first, "w").write(f"savebin {seed_file} ${text + 0x304:x} 4\n")
            at_rest = (f"b pc = ${text + IDLE_POLL:x} :once :trace :file {first}\n"
                       f"b {condition} :once :file {os.path.join(work, 'then.ini')}\n")
            if args.at_vbl:
                # To see where a run is that never comes to rest: the
                # snapshot at that vertical blank, wherever the game is.
                at_rest = (f"b pc = ${text + IDLE_POLL:x} :once :trace :file {first}\n"
                           f"b VBL = {args.at_vbl} :once :file {os.path.join(work, 'hit.ini')}\n")
            # A mouse script: each step is a breakpoint at the input loop's
            # mouse call, on its N-th arrival, that writes the mouse's
            # position and buttons where the keyboard processor's packets
            # would have. The game is not at rest before the last one.
            arm = "" if steps else at_rest
            if steps:
                # A click can leave the game waiting for a key in some other
                # loop, where it never reads the mouse as the script counts
                # it: the MOUSE_STUCK-th empty key poll ends the run, whatever
                # is left of the script, and the seed of that moment is the
                # one kept (src/engine/kbd.c does the same). The breakpoint
                # that takes the snapshot is set from the one that saves the
                # seed, at the same address: Hatari tries it there and then.
                stuck = os.path.join(work, "stuck.ini")
                open(stuck, "w").write(
                    f"savebin {seed_file} ${text + 0x304:x} 4\n"
                    f"b pc = ${text + IDLE_POLL:x} :once :file {os.path.join(work, 'hit.ini')}\n")
                arm = f"b pc = ${text + IDLE_POLL:x} :{MOUSE_STUCK} :once :trace :file {stuck}\n"
                if args.at_vbl:         # (wherever the game is by then, script done or not)
                    arm += f"b VBL = {args.at_vbl} :once :file {os.path.join(work, 'hit.ini')}\n"
            # (Each step sets the next one's breakpoint: Hatari takes only a
            # few new breakpoints at a time. A breakpoint set while another
            # is being served at the same address is tried there and then,
            # so this arrival is the new one's first: hence the + 1 below.
            # And Hatari refuses a count of 1: that is a breakpoint with none.)
            def count(n):
                return f" :{n}" if n > 1 else ""

            for k, (n, x, y, b) in enumerate(steps):
                step = os.path.join(work, f"mouse{k}.ini")
                raw = (b & 1) << 1 | (b & 2) >> 1
                if k + 1 < len(steps):
                    after = (f"b pc = ${text + MOUSE_INPUT:x}{count(steps[k + 1][0] - n + 1)} :once :trace "
                             f":file {os.path.join(work, f'mouse{k + 1}.ini')}\n")
                else:
                    after = at_rest
                open(step, "w").write(
                    f"w ${text + MOUSE_RAW_X:x} ${x >> 8:02x} ${x & 255:02x}\n"
                    f"w ${text + MOUSE_RAW_Y:x} ${y >> 8:02x} ${y & 255:02x}\n"
                    f"w ${text + MOUSE_RAW_BUTTONS:x} $00 ${raw:02x}\n" + after)
                if k == 0:
                    arm += f"b pc = ${text + MOUSE_INPUT:x}{count(n)} :once :trace :file {step}\n"
            writes = []
            if args.keys:
                import keys as key_script
                codes = key_script.parse(args.keys)
                writes = [(text + KBD_RING, struct.pack(f">{len(codes)}H", *codes)),
                          (text + KBD_READ, bytes([0, len(codes)])),
                          (text + KBD_DRAIN_BRANCH, b"\x60")]     # beq.s -> bra.s
            pokes = (text + STAGE_PC[2], writes, arm)
        # The first run only found where the game loads; this one plays,
        # and the game writes: the objects of the areas it leaves, a save.
        hatari(hd, condition, saves, args.vbls + (6000 if args.stage else args.limit),
               text + RANDOMIZE if args.seed else None, args.seed, pokes, protect=False, then=then,
               trace=(text + RAND, args.trace_rand) if args.trace_rand else None,
               defer=not args.stage)
        if args.files:
            shutil.rmtree(args.files, ignore_errors=True)
            shutil.copytree(os.path.join(hd, "SAVEGAME"), args.files)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    if args.keys and Snapshot(out).bytes(KBD_DRAIN_BRANCH, 1) != b"\x60":
        sys.exit("st_frame: the key routine was not patched")
    snap = Snapshot(out)
    if snap.text != text:
        sys.exit("st_frame: the game loaded at a different address the second time")
    screen = snap.screen()
    open(os.path.join(out, "st_screen.raw"), "wb").write(screen)
    rgb = [bytes(u6st.rgb(c)) for c in u6st.PALETTE]
    rows = [b"".join(rgb[c] for c in screen[y * 320:(y + 1) * 320]) for y in range(200)]
    open(os.path.join(out, "st_screen.png"), "wb").write(u6st.png(320, 200, rows))
    want = tuple((c >> 1) & 0x777 for c in u6st.PALETTE)
    got = tuple(c & 0x777 for c in snap.palette())
    if args.keys:
        rd, wr = snap.bytes(KBD_READ, 2)
        if rd != wr:
            sys.exit(f"st_frame: the game has read {rd} of the {wr} keys")
    seed = struct.unpack(">I", snap.bytes(0x304, 4))[0]
    print(f"st_frame: stage {args.stage}"
          + (f", seeded ${args.seed:04x}" if args.seed else "")
          + f": game text at ${snap.text:06X}, random seed now ${seed:08x}, "
          f"overlay frame {snap.frame()} -> {out}")
    if got != want:
        sys.exit("st_frame: the ST's palette is not u6st.PALETTE's top 3 bits: "
                 + " ".join(f"{c:03x}" for c in got))
    print("st_frame: the ST's palette registers are u6st.PALETTE's top 3 bits")


def compare(args):
    screen = open(os.path.join(args.out, "st_screen.raw"), "rb").read()
    view = open(args.view, "rb").read()
    cells = {}
    for y in range(8, 168):
        for x in range(8, 168):
            if screen[y * 320 + x] != view[y * 176 + x]:
                cells[(x >> 4, y >> 4)] = cells.get((x >> 4, y >> 4), 0) + 1
    total = sum(cells.values())
    print(f"st_frame: map window, 25,600 pixels: {total} differ from the ST's screen")
    if total:
        print("differing pixels by map cell:")
        for r in range(11):
            print(" ".join(f"{cells.get((c, r), 0):3d}" for c in range(11)))
    print("ORACLE: " + ("PASS" if not total else "FAIL"))
    sys.exit(1 if total else 0)


def shores(args):
    """The shore tiles in the ST's memory against the host's model of
    GR_3F (u6st.Tiles.shore), for the water pictures showing just then."""
    tiles, snap = u6st.Tiles(args.data), Snapshot(args.out)
    pictures = snap.pictures(tiles.index)
    at = snap.longs(MAP_BASE, 1)[0]
    in_memory = snap.ram[at: at + 5 * tiles.plane]
    wrong = []
    for i, water in enumerate(u6st.SHORE_SOURCE):
        if water not in pictures:
            sys.exit(f"st_frame: water tile {water} shows its own picture: GR_4B has not run")
        if bytes(tiles.shore(i, pictures[water]).pix) != bytes(
                tiles.decode(u6st.SHORE_FIRST + i, in_memory).pix):
            wrong.append(u6st.SHORE_FIRST + i)
    print(f"st_frame: water pictures {sorted(set(pictures[w] for w in u6st.SHORE_SOURCE))}: "
          f"{len(u6st.SHORE_SOURCE) - len(wrong)} of {len(u6st.SHORE_SOURCE)} shore tiles in the "
          "ST's memory are as the host makes them")
    print("SHORES: " + ("PASS" if not wrong else f"FAIL (tiles {wrong})"))
    sys.exit(1 if wrong else 0)


def info(args):
    snap = Snapshot(args.out)
    base, head, tiles, nexts = snap.view()
    index = struct.unpack("<2048H", u6st.read(args.data, "TILEINDX.EGA"))
    pics = snap.pictures(index)
    print(f"game text at ${snap.text:06X}; overlay frame {snap.frame()}; "
          f"{sum(1 for h in head if h)} cells with things on them; {len(pics)} tiles showing "
          f"another's picture")
    modes = sorted({t & 0xF800 for t in tiles if t & 0xF800})
    print("drawing modes in the view's list: " + (" ".join(f"${m:04X}" for m in modes) or "none"))


def main():
    default_data = os.path.expanduser("~/Desktop/work/ultimavi-decomp/extracted")
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("capture")
    c.add_argument("out")
    c.add_argument("--data", default=default_data, help="the ST disk extraction (disk2..disk4)")
    c.add_argument("--vbls", type=int, default=4000,
                   help="vertical blanks until the game has surely loaded (the first run)")
    c.add_argument("--limit", type=int, default=120000,
                   help="stage 0: give up if the game is not at rest after this many more")
    c.add_argument("--at-vbl", type=int, metavar="N",
                   help="stage 0: take the snapshot at vertical blank N, at rest or not (to look "
                        "at a run that never is)")
    c.add_argument("--stage", type=int, default=0, choices=(0, 1, 2))
    c.add_argument("--seed", type=lambda v: int(v, 0), default=0)
    c.add_argument("--keys", help="a key script (stage 0 only)")
    c.add_argument("--mouse", metavar="STEPS", help="a mouse script (stage 0 only): keys.py parse_mouse")
    c.add_argument("--savegame", metavar="DIR", help="files to put in SAVEGAME first")
    c.add_argument("--files", metavar="DIR", help="copy the game's SAVEGAME folder here afterwards")
    c.add_argument("--trace-rand", metavar="FILE",
                   help="every call of the game's random number routine, for rand_trace.py")
    m = sub.add_parser("compare")
    m.add_argument("out")
    m.add_argument("--view", required=True)
    h = sub.add_parser("shores")
    h.add_argument("out")
    h.add_argument("--data", required=True, help="the staged game files (build/data)")
    i = sub.add_parser("info")
    i.add_argument("out")
    i.add_argument("--data", default=default_data)
    args = ap.parse_args()
    {"capture": capture, "compare": compare, "shores": shores, "info": info}[args.cmd](args)


if __name__ == "__main__":
    main()
