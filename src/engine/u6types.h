/* u6types.h - types every IIGS-side file shares. (The game's own header,
 * from the MS-DOS source, is src/game/u6.h.)
 *
 * The compiler is fcc (docs/TOOLCHAIN.md): int is 16 bits, long 32, a
 * pointer 4 bytes (offset, bank, pad) whose arithmetic changes only the
 * offset, so no object may cross a 64 KB bank. Sizes that matter are
 * spelled with these names, never int. */
#ifndef U6TYPES_H
#define U6TYPES_H

typedef unsigned char u8;
typedef signed char s8;
typedef unsigned short u16;
typedef short s16;
typedef unsigned long u32;
typedef long s32;

/* A 24-bit address as a pointer. Through a volatile, as the Monkey Island
 * port does it: the bank must come from the value, not from a folded
 * constant. */
void *far_ptr(u32 addr);

#endif
