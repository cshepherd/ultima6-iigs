#!/usr/bin/env python3
"""tools/speech, on data made here (no game files): the library reader's
offsets, empty places, end-of-file entries and flag bytes; the LZW items;
the scripts' tokens; the "~L"/"~P" marks and their one-based numbers; and
the matcher's refusal to give one place two voices."""
import os
import struct
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "speech"))
import u6conv  # noqa: E402
import u6speech  # noqa: E402


def lzw_pack(data):
    """The game's LZW, written (9-bit codes only: enough for short tests)."""
    codes, table, w = [0x100], {bytes([i]): i for i in range(256)}, b""   # (a stream begins with a reset)
    nxt = 0x102
    for c in data:
        wc = w + bytes([c])
        if wc in table:
            w = wc
            continue
        codes.append(table[w])
        if nxt < 0x200:
            table[wc] = nxt
            nxt += 1
        w = bytes([c])
    if w:
        codes.append(table[w])
    codes.append(0x101)
    bits, n = 0, 0
    for k, c in enumerate(codes):
        bits |= c << (9 * k)
        n += 9
    return struct.pack("<L", len(data)) + bits.to_bytes((n + 7) // 8 + 1, "little")


def library(items, flags=None, end_entry=False):
    """A library of `items` (None: an empty place)."""
    count = len(items) + (1 if end_entry else 0)
    at = 4 * count
    table, body = [], b""
    for i, item in enumerate(items):
        if item is None:
            table.append(0)
        else:
            table.append(at + len(body) | ((flags or {}).get(i, 0) << 24))
            body += item
    if end_entry:
        table.append(at + len(body))
    return struct.pack(f"<{count}L", *table) + body


class Library(unittest.TestCase):
    def test_items_empty_places_and_end(self):
        a, b = b"\x00\x00\x00\x00plain", lzw_pack(b"hello hello hello")
        lib = u6conv.Library(library([a, None, b], end_entry=True))
        self.assertEqual(len(lib.items), 4)
        self.assertEqual(lib.unpacked(0), b"plain")
        self.assertIsNone(lib.unpacked(1))
        self.assertEqual(lib.unpacked(2), b"hello hello hello")
        self.assertIsNone(lib.unpacked(3))          # (the entry that is the file's end)

    def test_flags_are_masked(self):
        lib = u6conv.Library(library([b"\x00\x00\x00\x00x", b"\x00\x00\x00\x00y"], flags={1: 0x80}))
        self.assertEqual(lib.flags, [0, 0x80])
        self.assertEqual(lib.unpacked(1), b"y")

    def test_bad_offsets(self):
        with self.assertRaises(ValueError):
            u6conv.Library(struct.pack("<LL", 8, 999) + b"\x00\x00\x00\x00z")
        with self.assertRaises(ValueError):
            u6conv.Library(b"\x01\x00")

    def test_too_big(self):
        lib = u6conv.Library(library([struct.pack("<L", 99 << 20) + b"junk"]))
        with self.assertRaises(ValueError):
            lib.unpacked(0)


SCRIPT = (b"\xff\x05Someone\xf1a person.\n\xf2~L1\"First line.\"~P1\n\xcb\n"
          b"\xefname\xf6~L2\"My name, \xa1\xd3\x01\xa7sir\xa3madam\xa2.\"~P2\xee"
          b"~L3\"Third.\"~P3")


class Scripts(unittest.TestCase):
    def test_header(self):
        number, name, desc, main = u6conv.header(SCRIPT)
        self.assertEqual((number, name), (5, "Someone"))
        self.assertEqual(SCRIPT[desc:desc + 9], b"a person.")
        self.assertEqual(SCRIPT[main:main + 3], b"~L1")

    def test_tokens_cover_the_script(self):
        toks = u6conv.tokens(SCRIPT)
        self.assertEqual(b"".join(body for _, _, body in toks), SCRIPT)
        for kind, at, body in toks:
            self.assertEqual(SCRIPT[at:at + len(body)], body)
        keys = u6conv.keyword_spans(toks)
        self.assertEqual([SCRIPT[k:k + 4] for k in sorted(keys)], [b"name"])

    def test_operands_are_not_text(self):
        toks = u6conv.tokens(b"\xd3\x41\xd4\x42\x43\xb0\x44\x45\x46\x47ok")
        self.assertEqual([k for k, _, _ in toks], ["op", "op", "op", "text"])

    def test_cues_one_based_and_their_text(self):
        cs = u6speech.cues(SCRIPT)
        self.assertEqual([c["cue"] for c in cs], [1, 2, 3])
        self.assertEqual(cs[0]["text"], '"First line."')
        self.assertTrue(cs[1]["ops_inside"])
        self.assertEqual(cs[1]["text"], '"My name, sirmadam."')
        self.assertEqual(SCRIPT[cs[2]["p_at"]:cs[2]["p_at"] + 3], b"~P3")

    def test_speech_file_numbers(self):
        self.assertEqual(u6speech.speech_name(5), "SPEECH/CHAR5.SAM")
        self.assertEqual(u6speech.speech_name(201), "SPEECH/CHAR229.SAM")    # wisps
        self.assertEqual(u6speech.speech_name(202), "SPEECH/CHAR228.SAM")    # guards

    def test_sign_and_magnitude(self):
        rate, x = u6speech.pcm_of(struct.pack("<H", 16000) + bytes([0x00, 0x05, 0x85, 0x7F, 0xFF, 0x80]))
        self.assertEqual((rate, x), (16000, [0, 5, -5, 127, -127, 0]))


class SoundEffects(unittest.TestCase):
    """SOUNDS1.DAT (one LZW item, a library inside) and SOUNDS2.DAT (a
    library), and the SFX file made of them: its table, the sounds at the
    speech's rate with their tails of silence."""

    class Disc:
        def __init__(self, files):
            self.files = files

        def read(self, name):
            return self.files[name]

    def sound(self, n, rate=16000):
        return struct.pack("<H", rate) + bytes((k * 7) & 0x7F | (0x80 if k & 8 else 0) for k in range(n))

    def test_items_and_file(self):
        import shutil
        if not shutil.which("sox"):
            self.skipTest("no sox")
        one = library([self.sound(60), self.sound(90, 10667)], end_entry=True)   # (lzw_pack: short)
        packed = lzw_pack(one)
        two = library([self.sound(1600), None, self.sound(300, 15000)])
        disc = self.Disc({"SOUNDS1.DAT": packed, "SOUNDS2.DAT": two})
        lists = u6speech.sfx_items(disc)
        self.assertEqual([len(x) for x in lists], [2, 3])
        self.assertIsNone(lists[1][1])
        data, sounds = u6speech.sfx_file(lists)
        magic, ver, n1, n2, fc, rate = struct.unpack_from("<4sHHHHH", data, 0)
        self.assertEqual((magic, ver, n1, n2, fc, rate), (b"U6FX", 1, 2, 3, u6speech.FC, round(u6speech.RATE)))
        rows = [struct.unpack_from("<LLHH", data, 14 + 12 * i) for i in range(5)]
        self.assertEqual([r[2] for r in rows], [16000, 10667, 16000, 0, 15000])
        self.assertEqual(rows[3][:2], (0, 0))                       # (an empty place)
        for (at, n, _, _), s in zip(rows, sounds):
            if n:
                self.assertEqual(data[at:at + n], s)
                self.assertNotIn(0, s)                              # (the chip stops at a 0)
                self.assertEqual(data[at + n:at + n + u6speech.SFX_TAIL], b"\x80" * u6speech.SFX_TAIL)
        # at the speech's rate: 1,600 samples made for 16,000 Hz, some 1,100 here
        self.assertAlmostEqual(rows[2][1] / (1600 * u6speech.RATE / 16000), 1.0, delta=0.02)


class Hfs(unittest.TestCase):
    def test_round_trip(self):
        import hfs
        import random
        import tempfile
        rnd = random.Random(7)
        files = [(f"S{n:03d}", bytes(rnd.getrandbits(8) for _ in range(rnd.randint(0, 3000))))
                 for n in range(150)]
        files.append(("INFO", b"{}"))
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "v.hdv")
            hfs.make(path, "U6SPEECH", files)
            data = open(path, "rb").read()
        v = hfs.Volume(data)
        self.assertEqual(v.name, "U6SPEECH")
        self.assertEqual(v.files(), dict(files))
        self.assertEqual(data[1024:1026], b"BD")                    # the master directory block
        self.assertEqual(data[-1024:-1024 + 162], data[1024:1024 + 162])   # and its copy
        _, _, (head, _, _) = v.records(0)
        depth = struct.unpack_from(">H", head, 0)[0]
        self.assertGreater(depth, 1)                                # (index nodes were needed)

    def test_first(self):
        import hfs
        import tempfile
        files = [("S001", b"a" * 5000), ("SFX", b"fx" * 1500), ("INFO", b"{}"), ("S000", b"b" * 100)]
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "v.hdv")
            hfs.make(path, "U6SPEECH", files, first=("SFX", "INFO"))
            data = open(path, "rb").read()
        self.assertEqual(hfs.Volume(data).files(), dict(files))      # (the catalog by name still)
        self.assertLess(data.find(b"fx" * 1500), data.find(b"b" * 100))
        self.assertLess(data.find(b"b" * 100), data.find(b"a" * 5000))

    def test_names(self):
        import hfs
        with self.assertRaises(ValueError):
            hfs.make(os.devnull, "X", [("A", b""), ("a", b"")])     # one name, in two cases


class Matching(unittest.TestCase):
    ST = (b"\xff\x05Someone\xf1a person.\n\xf2\"First line.\"\n\xcb\n"
          b"\xefname\xf6\"My name, \xa1\xd3\x01\xa7sir\xa3madam\xa2.\"\xee\"Third.\"")

    def test_places_in_the_st_script(self):
        found = {r["cue"]: r for r in u6speech.match_script(SCRIPT, self.ST)}
        self.assertEqual(found[1]["status"], "exact")
        self.assertEqual(self.ST[found[1]["st_from"]:found[1]["st_at"]], b'First line."')
        self.assertEqual(found[3]["status"], "exact")
        self.assertEqual(self.ST[found[3]["st_at"] - 7:found[3]["st_at"]], b'Third."')

    def test_one_place_two_voices_is_refused(self):
        towns = (b"\xff\x05Someone\xf1a person.\n\xf2~L1\"Hello, \xa1\xd3\x01\xa7~L2sir.\"~P2\xa3~L3madam.\"~P3\xa2")
        towns_split = b"\xff\x05Someone\xf1a person.\n\xf2~L1\"Hello, sir.\"~P1"
        st = b"\xff\x05Someone\xf1a person.\n\xf2\"Hello, \xa1\xd3\x01\xa7sir\xa3madam\xa2.\""
        r = u6speech.match_script(towns_split, st)[0]
        self.assertEqual(r["status"], "unmatched")
        self.assertIn("chooses", r["why"])
        self.assertTrue(u6speech.match_script(towns, st))


if __name__ == "__main__":
    unittest.main()
