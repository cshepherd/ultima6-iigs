#!/usr/bin/env python3
"""What the introduction program says and the tables it works from, taken
out of U.PRG for the IIGS's introduction (src/intro): a C header, made at
build time, never kept.

    introtext.py DATA OUT.h
    introtext.py DATA --list          print the messages

U.PRG's ShowMessage (text+0x7f38) takes a number and goes down a chain of
"is it this one?" tests to that number's piece of code, which sets where
the message's panel and its text go and appends its strings (pea
string(pc); jsr TXT_sprintfAppend). This follows the chain and reads each
piece: the instructions are few and always the same, and anything else
stops the tool. A %c in the strings is always given $7F, the font's
closing quotation mark, and is written so here; the one %s is the name
the player typed, and stays. Messages 998 and 999 ask for disks and are
left out.

The tables are copied as they are: the palettes, and what the gypsy's
scene is laid out by.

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
from endtext import c_string  # noqa: E402

SHA256 = "93d9d9de5af1b22e5e86039eeacdc21d9b62892de54a06945d0948c3ccdf0e80"   # U.PRG, 99,456 bytes
SHOW_MESSAGE = 0x7F38
# ShowMessage's variables, by their distance from A4: the panel's place and
# shape (BLOCKS.NEW), the text box's size, and where the box goes
FIELDS = {18512: "pic_x", 18514: "pic_y", 18516: "shape", 18526: "right", 18532: "bottom",
          18544: "left", 18546: "top"}
ORDER = ("pic_x", "pic_y", "shape", "right", "bottom", "left", "top")
ALIGN = -2                              # (a6): how the lines sit, 3 unless a message says
NAME = 18220                            # (a4): the name typed, the one %s
# name, text offset, how many words, how many to a line
TABLES = (
    ("intro_palette", 0x178C6, 13 * 16, 16),
    ("gypsy_question_a", 0x17128, 17, 17),      # (bytes, below)
    ("gypsy_question_b", 0x17160, 8, 8),
)


def messages(t):
    """{number: ({field: value}, align, [strings])}."""
    def w(a):
        return struct.unpack_from(">H", t, a)[0]

    def sw(a):
        return struct.unpack_from(">h", t, a)[0]

    a = SHOW_MESSAGE
    while not (w(a) == 0x2007 and w(a + 2) == 0x4A40):      # move.l d7,d0; tst.w d0
        a += 2
        if a > SHOW_MESSAGE + 0x200:
            sys.exit("introtext: ShowMessage does not start as expected")
    a += 4
    n, cases = 0, {}
    while True:
        op = w(a)
        if op == 0x6700:                                    # beq.w
            cases[n] = a + 2 + sw(a + 2)
            a += 4
        elif op & 0xF1FF == 0x5140:                         # subq.w #k,d0
            n += ((op >> 9) & 7) or 8
            a += 2
        elif op == 0x0440:                                  # subi.w #imm,d0
            n += w(a + 2)
            a += 4
        else:
            break
    out = {}
    for num, at in sorted(cases.items()):
        if num >= 998:
            continue
        reg, f, strings, align = {}, {}, [], 3
        while True:
            op = w(at)
            if op & 0xF100 == 0x7000:                       # moveq #i,dn
                reg[(op >> 9) & 7] = struct.unpack("b", bytes([op & 255]))[0]
                at += 2
            elif op & 0xFFF8 == 0x3940:                     # move.w dn,(d16,a4)
                f[sw(at + 2)] = reg[op & 7]
                at += 4
            elif op == 0x397C:                              # move.w #imm,(d16,a4)
                f[sw(at + 4)] = w(at + 2)
                at += 6
            elif op == 0x426C:                              # clr.w (d16,a4)
                f[sw(at + 2)] = 0
                at += 4
            elif op == 0x1D7C:                              # move.b #imm,(d16,a6)
                if sw(at + 4) != ALIGN:
                    sys.exit(f"introtext: message {num} sets a local this does not know")
                align = w(at + 2) & 255
                at += 6
            elif op == 0x487A:                              # pea (d16,pc): a string
                p = at + 2 + sw(at + 2)
                strings.append(t[p:t.index(0, p)].replace(b"%c", b"\x7f"))
                at += 4
            elif op == 0x486C:                              # pea (d16,a4): the name
                if sw(at + 2) != NAME:
                    sys.exit(f"introtext: message {num} prints a variable this does not know")
                at += 4
            elif op in (0x2006, 0x3F00, 0x3E80):            # move.l d6,d0; move.w d0,-(a7); move.w d0,(a7)
                at += 2
            elif op in (0x41EC, 0x4EBA, 0x4FEF):            # lea (d16,a4),a0; jsr (d16,pc); lea (d16,a7),a7
                at += 4
            elif op & 0xF1FF == 0x504F:                     # addq.w #n,a7
                at += 2
            elif op == 0x6000 or op & 0xFF00 == 0x6000:     # bra: done
                break
            else:
                sys.exit(f"introtext: message {num}: an instruction this does not know "
                         f"(${op:04X} at text+${at:X})")
        if set(f) != set(FIELDS) or not strings:
            sys.exit(f"introtext: message {num} is not laid out as the others")
        out[num] = ({FIELDS[k]: v for k, v in f.items()}, align, strings)
    return out


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    path = u6st.find(sys.argv[1], "U.PRG")
    prg = open(path, "rb").read()
    if hashlib.sha256(prg).hexdigest() != SHA256:
        sys.exit(f"introtext: {path} is not the U.PRG this was written for")
    t = prg[28:]
    msgs = messages(t)
    if sys.argv[2] == "--list":
        for num, (f, align, strings) in sorted(msgs.items()):
            print(num, " ".join(f"{k}={f[k]}" for k in ORDER), f"align={align}")
            print("    " + b"".join(strings).decode("latin1").replace("\n", "\\n").replace("\x7f", '"'))
        return
    most = max(len(m[2]) for m in msgs.values())
    out = ["/* Made by tools/u6/introtext.py from U.PRG: do not keep. */",
           f"#define INTRO_MESSAGES {len(msgs)}", f"#define INTRO_STRINGS {most}",
           "/* a message: its number; the panel's x, y and shape (BLOCKS.NEW); the text",
           " * box's right and bottom (its width and height, less one); where the box",
           " * goes, x and y; how its lines sit */",
           "static const short intro_message[INTRO_MESSAGES][9] = {"]
    for num, (f, align, strings) in sorted(msgs.items()):
        out.append(f"    {{ {num}, " + ", ".join(str(f[k]) for k in ORDER) + f", {align} }},")
    out += ["};",
            "/* (INTRO_STRINGS of them a message, \"\" where it has no more; %s is the name) */",
            "static const char *intro_text[INTRO_MESSAGES * INTRO_STRINGS] = {"]
    for num, (f, align, strings) in sorted(msgs.items()):
        out.append("    " + ", ".join(c_string(s) for s in strings + [b""] * (most - len(strings))) + ",")
    out.append("};")
    palettes = struct.unpack_from(f">{13 * 16}H", t, 0x178C6)
    out += ["/* the palettes, 16 colours each ($0RGB, three bits a channel as the ST has them) */",
            "#define INTRO_PALETTES 13", "static const unsigned short intro_palette[INTRO_PALETTES * 16] = {"]
    for i in range(0, len(palettes), 16):
        out.append("    " + ", ".join(f"0x{c:03X}" for c in palettes[i:i + 16]) + ",")
    out += ["};", ""]
    open(sys.argv[2], "w").write("\n".join(out))
    print(f"introtext: {sys.argv[2]}: {len(msgs)} messages")


if __name__ == "__main__":
    main()
