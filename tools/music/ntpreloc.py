#!/usr/bin/env python3
"""NinjaTracker's player made loadable anywhere: DATA/NTPPLAYER.

    ntpreloc.py NINJATRACKERP.S WORKDIR OUT

The player's source is assembled for one address ($0F0000), and a game
cannot count on having that address. But the source keeps to its own
bank (it says so: "the assembled code should not be bank relative"), so
which bank it is in does not matter; and what does depend on where in
the bank it lies is found by assembling it twice, 19 pages apart: every
byte that differs is the high byte of an address inside the player, and
differs by 19. Those bytes' places are the relocation table. With it the
player can be put at any address that begins a page (bgmusic.c adds the
page to each of those bytes), in any bank.

The source is not changed: a copy of it in WORKDIR is, in its `org`
line, three times (the third, in another bank, to see that the bank
really does not matter). Merlin 32 assembles them.

OUT: three words (the letters "NP", the player's length, the number of
relocations), the player as assembled for the start of a bank, then a
word for each relocation: where the byte is. Then the letters "NS", a
count, and where some of the player's tables are (TABLES, from Merlin's
listing), for a program that looks at its streams (bgsfx.c: whether one
is playing, and a looped sound's pointer put back).
"""
import os
import re
import struct
import subprocess
import sys

HOME = 0x0F0000
PAGES = 0x13                            # the second assembly: this many pages further on
ORGS = (HOME, HOME + PAGES * 256, 0x100000)
ENTRIES = 9                             # jumps at the player's start (NTPprepare ... NTPstreamsound)
# (in this order in the file; each of the last four a word for each track, a
# stream's track being its first oscillator)
TABLES = ("oscillator_job_tbl", "stream_instr_ptr", "stream_instr_ptr_hi", "stream_end_ptr", "stream_end_ptr_hi")


def tables(work, org):
    """Where TABLES are in the player, from Merlin 32's listing."""
    listing = open(os.path.join(work, f"{org:06x}", "ntpplayer_Output.txt"), encoding="latin1").read()
    found = {}
    for m in re.finditer(r"\|\s*([0-9A-F]{2})/([0-9A-F]{4})\s*:[^|]*\|\s*(\w+)\s+ds\b", listing):
        found[m.group(3)] = (int(m.group(1), 16) << 16 | int(m.group(2), 16)) - org
    missing = [t for t in TABLES if t not in found]
    if missing:
        sys.exit(f"ntpreloc: not in Merlin's listing: {', '.join(missing)}")
    return [found[t] for t in TABLES]


def assemble(source, work, org):
    text = open(source, encoding="latin1").read()
    made, n = re.subn(r"(?mi)^(\s+org\s+)\$0f0000\b", lambda m: f"{m.group(1)}${org:06x}", text)
    if n != 1:
        sys.exit(f"ntpreloc: expected one 'org $0f0000' in {source}, found {n}")
    where = os.path.join(work, f"{org:06x}")
    os.makedirs(where, exist_ok=True)
    open(os.path.join(where, "ninjatrackerp.s"), "w", encoding="latin1").write(made)
    out = os.path.join(where, "ntpplayer")
    if os.path.exists(out):
        os.remove(out)
    r = subprocess.run(["merlin32", "-V", ".", "ninjatrackerp.s"], cwd=where, capture_output=True, text=True)
    open(os.path.join(where, "merlin.log"), "w").write(r.stdout + r.stderr)
    if not os.path.exists(out) or not os.path.getsize(out):
        sys.exit(f"ntpreloc: Merlin 32 made nothing at ${org:06x}:\n" + "\n".join((r.stdout + r.stderr).splitlines()[-5:]))
    return open(out, "rb").read()


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    source, work, out = sys.argv[1:]
    home, moved, other = (assemble(source, work, org) for org in ORGS)
    if not len(home) == len(moved) == len(other):
        sys.exit("ntpreloc: the player's length depends on where it is assembled for")
    if home != other:
        sys.exit("ntpreloc: the player is not the same in another bank: it cannot be put in any")
    if len(home) + PAGES * 256 > 0x10000:
        sys.exit("ntpreloc: the player is too long to be moved inside a bank")
    places = [i for i in range(len(home)) if home[i] != moved[i]]
    wrong = [i for i in places if (home[i] + PAGES) & 0xFF != moved[i]]
    if wrong:
        sys.exit(f"ntpreloc: {len(wrong)} bytes differ by something other than the pages moved "
                 f"(the first at ${wrong[0]:04X}): not addresses' high bytes")
    for k in range(ENTRIES):            # (each entry a JMP into the player: its address's high byte moves)
        if home[3 * k] != 0x4C or 3 * k + 2 not in places:
            sys.exit(f"ntpreloc: no jump at the player's entry {k}")
    where = tables(work, HOME)
    if any(not 0 <= w < len(home) for w in where):
        sys.exit("ntpreloc: a table outside the player")
    with open(out, "wb") as f:
        f.write(struct.pack("<2sHH", b"NP", len(home), len(places)))
        f.write(home)
        f.write(struct.pack(f"<{len(places)}H", *places))
        f.write(struct.pack(f"<2sH{len(where)}H", b"NS", len(where), *where))
    print(f"{out}: the player, {len(home)} bytes, {len(places)} relocations (the last at ${places[-1]:04X}); "
          f"the same in any bank")


if __name__ == "__main__":
    main()
