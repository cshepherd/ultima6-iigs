#!/usr/bin/env python3
"""An HFS volume (the Macintosh's first file system, which GS/OS reads
through its HFS FST), written and read back: enough for a volume of data
files in its top folder, each in one piece. Host side; no third-party
code. After Inside Macintosh: Files, chapter 2 ("Data Organization on
Volumes").

    hfs.py make IMAGE NAME FILE...      a volume NAME of these files
    hfs.py list IMAGE                   what is on one, as read back

Layout: boot blocks (0, 1), the master directory block (2), the volume
bitmap (3 on), the allocation blocks, an alternate master directory
block in the second-to-last 512-byte block. Two B-trees, files of their
own: the extents overflow file (empty here: every file is one extent) and
the catalog (the root folder, its thread, and a record for each file).
Nodes are 512 bytes. Files are typed for GS/OS as ProDOS BIN ($06):
creator 'pdos', type 'p' $06 $0000.
"""
import struct
import sys
import time

SECTOR = 512
NODE = 512
MAC_EPOCH = 2082844800                  # seconds from 1904 to 1970
ROOT_PARENT, ROOT = 1, 2
FIRST_FILE = 16                         # catalog node IDs below are Apple's
CAT_KEY_LEN = 37                        # the catalog's longest key (an index node's keys are all this)
EXT_KEY_LEN = 7


def mac_time(t=None):
    return int((time.time() if t is None else t) + MAC_EPOCH) & 0xFFFFFFFF


def pstr(s, size):
    b = s.encode("mac_roman")
    if len(b) >= size:
        raise ValueError(f"hfs: name {s!r} too long")
    return bytes([len(b)]) + b.ljust(size - 1, b"\0")


def name_key(name):
    """Catalog order: case not counted (enough for the ASCII names here)."""
    return name.upper().encode("mac_roman")


def cat_key(parent, name):
    """A leaf's key: length, reserved, parent ID, the name; padded even."""
    n = name.encode("mac_roman")
    key = struct.pack(">BBL", 0, 0, parent) + bytes([len(n)]) + n
    key = bytes([len(key) - 1]) + key[1:]
    return key + (b"\0" if len(key) % 2 else b"")


def index_key(parent, name):
    """An index node's key: always the longest, the name padded to 31."""
    n = name.encode("mac_roman")
    return struct.pack(">BBL", CAT_KEY_LEN, 0, parent) + bytes([len(n)]) + n.ljust(31, b"\0")


def node(kind, height, records, flink=0, blink=0):
    """A B-tree node: its descriptor, the records, their offsets at its end."""
    body = struct.pack(">LLbBHH", flink, blink, kind, height, len(records), 0)
    offsets = []
    for r in records:
        offsets.append(len(body))
        body += r
    offsets.append(len(body))
    tail = b"".join(struct.pack(">H", o) for o in reversed(offsets))
    if len(body) + len(tail) > NODE:
        raise ValueError("hfs: a node overflows")
    return body.ljust(NODE - len(tail), b"\0") + tail


def header_node(depth, root, records, first_leaf, last_leaf, key_len, nodes, used):
    head = struct.pack(">HLLLLHHLL", depth, root, records, first_leaf, last_leaf, NODE, key_len, nodes,
                       nodes - used) + bytes(76)
    user = bytes(128)
    room = NODE - 14 - len(head) - len(user) - 2 * 4
    bitmap = bytearray(room)
    for n in range(used):
        bitmap[n // 8] |= 0x80 >> (n % 8)
    return node(1, 0, [head, user, bytes(bitmap)])


def btree(leaf_records, key_len, nodes_total):
    """Nodes of a B-tree holding these (key, record) pairs, sorted: the
    header node, the leaves, the index nodes above. Returns the bytes for
    `nodes_total` nodes."""
    leaves = []                         # [[(key, data)], ...]
    for key, data in leaf_records:
        rec = key + data
        if leaves:
            trial = leaves[-1] + [rec]
            if 14 + sum(len(r) for r in trial) + 2 * (len(trial) + 1) <= NODE:
                leaves[-1] = trial
                continue
        leaves.append([rec])
    nodes = [None]                      # node 0: the header
    level = []                          # (first key of the node, its number)
    first_leaf = len(nodes)
    for i, recs in enumerate(leaves):
        level.append((recs[0], len(nodes)))
        nodes.append(("leaf", recs))
    last_leaf = len(nodes) - 1 if leaves else 0
    depth = 1 if leaves else 0
    while len(level) > 1:
        depth += 1
        up, group = [], []
        for first, number in level:
            parent, name = key_parts(first)
            rec = index_key(parent, name) + struct.pack(">L", number)
            if group and 14 + sum(len(r) for r in group + [rec]) + 2 * (len(group) + 2) > NODE:
                up.append(group)
                group = []
            group.append(rec)
        up.append(group)
        level = []
        for recs in up:
            level.append((recs[0], len(nodes)))
            nodes.append(("index", recs, depth))
    root = level[0][1] if level else 0
    if len(nodes) > nodes_total:
        raise ValueError(f"hfs: the B-tree needs {len(nodes)} nodes, it has {nodes_total}")
    out = [header_node(depth, root, len(leaf_records), first_leaf if leaves else 0, last_leaf, key_len,
                       nodes_total, len(nodes))]
    leaf_numbers = list(range(first_leaf, first_leaf + len(leaves)))
    for i, n in enumerate(nodes[1:], 1):
        if n[0] == "leaf":
            k = leaf_numbers.index(i)
            flink = leaf_numbers[k + 1] if k + 1 < len(leaf_numbers) else 0
            blink = leaf_numbers[k - 1] if k else 0
            out.append(node(-1, 1, n[1], flink, blink))
        else:
            out.append(node(0, n[2], n[1]))
    out += [bytes(NODE)] * (nodes_total - len(nodes))
    return b"".join(out)


def key_parts(rec):
    """(parent ID, name) of a record that begins with a catalog key."""
    parent = struct.unpack_from(">L", rec, 2)[0]
    n = rec[6]
    return parent, rec[7:7 + n].decode("mac_roman")


def make(path, volume, files, when=None, first=()):
    """files: [(name, bytes)] for the root folder. The volume is as large
    as they need. first: names whose bytes go nearest the volume's start,
    in that order (the rest after, by name)."""
    when = mac_time(when if when is not None else 0x60000000 - MAC_EPOCH)
    files = sorted(files, key=lambda f: name_key(f[0]))
    if len({name_key(n) for n, _ in files}) != len(files):
        raise ValueError("hfs: two files of one name")
    data_bytes = sum(len(d) for _, d in files)
    # allocation blocks: at most 65,535 of them, each a whole number of sectors
    total_guess = data_bytes + 4 * 65536 + 64 * SECTOR * (len(files) + 8)
    block = SECTOR
    while total_guess // block > 60000:
        block += SECTOR
    cat_nodes = max(16, 4 + 3 * (len(files) + 2))
    cat_blocks = (cat_nodes * NODE + block - 1) // block
    cat_nodes = cat_blocks * block // NODE
    ext_blocks = 1
    ext_nodes = ext_blocks * block // NODE
    lengths = [(len(d) + block - 1) // block or 0 for _, d in files]
    alloc = ext_blocks + cat_blocks + sum(lengths) + 8      # (a little room besides)
    bitmap_sectors = (alloc + SECTOR * 8 - 1) // (SECTOR * 8)
    first_sector = 3 + bitmap_sectors
    sectors = first_sector + alloc * block // SECTOR + 2
    image = bytearray(sectors * SECTOR)
    # where everything goes, in allocation blocks
    at = 0
    ext_at, at = at, at + ext_blocks
    cat_at, at = at, at + cat_blocks
    file_at = [0] * len(files)
    leading = [name_key(n) for n in first]
    order = sorted(range(len(files)), key=lambda k: (leading.index(name_key(files[k][0]))
                                                     if name_key(files[k][0]) in leading else len(leading), k))
    for k in order:
        file_at[k] = at
        at += lengths[k]
    used = at
    # the catalog
    records = []
    records.append((cat_key(ROOT_PARENT, volume),
                    struct.pack(">BBHHLLLL", 1, 0, 0, len(files), ROOT, when, when, 0) + bytes(48)))
    records.append((cat_key(ROOT, ""), struct.pack(">BB", 3, 0) + bytes(8) + struct.pack(">L", ROOT_PARENT)
                    + pstr(volume, 32)))
    for k, (name, data) in enumerate(files):
        finfo = b"p\x06\x00\x00" + b"pdos" + bytes(8)
        rec = (struct.pack(">BBBB", 2, 0, 0, 0) + finfo
               + struct.pack(">LHLLHLL", FIRST_FILE + k, 0, len(data), lengths[k] * block, 0, 0, 0)
               + struct.pack(">LLL", when, when, 0) + bytes(16) + struct.pack(">H", 0)
               + struct.pack(">HH", file_at[k] if lengths[k] else 0, lengths[k]) + bytes(8)
               + bytes(12) + bytes(4))
        assert len(rec) == 102, len(rec)
        records.append((cat_key(ROOT, name), rec))
    records.sort(key=lambda r: (key_parts(r[0])[0], name_key(key_parts(r[0])[1])))
    catalog = btree(records, CAT_KEY_LEN, cat_nodes)
    extents = btree([], EXT_KEY_LEN, ext_nodes)

    def put(ablock, data):
        o = first_sector * SECTOR + ablock * block
        image[o:o + len(data)] = data

    put(ext_at, extents)
    put(cat_at, catalog)
    for k, (_, data) in enumerate(files):
        put(file_at[k], data)
    # the volume bitmap
    for b in range(used):
        image[3 * SECTOR + b // 8] |= 0x80 >> (b % 8)
    mdb = struct.pack(">2sLLHHHHHLLHLH", b"BD", when, when, 0x0100, len(files), 3, used, alloc, block,
                      4 * block, first_sector, FIRST_FILE + len(files), alloc - used)
    mdb += pstr(volume, 28)
    mdb += struct.pack(">LHLLLHLL", 0, 0, 1, block, block, 0, len(files), 0)
    mdb += bytes(32)                    # Finder information
    mdb += struct.pack(">HHH", 0, 0, 0)
    mdb += struct.pack(">L", ext_blocks * block) + struct.pack(">HH", ext_at, ext_blocks) + bytes(8)
    mdb += struct.pack(">L", cat_blocks * block) + struct.pack(">HH", cat_at, cat_blocks) + bytes(8)
    assert len(mdb) == 162, len(mdb)
    image[2 * SECTOR:2 * SECTOR + len(mdb)] = mdb
    image[(sectors - 2) * SECTOR:(sectors - 2) * SECTOR + len(mdb)] = mdb
    open(path, "wb").write(image)
    return dict(sectors=sectors, block=block, used=used, alloc=alloc)


# ---- read back ----

class Volume:
    def __init__(self, data):
        self.data = data
        mdb = data[2 * SECTOR:3 * SECTOR]
        if mdb[:2] != b"BD":
            raise ValueError("hfs: no HFS master directory block")
        (self.files_in_root, self.bitmap_at, _, self.alloc, self.block, _, self.first, _, self.free) = \
            struct.unpack_from(">HHHHLLHLH", mdb, 12)
        self.name = mdb[37:37 + mdb[36]].decode("mac_roman")
        start, count = struct.unpack_from(">HH", mdb, 150)
        size = struct.unpack_from(">L", mdb, 146)[0]
        self.catalog = self.ablocks(start, count)[:size]

    def ablocks(self, start, count):
        o = self.first * SECTOR + start * self.block
        return self.data[o:o + count * self.block]

    def records(self, n):
        node = self.catalog[n * NODE:(n + 1) * NODE]
        flink, _, kind, height, count = struct.unpack_from(">LLbBH", node, 0)
        offs = [struct.unpack_from(">H", node, NODE - 2 * (i + 1))[0] for i in range(count + 1)]
        return kind, flink, [node[offs[i]:offs[i + 1]] for i in range(count)]

    def walk(self):
        """(parent, name, record) of every leaf record, in order."""
        _, _, (head, _, _) = self.records(0)
        n = struct.unpack_from(">L", head, 10)[0]       # the first leaf
        while n:
            kind, flink, recs = self.records(n)
            if kind != -1:
                raise ValueError("hfs: the leaves' chain reaches a node that is not a leaf")
            for r in recs:
                klen = r[0]
                parent, name = key_parts(r)
                body = r[1 + klen + ((1 + klen) % 2):]
                yield parent, name, body
            n = flink

    def files(self):
        out = {}
        for parent, name, body in self.walk():
            if body[0] == 2:
                length = struct.unpack_from(">L", body, 26)[0]
                start, count = struct.unpack_from(">HH", body, 74)
                out[name] = self.ablocks(start, count)[:length]
        return out


def main():
    if len(sys.argv) >= 4 and sys.argv[1] == "make":
        import os
        files = [(os.path.basename(p).split("#")[0], open(p, "rb").read()) for p in sys.argv[4:]]
        r = make(sys.argv[2], sys.argv[3], files)
        print(f"{sys.argv[2]}: {r['sectors'] * SECTOR:,} bytes, {len(files)} files, allocation blocks of {r['block']}")
    elif len(sys.argv) == 3 and sys.argv[1] == "list":
        v = Volume(open(sys.argv[2], "rb").read())
        files = v.files()
        print(f"volume {v.name}: {len(files)} files, blocks of {v.block}, {v.free} free")
        for name, data in sorted(files.items()):
            print(f"  {len(data):10d}  {name}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
