/* farmem.c - far_alloc (farmem.h): one Memory Manager block per request. */
#include "farmem.h"
#include "iigs_tool.h"

u32 far_total;

static u16 far_id;

void far_init(u16 id)
{
    far_id = id;
}

/* A test's leak check. There is no far_free, so memory taken over and
 * over is lost. What the game takes it takes once: at start-up, or the
 * first time a table is wanted (the look text, the LZW tables, the sprite
 * pages). far_watch starts counting the game's blocks by size (not the
 * engine's own tables, which come through far_alloc_once and are behind
 * a pointer that says they are there); far_leak returns the size of one
 * taken more than once since, or 0. */
#define FAR_SIZES 16
#define FAR_ONCE 1
static u8 watching, nsizes, once;
static u32 sizes[FAR_SIZES];
static u16 counts[FAR_SIZES];

void far_clear(void *p, u32 size);      /* asm/gs_glue.s */
static u8 dirty;                        /* (far_alloc_dirty) */

void *far_alloc(u32 size)
{
    Handle h;
    u16 n;

    if (size == 0)
        size = 2;
    size = (size + 1) & ~1UL;
    if (size > 0x10000UL
        || mm_new_handle(size, far_id, attrLocked | attrFixed | attrNoCross, 0, &h) != 0)
        return 0;
    /* Zeroed: MAME hands over clean memory and a real machine does not. */
    if (!dirty)
        far_clear(*h, size);
    far_total += size;
    if (watching && !once) {            /* (far_watch, below) */
        for (n = 0; n < nsizes && sizes[n] != size; n++)
            ;
        if (n < FAR_SIZES) {
            sizes[n] = size;
            counts[n]++;
            if (n == nsizes)
                nsizes++;
        }
    }
    return *h;
}

/* far_alloc without the zeroing, for memory that is filled from a file
 * before anything reads it. */
void *far_alloc_dirty(u32 size)
{
    void *p;

    dirty = 1;
    p = far_alloc(size);
    dirty = 0;
    return p;
}

/* far_alloc for a table the caller takes once and keeps. */
void *far_alloc_once(u32 size)
{
    void *p;

    once = 1;
    p = far_alloc(size);
    once = 0;
    return p;
}

void far_watch(void)
{
    watching = 1;
}

u32 far_leak(u16 *times)
{
    u8 n;

    for (n = 0; n < nsizes; n++) {
        if (counts[n] > FAR_ONCE) {
            *times = counts[n];
            return sizes[n];
        }
    }
    return 0;
}
