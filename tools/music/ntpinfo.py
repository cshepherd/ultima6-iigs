#!/usr/bin/env python3
"""What NinjaTracker's converter says of each tune (the .txt it leaves
beside an .ntp), in one table: how much of the sound chip's memory and
how many of its oscillators the music takes, and what is left for sound
effects and speech.

    ntpinfo.py DIR [OUT.txt] [--reserve BYTES]

--reserve: the last BYTES of the sound chip's memory must be free in
every tune (the game's own, for effects and speech: the player writes
only where a tune's instruments are); exit status 1 if one is not.

"Oscillators": how many the tracks take (one that plays a beginning and
then a loop takes two), and which. The player streams a sound through a
buffer of 512 bytes in the sound chip's memory, at a multiple of 512
(NTPstreamsound), on oscillators of its own: one to keep time and one or
more to play. "Buffers" is how many such places are free; "largest" the
biggest free piece that begins at a multiple of its own size, as a
sample put there whole would need.
"""
import glob
import os
import re
import sys


def read(path):
    text = open(path).read()
    pages = "".join(re.findall(r"^\$[0-9a-f]000 ([0-3]{16})$", text, re.M))
    if len(pages) != 256:
        return None
    used = [c != "0" for c in pages]
    oscillators = re.findall(r"^Oscillator (\d+): (.+)$", text, re.M)
    taken = sum(1 for _, what in oscillators if what.strip().startswith("Track"))
    last = max([int(n) for n, what in oscillators if what.strip().startswith("Track")] or [0])
    buffers = sum(1 for i in range(0, 256, 2) if not used[i] and not used[i + 1])
    largest = 0
    size = 128
    while size and not largest:
        for at in range(0, 256, size):
            if not any(used[at:at + size]):
                largest = size * 256
                break
        size //= 2
    tracks = re.search(r"Number of tracks: (\d+)", text)
    top = 256
    while top and not used[top - 1]:
        top -= 1
    return dict(pages=sum(used), buffers=buffers, largest=largest, oscillators=taken, last=last, top=top,
                of=len(oscillators), tracks=int(tracks.group(1)) if tracks else 0,
                streamed=len(re.findall(r"streamed=yes", text)))


def main():
    args = [a for a in sys.argv[1:]]
    reserve = 0
    if "--reserve" in args:
        k = args.index("--reserve")
        reserve = int(args[k + 1])
        del args[k:k + 2]
    if not args:
        sys.exit(__doc__)
    lines = ["tune        tracks  oscillators  sound RAM used  highest byte  512-byte buffers free  largest free piece  NTP bytes",
             "----------  ------  -----------  --------------  ------------  ---------------------  ------------------  ---------"]
    most = 0
    bad = 0
    for path in sorted(glob.glob(os.path.join(args[0], "*.txt"))):
        stem = os.path.splitext(path)[0]
        if not os.path.exists(stem + ".ntp"):
            continue
        r = read(path)
        if not r:
            continue
        over = reserve and r["top"] * 256 > 65536 - reserve
        bad += bool(over) + bool(r["streamed"])
        most = max(most, r["last"])
        lines.append(f"{os.path.basename(stem):10s}  {r['tracks']:6d}  {r['oscillators']:4d} (0-{r['last']:2d})  "
                     f"{r['pages'] * 256:8,d} bytes         ${r['top'] * 256 - 1:04X}  {r['buffers']:21d}  "
                     f"{r['largest']:12,d} bytes  {os.path.getsize(stem + '.ntp'):9,d}"
                     + ("   (STREAMED INSTRUMENTS)" if r["streamed"] else "")
                     + ("   (IN THE RESERVE)" if over else ""))
    lines.append(f"(oscillators: the tracks' are the first; 31 is the player's clock; {most + 1} to 30 are free in every tune)")
    if reserve:
        lines.append(f"(sound RAM kept free in every tune: ${65536 - reserve:04X} to $FFFF, {reserve:,} bytes, "
                     f"{reserve // 512} buffers of 512)")
    text = "\n".join(lines) + "\n"
    if len(args) > 1:
        open(args[1], "w").write(text)
    sys.stdout.write(text)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
