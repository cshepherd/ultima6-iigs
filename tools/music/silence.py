#!/usr/bin/env python3
"""A module of nothing: four tracks, one pattern without a note, one
instrument never played (a loop of 256 bytes of silence, which keeps
NinjaTracker's converter content). DATA/SILENCE.NTP is made of it: the
music's player plays it while the speech needs the player running and
the game wants no music (src/platform/iigs/bgmusic.c, MUSIC_SILENCE).

    silence.py OUT.mod
"""
import struct
import sys


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    head = b"SILENCE".ljust(20, b"\0")
    head += b"silence".ljust(22, b"\0") + struct.pack(">HBBHH", 128, 0, 0, 0, 128)
    for _ in range(30):
        head += bytes(22) + struct.pack(">HBBHH", 0, 0, 0, 0, 1)
    head += bytes([1, 127]) + bytes(128) + b"M.K."
    pattern = bytearray(64 * 4 * 4)
    pattern[2:4] = bytes([0x0F, 0x06])  # (speed 6, on the first row)
    open(sys.argv[1], "wb").write(head + bytes(pattern) + bytes(256))


if __name__ == "__main__":
    main()
