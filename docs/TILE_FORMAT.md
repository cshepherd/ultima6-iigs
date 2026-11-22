# Tiles: the Atari ST files and the IIGS file

The game has 2048 tiles of 16x16 pixels in 16 colours. This records how
the Atari ST stores and draws them, and the file the IIGS reads instead.

Every statement about the ST comes from `GAME.PRG`'s own code in
`../ultimavi-decomp/asm/GAME.s`: the loader `fun_0323e8` (text+0x323e8)
and the blitter `GR_2D_putTile` / `GR_42_putTileOffscreen` (text+0x325ca,
one routine entered with either page). Both are hand-written 68000;
Ghidra's C for them is unreliable, so read the assembly.

The host decoder is `tools/u6/u6st.py`; the converter is
`tools/u6/tiles.py`.

## The ST files

Despite the `.EGA` names, these are not the MS-DOS files: the pictures are
ST bitplane words.

| File | Bytes | Contents |
|---|---:|---|
| `MASKTYPE.EGA` | 341 | LZW-compressed; 2048 bytes, one per tile |
| `TILEINDX.EGA` | 4,096 | 2048 little-endian words: where each tile's record is |
| `MAPTILES.EGA` | 76,612 | the 488 tiles without a mask |
| `OBJTILES.EGA` | 216,688 | the 1,560 tiles with one |
| `ANIMMASK.EGA` | 15,842 | animated overlays for 98 tiles |

**LZW** (`LZW_readCompressed`): a 4-byte little-endian length, then codes
read least significant bit first, 9 bits wide growing to 12. `$100` resets
the dictionary, `$101` ends, new codes start at `$102`.

**`MASKTYPE`**, per tile:

| Bits | Meaning |
|---|---|
| 0-1 | kind: 0 no mask, 16 pixels wide; 1 masked, the right 8 pixels; 2 masked, the left 8; 3 masked, 16 wide |
| 2 | an animated overlay follows the record |

Counts: kind 0: 488 (17 with an overlay); kind 1: 49 (2); kind 2: 41;
kind 3: 1,470 (79).

**`TILEINDX`**: a word `v` below `$5FFF` means `OBJTILES` offset `v * 16`;
otherwise `MAPTILES` offset `v - $6000`, counted after that file's 2-byte
header. All 2048 words are different. Every kind-0 tile is in `MAPTILES`
and every masked one in `OBJTILES`; the converter checks this.

**`MAPTILES`**: a little-endian word `N` (15,322), then five blocks of `N`
bytes. A tile's record at offset `o` of block 0:

| Offset | |
|---|---|
| 0 | first line drawn (0-16) |
| 1 | lines stored |
| 2 | that many big-endian words: bitplane 0, bit 15 the left pixel |
| after | with an overlay: a little-endian overlay reference |

Bitplanes 1, 2 and 3 are the words at the same offset in blocks 1, 2 and
3. Block 4 is never read (it is zero but for copies of the header bytes).
Most records are 16 lines from line 0, but 16 are shorter and 33 have no
lines at all: lines outside the record are not drawn, so even a "no mask"
tile can leave background showing.

**`OBJTILES`**: records at multiples of 16 bytes:

| Offset | |
|---|---|
| 0 | first line drawn |
| 1 | lines stored |
| 2 | a colour number, 0-15; the blitter never uses it |
| 3 | the mask: 2 bytes a line (kind 3) or 1 (kinds 1 and 2); a 1 bit keeps the background |
| then | any number of: a bitplane number 0-3, then 2 or 1 bytes a line to OR into that plane |
| then | `$FF` |
| then | with an overlay: a little-endian overlay reference |

A bitplane that is all zeroes is simply left out. No tile has a plane bit
under a keep-background mask bit (the converter refuses a file that does:
the IIGS record would lose it).

**`ANIMMASK`**: a little-endian length and that many bytes (table 1), then
another length and table 2. An overlay reference `r` below `$FC00` is
table 1 at `(r + $4D00) & $FFFF`; otherwise table 2 at `(r + $400) &
$FFFF`. There: first line, lines, then 8 frames of that many big-endian
words. Drawing a tile ORs the current frame's words into **bitplane 3** of
the tile's 16 pixels, whatever is there, so the overlay turns colours 0-7
into 8-15 (water glinting, fire flickering). The frame is a global set by
`fun_0322e8` (`n & 7`).

**Shores.** Tiles 16-47 are coast: land with water showing through. The
water (tiles 9, 11, 13 and 15) is animated by `GR_4B`, each through 8
pictures, and every other animation tick `GR_3F` (`fun_0322ca`) copies the
water's current picture into the 32 shore tiles through a mask: for each
of `MAPTILES`'s five blocks, `dest = (source & mask) | (dest & ~mask)` on
the words of the two records. Which water tile feeds which shore is a
table in the program (text+0x321a2). The masks are in `ANIMMASK`'s table
2, which begins with a little-endian word per shore: the mask is at that
plus `$400` (mod `$10000`): a byte offset into the record's words, a word
count, the mask words. `u6st.Tiles.shore` does the same on the host, and
`tests/host/test_tiles.py` and `make test-oracle` check it: the latter
against the shore tiles in the memory of the running ST game.

## Drawing on the ST

- The screen is low resolution: 320x200, 16 colours, four interleaved
  bitplanes, 160 bytes a line. `GR_2D_putTile(tile, x, y)` draws on the
  screen and `GR_42_putTileOffscreen` on a second 32,000-byte page.
- `x` is a multiple of 8. At `x & 8` the tile straddles two 16-pixel
  groups and the routine takes a byte-wise path. For kind 1 that path
  writes to the wrong bitplanes (it adds 1 to an already odd address);
  the IIGS draws the tile where it belongs. If a kind-1 tile ever is drawn
  at such an `x` on the ST, this is a visible difference in our favour.
- Nothing is clipped: a tile must lie inside the page.
- `tile & $1800` selects another mode, for masked tiles: instead of the
  picture, the tile's colour-0 pixels inside its outline are painted in
  one colour: 11 for `$0800`, 4 for `$1000`, 3 otherwise
  (`gr_put_tile_mode`, `src/engine/tiles.c`). The game draws people so,
  under their picture, when invisible, protected or cursed. The ST draws
  a right-half tile's black 8 pixels too far left; here it is in place.
- `GR_4B(to, from)` copies tile `from`'s pointer and mask type to tile
  `to` (only for `from` below 512): how animated tiles change picture.
  `main()` starts each of `ANIMDATA`'s animations this way.
- The map view is 11x11 tiles drawn at (0, 0) of the second page
  (`DrawMapArea`), but only 160x160 pixels from (8, 8) are copied to the
  screen (`fun_030aea`): the outer half of the outer tiles never shows.

## Palette

`PAL_current` (text+0x3da02), 16 big-endian words of 4 bits a channel:

```
000 CAA 0A0 222 117 04D D00 59F 542 E50 766 D3D 5F5 060 FD8 FFF
```

The ST rotates each nibble into STe order before `Setpalette`; a plain ST
shows the top 3 bits. These are IIGS colour words as they stand.

## `TILES.GS`, the IIGS file

Converted once on the host, so the IIGS never touches a bitplane. All
values little-endian.

| Offset | |
|---|---|
| 0 | `"U6GT"` |
| 4 | version (2) |
| 6 | tiles (2048) |
| 8 | pages |
| 10 | the largest page's size |
| 12 | 16 palette words (`$0RGB`) |
| 44 | per page: file offset (4 bytes), size (2), 0 (2) |
| then | per tile: offset in its page (2), page (1), kind (1) |
| then | shores (2): 32; pictures a shore (2): 8 |
| then | per shore: its tile (2), its water tile (2), then per picture: the water's picture (2), offset in page (2), page (1), kind (1) |
| then | the pages |

A page is at most `$8000` bytes and a record never crosses one: each page
is read into a Memory Manager block that lies inside one bank, because
fcc's pointer arithmetic never carries into the bank byte
(`docs/TOOLCHAIN.md`). Today: 16 pages, 500,820 bytes.

A tile's record:

| Offset | |
|---|---|
| 0 | first line (0-16) |
| 1 | lines stored |
| 2 | kind: the `MASKTYPE` byte (bits 0-1 kind, bit 2 overlay, bit 3 the overlay replaces pixels) |
| 3 | byte offset of the pixels in the tile's 8-byte row: 4 for kind 1, else 0 |
| 4 | per line. Kind 0: 8 bytes of pixels. Kind 3: 8 bytes of mask, 8 of pixels. Kinds 1, 2: 4 of mask, 4 of pixels |
| then | with an overlay: first line, lines, then 8 frames of lines x 8 bytes to OR in; with bit 3 too, lines x 16 bytes, 8 to AND and 8 to OR |

A byte is two pixels, the left one in the high nibble, as in super hi-res
memory. A mask nibble is `$F` where the background stays and 0 where the
tile's pixel replaces it; pixels are 0 under `$F`. An overlay nibble is 8
where the frame sets colour bit 3. So a line is a copy (kind 0), an AND
and an OR (masked), or an OR (overlay), 16 bits at a time
(`asm/gr_blit.s`).

Bit 3 is for the PC-98 edition's tiles (`make pc98`, `tools/u6/pc98.py`):
the PC-98 animates fire, lava, fields and fountains by cycling some
pixels' colours through a table, not by setting a colour bit, so its
overlay frame gives those pixels their colour outright (an AND nibble of
0 and the colour; `$F` and 0 for the others). The ST's file never has it.

Masks are stored expanded, 4 bits a pixel. That costs about 125 KB over
the ST's 1 bit a pixel and saves a table lookup per byte when drawing. If
memory gets tight this is the first thing to trade back.

## How it is checked

| Check | What it shows |
|---|---|
| `make test-oracle` (part of `make test-st`) | **against the original.** `GAME.PRG` runs in Hatari and is stopped as it finishes drawing its map view. The host renders the game's own view buffers, read from the snapshot with its overlay frame and tile remaps, using the decoder here (`tools/u6/scene.py`). All 25,600 pixels of the map window equal the ST's screen. The ST's palette registers are the palette above, top 3 bits |
| `tests/fixtures/tiles.crc` (`make test-host`) | the decoder's output for all 2048 tiles has not changed |
| `tests/host/test_tiles.py` | every record, drawn by a Python model of the blitter, gives the decoded picture in all 8 overlay frames; the file is well formed |
| self-test, the T key (`make test-game`) | on the IIGS, every tile drawn by the assembly equals the C reference, cell and a guard band around it, in all overlay frames (2,848 drawings); each tile's cell sums equal the host's, computed from the ST files with the start-up tile remaps |
| the first screen (`tools/run_game.py --expect-screen`) | with the game itself drawing, the IIGS screen at the first prompt is the ST's but for the phase of idle animations |

What the comparison with the ST covers: the tiles in the views seen so far
(Lord British's throne room and its surroundings). The other tiles are
decoded by the same code but have not themselves been seen next to the
ST's rendering; more come with every place the game is taken
(`tools/oracle/compare_screen.py` compares the whole screen after every
play script).
