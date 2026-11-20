#!/usr/bin/env python3
"""The game's own music, heard: the game is started with its music on,
left in the fight it begins in, then told to break off, and what comes
out of the machine must be the songs the game says it is playing.

    game_music.py --build BUILD [--program game|intro|ending] [--first 14] [--second 16]
                  [--seed N] [--ram 8M] [--zip] [--keep OUT.m4a]

MAME boots the game (tools/run_game.py --music) and records the machine's
sound. The saved game a new volume has begins in a fight, so the first
song is "engage" (7); after --first seconds B is pressed, the fight is
broken off and the game picks a song for where the party stands (in the
castle: one of four, by the seed). music_song (src/platform/iigs/
bgmusic.c) is traced: for each song it held for eight seconds or more,
that stretch of the recording is set beside the song's module as
tools/music/modplay.py plays it, the way tests/music/ntp_test.py does for
a tune by itself. Two songs must have been played and agree.

What this has in it that ntp_test.py has not: the game finding the player
and the tunes on its volume, the player living beside the game, one tune
stopped and another started, and the game's choice of song.

--program intro, --program ending: the same of the other two programs,
each played by a script of its test (tools/oracle/intro_test.py and
ending_test.py, --timing --paced --music). The introduction's goes
through its opening scenes ("bootup", 2), the menu ("ultima", 1) and the
start of the story ("intro", 3); the ending is played right through
("brit" 10, "gargoyle" 11, "end" 12). All three songs must be heard.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import ntp_test  # noqa: E402

# the game's song numbers (src/game/music.c) and the tunes of build/music
SONGS = {1: "U6-THEME", 2: "U6-BOOT", 3: "U6-INTRO", 4: "U6-CREAT", 5: "U6-FORES", 6: "U6-HORNP",
         7: "U6-MELEE", 8: "U6-STONE", 9: "U6-DUNG", 10: "U6-BRIT", 11: "U6-GARG", 12: "U6-END"}
LEAST = 8                               # seconds a song must have played to be judged
INTRO_SCRIPT = "60:esc 30000:i 30000:esc 2000:-"     # (the menu and the story ask many times a frame)
# what must be heard, in this order (other songs may come between and after)
WANTED = {"game": [7], "intro": [2, 1, 3], "ending": [10, 11, 12]}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", default=os.path.join(ROOT, "build"))
    ap.add_argument("--program", choices=("game", "intro", "ending"), default="game")
    ap.add_argument("--first", type=int, default=14, help="seconds of the fight's song")
    ap.add_argument("--second", type=int, default=16, help="seconds after the fight is broken off")
    ap.add_argument("--seed", type=lambda v: int(v, 0), default=0x2468)
    ap.add_argument("--ram", default="8M")
    ap.add_argument("--zip", action="store_true")
    ap.add_argument("--keep", metavar="FILE", help="keep the machine's recording here")
    args = ap.parse_args()
    work = tempfile.mkdtemp(prefix="u6gm")
    try:
        heard = os.path.join(work, "heard.wav")
        if args.program == "game":
            cmd = [sys.executable, os.path.join(ROOT, "tools", "run_game.py"), "--build", args.build, "--music",
                   "--seed", str(args.seed), "--key", f"{args.first}:b", "--after", str(args.second),
                   "--wav", heard, "--trace", "music_song", "--dump", "music_error:2",
                   "--dump", "music_changes:2", "--ram", args.ram,
                   "--seconds", str(args.first + args.second + 400)]
            if args.zip:
                cmd.append("--zip")
        else:
            cmd = [sys.executable, os.path.join(ROOT, "tools", "oracle", f"{args.program}_test.py"),
                   "--build", args.build, "--timing", "--paced", "--music", heard]
            if not args.zip:
                cmd.append("--slow")
            if args.program == "intro":
                cmd += ["--seed", str(args.seed), "--ram", args.ram, INTRO_SCRIPT]
        r = subprocess.run(cmd, capture_output=True, text=True, stdin=subprocess.DEVNULL)
        out = r.stdout + r.stderr
        for line in out.splitlines():
            if "music" in line or line.startswith("GAME:") or "error" in line.lower():
                print("   ", line)
        trace = re.search(r"^trace music_song: (.*)$", out, re.M)
        if r.returncode or not trace:
            print(f"the {args.program}'s music: it did not run through: FAIL")
            sys.stdout.write(out[-1500:])
            return 1
        changes = [(int(f), int(v)) for f, v in (w.split("=") for w in trace.group(1).split())]
        theirs, rate = ntp_test.mono(heard)
        total = len(theirs) / rate
        if args.keep:
            ntp_test.keep(heard, args.keep, changes[0][0] / 60.0 if changes else 0.0)
        judged, bad = [], 0
        for k, (frame, song) in enumerate(changes):
            start = frame / 60.0
            end = changes[k + 1][0] / 60.0 if k + 1 < len(changes) else total
            if song not in SONGS or end - start < LEAST:
                continue
            ours, our_rate = ntp_test.module_sound(os.path.join(args.build, "music", SONGS[song] + ".mod"), work)
            mean, worst, _, loud = ntp_test.agreement(theirs, rate, ours, our_rate, start, int(end - start))
            good = mean >= 0.85 and worst >= 0.70 and loud > 50
            bad += not good
            judged.append(song)
            print(f"   song {song} ({SONGS[song]}) from {start:.1f} s for {end - start:.1f} s: agrees {mean:.2f} "
                  f"with its module (the worst stretch {worst:.2f}), loudness {loud:.0f}: "
                  + ("as it should be" if good else "NOT IT"))
    finally:
        shutil.rmtree(work, ignore_errors=True)
    want = iter(judged)                 # (the wanted songs, in their order, among those judged)
    good = not bad and len(set(judged)) >= 2 and all(song in want for song in WANTED[args.program])
    print(f"the {args.program}'s music: songs {' then '.join(str(s) for _, s in changes) or 'none'}; "
          f"{len(judged)} judged: " + ("PASS" if good else "FAIL"))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
