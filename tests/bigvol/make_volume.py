#!/usr/bin/env python3
"""An HFS volume to find out how far into a large disk image a disk card
reads (tests/bigvol/bigvol.c reads it on the IIGS).

    make_volume.py IMAGE [MEGABYTES]

BIGTEST holds files F000, F001, ... of 1 MB each, in order from the
volume's start. Every sector says which file and which sector of it this
is, and where it lies on the disk: a card that loses the high bits of a
block number returns some other sector, and the sector says which. The
volume is locked (the master directory block's software lock), so that the
Finder does not write to it: a card that reads the wrong place may write
there too.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools", "speech"))
import hfs  # noqa: E402

SECTORS = 2048                          # in a file: 1 MB
MAGIC = 0x54474942                      # "BIGT"


def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    path, count = sys.argv[1], int(sys.argv[2]) if len(sys.argv) == 3 else 176
    hfs.make(path, "BIGTEST", [(f"F{k:03d}", bytes(SECTORS * hfs.SECTOR)) for k in range(count)])
    image = bytearray(open(path, "rb").read())
    vol = hfs.Volume(bytes(image))
    for _, name, body in vol.walk():
        if body[0] != 2:
            continue
        start = struct.unpack_from(">H", body, 74)[0]
        at = vol.first + start * vol.block // hfs.SECTOR
        for s in range(SECTORS):
            stamp = struct.pack("<LHHL", MAGIC, int(name[1:]), s, at + s)
            o = (at + s) * hfs.SECTOR
            image[o:o + 512] = stamp + bytes(512 - 2 * len(stamp)) + stamp
    last = len(image) // hfs.SECTOR - 2
    for sector in (2, last):            # both master directory blocks: drAtrb's bit 15
        o = sector * hfs.SECTOR + 10
        struct.pack_into(">H", image, o, struct.unpack_from(">H", image, o)[0] | 0x8000)
    open(path, "wb").write(image)
    print(f"{path}: {len(image):,} bytes ({len(image) // 512:,} blocks), {count} files of 1 MB")


if __name__ == "__main__":
    main()
