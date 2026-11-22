/* tiles.h - the game's 2048 tiles, converted for the IIGS (TILES.GS,
 * tools/u6/tiles.py; docs/TILE_FORMAT.md), and the tile blitter. */
#ifndef TILES_H
#define TILES_H

#include "u6types.h"

#define NTILES 2048

/* A tile number as the game passes it: the tile in the low 11 bits, and a
 * drawing mode in bits 11-12 (the tile's black pixels in one colour:
 * gr_put_tile_mode). */
#define TILE_MASK 0x07FF
#define TILE_MODE 0x1800

/* kind: a record's byte 2, the ST's MASKTYPE byte. */
#define TK_KIND    3
#define TK_OPAQUE  0
#define TK_RIGHT   1                    /* masked, the right 8 pixels */
#define TK_LEFT    2                    /* masked, the left 8 pixels */
#define TK_WIDE    3                    /* masked, all 16 */
#define TK_OVERLAY 4                    /* an animated overlay follows */
#define TK_REPLACE 8                    /* and it replaces pixels (the PC-98's
                                         * tiles: lines x 8 bytes to AND, 8 to OR) */

/* Each tile's record. The game redirects one tile to another's picture
 * to animate it (GR_4B, here tile_remap), so drawing always goes through
 * this table. */
extern u8 **tile_rec;                   /* [NTILES], in far memory */

/* The overlay frame drawn with tiles that have one, 0-7 (the ST's
 * fun_0322e8 sets it from a counter). */
extern u8 tile_frame;

/* Read DATA/TILES.GS into memory allocated under id and set the palette.
 * Returns 0, a GS/OS or tool error, or TILES_E_FORMAT. */
#define TILES_E_FORMAT 0xFF01
u16 tiles_load(u16 id);
extern u32 tiles_bytes;                 /* memory the pages take */

/* GR_4B: tile `to` is drawn as tile `from` from now on (from < 512, as
 * on the ST). */
void tile_remap(u16 to, u16 from);

/* GR_3F: the shore tiles take the water's current picture. */
void tile_shores(void);

/* GR_2D_putTile / GR_42_putTileOffscreen: draw a tile with its top left
 * at pixel (x, y) of a page (video.h). x is a multiple of 8, and the
 * tile must lie inside the page: nothing is clipped, as on the ST. */
void gr_put_tile(u8 *page, u16 tile, s16 x, s16 y);

void gr_put_tile_mode(u8 *page, u16 tile, s16 x, s16 y);

/* The same in C; the reference the assembly is checked against. */
void gr_put_tile_c(u8 *page, u16 tile, s16 x, s16 y);

#endif
