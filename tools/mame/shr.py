#!/usr/bin/env python3
"""Render a dump of Super Hi-Res memory ($E1:2000-$E1:9FFF) to PNG.

Handles 320 mode per scan line (SCB bit 7 clear) with the line's palette;
640-mode lines are rendered as 320 pairs of the first pixel, flagged in
the return value so callers can tell.
"""
import struct
import zlib

SHR_BASE = 0xE12000
SHR_LEN = 0x8000


def iigs_rgb(word):
    r, g, b = (word >> 8) & 0xF, (word >> 4) & 0xF, word & 0xF
    return r * 17, g * 17, b * 17


def render(data):
    """data: the 32 KB at $E1:2000. Returns (png bytes, number of 640-mode lines)."""
    pixels = data[:32000]
    scbs = data[0x7D00:0x7DC8]
    pals = data[0x7E00:0x8000]
    rows, lines640 = [], 0
    for y in range(200):
        scb = scbs[y]
        if scb & 0x80:
            lines640 += 1
        pal = struct.unpack_from("<16H", pals, (scb & 0x0F) * 32)
        row = bytearray([0])
        for x in range(160):
            b = pixels[y * 160 + x]
            for nib in (b >> 4, b & 0xF):
                row += bytes(iigs_rgb(pal[nib]))
        rows.append(bytes(row))
    raw = b"".join(rows)

    def chunk(kind, body):
        c = kind + body
        return struct.pack(">I", len(body)) + c + struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 320, 200, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")
    return png, lines640
