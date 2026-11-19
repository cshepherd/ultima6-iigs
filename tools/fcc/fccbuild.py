#!/usr/bin/env python3
"""Compile and link C (fcc) and Merlin sources into a GS/OS load file.

    fccbuild.py -o OUT --map OUT.map --work DIR [--express] [--stack BYTES]
                [-I dir]... [-D x=y]... [--data FILE.s]... SRC.c|SRC.s ...

Each .c goes through fcc (FGX at $FGX, default ~/Desktop/work/fgx) and is
split into one file per function, as fgx_pack places files, not
functions, and one fcc file is easily over a 64 KB bank. Merlin .s files
join the link as they are. asm/crt0gs.s (the entry) is always segment 0's
first code. fgx_static links all of it with libfgx and the libc members it
reaches; tools/fcc/fcc_omf.py turns the result into an OMF load file
(type $B3, S16) and a symbol map.

Taken from the Monkey Island port (../somi-iigs-port/iigs/tools/fcc), minus
its ProDOS 8 ENGINE output. docs/TOOLCHAIN.md has the compiler's rules.

Exit status 1 with the failing step's output on stderr.
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
FGX = os.environ.get("FGX", os.path.expanduser("~/Desktop/work/fgx"))
FCC = os.environ.get("FCC", os.path.join(FGX, "toolchain/fcc"))
CRT0_GS = os.path.join(ROOT, "asm/crt0gs.s")


class BuildError(Exception):
    def __init__(self, step, text):
        super().__init__(f"{step}: {text}")
        self.step, self.text = step, text


def run(step, cmd, timeout=900):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise BuildError(step, (r.stderr or r.stdout).strip()[-3000:])
    return r


def split(code, work, stem):
    """fcc's output, one file per function. Each piece repeats the file's
    header and declares its own FGX2_RELOC_COUNT, counted as fcc counts
    it (fgx_gc.fgx2_rows)."""
    sys.path.insert(0, os.path.join(FGX, "toolchain/src/ld"))
    import fgx_gc
    head, parts = [], []
    for line in open(code):
        tok = line.split()[:1]
        if tok == ["FGX2_RELOC_COUNT"]:
            continue
        if tok == ["FGX2_EXPORT"]:
            parts.append([])
        (parts[-1] if parts else head).append(line)
    for f in os.listdir(work):             # an earlier build's extra pieces
        if f.startswith(stem + "_") and f[len(stem) + 1:-2].isdigit() and f.endswith(".s"):
            os.remove(os.path.join(work, f))
    out = []
    for i, p in enumerate(parts):
        out.append(os.path.join(work, f"{stem}_{i:03d}.s"))
        with open(out[-1], "w") as f:
            f.writelines(head + p)
            f.write(f"                FGX2_RELOC_COUNT {fgx_gc.fgx2_rows(head + p)}\n")
    return out


# FGX's linker refuses a program of more than 8 segments: an FGX task has 8
# bank slots. A GS/OS load file has no such limit (the FGX3 format itself
# counts segments in a byte and names them in 7 bits), and the game is more
# than 6 banks of code. So the link runs copies of FGX's fgx_static.py and
# fgx_ld.py, made here with that one number changed; $FGX is not touched.
# Each replacement must match exactly once, or the build stops: FGX has
# changed, and this needs a look.
MAX_SEGS = 40

LINKER_EDITS = {
    "fgx_static.py": [
        ("HERE = os.path.dirname(os.path.abspath(__file__))\n",
         "HERE = {ld!r}\n"),
        ('os.path.join(HERE, "fgx_ld.py"), mpath,',
         '{fgx_ld!r}, mpath,'),
        ("6 - len(extra), need_lits)", "{max} - 2 - len(extra), need_lits)"),
        ("if len(segs) + len(banks) > 8:", "if len(segs) + len(banks) > {max}:"),
    ],
    "fgx_ld.py": [
        ("sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))\n",
         "sys.path.insert(0, {ld!r})\n"),
        ("sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(\n"
         "    os.path.dirname(os.path.abspath(__file__)))), \"tools\"))\n",
         "sys.path.insert(0, {tools!r})\n"),
        ("MAX_SEGS = 8\n", "MAX_SEGS = {max}\n"),
    ],
}


def linker(work):
    """The path of the patched fgx_static.py (see MAX_SEGS)."""
    ld = os.path.join(FGX, "toolchain/src/ld")
    out = os.path.join(work, "fgxld")
    os.makedirs(out, exist_ok=True)
    paths = {name: os.path.join(out, name) for name in LINKER_EDITS}
    for name, edits in LINKER_EDITS.items():
        text = open(os.path.join(ld, name)).read()
        for old, new in edits:
            if text.count(old) != 1:
                raise BuildError("link", f"{name} in {ld} no longer has exactly one "
                                 f"{old.strip()!r}: see MAX_SEGS in tools/fcc/fccbuild.py")
            text = text.replace(old, new.format(ld=ld, fgx_ld=paths["fgx_ld.py"], max=MAX_SEGS,
                                                tools=os.path.join(FGX, "toolchain/tools")))
        with open(paths[name], "w") as f:
            f.write(text)
    return paths["fgx_static.py"]


def build(sources, output, mapf, work, incs=(), defs=(), data_asm=(), omf=()):
    """data_asm: Merlin data files (the data segment), as fcc's own.
    omf: fcc_omf.py's extra arguments."""
    os.makedirs(work, exist_ok=True)
    pieces, data, asm = [], [os.path.abspath(d) for d in data_asm], []
    stems = set()
    for src in sources:
        stem = os.path.splitext(os.path.basename(src))[0]
        if src.endswith(".s"):
            asm.append(os.path.abspath(src))
            continue
        if stem in stems:
            raise BuildError("fccbuild", f"two C sources are named {stem}.c: outputs would collide")
        stems.add(stem)
        code, dat = os.path.join(work, stem + ".s"), os.path.join(work, stem + ".data.s")
        # --signed-char: the game's C comes from 68000 and 8086 compilers,
        # where a char not declared unsigned is signed. -fno-safepoints: no
        # FGX kernel to yield to; the loop-top test reads FGX's fixed
        # $00:030A, which under GS/OS belongs to the system.
        cmd = [FCC, "--signed-char", "-fno-safepoints", "--data-segment", dat, src, "-o", code,
               "-I", os.path.join(ROOT, "tools/fcc/include")]
        for i in incs:
            cmd += ["-I", i]
        for d in defs:
            cmd += ["-D" + d]
        r = run(f"fcc {os.path.basename(src)}", cmd)
        # fcc's warnings, which a build that goes through would otherwise
        # never show. One kind is left out: the game's old C (src/game)
        # calls nearly every function without declaring it, 1,175 times,
        # and tools/check_game_source.py looks at what that can break.
        # Anywhere else an undeclared function is a mistake.
        old_c = os.sep + os.path.join("src", "game") + os.sep in os.path.abspath(src)
        for ln in (r.stderr + r.stdout).splitlines():
            if "warning:" in ln and not (old_c and "implicit declaration" in ln):
                print(ln, file=sys.stderr)
        pieces += split(code, work, stem)
        data.append(dat)
    fgx, ld = os.path.join(work, "out.fgx"), os.path.join(work, "ld")
    lib = os.path.join(FGX, "build/static_libs/libfgx")
    run("link", [sys.executable, linker(work),
                 "--name", "engine", "--dir", ld,
                 "--code", ",".join([CRT0_GS] + asm),
                 "--pack", ",".join(pieces), "--data", ",".join(data),
                 "--lib", f"{lib}.s,{lib}.data.s", "--out", fgx])
    return run("pack", [sys.executable, "-I", os.path.join(HERE, "fcc_omf.py"), "--fgx", fgx,
                        "--ld", ld, "-o", output, "--map", mapf] + list(omf)).stdout


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sources", nargs="+")
    ap.add_argument("-o", "--output", required=True)
    ap.add_argument("--map", required=True)
    ap.add_argument("--work", required=True, help="scratch directory for the link")
    ap.add_argument("-I", dest="incs", action="append", default=[])
    ap.add_argument("-D", dest="defs", action="append", default=[])
    ap.add_argument("--data", action="append", default=[], metavar="FILE.s",
                    help="a Merlin data-segment file")
    ap.add_argument("--express", action="store_true", help="add ~ExpressLoad")
    ap.add_argument("--stack", help="direct page + stack bytes (default 0x1000)")
    args = ap.parse_args()
    omf = (["--express"] if args.express else []) + (["--stack", args.stack] if args.stack else [])
    try:
        sys.stdout.write(build(args.sources, args.output, args.map, args.work,
                               args.incs, args.defs, args.data, omf))
    except BuildError as e:
        sys.exit(f"fccbuild: {e.step} failed:\n{e.text}")


if __name__ == "__main__":
    main()
