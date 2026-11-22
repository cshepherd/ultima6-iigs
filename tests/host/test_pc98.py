#!/usr/bin/env python3
"""tools/u6/pc98.py and u6st.lzw_pack, on data made here (no game files):
the LZW packer against the game's reader, the PC-98's run-length pictures,
the bit order of its tile words and planes, and the colour numbers its
pictures are written in."""
import os
import random
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "u6"))
import pc98  # noqa: E402
import u6st  # noqa: E402


class Lzw(unittest.TestCase):
    def test_round_trip(self):
        r = random.Random(7)
        cases = [b"", b"x", b"ab" * 900, bytes(r.getrandbits(8) for _ in range(30000)),
                 bytes(r.getrandbits(2) for _ in range(60000))]
        for data in cases:
            self.assertEqual(u6st.lzw(u6st.lzw_pack(data)), data)

    def test_dictionary_starts_again(self):
        # (random bytes fill 12 bits of codes within some 4,000 bytes)
        r = random.Random(3)
        data = bytes(r.getrandbits(8) for _ in range(9000))
        packed = u6st.lzw_pack(data)
        self.assertGreater(len(packed), len(data))
        self.assertEqual(u6st.lzw(packed), data)


class Pictures(unittest.TestCase):
    def test_runs(self):
        # line 0: 2 columns each their own, then 78 of one repeated;
        # line 1: 80 as the line above
        # (78 is more than 63: two runs)
        src = bytes([0xC2, 1, 2, 3, 4, 5, 6, 7, 8, 0x80 | 63, 9, 10, 11, 12, 0x80 | 15, 9, 10, 11, 12, 80])
        planes = pc98.rle(src, 0, 0, 80, 2)
        self.assertEqual([planes[p][0] for p in range(4)], [1, 2, 3, 4])
        self.assertEqual([planes[p][1] for p in range(4)], [5, 6, 7, 8])
        self.assertEqual([planes[p][79] for p in range(4)], [9, 10, 11, 12])
        self.assertEqual(planes[0][80:160], planes[0][0:80])

    def test_columns_past_the_width_are_not_drawn(self):
        src = bytes([0x80 | 63, 0xFF, 0xFF, 0xFF, 0xFF, 0x80 | 17, 0xFF, 0xFF, 0xFF, 0xFF])
        planes = pc98.rle(src, 0, 0, 4, 1)
        self.assertEqual(planes[0][0:6], b"\xff\xff\xff\xff\x00\x00")

    def test_halve_keeps_a_thin_dark_line(self):
        pal = (0x000,) * 14 + (0x777, 0xFFF)
        planes = [bytearray(80 * 400) for _ in range(4)]
        for p in range(1, 4):
            planes[p][:80 * 2] = b"\xff" * 160          # colour 14 everywhere on lines 0-1
        planes[0][:80] = b"\xff" * 80                   # line 0: colour 15
        out = pc98.halve(planes, 0, 0, 4, 2, pal)
        self.assertEqual(out, [14, 14])                 # (two of each: the darker)


class Bits(unittest.TestCase):
    def test_word_pixels(self):
        # pixel 0: bits 7 and 3 of the first byte, 7 and 3 of the second
        self.assertEqual(pc98.word_pixels(0x88, 0x88), [15, 0, 0, 0])
        self.assertEqual(pc98.word_pixels(0x80, 0x00), [1, 0, 0, 0])
        self.assertEqual(pc98.word_pixels(0x08, 0x00), [2, 0, 0, 0])
        self.assertEqual(pc98.word_pixels(0x00, 0x40), [0, 4, 0, 0])
        self.assertEqual(pc98.word_pixels(0x00, 0x01), [0, 0, 0, 8])

    def test_planar_two_dots_a_pixel(self):
        rec = bytearray(256)
        rec[0] = 0xC0                                   # plane 0, line 0: the first two dots
        rec[3 * 64 + 4 * 15 + 3] = 0x03                 # plane 3, line 15: the last two
        pix = pc98.planar(rec)
        self.assertEqual(pix[0], 1)
        self.assertEqual(pix[255], 8)
        self.assertEqual(sum(1 for p in pix if p), 2)


class Colours(unittest.TestCase):
    def test_as_pixmap(self):
        self.assertEqual([u6st.PIXMAP_COLOURS[b] for b in pc98.AS_PIXMAP], list(range(16)))

    def test_pointer_colours_on_the_st_palette(self):
        self.assertEqual(list(pc98.pointer_colours(u6st.PALETTE)), list(range(16)))


if __name__ == "__main__":
    unittest.main()
