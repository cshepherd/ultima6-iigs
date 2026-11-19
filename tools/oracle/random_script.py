#!/usr/bin/env python3
"""Random scripts for play_test.py: cheap, and they find what nobody thought of.

    random_script.py keys SEED [N]          moves and commands
    random_script.py spells SEED [N]        moves, commands and spells of all eight circles
                                            (start with ";book;level=8")
    random_script.py saves SEED             long walks, with the game saved and restored
                                            at random on the way
    random_script.py clicks SEED            16 clicks anywhere, either button
    random_script.py pack SEED              9 things for the Avatar's pack, and keys and
                                            clicks that use, look at, drop and move them
    random_script.py talk DATA N SEED       a talk with person N: a place to stand, and a
                                            dozen of that person's own keywords
    random_script.py people DATA            the people "talk" can reach
    random_script.py buy DATA N SEED        a talk with person N that starts with "buy" (or
                                            "sell"), the Avatar given 200 gold pieces: the
                                            keywords that follow it in the script, and yes,
                                            no and numbers in between
    random_script.py shop DATA N SEED       the same with the clock set to N's working hours
                                            and the party where the schedule puts N then
    random_script.py sellers DATA           the people who buy or sell
    random_script.py wander DATA SEED       anywhere on the surface with room to stand, and a
                                            walk from there in long random strides: swamps,
                                            shores, bridges, fields, whoever lives there
    random_script.py world DATA SEED [TYPE...]
                                            something on the map the Use command knows (or
                                            of the given types), a place to stand below it,
                                            and keys that look at it, use it, try to take
                                            and to move it

Each prints what play_test.py takes: for keys, spells and clicks the script
("KEYS", or " | MOUSE"); for pack two lines, what to add to --at (the
";give=..." list) and the script; for talk, buy, world and wander two
lines, the --at place and the script. DATA is the staged game data (build/data). So:

    play_test.py try1 "$(random_script.py spells 7)" --at "370,418,0;book;level=8"

Nothing is known about what a script will do: that is the point. Both
machines get the same keys and clicks and must end up the same. A script
that parts them is worth keeping (tests/play/scripts.txt has some of each
kind); bisect it by cutting keys off its end.

What these have found so far: the argument order of two random numbers,
a table read at index -1, every object the game creates (AddObj), every
comparison of typed words (docs/PORTING.md).
"""
import os
import random
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "u6"))

MOVES = ["up", "down", "left", "right"]
# the first letters of every spell's words (seg_1944.c), circle by circle
SPELLS = ("IMY WO WJ AJO AF AM IM KL IF IL QL OJ INP IY IZ OPY IJ EP AJ AY AS AG PF VL AP AVZ VZ "
          "VWY IS AXC OY KX AVM IFG VM IW VAJO ING IZG RH ISG VPF KBX SL OG AXP PY ASL KMC WY AXE "
          "IQX VQ FH KDY VIS AO NH IQY IDP VOG IOY GH QC VRP IC VAS VSL KOX POW VCBM CH VAL VAXE "
          "VC IMC VRX").split()
# things worth having in a pack: TYPE[/FRAME][.QUALITY][*QUANTITY] (savegame.py give=).
# (No telescope, $9A: used from a pack and then not given a direction it
# leaves the map at the corner of the world, and neither game comes back.)
THINGS = (["0x5a*3", "0x57", "0xdf", "0x5d", "0x3f*2", "0x40.1", "0x4d*2", "0x53*3", "0x4f", "0x50",
           "0x9d", "0x9e", "0x99", "0x108", "0x68", "0x67", "0x95", "0xd4", "0x73", "0x74", "0x80*2",
           "0x3e", "0x100", "0x101", "0x102", "0x9b", "0x5b", "0x5c", "0x4a", "0xb2", "0x7a",
           "0x52", "0x51", "0x9f", "0xa9", "0x61", "0x10e", "0x97.3", "0x49/1", "0x49/3"]
          + [f"0x113/{f}" for f in range(8)] + [f"0x98.{q}" for q in (0, 5, 17, 20, 33, 48, 64, 80)])


# the object types the Use command has a case for (seg_27a1.c), and some more
USABLE = [0x3E, 0x3F, 0x40, 0x49, 0x4D, 0x4E, 0x57, 0x5A, 0x5D, 0x5F, 0x60, 0x61, 0x62, 0x67, 0x68, 0x73,
          0x74, 0x75, 0x7A, 0x80, 0x81, 0x82, 0x83, 0x84, 0x85, 0x87, 0x91, 0x99, 0x9A, 0x9B, 0x9C, 0x9D,
          0x9E, 0xA4, 0xA9, 0xAE, 0xB4, 0xB5, 0xB6, 0xB8, 0xBA, 0xC0, 0xCE, 0xD1, 0xD2, 0xD4, 0xDD, 0xDF,
          0xEA, 0xEC, 0xF2, 0xF3, 0xF4, 0xF5, 0xF6, 0xF7, 0xF8, 0xF9, 0xFD, 0x108, 0x109, 0x10C, 0x10E,
          0x113, 0x116, 0x118, 0x120, 0x129, 0x12A, 0x12B, 0x12C, 0x131, 0x139, 0x14E, 0x19C, 0x19E, 0x19F,
          0x1A3, 0x1A4, 0x1A7, 0x1AC, 0x1AE, 0x1AF,
          0x5E, 0x7B, 0x97, 0x98, 0x9F, 0xA2, 0xA3, 0xB0, 0xB2, 0xBC, 0xC7, 0xDB, 0xE9, 0xEB, 0xFC, 0x10D,
          0x136, 0x14B, 0x14C, 0x14D, 0xFF]


def keys(seed, n=58):
    random.seed(seed)
    commands = ["a", "g", "l", "u", "t", "m", "d", "space", "return", "esc", "b", "1", "2", "3", "4",
                "0", "tab", "0x13b", "0x13c", "0x13d", "0x13e"]
    out = []
    while len(out) < n:
        r = random.random()
        if r < 0.55:
            out.append(random.choice(MOVES))
        elif r < 0.9:
            out.append(random.choice(commands))
            if random.random() < 0.7:
                out.append(random.choice(MOVES))
        else:
            out.append(random.choice(["return", "esc", "space"]))
    return ",".join(out[:n])


def spells(seed, n=58):
    random.seed(seed)
    commands = ["a", "g", "l", "u", "t", "m", "d", "space", "b"]
    out = []
    while len(out) < n:
        r = random.random()
        if r < 0.25:
            out.append(random.choice(MOVES))
        elif r < 0.82:
            cast = ["c"] + [c.lower() for c in random.choice(SPELLS)] + ["return"]
            k = random.random()
            if k < 0.5:
                cast += [random.choice(MOVES), "return"]
            elif k < 0.8:
                cast += ["return"]
            if len(out) + len(cast) > n:
                break
            out += cast
        else:
            out.append(random.choice(commands))
            if random.random() < 0.7:
                out.append(random.choice(MOVES))
            if random.random() < 0.3:
                out.append("return")
    return ",".join((out + ["space"] * n)[:n])


def saves(seed, n=94):
    """Walks long enough to change areas, the odd command, and Ctrl-S, Y
    or Ctrl-R, Y every so often: what is saved, what a restore brings
    back, and the object files the game writes as it goes are all compared."""
    random.seed(seed)
    out = []
    saved = False
    while len(out) < n - 14:
        out += [random.choice(MOVES)] * random.randint(3, 12)
        r = random.random()
        if r < 0.45:
            out += ["0x13", "y"]
            saved = True
        elif r < 0.75 and saved:
            out += ["0x12", "y"]
        elif r < 0.9:
            out += [random.choice(["g", "l", "u", "a", "d", "m"]), random.choice(MOVES)]
    return ",".join(out[:n])


def clicks(seed):
    """Steps "N:X,Y,B": N counts the game's looks at the mouse (keys.py)."""
    random.seed(seed)
    n, out = 1, []
    for _ in range(16):
        n += random.randint(1, 4)
        r = random.random()
        if r < 0.45:                    # the map
            x, y = random.randrange(8, 168), random.randrange(8, 168)
        elif r < 0.65:                  # the row of icons
            x, y = random.randrange(8, 168), random.randrange(176, 192)
        elif r < 0.9:                   # the party, or a pack
            x, y = random.randrange(176, 312), random.randrange(8, 104)
        else:                           # the text
            x, y = random.randrange(176, 312), random.randrange(112, 192)
        button = 2 if random.random() < 0.15 else 1
        out.append(f"{n}:{x},{y},{button}")
        n += random.choice([1, 1, 1, 2, 3])
        out.append(f"{n}:{x},{y},0")
    return " | " + " ".join(out)


def pack(seed):
    """(";give=..." for --at, the script). The pack's cells are 16 pixels,
    four across from x 248 and three down from y 32; a key takes one look
    of the game's at the mouse, a click two."""
    random.seed(seed * 7919 + 13)
    gifts = random.sample(THINGS, 9)
    out, steps, look = ["0x13b"], [], 2

    def key(k):
        nonlocal look
        out.append(k)
        look += 1

    while len(out) < 60 and len(steps) < 60:
        c = random.random()
        if c < 0.82:
            key("u" if c < 0.55 else "l" if c < 0.65 else "d" if c < 0.75 else "m")
        elif c < 0.88:
            key("0x13b")
        else:
            key(random.choice(MOVES) if c < 0.94 else "space")
            continue
        if random.random() < 0.75:
            x = 248 + 16 * random.randrange(4) + random.randrange(2, 14)
            y = 32 + 16 * random.randrange(3) + random.randrange(2, 14)
        else:
            x, y = 16 * random.randrange(3, 8) + 16, 16 * random.randrange(3, 8) + 16
        steps += [f"{look}:{x},{y},1", f"{look + 1}:{x},{y},0"]
        look += 1
        for _ in range(random.choice([0, 1, 1, 2])):
            key(random.choice(MOVES + ["return", "return", "esc", "1", "2"]))
    return "".join(";give=" + g for g in gifts), ",".join(out) + " | " + " ".join(steps)


# ---- conversations ---------------------------------------------------------------

def conversations(data):
    """{person: script bytes} from CONVERSE.A and .B: a table of 32-bit
    offsets, each script LZW-packed behind its length (0: not packed)."""
    import u6st
    out = {}
    for name in ("CONVERSE.A", "CONVERSE.B"):
        d = u6st.read(data, name)
        first = min(o for o in struct.unpack_from("<64I", d, 0) if o)
        offsets = struct.unpack_from(f"<{first // 4}I", d, 0)
        ends = sorted(set(o for o in offsets if o) | {len(d)})
        for o in offsets:
            if o:
                item = d[o:ends[ends.index(o) + 1]]
                try:
                    s = u6st.lzw(item) if struct.unpack_from("<I", item, 0)[0] else item[4:]
                except Exception:
                    continue
                if len(s) > 2 and s[0] == 0xFF:
                    out[s[1]] = s
    return out


def keywords(script):
    """The words a script answers to: after each $EF, separated by commas."""
    out = []
    for m in re.finditer(rb"\xef([ -~]+)", script):
        for w in m.group(1).decode("latin1").lower().split(","):
            w = w.strip()
            if w and w not in out and re.fullmatch(r"[a-z ]+", w):
                out.append(w)
    return out


class People:
    """Where everybody is in the saved game, and where the party can stand
    to talk to them: the four cells below a person on the surface, free."""

    def __init__(self, data):
        import scene
        import u6st
        self.map = scene.World(data)
        self.terrain = u6st.read(data, "TILEFLAG")[:0x800]
        base = struct.unpack(">1024H", u6st.read(data, "BASETILE"))
        objlist = u6st.read(data, "SAVEGAME/OBJLIST")
        self.party = set(objlist[0xFE0:0xFE0 + objlist[0xFF0]])
        self.at = {}
        for i in range(256):
            if objlist[0x400 + 2 * i] << 8 | objlist[0x401 + 2 * i]:
                p = objlist[0x100 + 3 * i: 0x103 + 3 * i]
                self.at[i] = (p[0] | (p[1] & 3) << 8, p[1] >> 2 | (p[2] & 15) << 6, p[2] >> 4)
        self.blocked = {(x, y) for i, (x, y, z) in self.at.items() if z == 0 and i not in self.party}
        self.objects = []               # (type, x, y) of what lies on the surface
        for a in "ABCDEFGH":
            for b in "ABCDEFGH":
                d = u6st.read(data, "SAVEGAME/OBJBLK" + a + b)
                for i in range(struct.unpack_from(">H", d, 0)[0]):
                    r = d[2 + 8 * i: 10 + 8 * i]
                    word = r[4] << 8 | r[5]
                    if r[0] & 0x18 == 0 and r[3] >> 4 == 0:
                        x, y = r[1] | (r[2] & 3) << 8, r[2] >> 2 | (r[3] & 15) << 6
                        self.objects.append((word & 0x3FF, x, y))
                        if self.terrain[(base[word & 0x3FF] + (word >> 10)) & 0x7FF] & 0x0F:
                            self.blocked.add((x, y))
        self.scripts = conversations(data)

    def free(self, x, y):
        return not self.terrain[self.map.tile(x, y, 0)] & 0x0F and (x, y) not in self.blocked

    def stand(self, n):
        """Where the party's leader stands to talk "up" to person n, or None."""
        if n not in self.at or n in self.party or self.at[n][2]:
            return None
        x, y, _ = self.at[n]
        return (x, y + 1) if self.room_below(x, y) else None

    def room_below(self, x, y):
        return all(self.free(x + dx, y + 1 + dy) for dx, dy in ((0, 0), (-1, 0), (1, 0), (0, 1)))

    def world(self, seed, types=()):
        """(--at place, keys) for one thing on the map with room below it."""
        random.seed(seed)
        want = set(types or USABLE)
        found = sorted({(t, x, y) for t, x, y in self.objects if t in want and self.room_below(x, y)})
        if not found:
            sys.exit("random_script: nothing of that kind has room below it")
        t, x, y = random.choice(found)
        after = MOVES + ["return", "return", "space", "esc", "1", "2", "3", "y", "n"]
        out = ["l", "up"]
        for command in ["u", "u"] + random.sample(["u", "g", "m", "l", "d", "t", "a"], 4):
            out += [command, "up"] + [random.choice(after) for _ in range(random.choice([0, 1, 2, 2, 3]))]
        return f"{x},{y + 1},0", ",".join(out + ["space"])

    def wander(self, seed):
        """(--at place, keys): strides of 2 to 9 steps, a look or a pass now and then."""
        random.seed(seed)
        while True:
            x, y = random.randrange(16, 1008), random.randrange(16, 1008)
            if all(self.free(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1, 2)):
                break
        out = []
        while len(out) < 80:
            out += [random.choice(MOVES)] * random.randint(2, 9)
            if random.random() < 0.3:
                out += random.choice([["space"], ["l", random.choice(MOVES)], ["g", random.choice(MOVES)],
                                      ["u", random.choice(MOVES)], ["a", random.choice(MOVES)]])
        return f"{x},{y},0", ",".join(out[:90])

    def schedule(self, data, n):
        """Person n's day: [(hour, activity, x, y, z)]. SCHEDULE is 256
        words (each person's first entry), a count, and 5-byte entries."""
        import u6st
        d = u6st.read(data, "SCHEDULE")
        first = struct.unpack_from(">257H", d + b"\0\0", 0)
        count = struct.unpack_from(">H", d, 512)[0]
        last = min([f for f in first[n + 1:256] if f > first[n]] + [count])
        out = []
        for i in range(first[n], last):
            e = d[514 + 5 * i: 519 + 5 * i]
            out.append((e[0] & 31, e[1], e[2] | (e[3] & 3) << 8, e[3] >> 2 | (e[4] & 15) << 6, e[4] >> 4))
        return out

    def shop(self, data, n, seed):
        """(--at place with gold and the hour, keys): person n at work, by
        the schedule, half an hour into the shift; eight turns for
        everybody to get to where the clock says (not always enough: who is
        in sight walks there), then the talk about buying."""
        random.seed(seed)
        words = keywords(self.scripts[n])
        trade = random.choice([w for w in ("buy", "sell") if w in words] or ["buy"])
        script = self.scripts[n]
        at = script.find(b"\xef" + trade.encode())
        m = re.search(rb"\xa1 \xb2\xd3(.)\x86", script[at:at + 40]) if at >= 0 else None
        day = [e for e in self.schedule(data, n) if e[4] == 0 and self.room_below(e[2], e[3])]
        work = [e for e in day if m and e[1] == m.group(1)[0]] or \
            [e for e in day if 8 <= e[0] <= 17] or day
        if not work:
            sys.exit(f"random_script: person {n} has no place of work with room below it")
        hour, _, x, y, _ = random.choice(work)
        after = [w for w in words[words.index(trade) + 1:] if w not in ("bye", "buy", "sell")][:10] \
            if trade in words else []
        out = ["space"] * 8 + ["t", "up", "return", "space"] + list(trade) + ["return"]
        answers = ["y", "y", "y", "n", "1", "2", "3", "return", "space"]
        while len(out) < 80:
            r = random.random()
            if r < 0.4 and after:
                out += [c if c != " " else "space" for c in random.choice(after)[:6]] + ["return"]
            elif r < 0.9:
                out.append(random.choice(answers))
            else:
                out += list(trade) + ["return"]
        return f"{x},{y + 1},0;give=0x58*200;time={hour}.30", ",".join(out + ["b", "y", "e", "return"])

    def sellers(self):
        return [n for n in sorted(self.scripts) if {"buy", "sell"} & set(keywords(self.scripts[n]))]

    def buy(self, n, seed):
        """(--at place with gold, keys)."""
        place = self.stand(n)
        if not place or n not in self.scripts:
            sys.exit("random_script: no such seller: try one of " + " ".join(map(str, self.sellers())))
        random.seed(seed)
        words = keywords(self.scripts[n])
        trade = random.choice([w for w in ("buy", "sell") if w in words] or ["buy"])
        # what is for sale is asked for by the keywords after "buy" in the script
        after = [w for w in words[words.index(trade) + 1:] if w not in ("bye", "buy", "sell")][:10] \
            if trade in words else []
        out = ["t", "up", "return", "space"] + list(trade) + ["return"]
        answers = ["y", "y", "y", "n", "1", "2", "3", "return", "space"]
        while len(out) < 80:
            r = random.random()
            if r < 0.45 and after:
                out += [c if c != " " else "space" for c in random.choice(after)[:6]] + ["return"]
            elif r < 0.9:
                out.append(random.choice(answers))
            else:
                out += list(trade) + ["return"]
        return f"{place[0]},{place[1]},0;give=0x58*200", ",".join(out + ["b", "y", "e", "return"])

    def reachable(self):
        return [n for n in sorted(self.scripts) if self.stand(n) and len(keywords(self.scripts[n])) >= 3]

    def talk(self, n, seed):
        """(--at place, keys): talk, aim up, confirm; then the keywords."""
        place = self.stand(n)
        if not place or n not in self.scripts:
            sys.exit(f"random_script: nobody to talk to at {n}: try one of "
                     + " ".join(map(str, self.reachable())))
        random.seed(seed)
        words = [k for k in keywords(self.scripts[n]) if k not in ("bye", "b", "by")]
        out = ["t", "up", "return"]
        for k in random.sample(words, min(len(words), 14)):
            word = [c if c != " " else "space" for c in k[:6]]
            if len(out) + len(word) + 5 > 94:
                break
            out += word + ["return"]
        return f"{place[0]},{place[1]},0", ",".join(out + ["b", "y", "e", "return"])


def main():
    a = sys.argv[1:]
    try:
        if a[0] == "keys":
            print(keys(int(a[1]), *map(int, a[2:3])))
        elif a[0] == "spells":
            print(spells(int(a[1]), *map(int, a[2:3])))
        elif a[0] == "saves":
            print(saves(int(a[1])))
        elif a[0] == "clicks":
            print(clicks(int(a[1])))
        elif a[0] == "pack":
            print("\n".join(pack(int(a[1]))))
        elif a[0] == "talk":
            print("\n".join(People(a[1]).talk(int(a[2]), int(a[3]))))
        elif a[0] == "world":
            print("\n".join(People(a[1]).world(int(a[2]), [int(t, 0) for t in a[3:]])))
        elif a[0] == "wander":
            print("\n".join(People(a[1]).wander(int(a[2]))))
        elif a[0] == "shop":
            print("\n".join(People(a[1]).shop(a[1], int(a[2]), int(a[3]))))
        elif a[0] == "buy":
            print("\n".join(People(a[1]).buy(int(a[2]), int(a[3]))))
        elif a[0] == "sellers":
            print(" ".join(map(str, People(a[1]).sellers())))
        elif a[0] == "people":
            print(" ".join(map(str, People(a[1]).reachable())))
        else:
            raise IndexError
    except (IndexError, ValueError):
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
