#!/usr/bin/env python3
"""What the ending says, taken out of END.PRG for the IIGS's ending
(src/ending): a C header, made at build time, never kept.

    endtext.py DATA OUT.h

END.PRG's ShowMessage (text+0x304) is a switch of 16 cases, each a run of
"append this string" calls (pea string(pc); jsr TXT_sprintfAppend). This
follows the switch's table and collects each case's strings in order.
A %c in them is always given $7F, the font's closing quotation mark, and
is written so here; the three %s of the last message stay, for the
program to fill in. Also taken: the number words ("zero", "one", ...; 13
bytes each) and the palette.

Checked against the program's SHA-256 first: the offsets below are that
file's.
"""
import hashlib
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import u6st  # noqa: E402

SHA256 = "41dc6dad7989e9e871e318d0ea52f71ba9933135acf0808dfa503d521f3fce36"   # END.PRG, 53,284 bytes
SHOW_MESSAGE, SHOW_END = 0x304, 0x946     # the function, and where its cases all go when done
TABLE, TABLE_BASE, CASES = 0x38E, 0x390, 16
NUMBER_WORDS, NUMBER_SIZE, INIT_PALETTE = 0xC37C, 13, 0xC6D6
PALETTES = 0xC6F6
PEA_PC, JSR_PC = 0x487A, 0x4EBA


def c_string(b):
    out = ""
    for c in b:
        if c == 0x22 or c == 0x5C:
            out += "\\" + chr(c)
        elif c == 10:
            out += "\\n"
        elif 32 <= c < 127:
            out += chr(c)
        else:
            out += f"\\x{c:02x}\" \""       # (ends the escape: a digit may follow)
    return '"' + out + '"'


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    path = u6st.find(sys.argv[1], "END.PRG")
    prg = open(path, "rb").read()
    if hashlib.sha256(prg).hexdigest() != SHA256:
        sys.exit(f"endtext: {path} is not the END.PRG this was written for")
    t = prg[28:]
    starts = [TABLE_BASE + w for w in struct.unpack_from(f">{CASES}H", t, TABLE)]
    ends = starts[1:] + [SHOW_END]
    messages = []
    for a, b in zip(starts, ends):
        strings, at = [], a
        while at < b - 6:
            op, disp, nxt = struct.unpack_from(">HhH", t, at)
            if op == PEA_PC and nxt == JSR_PC:
                s = at + 2 + disp
                strings.append(t[s:t.index(0, s)].replace(b"%c", b"\x7f"))
                at += 8
            else:
                at += 2
        messages.append(strings)
    if any(not m for m in messages):
        sys.exit("endtext: a message with no text: this is not the code it expects")
    words = []
    for at in range(NUMBER_WORDS, INIT_PALETTE - NUMBER_SIZE + 1, NUMBER_SIZE):
        w = t[at:at + NUMBER_SIZE].split(b"\0")[0]
        if not w or not all(97 <= c <= 122 or c in (32, 45) for c in w):
            break
        words.append(w)
    palette = struct.unpack_from(">16H", t, PALETTES)
    most = max(len(m) for m in messages)
    out = ["/* Made by tools/u6/endtext.py from END.PRG: do not keep. */",
           f"#define END_MESSAGES {CASES}", f"#define END_STRINGS {most}",
           "/* (one row of END_STRINGS a message, \"\" where it has no more: fcc takes",
           " * strings in an array of one dimension only) */",
           "static const char *end_message[END_MESSAGES * END_STRINGS] = {"]
    for m in messages:
        out.append("    " + ", ".join(c_string(s) for s in m + [b""] * (most - len(m))) + ",")
    out += ["};", f"#define END_NUMBERS {len(words)}",
            "static const char *end_number[END_NUMBERS] = {",
            "    " + ", ".join(c_string(w) for w in words), "};",
            "static const unsigned short end_palette[16] = {",
            "    " + ", ".join(f"0x{c:03X}" for c in palette), "};", ""]
    open(sys.argv[2], "w").write("\n".join(out))
    print(f"endtext: {sys.argv[2]}: {CASES} messages, {len(words)} number words")


if __name__ == "__main__":
    main()
