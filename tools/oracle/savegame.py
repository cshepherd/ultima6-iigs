#!/usr/bin/env python3
"""A saved game with the party somewhere else, to start a test from.

    savegame.py DATA OUT --at "X,Y,Z[;STATE=SLOT]...[;book][;give=THING]...[;talk=ACTOR.BIT]...[;level=N][;hp=N][;name=TEXT][;time=H.M][;cube][;put=THING@X,Y]...[;combat]"
                [--combat 0|1]

The original's saved game (DATA/SAVEGAME/OBJLIST) opens in Lord British's
throne room, mid-fight. To test anything else without playing there first,
this writes OUT/OBJLIST: the same file with the party's positions changed
(the leader at X,Y,Z and the others in the cells beside and behind) and
the "in combat" flag set as asked (default 0). STATE=SLOT puts a party
member (slot 0 is the Avatar) in a state that shows: invisible, protected
or cursed. "book" puts a spellbook holding every spell in the Avatar's
hands and 30 of each reagent in the Avatar's pack (the saved game's Avatar
has neither). The party's belongings are filed with the objects of the
area the saved game is in (OBJBLKCC), and the game finds them only when it
loads that area; so they are moved to the object file of the place the
party is sent to (OUT/OBJBLKxx, and OUT/OBJBLKCC without them), and what
is given goes there too. "give=TYPE[/FRAME]
[.QUALITY][*QUANTITY]" puts an object in the Avatar's pack, by the same
means: give=0x5a*3 is three torches (types: src/game/obj.h; a potion's
frame is its colour, a scroll's quality its spell). "talk=ACTOR.BIT" sets
one of the flags conversations keep about a person (TalkFlags, a byte for
each actor at $17F1): talk=5.5 is what Lord British's telling the Avatar
of the Orb of the Moons sets, without which it cannot be used. "level=N"
makes the Avatar of that level, with 99 magic points: level 8 can cast
every spell in the book. "hp=N" gives every party member N hit points
(hp=1: the next blow kills). "name=TEXT" renames the Avatar. "time=H.M"
sets the clock (time=8.57: three minutes before everybody's schedule
turns over at nine). "cube" puts a Vortex Cube with the eight moonstones
in it in the Avatar's pack, and "put=THING@X,Y" lays an object (THING as
for give) on the map at the party's level, in the party's area: with the
two lenses put beside the Codex, that is the end of the quest. "combat" leaves the party
in combat mode. Both the original in Hatari
and the IIGS program are then started from it (st_frame.py capture
--savegame, run_game.py --savegame). Nothing else is touched: the game
works out where it is from the party leader's position when it loads.

Offsets in OBJLIST (the order the game reads it in, C_0C9C_042A): the
actors' object status at 0 and their NPC status at $800, a byte each;
positions at $100, 3 bytes each (x 10 bits, y 10, z 4, packed low byte
first); the party's 16 actor numbers at $FE0 and its size at $FF0; the
saved variables at $1BF1, InCombat $78 into them.

An object file (OBJBLKxx) is a big-endian count and 8-byte records:
status, 3 bytes of position, type and frame (a big-endian word, the frame
from bit 10), then quality and quantity, a byte each. Status & $18 says
what the position is: 0 a place; $10 carried and $18 worn or held, by the
actor whose number it is; 8 inside the object that is that many records
into the same file. So new records go in after the Avatar's last and
every "inside" number at or past that place moves up.
"""
import argparse
import os
import re
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "u6"))
import u6st  # noqa: E402

POS, PARTY, PARTY_SIZE, TALK_FLAGS, STATE = 0x100, 0xFE0, 0xFF0, 0x17F1, 0x1BF1
HIT_POINTS, LEVEL, MAGIC = 0xE00, 0xFF1, 0x13F1     # a byte for each actor
NAMES = 0xF00                           # the party's names, 14 bytes each
# a state: (table offset, bit), as u6.h's INVISIBLE, CURSED and PROTECTED
STATES = {"invisible": (0x000, 0x02), "cursed": (0x000, 0x40), "protected": (0x800, 0x01)}
IN_COMBAT = STATE + 0x78
# where the party stands around its leader: (dx, dy)
FORMATION = [(0, 0), (-1, 0), (1, 0), (0, 1), (-1, 1), (1, 1), (0, 2), (-1, 2)]


SPELLBOOK, SPELL, REAGENTS = 0x39, 0x3A, range(0x41, 0x49)  # obj.h OBJ_039, OBJ_03A, OBJ_041..
VORTEX_CUBE, MOONSTONE = 0x3E, 0x49
ALL_SPELLS = 0xFF                       # a spell of this quality is every spell (seg_1944.c)
BOOK_FILE = "OBJBLKCC"


def record(status, where, kind, quality, quantity, frame=0):
    """An object file's record: `where` an actor (status $10 carried, $18
    held) or a record number (8: inside it)."""
    kind |= frame << 10
    return bytearray([status, where & 0xFF, where >> 8, 0, kind >> 8, kind & 0xFF, quality, quantity])


def read_block(data, name):
    """An object file's records."""
    d = u6st.read(data, "SAVEGAME/" + name)
    n = struct.unpack_from(">H", d, 0)[0]
    return [bytearray(d[2 + 8 * i: 10 + 8 * i]) for i in range(n)]


def pack_block(recs):
    return struct.pack(">H", len(recs)) + b"".join(recs)


def block_of(x, y, z):
    """The object file of a place: 8 by 8 on the surface, one a level below."""
    return "OBJBLK" + (chr(65 + z - 1) + "I" if z else chr(65 + x // 128) + chr(65 + y // 128))


def ref(r):
    return r[1] | r[2] << 8


def set_ref(r, n):
    r[1], r[2] = n & 0xFF, n >> 8


def take_belongings(recs, actors):
    """(what is left, the actors' things): the records carried or held by
    the actors and everything inside those, taken out of a file's records
    with the "inside" numbers of both lists put right (the things' count
    from 0)."""
    own = set()
    grew = True
    while grew:
        grew = False
        for i, r in enumerate(recs):
            kind = r[0] & 0x18
            if i not in own and (kind in (0x10, 0x18) and ref(r) in actors or kind == 0x08 and ref(r) in own):
                own.add(i)
                grew = True
    order = sorted(own)
    rank = {i: k for k, i in enumerate(order)}
    left, things = [], []
    for i, r in enumerate(recs):
        r = bytearray(r)
        if i in rank:
            if r[0] & 0x18 == 0x08:
                set_ref(r, rank[ref(r)])
            things.append(r)
        else:
            if r[0] & 0x18 == 0x08:
                set_ref(r, ref(r) - sum(1 for j in order if j < ref(r)))
            left.append(r)
    return left, things


def put_belongings(recs, things):
    """A file's records with the things (take_belongings) at the end."""
    base = len(recs)
    out = [bytearray(r) for r in recs]
    for r in things:
        r = bytearray(r)
        if r[0] & 0x18 == 0x08:
            set_ref(r, base + ref(r))
        out.append(r)
    return out


def with_things(recs, actor, book, gifts):
    """A file's records with more in the actor's keeping: with `book`, a
    spellbook of every spell in hand and reagents in the pack; and each of
    `gifts`, (type, frame, quality, quantity), in the pack. They go in
    after the actor's last record."""
    recs = [bytearray(r) for r in recs]
    own = [i for i, r in enumerate(recs) if r[0] & 0x10 and ref(r) == actor]
    if not own:
        sys.exit(f"savegame: actor {actor} carries nothing: are its things in that file?")
    at = own[-1] + 1
    new = []
    if book:
        new += [record(0x18, actor, SPELLBOOK, 0, 0), record(0x08, at, SPELL, ALL_SPELLS, 1)]
        new += [record(0x10, actor, r, 0, 30) for r in REAGENTS]
    new += [record(0x10, actor, kind, quality, quantity, frame)
            for kind, frame, quality, quantity in gifts]
    for r in recs:
        if r[0] & 0x18 == 0x08 and ref(r) >= at:
            set_ref(r, ref(r) + len(new))
    recs[at:at] = new
    return recs


def with_cube(recs, actor):
    """A file's records with a Vortex Cube holding the eight moonstones in
    the actor's pack (after the actor's last record)."""
    recs = [bytearray(r) for r in recs]
    own = [i for i, r in enumerate(recs) if r[0] & 0x10 and ref(r) == actor]
    if not own:
        sys.exit(f"savegame: actor {actor} carries nothing: are its things in that file?")
    at = own[-1] + 1
    new = [record(0x10, actor, VORTEX_CUBE, 0, 1)] + \
        [record(0x08, at, MOONSTONE, 0, 1, frame) for frame in range(8)]
    for r in recs:
        if r[0] & 0x18 == 0x08 and ref(r) >= at:
            set_ref(r, ref(r) + len(new))
    recs[at:at] = new
    return recs


def with_map_object(recs, x, y, z, kind, frame=0, quality=0, quantity=0):
    """A file's records with an object lying at a place. The records of
    what lies on the map are in order of y, then x, and the game counts on
    it; the new one goes in where it belongs."""
    recs = [bytearray(r) for r in recs]

    def place(r):
        return (r[2] >> 2 | (r[3] & 15) << 6, r[1] | (r[2] & 3) << 8)

    at = len(recs)
    for i, r in enumerate(recs):
        if r[0] & 0x18 == 0 and r[3] >> 4 == z and place(r) > (y, x):
            at = i
            break
    else:
        # after the last thing on the map at this level, and what is inside it
        on_map = [i for i, r in enumerate(recs) if r[0] & 0x18 == 0]
        at = (on_map[-1] + 1) if on_map else 0
        while at < len(recs) and recs[at][0] & 0x18 == 0x08:
            at += 1
    new = record(0, 0, kind, quality, quantity, frame)
    new[1], new[2], new[3] = x & 0xFF, (x >> 8) | ((y << 2) & 0xFF), (y >> 6) | (z << 4)
    for r in recs:
        if r[0] & 0x18 == 0x08 and ref(r) >= at:
            set_ref(r, ref(r) + 1)
    recs.insert(at, new)
    return recs


def gift(text):
    """"TYPE[/FRAME][.QUALITY][*QUANTITY]" -> (type, frame, quality, quantity)."""
    m = re.fullmatch(r"(0x[0-9a-fA-F]+|\d+)(?:/(\d+))?(?:\.(\d+))?(?:\*(\d+))?", text.strip())
    if not m:
        sys.exit(f"savegame: give={text}: TYPE[/FRAME][.QUALITY][*QUANTITY]")
    kind, frame, quality, quantity = (int(v, 0) if v else d for v, d in zip(m.groups(), (0, 0, 0, 1)))
    if not (kind < 1024 and frame < 64 and quality < 256 and quantity < 256):
        sys.exit(f"savegame: give={text}: out of range")
    return kind, frame, quality, quantity


def variant(data, at, combat=0):
    """{file name: bytes} for the party at `at`: "X,Y,Z" and any
    ";STATE=SLOT", ";book", ";give=THING" or ";combat"."""
    b = bytearray(u6st.read(data, "SAVEGAME/OBJLIST"))
    place, *states = at.split(";")
    x, y, z = (int(v, 0) for v in place.split(","))
    files = {}
    book, gifts, cube, puts = False, [], False, []
    for st in states:
        if st.strip() == "book":
            book = True
            continue
        if st.strip() == "cube":
            cube = True
            continue
        if st.strip() == "combat":
            combat = 1
            continue
        name, _, slot = st.partition("=")
        if name.strip() == "give":
            gifts.append(gift(slot))
            continue
        if name.strip() == "put":       # something lying on the map: put=THING@X,Y
            thing, _, where = slot.partition("@")
            puts.append((gift(thing), tuple(int(v, 0) for v in where.split(","))))
            continue
        if name.strip() == "level":     # the Avatar's level, and magic points to spend
            b[LEVEL + b[PARTY]] = int(slot, 0)
            b[MAGIC + b[PARTY]] = 99
            continue
        if name.strip() == "time":      # the clock: time=HOUR.MINUTE
            hour, _, minute = slot.partition(".")
            b[STATE + 3], b[STATE + 2] = int(hour), int(minute or 0)
            continue
        if name.strip() == "name":      # the Avatar's name
            text = slot.strip().encode("ascii")[:13]
            b[NAMES:NAMES + 14] = text + bytes(14 - len(text))
            continue
        if name.strip() == "hp":        # every party member's hit points
            for k in range(b[PARTY_SIZE]):
                b[HIT_POINTS + b[PARTY + k]] = int(slot, 0)
            continue
        if name.strip() == "talk":      # a conversation flag: talk=ACTOR.BIT
            who, _, bit = slot.partition(".")
            b[TALK_FLAGS + int(who, 0)] |= 1 << int(bit, 0)
            continue
        table, bit = STATES[name.strip()]
        b[table + b[PARTY + int(slot)]] |= bit
    # The party's belongings are filed with the objects of the area the
    # saved game is in (BOOK_FILE), and the game finds them only if it
    # loads that area: they move to the file of the place the party goes to.
    here = block_of(x, y, z)
    recs = read_block(data, BOOK_FILE)
    if here != BOOK_FILE:
        left, things = take_belongings(recs, set(b[PARTY:PARTY + b[PARTY_SIZE]]))
        files[BOOK_FILE] = pack_block(left)
        recs = put_belongings(read_block(data, here), things)
    if book or gifts:
        recs = with_things(recs, b[PARTY], book, gifts)
    if cube:
        recs = with_cube(recs, b[PARTY])
    for (kind, frame, quality, quantity), (px, py) in puts:
        if block_of(px, py, z) != here:
            sys.exit(f"savegame: put=...@{px},{py} is not in the party's area ({here})")
        recs = with_map_object(recs, px, py, z, kind, frame, quality, quantity)
    if here != BOOK_FILE or book or gifts or cube or puts:
        files[here] = pack_block(recs)
    size = b[PARTY_SIZE]
    if size > len(FORMATION):
        sys.exit("savegame: the party is larger than the formation here")
    for k in range(size):
        n = b[PARTY + k]
        px, py = x + FORMATION[k][0], y + FORMATION[k][1]
        b[POS + 3 * n: POS + 3 * n + 3] = bytes([px & 0xFF, (px >> 8) | ((py << 2) & 0xFF),
                                                 (py >> 6) | (z << 4)])
    b[IN_COMBAT] = combat
    files["OBJLIST"] = bytes(b)
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("data")
    ap.add_argument("out")
    ap.add_argument("--at", required=True, metavar="X,Y,Z[;STATE=SLOT]...[;book]")
    ap.add_argument("--combat", type=int, default=0)
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)
    for name, data in variant(args.data, args.at, args.combat).items():
        open(os.path.join(args.out, name), "wb").write(data)
    print(f"savegame: the party at {args.at}, combat {args.combat} -> {args.out}")


if __name__ == "__main__":
    main()
