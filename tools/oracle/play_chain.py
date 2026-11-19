#!/usr/bin/env python3
"""A long session out of short scripts: each plays on from the saved game the
one before it left, on both machines.

    play_chain.py NAME AT KIND SEED LINKS [--build DIR]

A script is at most 96 keys (the ST's key buffer). To get further than
that from the saved game, every link here is a random script of 88 keys
(random_script.py KIND: keys or spells) that ends with Esc, Esc, Ctrl-S,
Y; play_test.py compares the two machines after it, the saved game
among the rest; and the next link starts both from that saved game
(play_test.py --from). The first starts at AT (play_test.py --at, with
its options: "370,418,0;book;level=8").

So the clock runs on, people keep their schedules, hunger and wounds and
what was dropped where carry over, and a difference that takes a
thousand keys to show can show. Stops at the first link that does not
agree, or after which no saved game is left. Exit status 0 if all agree.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
PY = [sys.executable, "-I"]


def main():
    args = [a for a in sys.argv[1:]]
    build = os.path.join(ROOT, "build")
    if "--build" in args:
        i = args.index("--build")
        build = args[i + 1]
        del args[i:i + 2]
    if len(args) != 5:
        sys.exit(__doc__)
    name, at, kind, seed, links = args[0], args[1], args[2], int(args[3]), int(args[4])
    start = ["--at", at]
    for i in range(1, links + 1):
        keys = subprocess.run(PY + [os.path.join(HERE, "random_script.py"), kind, str(seed * 100 + i), "88"],
                              capture_output=True, text=True, check=True).stdout.strip()
        link = f"{name}{i}"
        r = subprocess.run(PY + [os.path.join(HERE, "play_test.py"), link, keys + ",esc,esc,0x13,y",
                                 "--build", build] + start, capture_output=True, text=True)
        lines = [ln for ln in r.stdout.splitlines() if ln.strip()]
        print("\n".join(ln[:200] for ln in lines if not ln.startswith("PLAY")))
        print(f"{name} link {i} of {links}: " + ("agree" if r.returncode == 0 else "DO NOT AGREE"))
        sys.stdout.flush()
        if r.returncode:
            return 1
        saved = os.path.join(build, f"play-{link}.files")
        if not os.path.exists(os.path.join(saved, "OBJLIST")):
            print(f"{name}: link {i} left no saved game")
            return 1
        start = ["--from", saved]
    print(f"CHAIN {name}: {links} links agree")
    return 0


if __name__ == "__main__":
    sys.exit(main())
