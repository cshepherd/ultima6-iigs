#!/usr/bin/env python3
"""Ultima VI (Atari ST) tiles: inspect them, and convert them for the IIGS.

    tiles.py atlas   DATA OUT.png [--frame N]     all 2048 tiles, 32 a row
    tiles.py crc     DATA                         per-tile checksums (the fixture)
    tiles.py convert DATA OUT [--page BYTES] [--pc98 DIR]
                                                  OUT = the IIGS file TILES.GS (with
                                                  --pc98: the PC-98's tiles and palette,
                                                  tools/u6/pc98.py)
    tiles.py sums    DATA OUT [--pc98 DIR]        what the IIGS self-test must compute
                                                  (with the game's start-up tile remaps)
    tiles.py info    DATA                         counts and sizes

DATA is the ST extraction or the staged folder (see u6st.find). The ST
format is in docs/TILE_FORMAT.md, as is TILES.GS, which the IIGS reads
(src/engine/tiles.c).

TILES.GS, little-endian:
     0  "U6GT"
     4  u16 version (2)
     6  u16 tiles (2048)
     8  u16 pages
    10  u16 the largest page's size
    12  16 x u16 palette, IIGS colour words ($0RGB)
    44  pages x { u32 file offset, u16 size, u16 0 }
     .  tiles x { u16 offset in page, u8 page, u8 kind }
     .  u16 shores (32), u16 pictures a shore (8)
     .  shores x { u16 the shore's tile, u16 its water tile,
                   pictures x { u16 picture, u16 offset in page, u8 page, u8 kind } }
     .  the pages
A shore (tiles 16-47) shows a water tile through a mask, and the water is
animated: the ST copies the water's current picture into the shore's
every other tick (GR_3F). Here the file has each shore once for every
picture its water tile can show (u6st.Tiles.shore), as records like any
tile's, and the game points the shore's tile at the right one.
A page is at most --page bytes (default $8000) so that it sits inside one
bank: fcc's pointer arithmetic never carries into the bank byte. A tile's
record never crosses a page:
     0  u8 first line (0-16)       1  u8 lines stored
     2  u8 kind: bits 0-1 0 opaque, 1 masked right half, 2 masked left half,
                3 masked full width; bit 2: an overlay follows; bit 3: it
                replaces pixels (the PC-98's)
     3  u8 byte offset of the pixels in the tile's 8-byte row (4 for kind 1)
     4  lines x  opaque:  8 bytes of pixels
                 full:    8 bytes of mask, 8 of pixels
                 half:    4 bytes of mask, 4 of pixels
        then, with bit 2:  u8 first line, u8 lines, 8 frames x lines x 8
        bytes to OR in (a nibble is 8 where the frame sets colour bit 3);
        with bits 2 and 3: the same but lines x 16 bytes, 8 to AND and 8 to
        OR in (a nibble $0 and the colour where the frame changes the pixel,
        $F and 0 where not: the PC-98 cycles some pixels' colours)
A byte is two pixels, the left one in the high nibble, as on the super
hi-res screen. A mask nibble is $F where the background stays and 0 where
the tile's pixel replaces it; the pixels are 0 under $F.
"""
import argparse
import hashlib
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import u6st  # noqa: E402

VERSION = 2
PAGE = 0x8000
REPLACE = 8                             # kind bit 3: the overlay replaces pixels


def pack_row(pix, base, x0, n):
    """n pixels of pix from base + x0, two to a byte."""
    return bytes(pix[base + x0 + i] << 4 | pix[base + x0 + i + 1] for i in range(0, n, 2))


def record(tile):
    """A tile's TILES.GS record."""
    kind = tile.kind
    wide = kind in (u6st.OPAQUE, u6st.MASK_WIDE)
    x0 = 8 if kind == u6st.MASK_RIGHT else 0
    n = 16 if wide else 8
    keep = bytes(0 if s else 15 for s in tile.solid)
    replace = getattr(tile, "replace", None)
    flags = u6st.HAS_ANIM if tile.anim else (u6st.HAS_ANIM | REPLACE) if replace else 0
    out = bytearray([tile.y0, tile.h, kind | flags, x0 // 2])
    for line in range(tile.y0, tile.y0 + tile.h):
        if kind != u6st.OPAQUE:
            out += pack_row(keep, line * 16, x0, n)
        out += pack_row(tile.pix, line * 16, x0, n)
    if tile.anim:
        y0, h, frames = tile.anim
        out += bytes([y0, h])
        for f in frames:
            for row in f:
                bits = [8 if row >> (15 - x) & 1 else 0 for x in range(16)]
                out += pack_row(bits, 0, 0, 16)
    elif replace:
        y0, h, frames = replace
        out += bytes([y0, h])
        for f in frames:
            for row in f:
                out += pack_row([15 if c is None else 0 for c in row], 0, 0, 16)
                out += pack_row([0 if c is None else c for c in row], 0, 0, 16)
    return bytes(out)


def layout(tiles, anim, page_max):
    """(pages, index, shores): the pages' bytes; per tile (offset, page,
    kind); per shore (tile, water tile, [(picture, offset, page, kind)])."""
    pages = [bytearray()]

    def place(tile, what):
        if tile.raw_or:
            sys.exit(f"tiles: {what} has plane bits under its mask; the record format drops them")
        rec = record(tile)
        if len(rec) > page_max:
            sys.exit(f"tiles: {what}'s record is {len(rec)} bytes, over a page")
        if len(pages[-1]) + len(rec) > page_max:
            pages.append(bytearray())
        at = (len(pages[-1]), len(pages) - 1, rec[2])
        pages[-1] += rec
        return at

    index = [place(tiles.decode(t), f"tile {t}") for t in range(u6st.NTILES)]
    shores = []
    animated = set(anim.tile[:anim.count])
    shown = {p for t in animated for p in anim.pictures(t)}
    for i, water in enumerate(u6st.SHORE_SOURCE):
        t = u6st.SHORE_FIRST + i
        pictures = anim.pictures(water)
        # What makes one record a picture enough: the shore is never shown
        # as another tile or another as it, and the water's pictures are
        # never themselves redirected.
        if t in animated or t in shown or animated & set(pictures):
            sys.exit(f"tiles: shore {t} or its water tile's pictures are animated some other way")
        shores.append((t, water, [(p,) + place(tiles.shore(i, p), f"shore {t} with {p}")
                                  for p in pictures]))
    if len({len(s[2]) for s in shores}) != 1:
        sys.exit("tiles: the water tiles do not all have the same number of pictures")
    return pages, index, shores


def convert(tiles, anim, page_max, palette=u6st.PALETTE):
    """(file bytes, summary) for TILES.GS."""
    pages, index, shores = layout(tiles, anim, page_max)
    per = len(shores[0][2])
    head = 44 + 8 * len(pages) + 4 * u6st.NTILES + 4 + len(shores) * (4 + 6 * per)
    out = bytearray(b"U6GT" + struct.pack("<HHHH", VERSION, u6st.NTILES, len(pages),
                                          max(len(p) for p in pages)))
    out += struct.pack("<16H", *palette)
    at = head
    for p in pages:
        out += struct.pack("<IHH", at, len(p), 0)
        at += len(p)
    for off, page, kind in index:
        out += struct.pack("<HBB", off, page, kind)
    out += struct.pack("<HH", len(shores), per)
    for t, water, pictures in shores:
        out += struct.pack("<HH", t, water)
        for picture, off, page, kind in pictures:
            out += struct.pack("<HHBB", picture, off, page, kind)
    assert len(out) == head
    for p in pages:
        out += p
    return bytes(out), f"{len(pages)} pages, {len(out)} bytes"


def tile_crc(tile):
    """CRC-32 of a tile's decoded pixels and coverage, then its overlay."""
    c = zlib.crc32(bytes(tile.pix))
    c = zlib.crc32(bytes(tile.solid), c)
    if tile.anim:
        y0, h, frames = tile.anim
        c = zlib.crc32(bytes([y0, h]) + b"".join(struct.pack(">H", r) for f in frames for r in f), c)
    return c & 0xFFFFFFFF


def crc_lines(tiles):
    lines, whole = [], hashlib.sha256()
    for t in range(u6st.NTILES):
        tile = tiles.decode(t)
        c = tile_crc(tile)
        whole.update(struct.pack("<I", c))
        lines.append(f"{t:4d} {tile.kind} {tile.y0:2d} {tile.h:2d} {1 if tile.anim else 0} {c:08x}")
    return [f"# tile kind y0 h overlay crc32(pixels, coverage, overlay); all: {whole.hexdigest()}"] + lines


def cell_sums(tile, frame):
    """The self-test's two sums (src/engine/selftest.c) for a tile drawn
    with overlay frame `frame` over the test pattern: the 128 bytes of its
    cell summed, and the running sums summed, both mod 65536."""
    pix = []
    for line in range(16):
        for col in range(8):
            v = (line * 29 + col * 7 + 0x35) & 0xFF
            pix += [v >> 4, v & 15]
    for i in range(256):
        if tile.solid[i]:
            pix[i] = tile.pix[i]
    if tile.anim:
        y0, _, frames = tile.anim
        for line, row in enumerate(frames[frame & 7]):
            for x in range(16):
                if row >> (15 - x) & 1:
                    pix[(y0 + line) * 16 + x] |= 8
    elif getattr(tile, "replace", None):
        y0, _, frames = tile.replace
        for line, row in enumerate(frames[frame & 7]):
            for x, c in enumerate(row):
                if c is not None:
                    pix[(y0 + line) * 16 + x] = c
    total = run = 0
    for i in range(0, 256, 2):
        total = (total + (pix[i] << 4 | pix[i + 1])) & 0xFFFF
        run = (run + total) & 0xFFFF
    return total, run


def sums(tiles, remap):
    """2048 x (u16 sum, u16 running sum), tile t in frame t & 7. remap:
    {tile: the tile whose picture it shows} (u6st.AnimData.start)."""
    out = bytearray()
    for t in range(u6st.NTILES):
        out += struct.pack("<HH", *cell_sums(tiles.decode(remap.get(t, t)), t & 7))
    return bytes(out)


def atlas(tiles, frame):
    pal = [bytes(u6st.rgb(c)) for c in u6st.PALETTE]
    hole = (bytes((255, 0, 255)), bytes((200, 0, 200)))
    decoded = [tiles.decode(t) for t in range(u6st.NTILES)]
    pix = [u6st.tile_frame(t, frame) for t in decoded]
    rows = []
    for ty in range(u6st.NTILES // 32):
        for y in range(16):
            r = bytearray()
            for tx in range(32):
                t = ty * 32 + tx
                for x in range(16):
                    i = y * 16 + x
                    r += pal[pix[t][i]] if decoded[t].solid[i] else hole[(x // 4 + y // 4) & 1]
            rows.append(r)
    return u6st.png(512, len(rows), rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("atlas")
    a.add_argument("data")
    a.add_argument("out")
    a.add_argument("--frame", type=int, default=0)
    c = sub.add_parser("crc")
    c.add_argument("data")
    v = sub.add_parser("convert")
    v.add_argument("data")
    v.add_argument("out")
    v.add_argument("--page", type=lambda s: int(s, 0), default=PAGE)
    v.add_argument("--pc98", metavar="DIR", help="the PC-98's tiles and palette (pc98disk.py extract)")
    m = sub.add_parser("sums")
    m.add_argument("data")
    m.add_argument("out")
    m.add_argument("--pc98", metavar="DIR", help="the PC-98's tiles (pc98disk.py extract)")
    i = sub.add_parser("info")
    i.add_argument("data")
    args = ap.parse_args()
    tiles = u6st.Tiles(args.data)
    if args.cmd == "atlas":
        open(args.out, "wb").write(atlas(tiles, args.frame))
    elif args.cmd == "crc":
        print("\n".join(crc_lines(tiles)))
    elif args.cmd == "convert":
        if args.pc98:
            import pc98
            tiles = pc98.Tiles(args.pc98)
            data, summary = convert(tiles, u6st.AnimData(args.data), args.page, tiles.palette)
        else:
            data, summary = convert(tiles, u6st.AnimData(args.data), args.page)
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        open(args.out, "wb").write(data)
        print(f"tiles: {summary} -> {args.out}")
    elif args.cmd == "sums":
        if args.pc98:
            import pc98
            tiles = pc98.Tiles(args.pc98)
        os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
        pictures = u6st.AnimData(args.data).start()
        open(args.out, "wb").write(sums(tiles, pictures))
    else:
        kinds = {}
        for t in range(u6st.NTILES):
            tile = tiles.decode(t)
            k = (tile.source, tile.kind, bool(tile.anim))
            kinds[k] = kinds.get(k, 0) + 1
        print(f"plane size {tiles.plane}, OBJTILES {len(tiles.obj)} bytes, "
              f"overlay tables {len(tiles.anim1)} + {len(tiles.anim2)} bytes")
        for (src, kind, anim), n in sorted(kinds.items()):
            print(f"{n:5d} {src} kind {kind}{' + overlay' if anim else ''}")


if __name__ == "__main__":
    main()
