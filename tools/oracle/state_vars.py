"""The game's variables that the ST and the IIGS are compared on.

Each entry: the variable's name (the MS-DOS source's, which the IIGS map
has too), its offset from GAME.PRG's text start, the kind of element, the
number of elements, and whether the IIGS keeps it in far memory behind a
pointer of that name (src/game/bss.c).

Kinds: u8, u16 (big-endian on the ST, little-endian on the IIGS), u32, and
coord, a packed position: 3 bytes on the ST and in the files, 4 in the
IIGS's memory (fcc pads the struct), compared on the 3.

The ST offsets are from ../ultimavi-decomp/symbols, except where a comment
says otherwise; each was checked against the code that uses it, because
the symbol matcher's guesses are not all right (its AreaLight is not).
"""
import struct

SIZES = {"u8": (1, 1), "u16": (2, 2), "u32": (4, 4), "coord": (3, 4)}   # (ST, IIGS) bytes

VARS = [
    # name, ST offset, kind, count, far on the IIGS
    ("ObjStatus", 0x429FC, "u8", 0xC00, True),
    ("ObjPos", 0x48ECC, "coord", 0xC00, True),
    ("ObjShapeType", 0x4B2CC, "u16", 0xC00, True),
    ("Amount", 0x435FC, "u16", 0xC00, True),
    ("Link", 0x3FF6C, "u16", 0xC00, True),
    ("NPCStatus", 0x44DFC, "u8", 0x100, False),
    ("STREN", 0x44FFC, "u8", 0x100, False),
    ("DEXTE", 0x450FC, "u8", 0x100, False),
    ("INTEL", 0x451FC, "u8", 0x100, False),
    ("MAGIC", 0x452FC, "u8", 0x100, False),
    ("MovePts", 0x453FC, "u8", 0x100, False),
    ("ExpPoints", 0x454FC, "u16", 0x100, False),
    ("HitPoints", 0x456FC, "u8", 0x100, False),
    ("TalkFlags", 0x44EFC, "u8", 0x100, False),
    ("Party", 0x458DC, "u8", 16, False),
    ("PartySize", 0x45BF0, "u8", 1, False),
    ("Level", 0x4D1CC, "u8", 0x100, True),
    ("SchedIndex", 0x4CCCC, "u8", 0x100, True),
    ("NPCMode", 0x4CACC, "u8", 0x100, True),
    ("NPCComMode", 0x4CBCC, "u8", 0x100, True),
    ("Leader", 0x4CDCC, "u8", 0x100, True),
    ("NPCFlag", 0x4CECC, "u8", 0x100, True),
    ("OrigShapeType", 0x4CFCC, "u16", 0x100, True),
    # the saved variables (D_2C4A.h)
    ("IsOnQuest", 0x39578, "u8", 1, False),
    ("NextSleep", 0x39579, "u8", 1, False),
    ("Time_M", 0x3957A, "u8", 1, False),
    ("Time_H", 0x3957B, "u8", 1, False),
    ("Date_D", 0x3957C, "u8", 1, False),
    ("Date_M", 0x3957D, "u8", 1, False),
    ("Date_Y", 0x3957E, "u16", 1, False),
    ("KARMA", 0x39580, "u8", 1, False),
    ("WindDir", 0x39581, "u8", 1, False),
    ("Active", 0x39582, "u8", 1, False),
    ("D_2C55", 0x39583, "u8", 1, False),
    ("MapX", 0x39584, "u16", 1, False),
    ("MapY", 0x39586, "u16", 1, False),
    ("MapZ", 0x39588, "u16", 1, False),
    ("SpellFx", 0x3958A, "u8", 16, False),
    ("InCombat", 0x395F0, "u8", 1, False),
    # the map
    ("AreaX", 0x3E1F8, "u16", 1, False),
    ("AreaY", 0x3E1FA, "u16", 1, False),
    ("ViewX", 0x397AC, "u16", 1, False),
    ("ViewY", 0x397AE, "u16", 1, False),
    ("AreaTiles", 0x45BFA, "u8", 1600, False),
    ("AreaFlags", 0x4623A, "u8", 1600, False),
    ("AreaLight", 0x4687A, "u8", 1600, False),      # after AreaFlags (BuildMapView's code)
    ("MapObjPtr", 0x4176C, "u16", 1600, False),
    ("D_06E8", 0x398B0, "u16", 4, False),
    ("D_06F0", 0x398B8, "u16", 1, False),
    ("D_06F2", 0x398BA, "u16", 1, False),
    # the view
    ("Tile_11x11", 0x3FC7A, "u16", 121, False),
    ("Obj_11x11", 0x3FB00, "u8", 121, False),
    ("D_D5DC", 0x3FD6C, "u16", 0x100, False),
    ("D_E5E0", 0x3FB79, "u8", 0x100, False),
    # tables from files
    ("BaseTile", 0x4E284, "u16", 0x400, True),
    ("TerrainType", 0x4EA84, "u8", 0x800, True),
    ("TileFlag", 0x4F284, "u8", 0x800, True),
    ("TypeWeight", 0x4DE84, "u8", 0x400, True),
    ("D_B3EF", 0x4FA84, "u8", 0x800, True),
    ("NumAnimData", 0x46EBA, "u16", 1, False),
    ("D_67E4", 0x46EBC, "u16", 32, False),
    ("D_9DF5", 0x46EFC, "u16", 32, False),
    ("StateAnimData", 0x3E055, "u8", 32, False),
    # the random numbers' seed: the same after the same number of draws
    ("osi_seed", 0x304, "u32", 1, False),
]


def dumps(syms, rel):
    """For tools/run_game.py: (how, name, address, bytes) per variable the
    map has; how is "dump", or "idump" (through the pointer at address)."""
    out = []
    for name, _, kind, count, far in VARS:
        if name in syms:
            out.append(("idump" if far else "dump", "sv_" + name, rel(name), SIZES[kind][1] * count))
    return out


def _values(data, kind, count, big, width):
    out = []
    for i in range(count):
        b = data[i * width:(i + 1) * width]
        if kind == "coord":
            out.append(b[0] | b[1] << 8 | b[2] << 16)
        else:
            out.append(int.from_bytes(b, "big" if big else "little"))
    return out


def decode(d):
    """{name: values} from run_game's dumps."""
    out = {}
    for name, _, kind, count, _ in VARS:
        if "sv_" + name in d:
            out[name] = _values(d["sv_" + name], kind, count, False, SIZES[kind][1])
    return out


def from_st(snapshot):
    """{name: values} from an ST snapshot (st_frame.Snapshot)."""
    out = {}
    for name, off, kind, count, _ in VARS:
        width = SIZES[kind][0]
        out[name] = _values(snapshot.bytes(off, width * count), kind, count, True, width)
    return out
