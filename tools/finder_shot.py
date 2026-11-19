#!/usr/bin/env python3
"""The release volume as the Finder shows it: boot System 6 in MAME with the
volume as the second drive, open it, and save pictures.

    finder_shot.py SYSTEM6 VOLUME OUT_DIR

SYSTEM6 is a System 6 hard-disk image that starts the Finder (it is
copied, not touched); VOLUME the image to look at (build/release/
ultima6.po). After 45 seconds the script types the volume name's first
letter, which selects its icon, and Open-Apple-O, which opens it. It
writes OUT_DIR/desk.png and open.png (the whole screen, its dithered
colours blended as a monitor shows them) and window.png (the opened
window's top, pixel for pixel, enlarged): that is where the program's
icon is.

Nothing is checked: the pictures are to be looked at.
"""
import os
import shutil
import struct
import sys
import tempfile
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "mame"))
sys.path.insert(0, HERE)
import mamerun  # noqa: E402
import run_game  # noqa: E402


def png640(data, x0, y0, x1, y1, sx, sy, blend=False):
    """A piece of a 640-mode screen dump ($E1:2000, 32 KB) as PNG: each
    byte is four pixels, and each pixel column has its own four colours of
    the line's palette. blend: every two pixels as one of their mean
    colour, twice as wide, which is what the dithered colours look like on
    a monitor (and what survives a picture viewer's scaling)."""
    scbs, pals = data[0x7D00:0x7DC8], data[0x7E00:0x8000]
    rows = []
    for y in range(y0, y1):
        pal = struct.unpack_from("<16H", pals, (scbs[y] & 15) * 32)
        line = []
        for x in range(x0, x1):
            v = data[y * 160 + (x >> 2)] >> (6 - 2 * (x & 3)) & 3
            w = pal[(8, 12, 0, 4)[x & 3] + v]
            line.append(((w >> 8 & 15) * 17, (w >> 4 & 15) * 17, (w & 15) * 17))
        if blend:
            line = [tuple((a + b) // 2 for a, b in zip(line[i], line[i + 1]))
                    for i in range(0, len(line) - 1, 2) for _ in (0, 1)]
        rows += [b"\0" + b"".join(bytes(c) * sx for c in line)] * sy

    def chunk(kind, body):
        c = kind + body
        return struct.pack(">I", len(body)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    head = struct.pack(">IIBBBBB", (x1 - x0) * sx, (y1 - y0) * sy, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", head)
            + chunk(b"IDAT", zlib.compress(b"".join(rows), 9)) + chunk(b"IEND", b""))


def main():
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    system, volume, out = sys.argv[1:]
    os.makedirs(out, exist_ok=True)
    work = tempfile.mkdtemp(prefix="u6finder")
    try:
        boot, vol = os.path.join(work, "system.po"), os.path.join(work, "volume.po")
        shutil.copyfile(system, boot)
        shutil.copyfile(volume, vol)
        name = os.popen(f"cadius CATALOG '{vol}'").read().split("\n/")[1].split("/")[0]
        inputs = [{"at": 2700, "snap": "desk", "after": "start"}]
        inputs += run_game.key_events(2760, name[0].lower(), "start")[0]
        inputs += run_game.key_events(2900, "<apple>o", "start")[0]
        inputs += [{"at": 3300, "snap": "open", "after": "start"}]
        # (a wait that never comes true: the run ends by its clock)
        r = mamerun.run(boot, [(0xFFFFFC, 0x1234)], [], 60, 60, card="cffa2", image2=vol, zip=True,
                        inputs=inputs)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    dumps = {k[4:]: bytes.fromhex(v["hex"]) for k, v in r.get("dumps", {}).items() if k.startswith("shr_")}
    if "open" not in dumps:
        sys.exit("finder_shot: MAME gave no pictures")
    for k, d in dumps.items():
        open(os.path.join(out, k + ".png"), "wb").write(png640(d, 0, 0, 640, 200, 1, 2, blend=True))
    open(os.path.join(out, "window.png"), "wb").write(png640(dumps["open"], 0, 10, 400, 80, 2, 4))
    print(f"finder_shot: {out}/desk.png, open.png, window.png (volume {name})")


if __name__ == "__main__":
    main()
