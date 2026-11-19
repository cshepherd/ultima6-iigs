#!/usr/bin/env python3
"""The picture libraries of the ST's intro and ending (END.NEW, and the .NEW
files U.PRG loads): LZW-packed, then a table of 32-bit offsets and shapes.

    shapes.py list DATA NAME                the shapes of a library
    shapes.py gs DATA NAME OUT ODD,...      the library as the IIGS programs read it
                                            (src/cine/shape.c): ODD names the shapes
                                            drawn at odd x, "N" (only there) or "N+"
                                            (at even x as well)
    shapes.py png DATA NAME PRG OUT_DIR     each as OUT_DIR/NAME-NN.png, in the
                                            palette at PRG's "Palettes"
                                            (END.PRG; 16 words, 4 bits a channel)
    shapes.py shp DATA NAME OUT             the library as the introduction reads
                                            it (src/cine/shapes.c)
    shapes.py overlay DATA NAME OUT         a whole-screen picture that is laid
                                            over others (INTRO_2A.NEW), with its mask
    shapes.py pic DATA NAME OUT             a whole-screen picture (INTRO_1A.NEW:
                                            LZW-packed, 32,000 bytes as the ST's
                                            screen has them) as the IIGS's screen
                                            has it, after eight bytes that say
                                            what the file is

A shape (GR_drawShape, END.PRG text+0x6124, the same code in U.PRG): five
big-endian words, x origin, width - 1, y origin, height - 1, and which
bitplanes it has (bits 0 to 3; bit 4 is one more plane in the file that
the drawing steps over); then each plane it has, whole, one after the
other, a row being ((width - 1) >> 4) + 1 words; then a plane of the same
size that is its mask (1: the shape's own pixel). A plane it does not
have is all 0. It is drawn with its origin at the place asked for, a
whole word at a time: a mask bit past the stated width is drawn too (one
shape of END.NEW has some), and such a shape is given its true width
here.

DATA is the extracted ST disks (or the staged build/data); files are
found by name anywhere under it.

The IIGS file ("gs"), little-endian: a word, the number of shapes; for
each, 16 bytes: width, height, bytes a row at even x, bytes a row at odd
x (0: not made for that), and two 32-bit offsets into the file, the
shape for even x and for odd x. A shape there is its rows top to bottom,
each row its pixels (two a byte, the left one in the high half, 0 where
the shape has none) and then as many bytes of mask ($F in a half where
the shape has a pixel). For odd x the row starts with a half that is not
the shape's, so that a shape is always drawn from a whole byte: the
screen's own layout, and no shifting on the IIGS. Each shape is under
64 KB (the screen-sized one is 64,000 bytes), and is read into a block
of its own.

The introduction's file ("shp"), little-endian, is plainer, and any shape
can be drawn anywhere from it: a word, the number of shapes; for each, 16
bytes: x origin, y origin, width, height, bytes a row ((width + 1) / 2),
flags (bit 0: every pixel is the shape's own, and it has no mask), and a
32-bit offset into the file. A shape there is all its rows of pixels (two
a byte, the left one in the high half, 0 where the shape has none), and
then, unless it has no mask, as many rows of mask ($F in a half where the
shape has a pixel). The program shifts by half a byte itself to draw at
an odd x.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import u6st  # noqa: E402

END_PALETTES = 0xC6F6                   # END.PRG text+: "Palettes" (../ultimavi-decomp symbols/END.auto.csv)


class Shape:
    """x0, y0: origin; width, height; pixels[y][x]: colour 0..15, or None
    where the mask is clear."""

    def __init__(self, lib, at):
        self.x0, w, self.y0, h, planes = struct.unpack_from(">hhhhH", lib, at)
        self.width, self.height = w + 1, h + 1
        words = (w >> 4) + 1
        size = words * 2 * self.height
        at += 10
        got = []
        for bit in range(4):
            if planes >> bit & 1:
                got.append(lib[at:at + size])
                at += size
            else:
                got.append(bytes(size))
        if planes & 0x10:               # a fifth plane, which GR_drawShape steps over
            at += size
        mask = lib[at:at + size]
        self.end = at + size
        # The ST draws whole words: a mask bit set past the stated width is
        # a pixel drawn all the same. The width here takes those in.
        for y in range(self.height):
            row = int.from_bytes(mask[y * words * 2:(y + 1) * words * 2], "big")
            pad = words * 16 - self.width
            while pad and row & ((1 << pad) - 1):
                self.width += 1
                pad -= 1
        self.pixels = []
        for y in range(self.height):
            row = []
            for x in range(self.width):
                i, bit = y * words * 2 + (x >> 3), 0x80 >> (x & 7)
                if mask[i] & bit:
                    row.append(sum(1 << p for p in range(4) if got[p][i] & bit))
                else:
                    row.append(None)
            self.pixels.append(row)


def library(data, name):
    """The shapes of a library file."""
    lib = u6st.lzw(u6st.read(data, name))
    count = struct.unpack_from(">I", lib, 0)[0] // 4
    return [Shape(lib, o) for o in struct.unpack_from(f">{count}I", lib, 0)]


def gs_rows(shape, odd):
    """A shape's rows for the IIGS: pixels then mask, a row at a time."""
    pad = [None] if odd else []
    out = bytearray()
    for row in shape.pixels:
        row = pad + row
        if len(row) & 1:
            row = row + [None]
        data = bytes((row[i] or 0) << 4 | (row[i + 1] or 0) for i in range(0, len(row), 2))
        mask = bytes((0xF0 if row[i] is not None else 0) | (0x0F if row[i + 1] is not None else 0)
                     for i in range(0, len(row), 2))
        out += data + mask
    return bytes(out)


def gs_file(shapes, odd, both):
    """The IIGS file's bytes. odd: the shapes drawn at odd x; both: those of
    them drawn at even x too."""
    head = 2 + 16 * len(shapes)
    body, table = bytearray(), bytearray()
    for i, s in enumerate(shapes):
        even_at = odd_at = even_bytes = odd_bytes = 0
        if i not in odd or i in both:
            even_at, even_bytes = head + len(body), (s.width + 1) // 2
            body += gs_rows(s, False)
        if i in odd:
            odd_at, odd_bytes = head + len(body), (s.width + 2) // 2
            body += gs_rows(s, True)
        if max(even_bytes, odd_bytes) * 2 * s.height > 0xFFFF:
            sys.exit(f"shapes: shape {i} is over 64 KB")
        table += struct.pack("<HHHHII", s.width, s.height, even_bytes, odd_bytes, even_at, odd_at)
    return struct.pack("<H", len(shapes)) + bytes(table) + bytes(body)


def shp_file(shapes):
    """The introduction's file."""
    head = 2 + 16 * len(shapes)
    body, table = bytearray(), bytearray()
    for i, s in enumerate(shapes):
        rb = (s.width + 1) // 2
        opaque = all(p is not None for row in s.pixels for p in row) and not s.width & 1
        pix, mask = bytearray(), bytearray()
        for row in s.pixels:
            row = row + [None] * (len(row) & 1)
            pix += bytes((row[k] or 0) << 4 | (row[k + 1] or 0) for k in range(0, len(row), 2))
            mask += bytes((0xF0 if row[k] is not None else 0) | (0x0F if row[k + 1] is not None else 0)
                          for k in range(0, len(row), 2))
        if rb * s.height * (1 if opaque else 2) > 0xFFFF:
            sys.exit(f"shapes: shape {i} is over 64 KB")
        table += struct.pack("<hhHHHHI", s.x0, s.y0, s.width, s.height, rb, 1 if opaque else 0,
                             head + len(body))
        body += pix if opaque else pix + mask
    return struct.pack("<H", len(shapes)) + bytes(table) + bytes(body)


def pic_file(planar):
    """An ST low-resolution screen (200 lines of 20 groups of four words,
    one a bitplane) as 32,000 bytes of the IIGS's."""
    if len(planar) != 32000:
        sys.exit("shapes: not a whole-screen picture")
    out = bytearray(32000)
    for g in range(4000):
        p = struct.unpack_from(">4H", planar, g * 8)
        for k in range(8):
            hi = sum((p[b] >> (15 - 2 * k) & 1) << b for b in range(4))
            lo = sum((p[b] >> (14 - 2 * k) & 1) << b for b in range(4))
            out[g * 8 + k] = hi << 4 | lo
    # Eight bytes first, so that the file never starts with 512 zeros:
    # cadius leaves an all-zero block out of a file (a "sparse" file), and
    # GS/OS reads every such block of a file as the volume's block 0 when
    # the file's first block is one of them (ProDOS itself never makes
    # such a file; tools/cadius_strict.sh refuses to).
    return PIC_HEAD + bytes(out)


PIC_HEAD = b"U6PICT\x00\x01"


def overlay_file(planes):
    """INTRO_2A.NEW: a whole screen as four bitplanes one after another
    (8,000 bytes each; U.PRG FX_buildMask and FX_maskedCopy, text+0x10f34
    and 0x10ecc, lay it over the page wherever its pixel is not 0): the
    eight bytes, the 32,000 bytes of the IIGS's screen, and as many of
    mask ($F in a half where the pixel is not 0)."""
    if len(planes) != 32000:
        sys.exit("shapes: not a whole-screen overlay")
    pix, mask = bytearray(32000), bytearray(32000)
    for i in range(8000):
        b = [planes[i + 8000 * p] for p in range(4)]
        for k in range(4):
            hi = sum((b[p] >> (7 - 2 * k) & 1) << p for p in range(4))
            lo = sum((b[p] >> (6 - 2 * k) & 1) << p for p in range(4))
            pix[i * 4 + k] = hi << 4 | lo
            mask[i * 4 + k] = (0xF0 if hi else 0) | (0x0F if lo else 0)
    return PIC_HEAD + bytes(pix) + bytes(mask)


def palette(prg, at=END_PALETTES, n=0):
    """Palette n at a program's table: 16 words 0x0RGB."""
    body = open(prg, "rb").read()[28:]
    return struct.unpack_from(">16H", body, at + 32 * n)


def main():
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == "list":
        for i, s in enumerate(library(a[1], a[2])):
            print(f"{i:2d}: {s.width} x {s.height}, origin {s.x0},{s.y0}, "
                  f"{sum(p is not None for row in s.pixels for p in row)} pixels")
    elif len(a) == 5 and a[0] == "gs":
        names = [n for n in a[4].split(",") if n]
        odd = {int(n.rstrip("+")) for n in names}
        both = {int(n[:-1]) for n in names if n.endswith("+")}
        out = gs_file(library(a[1], a[2]), odd, both)
        open(a[3], "wb").write(out)
        print(f"shapes: {a[3]}, {len(out)} bytes")
    elif len(a) == 4 and a[0] == "shp":
        out = shp_file(library(a[1], a[2]))
        open(a[3], "wb").write(out)
        print(f"shapes: {a[3]}, {len(out)} bytes")
    elif len(a) == 4 and a[0] == "pic":
        out = pic_file(u6st.lzw(u6st.read(a[1], a[2])))
        open(a[3], "wb").write(out)
        print(f"shapes: {a[3]}, {len(out)} bytes")
    elif len(a) == 4 and a[0] == "overlay":
        out = overlay_file(u6st.lzw(u6st.read(a[1], a[2])))
        open(a[3], "wb").write(out)
        print(f"shapes: {a[3]}, {len(out)} bytes")
    elif len(a) == 5 and a[0] == "png":
        pal = palette(a[3])
        os.makedirs(a[4], exist_ok=True)
        stem = os.path.splitext(os.path.basename(a[2]))[0]
        for i, s in enumerate(library(a[1], a[2])):
            rows = [b"".join(bytes(u6st.rgb(pal[p])) if p is not None else b"\xff\x00\xff" for p in row)
                    for row in s.pixels]
            open(os.path.join(a[4], f"{stem}-{i:02d}.png"), "wb").write(u6st.png(s.width, s.height, rows))
        print(f"shapes: {a[4]}/{stem}-NN.png (magenta: not the shape's)")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
