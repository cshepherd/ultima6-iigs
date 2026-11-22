"""Readers for the Atari ST Ultima VI data files (host side).

The formats are documented in docs/TILE_FORMAT.md; every statement there is
taken from GAME.PRG's own code (../ultimavi-decomp/asm/GAME.s, the loader
fun_0323e8 and the blitter GR_2D_putTile / GR_42_putTileOffscreen).
"""
import os
import struct
import zlib

# PAL_current, GAME.PRG text+0x3da02: 16 big-endian words, 4 bits a channel
# (0x0RGB). The ST rotates each nibble into STe order before Setpalette
# (PAL_toSTeNibbles); a plain ST then shows the top 3 bits. The IIGS takes
# these words as they are.
PALETTE = (0x000, 0xCAA, 0x0A0, 0x222, 0x117, 0x04D, 0xD00, 0x59F,
           0x542, 0xE50, 0x766, 0xD3D, 0x5F5, 0x060, 0xFD8, 0xFFF)

# dat_03d63e, GAME.PRG text+0x3d63e: the pixmap files (PAPER.BMP, the
# portraits, ...) hold one byte a pixel, a colour of the MS-DOS game's 256;
# the ST's GR_18_drawPixmap draws each through this table, as one of its 16.
# (The low 4 bits: two entries of the ST's table are 20, of which its code
# uses 4.)
PIXMAP_COLOURS = bytes.fromhex(
    "00040205080b090108050c07060b0e0f0f0f01010101010a0a0a080803030000"
    "0e0e09090906060606060608080800000f0f0e0e0e0909090909060608080000"
    "090909090909060606080808000000000f0f0e0e0c0c0c0c0c0c0202020d0d00"
    "0f0f0c0c0c0c0c0c0c0c0202020d0d000f070707050505050505040404040400"
    "010109090909090909090908080800000f0b0b0b0b0b0b0b0b0b0b0b0b0b0000"
    "0e0e0e0e0e0e0e0101010109090908080e0e0e0e010101010909090908080000"
    "0c0c0c0c0c0c0c020202020d0d0000000f0f0101010101010a0a0a0808030300"
    "090909090606060607070505050504040b0b0b0b090908080c0c02020000000f")

NTILES = 2048
ANIM_FRAMES = 8                           # fun_0322e8: frame = n & 7

# masktype & 3
OPAQUE, MASK_RIGHT, MASK_LEFT, MASK_WIDE = 0, 1, 2, 3
HAS_ANIM = 4                              # masktype bit 2


def find(root, name):
    """A game file under root: the ST extraction (disk1..4), a flat folder,
    or the staged folder (NAME#060000). name may hold a '/'."""
    cands = [os.path.join(root, name), os.path.join(root, name + "#060000")]
    cands += [os.path.join(root, d, name) for d in ("disk1", "disk2", "disk3", "disk4")]
    for c in cands:
        if os.path.isfile(c):
            return c
    raise FileNotFoundError(f"{name} not found under {root}")


def read(root, name):
    with open(find(root, name), "rb") as f:
        return f.read()


def lzw(data):
    """The game's LZW (LZW_readCompressed): a 4-byte little-endian length,
    then codes read least significant bit first, 9 bits growing to 12;
    $100 resets the dictionary, $101 ends, new codes start at $102."""
    size = struct.unpack_from("<I", data, 0)[0]
    src = data[4:] + b"\0\0\0"
    out = bytearray()
    bits, width, free, limit = 0, 9, 0x102, 0x200
    prefix, suffix = {}, {}
    prev = None

    def code():
        nonlocal bits
        i = bits >> 3
        v = (src[i] | src[i + 1] << 8 | src[i + 2] << 16) >> (bits & 7)
        bits += width
        return v & ((1 << width) - 1)

    def string(c):
        s = bytearray()
        while c > 0xFF:
            s.append(suffix[c])
            c = prefix[c]
        s.append(c)
        s.reverse()
        return s

    while True:
        c = code()
        if c == 0x100:
            width, free, limit = 9, 0x102, 0x200
            prefix, suffix = {}, {}
            c = code()
            out.append(c)
            prev = c
            continue
        if c == 0x101:
            break
        if c < free:
            s = string(c)
            out += s
        else:
            if c != free:
                raise ValueError("lzw: code beyond the dictionary")
            s = string(prev)
            out += s
            out.append(s[0])
        prefix[free], suffix[free] = prev, s[0]
        free += 1
        if free >= limit and width < 12:
            width += 1
            limit *= 2
        prev = c
    if len(out) != size:
        raise ValueError(f"lzw: {len(out)} bytes, header says {size}")
    return bytes(out)


def lzw_pack(data):
    """data packed so that lzw() (the game's reader) gives it back: $100
    first (the reader's dictionary starts there), a code's width as the
    reader will have it when it reads it, and $100 again before the
    dictionary would pass 12 bits."""
    out, acc, nbits = bytearray(struct.pack("<I", len(data))), 0, 0
    width, limit, free, n = 9, 0x200, 0x102, 0

    def emit(c):
        nonlocal acc, nbits, width, limit, free, n
        acc |= c << nbits
        nbits += width
        while nbits >= 8:
            out.append(acc & 0xFF)
            acc >>= 8
            nbits -= 8
        if c in (0x100, 0x101):
            n = 0
            if c == 0x100:
                width, limit, free = 9, 0x200, 0x102
            return
        if n:                                   # (the reader adds an entry from its second code on)
            free += 1
            if free >= limit and width < 12:
                width += 1
                limit *= 2
        n += 1

    if data:
        emit(0x100)
    table, nxt, w = {}, 0x102, b""
    for b in data:
        wc = w + bytes([b])
        if not w or wc in table:
            w = wc
            continue
        emit(table[w] if len(w) > 1 else w[0])
        table[wc] = nxt
        nxt += 1
        w = bytes([b])
        if nxt >= 0xFFE:                        # (full: start again, as the reader will;
            emit(0x100)                         # w, a byte, is the literal it reads next)
            table, nxt = {}, 0x102
    if w:
        emit(table[w] if len(w) > 1 else w[0])
    emit(0x101)
    if nbits:
        out.append(acc & 0xFF)
    return bytes(out)


# GR_3F (GAME.PRG fun_0322ca, text+0x322ca): tiles 16-47, the shores, each
# show a water tile's current picture through a mask. SHORE_SOURCE is the
# water tile of each (the program's table at text+0x321a2, as tile numbers;
# the one at text+0x321e2 is 16, 17, ... 47).
SHORE_FIRST = 16
SHORE_SOURCE = (11, 11, 13, 13, 15, 15, 9, 9, 13, 15, 11, 9, 11, 13, 15, 9,
                13, 15, 15, 9, 9, 11, 11, 13, 9, 11, 15, 13, 13, 15, 9, 11)


class Tile:
    """One decoded tile. pix: 256 colour numbers (row major); solid: 256
    flags, 1 where the tile replaces the background (the rest keeps it).
    kind: masktype & 3; y0, h: the lines stored. anim: None, or (y0, h,
    frames) with frames[f] = h rows of 16 bits: pixels whose colour gets
    bit 3 set in frame f. raw_or: 1 if some plane bit lies under a
    keep-background mask bit (the ST ORs it into the background). replace:
    the PC-98's tiles only (pc98.py): None, or (y0, h, frames) with
    frames[f] = h rows of 16 colours, or None where the pixel stays."""
    __slots__ = ("kind", "y0", "h", "pix", "solid", "anim", "raw_or", "source", "offset", "replace")


class Tiles:
    def __init__(self, root):
        self.masktype = lzw(read(root, "MASKTYPE.EGA"))
        if len(self.masktype) != NTILES:
            raise ValueError("MASKTYPE.EGA: not 2048 bytes")
        self.index = struct.unpack(f"<{NTILES}H", read(root, "TILEINDX.EGA"))
        m = read(root, "MAPTILES.EGA")
        self.plane = struct.unpack_from("<H", m, 0)[0]      # bytes per plane
        self.map = m[2:]
        if len(self.map) != 5 * self.plane:
            raise ValueError("MAPTILES.EGA: length is not 2 + 5 * plane size")
        self.obj = read(root, "OBJTILES.EGA")
        a = read(root, "ANIMMASK.EGA")
        n1 = struct.unpack_from("<H", a, 0)[0]
        n2 = struct.unpack_from("<H", a, 2 + n1)[0]
        self.anim1, self.anim2 = a[2:2 + n1], a[4 + n1:4 + n1 + n2]
        if 4 + n1 + n2 != len(a):
            raise ValueError("ANIMMASK.EGA: lengths do not add up")

    def where(self, t):
        """('map' | 'obj', byte offset) of tile t's record."""
        v = self.index[t]
        return ("obj", v * 16) if v < 0x5FFF else ("map", v - 0x6000)

    def _anim(self, ref):
        if ref < 0xFC00:
            buf, o = self.anim1, (ref + 0x4D00) & 0xFFFF
        else:
            buf, o = self.anim2, (ref + 0x0400) & 0xFFFF
        y0, h = buf[o], buf[o + 1]
        frames = []
        for f in range(ANIM_FRAMES):
            at = o + 2 + f * h * 2
            frames.append([buf[at + 2 * i] << 8 | buf[at + 2 * i + 1] for i in range(h)])
        return (y0, h, frames)

    def shore(self, i, picture):
        """Tile SHORE_FIRST + i as GR_3F leaves it while its water tile
        shows tile `picture`: the ST's copy, word for word, on a copy of
        MAPTILES. In each of the file's five blocks, words of the water's
        record replace the shore's where a mask has 1 bits: dest = (source
        & mask) | (dest & ~mask), both counted from the records' first
        word. The mask is in ANIMMASK's table 2, which starts with a
        little-endian word per shore: the mask is at that + $400 (mod
        $10000): a byte offset into the record's words, a word count, the
        big-endian mask words."""
        ref = self.anim2[2 * i] | self.anim2[2 * i + 1] << 8
        o = (ref + 0x400) & 0xFFFF
        start, words = self.anim2[o], self.anim2[o + 1]
        (ks, src), (kd, dst) = self.where(picture), self.where(SHORE_FIRST + i)
        if ks != "map" or kd != "map":
            raise ValueError(f"shore {i}: tile {picture} or {SHORE_FIRST + i} is not in MAPTILES")
        m = bytearray(self.map)
        for p in range(5):
            a, b = src + 2 + p * self.plane + start, dst + 2 + p * self.plane + start
            for k in range(words):
                for j in (0, 1):                # a word, byte by byte
                    mask = self.anim2[o + 2 + 2 * k + j]
                    m[b + 2 * k + j] = (m[a + 2 * k + j] & mask) | (m[b + 2 * k + j] & ~mask & 0xFF)
        return self.decode(SHORE_FIRST + i, m)

    def decode(self, t, maptiles=None):
        """Tile t. maptiles: other bytes to read as MAPTILES (shore())."""
        mt = self.masktype[t]
        kind = mt & 3
        src, off = self.where(t)
        tile = Tile()
        tile.kind, tile.source, tile.offset = kind, src, off
        tile.pix, tile.solid = bytearray(256), bytearray(256)
        tile.anim, tile.raw_or = None, 0
        if kind == OPAQUE:
            if src != "map":
                raise ValueError(f"tile {t}: opaque but not in MAPTILES")
            b, n = maptiles or self.map, self.plane
            y0, h = b[off], b[off + 1]
            for line in range(h):
                for p in range(4):
                    at = off + 2 + 2 * line + p * n
                    w = b[at] << 8 | b[at + 1]
                    for x in range(16):
                        if w >> (15 - x) & 1:
                            tile.pix[(y0 + line) * 16 + x] |= 1 << p
                for x in range(16):
                    tile.solid[(y0 + line) * 16 + x] = 1
            end = off + 2 + 2 * h
        else:
            if src != "obj":
                raise ValueError(f"tile {t}: masked but not in OBJTILES")
            b = self.obj
            y0, h = b[off], b[off + 1]
            wide = kind == MASK_WIDE
            nb = 2 if wide else 1                           # bytes a line
            x0 = 8 if kind == MASK_RIGHT else 0
            keep = bytearray(256)                           # 1: background shows
            at = off + 3
            for line in range(h):
                for k in range(nb):
                    m = b[at + line * nb + k]
                    for x in range(8):
                        keep[(y0 + line) * 16 + x0 + 8 * k + x] = m >> (7 - x) & 1
            at += h * nb
            while b[at] != 0xFF:
                p = b[at]
                if p > 3:
                    raise ValueError(f"tile {t}: plane {p}")
                at += 1
                for line in range(h):
                    for k in range(nb):
                        v = b[at + line * nb + k]
                        for x in range(8):
                            if v >> (7 - x) & 1:
                                i = (y0 + line) * 16 + x0 + 8 * k + x
                                tile.pix[i] |= 1 << p
                                if keep[i]:
                                    tile.raw_or = 1
                at += h * nb
            end = at + 1
            for line in range(h):
                for x in range(8 * nb):
                    i = (y0 + line) * 16 + x0 + x
                    tile.solid[i] = 0 if keep[i] else 1
        tile.y0, tile.h = y0, h
        if mt & HAS_ANIM:
            tile.anim = self._anim(b[end] | b[end + 1] << 8)
        return tile


class AnimData:
    """ANIMDATA (LoadTileTables, GAME.PRG text+0x315cc): a count, then four
    32-entry tables: the tile each animation shows through (D_67E4), its
    first picture (D_9DF5), and a mask and a shift for its frame counter.
    The words are big-endian: the ST reads them straight into shorts."""

    def __init__(self, root):
        d = read(root, "ANIMDATA")
        if len(d) != 2 + 64 + 64 + 32 + 32:
            raise ValueError("ANIMDATA: not 194 bytes")
        self.count = struct.unpack_from(">H", d, 0)[0]
        self.tile = struct.unpack_from(">32H", d, 2)
        self.first = struct.unpack_from(">32H", d, 66)
        self.mask, self.shift = d[130:162], d[162:194]

    def pictures(self, tile):
        """Every picture tile `tile` can show (TickAnimations, MS-DOS
        C_0A33_0005: first + ((counter & mask) >> shift)), in order."""
        i = self.tile.index(tile, 0, self.count)
        return sorted({self.first[i] + ((c & self.mask[i]) >> self.shift[i]) for c in range(256)})

    def start(self):
        """{tile: picture} as main() leaves the tile table (GR_4B for each
        entry; GR_4B ignores a picture of 512 or more)."""
        return {self.tile[i]: self.first[i] for i in range(self.count) if self.first[i] < 0x200}


def tile_frame(tile, frame):
    """tile's pixels with animation frame `frame` applied (a copy)."""
    pix = bytearray(tile.pix)
    if tile.anim:
        y0, h, frames = tile.anim
        for i, row in enumerate(frames[frame & 7]):
            for x in range(16):
                if row >> (15 - x) & 1:
                    pix[(y0 + i) * 16 + x] |= 8
    return pix


def rgb(colour):
    """A PALETTE word as 8-bit (r, g, b)."""
    return ((colour >> 8 & 15) * 17, (colour >> 4 & 15) * 17, (colour & 15) * 17)


def png(width, height, rows):
    """rows: height byte strings of width RGB triples -> PNG bytes."""
    def chunk(kind, body):
        c = kind + body
        return struct.pack(">I", len(body)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)
    raw = b"".join(b"\0" + bytes(r) for r in rows)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))
