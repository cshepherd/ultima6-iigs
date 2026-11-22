# Ultima VI for the Apple IIGS

A native GS/OS port of *Ultima VI: The False Prophet*, built from the Atari
ST version: its gameplay, its 16-colour graphics and its data files. The
plan is `ultima_vi_iigs_port_plan.md`.

None of the game is in this repository. You need the original Atari ST
files; the build converts what it must and puts them on a disk image.

## Status

Milestones are the plan's (section 3).

| | Gate | State |
|---|---|---|
| M0 | A GS/OS application starts and exits cleanly; fixtures and ST references recorded | Met |
| M1 | The same map scene as the ST; masks and tile remapping work | Met: pixel for pixel |
| M2 | Map streaming and the view builder from the original assets | Met: surface and dungeon levels, area changes |
| M3 | Load a saved game and walk around | Met in MAME |
| M4 | Full silent playability | Under way: everything tried so far behaves as on the ST (below), by keyboard and by mouse; much of the game is untried |
| M5 | Saves | Saving and restoring work and write the ST's files byte for byte, at peace, mid-fight and after area changes. A write made to fail in the middle of a save brings up the game's own "Disk full" question, and the saved game is whole afterwards (`make test-game`); a volume that really is full has not been tried |
| M6 | Performance and packaging | Measured and about twice as fast as the first build (`docs/PORTING.md`, "Speed"); usable at 16 MHz, slow at 2.8; on a real IIGS at 8 MHz it runs well. The introduction and the ending are timed against the ST's and keep its pace. `make release` makes the volume to play from, the program with its Finder icon and a version record (`make release-shot` boots the Finder in MAME and saves pictures of it there). No installer: the volume is the installation |

The ending is there: when the quest is done ("The Codex has
vanished!", as on the ST) the game quits into a second program,
`U6End`, the ST's `END.PRG`: its pictures, its words, how long the
quest took. Run beside the original with the same keys at the same
moments, every picture it shows is the ST's pixel for pixel
(`make test-ending`).

The introduction is there too, as a third program: the ST's `U.PRG`,
all of it but "Transfer a Character" (from an Ultima V disk). The
opening pictures and scenes (at home, the storm, the stones and the
moongate), the main menu, the introduction itself (the arrival in
Britannia), the acknowledgements, and character creation (name, sex,
portrait, the walk to the gypsy's wagon, her vials and seven questions,
the flask). Given the same keys at the same moments as the original,
every picture it shows is the ST's pixel for pixel, 162 of them, and
the saved game with a new Avatar in it is the ST's byte for byte
(`make test-intro`). Where the ST refuses to make a character once a
game is in progress ("run the install program"), it asks whether to
begin a new one, and does.

Both go at the original's pace: with an accelerator the pictures are
held back to the time the ST would have taken to draw each, and at
2.8 MHz they keep up with it except where the whole screen moves (the
storm seen from the door: a little over half its speed there).
`docs/PORTING.md`, "Speed", has the numbers and how they were got.

On the release volume (`make release`) the program to start, `Ultima6`,
is this introduction, as on the ST; "Journey Onward" goes on into the
game (`U6Game` beside it), and the game into the ending. The volume the
tests use has the game as `Ultima6` and the introduction as `Intro`,
and `make run` starts the game directly.

What runs today: the original game, from the ST's saved game, by keyboard
and mouse: walking, fighting, dying and being raised, casting (all
eight circles), talking (some fifty people tried), the status pages,
camping, day and night and everybody's schedules, dungeons, ships, a
balloon, moon gates (the Orb's and midnight's), a shrine freed with its
rune and mantra, saving and restoring. Music, if the volume has it; the
FM Towns edition's voices and sound effects, if their volume is there.

How it is known to be right: the original `GAME.PRG` runs in Hatari from
the same random seed and is given the same keys and the same mouse
clicks (`make test-st`, `docs/PORTING.md`). After each of the 94 scripts
in `tests/play/scripts.txt`, on both machines:

- 62 of the game's variables are equal, every object and NPC among them,
  and the random seed as the last key was obeyed;
- the screens are equal pixel for pixel, but for what animates by itself;
- the files in the game's save folder are equal byte for byte.

A third of the scripts use the mouse: both games are shown the same
pointer and buttons at the same moments of their input loops. The way
from the real mouse to that point is the IIGS's own and is tried on the
IIGS alone (`make test-game` clicks on the map through MAME's mouse).

The PC-98 edition's look, if its disks are there (`make pc98`, from the
`.hdm` images in `pc98/`): the same program on a volume of its own,
`build/ultima6-pc98.po`, with that edition's tiles, palette, screen frame,
spellbook parchment and portraits in place of the ST's
(`tools/u6/pc98.py`, which reads them as the PC-98's graphics driver and
program do). Its fire, lava and fountains cycle colours as the PC-98's do.
The interface's colours are the game's own numbers, which on the PC-98's
palette are the MS-DOS game's EGA colours (brown text where the ST's is
red); the mouse pointers are the ST's shapes in the nearest of its greys.
The introduction and the ending are the ST's. `make test-pc98`: every
tile drawn alike in assembly and in C in every frame, and as the host
decodes it.

Not there yet:

- A real machine's sound. The music is there: the twelve tunes, made from MIDI
  files of them with the Roland MT-32's own patches cut from a SoundFont
  (`make music`; neither is in the repository, and without them the game
  is silent), played by NinjaForce's NinjaTracker+ player where the game
  itself asks for them: in the game, the introduction and the ending
  (`docs/PORTING.md`, "Music"; Control-Z turns it off). So are the FM
  Towns edition's voices, from that edition's disc (not in the
  repository either), on an HFS volume of their own beside the game's,
  spoken as the conversations print their lines (and a pause after a
  spoken line goes on by itself when the voice ends): 6,385 lines of 198
  characters (`make speech-volume`; `docs/fmtowns-audit.md`), so far
  heard on the emulated IIGS only. So are that edition's sound effects,
  on the same volume, where it plays them: the MS-DOS game's places for
  an effect, the words of every spell cast, and the sounds of clocks,
  bells, fires, fountains, water wheels and fields near the party
  (`make test-sfx`; `docs/fmtowns-audit.md`, "The sound effects").
  Open-Apple-N, -S and -V turn the music, the effects and the voices off
  and on, each on its own (kept for the next time in the saved game's
  folder, SOUNDPREFS). A player who wants the effects but never the voices
  can use the effects-only volume instead (`make sfx-volume`, 0.7 MB;
  any disk card will do), or delete or move the full volume's Snnn files
  and keep its SFX and INFO: a missing file is silence, never a fault.
  Every tune leaves the last quarter of the sound chip's memory and eleven of
  its oscillators free, which the voices and the effects use.
- Speed. At 16 MHz a step takes a quarter of a second and a round of
  the opening fight under three seconds; at 2.8 MHz five times that
  (`docs/PORTING.md`, "Speed"). The hottest loops are in assembly; the
  rest of the game's logic is unoptimized compiler output. (The
  introduction and the ending are not behind: see above.)
- Untried: most of the quest (one shrine has been freed), most of what
  is for sale (one thing has been bought), much of the world.
  Ninety-four scripts and some 300 random ones beside them are a small
  part of a large game, and the scripts after the first fifty-eight
  found three faults that none before could have: every object the
  game creates, every comparison of typed words (below).
- Only MAME has run it, with 2 to 8 MB (1 MB is not enough): the program
  is 680 KB and takes about 660 KB more, nearly all of it once at
  start-up (the tiles are 490 KB). No real IIGS yet.
- "Transfer a Character" in the introduction's menu does nothing.

Things learned that the plan did not know:

- The MS-DOS reconstruction compiles under fcc nearly as it stands, so
  the port is that source (`src/game`), not a rewrite: 12 of its 18
  modules differ from the reference in under 5 lines.
- The ST's `.EGA` tile files are not the MS-DOS format: ST bitplane words
  in a format of their own (`docs/TILE_FORMAT.md`).
- The ST's data files keep the MS-DOS layouts but hold 16-bit numbers
  high byte first.
- fcc pads structs and miscompiles one form of struct assignment
  (`docs/TOOLCHAIN.md`); the comparison with the ST found the second.
- FGX's linker stops at 8 segments; the game needs 13.
- fcc works out a call's arguments last to first and the ST's compiler
  first to last; where two arguments each draw a random number the games
  parted ways. And the silent port still has to choose its songs: that
  draws one too.
- The ST draws its missiles in black: its sprite routine loses their
  colours (`docs/PORTING.md`). And it crashes when Web is cast beside
  the caster: a missile that has nowhere to go is drawn at a place
  nobody set. The port does not draw it.
- The game reads a table's entry -1 where a creature has no class, and
  gets away with it on the ST and the PC. Under fcc that read lands in
  another bank, in the middle of the program's code; the play tests now
  watch for it.
- The game makes most new objects through one function that takes a
  struct by value and has no `return`: the MS-DOS source declares it
  nowhere and relies on the register the last call left its result in.
  fcc passed the struct's address and returned 0. A moon gate opened
  with the Orb was the first thing in the tests to show it.
- Random conversations (each person's own keywords, from the game's
  files) found that no two strings ever compared equal without regard to
  case: a pointer cut to 16 bits in the game's source, and a library
  macro used with `*p++` in the port's own. Mantras and wishes went
  with it.
- `GAME.PRG` runs on its own from a folder holding all its files, given
  the arguments `JJS 0 0 0`: no intro, no disk swaps. That makes the
  original a scriptable reference.
- The palette in `GAME.PRG` is 4 bits a channel: the IIGS palette as it
  stands.

## Playing

The game is the ST's, and plays as its manual says. What the IIGS
keyboard changes:

| Key | Does |
|---|---|
| Arrow keys, or the keypad (7, 9, 1 and 3 go diagonally) | walk; point when a command asks where |
| A C T L G D M U R B | attack, cast, talk, look, get, drop, move, use, rest, begin or break off combat |
| Space, Esc | pass; give up a command |
| 1 to 8, 0 | one party member alone; the whole party again |
| Open-Apple with 1 to 8 | that member's pack (F1 to F8 on the PC and ST) |
| Open-Apple with 0, or / | the party (F10) |
| Tab | the pointer into the pack and back |
| Open-Apple with a command's letter | make it what a mouse click does (Alt on the PC) |
| Control-S, Control-R | save; restore |
| Control-Q, or Open-Apple with X | leave the game |
| Control-Z | all sound off and on (the original's) |
| Open-Apple with N, S or V | the music, the sound effects or the voices off and on |
| Delete | backspace when typing |

The mouse does what it does on the ST: click on the map to walk there or
to aim the command in hand, on the row of icons for a command, on a name
for that member's pack. The pointer is the system's cursor wearing the
game's ten pointers, so it moves whatever the game is doing, and a click
made while creatures take their turns is acted on when they are done.
The ST's right button is the click with Open-Apple or Option held (or a
second button, on a mouse that has one). The left arrow key is Control-H to this
keyboard, so the game's Control-H ("help") is not to be had.

`make run` starts the game in a MAME window. For a real IIGS or another
emulator, `make release` leaves `build/release/ultima6.po`: a ProDOS
volume with the program to start, `Ultima6` (the introduction and its
menu), the two it goes on into, `U6Game` and `U6End`, and their `DATA`
folder (`ultima6.hdv` beside it is the same bytes, the name a CFFA3000
wants). It has the PC-98 edition's look (above), so its disks must be
in `pc98/`; `make release RELEASE_LOOK=st` makes it with the ST's. Mount
it, or copy the four anywhere and keep them together, and
launch `Ultima6` under GS/OS (System 6, 2 MB or more). Esc skips the
opening; J at the menu is "Journey Onward". The volume holds the
game's data as converted from your own disks: yours to use, not to pass
on.

## Building

Prerequisites, with the paths the Makefile assumes (override on the
command line):

| What | Default |
|---|---|
| fcc, the C compiler, with FGX's static libraries built | `FGX=~/Desktop/work/fgx` |
| The ST disks, extracted | `GAME_DATA=~/Desktop/work/ultimavi-decomp/extracted` |
| The decompilation (for `make function-map` only) | `DECOMP=~/Desktop/work/ultimavi-decomp` |
| A System 6 hard-disk image | `GSOS_DISK=~/Desktop/work/ddiigs/assets/system6.hdv` |
| `merlin32`, `cadius`, `python3`, Homebrew `mame`, Ample's ROMs (`apple2gs`, ROM 03) | on `PATH` / `~/Library/Application Support/Ample` |
| For `make test-st` only: `hatari` (with its EmuTOS image), `m68k-elf` binutils | on `PATH` |

```
make                 # build/Ultima6, build/ultima6.po, build/sys.po (about 40 s)
make test            # everything below but test-st
make test-host       # asset tools against the original files; the game source for two
                     # things fcc compiles differently (tools/check_game_source.py)
make test-gsos       # toolchain and platform probe under GS/OS in MAME
make test-game       # the game in MAME: start-up, tile self-test, clean quit, a walk, a mouse click,
                     # a save with a write that fails
make test-st         # against the original game in Hatari (about 20 min, four scripts at a time): start-up,
                     # test-play (the key and mouse scripts of tests/play on both machines),
                     # test-ending (the ending against END.PRG) and test-intro (the introduction
                     # against U.PRG, and from it into the game)
make music           # build/music: the tunes as modules and NTP files, from u6midi/*.MID (needs PHP and
                     # NinjaForce's converter: NTP_SRC), with the converter's report on each (.txt) and
                     # SUMMARY.txt: what each takes of the sound chip. Instruments: the MT-32's, from
                     # u6midi/*.sf2 if there is one (MUSIC_SF2), below the last MUSIC_RESERVE bytes
                     # (16384) of the chip's memory; else made ones
make test-music      # their notes against the MIDI files'; two of them played on the IIGS in MAME by
                     # NinjaTracker's player (assembled with Merlin32 from NTP_PLAYER_SRC) and listened to;
                     # and the game started with its music on: its songs must be the ones it says
make speech          # build/speech: the FM Towns disc's speech listed, and each spoken line's place in
                     # the ST's conversation scripts (FMTOWNS_SRC: the disc's folder)
make speech-volume   # build/speech/U6SPEECH.hdv: the voices, an HFS volume of 176.5 MB, for a disk of its own
make sfx-volume      # build/speech/U6SPEECH-SFX.hdv: the same volume with the sound effects only, 0.7 MB
make test-speech     # two conversations in the game on the emulated IIGS with a small such volume, heard
make test-sfx        # the sound effects in the game, heard: a spell, a clock, a fountain; the switches
                     # (Open-Apple-N, -S, -V) and the effects-only volume
make pc98            # build/ultima6-pc98.po: the game with the PC-98 edition's look (PC98_SRC: the
                     # folder of its .hdm disk images, default pc98/)
make test-pc98       # that volume's tiles: the self-test, assembly against C and the host
make release         # build/release: the volume to play from, the program with its icon
                     # (the PC-98 look; RELEASE_LOOK=st for the ST's)
make test-release    # that volume: from the introduction into the game by the keyboard
make release-shot    # build/release/finder: that volume opened in the Finder, as pictures
make shot            # build/shot.png
make run             # play it in a MAME window
make function-map    # refresh docs/function_map.csv
make GR=c ...        # the same with no assembly but the start-up: every routine's C, in build/gr-c
```

`tools/run_game.py` is the way to try things: `--key "1:<down>" --shot
x.png` presses keys and takes a screenshot, `--dump NAME` reads a
variable, `--profile 20` says where the time goes.

`build/ultima6.po` is the volume as it would be installed: the program
`Ultima6` beside its `DATA` folder. `build/sys.po` is the System 6 volume
with the game as its startup program, which is how the tests boot it.

The original files are checked against `tests/fixtures/st_files.sha256`
before anything uses them: every test assumes exactly those bytes.

## Layout

| Path | Contents |
|---|---|
| `src/game/` | the game: the MS-DOS source, adapted (`docs/PORTING.md`) |
| `tools/music/`, `tests/music/` | the music: MIDI to module (`mid2mod.py`; its instruments cut from a SoundFont of the MT-32, `sf2.py` and `sampler.py`, or made, `waves.py`), a module looked at and played here (`modplay.py`), what the tunes take of the sound chip (`ntpinfo.py`), the player made loadable anywhere (`ntpreloc.py`), and the tests that play an NTP file on the IIGS (`ntp_test.py`) and listen to the game, the introduction and the ending (`game_music.py`) |
| `tools/speech/`, `tests/speech/` | the FM Towns edition's speech: its disc read (`iso.py`), its libraries and the conversation scripts (`u6conv.py`), every spoken line given its place in the ST's scripts and the voices packed (`u6speech.py`), the HFS volume they go on (`hfs.py`) with the sound effects (`SFX`), and the tests that hear them in the game (`game_speech.py`, `game_sfx.py`; `docs/fmtowns-audit.md`) |
| `src/ending/`, `src/intro/`, `src/cine/` | the ending and the introduction, programs of their own (the ST's `END.PRG` and `U.PRG`), and what they stand on: shapes, pages, text (`cine.c` for the ending; `stage.c` and `text.c` for the introduction) |
| `src/engine/` | what the game stands on: tiles, graphics calls, sprites, the map view's cache, LZW, keyboard, far memory, the program's `main` |
| `src/platform/gsos/`, `src/platform/iigs/` | GS/OS files, Toolbox calls, the screen, the log, the background music (`bgmusic.c`: NinjaTracker's player loaded and the songs handed to it), the FM Towns voices (`bgspeech.c`) and sound effects (`bgsfx.c`) |
| `asm/` | start-up, Toolbox glue, the blitters (`gr_blit.s`), the game's hottest loops (`objlist.s`), and the calls into the music's player (`bgmusic.s`) |
| `include/` | platform headers |
| `tools/u6/` | host tools for the original data: `u6st.py` (readers), `tiles.py`, `pixmap.py` and `shapes.py` (converters), `endtext.py` (the ending's words out of `END.PRG`), `scene.py`, `game_files.py`, `import_pc.py`, `function_map.py` |
| `tools/fcc/` | the build: fcc to a GS/OS load file |
| `tools/make_icon.py`, `tools/gsos_rfork.py`, `tools/finder_shot.py` | the program's Finder icon (an ankh, drawn there), the resource fork that carries it, and a look at it in the Finder |
| `tools/mame/`, `tools/run_game.py` | headless runs and interactive debugging |
| `tools/oracle/` | the original game as the reference: run `GAME.PRG` in Hatari, play it the same keys and clicks, compare variables, screens and saved files |
| `tools/oracle/random_script.py`, `play_chain.py` | random scripts for that comparison (keys, spells, clicks, things in the pack, conversations, shops, walks), and chains of them, each playing on from the last one's saved game |
| `tools/check_game_source.py` | looks through `src/game` for old C that fcc compiles into something else (`docs/TOOLCHAIN.md`) |
| `tests/` | the GS/OS probe, host tests, the play scripts, fixtures (hashes and checksums only) |
| `docs/PORTING.md` | how the source was brought over and how it is checked against the ST |
| `docs/TOOLCHAIN.md` | fcc's rules and gaps, the assembly calling convention, the harness |
| `docs/TILE_FORMAT.md` | the ST tile files and `TILES.GS` |
| `docs/function_map.csv` | every `GAME.PRG` function, its MS-DOS counterpart, and where the port has it |

## Working on it

Read `docs/PORTING.md` first. The references are `../ultimavi-decomp` (the
ST programs, named and rebuilt byte for byte, with Ghidra's C for reading)
and inside it `reference/u6-decompiled/SRC`, the MS-DOS source that
`src/game` came from. Where the two games differ, the ST is right;
hand-written ST assembly (the graphics driver, about a tenth of the
program) has no C: read `asm/GAME.s`.

The Monkey Island port (`../somi-iigs-port/iigs`) is where the compiler,
build and harness come from; its `docs/` record what fcc gets wrong and
how that was found.
