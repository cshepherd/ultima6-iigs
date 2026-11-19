/* farmem.h - memory outside the program's one data bank.
 *
 * fcc gives a program a single 64 KB bank for all its globals, and the
 * game's tables alone are more than that. The MS-DOS game had the same
 * limit and kept its large tables in far memory behind pointers; so does
 * this port (src/game/bss.c). */
#ifndef FARMEM_H
#define FARMEM_H

#include "u6types.h"

/* The Memory Manager ID blocks are allocated under; set once at start-up. */
void far_init(u16 id);

/* size bytes, zeroed, inside one bank (size <= 65536), locked and never
 * moved; 0 if there is no such block. There is no far_free: the game
 * allocates at start-up and when it first loads a table, and DisposeAll
 * on the ID gives everything back at exit. */
void *far_alloc(u32 size);
void *far_alloc_once(u32 size);         /* the same, for a table taken once (far_leak) */
void *far_alloc_dirty(u32 size);        /* the same, not zeroed: to be filled before it is read */

extern u32 far_total;                   /* bytes handed out */

/* A test's leak check (farmem.c): count blocks by size from now on; the
 * size of one taken more than a few times since, and how often, or 0. */
void far_watch(void);
u32 far_leak(u16 *times);

#endif
