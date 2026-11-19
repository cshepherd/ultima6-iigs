#!/usr/bin/env python3
"""FGX3 helpers for tools/fcc/fcc_omf.py: read an fgx_static link, disarm
its loop safepoints, and collect symbols from the Merlin listings.

FGX3 (fgx/toolchain/src/ld/fgx_ld.py): 16-byte header ("FGX3", u16 0,
u8 nsegs, u8 data seg, u16 entry, u8 flags, u16 nrelocs, u8 abi, u8 stack,
u8 soft banks), nsegs x {u16 size, u16 bss, u8 kind, u8 placeable, u16 0},
the segment bytes, then nrelocs x {u8 src seg, u16 offset, u8 tgt}.

Every segment loads at offset $0000 of a bank of its own. A bank reloc
writes the target segment's bank into the byte at src:offset; an offset
reloc (tgt bit 7) adds the target's load offset.

Loop safepoints: fcc's test at a loop top, LDAL $00:030A (FGX's yield
flag) / BEQ / JSR _fcc_safepoint, yields to the FGX kernel when the byte
is nonzero. fccbuild compiles our code with -fno-safepoints, but libc's
members come prebuilt from FGX with them, as does each bank's copy of
_fcc_safepoint. Under GS/OS that byte is the system's, so every such BEQ
found in the listings becomes a BRA: the flag is still read, never acted
on, and nothing moves.

From the Monkey Island port (its ProDOS 8 ENGINE writer removed).
"""
import os
import re
import struct
import sys

DATA_BANK = 0x02                          # nominal banks, for the map only
FIRST_CODE_BANK = 0x03

def die(msg):
    sys.exit(f"fcc_engine: {msg}")


def read_fgx(path):
    b = open(path, "rb").read()
    if b[:4] != b"FGX3":
        die(f"{path}: not an FGX3 binary")
    nsegs, ndata = b[6], b[7]
    entry, flags, nrel = struct.unpack_from("<HBH", b, 8)
    if flags & 6:
        die(f"{path}: a library or dynamic program (flags {flags:#x})")
    if b[15]:
        die(f"{path}: wants {b[15]} soft-frame banks; crt0fcc.s provides none")
    segs, p = [], 16
    for _ in range(nsegs):
        size, bss, kind, place = struct.unpack_from("<HHBB", b, p)
        segs.append({"size": size, "bss": bss, "kind": kind, "place": place})
        p += 8
    for s in segs:
        s["bytes"] = bytearray(b[p:p + s["size"]])
        p += s["size"]
    relocs = [struct.unpack_from("<BHB", b, p + 4 * i) for i in range(nrel)]
    return segs, ndata, relocs


def listing_labels(path):
    """Labels defined in a Merlin -V listing (any row whose source starts
    in column 1 with a global name) and their 16-bit offsets."""
    out = {}
    for line in open(path, errors="replace"):
        c = line.split("|")
        if len(c) < 8 or c[2].strip() in ("Comment", "Equivalence", "Macro"):
            continue
        addr, src = c[6].split(), c[7]
        m = re.match(r" ([A-Za-z_][\w.]*)", src)
        if addr and m and "/" in addr[0]:
            out.setdefault(m.group(1), int(addr[0].split("/")[1], 16))
    return out


def safepoints(path):
    """Segment offsets of every LDAL $00:030A in a Merlin -V listing."""
    out = []
    for line in open(path, errors="replace"):
        c = line.split("|")
        if len(c) < 8 or c[2].strip() != "Code":
            continue
        addr = c[6].split(":")
        if len(addr) == 2 and addr[1].split()[:4] == ["AF", "0A", "03", "00"]:
            out.append(int(addr[0].strip().split("/")[1], 16))
    return out


def disarm_safepoints(segs, ld, manifest):
    """BEQ -> BRA after every listed LDAL $00:030A (see the header); the
    number disarmed. Also used by fcc_omf.py."""
    n = 0
    for i, row in enumerate(manifest["segments"]):
        b = segs[i]["bytes"]
        for off in safepoints(os.path.join(ld, row["listing"])):
            if b[off:off + 4] != b"\xaf\x0a\x03\x00" or b[off + 4] != 0xF0:
                die(f"segment {i}+${off:04X}: listed safepoint is not LDAL $00030A / BEQ")
            b[off + 4] = 0x80             # BEQ -> BRA
            n += 1
        left = bytes(b).count(b"\xaf\x0a\x03\x00\xf0")
        if left:
            die(f"segment {i}: {left} LDAL $00030A / BEQ not in its listing")
    return n


def symbols(ld, manifest, bank):
    """name -> (bank[segment] << 16) | offset, from the segments' listings."""
    syms = {}
    for i, row in enumerate(manifest["segments"]):
        for name, off in listing_labels(os.path.join(ld, row["listing"])).items():
            syms.setdefault(name, (bank[i] << 16) | off)
    return syms


def write_map(path, syms):
    with open(path, "w") as f:
        for name, addr in sorted(syms.items(), key=lambda kv: kv[1]):
            f.write(f"0x{addr:06x} {name}\n")
