#!/usr/bin/env python3
"""Draw the game's map view, and the world, with the host's tile decoder.

    scene.py render   DATA OUT.png --st-ram DIR [--raw FILE] [--scale N]
    scene.py worldmap DATA OUT.png [--level Z]

render: the 11x11 view as the game's DrawMapArea draws it (GAME.PRG
text+0x10c2), from the game's own view buffers in a snapshot of the
original (tools/oracle/st_frame.py capture DIR): Tile_11x11, the base tile
of each cell; Obj_11x11, the head of each cell's list of things on top;
the list, a tile (D_D5DC) and a next index (D_E5E0) per entry; with the
overlay frame and the tile remaps in force at that moment. --raw writes
the 176x176 colour numbers, which st_frame.py compare checks against the
ST's screen: the tile decoder (u6st.py) tested against the original.

worldmap: one pixel a tile, each tile's most common colour: a check of the
MAP and CHUNKS readers below (the surface is 64 areas of 16x16 chunk
numbers, 12 bits each, then 5 dungeon levels of 32x32; a chunk is 8x8 tile
bytes).
"""
import argparse
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "oracle"))
import u6st  # noqa: E402

VIEW = 11


class World:
    def __init__(self, root):
        self.root = root
        self.map = u6st.read(root, "MAP")
        self.chunks = u6st.read(root, "CHUNKS")
        if len(self.map) != 64 * 384 + 5 * 1536 or len(self.chunks) != 65536:
            raise ValueError("MAP or CHUNKS: unexpected size")

    @staticmethod
    def _entry(buf, base, i):
        b = buf[base + (i >> 1) * 3: base + (i >> 1) * 3 + 3]
        return (b[1] >> 4 | b[2] << 4) if i & 1 else (b[0] | (b[1] & 15) << 8)

    def tile(self, x, y, z):
        """The base tile at (x, y) on level z (0: the surface)."""
        if z == 0:
            x &= 1023
            y &= 1023
            area = (y >> 7) * 8 + (x >> 7)
            chunk = self._entry(self.map, area * 384, ((y >> 3) & 15) * 16 + ((x >> 3) & 15))
        else:
            x &= 255
            y &= 255
            chunk = self._entry(self.map, 64 * 384 + (z - 1) * 1536, (y >> 3) * 32 + (x >> 3))
        return self.chunks[chunk * 64 + (y & 7) * 8 + (x & 7)]


# The frame DrawMapArea draws over the view's outer cells: (tile, col, row).
FRAME = ([(0x1B0, 0, 0), (0x1B2, 10, 0), (0x1B3, 0, 10), (0x1B5, 10, 10)]
         + [p for i in range(1, 10) for p in ((0x1B1, i, 0), (0x1B4, i, 10), (0x1B6, 0, i), (0x1B7, 10, i))])


def draw_tile(canvas, width, tile, px, py, anim=0):
    """As GR_2D_putTile: the tile, then its overlay's frame `anim` ORed
    into colour bit 3 of whatever is there (tile pixel or background)."""
    for i in range(256):
        if tile.solid[i]:
            canvas[(py + (i >> 4)) * width + px + (i & 15)] = tile.pix[i]
    if tile.anim:
        y0, _, frames = tile.anim
        for line, row in enumerate(frames[anim & 7]):
            for x in range(16):
                if row >> (15 - x) & 1:
                    canvas[(py + y0 + line) * width + px + x] |= 8


def render(tileset, view, frame, remap, anim=0):
    """The view as 176x176 colour numbers, drawn as DrawMapArea does.
    frame: draw the view's frame tiles too. remap: {tile: the tile whose
    picture it shows}. anim: the overlay frame."""
    base, head, tiles, nexts = view
    size = VIEW * 16
    canvas = bytearray(size * size)
    cache = {}

    def get(t):
        t &= 0x7FF
        if t not in cache:
            cache[t] = tileset.decode(remap.get(t, t))
        return cache[t]

    for r in range(VIEW):
        for c in range(VIEW):
            draw_tile(canvas, size, get(base[r * VIEW + c]), c * 16, r * 16, anim)
            i = head[r * VIEW + c]
            while i:
                draw_tile(canvas, size, get(tiles[i]), c * 16, r * 16, anim)
                i = nexts[i]
    if frame:
        for t, c, r in FRAME:
            draw_tile(canvas, size, get(t), c * 16, r * 16, anim)
    return canvas


def canvas_png(canvas, width, scale=1):
    pal = [bytes(u6st.rgb(c)) for c in u6st.PALETTE]
    rows = []
    for y in range(len(canvas) // width):
        row = b"".join(pal[p] * scale for p in canvas[y * width:(y + 1) * width])
        rows += [row] * scale
    return u6st.png(width * scale, len(rows), rows)


def worldmap(world, tileset, z):
    """One pixel a tile: each tile's most common colour."""
    common = []
    for t in range(256):
        pix = tileset.decode(t).pix
        common.append(max(range(16), key=lambda c: pix.count(c)))
    size = 1024 if z == 0 else 256
    canvas = bytearray(size * size)
    for y in range(size):
        for x in range(size):
            canvas[y * size + x] = common[world.tile(x, y, z)]
    return canvas_png(canvas, size)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("render")
    p.add_argument("data")
    p.add_argument("out")
    p.add_argument("--st-ram", metavar="DIR", required=True, help="the ST snapshot's folder")
    p.add_argument("--scale", type=int, default=1)
    p.add_argument("--raw", help="also write the 176x176 colour numbers here")
    w = sub.add_parser("worldmap")
    w.add_argument("data")
    w.add_argument("out")
    w.add_argument("--level", type=int, default=0)
    args = ap.parse_args()
    if args.cmd == "worldmap":
        open(args.out, "wb").write(worldmap(World(args.data), u6st.Tiles(args.data), args.level))
        return
    import st_frame
    snap = st_frame.Snapshot(args.st_ram)
    index = struct.unpack("<2048H", u6st.read(args.data, "TILEINDX.EGA"))
    canvas = render(u6st.Tiles(args.data), snap.view(), True, snap.pictures(index), snap.frame())
    open(args.out, "wb").write(canvas_png(canvas, VIEW * 16, args.scale))
    if args.raw:
        open(args.raw, "wb").write(canvas)


if __name__ == "__main__":
    main()
