# How the game got here, and how to keep it honest

The game in `src/game` is the MS-DOS game's C source, compiled for the
65816 by fcc, made to behave as the Atari ST game does, and checked against
the ST game running in an emulator. This says how each of those works.

## The source

`../ultimavi-decomp/reference/u6-decompiled/SRC` is Ergonomy Joe's
reconstruction of the MS-DOS `GAME.EXE`: C that Turbo C 2.0 compiles back
to nearly the original program. The ST's `GAME.PRG` was built from the same
source (the decompilation pairs 522 of its 653 functions with it), so this
is the nearest thing to the game's source there is.

`tools/u6/import_pc.py` copied each file into `src/game` once, changing
only line endings. Every edit since carries a comment with `IIGS:` and a
reason, so

    diff <(tr -d '\r' < SRC/seg_1184.c) src/game/seg_1184.c

shows how far a file has moved. Most have barely moved: 12 of the 18
modules differ in under 5 lines, and `seg_1100.c` (the view builder) and
four others not at all.

| File | What it is | State |
|---|---|---|
| `seg_101C.c`, `seg_1100.c`, `seg_1184.c` | map, visibility and view, objects | the MS-DOS source, a few lines changed |
| `seg_0A33.c`, `seg_0C9C.c` | game loop and time; console, status display, input, load/save | changed where the ST differs or files are read |
| `seg_155D.c` .. `seg_3200.c`, `seg_3522.c`, `seg_356A.c` | status pages, talk, spells, NPCs, combat, use, eggs, effects, camping, tables | the MS-DOS source nearly as it is |
| `seg_0903.c` | start-up | rewritten: `GameMain` follows the ST's `main` |
| `music.c`, `disk.c` | in place of `seg_2F1A.c`, `seg_32C3.c` | the songs chosen as the ST chooses them and played by `bgmusic.c` ("Music", below); the FM Towns edition's sound effects where it plays them, by `bgsfx.c`, when their volume is there (`docs/fmtowns-audit.md`); no floppy prompts |
| `bss.c` | in place of `BSS.ASM` | the globals, as C |
| `osi.c`, `gamefile.c` | IIGS only | files and random numbers; the ST's file records |
| `u6.h` | the game's header | adapted (see its first comment) |

Function names are the MS-DOS source's (`C_1100_0306`). The ST
decompilation gives many of them readable names (`BuildMapView`);
`docs/function_map.csv` joins the two.

## What had to change, and why

**The compiler.** fcc takes old C well (implicit `int`, K&R parameters,
struct arguments), with gaps that `docs/TOOLCHAIN.md` lists. The ones that
shaped the port:

- *Structs are padded.* The game's 3-byte position is 4 bytes in memory, a
  schedule entry 6 (5 in the file), an object record 10 (8). Nothing can be
  read from or written to a file as a struct.
- *One struct assignment is compiled wrongly*, silently. Positions are
  copied with `CoordCpy` where a table or a record is involved.
- *All globals share one 64 KB bank.* The MS-DOS game had the same limit
  and kept its big tables behind far pointers; the five object tables
  (33 KB) join them here (`bss.c`).
- *A struct argument needs the function's prototype.* `AddObj`, which
  makes an object at a place, takes the place as a struct, and the MS-DOS
  source declares it nowhere. fcc then passes the struct's address, and
  the object is made of stack contents, somewhere. It also ends without
  a `return`, its callers taking the new object's number from the
  register the last call left it in; fcc returns 0 there. So until this
  was found, a red moon gate was object 0 and nowhere near, and so was
  everything else the game makes out of nothing in another source file:
  a campfire, a spell's field, a balloon. None of the first 58 scripts
  made one (the two that "rest" are refused, in a fight and in town).
  `u6.h` now declares it and `seg_1184.c` returns the number, and
  `tools/check_game_source.py` (in `make test-host`) looks for both
  faults in the whole source: there is no other.
- *Strings compared without regard to case were compared wrongly*, by
  two faults at once. The conversation interpreter keeps a string's
  address on its stack of longs by way of `(int)`, which here drops the
  bank; and the engine's `stricmp` called `tolower(*a++)`, a macro in
  FGX's library that reads its argument more than once. So a mantra was
  never right, a wish at a fountain never granted, and a man who asks
  "is that thy name?" answered by what lay in bank 0. Found by talking to
  everybody: `tools/check_game_source.py` now looks for both forms.
- *A pointer is 4 bytes and does not fit an `int`.* Functions that return
  one are declared so (`GetTileString`, `GetObjectString`); the MS-DOS
  source lets them default to `int`.

**The ST's files.** The ST kept the MS-DOS file layouts but stores every
16-bit number high byte first; the 65816 is little-endian like the PC. So
words are swapped as they are read and written, and records unpacked
(`gamefile.c`). Byte-packed positions and the LZW length are the same on
all three machines. Not yet audited: the 4-byte offsets at the heads of
`PORTRAIT.*`, `CONVERSE.*` and `BOOK.DAT` (`seg_2FC1.c`), which nothing
has exercised.

**Where the ST differs from MS-DOS.** The ST is the reference. Found so
far, each marked in the source:

| Where | MS-DOS | ST, and here |
|---|---|---|
| Text colours `D_2A54`, `D_2A56` | `0x31`, `0x48` (VGA) | 15, 6 |
| `GetTileString` | reads `LOOK.LZD` into the scratch buffer on every call | reads it once and keeps it |
| `DrawMapArea`, the copy to the screen | draws the mouse pointer into the back page first | hides the pointer, copies, shows it (here: keeps it out of the cells that change) |
| `PaletteAnimation` | rotates VGA palette entries | steps the tile overlays' frame (`GR_27`) |
| Random numbers | (its own) | seed x 65539, high word, as `GAME.PRG` text+0x308 |
| Pixmaps (`GR_18`) | 256 colours | drawn through the ST's 256-to-16 table |
| `OSI_delay` | waits | does nothing |
| Calls with two random arguments (`seg_2E2D.c`, `seg_0A33.c`) | last argument drawn first | first argument first (the compilers differ; see below) |
| `GR_4E` | a driver call | nothing (a lone `rts`) |
| Using an instrument (`C_27A1_335A`) | the digit keys play notes until another key | a tune starts (song 13); no keys are read |
| Shores (`GR_3F`) | (driver) | water shows through tiles 16-47, following its animation |

More will turn up. Two ways to look for them besides playing: the
decompilation notes, for each function it pairs with the MS-DOS source,
how many of the routines it calls match (`callees 13/14` in
`decomp/GAME.c`); the 43 where they do not all match have been read, and
instruments were the one real difference among them. And
`tools/oracle/compare_data.py` (`make test-data`) compares the tables
the ST program starts with against the build's, for the 178 variables the
decompilation has named and typed on both sides: all equal (the text
colours above were the only ones that were not).

**Order matters, down to the random numbers.** The game draws a random
number for nearly everything, from one generator, so two machines only
stay in step if they make the same draws in the same order. Three things
broke that, each found by playing the same keys on both
(`tools/oracle/play_test.py`, below):

- *Music.* Choosing a song draws a number: `MUS_09A8` picks among four
  at random. `music.c` kept the choosing when the port was still silent,
  and a test's run, which plays no music, still does it.
- *Argument order.* fcc works out a call's arguments last to first, as
  Turbo C did; the ST's compiler first to last. Where two arguments each
  draw a number (`AddInvObj(D_28A3[OSI_rand(0, 2)], ..., OSI_rand(1, 10),
  ...)`) a monster carried something else. The source has three such
  calls; each now draws in statements of its own. (Operands are worked out
  left to right by both.)
- *Keys.* Both originals, asked for a command, read every key already
  typed and act on the last. `src/engine/kbd.c` does the same.

Two more were the port's own doing, and both showed only in a long wander
through a dungeon where creatures fight each other:

- *`OSI_rand` is an `int`.* The game's source has no declaration of it
  and compares what it returns with numbers that can be negative
  (`GetInt(a) / 2 + 15 - GetInt(b) > OSI_rand(1, 30)`, the test of wits
  behind every sleep and charm). The port's header had declared it
  `unsigned`; every such comparison went unsigned, and a dull creature
  never lost one.
- *An index below 0.* The game asks for a creature's class flags
  (`IsMonster_0080(GetMonsterClass(...))`) without looking whether it is
  in a class; for most people, and for a body, the class is -1 and the
  flags are the two bytes before the table. On the ST those are the end
  of the table before it. fcc indexes a global array with `abs,X`, and
  X = $FFFE takes that into the next bank: a byte of code, different in
  every build. `MONSTER_flags` (`seg_3522.h`) now answers what the ST
  reads. Nothing else in the scripts indexes below 0:
  `tools/run_game.py --guard` has MAME watch the bank after the data
  segment for it, and the play tests run with that on.

**Where the port is deliberately not the ST.** Each is a fault of the ST
program's that the IIGS has no reason to copy:

- A missile's picture (`GR_33`, `src/engine/sprite.c`). The ST's routine
  unpacks the tile's mask from its first stored line, but its colours from
  line 0, so any missile whose tile does not start at the top (most do
  not) is drawn in its right shape, in black. Here it has its colours.
  The shapes and the turning are the ST's, checked pixel for pixel.
- A missile that never moves (`Missiles`, `seg_2FC1.c`). Web sends nine
  to the cells around its target; one whose cell is the caster's own
  has no way to go, its screen position is never set, and it is drawn
  where the stack happened to say. The ST's sprite routines do not
  check: in Hatari the original dies there with an address error, cast
  on or next to the caster. `src/engine/sprite.c` draws nothing off the
  screen, so here the spell works. (A test that casts it there cannot
  be compared: `play_test.py` says the ST run failed.)
- A half-width tile at an odd 8-pixel position (`docs/TILE_FORMAT.md`).

And one fault of the game's that the port keeps, because the ST has it
too: a telescope used from the pack takes the map to "where the
telescope is", which for a carried thing is the corner of the world, and
if the question "Direction-" is then not answered with one, the map is
left there. Neither game recovers (`C_27A1_5A97`). A telescope on its
stand, which is where the game puts them, works.
- The third byte of a contained object's position, in an object file and
  in memory after it, is whatever the stack held, on the ST and MS-DOS
  (the ST has had 0, 2 and 7 there, by what it did before); 0 here.
  Nothing reads it, and the comparisons of files and of variables leave
  it out.

**The mouse.** The game's own mouse code is the MS-DOS source's, and the
ST's is the same; under it, `src/engine/mouse.c` has the calls it makes
(`MOUSE_SERVE`, `MOUSE_SHOW`, `MOUSE_HIDE`, `MOUSE_POINTER`). On the ST
an interrupt moves the pointer every frame. Here the pointer is the
system's cursor, as in the Monkey Island port: the ten pointers, which
are pictures inside `GAME.PRG` (`tools/u6/pointer.py`), are made into
QuickDraw II cursor records, `MOUSE_POINTER` is SetCursor, and the Event
Manager moves the cursor at interrupt time whatever the game is doing.
Three things follow from a pointer that moves by itself:

- The game draws straight into the screen's memory, and so does
  QuickDraw when it moves the cursor, so the two must be kept apart.
  The MS-DOS source asks whether the pointer is in the rectangle it is
  about to draw (`CON_mouseOffAt`, `MOUSE_IN_AREA`) and hides it if so,
  which is no good when it may move in a moment later; the ST hides it
  every time. Here `CON_mouseOffAt` is QuickDraw's ShieldCursor (TN
  #34, `mouse_keep_out`): the cursor is taken off the screen only if it
  is in the rectangle or comes into it, and `CON_mouseOn` is
  UnshieldCursor. `HideMouse` is HideCursor. They nest by a count, as
  on the ST (a shield inside a shield that does not cover it hides).
- The map is copied to the screen many times a second, and the game
  takes the pointer off the whole map window for each (a tenth of the
  time, measured, wherever on the map it was). The copy is done a run
  of changed cells at a time (`view_show`), and the pointer is kept out
  of each run only: it is gone only when what is under it changes
  (`tools/run_game.py --sample` counts the frames it is there).
- Clicks come from the Event Manager's queue (GetNextEvent), not from
  the button's state when the game looks: `mouse_input`, which the
  game's input loop calls, shows the game the last press made since it
  last asked, where it was made. So a click during the creatures' turns
  counts, as a key typed then does (and like the keys, only the last);
  one made more than three seconds before the game asks is forgotten.
  A press with Open-Apple or Option held is the ST's right button.

`MOUSE_SERVE`, which the game calls all the time it waits or draws
(and, added here, once for every creature's turn), still reads the
position once a frame for the game's `Mouse` record and has the game
choose the pointer for the place (`C_0C9C_01FB`, as the ST's interrupt
does). Near the top and left edges the ST holds the pointer's picture
on the screen; QuickDraw cuts it off.
What the game makes of the mouse is compared with the ST like the keys
("In play", below). `make test-game` also clicks on the map through
MAME's own mouse, which is the only test of the path from the Event
Manager; `tools/run_game.py --mouse` is how to try more of that.

**A failed write.** `src/game/osi.c` reports a short write to the game's
own handler, as MS-DOS did, and the game takes it for a full disk: it
asks whether to save and go on or to restore, and does either with the
files it has (it keeps a second copy of every area's objects until a
save is whole, a floppy's precaution). `tests/game/failed_write.py`
makes the third write of a save fail (`tools/run_game.py --fail-write`:
a fault the test file switches on in `src/platform/iigs/pfile.c`),
answers "save", and checks that the game goes on and that all 70 files
of the saved game are whole. Nothing here can fill MAME's volume for
real, and the ST has no counterpart to compare with.

**The keyboard.** The game's key codes are the PC's on both originals
(ASCII, or $100 and a scan code), and `src/engine/kbd.c` makes them from
Event Manager key events. This keyboard has no function keys and no
Alt: Open-Apple with a digit is F1 to F10 (a party member's pack, the
party), Open-Apple with a letter is Alt with it. Three Alt letters
neither original uses are the port's: N, S and V switch the music, the
sound effects and the voices (M and B, the obvious ones, are already the
mouse's move and combat). The quit prompt is the
one text that is neither original's: the ST asks "Exit Game (Y)es,(N)o
or (R)eboot?" and resets the machine on R; here it is "Exit Game (Y)es
or (N)o?", and Y goes back to the system that started the game.

**What is not the game's.** `src/engine` and `src/platform` are the IIGS
underneath: the screen and tile blitter, the graphics calls (`gr.h` maps
the source's `GR_xx(...)` driver calls to functions), sprites, the map
view's cache, LZW, the keyboard and mouse, far memory, GS/OS files.

## Checking against the ST

`tools/oracle/st_frame.py` runs the original `GAME.PRG` in Hatari, forces
its random seed, stops it at a named point and saves all of its memory.
`tools/run_game.py --seed --stage --state` does the same to the IIGS
program in MAME. `tools/oracle/compare_state.py` compares 64 of the game's
variables between the two (`tools/oracle/state_vars.py`): every object's
status, position, type, amount and list link; the NPCs' statistics; the
loaded map area and its visibility and light; the view the game built; the
tile tables; and the random seed itself, which only agrees if both made
the same number of random choices.

| Stage | Point | Result |
|---|---|---|
| 1 | saved game loaded, objects and map streamed in, eggs hatched | all 64 equal |
| 2 | NPCs initialised, time advanced: ready for the first command | all 64 equal |
| 0 | waiting at the first prompt | equal but for what idle animation changes |

At stage 0 the whole screen is also the ST's, pixel for pixel, except the
animation phase of six map cells.

This is how the miscompiled struct assignment was found: the first
comparison showed 4 KB of globals overwritten with object positions,
starting at `&ObjPos + 2 * 0x101`.

### In play

`tools/oracle/play_test.py NAME KEYS` plays a key script on both. The keys
go into the ST's own keyboard buffer (and one branch of its key routine is
patched so that it takes them one at a time), and into a queue on the
IIGS (`DATA/U6TEST`, read by `src/engine/main.c`). Both start from the
same random seed; `--at X,Y,Z` starts both from a copy of the saved game
with the party moved there and at peace (`tools/oracle/savegame.py`,
which can also give the Avatar a spellbook, any object, a level, a name
or something learned in a conversation, set the party's hit points, or
put a party member under a spell), since the original save opens in the
middle of a fight in the throne room. The party's belongings go along:
the game files them with the objects of the area the party was saved in
and finds them only when that area is loaded, so the tool moves them to
the destination's object file. (Until it did, every test far from
Britain was played empty-handed.) When both are idle again it compares:

- the variables, as above, and the random seed as it stood when the
  script's last key had been obeyed (from then on the idle animation
  draws numbers, a frame of it for every time the game asks for a key
  and there is none);
- the screens, pixel for pixel, leaving out only what animates by itself:
  map cells with animated tiles or with people stepping on the spot, the
  prompt's cursor, and the random dots that fall over the map while
  magic is negated (`compare_screen.py`);
- the outlines of the sprite pictures left from the missiles that flew;
- every file in the game's `SAVEGAME` folder, byte for byte: the objects
  of areas the party left, and games saved by the script.

`tests/play/scripts.txt` is the matrix `make test-play` runs, 94 scripts:
walking, passing, look, attack, get, drop, move, use (a door, a bed, a
chest, a ladder down a level, a ship, a raft, a horse, a moonstone, a
harpsichord), reading (a sign, a book, a tombstone), talk, a whole conversation, rest
and camping, breaking off the fight and fighting it to the end, solo
mode, the status pages, a dungeon level with monsters hatching, the
coast, a walk that swaps map areas, an hour's wait in town, people
cursed, protected and invisible, ten spells (the Avatar given a
spellbook and reagents for it), saving, and saving then restoring, at
peace and mid-fight, two wanders of 58 steps, through town and through
a dungeon, four scripts of random keys (commands, and some thirty
spells cast at whatever is there), eight of mouse clicks (on the
map, the icons, the names and the pack, and three of random clicks
anywhere), and twelve that start with something the saved game's
Avatar lacks: a ship's deed (boarding, sailing, landing), the knowledge
of the Orb of the Moons (a red gate, and through it), a torch, potions,
a powder keg, the makings of a balloon (made, boarded, flown, the wind
turned with the fan), a camp in the wilderness, level 8 (random spells
of all eight circles, at peace, in a fight and on three dungeon
levels), nine random things in the pack with random keys and clicks to
use them, the Avatar's name told to a man who asks it, a mantra, a
wish at a fountain, a shrine freed and its moonstone taken, the
party killed and raised, six conversations made of the other
person's own keywords in a random order, two nights camped through and
a walk in the dark, nine o'clock in Britain with everybody's schedule
turning over, the moongate that opens at midnight by a shrine and
where it leads, the keys that are not commands, two things on the map
poked at, two long walks with saves and restores on the way, and a
cheese bought for five gold pieces, and the end of the quest: the
Vortex Cube used before the Codex with both lenses in place. All agree.

Most of what was wrong was found by scripts nobody wrote.
`tools/oracle/random_script.py` makes them: random moves and commands,
random spells, random clicks, random things in the pack and random uses
of them, a talk with any of 47 people out of that person's own
keywords, and something on the map that can be used (a door, a lever,
a cow, a loom: 61 kinds in 537 places with room to stand) looked at,
used, pushed and pulled; long walks with the game saved and restored
at random on the way; a walk from anywhere in the world with room to
stand; and a talk with a merchant about buying, gold in the pack. More than 300 of them have been played on both machines
beyond the ones kept in the file; the ones that parted the two are in
it. To cover new ground, think of a new kind of random script before
writing scripts by hand.

A script is at most 96 keys, the ST's key buffer. `tools/oracle/
play_chain.py` gets further: each link is a random script that ends by
saving the game, and the next starts both machines from that saved game
(`play_test.py --from`), which the comparison has just shown to be the
same bytes on both. The clock runs on, schedules turn over, what was
dropped stays dropped: a difference that needs a thousand keys to show
can show.

A script can have a mouse as well: `play_test.py NAME "KEYS | 3:120,60,1
4:120,60,0"` (`tools/oracle/keys.py`). The game asks after the mouse for
its commands in one place, at the top of its input loop (`CON_waitInput`,
`seg_0C9C.c`), once each time round, and what the mouse does is given
by the number of times it has asked: here the left button goes down at
(120, 60) the third time and up the fourth. On the ST a breakpoint at
that call (text+0x4f1a) writes the position and the buttons where the
keyboard processor's packets would have put them; on the IIGS the call
is `mouse_input` (`src/engine/mouse.c`), which takes them from the test
file in place of the Event Manager. Counting the game's own looks, not
time, is what makes the two machines see the same click at the same
moment, whatever their speeds. The rest of the comparison is the same.

When two runs part, the quickest way to the cause is the first random
number one drew and the other did not. `st_frame.py capture --trace-rand
FILE` has Hatari print the stack at every call of the ST's `OSI_rand`;
the IIGS program at stage 3 keeps the arguments of every draw
(`run_game.py --far-dump osi_rand_log:32768:FILE`); and
`tools/oracle/rand_trace.py` shows where the two lists first differ and
which ST code made the call. Bisecting the key script first
(`play_test.py` on shorter and shorter prefixes) keeps the lists short.

When `play_test.py` says the ST run failed, the original never came to
rest: it has crashed (Web, above) or goes round for ever (the telescope).
`st_frame.py capture --at-vbl N`, with the same keys, takes its snapshot
at that vertical blank wherever the game is, and `st_screen.png` shows
the panic or the last thing said; run the IIGS side alone
(`tools/run_game.py --stage 3 --keys ...`) to see whether it does the
same.

The IIGS program stops for good once it has been idle a few rounds
(`--stage 3`), so that its memory is read between redraws and not half
way through one. As it stops it says whether any block of far memory
was taken a second time during play (`src/engine/farmem.c`: there is no
`far_free`, so that would be a leak), and `play_test.py` fails the
script if it did. None has: the game takes its memory at start-up, and
its look text when first asked what something is.

`make test-st` runs all of it, four scripts at a time (`JOBS=`: each is
a Hatari run and then a MAME run, and they share nothing). When
something new is brought up, add a script that reaches it rather than
trusting the screen.

## The ending

`END.PRG` is the third of the ST's programs: its loader runs it when
the game ends, with the time the quest took. Here it is `U6End`
(`src/ending/ending.c`, `END.PRG`'s `main` and `ShowMessage` read from
the decompilation), and the game quits into it (`C_0903_0A1E`; GS/OS
starts the program named in QuitGS's block), leaving the time in
`DATA/ENDTIME`. There is no MS-DOS source for it; there is not much of
it either. It stands on `src/cine`, which is what `END.PRG` and `U.PRG`
share on the ST: a library of masked shapes (`END.NEW`: LZW, then
planes; `tools/u6/shapes.py` turns it into `END.GS`, rows as the screen
has them), a hidden page that is composed and copied or dissolved onto
the screen, and text set justified in a proportional font (`U6.SET`).
The words, the palette and the number words are taken out of `END.PRG`
when building (`tools/u6/endtext.py`).

It is checked as the game is, against the original, and here the whole
of it can be: nothing in the ending depends on time or on chance (it
fills a table of stars at random and never looks at it again), only on
when a key is pressed. Both programs ask "was anything pressed?" in one
routine (`PollInput`; `cine_poll`), once for every frame they draw and
round and round while they wait, so a test says "yes" at the n-th
asking on both and takes a picture of the screen at that moment
(`tools/oracle/st_ending.py`, a breakpoint in Hatari; `cine_script`).
`make test-ending` does it three ways: a key every 150 askings, which
lets each scene settle; keys at awkward moments, in the middle of what
moves; and the IIGS started not in the ending but in the game at the
end of the quest, so that the hand-over and the time are in it. All the
pictures, 61 of them, are the ST's pixel for pixel, with its colours.

Two things are not END.PRG's: a time longer than 29 of anything is
written in figures (the ST has words up to twenty-nine and prints what
lies behind its table), and the dissolves take their pixels in another
order (the same picture when done, which is all a test can see).

`tools/oracle/ending_test.py --timing [--slow] [--paced]` and
`st_ending.py --timing` say how long each step of a script takes on
either machine ("Speed", below).

## The introduction

`U.PRG` is the first of the ST's programs: the opening scenes, the main
menu, character creation, the introduction, the acknowledgements. Here it
is `Intro` (`src/intro/intro.c`), all of it but "Transfer a Character"
(from an Ultima V disk), whose menu line does nothing. It quits into the
game as the game quits into its ending; on the release volume it is the
program one starts (`Ultima6`, with the game as `U6Game` beside it), as
the ST's loader starts `U.PRG`. Its functions are `U.PRG`'s, under the
names the decompilation gives them, and a faithful copy matters more
here than in the ending: the program keeps a dozen rectangle records
that it points now at one page, now at the other, and what is on the
screen depends on which page each was last pointed at.

`src/cine/stage.c` is what it stands on, a call for each of the ST
program's own:

- *Two pages.* The ST shows either of two pages of memory and draws on
  the other, or sometimes on the one showing. The IIGS shows one place,
  so both pages are memory and the screen is kept a copy of the one
  "showing": what of it differs on a flip ("Speed", below), the
  rectangle just drawn when the program draws on the showing page.
- *Shapes.* `GR_drawShape` cuts a shape off exactly at the page's left
  and right and top, and below the bottom of the surface it is given
  (its other sides do not count); read from the 68000 code, which works
  in words of 16 pixels and still comes out exact. The libraries are
  converted when building (`tools/u6/shapes.py shp`) to the screen's
  layout, pixels and mask apart; a shape drawn at an odd x gets a copy
  of itself half a byte over the first time, and keeps it. A library's
  fifth plane, which some shapes have, is stepped over, as the ST does.
- *Text* (`text.c`): `TXT_putch`, the line breaking and the four ways a
  line sits, as in the ending but on any rectangle of a page; the line
  being typed, with its blinking "_", counts looks at the keyboard and
  not time, so it can be tested.
- *Keys* go through the ST's own ring of 100; the mouse pointer is the
  system's cursor, as in the game.

It takes about a megabyte beside itself (the pages, a scene's shapes,
the overlay), and its scenes have been run on a machine of 2 MB
(`intro_test.py --ram 2M`).

It is checked as the ending is. Every wait and every frame of the ST
program asks `KBD_hasKey`, so a script says "at the n-th asking since
the last step, take a picture and put this key in the buffer" (or move
the mouse), and both programs are given it, with the same seed for
their random numbers (`tools/oracle/st_intro.py`, breakpoints in
Hatari; `sg_script`; `tools/oracle/intro_test.py "1:esc 30:c 25:B ..."`).
The ST's pointer is kept off its pictures. After its last step a script
lets the program run on to its end, so that what it wrote can be
compared: `make test-intro` has seven scripts, 162 pictures, all equal,
and the `OBJLIST` with a new character in it, the same 7,539 bytes. (The
gypsy's flask shimmers by a shift register of the program's own, 123456789
to begin with; the port's must be stepped exactly as often, and is.)

The ST's colours are a frame behind its program after a fade: the last
step of `PAL_fadeInTo` is worked out in the vertical blank and reaches
the screen in the next one, while the program is already going round
its key loop. A picture taken in that frame has the step before, every
channel one lower. (And red comes out one higher wherever green is odd:
`PAL_fromSTeNibbles` shifts green's low bit into red's. A plain ST,
with three bits a channel, cannot show it; the port has the table's
colours.) So the script for the introduction's dark screens, which come
up by fades, takes its pictures 450 askings after each: on the ST a
frame and more.

Three things in the scenes had to be found. The ST's rectangle copy
(`GR_blitRect`) works in words of 16 pixels and, when the source starts
further into its word than the destination and so spans a word more,
writes a whole word more: 16 pixels past the rectangle's right edge. The
television's snow does it when it is half off the screen's left edge,
one frame of the scroll in the first scene, and `sg_copy_rect` does it
too. The clock on that scene's wall shows the time of day (here from
ReadTimeHex); a test has no clock on either machine. And the picture of
the room round the window (`INTRO_2A.NEW`) is not a screen like the
other two whole-screen files but four bitplanes one after another, laid
over the storm wherever its pixel is not 0 (`shapes.py overlay`,
`sg_overlay`).

Two things are the IIGS's own. The ST's disks come with a saved game
that already has an Avatar, and `U.PRG` will not make another: after
all seven questions it says "A game is already in progress. Please run
the install program to create a new game." Here Create a Character asks
first, "Begin a new one in its place?", and on yes puts the game's first
saved game (`DATA/NEWGAME`: the ST disk's own, with its Avatar taken
out when the volume is built) in place of the one in progress before
the new Avatar is stored. And the ST's menu looks for arrow keys in a
form its keyboard never sends; here they move the choice, as was meant
(nothing shows which line is chosen, there or here). Both are tried on
the IIGS alone, the first by its result (the same saved game the ST
left from a fresh one), and `tests/game/intro_chain.py` goes from the
introduction into the game by the real keyboard.

One thing found on the way is not the introduction's: **a file that
begins with 512 zero bytes must not be put on the volume with cadius.**
Cadius leaves all-zero blocks out of a file (a sparse file), the first
one too, which ProDOS itself never does; GS/OS then reads every left-out
block of that file as the volume's block 0 (the boot block), whatever
the size of the read. With the first block there, the other left-out
blocks read as zeros, as they should. The first opening picture is
black at the top and came out as noise. Such files are given a header
(`shapes.py pic`), and `tools/cadius_strict.sh` and `tools/run_game.py`
refuse to add one. None of the game's files is one.

## Speed

fcc's code is slow (`docs/TOOLCHAIN.md`), and the game's logic is all of
it. `tools/run_game.py --profile N` samples the program counter once a
frame and names the functions; what the samples point at goes into
assembly, the C staying beside it as the definition (`#ifdef OBJ_C` in
the game's source; `make GR=c` builds with all the C), and `make test-st`
is run with the assembly, so each routine is held to what the ST does.

In assembly so far: in `asm/gr_blit.s` the tile blitter, the page and
row copies, the sprite loops and the per-cell mouse call; in `asm/objlist.s` the walks along the object list (`NextArea`,
`NextLoc`, `C_1184_02FA`, `C_1184_2ECC`, the search of `C_1184_19AA`),
the sight flood fill (`C_1100_0131`) and the first passes of the view
builder, three parts of `ShowObjects`, the scan for the next actor to
move, `GetMonsterClass`, `COMBAT_getCathesus`, the walk through the
tile-name table, and the map view's cell signatures.

The map view is the one place where the port does not do what the ST
does, only shows the same: the game draws all 121 cells, the frame and
the whole window after everything that happens, and here a cell that
already shows what is about to be drawn is skipped, and only cells that
were drawn are copied to the screen (`src/engine/viewcache.h`). Whatever
else draws on the back page or in the window makes the cache forget. The
play tests run with its check on: at every redraw each cell is drawn
afresh on a spare page and compared with both pages.

| In MAME | First build, 2.8 MHz | Now, 2.8 MHz | Now, 16 MHz (ZipGS) |
|---|---:|---:|---:|
| A step, party of four following | 2.1 s | 1.15 s | 0.23 s |
| Four turns of the opening fight | 135 s | 61 s | 10.6 s |

(`tools/run_game.py --stage 4 --keys ...` with and without the keys; the
difference in frames.) What is left is spread thin: the combat AI
(`COMBAT_canSee`, `COMBAT_pickOpponent`) is a tenth of a fight, then
`DrawMapArea`'s loop, `ShowObject`, text and the animation tick at 3 or
4 percent each.

### The pictures of the introduction and the ending

The ST draws every picture of a scene whole, back to front, on the page
that does not show, and shows it: two to ten pictures a second, and that
is the pace its scenes have. The first build of the introduction was
twelve times slower than that at 2.8 MHz. Both machines can be timed by
the script that tests them: `tools/oracle/st_intro.py --timing` and
`intro_test.py --timing [--slow] [--profile N [--window FROM,TO]]` print
the frames each step took (a step of a scene's script is so many
pictures), `st_ending.py` and `ending_test.py` the same; `make
INTRO_DEFS=-DSTAGE_STATS` logs, for each step, what was drawn, drawn
again, compared and given to the screen.

| Frames of 60 a second | The ST | IIGS, 2.8 MHz | IIGS, 16 MHz |
|---|---:|---:|---:|
| The three opening scenes (45 steps) | 9,460 | 10,029 (first build: 112,161) | 8,868 |
| The introduction itself (52 steps) | 10,448 | 11,028 | 10,526 |
| The gypsy, a whole character (30 steps) | 7,404 | 7,534 (was 13,834) | 7,010 |
| The ending (17 steps) | 9,786 | 11,421 (was 23,158) | 10,056 |

(At 16 MHz with the pace kept, below; without it the scenes take 2,600
and the ending 2,600.)

What it took, in the order the profile asked for it:

- *Shapes* (`asm/cine_blit.s`). A shape at an odd x was put together a
  byte at a time in C for every row; now it is shifted once and kept. A
  shape with no mask, and the stretches of a masked one that are wholly
  its own, are block moves (MVN, through six bytes in the data segment
  that are the instruction, since the banks are its operands; reached by
  RTL): the converter writes each big shape's rows as runs, "copy these
  bytes, take these through the mask, leave these". A masked word whose
  mask is 0 is stepped over, which most of a cloud's are. The ending's
  shapes have runs too.
- *What has not changed is not drawn* (`src/cine/stage.c`, "what is
  drawn"). Most of a picture is what the same page had two pictures
  ago. What the program draws on the hidden page is noted, not drawn: a
  list of shapes, fills, copies and the overlay. When the page is to be
  shown the list is set beside the one the page was last drawn from, and
  only the rectangles of what is in one and not the other are drawn
  again, everything that touches them, in order. An op writes pixels
  that depend on nothing but itself, so a page drawn from the same list
  twice is the same page; whatever is not like that (text set on a page,
  a copy within it) is drawn at once and the page's list is forgotten.
  A copy from other memory carries a number that goes up when that
  memory is drawn on. The storm's ops under the room round the window
  are cut down to the window before any of this.
- *What is the same is not copied to the screen.* The copy is the
  dearest thing here: seven frames for a page at 2.8 MHz, where the ST
  changes a register. `unequal` is where the two pages may differ, and
  that much goes to the screen on a flip. So that it does not only grow,
  what of it was not just drawn is looked at when a page is shown, the
  two pages side by side (`cine_differ`), and what is the same leaves
  it. A scene that stands still costs a frame.
- *Small loops in assembly*: clearing far memory (it was half a second
  a bank, in C), the text's glyphs, the random numbers (a 32-bit
  multiply by a constant as four table entries added up: the television's
  snow asks for 300 a picture), the snow, the liquid in the gypsy's
  flask (two steps of a shift register a byte; it was two seconds a
  picture with the flask full), a copy that lands half a byte from
  where it came (a message's box at an odd x: it was a pixel at a time),
  the ending's dissolve (a 32-bit division a pixel).

With that the IIGS is the quicker of the two wherever little moves, and
an accelerated one everywhere, three times and more. So the pace is
kept (`sg_pace`, `cine_pace`): a picture is shown no sooner after the
last than the ST would have taken to draw it, by a reckoning from what
was drawn. It was fitted to the ST's own times, 56 loops of the three
scripts: 2.7 sixtieths of a second a picture, 0.054 a shape, and for
each 1,024 pixels of a shape 0.30 if it does not start at a multiple of
16 pixels (the ST shifts it then) and 0.05 if it does; less for copies
and fills, 3.6 for the overlay. It is within a tenth of the ST as a
rule and a third at worst. A test runs without it, and `--paced` with
it: the 16 MHz column above.

What is left at 2.8 MHz is the pictures in which everything moves: the
storm seen from the open door (33 to 43 frames a picture against the
ST's 19 to 27), the scroll across the room, the view rising in the
third scene. There the whole page is drawn and the whole page copied.
Not tried: writing the screen through the stack (PEI), which wants the
pages in bank 0 or 1; and fill mode, which saves writing the inside of
a run of one colour, of which this dithered art has few, at the price
of colour 0 on every line that uses it.

## Music

The game, the introduction and the ending play their music, if the
volume has it. The game's sound effects are the FM Towns edition's, on
the speech's volume (`docs/fmtowns-audit.md`, "The sound effects").

The tunes come from MIDI files of the game's twelve tunes (`u6midi`, not in
the repository: somebody's arrangement for General MIDI of what the game
sends a Roland MT-32) and end as NTP files, which NinjaForce's
NinjaTracker+ player (`ninjatrackerp.s`, in the Double Dragon port beside
this one) plays on the sound chip from an interrupt. `make music`:

    u6midi/U6-THEME.MID --tools/music/mid2mod.py--> build/music/U6-THEME.mod
                        --ntpconverter.php-------> build/music/U6-THEME.ntp
                                                   build/music/U6-THEME.txt

The module in between is there because NinjaForce's own converter starts
from one, and because a module can be listened to and changed in any
tracker. The `.txt` is the converter's account of what it made: every
instrument's place in the sound chip's memory, a map of that memory, and
which oscillator plays which track. `build/music/SUMMARY.txt`
(`tools/music/ntpinfo.py`) is all twelve of them in one table.

What `mid2mod.py` has to do:

- *Find the beat.* The files were played into a sequencer: the notes are
  a few ticks early or late, and the beat they keep is not the file's
  (the Theme's is a tracker's 125 a minute at speed 6, the Hornpipe's 140,
  against the 120 both files claim). The row is the spacing at which the
  notes' starts line up best (`mid2mod.py --grid`); a note within three
  ticks of a row is put on it, others are delayed by the tracker's ticks.
- *Give every note a track.* A channel with n notes at once gets n
  tracks: 4 to 12 a tune.
- *Find the instruments.* There are two ways, below.

### The MT-32's own patches

The game's music was written for the MT-32, and `u6midi/README.TXT` lists
the patch each channel of each tune has on it (the `SONGS` table in
`mid2mod.py`: 24 patches, 23 of them on channels the files have notes
on). With a SoundFont of the MT-32 in
`u6midi` (any `.sf2` there; `MUSIC_SF2`), those are the instruments. The
one used here is "MT-32 32K" by Ziya Mete Demircan: every patch as
recordings of single notes half an octave apart, seconds long, 16 bits
at 32,000 a second, about two megabytes a patch. It is somebody's work
and not in the repository, and neither is anything cut from it: the
modules and NTP files are made in `build/`, like everything else that
comes from the game's own files.

A tune's instruments together get 48 KB of 8 bits. `sf2.py` reads the
SoundFont; `sampler.py` keeps of a recording:

- its *beginning* as it is, 2 or 4 KB of it (a tenth to a third of a
  second): the pluck, the breath, the blare, where an instrument is most
  itself;
- then a *loop* of 2 or 4 KB: a stretch of the note once it has settled,
  which the chip plays round for as long as the note is held;
- and how loud the recording is from there on, with what the SoundFont's
  volume envelope does to it (a piano there is a short recording and an
  envelope that lets it die). That becomes the tracker's volume commands:
  a guitar's loop is at 0.55 of its full volume after 100 ms and 0.13
  after 300, a string section's stays where it is.

A recording with no loop in it (plucked strings, drums) is played once,
to its end, shortened if it must be.

Everything is resampled so that one cycle of the note is a power of two
of samples, 8 to 256 by its octave. A loop of a power of two then holds
whole cycles, which is the only kind of loop the chip can play seamlessly
(its loops are powers of two from 256 bytes up), and the note is in tune
with a module's periods. The loop begins where the wave rises through
zero and its end is faded into what came before it, so that going round
does not click.

How many recordings of a patch are kept, and how long the pieces are, is
whatever fits: `CUTS` in `mid2mod.py` goes from every recording the tune's
notes fall on, with 8 KB of beginning, down to one for every two octaves
with 1 KB, and takes the first that goes into the memory the way the
converter will lay it out (the largest first, each at a multiple of the
power of two that holds it; `fits()` does the same sum). Britannia, all
organ, gets eight recordings of it with 4 KB of beginning each; the
Theme, four patches on twelve tracks, gets ten samples fourteen
semitones apart with 2 KB.

A beginning and a loop are two instruments to the chip, on two
oscillators, the first handing over to the second: so a track takes two
oscillators, or one where its instrument is played once.

| File | Tune | Tracks | Seconds | NTP bytes | Sound RAM, KB | Oscillators | The MT-32's patches (samples) |
|---|---|---:|---:|---:|---:|---:|---|
| U6-THEME | THEME | 12 | 119 | 90,277 | 40 | 20 | Pizzicato (2), SynBass1 (3), SynBrass2 (2), SynBrass3 (3) |
| U6-BOOT | BOOTUP | 5 | 64 | 60,436 | 48 | 10 | WarmBell (6) |
| U6-INTRO | INTRO | 8 | 41 | 46,516 | 34 | 14 | ElecGtr1 (2), ElecGtr2 (2), TaikoRim (5) |
| U6-CREAT | CREATE | 5 | 96 | 47,390 | 30 | 10 | Chorale (1), HonkyTonk (4) |
| U6-FORES | FOREST | 7 | 90 | 68,367 | 48 | 14 | ElecGtr1 (3), Guitar2 (5) |
| U6-HORNP | HORNPIPE | 4 | 41 | 56,405 | 48 | 8 | ElecGtr1 (2), Guitar2 (3), Trumpet1 (3) |
| U6-MELEE | MELEE | 4 | 64 | 52,282 | 42 | 8 | Clavi1 (1), Harpsi2 (1), StrSect3 (3), SynBrass4 (2) |
| U6-STONE | STONES | 5 | 151 | 61,258 | 36 | 10 | HarmoPan (2), HonkyTonk (4) |
| U6-DUNG | DUNGEON | 7 | 54 | 54,910 | 34 | 13 | Contrabass (4), DeepSnare (1), WarmBell (1) |
| U6-BRIT | BRITANNIA | 8 | 38 | 65,307 | 48 | 16 | PipeOrg2 (8) |
| U6-GARG | GARGOYLE | 5 | 38 | 46,925 | 36 | 10 | ElecPiano4 (2), FunnyVox (4) |
| U6-END | ENDGAME | 6 | 38 | 57,823 | 44 | 10 | BrsSect1 (2), FunnyVox (1), PipeOrg2 (2), Pizzicato (2) |

### Room for sound effects and speech

The sound chip has 64 KB of memory and 32 oscillators, and music is not
all the game will want them for. So no tune's instruments reach into the
last 16 KB, $C000 to $FFFF (`MUSIC_RESERVE`), and `make music` fails if
one does (`ntpinfo.py --reserve`), or if the converter had to stream an
instrument from main memory. The player writes to the chip's memory only
where a tune's instruments are, and to its first page: the reserve stays
as it is from one tune to the next. `ntp_test.py --reserve` checks that
on the machine: the test program fills $C000 up with a pattern before
the player is given the tune, and after the tune has been played and
stopped not one byte of it may be different.

What the player's own way of playing a sound alongside the music needs
(`NTPstreamsound`: a sound of any length in main memory, fed through the
chip a piece at a time) is 512 bytes of that memory at a multiple of 512,
one oscillator to keep time and one or more to play. The reserve is 32
such places; the tune that takes the most oscillators, the Theme, has 0
to 19, the player's clock is 31, and 20 to 30 are free. Sounds short
enough can also lie in the reserve whole, and be started with no
streaming at all.

Taken so far: the FM Towns voices, $C000 and oscillators 24-26
(`bgspeech.c`); its sound effects, $C200 and 27-29 for a sound once,
$C400 and 20-22 for a looped one (`bgsfx.c`). Left: $C600 up, and 23 and
30.

### Made instruments

Without a SoundFont (`make MUSIC_SF2= music`) the instruments are made
(`waves.py`): tables of whole cycles added up from an instrument's
harmonics, one table for each octave, its rise and fall over a note all
in the tracker's volume commands, drums as short sounds of their own.
They follow the MIDI files' General MIDI programs, which are the
arranger's choices and not always the game's; a channel is given another
with `mid2mod.py --program CHANNEL=TIMBRE`. Every track then takes one
oscillator, and the twelve NTP files are 452 KB together instead of
691 KB. These were made without being heard. Nothing sizes them to the
reserve, but they keep out of it (the Theme's reach $A1FF), and
`make music` checks them the same.

### Checks

Three (`make test-music`). `modplay.py --against` reads a module's
notes back out of its patterns and sets them beside the MIDI file's: for
each pitch the same notes in the same order, none more than 30 ms from
where the file has it (13 at most, here). And `tests/music/ntp_test.py`
plays a tune on the IIGS in MAME with the player itself and listens: the
recording, cut into fifths of a second and each measured for how much of
each of the twelve notes is in it, must agree with the same module
played on this machine by `modplay.py`. All twelve do, whole
(0.94 to 0.99 of 1 on average, 0.91 at the worst in any ten seconds,
the player 0.4 to 0.6 percent fast); the two the suite runs are the
Hornpipe and the Theme.

The third is the game itself (`tests/music/game_music.py`, below).

None of them has ears. Whether a trumpet cut down to 6 KB still sounds
like the MT-32's is for whoever listens to say: `ntp_test.py --keep
OUT.m4a` keeps what the machine played.

### In the game

Which song plays where is the game's own business, and the port had kept
that part of it all along, silent, because it draws random numbers
(`src/game/music.c`: `MUS_09A8` picks, `MUS_091A` starts and stops). The
songs' numbers are the MS-DOS game's list of music files, which the ST's
three programs kept, though the ST has only seven tunes of its own for
them:

| Song | The MS-DOS file | Tune here | Where |
|---:|---|---|---|
| 1 | ultima.m | THEME | the main menu; one of the four on the surface |
| 2 | bootup.m | BOOTUP | the opening scenes, before the menu |
| 3 | intro.m | INTRO | the introduction |
| 4 | create.m | CREATE | making a character |
| 5 | forest.m | FOREST | one of the four on the surface |
| 6 | hornpipe.m | HORNPIPE | aboard a ship or a skiff |
| 7 | engage.m | MELEE | a fight, from "begin combat" to "break off" |
| 8 | stones.m | STONES | one of the four on the surface; while the party rests; the midnight moongate's shrine |
| 9 | dungeon.m | DUNGEON | under ground (levels 1 to 4) |
| 10 | brit.m | BRITANNIA | one of the four on the surface; the ending, to begin with |
| 11 | gargoyle.m | GARGOYLE | the gargoyles' world (level 5); the ending from the second gate |
| 12 | end.m | ENDGAME | the ending from where the Codex opens |
| 13 | (the ST's only) | BOOTUP | a musical instrument is used (the ST plays its tune for 2) |

On the surface the game draws one of four each time it picks: after a
talk, a book, a moongate, a fight, a rest. Control-Z turns the music off
and on, as it always did. Open-Apple-N turns the music alone off and on
(and -S the sound effects, -V the voices: `src/game/music.c` MUS_Switch,
kept in DATA/SAVEGAME/SOUNDPREFS, `src/platform/iigs/soundprefs.c`); off,
the silent tune plays in its place, as the voices and effects need the
player running. Not the introduction's or the ending's music, which are
programs of their own. The introduction's menu plays any of the twelve
at a key: 1 to 9, then 0, minus and equals (the ST's menu does). The places in the introduction and the ending are the ST
programs' (`decomp/U.c`, `decomp/END.c` in the decompilation:
`MUS_091A_playSong`).

What plays them is `src/platform/iigs/bgmusic.c`, the same for the three
programs:

- *The player can be anywhere.* It is assembled for $0F0000, which a
  program cannot count on having. But its source keeps to its own bank,
  whichever that is, and what depends on where in the bank it lies shows
  when it is assembled a second time 19 pages further on: 1,077 bytes
  differ, each by 19, each the high byte of an address of the player's
  own. `tools/music/ntpreloc.py` does that and puts their places after
  the player in `DATA/NTPPLAYER`; the game asks the Memory Manager for
  any block that begins a page and stays in a bank, and adds the block's
  page to each of them. (It is assembled a third time in another bank, to
  see that it comes out the same.) The player's source is not changed.
- *A song is a file of the volume*, `DATA/ULTIMA.NTP` and so on (the
  MS-DOS names), read whole when it is asked for and given to the
  player, which copies its instruments into the sound chip's memory.
- *Changing song stops the game for a moment*: 2 seconds at 2.8 MHz, 1 at
  16, of which the disk is 1.4 and 1. So a song's file stays in memory
  once read, in a block the Memory Manager may take back when it wants
  the memory, and the next change to that song is half a second at
  2.8 MHz and a tenth at 16.
- *Leaving.* The player runs from the sound chip's interrupt, so every
  way out of each program stops it first (`music_shutdown`), with the
  halting and draining described below.
- *No music is not an error.* A volume without the files, or no memory
  for them, is a silent game. A test's run is silent too unless its test
  file asks (a bit of its stage or its count: `run_game.py --music`,
  `intro_test.py` and `ending_test.py --timing --music`), so the
  comparisons with the ST are what they were.

The player takes 3 to 5 percent of the machine's time at 2.8 MHz (the
Engagement's four tracks to the Theme's twelve) and under 1 at 16
(`ntp_test.py --cost`).

`tests/music/game_music.py` listens to all of it together: the game is
started with its music on, left in the fight it begins in, then told to
break off, and the recording must be the Engagement and then whichever
song the game says it chose; the introduction is played through its
opening, its menu and the start of its story, and the ending right
through, each song set beside its module the way `ntp_test.py` does it.
The first is in `make test-music`; `--program intro` and `--program
ending` are the other two.

What was found on the way:

- `NTPstop` can kill the system: "Unclaimed Sound Interrupt". It halts
  its oscillators, gives the sound interrupt back to the firmware and
  lets interrupts in again, and an interrupt the chip had already asked
  for then goes to the firmware, which knows nothing of it. So every
  oscillator is halted first and the chip's interrupt register read
  until none is waiting, with interrupts off, before the player's stop
  is called (`asm/bgmusic.s`). That halts all 32, the voices' and the
  sound effects' too: a change of tune cuts a sound off, and a looped
  one is started again (`bgsfx.c`, by `music_changes`).
- A tune of more than 64 KB (the Theme) lies across two banks, which the
  player does not mind, but it has to be read in pieces that end at the
  bank's end: fcc's pointer arithmetic does not carry into the bank byte.
- The player's clock is an oscillator of the sound chip and cannot be
  set to every rate: at 120 beats a minute it runs about half a percent
  fast.
- The player shuts interrupts out while it copies a tune's instruments
  to the sound chip (half a second at 2.8 MHz): the clock that counts
  sixtieths of a second stands still for it (the time it takes was
  found by counting MAME's frames, not by asking the machine).
- The Sound Tool Set is not started when GS/OS boots straight into a
  program. If it were (from the Finder, perhaps: not tried), it and not
  the firmware would be first to see the sound interrupt, and the player
  would have to be made its "user" routine (SetUserSoundIRQV);
  `bgmusic.c` does that when the tool set says it is started.

## What is missing

- Sound effects without the FM Towns disc. The game's calls for an
  effect play the FM Towns edition's (`src/game/music.c`,
  `docs/fmtowns-audit.md`); without its volume they are the empty ones
  the ST's game already had.
- Transfer a Character (from an Ultima V disk) in the introduction's
  menu: not planned.
- Untried: most of the quest, most of what is for sale (random talks
  about buying with 28 merchants agree; one of them sold something),
  skiffs, much of the world (random conversations with 47 of its people
  agree, 50 of its doors, levers and beasts were poked at, and 24 walks
  started from random places).
  What the play matrix covers is listed above; what it does not, nobody
  has seen work, and the fault in `AddObj` shows what that can hide.
