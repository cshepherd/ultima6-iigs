/* kbd.h - the keyboard, as the game reads it. */
#ifndef KBD_H
#define KBD_H

#include "u6types.h"

/* What tools/run_game.py waits for in u6_state. */
#define U6_READY  0x5536                /* waiting for a key for the first time */
#define U6_TESTED 0x7E57                /* a self-test has finished */
#define U6_DONE   0x6511                /* shut down cleanly, about to quit */
extern u16 u6_state;

/* The game's keyboard call (C_31FA_000C in the MS-DOS source, KBD_hasKey
 * and KBD_get on the ST): the next key, or 0 if none is waiting. Keys are
 * the codes the game's source tests for, which are the IBM PC's: ASCII, or
 * $100 + the PC scan code for keys without one ($148 up, $150 down, $14B
 * left, $14D right, the keypad's diagonals, Alt-letter). The ST carried a
 * table from its own scan codes to these; kbd.c has ours. */
int C_31FA_000C(int mode);

/* For tests: keys the game is to find waiting, before any typed ones
 * (DATA/U6TEST, src/engine/main.c; tools/oracle/keys.py). The game's first
 * idle moment, U6_READY, then comes when the last of them is used. */
#define KBD_QUEUE 96
void kbd_preload(const u16 *codes, u16 n);

/* Wait for a key and return it. */
u16 kbd_wait(void);

#endif
