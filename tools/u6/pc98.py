#!/usr/bin/env python3
"""Ultima VI for the PC-98: its tiles and palette, read as its graphics
driver reads them, for a build of the IIGS game in the PC-98's colours.

    pc98.py atlas   PC98 OUT.png [--st DATA]    all 2048 tiles, 32 a row (with
                                                --st: the ST's beside each row)
    pc98.py compare PC98 DATA                   tile by tile against the ST's:
                                                where each covers the cell
    pc98.py pictures PC98 OUT                   the frame, the spellbook's parchment and
                                                the portraits as the IIGS's PAPER.GS,
                                                NEWMAGIC.BMP, PORTRAIT.A/B/Z; and
                                                POINTERS.MAP, the pointers' colours

PC98 is the folder the disks were extracted to (pc98disk.py extract): the
files are looked for in any folder under it. The format is the driver's,
U6GRAPH.DRV (an LZW item, like the game's other packed files), whose
routines are cited by their offsets in it unpacked:

MAPTILES.98 (LZW) holds tiles 0-511, TILEINDX.98 (LZW, 2048 words) the
place of each in 16-byte units. OBJTILES.98 (not packed) holds tiles
512-2047 in groups: MASKTYPE.98 (LZW) is the masktype of each tile
(bytes 0-$7FF), then the group of each tile from 512 ($800-$DFF), then
each group's place in the file in 16-byte units ($E00-; $3132). A tile's
TILEINDX word is then its place within its group's, in 16-byte units,
less one.

The masktype says how the record is coded ($3462 draws it on the screen,
$36F0 into a 16x16 buffer of colour numbers):
  $FF  the four planes whole: 4 x 16 lines x 4 bytes, each pixel two dots
       wide (the PC-98's 640-dot lines show the game's 320)
  $F0  a word: where in VTILES.98 the picture is (the driver copies that
       file into unseen video memory at start, $3B39: 200 records of four
       planes x 64 bytes, as for $FF; record n at $50 + n x $A0)
  $FC  16 lines x {a 16-bit mask, the leftmost pixel its top bit; a byte
       for each pixel whose bit is set}
  $F3  16 lines x 4 bytes, a mask painted in colour 0 (the rest shows
       what is under it)
  else four strips 4 pixels wide, left first, each coded by two bits of
       the masktype, high first:
       0  16 lines x a word (4 pixels)
       1  16 lines x {a byte: two bits a pixel, the high one set where it
          is drawn; if not 0, a word}
       2  a word, one bit a line, high first (0: nothing more); a word,
          the lines skipped x $A0; a byte, the lines that follow; then for
          each a bit of the first word: 1, a byte as in 1 (0: nothing
          drawn) and if not 0 a word; 0, the line before's again
       3  nothing
A word's four pixels ($3838): pixel k's colour bits 0-3 are bit 7-k of
its first byte, bit 3-k of it, bit 7-k of its second byte, bit 3-k of it.
In the planes the colour's bits are B, R, G, I (planes $A800, $B000,
$B800, $E000).

Shores (tiles 16-47) are drawn as their water tile and the shore tile
over it ($38B5, the water from the driver's table at $4566), the same
water tiles as the ST's (u6st.SHORE_SOURCE).

The palette: U6PAL's first 48 bytes, red, green and blue of each colour,
4 bits each ($45C3 writes them to ports $AC, $AA, $AE). The next 256 are
the colours of the animated pixels: in a $FC tile, a byte with bit 7 set
is not a colour but an index into that table, from $30 + 28 x the
animation's frame (0-7, set by $4622, the game's PaletteAnimation): fire,
lava, fields, fountains cycle so. On the IIGS that is an overlay that
replaces pixels, one for each frame (tiles.py, TK_REPLACE)."""
import argparse
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import u6st  # noqa: E402

NTILES = u6st.NTILES


def find(root, name):
    for d, _, files in os.walk(root):
        for f in files:
            if f.upper() == name.upper():
                return os.path.join(d, f)
    raise FileNotFoundError(f"{name} not found under {root}")


def read(root, name):
    with open(find(root, name), "rb") as f:
        return f.read()


def palette(root):
    """The 16 colours as IIGS colour words ($0RGB)."""
    p = read(root, "U6PAL")
    return tuple(p[3 * i] << 8 | p[3 * i + 1] << 4 | p[3 * i + 2] for i in range(16))


def word_pixels(b0, b1):
    """The four colour numbers of a word ($3838)."""
    return [(b0 >> (7 - k) & 1) | (b0 >> (3 - k) & 1) << 1 | (b1 >> (7 - k) & 1) << 2
            | (b1 >> (3 - k) & 1) << 3 for k in range(4)]


def planar(rec):
    """256 colour numbers from four planes of 16 lines x 4 bytes (two dots
    a pixel), the colour's bits B, R, G, I."""
    pix = []
    for y in range(16):
        planes = [int.from_bytes(rec[p * 64 + y * 4:p * 64 + y * 4 + 4], "big") for p in range(4)]
        for x in range(16):
            pix.append(sum(1 << p for p in range(4) if planes[p] >> (31 - 2 * x) & 1))
    return pix


class Tiles:
    """decode(t) gives a u6st.Tile: pix, solid (and kind, y0, h as the
    IIGS's TILES.GS wants them, from where the tile covers its cell)."""

    def __init__(self, root):
        self.map = u6st.lzw(read(root, "MAPTILES.98"))
        self.obj = read(root, "OBJTILES.98")
        self.index = struct.unpack(f"<{NTILES}H", u6st.lzw(read(root, "TILEINDX.98")))
        mt = u6st.lzw(read(root, "MASKTYPE.98"))
        self.masktype = mt[:NTILES]
        self.group = mt[0x800:0xE00]
        self.groups = struct.unpack_from(f"<{(len(mt) - 0xE00) // 2}H", mt, 0xE00)
        v = u6st.lzw(read(root, "VTILES.98"))
        if len(v) != 200 * 256:
            raise ValueError("VTILES.98: not 200 lines of 4 x 64 bytes")
        self.vtiles = v
        drv = u6st.lzw(read(root, "U6GRAPH.DRV"))
        self.water = drv[0x4566:0x4566 + 48]          # [tile] for tiles 16-47
        self.palette = palette(root)
        self.cycle = read(root, "U6PAL")[0x30:0x130]   # (loaded at $2C0E, $45C3)

    def record(self, t):
        """(bytes from the tile's record on, its masktype)."""
        if t < 0x200:
            return self.map[self.index[t] * 16:], self.masktype[t]
        g = self.group[t - 0x200]
        # (the driver reads a group 16 bytes into a block whose first 16
        # are its own, and the TILEINDX word counts from the block: $3132)
        return self.obj[self.groups[g] * 16 + (self.index[t] - 1) * 16:], self.masktype[t]

    def _vtile(self, offset):
        """The picture at video memory offset `offset` (masktype $F0): the
        driver put VTILES's record n, 64 bytes of each plane, at $50 + n x
        $A0, and copies the 64 bytes in order, 4 to a line ($35C7)."""
        n, rest = divmod(offset - 0x50, 0xA0)
        if rest or not 0 <= n < 200:
            raise ValueError(f"VTILES offset ${offset:04x} is not a record's")
        return planar(self.vtiles[n * 256:(n + 1) * 256]), [1] * 256

    def raw(self, t):
        """(256 colour numbers, 256 drawn flags): the tile alone."""
        rec, mt = self.record(t)
        pix, solid = [0] * 256, [0] * 256
        if mt == 0xFF:
            return planar(rec), [1] * 256
        if mt == 0xF0:
            return self._vtile(rec[0] | rec[1] << 8)
        if mt == 0xFC:
            at = 0
            for y in range(16):
                m = rec[at] | rec[at + 1] << 8
                at += 2
                for x in range(16):
                    if m >> (15 - x) & 1:
                        pix[y * 16 + x], solid[y * 16 + x] = rec[at], 1
                        at += 1
            return pix, solid
        if mt == 0xF3:
            for y in range(16):
                m = int.from_bytes(rec[y * 4:y * 4 + 4], "big")
                for x in range(16):
                    if m >> (31 - 2 * x) & 1:
                        solid[y * 16 + x] = 1               # (colour 0)
            return pix, solid
        at = 0
        for s in range(4):
            kind = mt >> (6 - 2 * s) & 3
            x0 = 4 * s

            def put(y, m, w):
                ps = word_pixels(w & 0xFF, w >> 8)
                for k in range(4):
                    if m << (2 * k) & 0x80:
                        pix[y * 16 + x0 + k], solid[y * 16 + x0 + k] = ps[k], 1

            if kind == 0:
                for y in range(16):
                    put(y, 0xFF, rec[at] | rec[at + 1] << 8)
                    at += 2
            elif kind == 1:
                for y in range(16):
                    m = rec[at]
                    at += 1
                    if m:
                        put(y, m, rec[at] | rec[at + 1] << 8)
                        at += 2
            elif kind == 2:
                flags = rec[at] | rec[at + 1] << 8
                at += 2
                if not flags:
                    continue
                y = (rec[at] | rec[at + 1] << 8) // 0xA0
                n = rec[at + 2]
                at += 3
                m, w = 0, 0
                for _ in range(n):
                    if flags & 0x8000:
                        b = rec[at]
                        at += 1
                        if b:
                            m, w = b, rec[at] | rec[at + 1] << 8
                            at += 2
                            put(y, m, w)
                    elif m:
                        put(y, m, w)
                    flags = flags << 1 & 0xFFFF
                    y += 1
        return pix, solid

    def colour(self, v, frame):
        """A line-format pixel byte's colour in overlay frame `frame` ($3672:
        a byte with bit 7 set is looked up in U6PAL's table, from $30 + 28 x
        the frame, $4622)."""
        if v < 0x80:
            return v & 15
        return self.cycle[(v + 0x30 + 28 * frame) & 0xFF] & 15

    def decode(self, t):
        pix, solid = self.raw(t)
        if 16 <= t < 48:                                # a shore: over its water
            return self.shore(t - 16, self.water[t])
        if t == 0:
            # (the void beyond the map's edge: empty here, black on the ST.
            # Drawn as the cell's ground, so black, or the cell would keep
            # what was drawn there before. The other map tiles with holes
            # are masked pictures of things, banners or a fountain's spout,
            # and the empty ones are empty on the ST too.)
            pix, solid = [0] * 256, [1] * 256
        tile = as_tile([self.colour(v, 0) for v in pix], solid, t)
        tile.replace = self.frames(pix, solid)
        return tile

    def frames(self, pix, solid):
        """None, or (first line, lines, 8 frames x lines x 16 colours or None
        where the pixel does not change): the colour-cycled pixels."""
        lines = [y for y in range(16) if any(pix[y * 16 + x] >= 0x80 and solid[y * 16 + x]
                                             for x in range(16))]
        if not lines:
            return None
        y0, h = lines[0], lines[-1] - lines[0] + 1
        out = []
        for f in range(8):
            rows = []
            for y in range(y0, y0 + h):
                rows.append([self.colour(pix[y * 16 + x], f)
                             if pix[y * 16 + x] >= 0x80 and solid[y * 16 + x] else None for x in range(16)])
            out.append(rows)
        return (y0, h, out)

    def shore(self, i, picture):
        """Shore tile 16 + i over water tile `picture` ($38B5), whole."""
        spix, ssolid = self.raw(16 + i)
        wpix, _ = self.raw(picture)
        pix = [self.colour(p if s else w, 0) for p, s, w in zip(spix, ssolid, wpix)]
        tile = as_tile(pix, [1] * 256, 16 + i)
        tile.replace = None
        return tile


def as_tile(pix, solid, t):
    """A u6st.Tile from colours and coverage, with the kind, first line and
    lines TILES.GS wants from where it covers its cell."""
    tile = u6st.Tile()
    tile.pix, tile.solid = bytearray(pix), bytearray(solid)
    tile.anim, tile.raw_or, tile.source, tile.offset = None, 0, "pc98", t
    if all(solid):
        tile.kind, tile.y0, tile.h = u6st.OPAQUE, 0, 16
        return tile
    lines = [y for y in range(16) if any(solid[y * 16:y * 16 + 16])]
    left = any(solid[y * 16 + x] for y in range(16) for x in range(8))
    right = any(solid[y * 16 + x] for y in range(16) for x in range(8, 16))
    tile.kind = u6st.MASK_WIDE if left and right else u6st.MASK_LEFT if left else u6st.MASK_RIGHT
    tile.y0, tile.h = (lines[0], lines[-1] - lines[0] + 1) if lines else (0, 0)
    return tile


# ---- pictures: the frame, the spellbook's parchment, the portraits ----

def rle(src, x, y, w, h):
    """The game's run-length pictures (GAME.EXE $2C93:$000A): four planes of
    the 640x400 screen, from byte column x of line y, each line 80 bytes of
    which the first w are drawn, h lines. A byte n: with bit 7, n & $3F
    columns of 4 bytes (a byte of each plane), each its own with bit 6, else
    one repeated; without, n columns as the line above has them. Returns
    the 4 planes, 80 x 400 bytes each."""
    planes = [bytearray(80 * 400) for _ in range(4)]
    si, di, end, col = 0, y * 80 + x, (y + h) * 80, 0
    while di < end:
        c = src[si]
        si += 1
        if c & 0x80:
            vals = [src[si:si + 4]]
            for _ in range(c & 0x3F):
                if c & 0x40:
                    vals = [src[si:si + 4]]
                    si += 4
                if col < w:
                    for p in range(4):
                        planes[p][di] = vals[0][p]
                di, col = di + 1, (col + 1) % 80
            if not c & 0x40:
                si += 4
        else:
            for _ in range(c):
                if col < w:
                    for p in range(4):
                        planes[p][di] = planes[p][di - 80]
                di, col = di + 1, (col + 1) % 80
    return planes


def halve(planes, x0, y0, w, h, palette):
    """The 640x400 dots (x0, y0, w x h, even) as w/2 x h/2 pixels: each the
    colour most of its 2x2 dots have, the darker one when two tie (a line
    one dot wide stays)."""
    lum = [3 * (c >> 8) + 6 * (c >> 4 & 15) + (c & 15) for c in palette]

    def dot(x, y):
        return sum(1 << p for p in range(4) if planes[p][y * 80 + x // 8] >> (7 - x % 8) & 1)

    out = []
    for y in range(y0, y0 + h, 2):
        for x in range(x0, x0 + w, 2):
            n = {}
            for c in (dot(x, y), dot(x + 1, y), dot(x, y + 1), dot(x + 1, y + 1)):
                n[c] = n.get(c, 0) + 1
            out.append(max(n, key=lambda c: (n[c], -lum[c])))
    return out


# A colour number 0-15 as a byte of the MS-DOS game's 256 that the ST's
# table (u6st.PIXMAP_COLOURS, the IIGS's pixmap_colour) turns into it: so
# the PC-98's pictures go in the ST's pixmap files and the program is the
# same for both.
AS_PIXMAP = bytes(u6st.PIXMAP_COLOURS.index(c) for c in range(16))


def frame(root, palette):
    """SCREEN.98 as 320x200 colour numbers (GAME.EXE draws it at 0, 0, 80
    bytes x 400 lines)."""
    return halve(rle(u6st.lzw(read(root, "SCREEN.98")), 0, 0, 80, 400), 0, 0, 640, 400, palette)


SCROLL_LINES = 82                       # the ST's NEWMAGIC.BMP's height


def scroll(root, palette):
    """SCROLL.98 (at byte 42, line 12, 36 bytes x 156 lines: pixels 168, 6,
    144 x 78) as the ST's NEWMAGIC.BMP's 144 x 82, which the spell list's
    lines are laid out in: plain lines from its middle said again."""
    pix = halve(rle(u6st.lzw(read(root, "SCROLL.98")), 42, 12, 36, 156), 336, 12, 288, 156, palette)
    rows = [pix[i:i + 144] for i in range(0, len(pix), 144)]
    mid = len(rows) // 2
    rows = rows[:mid] + [rows[mid]] * (SCROLL_LINES - len(rows)) + rows[mid:]
    return 144, len(rows), [c for r in rows for c in r]


def pixmap_file(w, h, pix):
    """A .BMP as the game reads it: LZW of the width, the height and a byte
    a pixel."""
    return u6st.lzw_pack(struct.pack("<HH", w, h) + bytes(AS_PIXMAP[c] for c in pix))


def portraits(root, name):
    """PORTRAIT.A/B/Z in the ST's form: the same offsets table and 56 x 64
    LZW items, the PC-98's colour numbers written as pixmap bytes."""
    d = read(root, name)
    count = struct.unpack_from("<L", d, 0)[0] // 4
    items = []
    for i in range(count):
        o = struct.unpack_from("<L", d, 4 * i)[0]
        items.append(u6st.lzw_pack(bytes(AS_PIXMAP[c & 15] for c in u6st.lzw(d[o:]))))
    out, at = bytearray(), 4 * count
    for it in items:
        out += struct.pack("<L", at)
        at += len(it)
    return bytes(out) + b"".join(items)


def pictures(root, out_dir, suffix=""):
    """The PC-98 volume's pictures, as the IIGS's files of those names."""
    pal = palette(root)
    os.makedirs(out_dir, exist_ok=True)
    pix = frame(root, pal)
    with open(os.path.join(out_dir, "PAPER.GS" + suffix), "wb") as f:
        f.write(bytes(pix[i] << 4 | pix[i + 1] for i in range(0, 64000, 2)))
    with open(os.path.join(out_dir, "NEWMAGIC.BMP" + suffix), "wb") as f:
        f.write(pixmap_file(*scroll(root, pal)))
    for n in ("PORTRAIT.A", "PORTRAIT.B", "PORTRAIT.Z"):
        with open(os.path.join(out_dir, n + suffix), "wb") as f:
            f.write(portraits(root, n))
    with open(os.path.join(out_dir, "POINTERS.MAP" + suffix), "wb") as f:
        f.write(pointer_colours(pal))


def nearest(colour, palette):
    """The number of the colour of `palette` nearest `colour` ($0RGB)."""
    def d(a, b):
        return sum((((a >> k) & 15) - ((b >> k) & 15)) ** 2 * w for k, w in ((8, 3), (4, 4), (0, 2)))
    return min(range(16), key=lambda i: d(colour, palette[i]))


def pointer_colours(palette):
    """DATA/POINTERS.MAP (src/engine/mouse.c): the mouse pointers are the
    ST's pictures in its colour numbers (greys); each as the nearest of
    this palette's. (The PC-98's own pointers, U6CURS.GRP, are drawn at its
    640 x 400 in a format of their own.)"""
    return bytes(nearest(c, palette) for c in u6st.PALETTE)


def atlas(tiles, st=None):
    pal = [bytes(u6st.rgb(c)) for c in tiles.palette]
    stpal = [bytes(u6st.rgb(c)) for c in u6st.PALETTE]
    hole = (bytes((255, 0, 255)), bytes((200, 0, 200)))
    rows = []
    for ty in range(NTILES // 32):
        sets = [(tiles, pal)] + ([(st, stpal)] if st else [])
        for src, p in sets:
            dec = [src.decode(ty * 32 + tx) for tx in range(32)]
            for y in range(16):
                r = bytearray()
                for t in dec:
                    for x in range(16):
                        i = y * 16 + x
                        r += p[t.pix[i]] if t.solid[i] else hole[(x // 4 + y // 4) & 1]
                rows.append(r)
        if st:
            rows += [bytearray(b"\x28" * (512 * 3))] * 2
    return u6st.png(512, len(rows), rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("atlas")
    a.add_argument("pc98")
    a.add_argument("out")
    a.add_argument("--st")
    p = sub.add_parser("pictures")
    p.add_argument("pc98")
    p.add_argument("out")
    c = sub.add_parser("compare")
    c.add_argument("pc98")
    c.add_argument("data")
    args = ap.parse_args()
    if args.cmd == "pictures":
        pictures(args.pc98, args.out, "#060000")
        return
    tiles = Tiles(args.pc98)
    if args.cmd == "atlas":
        open(args.out, "wb").write(atlas(tiles, u6st.Tiles(args.st) if args.st else None))
    else:
        st = u6st.Tiles(args.data)
        same = differ = 0
        worst = []
        for t in range(NTILES):
            a, b = tiles.decode(t), st.decode(t)
            d = sum(1 for i in range(256) if a.solid[i] != b.solid[i])
            if d:
                differ += 1
                worst.append((d, t))
            else:
                same += 1
        worst.sort(reverse=True)
        print(f"coverage the same as the ST's: {same} tiles; different: {differ}")
        print("most different (pixels, tile):", worst[:40])


if __name__ == "__main__":
    main()
