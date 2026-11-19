/* selftest.h - checks the running program makes of itself, started with
 * the T key at the M1 screen and read by tools/run_game.py --selftest. */
#ifndef SELFTEST_H
#define SELFTEST_H

#include "u6types.h"

/* Draw every tile with the assembly blitter and with the C reference,
 * over the same patterned background, and compare the bytes, the tile's
 * cell and a guard band around it. Tiles with an overlay are then drawn
 * in all 8 frames. Returns the number of drawings that differed. */
u16 selftest_tiles(void);

extern u16 st_bad;                      /* drawings that differed */
extern u16 st_first;                    /* the first such tile, or $FFFF */
extern u16 st_drawn;                    /* drawings compared */
/* Per tile, two sums over the 128 bytes of its cell as the C reference
 * drew it (frame = tile & 7): the bytes' sum, and the sum of the running
 * sums. The host computes the same from the ST files (tests/host). */
extern u16 *st_sum;                     /* [NTILES * 2], in far memory */

#endif
