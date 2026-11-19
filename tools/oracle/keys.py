"""A key script for the game: the same keys for the ST and the IIGS.

Both games read their keys through a queue of 16-bit codes: the ST's ring
buffer (KBD_ring, 100 words, filled by its keyboard interrupt), and the
IIGS program's test queue (src/engine/kbd.c, filled from DATA/U6TEST).
A script is loaded whole into each before the game asks for its first
key, so every key is there the moment the game wants one: what the two
games do then depends on nothing but the keys and the random seed.

One thing has to be bent for that. Reading a command, both games take
every key that is waiting and keep only the last, so that typing ahead
does not queue up commands; a preloaded script would be swallowed whole.
The IIGS's test queue therefore hands out one key a request, and the ST's
routine (GAME.PRG text+0x3639e) is patched in memory to do the same: the
branch at text+0x363a8 that skips the drain is made unconditional. That is
the only change to the original when it is given keys.

A script is a comma-separated list. Each item is a name below, a single
character, or a number (0x148). The codes are the ones both games use
(the IBM PC's: ASCII, or $100 + scan code); the keypad and Alt keys are
left out because the ST gives those codes of its own.
"""

NAMES = {
    "up": 0x148, "down": 0x150, "left": 0x14B, "right": 0x14D,
    "return": 13, "esc": 27, "space": 32, "tab": 9, "comma": ord(","),
}
MAX_KEYS = 96                           # (the ST's buffer is a ring of 100)


def parse(script):
    """The script's codes."""
    out = []
    for item in script.split(","):
        item = item.strip()
        if not item:
            continue
        if item in NAMES:
            out.append(NAMES[item])
        elif len(item) == 1:
            out.append(ord(item))
        else:
            try:
                out.append(int(item, 0))
            except ValueError:
                raise SystemExit(f"keys: no key \"{item}\"; names are {' '.join(sorted(NAMES))}")
    if len(out) > MAX_KEYS:
        raise SystemExit(f"keys: {len(out)} keys; a script holds {MAX_KEYS}")
    return out


MAX_MOUSE = 64


def parse_mouse(script):
    """A mouse script: steps "N:X,Y,B" apart by spaces. From the N-th
    time the game looks at the mouse in its input loop (CON_waitInput: once
    each time round, counted from 1), the pointer is at (X, Y) with
    buttons B down (0 none, 1 left, 2 right, 3 both). A click is two
    steps, down and up; the last step should leave the buttons up, or the
    game never comes to rest. The game goes round that loop once for every
    key it asks for and does not get, and a test is cut short at the 400th
    such time (src/engine/kbd.c MOUSE_STUCK), so a script has to be over
    well before. Returns [(n, x, y, b)], in order."""
    out = []
    for word in script.split():
        n, _, rest = word.partition(":")
        x, y, b = (int(v, 0) for v in rest.split(","))
        if not (0 <= x < 320 and 0 <= y < 200 and 0 <= b <= 3):
            raise SystemExit(f"keys: mouse step {word}: out of range")
        out.append((int(n, 0), x, y, b))
    if out != sorted(out) or len({n for n, _, _, _ in out}) != len(out) or (out and out[0][0] < 1):
        raise SystemExit("keys: mouse steps must have rising times, from 1")
    if len(out) > MAX_MOUSE:
        raise SystemExit(f"keys: {len(out)} mouse steps; a script holds {MAX_MOUSE}")
    return out

