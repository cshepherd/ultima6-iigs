"""Ultima VI's indexed files and conversation scripts, read (host side).

Two things, for tools/speech/u6speech.py:

- *Libraries* (CONVERSE.A/B, the FM Towns disc's SPEECH/CHARn.SAM): a
  table of 4-byte little-endian offsets, no count before it (the table
  ends where the first item begins), then the items. An offset of 0 is an
  empty place; one that is the file's length ends the table (the .SAM
  files have that after their last sample). The top byte could carry
  flags (it never does in these files; it is masked off and reported).
  An item is LZW-compressed if its first four bytes, the unpacked length,
  are not 0; else what follows them is the item as it is.

- *Scripts*: one conversation, as the game's interpreter reads it
  (src/game/seg_1703.c, from the MS-DOS source): $FF, the character's
  number, the name, $F1, what one sees, $F2, then text and commands mixed.
  A byte under $80 is text to be printed; $80 and up are commands and
  operands. tokens() cuts a script into runs of text and single commands,
  each with its offset in the script: the offset is what the interpreter's
  Talk_PC is when it reads that byte, the same on every machine that runs
  the same script.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "u6"))
import u6st  # noqa: E402

MOST = 4 << 20                          # no item of these files unpacks to more


class Library:
    """items[i]: the i-th item's bytes as stored, or None for an empty
    place. flags[i]: the top byte of its offset."""

    def __init__(self, data, name="library"):
        self.name = name
        size = len(data)
        if size < 4:
            raise ValueError(f"{name}: too short to be a library")
        first, at = None, 0
        while first is None or at < first:
            if at + 4 > size:
                raise ValueError(f"{name}: no item before the end of its table")
            o = struct.unpack_from("<L", data, at)[0] & 0xFFFFFF
            if o and o < size and (first is None or o < first):
                first = o
            at += 4
        if first % 4:
            raise ValueError(f"{name}: its first item is at ${first:X}, not after a table of offsets")
        count = first // 4
        raw = struct.unpack_from(f"<{count}L", data, 0)
        offsets = [o & 0xFFFFFF for o in raw]
        self.flags = [o >> 24 for o in raw]
        for o in offsets:
            if o and (o < first or o > size):
                raise ValueError(f"{name}: an offset (${o:X}) outside the file")
        starts = sorted({o for o in offsets if o and o < size} | {size})
        self.items = []
        for o in offsets:
            if not o or o >= size:
                self.items.append(None)
            else:
                self.items.append(data[o:starts[starts.index(o) + 1]])
        self.offsets = offsets

    def unpacked(self, i):
        """The i-th item unpacked, or None for an empty place."""
        item = self.items[i] if 0 <= i < len(self.items) else None
        if item is None:
            return None
        if len(item) < 4:
            raise ValueError(f"{self.name}: item {i} is {len(item)} bytes")
        size = struct.unpack_from("<L", item, 0)[0]
        if size == 0:
            return item[4:]
        if size > MOST:
            raise ValueError(f"{self.name}: item {i} claims {size} bytes")
        return u6st.lzw(item)


# ---- which library a character's script is in ----
#
# CONVERSE.A holds the scripts of characters 0 to 98, at their numbers;
# CONVERSE.B those from 99 up, at number - 99 (src/game: LoadConversation).

def script_place(npc):
    return ("CONVERSE.A", npc) if npc < 99 else ("CONVERSE.B", npc - 99)


class Scripts:
    """The two libraries of a folder: script(npc) is its bytes or None."""

    def __init__(self, folder, names=("CONVERSE.A", "CONVERSE.B")):
        self.libs = {}
        for name, stored in zip(("CONVERSE.A", "CONVERSE.B"), names):
            self.libs[name] = Library(u6st.read(folder, stored), stored)

    def numbers(self):
        out = [i for i, item in enumerate(self.libs["CONVERSE.A"].items) if item is not None]
        out += [99 + i for i, item in enumerate(self.libs["CONVERSE.B"].items) if item is not None]
        return out

    def script(self, npc):
        name, i = script_place(npc)
        return self.libs[name].unpacked(i)


# ---- a script cut into text and commands ----

OPERAND = {0xD2: 4, 0xD3: 1, 0xD4: 2, 0xB0: 4}     # bytes after the command that are numbers, not text
OP_DESC, OP_MAIN, OP_KEY, OP_RES, OP_ENDRES, OP_ASKTOP = 0xF1, 0xF2, 0xEF, 0xF6, 0xEE, 0xF7


def is_text(b):
    return b == 0x0A or 0x20 <= b < 0x80


def tokens(script):
    """[(kind, offset, bytes)], kind "text" or "op", covering the script
    from end to end. Text is every run of bytes the interpreter would
    print if it came to them (and the keywords between $EF and $F6, which
    it compares instead: see keyword_spans). An "op" is one command byte
    with the operand bytes that belong to it. A table of numbers that a
    script keeps for itself comes out as stray commands and scraps of
    text: nothing the interpreter prints, and nothing here says so."""
    out, i, n = [], 0, len(script)
    while i < n:
        b = script[i]
        if is_text(b):
            j = i
            while j < n and is_text(script[j]):
                j += 1
            out.append(("text", i, script[i:j]))
            i = j
        else:
            k = 1 + OPERAND.get(b, 0)
            out.append(("op", i, script[i:i + k]))
            i += k
    return out


def header(script):
    """(number, name, offset of the description, offset after $F2)."""
    if len(script) < 4 or script[0] != 0xFF:
        raise ValueError("not a conversation script: no $FF at its start")
    desc = script.index(bytes([OP_DESC]), 2)
    main = script.index(bytes([OP_MAIN]), desc)
    return script[1], script[2:desc].decode("ascii", "replace"), desc + 1, main + 1


def keyword_spans(toks):
    """Offsets of text tokens that are keywords (between $EF and $F6): what
    the player may say, compared and never printed."""
    out, inside = set(), False
    for kind, at, body in toks:
        if kind == "op":
            if body[0] == OP_KEY:
                inside = True
            elif body[0] in (OP_RES, OP_ENDRES):
                inside = False
        elif inside:
            out.add(at)
    return out
