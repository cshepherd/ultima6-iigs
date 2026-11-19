#!/usr/bin/env python3
"""Build the resource fork that gives the GS/OS program its Finder icon:
an rBundle naming the program and two rIcons, plus rVersion and rComment
for the Finder's Icon Info window. (From the Monkey Island port,
../somi-iigs-port/iigs/tools, where it was worked out and checked against
the Finder; only the defaults differ.)

    gsos_rfork.py --name ULTIMA6 --large build/gen/icon-32.bin \
        --small build/gen/icon-16.bin -o Ultima6#B30000_ResourceFork.bin

The icons are QuickDraw II icon records as tools/make_icon.py writes them
(iconType, iconSize, iconHeight, iconWidth, image, mask), which is what an
rIcon resource holds. cadius adds a file's resource fork from
NAME#TTAAAA_ResourceFork.bin beside it.

No format reference was at hand; the layout is GS.ShrinkIt's resource fork
(System 6 volume, ARCHIVE.UTILS), read field by field:
  file    version (long 0), offset to the map (long), map size (long), a
          128-byte memo; the map follows at 140, the resources after it.
  map     next (long), flags (word), its file offset (long), its size
          (long), offset to the index (word, 116), file number (word), ID
          (word), index slots (long), slots used (long), free-list slots
          (word, 10), used (word, 1), the free list (8 bytes a slot: the
          one used is the space from the end of the file), 4 bytes, the
          index: 20 bytes a resource (type word, ID long, file offset
          long, attributes word, size long, handle long), in order of
          type and ID: the Resource Manager does not find entries out of
          order (with the bundle first, it found it and not the icons).
  rBundle an 18-byte header (copied: version 0, $0010, 1, 1, 0) ending
          in the number of records; each record its size (word), then
          the copied fields of GS.ShrinkIt's own-icon record with the
          large and small rIcon IDs at +$10 and +$18, and at +$2C the
          filename to match (a Pascal string), then 18 zero bytes. The
          file type it matches ($B3, at +$26) is in the copied fields.
  rVersion version (long: GS.ShrinkIt's 1.1 is $0110A000), country
          (word), name and comment (Pascal strings).
The resource IDs are GS.ShrinkIt's (large icon 1, small $11, rVersion 1,
rComment 1), in case the header's unexplained longs name any of them.

The Finder (System 6.0.1, checked in MAME) takes the bundle into the
volume's ICONS/Desktop file the first time the program is launched from
it, creating both; from then on the program shows this icon. Before that
first launch it shows the generic application icon. No aux type flag is
needed ($0000 works). tests/gsos checks the fork with the Resource Manager.

--desktop OUT --path :MONKEY:Monkey also writes that Desktop file's
resource fork, so the image can carry it (ICONS/Desktop, type $C9 aux
$0003, empty data fork) and the icon shows before any launch. Its
resources are what the Finder wrote, compared byte for byte: the two
icons (the small one as ID 2), the rVersion as $20000, the bundle with
the small icon's ID 2 and two fields changed (header +4: 0, record +$0A:
2), and an rFinderPath ($802C, $20000) naming the program; all with
attributes $40. Its index has spare slots, as the Finder's had (5 used of
10): with the same resources and a full index, the Finder ignored it.
"""
import argparse
import struct

R_ICON, R_VERSION, R_COMMENT, R_BUNDLE, R_FINDERPATH = 0x8001, 0x8029, 0x802A, 0x802B, 0x802C
LARGE_ID, SMALL_ID = 1, 0x11
MAP_AT, TO_INDEX, FREE_SLOTS = 140, 116, 10

# GS.ShrinkIt's own-icon rBundle record, from +2 up to its filename
RECORD_HEAD = bytes.fromhex(
    "2000" "0400" "01000000" "00000000" "0000"
    "01000000" "00000000" "11000000" "00000000"
    "05000000" "0100" "b3000000" "0300")
assert len(RECORD_HEAD) == 0x2C - 2
BUNDLE_HEAD = bytes.fromhex("0000" "1000" "01000000" "01000000" "00000000")


def icon(path):
    b = open(path, "rb").read()
    kind, size, h, w = struct.unpack_from("<HHHH", b)
    if kind & 0x7FFF or len(b) != 8 + 2 * size or size != h * ((w + 1) // 2):
        raise SystemExit(f"gsos_rfork: {path}: not a QuickDraw II icon record")
    return b


def pstr(s):
    b = s.encode("ascii")
    return bytes([len(b)]) + b


def bundle(name, small=SMALL_ID, desktop=False):
    rec = bytearray(RECORD_HEAD)
    struct.pack_into("<I", rec, 0x10 - 2, LARGE_ID)
    struct.pack_into("<I", rec, 0x18 - 2, small)
    head = bytearray(BUNDLE_HEAD)
    if desktop:                         # as the Finder rewrites them
        struct.pack_into("<I", rec, 0x0A - 2, 2)
        struct.pack_into("<I", head, 4, 0)
    rec += pstr(name) + bytes(18)
    return bytes(head) + struct.pack("<H", 1) + struct.pack("<H", 2 + len(rec)) + rec


def finder_path(path):
    b = path.encode("ascii")
    return struct.pack("<HHIIH", 0, 0x0E, 1, 2, 0) + struct.pack("<H", len(b)) + b


def fork(resources, attr=0, spare=0):
    """spare: empty index slots after the resources'."""
    n = len(resources)
    map_size = TO_INDEX + 20 * (n + spare)
    at = MAP_AT + map_size
    index, data = bytearray(), bytearray()
    for rtype, rid, body in sorted(resources, key=lambda r: (r[0], r[1])):
        index += struct.pack("<HIIHII", rtype, rid, at + len(data), attr, len(body), 0)
        data += body
    index += bytes(20 * spare)
    end = at + len(data)
    m = struct.pack("<IHIIHHHIIHH", 0, 0, MAP_AT, map_size, TO_INDEX, 0, 0, n + spare, n, FREE_SLOTS, 1)
    m += struct.pack("<II", end, (1 << 32) - end) + bytes(8 * (FREE_SLOTS - 1)) + bytes(4)
    assert len(m) == TO_INDEX
    return struct.pack("<III", 0, MAP_AT, map_size) + bytes(128) + m + index + data


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", required=True, help="the filename the bundle matches")
    ap.add_argument("--large", required=True)
    ap.add_argument("--small", required=True)
    ap.add_argument("--version", default="Ultima VI")
    ap.add_argument("--comment", default="Ultima VI: The False Prophet, the Atari ST game on the Apple IIgs.")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--desktop", help="also the Finder's ICONS/Desktop resource fork, here")
    ap.add_argument("--path", help="with --desktop: the program, as :VOLUME:Name")
    args = ap.parse_args()
    large, small = icon(args.large), icon(args.small)
    version = struct.pack("<IH", 0x00012000, 0) + pstr(args.version) + pstr("Apple IIgs port")
    out = fork([
        (R_BUNDLE, 1, bundle(args.name)),
        (R_ICON, LARGE_ID, large),
        (R_ICON, SMALL_ID, small),
        (R_VERSION, 1, version),
        (R_COMMENT, 1, args.comment.encode("ascii")),
    ])
    open(args.output, "wb").write(out)
    print(f"gsos_rfork: {args.output}: {len(out)} bytes, bundle for {args.name}")
    if args.desktop:
        if not args.path:
            raise SystemExit("gsos_rfork: --desktop needs --path")
        dt = fork([
            (R_ICON, 1, large),
            (R_ICON, 2, small),
            (R_VERSION, 0x20000, version),
            (R_BUNDLE, 1, bundle(args.name, small=2, desktop=True)),
            (R_FINDERPATH, 0x20000, finder_path(args.path)),
        ], attr=0x40, spare=5)
        open(args.desktop, "wb").write(dt)
        print(f"gsos_rfork: {args.desktop}: {len(dt)} bytes, the Finder's Desktop file for {args.path}")


if __name__ == "__main__":
    main()
