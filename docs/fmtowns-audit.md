# The FM Towns speech: what is on the disc, and where it goes

`ultima_vi_iigs_fmtowns_speech_plan.md`, as far as it has gone: the disc
read, its speech and conversations taken apart, every spoken line given
its place in the Atari ST's conversation scripts, which are the ones the
IIGS game runs (phases 0 to 2); and the lines, on an HFS volume of their
own at 11,025 Hz, spoken in the game as it prints them (phases 3 and 4,
"The speech's volume" and "In the game", below), so far on the emulated
IIGS only.

Everything below was found on the disc itself, by `tools/speech/` (`make
speech`), not taken from Nuvie's source: where the plan's expectations,
which came from Nuvie, differ from what the disc has, this says so.
Nothing from the disc is in the repository (`.gitignore`: `fmtowns/`,
`*.bin`, `*.cue`); what the tools make goes to `build/speech`.

## The disc

`fmtowns/Ultima VI - The False Prophet (Japan).cue` and `.bin`: one track,
MODE1/2352, 213,900 sectors. An ISO 9660 volume, `ULTIMA_VI` (system
`HMC-170`), 474 files, 437 MB. `tools/speech/iso.py` reads it as it is; no
other track, no CHD.

What matters here:

| Path | What it is |
|---|---|
| `SPEECH/CHARn.SAM` (199 files, 175 MB) | English speech, one file for each character who speaks |
| `JSPEECH/CHARn.SAM` (199 files, 257 MB) | the same in Japanese |
| `CONVERSE.A`, `CONVERSE.B` | the conversations in English, with the spoken lines marked |
| `CONVERSE.C`, `CONVERSE.D` | the same in Japanese |
| `SOUNDS1.DAT`, `SOUNDS2.DAT` | sound effects (below, "The sound effects") |
| `M.EXP`, `U.EXP`, `END.EXP` | the game, the introduction and the ending (the FM Towns' programs) |

`M.EXP` names its speech `q:\speech\%s%d.sam` and `q:\jspeech\%s%d.sam`.

## The speech files

A `CHARn.SAM` is an Ultima VI library: a table of 4-byte little-endian
offsets with no count before it (it ends where the first item begins),
then the items. In these files no offset has anything in its top byte;
some places are 0 (empty); the last entry of each table is the file's own
length (there is no item there). Each item is LZW-packed in the game's
usual way (a 4-byte unpacked length, then 9- to 12-bit codes).

An unpacked item is one line of speech:

- a 16-bit little-endian word, **its sampling rate**. It is not the same
  for every line: 5,445 of the 6,566 lines say 16,000 Hz, the rest say
  anything from 10,667 to 19,500 (14,000 for 487 of them, 14,500 for 219,
  15,000 for 155). The plan's guesses of 16 kHz for speech and 14,700 Hz
  (Nuvie's rate for effects) are both partly right: the rate is per line,
  and the line says what it is.
- then the sound, one byte a sample, **sign and magnitude**: bit 7 is the
  sign, bits 0 to 6 the size (the FM Towns' PCM chip takes them so). Not
  two's complement: the bytes heard most are $00, $81, $01, $82, which
  are silence this way and a jump between 0 and -127 the other.

6,566 lines, 4.54 hours, 256.8 million samples. The longest is 7.8
seconds, half are under 2.3.

`u6speech.py extract-audio` writes them as WAV (8-bit, at each line's own
rate) with `speech-samples.json` listing every line: file, entry, rate,
length, peak, checksum. `build/speech/listen` has Lord British's (5),
Iolo's (4) and the guards' (228).

## The conversations

The FM Towns' `CONVERSE.A` has scripts 0 to 98 and `CONVERSE.B` 99 up, at
number − 99, as the ST's do (`LoadConversation`, `src/game/seg_2FC1.c`).
The FM Towns has 201 scripts and the ST 200: the extra is 203 (the
gargoyles' general one, which has no speech).

They are the ST's scripts with the spoken lines marked in their text:

    ~L1"$P! 'Tis good to see thee again. Much hath happened since thou last departed our realm."~P1

`~Ln` where line n begins (the plan knew only `~P`), `~Pn` where it ends.
6,449 `~P` marks in 198 scripts; 6,445 `~L`. Besides them the FM Towns'
text has a few `+5mantra+` words (for its menu of words to say) and `{`
where the ST waits for a key ($CB). Otherwise the bytes are the ST's: the
same commands, the same words, give or take a fixed typo (`aprrentice`).

**`~Pn` plays entry n − 1 of the character's file.** Checked without
taking anyone's word for it: over all 6,449 lines, how long a line's text
is and how long its recording is go together with a correlation of 0.905;
taken one entry earlier or later, 0.30.

**Wisps and guards.** Their scripts are 201 and 202 (CONVERSE.B's 102
and 103, which the game loads for any wisp or guard), and their speech is
`CHAR229.SAM` and `CHAR228.SAM`. Checked the same way: the wisps' 52 lines
fit file 229 (0.96) and not 228 (0.50); the guards' 14 fit 228 (0.92) and
not 229 (0.51). Every other script's speech file has its number, and
every speech file is asked for by some script.

Oddities, all handled and reported:

- 6 `~P` marks have no `~L` before them (Patrick's greeting, a mantra
  repeated); the line is then the text since the mark before.
- 36 lines have commands inside them, in both editions: a word chosen by
  an IF ("Good $T, friend" or "Greetings, traveler"). One recording was
  made for both choices; the IIGS can only do the same.
- 36 numbers are used twice in one script: the same line, reached two
  ways. 52 scripts skip some numbers; their files have the entries anyway.

## Where each line goes in the ST's scripts

`u6speech.py match` lays each FM Towns script beside the ST's script of
the same number, as a row of words, keywords and the commands that shape
a conversation, and finds the longest agreement. For each spoken line it
gives the offset in the ST's script where the same words begin and end.
That offset is what the IIGS game has in hand when it prints them
(`Talk_PC`, below). Text alone is never the key: two places that print the
same words get different offsets.

| | lines |
|---|---:|
| spoken lines (`~P`) | 6,449 |
| the same words in the same place | 6,382 |
| nearly the same, ending alike (a typo, "travelers" against "traveler(s)") | 3 |
| left silent | 64 |
| recordings these use | 6,339 of 6,566 (4.40 hours) |

Why the 64 are left silent (`build/speech/unmatched.csv` has each, with
both editions' text):

- 27 lines are not in the ST's scripts at all: lines the FM Towns added
  (Andreas and Wanda telling the Avatar there is no time for wenching, Dr
  Cat's "I'll take 2 beads", Beh Lem's "There's naught of use this
  creature can tell us").
- 13 are lines where the ST chooses between words *inside* the line ("her
  ladyship" or "his lordship", "prince" or "princess", "madam" or
  "sirrah") and the FM Towns made a line, and a recording, of each
  choice. They end at one place in the ST's script; playing either there
  would give half the players the wrong voice. They could be had by
  choosing the recording by the branch the ST takes; not yet.
- 13 end where the ST's line does not ("are @seedless grapes" against
  "are" and a keyword), 8 agree too little, 3 end at the same place as
  another line.

`u6speech.py show build/speech/speech-matches.json --npc N` lists one
character's lines with both texts; `build/speech/char005-map.csv` is Lord
British's 71: the ST script, the offsets where each line starts and ends,
the speech file and entry, its length.

## The IIGS game: where the hook goes

The game runs the ST's own `CONVERSE.A` and `.B` (`build/data/manifest.txt`:
162,615 and 152,537 bytes, the ST disk's), with the MS-DOS interpreter,
`src/game/seg_1703.c`:

- `TalkDriver` loads the script (`LoadConversation`) and knows the
  character (`D_E796[0]`); the script's number is that character's, or
  201, 202, 203 for a wisp, a guard, a gargoyle (`src/game/seg_2FC1.c`).
- `parse_statement` prints a script's text a byte at a time,
  `CON_putch(opcode)` after `PARSE_U8` (`TalkBuf[Talk_PC++]`); `execute_op`'s
  `OP_PRINTSTR` prints a string kept elsewhere in the script the same way.
  When the byte at a line's start offset is printed, the line has begun;
  when `Talk_PC` reaches its end offset after a printed byte, it is done.
  Testing at the printing, not at `Talk_PC` alone, matters: a branch not
  taken moves `Talk_PC` over a line without printing it.

So the runtime key is (script number, offset), as the plan hoped: a table
for each script of the offsets where its lines begin, looked up as each
byte is printed. Starting the voice when its line *begins* (the FM Towns
starts it at `~P`, where the text is already up) suits the ST better,
whose long lines stop half way for a key.

## The speech's volume

`make speech-volume` makes `build/speech/U6SPEECH.hdv`: an HFS volume
named U6SPEECH, 176.5 MB, every voiced line (6,385 of them, from 6,339
recordings; 4.4 hours) in two minutes. HFS because the speech is too big
for a ProDOS volume (32 MB at most), and GS/OS reads HFS through its HFS
FST, which System 6 has.

It is written by `tools/speech/hfs.py`, which is this project's: the
system's tools here write HFS+ only, and GS/OS reads only the old HFS.
One folder, a file in one piece each, allocation blocks of 3,072 bytes,
a catalog three levels deep. Verified the only way that counts: GS/OS
mounts it in MAME and the game reads it (`make test-speech`, below).

**In MAME only its first 32 MB can be read.** On the CFFA2 in slot 5,
GS/OS mounts the whole volume and reads its catalog, but a file that lies
past 65,535 blocks comes back as something else (found 2026-11-20: on one
volume of 42 MB, SFX read right at 6 MB and wrongly at 42 MB). Of the
whole volume's 200 files, 162 end past 32 MB: in MAME so set up, only 38
characters' voices can be heard (the others' files fail their check, and
those characters are silent). `SFX` and `INFO` are laid out first
(`u6speech.py pack`, `hfs.py make(first=)`), so the effects are heard
with the whole volume. The CFFA2 is a ProDOS block device to GS/OS
(`.DEV1`, `.DEV2`: 65,535 blocks at most), as the real card is; a
CFFA3000 would do, but MAME has none. MAME's SCSI cards were tried in
slot 5 (`run_game.py --speech-card`): with the Apple II SCSI card GS/OS
does not start, and with the High-Speed SCSI card (its firmware is there,
a SmartPort SCSI card) GS/OS makes no device of it, for a ProDOS disk or
an HFS one, partitioned or not, with Apple's SCSI drivers or without them
(the game logs GS/OS's devices when the volume is not found). The speech
test's two characters (scripts 5 and 32) lie in the first 25 MB, which is
why it passed with the whole volume.

- `Snnn`, for each script that speaks (the wisps' is S201, the guards'
  S202): "U6SP", a version, the number of lines, the sound chip's
  frequency setting and the rate; then for each line, sorted, where it
  begins and ends in the ST's script, where its sound is in the file and
  how long; then the sounds.
- `INFO`: what made it (its presence is how the game knows the volume is
  there).

The sounds are made for the IIGS's sound chip as the music's player runs
it. Its 32 oscillators on, the chip steps 7,159,090 / 8 / 34 = 26,320
times a second, and a stream steps through a buffer of 512 at resolution
1: a sample every 512 / FC steps. FC 214 is nearest to 11,025 Hz:
11,000.9 Hz. Each line is resampled from its own rate to exactly that
(sox), turned from sign and magnitude to unsigned bytes, kept from 0
(the chip ends a sound at a 0) and padded to a whole 256 bytes.

## In the game

`src/platform/iigs/bgspeech.c`, with three hooks in the game's own code,
each marked `IIGS`:

- `LoadConversation` (`src/game/seg_2FC1.c`) notes which script it
  loaded: the character's number, or 201 to 203 for a wisp, a guard, a
  gargoyle. `TalkDriver` (`src/game/seg_1703.c`) tells the speech when a
  conversation begins (it opens that script's file and reads its table)
  and ends.
- Every byte the interpreter prints, in `parse_statement` and in
  `OP_PRINTSTR`, is reported with `Talk_PC`. When it is the first letter
  of a line of the table (found by halving the table), that line's sound
  is read whole and handed to the music's player, `NTPstreamsound`, which
  streams it through $C000 of the sound chip's memory on oscillators 24
  (its clock), 25 and 26 (left and right): none of them the music's.
- A line due while another is speaking waits its turn, up to six; the
  game's key poll (`src/engine/kbd.c`) starts the next when the one before
  has ended. A new conversation silences the last one's voice: no line is
  ever heard in another character's conversation.

And in the music (`src/platform/iigs/bgmusic.c`):

- The player's streaming runs from its own interrupt, which is there only
  while it plays a tune; and the game stops its music for every
  conversation (`LoadConversation` calls for silence when it loads a
  script into the conversation's buffer). So while
  the speech's volume is there, "no music" is a tune of nothing,
  `DATA/SILENCE.NTP` (`tools/music/silence.py`), and the player keeps
  running.
- A change of song waits for the line being spoken (at most ten seconds):
  the player's stop halts every oscillator, the speech's with them, and a
  conversation's last line, often its farewell, would be cut off.

The speech is on when the sound is (Control-Z turns both off), the music's
player could be read in, and the volume is there; else the game is as it
was. Tests are silent unless they ask (`run_game.py --music --speech
VOLUME`).

A conversation goes on by itself after a spoken line (not something the FM
Towns did; asked for 2026-11-20). Its pauses for a key (the script's wait,
$CB; the text window's "more"; a '*') say so to `bgspeech.c`
(`speech_wait`), and if a line was spoken since the pause before, the
key wait (`kbd.c`) gives a space once the voice and any lines waiting
behind it have ended: 3/4 s after (`AUTO_AFTER`), and not before the pause
has shown for a second (`AUTO_SHOWN`). A key typed goes on at once, as
ever. A pause after words that have no voice (a description, "But I must
make sure 'tis truly thee", the 64 lines left silent) waits for a key:
there is nothing to say when the reader is done. Questions, answers and
choices are never answered for the player. Checked by `make test-speech`'s
third case (the pause after Lord British's greeting goes on 0.86 s after
the greeting ends; the next, after unspoken words, waits).

A file missing or damaged is silence, never a stop (checked in MAME
2026-11-20, each case a conversation with Lord British, a spell and a
fountain, the game going on in all). No volume, or no INFO: no voices
(`speech_state` 0), and the effects still play if SFX is there. No SFX,
or an SFX of another version: no effects, the voices still play. A
character's S file missing: that character is silent, and its pauses wait
for a key. An S file or the SFX cut short: a line or sound that can't be
read is not played (`speech_error`/`sfx_error` $E202), and a sound that
couldn't be read is not tried again (a fountain or a fire would otherwise
read the disk at every step). The log says which (`sfx: place N can't be
read`).

So a player who wants the effects and not the voices has three ways, all
supported: Open-Apple-V in the game (kept in DATA/SAVEGAME/SOUNDPREFS;
Open-Apple-S and -N do the same for the effects and the music); the
effects-only volume, `make sfx-volume` (U6SPEECH-SFX.hdv: SFX and INFO
under the same volume name, 0.7 MB, which any disk card reads); or the
full volume with its Snnn files deleted or moved into a folder. `make
test-sfx` checks the switches and the effects-only volume.

What it costs. A line is read whole before it starts: 0.3 seconds between
one line and the next at 2.8 MHz in MAME, less at 16. The player's
streaming of it, beside a tune of nothing, has not been measured.

### Checked

`make test-speech` (`tests/speech/game_speech.py`), on the emulated IIGS
with a volume of six characters (`make speech-test-volume`; the same test
passes with the whole volume, `--volume build/speech/U6SPEECH.hdv`, but
only because its two characters lie in the first 32 MB: above):

- Lord British, the party before his throne: his greeting starts when it
  is printed, from the first offset of it in his script, and the machine's
  recording is that line. Its loudness rises and falls with the clip's
  (0.94 to 0.98; at 5 percent longer or shorter, under 0.52), and its
  wave, a fifth of a second at a time, agrees 0.79 to 0.92 with the
  clip's, which it would not at another pitch. The chip plays it about 0.2
  percent fast (the music's player runs 0.4 fast): inaudible.
- The play suite's talk32: four of script 32's lines in turn, each after
  the one before has ended (by 0.3 seconds, the reading).

### Not done yet

- A real IIGS. The emulator's disk reads are not a CFFA's or a SCSI
  card's; whether the reading between lines is short enough there, at 2.8
  and at 16 MHz, is not known.
- The whole volume beyond its first 32 MB, in MAME (above): smaller
  volumes, more than one, or another card.
- Where the volume goes on a real machine. GS/OS finds it by its name,
  U6SPEECH, on any device it can see: an HFS partition of a hard disk or
  a CompactFlash card beside the game's. In MAME the test puts it on a
  second CFFA2, in slot 5, and sets slot 5 to "Your Card" in the battery
  RAM (`tests/gsos/bram_main.c`, by the Toolbox's own WriteBParam, so the
  checksum is the ROM's; `tools/mame/bram.py`).
- The 64 lines left silent (above), the 13 where the ST chooses a word
  among them.
- A switch for the speech apart from the sound, and lowering the music
  under a voice (the game has no music in its conversations anyway).
- Of the sound effects (below): the spell's words as an echo, more than
  one sound at a time, and a real machine's timing.

## The sound effects

Read from `M.EXP`, the game. It is a Phar Lap "P3" program, flat and
not packed: its image is the file from offset $200, and the addresses
below are offsets in that image (code and data share them). `ndisasm -b 32`
reads it.

### The files

- `SOUNDS1.DAT` is one LZW item (the game's packing, as the conversations
  have); unpacked (68,174 bytes) it is a library of 120 places, 12 used.
  The game loads it whole at start (`$20476`, kept at `[$844C]`).
- `SOUNDS2.DAT` is a library of 120 places, 41 used, not packed (808 KB).
  The game reads the first 200 bytes of its table at start (`$2048F`, into
  `$1E238`), keeps the file open (`[$1E300]`) and reads an item when it
  is played (`$50B74`).
- Each item is a sound as the speech's are: a 2-byte rate (10,667 to
  19,200 Hz), then a byte a sample, sign and magnitude.

### Playing them

All of them go through one routine, `$50D5C`, called with a number and
a second value (`$50D5C(number, value)`, 99 calls). It looks the item up
(`$50ACC` for `SOUNDS1`, `$50B74` for `SOUNDS2`) and plays it on one of
the six PCM channels $41-$46 (`$50978` once, `$50A30` looped; when all
six are busy, all six are stopped). Volumes are 0-127.

| Number | Plays | Volume | Notes |
|---|---|---|---|
| 1 | `SOUNDS1` 0 | 100 | waits for it to end |
| 4 | `SOUNDS1` 4; one time in six `SOUNDS1` 5 | 90; 127 | |
| 5 | `SOUNDS1` 9 | 110 | |
| 6, 11 | `SOUNDS2` 37 | 110 | (6 is never called) |
| 7 | `SOUNDS2` 3 | 127 | |
| 8 | `SOUNDS2` 38 | 127 | not while a voice speaks (`[$1E1D4]`, `[$1E9B4]`) |
| 9, 10 | `SOUNDS1` 5 | 127 | |
| 12 | `SOUNDS2` 39 | 96 | |
| 13 | `SOUNDS2` 5 | 100 | stops 999's sound first |
| 15 | `SOUNDS2` 0 | 127 | |
| 16 | `SOUNDS2` 4 | 127 | waits for the last 16 to end |
| 17 | `SOUNDS1` 2 | 127 | |
| 21 | `SOUNDS2` 7 | 80 | waits for 999's sound; 158 KB, about 10 s |
| 22 | `SOUNDS1` 3 | 80 | twice, the second after the first ends |
| 2, 3, 14 | nothing | | |
| 997 | `SOUNDS2` 40 | 110 | |
| 998 | `SOUNDS1` 10 | 110 | (never called) |
| 999 | the spell's words, then `SOUNDS2` 6 | 31, 127, 31; 100 | value: the spell |
| 1000, 1001 | `SOUNDS1` 1; the same 2,000 Hz lower | value | a clock's tick and tock |
| 1002 | `SOUNDS2` 1 | value | a clock striking |
| 1003 | `SOUNDS2` 2 | value | a bell |
| 1004 | `SOUNDS1` 6, 7 or 8, never the same twice running | value | fire |
| 1005 | `SOUNDS2` 34, looped | value / 2 | fountain |
| 1006 | `SOUNDS2` 35, looped | value | protection field |
| 1007 | `SOUNDS2` 36, looped, at 14,000 Hz | value | water wheel |
| 1008 | `SOUNDS1` 11, at its rate less 6,800 plus 0-10,000 at random | value | stalagmite (a drip) |

999 spells the words out of `SOUNDS2` 8-33, one item a syllable, A (An)
to Z (Zu), joined with 200 bytes of silence (`$50C88`), from a table of
128 strings at `$170F4`, one a spell (0 "IMY", In Mani Ylem; 7 "KL", Kal
Lor; 9 "IL", In Lor). It speaks them only when `[$16898]` is set (not
yet known: possibly the speech switch).

### Where they are played

The numbers 1-22 are the MS-DOS game's, at the same places, so the calls
already in this port's source (`MUS_0065`, `src/game/music.c`, empty on
the ST and here) can play them. Checked by the order of the functions in
`M.EXP` against `src/game`, and by what each plays:

| `M.EXP` | Plays | `src/game` |
|---|---|---|
| `$29468`, `$29554` | 4; 15 | `C_2337_0B99`: 4, 15 |
| `$2A018` | 9, 11, **997** | `C_2337_1C1E`: 9 (dragged under), 11 (dissolved), **12** (stolen) |
| `$2A47C`, `$2ABF0` | 17; 12, 12 | `C_2337_1C1E` 17; `C_2337_2875` 12, 12 |
| `$33508` | 22 | `C_27A1_60BD` (its only call) |
| `$39ACC`, `$3A638`, `$3AA88` | 16, 5; 7; 8 | `C_2FC1_032B` 16, 5, 0; `C_2FC1_13B0` 7, 8 |
| `$42C5C`, `$43844` | 10; 1 with $137 | `C_1E0F_0FA9` 10; `C_1E0F_1B0E` 1 with $137 |
| `$46788` | 999 with 7 (Kal Lor), 21, then `$40978` | `C_1E0F_4AFA` (the party dies), then `C_101C_0ACC` (it wakes at the castle), which has the 21 in the MS-DOS game |
| `$30634` | 1003 at 64 | `C_27A1_338D` (use a bell): the MS-DOS game's `OSI_playWavedNote` |

The FM Towns' own sounds are where the MS-DOS game has its routines for
sounds of things near the party, which are empty here too:

| `M.EXP` | `src/game` | What |
|---|---|---|
| `$515FC` | `MUS_051E` | empties the list |
| `$51608(type, distance)` | `MUS_043B` (called from the map's redraw, `seg_1184.c`) | keeps the six nearest of: clock $9F, fountain $EA, bell $EC, stalagmite $A5, fire $C9, fire field $13D (as fire), water wheel $11F, protection field $13F |
| `$50464` | `MUS_0525` | plays them, volume by distance: 127 - 32 x distance (100 - 16 x distance for the looped ones); the clock's strokes and the bell's by `MUS_Clock` and `MUS_Bell` |

The spells. 999 (the words and the casting's sound) takes the spell's
number from `[$17720]`, which only the spell switch (`$38C54`, our
`C_1944_43D5`) sets; so a wand's missile, which goes through the
projectile routine without the switch, says the last spell cast's words.
The switch's table of cases (`$38C88`, 128 of them, by spell number:
ours are the same, `SPELL_xx` being hex) pairs each of the FM Towns'
spell routines with ours, and in each the 999 is where the spell is cast:

- In most, a few instructions before the caster glows (`$39744`, our
  `MagicalHalo(Party[Active], 0)`), with no other sound between: the
  projectile spells, detect/trap/lock, the mass spells, the fields,
  repel undead and its kind, gate travel, pickpocket, web, tremor,
  seance, hail, the winds, wing strike; and in the switch, light,
  infravision, great light, peer, locate, negate magic, time stop and
  eclipse.
- Before the magic animation (`$3431C`, our `C_1944_0085`): x-ray, insect
  swarm, wizard eye (only as a spell, its `aFlag`), help, armageddon.
- In the switch before the routine is called: create food, reappear,
  resurrect, slime (their routines' glows have none).
- Right after the target is chosen: telekinesis, enchant; after the
  direction: wind change; at the start: conjure, invisibility ($80).

That is the FM Towns' 37 (wind change has two, one for either answer;
the death one). The 13s and 14s stay as they are: the FM Towns has
fewer calls of them only because its compiler shares one call among
branches that end alike (`push 0xd` with no call after it, at `$3567A`).

Death (`$46788`, our `C_1E0F_4AFA`): after "A voice in the darkness
intones, KAL LOR!", 999 with 7 and 21 (the party raised, ten seconds), 20
steps of the palette's animation, then the waking at the castle (`$40978`,
`C_101C_0ACC`, which has no 21 there). The help spell does the same in
the switch (`$38F11`): 999, the animation, the music stopped (`$25588`,
`MUS_091A(0)`), 21, the waking. The MS-DOS game's PC-speaker sounds have
no counterpart: the magic animation (`$3431C`) and the death's requiem
make none on the FM Towns; the bell's is the bell's sample (above).

Seen on the way, for the voices: the routine that plays a conversation's
line (around `$51E40`) plays it twice, a moment apart, on two channels
at different volumes when the speaker (`[$1E1D4]`) is 229 (the wisps),
and at a random pitch when it is 200.

### In the game

`SFX` on the speech's volume (`u6speech.py pack`): the 53 sounds at the
speech's 11,001 Hz, each followed by 512 bytes of silence (the player
stops a stream as it copies the block that reaches its end, before the
last one or two are heard: so what is cut is the silence); 659 KB with
the tails. `src/platform/iigs/bgsfx.c` plays them through the player's
`NTPstreamsound` beside the music and the voices: a sound once on
oscillators 27-29 with its buffer at $C200, a looped one on 20-22 at
$C400 (the tunes use 0-19, the voices 24-26 at $C000). SOUNDS1's twelve
short sounds (59 KB) are kept in memory; SOUNDS2's are read when wanted
(up to 109 KB, the party raised). A sound played at another pitch (the
clock's tock, the water wheel, a drip) is the same bytes at another
frequency setting.

The player plays a stream to its end and has no loop for one. A looped
sound (fountain, protection field, water wheel) is read into memory
several times over, five seconds or more of it, and streamed as one;
`sfx_poll` (from the keyboard's wait and the sequencer) reads where the
player is in it from its tables (`stream_instr_ptr`, whose places
`tools/music/ntpreloc.py` takes from Merlin's listing and puts at the end
of `NTPPLAYER`) and, past the first copy, puts it back by whole copies,
interrupts shut out. The bytes are the same there, so nothing is heard
(checked: the recording's wave matches the loop's continuously through
the place).

`src/game/music.c` has the FM Towns' table (`MUS_0065`), its list of
things near the party (`MUS_043B`, from the map's redraw before
`asm/objlist.s` takes the plain objects) and its sequencer (`MUS_0525`).
All of it needs the sound on and the volume there; the extra waits and
the music stopped for the help spell too, so without the volume the game
is the ST's as before (every comparison with the ST runs without it).
The effects draw no random numbers of the game's: the FM Towns' few
(which sound for a hit, a fire's crackle, a drip's pitch) come from a
generator of their own.

Where the FM Towns had more than one stream can:

- It has six channels; here there are two streams, a sound once and one
  looped. A new effect stops the one playing; the sounds of things near
  the party (a tick, a fire, a drip, a clock striking, a bell) play only
  when no effect is playing. One looped sound at a time: the protection
  field, else the nearer of a fountain and a water wheel (the FM Towns
  plays those two together, and the field over both).
- A spell's words are said once, at full volume; the FM Towns says them
  three times, a moment apart, at 31, 127 and 31: an echo. How long its
  moment is depends on the machine (`$1FFBC` is a step of the palette's
  animation, not a timer), so it is not made up here.
- The bell keeps swinging after its strokes: the FM Towns stops it
  (`$25810`, `SetTileAnimation(BaseTile[OBJ_0EC], 0)`), the ST, whose
  sequencer is empty, never does, and the picture here is the ST's.
- A volume of 127 - 32 x distance is below 0 at 4 and 5 steps away; it is
  taken as silence (what the FM Towns' driver made of it is not known).

`make test-sfx` (`tests/speech/game_sfx.py`, the songs silent so the
effects are heard alone, `run_game.py --quiet-tunes`): light cast, its
words "In" and "Lor" and the casting heard as they are on the disc
(loudness 0.99, and 0.99 for the whole casting); a clock two steps away ticking and tocking,
each tick heard where it started (its wave 0.90); the fountain looping
for 2.2 times its length with no gap, its wave past the first copy the
loop's where it should be (0.40 against 0.14 elsewhere: a fountain is a
quiet noise). All three pass with the whole volume too
(`--volume build/speech/U6SPEECH.hdv`: SFX lies at its start).

## Commands

    make speech        # build/speech: speech-samples.json, both editions' dialogue,
                       # speech-matches.json, unmatched.csv (FMTOWNS_SRC: the disc's folder)
    python3 tools/speech/u6speech.py inspect fmtowns --rates
    python3 tools/speech/u6speech.py extract-audio fmtowns --out build/speech/listen --npc 5
    python3 tools/speech/u6speech.py show build/speech/speech-matches.json --npc 5
    python3 tests/speech/test_speech_tools.py     # (in make test-host; no game data)
    make speech-volume # build/speech/U6SPEECH.hdv, the whole of it (176.5 MB)
    make test-speech   # two conversations in the game on the emulated IIGS, heard
    make test-sfx      # a spell, a clock and a fountain in the game, heard
    python3 tools/speech/hfs.py list build/speech/U6SPEECH.hdv
