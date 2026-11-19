#!/usr/bin/env python3
"""Host checks of the asset tools, against the original files.

    test_tiles.py DATA

1. Every tile's TILES.GS record, drawn by a model of the IIGS blitter
   (src/engine/tiles.c gr_put_tile_c) over the self-test's pattern, gives
   the picture decoded straight from the ST files, in all 8 overlay frames.
2. TILES.GS is well formed: no page over its limit, every record inside
   its page, the palette the game's.
3. The MAP and CHUNKS reader answers for the Avatar's cell.
"""
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools", "u6"))
import scene  # noqa: E402
import tiles  # noqa: E402
import u6st  # noqa: E402


def pattern():
    return bytearray((line * 29 + col * 7 + 0x35) & 0xFF for line in range(16) for col in range(8))


def blit(rec, cell, frame):
    """gr_put_tile_c on a 16-line, 8-byte cell."""
    y0, h, kind, xoff = rec[0], rec[1], rec[2], rec[3]
    at = 4
    for line in range(y0, y0 + h):
        d = line * 8 + xoff
        if kind & 3 == u6st.OPAQUE:
            cell[d:d + 8] = rec[at:at + 8]
            at += 8
        else:
            n = 8 if kind & 3 == u6st.MASK_WIDE else 4
            for i in range(n):
                cell[d + i] = cell[d + i] & rec[at + i] | rec[at + n + i]
            at += 2 * n
    if kind & u6st.HAS_ANIM:
        ay0, ah = rec[at], rec[at + 1]
        over = at + 2 + frame * ah * 8
        for i in range(ah * 8):
            cell[ay0 * 8 + i] |= rec[over + i]
        at += 2 + 8 * ah * 8
    return at                              # the record's length


def sums_of(cell):
    total = run = 0
    for b in cell:
        total = (total + b) & 0xFFFF
        run = (run + total) & 0xFFFF
    return total, run


def main():
    data = sys.argv[1]
    ts = u6st.Tiles(data)
    fails = 0

    def check(ok, what):
        nonlocal fails
        if not ok:
            fails += 1
            print("FAIL: " + what)

    # 1. records against the decode
    bad = []
    for t in range(u6st.NTILES):
        tile = ts.decode(t)
        rec = tiles.record(tile)
        for frame in range(8 if tile.anim else 1):
            cell = pattern()
            used = blit(rec, cell, frame)
            if used != len(rec) or sums_of(cell) != tiles.cell_sums(tile, frame):
                bad.append(t)
                break
    check(not bad, f"{len(bad)} tile records do not draw as decoded (first: {bad[:5]})")

    # 2. the file
    anim = u6st.AnimData(data)
    blob, _ = tiles.convert(ts, anim, tiles.PAGE)
    magic, version, ntiles, npages, page_max = struct.unpack_from("<4sHHHH", blob, 0)
    check(magic == b"U6GT" and version == 2 and ntiles == u6st.NTILES, "TILES.GS header")
    check(struct.unpack_from("<16H", blob, 12) == u6st.PALETTE, "TILES.GS palette")
    pages = [struct.unpack_from("<IHH", blob, 44 + 8 * i) for i in range(npages)]
    check(all(size <= tiles.PAGE for _, size, _ in pages) and page_max == max(s for _, s, _ in pages),
          "a page is over the limit")
    check(pages[-1][0] + pages[-1][1] == len(blob), "pages do not end at the end of the file")
    index = 44 + 8 * npages
    outside = 0
    for t in range(u6st.NTILES):
        off, page, kind = struct.unpack_from("<HBB", blob, index + 4 * t)
        rec = tiles.record(ts.decode(t))
        start = pages[page][0] + off
        if page >= npages or off + len(rec) > pages[page][1] or blob[start:start + len(rec)] != rec:
            outside += 1
    check(outside == 0, f"{outside} index entries do not lead to their record")

    # 3. the shores: a record for every picture of each one's water tile,
    # and the picture MAPTILES itself holds is one of them (the file was
    # saved with the water at some frame)
    at = index + 4 * u6st.NTILES
    nshores, per = struct.unpack_from("<HH", blob, at)
    check(nshores == len(u6st.SHORE_SOURCE) and per == 8, "TILES.GS shore counts")
    at += 4
    wrong, as_file = 0, 0
    for i in range(nshores):
        t, water = struct.unpack_from("<HH", blob, at)
        at += 4
        if t != u6st.SHORE_FIRST + i or water != u6st.SHORE_SOURCE[i]:
            wrong += 1
        for k in range(per):
            picture, off, page, kind = struct.unpack_from("<HHBB", blob, at)
            at += 6
            tile = ts.shore(i, picture)
            rec = tiles.record(tile)
            start = pages[page][0] + off
            if picture != anim.pictures(water)[k] or blob[start:start + len(rec)] != rec:
                wrong += 1
            as_file += bytes(tile.pix) == bytes(ts.decode(t).pix)
    check(wrong == 0, f"{wrong} shore entries are wrong")
    check(as_file == nshores, f"{as_file} of {nshores} shores have the file's own picture among theirs")
    check(at == pages[0][0], "the pages do not follow the shore table")

    # 4. the map readers: the Avatar's cell in the saved game
    world = scene.World(data)
    check(world.tile(307, 352, 0) == world.tile(307 + 1024, 352, 0) and world.tile(307, 352, 0) < 256,
          "World.tile")

    print(f"host: {u6st.NTILES} tile records, TILES.GS ({npages} pages): "
          + ("PASS" if not fails else f"FAIL ({fails})"))
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
