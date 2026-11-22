#!/usr/bin/env python3
"""From the introduction into the game, by the keyboard.

    intro_chain.py --build BUILD [--volume IMAGE] [--ram 2M]

The IIGS is started with the introduction program as its startup program
and no test script: the real keyboard, through MAME. Esc is typed over the
opening pictures and J ("Journey Onward") at the menu. The introduction
must then quit into the game (GS/OS starts the program it names when it
quits), and the game must come up and reach its first prompt with the
saved game loaded.

--volume: the game's volume, instead of BUILD/ultima6.po. The release
volume (BUILD/release/ultima6.po) has the introduction as its "Ultima6"
and the game as "U6Game", and the introduction must find it under that
name.

IIGS only. The pictures of the introduction are tools/oracle/intro_test.py's
to check, with a script in place of the keyboard; this is the keyboard,
and the hand-over.
"""
import argparse
import os
import shutil
import struct
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "tools", "mame"))
import mamerun  # noqa: E402
import run_game  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", default=os.path.join(ROOT, "build"))
    ap.add_argument("--seconds", type=float, default=600)
    ap.add_argument("--volume")
    ap.add_argument("--ram", default="8M", help="MAME -ramsize (2M, 4M, 8M)")
    args = ap.parse_args()
    game = run_game.read_map(os.path.join(args.build, "Ultima6.map"))
    rel = lambda name: mamerun.REL + (game[name] & 0xFFFF)      # noqa: E731
    work = tempfile.mkdtemp(prefix="u6chain")
    try:
        vol = os.path.join(work, "ultima6.po")
        shutil.copyfile(args.volume or os.path.join(args.build, "ultima6.po"), vol)
        # Esc at 25 s (the first picture is up by 15 s) and again at 28 s
        # in case the first came too early to be looked at; J at 35 s.
        inputs = [{"at": 1500, "coded": "{ESC}", "after": "start"},
                  {"at": 1680, "coded": "{ESC}", "after": "start"},
                  {"at": 2100, "key": "j", "after": "start"}]
        r = mamerun.run(os.path.join(args.build, "sys-intro.po"), [(rel("u6_state"), run_game.READY)],
                        [("log", rel("dbg_log_buf"), run_game.LOG_SIZE), ("len", rel("dbg_log_len"), 2),
                         ("error", rel("u6_error"), 2), ("shr", 0xE12000, 0x8000)],
                        args.seconds, 240, find=(game["gs_sig"] & 0xFFFF, run_game.SIG), card="cffa2",
                        image2=vol, zip=True, inputs=inputs, ramsize=args.ram)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    d = {k: bytes.fromhex(v["hex"]) for k, v in r.get("dumps", {}).items()}
    bad = []
    if r.get("status") != "hit":
        bad.append(f"the game never came up after the introduction (status {r.get('status')}, "
                   f"frame {r.get('frame')})")
    elif struct.unpack("<H", d["error"])[0]:
        bad.append(f"the game recorded error ${struct.unpack('<H', d['error'])[0]:04X}")
    if "log" in d:
        n = struct.unpack("<H", d["len"])[0]
        for line in d["log"][:n].decode("latin1").splitlines()[:6]:
            print("   ", line)
    if "shr" in d:
        import shr                      # (tools/mame)
        png, _ = shr.render(d["shr"])
        open(os.path.join(args.build, "shot-chain.png"), "wb").write(png)
    for b in bad:
        print("intro_chain:", b)
    print("INTRO TO GAME: " + ("FAIL" if bad else f"PASS  (the game at its prompt at frame {r.get('frame')})"))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
