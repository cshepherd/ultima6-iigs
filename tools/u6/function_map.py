#!/usr/bin/env python3
"""The port's function inventory: every GAME.PRG function, its MS-DOS
counterpart, and where (if anywhere) the IIGS source has it.

    function_map.py DECOMP [-o docs/function_map.csv] [--summary]

DECOMP is ../ultimavi-decomp. Joined here:
  decomp/GAME.functions.csv   every function: offset, size, how it was
                              compiled, callers, callees, OS calls
  decomp/GAME.c               the line its decompilation starts on
  build/GAME.pcmatch.csv      its MS-DOS counterpart and the evidence
                              (tools/match_pc.py there; `make names`)
  reference/u6-decompiled/SRC the file and line of that counterpart
  this repository's src/      the same function of the MS-DOS source in
                              src/game; elsewhere a function of the same
                              name, or one whose comment names it:
                              "GAME.PRG text+0x10c2"

Columns: st_offset, st_name, size, kind (C, asm, jump island, ...),
decomp_line, pc_name, pc_file, pc_line, evidence, callers, callees,
os_calls, iigs (file:line, empty if not ported).

The csv is the migration tracker: regenerate it (make function-map) after
porting something, and its diff shows what moved.
"""
import argparse
import csv
import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def decomp_lines(path):
    """{offset: line} from the "// ==== name  text+0x..." headers."""
    out = {}
    pat = re.compile(r"^// ==== \S+\s+text\+0x([0-9a-f]+)")
    with open(path, errors="replace") as f:
        for n, line in enumerate(f, 1):
            m = pat.match(line)
            if m:
                out[int(m.group(1), 16)] = n
    return out


def pc_definitions(src):
    """{C_ssss_oooo or name: (file, line)} for the MS-DOS source: a
    definition starts in column 0 and its line ends with '{'."""
    out = {}
    pat = re.compile(r"^(?:cdecl\s+)?(?:static\s+)?(?:/\*(C_[0-9A-F]{4}_[0-9A-F]{4})\*/)?\s*(?:static\s+)?"
                     r"(?:[\w\*]+\s+)*?(?:/\*(C_[0-9A-F]{4}_[0-9A-F]{4})\*/)?\**(\w+)\s*\(.*\{.*$")
    for name in sorted(os.listdir(src)):
        if not name.lower().endswith(".c"):
            continue
        with open(os.path.join(src, name), errors="replace") as f:
            for n, line in enumerate(f, 1):
                m = pat.match(line)
                if m and m.group(3) not in ("if", "for", "while", "switch"):
                    for key in (m.group(1), m.group(2), m.group(3)):
                        if key:
                            out.setdefault(key, (name, n))
    return out


def ported(src_root):
    """({name: file:line}, {offset: file:line}) for the IIGS sources:
    functions defined in column 0 (FGX2_EXPORT in assembly), and
    "GAME.PRG text+0x..." mentions in the comment block above one."""
    names, offsets = {}, {}
    define = re.compile(r"^(?:static\s+)?[\w\*]+(?:\s+[\w\*]+)*?\s+\**(\w+)\s*\([^;]*$")
    export = re.compile(r"^\s+FGX2_EXPORT\s+(\w+)")       # an assembly routine
    mention = re.compile(r"text\+0x([0-9a-fA-F]+)")
    for dirpath, _, files in os.walk(src_root):
        for name in sorted(files):
            if not name.endswith((".c", ".s")):
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, ROOT)
            pending = []
            with open(path, errors="replace") as f:
                for n, line in enumerate(f, 1):
                    m = export.match(line) if name.endswith(".s") else define.match(line)
                    if m:
                        names.setdefault(m.group(1), f"{rel}:{n}")
                        for off in pending:
                            offsets.setdefault(off, f"{rel}:{n}")
                        pending = []
                    elif line.lstrip().startswith(("/*", "*", "//", ";")):
                        pending += [int(x, 16) for x in mention.findall(line)]
                    elif (line.strip() and not line.startswith((" ", "\t", "#", "}"))
                          and not name.endswith(".s")):      # (assembly: EQUs sit in between)
                        pending = []
    return names, offsets


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("decomp")
    ap.add_argument("-o", "--output", default=os.path.join(ROOT, "docs/function_map.csv"))
    ap.add_argument("--summary", action="store_true", help="print totals only, write nothing")
    args = ap.parse_args()
    funcs = read_csv(os.path.join(args.decomp, "decomp/GAME.functions.csv"))
    lines = decomp_lines(os.path.join(args.decomp, "decomp/GAME.c"))
    match = {int(r["st_offset"], 16): r for r in read_csv(os.path.join(args.decomp, "build/GAME.pcmatch.csv"))}
    pc = pc_definitions(os.path.join(args.decomp, "reference/u6-decompiled/SRC"))
    names, offsets = ported(os.path.join(ROOT, "src"))
    # src/game is the MS-DOS source itself, so its functions are found as
    # that source's are: by their C_ssss_oooo address or their name.
    game = pc_definitions(os.path.join(ROOT, "src/game"))
    asm_names, asm_offsets = ported(os.path.join(ROOT, "asm"))
    names = {**asm_names, **names}
    offsets = {**asm_offsets, **offsets}

    rows, done, real = [], 0, 0
    for f in funcs:
        off = int(f["offset"], 16)
        m = match.get(off, {})
        pc_name = m.get("pc_name", "")
        pc_key = m.get("pc_addr") or pc_name
        pc_file, pc_line = pc.get(pc_key, pc.get(pc_name, (m.get("pc_file", ""), "")))
        iigs = names.get(f["name"]) or offsets.get(off, "")
        for key in (m.get("pc_addr"), pc_name, f["name"]):
            if not iigs and key in game:
                iigs = f"src/game/{game[key][0]}:{game[key][1]}"
        if f["prologue"] != "jump island":
            real += 1
            done += bool(iigs)
        rows.append([f"0x{off:05x}", f["name"], f["size"], f["prologue"], lines.get(off, ""),
                     pc_name, pc_file, pc_line, m.get("evidence", ""), f["callers"], f["callees"],
                     f["os_calls"], iigs])
    paired = sum(1 for r in rows if r[5])
    print(f"function_map: {len(rows)} entries ({real} functions, {len(rows) - real} jump islands), "
          f"{paired} paired with MS-DOS, {done} on the IIGS")
    if args.summary:
        return
    with open(args.output, "w", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["st_offset", "st_name", "size", "kind", "decomp_line", "pc_name", "pc_file",
                    "pc_line", "evidence", "callers", "callees", "os_calls", "iigs"])
        w.writerows(rows)
    print(f"function_map: -> {os.path.relpath(args.output, ROOT)}")


if __name__ == "__main__":
    main()
