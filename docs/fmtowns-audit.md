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
| `SOUNDS1.DAT`, `SOUNDS2.DAT` | sound effects (not looked at yet) |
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
mounts it in MAME and the game reads it (`make test-speech`, below, and
the same test with the whole volume).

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

What it costs. A line is read whole before it starts: 0.3 seconds between
one line and the next at 2.8 MHz in MAME, less at 16. The player's
streaming of it, beside a tune of nothing, has not been measured.

### Checked

`make test-speech` (`tests/speech/game_speech.py`), on the emulated IIGS
with a volume of six characters (`make speech-test-volume`; the same test
passes with the whole volume, `--volume build/speech/U6SPEECH.hdv`):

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
- Sound effects (`SOUNDS1.DAT`, `SOUNDS2.DAT`): not looked at.

## Commands

    make speech        # build/speech: speech-samples.json, both editions' dialogue,
                       # speech-matches.json, unmatched.csv (FMTOWNS_SRC: the disc's folder)
    python3 tools/speech/u6speech.py inspect fmtowns --rates
    python3 tools/speech/u6speech.py extract-audio fmtowns --out build/speech/listen --npc 5
    python3 tools/speech/u6speech.py show build/speech/speech-matches.json --npc 5
    python3 tests/speech/test_speech_tools.py     # (in make test-host; no game data)
    make speech-volume # build/speech/U6SPEECH.hdv, the whole of it (176.5 MB)
    make test-speech   # two conversations in the game on the emulated IIGS, heard
    python3 tools/speech/hfs.py list build/speech/U6SPEECH.hdv
