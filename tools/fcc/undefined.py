#!/usr/bin/env python3
"""List the symbols a program refers to and nothing defines.

    undefined.py WORKDIR [ASM.s ...]

WORKDIR is fccbuild.py's --work folder after the compile step. The linker
(Merlin 32 under fgx_static) stops at the first unknown name; this reads
fcc's assembly output instead and prints them all at once, with the files
that use each. Defined: every label in the work folder's files, in the
given assembly sources, and in FGX's libraries. Heuristic, for bring-up:
it reads operand fields, not the assembler's mind.
"""
import os
import re
import sys

FGX = os.environ.get("FGX", os.path.expanduser("~/Desktop/work/fgx"))
LIB = os.path.join(FGX, "toolchain/lib")
IDENT = re.compile(r"[A-Za-z_]\w*")
SKIP = {"A", "X", "Y", "S", "ENT", "EXT"}


def labels(path, out):
    for line in open(path, errors="replace"):
        m = re.match(r"^([A-Za-z_]\w*)", line)
        if m:
            out.add(m.group(1))
        m = re.match(r"^\s+FGX2_EXPORT\s+(\w+)", line)
        if m:
            out.add(m.group(1))


def main():
    work = sys.argv[1]
    defined, used = set(), {}
    files = [os.path.join(work, f) for f in sorted(os.listdir(work))
             if f.endswith(".s") and not re.search(r"_\d\d\d\.s$", f)]
    for f in files + sys.argv[2:]:
        labels(f, defined)
    for root, _, names in os.walk(LIB):
        for n in names:
            if n.endswith(".s"):
                labels(os.path.join(root, n), defined)
    static = os.path.join(FGX, "build/static_libs")
    for n in os.listdir(static):
        if n.endswith(".s"):
            labels(os.path.join(static, n), defined)
    for f in files:
        if f.endswith(".data.s"):
            pat = re.compile(r"FGX2_LONG_PTR\s+\w+;(\w+)")
        else:
            pat = None
        for line in open(f, errors="replace"):
            if line.lstrip().startswith(";") or not line.startswith((" ", "\t")):
                body = re.sub(r"^\S+", "", line) if not line.startswith((" ", "\t", ";")) else line
            else:
                body = line
            body = body.split(";", 1)[0] if pat is None else body
            parts = body.split(None, 1)
            if len(parts) < 2:
                continue
            op, operand = parts
            if pat is not None:
                names = pat.findall(body)
            elif op in ("DO", "FIN", "ELSE", "MX", "FGX2_MODE", "FGX2_RELOC_COUNT", "FGX2_EXPORT"):
                continue
            else:
                names = IDENT.findall(operand)
            for n in names:
                if n in SKIP or n in defined or n.startswith(("_fcc", "FGX2")) or n.endswith("_FRAMESIZE") \
                        or n.endswith("_STKGUARD"):
                    continue
                used.setdefault(n, set()).add(os.path.basename(f).replace(".data.s", "").replace(".s", ""))
    for n in sorted(used):
        print(f"{n:28s} {' '.join(sorted(used[n]))}")
    print(f"{len(used)} undefined", file=sys.stderr)


if __name__ == "__main__":
    main()
