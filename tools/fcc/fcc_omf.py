#!/usr/bin/env python3
"""Turn an fgx_static link (FGX3 binary + Merlin listings) into a GS/OS
load file (OMF, file type $B3 S16), plus a symbol map. The FGX3 format and
the helpers shared with the Monkey Island port's ProDOS 8 packer are in
fcc_engine.py.

    fcc_omf.py --fgx prog.fgx --ld LINKDIR -o PROG --map prog.map
               [--stack BYTES] [--express]

Segments, in file order (OMF numbers from 1, or from 2 with --express):
  ~ExpressLoad  --express only: the table the Loader's ExpressLoad reads
                (segment file offsets, data and relocation extents, header
                copies), laid out as Merlin 32 writes it (a65816_OMF.c).
  entry         4 bytes, JML _gs_start (asm/crt0gs.s): the Loader starts a
                program at its first static code segment's first byte, and
                fgx_static puts its own crt0 first in segment 0.
  one per FGX3 segment, in order: code ($1000) or data ($1001), aligned on
                a bank and kept out of special memory. fcc assumes a
                segment starts at offset $0000 of its bank (most are not
                placeable), so the alignment is required, not a preference.
  stack         the direct page and stack ($0012), --stack bytes, page
                aligned, in bank $00 (the Loader puts it there).

Relocations: an FGX3 bank reloc (the byte at src:off <- the target
segment's bank) becomes a 1-byte reloc shifted right 16 against offset 0
of the target: cRELOC within the segment, cINTERSEG across. An offset
reloc (the word at src:off + the target's load offset) becomes a 2-byte
reloc against the word's own value; with bank alignment it changes
nothing, but it keeps a placeable segment correct wherever it lands.

Header layout as Merlin 32 writes it (version 2, the name at 44, LOADNAME
10 bytes, SEGNAME 10 bytes or a length byte and the text), which
System 6's Loader accepts. The map is "0xBBOOOO name" lines with nominal
banks ($02 data, $03 up code): the Loader picks the real ones, so only
offsets within a segment carry over.
"""
import argparse
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import fcc_engine                         # noqa: E402

KIND_CODE, KIND_DATA, KIND_DPSTACK = 0x0000, 0x0001, 0x0012
NOT_SPECIAL = 0x1000                      # "if 0, can be loaded in special memory"
DYNAMIC = 0x8000
BANK = 0x10000
LCONST, CRELOC, CINTERSEG, END = 0xF2, 0xF5, 0xF6, 0x00


def die(msg):
    sys.exit(f"fcc_omf: {msg}")


class Seg:
    def __init__(self, name, kind, data, align=0, banksize=BANK):
        self.name, self.kind, self.data = name, kind, bytes(data)
        self.align, self.banksize = align, banksize
        self.relocs = []                  # (bytecnt, shift, offset, segnum or None, ref)

    def body(self):
        """(body bytes, offset of the LCONST data in it, reloc offset, reloc length)."""
        b = bytearray([LCONST]) + struct.pack("<I", len(self.data))
        data_at = len(b)
        b += self.data
        reloc_at = len(b)
        for cnt, shift, off, segnum, ref in self.relocs:
            if segnum is None:
                b += struct.pack("<BBBHH", CRELOC, cnt, shift, off, ref)
            else:
                b += struct.pack("<BBBHBH", CINTERSEG, cnt, shift, off, segnum, ref)
        reloc_len = len(b) - reloc_at
        b.append(END)
        return bytes(b), data_at, reloc_at, reloc_len

    def header(self, segnum, body_len):
        name = self.name.encode()
        lablen = 10 if len(name) <= 10 else 0
        segname = name.ljust(10) if lablen else bytes([len(name)]) + name
        h = bytearray(44)
        struct.pack_into("<IIIBBBBIHHIIBBHIHH", h, 0,
                         0, 0, len(self.data), 0, lablen, 4, 2, self.banksize,
                         self.kind, 0, 0, self.align, 0, 0, segnum, 0,
                         44, 44 + 10 + len(segname))
        h += b" " * 10 + segname
        struct.pack_into("<I", h, 0, len(h) + body_len)
        return bytes(h)


def express(segs, first):
    """The ~ExpressLoad segment for segs (numbered from first), as Merlin 32
    builds it (BuildExpressLoadSegment)."""
    n = len(segs)
    parts = []
    for i, s in enumerate(segs):
        body, data_at, reloc_at, reloc_len = s.body()
        head = s.header(first + i, len(body))
        parts.append((head, body, data_at, reloc_at, reloc_len))
    lconst = 4 + 2 + n * 8 + n * 2 + sum(16 + len(h) - 12 for h, *_ in parts)
    xname = b"~ExpressLoad"
    xhead_len = 44 + 10 + 1 + len(xname)
    xbody_len = 1 + 4 + lconst + 1
    file_at = xhead_len + xbody_len       # where segment `first' starts
    table = bytearray(struct.pack("<IH", 0, n - 1))
    entries = bytearray()
    numbers = bytearray()
    headers = bytearray()
    entry0 = 1 + 4 + 4 + 2                # the entry table, from the body's start
    for i, (head, body, data_at, reloc_at, reloc_len) in enumerate(parts):
        here = 1 + 4 + len(table) + n * 8 + n * 2 + len(headers)
        entries += struct.pack("<HHI", here - (entry0 + i * 8), 0, 0)
        numbers += struct.pack("<H", first + i)
        # (no relocations: Merlin's offset is the body's start, length 0)
        headers += struct.pack("<IIII", file_at + len(head) + data_at, len(segs[i].data),
                               file_at + len(head) + (reloc_at if reloc_len else 0), reloc_len)
        headers += head[12:]
        file_at += len(head) + len(body)
    data = table + entries + numbers + headers
    if len(data) != lconst:
        die(f"ExpressLoad table is {len(data)} bytes, expected {lconst}")
    xbody = bytes([LCONST]) + struct.pack("<I", lconst) + data + bytes([END])
    h = bytearray(44)
    struct.pack_into("<IIIBBBBIHHIIBBHIHH", h, 0,
                     xhead_len + len(xbody), 0, lconst, 0, 0, 4, 2, 0,
                     DYNAMIC | KIND_DATA, 0, 0, 0, 0, 0, 1, 0, 44, xhead_len)
    h += bytes(10) + bytes([len(xname)]) + xname
    return bytes(h) + xbody, [h_ + b for h_, b, *_ in parts]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fgx", required=True)
    ap.add_argument("--ld", required=True, help="fgx_static's --dir")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--stack", type=lambda s: int(s, 0), default=0x1000,
                    help="direct page + stack bytes (bank $00)")
    ap.add_argument("--express", action="store_true", help="add the ~ExpressLoad segment")
    args = ap.parse_args()

    fsegs, ndata, relocs = fcc_engine.read_fgx(args.fgx)
    manifest = json.load(open(os.path.join(args.ld, "static.json")))
    nsafe = fcc_engine.disarm_safepoints(fsegs, args.ld, manifest)
    bank, nxt = {}, fcc_engine.FIRST_CODE_BANK
    for i in range(len(fsegs)):
        if i == ndata:
            bank[i] = fcc_engine.DATA_BANK
        else:
            bank[i], nxt = nxt, nxt + 1
    syms = fcc_engine.symbols(args.ld, manifest, bank)
    if "_gs_start" not in syms:
        die("no _gs_start: link asm/crt0gs.s first")
    entry = syms["_gs_start"]
    if entry >> 16 != bank[0]:
        die("_gs_start is not in segment 0")
    if any(s["bss"] for s in fsegs):
        die("a segment has BSS; fgx_static is expected to give none")

    first = 2 if args.express else 1
    num = {i: first + 1 + i for i in range(len(fsegs))}     # FGX index -> OMF number
    stub = Seg("entry", KIND_CODE | NOT_SPECIAL, b"\x5C" + struct.pack("<H", entry & 0xFFFF) + b"\x00")
    stub.relocs.append((3, 0, 1, num[0], entry & 0xFFFF))
    segs = [stub]
    for i, fs in enumerate(fsegs):
        kind = KIND_DATA if i == ndata else KIND_CODE
        name = "data" if i == ndata else f"code{i}"
        segs.append(Seg(name, kind | NOT_SPECIAL, fs["bytes"], align=BANK))
    for src, off, tgt in relocs:
        t = tgt & 0x7F
        target = None if t == src else num[t]
        if tgt & 0x80:                    # offset: the word's own value
            ref = fsegs[src]["bytes"][off] | fsegs[src]["bytes"][off + 1] << 8
            segs[1 + src].relocs.append((2, 0, off, target, ref))
        else:                             # bank: of the target's offset 0
            segs[1 + src].relocs.append((1, 0xF0, off, target, 0))
    for s in segs:
        s.relocs.sort(key=lambda r: r[2])
    segs.append(Seg("stack", KIND_DPSTACK, bytes(args.stack), align=0x100, banksize=0))

    if args.express:
        xseg, rest = express(segs, first)
        out = xseg + b"".join(rest)
    else:
        out = bytearray()
        for i, s in enumerate(segs):
            body = s.body()[0]
            out += s.header(first + i, len(body)) + body
    with open(args.output, "wb") as f:
        f.write(out)
    fcc_engine.write_map(args.map, syms)
    print(f"fcc_omf: {len(segs)} segments{' + ~ExpressLoad' if args.express else ''} "
          f"({', '.join(f'{s.name}:{len(s.data)}' for s in segs)}), {len(relocs)} relocs, "
          f"{nsafe} safepoints disarmed, {len(out)} bytes, entry seg {num[0]}+${entry & 0xFFFF:04X}")


if __name__ == "__main__":
    main()
