#!/usr/bin/env python3
"""The program's Finder icon: an ankh, drawn here, not taken from the game.

    make_icon.py OUT_DIR [--show]

Writes OUT_DIR/icon-32.bin and icon-16.bin, QuickDraw II icon records as
tools/gsos_rfork.py wants them: four little-endian words ($8000: colour,
the image's size in bytes, its height, its width), the image at 4 bits a
pixel, and a mask of the same size ($F: the icon's own, 0: what is behind
shows).

The Finder draws icons in 640 mode, where a 4-bit value is two pixels
side by side out of the standard palette's alternating columns, so the 16
"colours" are (Apple IIGS Technical Note #63): 0 black, 1 blue, 2 olive,
3 dark gray, 4 red, 5 purple, 6 orange, 7 pink, 8 green, 9 aqua, A bright
green, B pale green, C light gray, D periwinkle, E yellow, F white. Only
black and white are solid; the rest are dithers. The ankh is yellow with
an orange side and a black edge.

--show prints the two pictures as text.
"""
import os
import struct
import sys

EDGE, FILL, SHADE = 0x0, 0xE, 0x6


def ankh(x, y):
    """Is the point (in a 32 by 32 picture) inside the ankh?"""
    dx, dy = (x - 15.5) / 7.0, (y - 10.0) / 7.6
    inner = ((x - 15.5) / 3.2) ** 2 + ((y - 9.6) / 4.2) ** 2
    loop = dx * dx + dy * dy <= 1.0 and inner > 1.0
    bar = 17 <= y <= 21 and 4 <= x <= 27
    stem = 13 <= x <= 18 and 16 <= y <= 30
    return loop or bar or stem


def picture(size):
    """size x size rows of (colour, mask)."""
    step = 32 // size
    inside = [[sum(ankh(x * step + i + 0.0, y * step + j + 0.0) for i in range(step) for j in range(step))
               * 2 >= step * step for x in range(size)] for y in range(size)]

    def at(x, y):
        return 0 <= x < size and 0 <= y < size and inside[y][x]

    rows = []
    for y in range(size):
        row = []
        for x in range(size):
            if at(x, y):
                # the right-hand and lower sides in shade
                row.append((SHADE if not at(x + 1, y) or not at(x, y + 1) else FILL, 0xF))
            elif any(at(x + i, y + j) for i in (-1, 0, 1) for j in (-1, 0, 1)):
                row.append((EDGE, 0xF))
            else:
                row.append((0xF, 0x0))
        rows.append(row)
    return rows


def record(rows):
    size = len(rows)
    image = bytearray()
    mask = bytearray()
    for row in rows:
        for x in range(0, size, 2):
            image.append(row[x][0] << 4 | row[x + 1][0])
            mask.append(row[x][1] << 4 | row[x + 1][1])
    return struct.pack("<HHHH", 0x8000, len(image), size, size) + bytes(image) + bytes(mask)


def main():
    args = [a for a in sys.argv[1:] if a != "--show"]
    if len(args) != 1:
        sys.exit(__doc__)
    os.makedirs(args[0], exist_ok=True)
    for size in (32, 16):
        rows = picture(size)
        open(os.path.join(args[0], f"icon-{size}.bin"), "wb").write(record(rows))
        if "--show" in sys.argv:
            for row in rows:
                print("".join(" " if not m else "#" if c == EDGE else "+" if c == SHADE else "o"
                              for c, m in row))
            print()


if __name__ == "__main__":
    main()
