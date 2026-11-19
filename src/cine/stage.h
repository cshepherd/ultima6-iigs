/* stage.h - what the ST's introduction program (U.PRG) stands on, here
 * (src/intro): two pages of which one is showing, rectangles of them
 * ("surfaces"), libraries of shapes, palettes and fades, the keyboard's
 * buffer and the mouse, and the random numbers. Each call is one of
 * U.PRG's own, named beside it, and does what that does; the ending
 * (src/ending) has a smaller set of its own (cine.h).
 *
 * The ST shows either of two pages of memory. The IIGS shows one place
 * only, so the two pages are memory and the screen is kept a copy of the
 * one that "shows": the whole of it when the pages are flipped, and the
 * part just drawn when the program draws on the showing page. */
#ifndef STAGE_H
#define STAGE_H

#include "u6types.h"

/* A rectangle of a page, as the ST's records have it (base, a line table
 * that is not needed here, right, left, top, bottom; all inclusive). */
struct surf {
    u8 *base;
    s16 right, left, top, bottom;
};

/* ---- pages ---- */

/* The two pages (cleared; the second is the one drawn on, the first
 * showing, as ST_InitScreen leaves them). 0 if there is no memory. */
u16 sg_init(void);

u8 *sg_drawn(void);                     /* GR_frontPage: the page of the index */
u8 *sg_other(void);                     /* GR_backPage: the other one */
u8 *sg_swap(void);                      /* GR_swapPageIndex: the index to the other page; that page */
/* GR_flipPage: the page of the index is shown, the index goes to the
 * other, and that page is returned (to draw the next picture on). */
u8 *sg_flip(void);

void sg_fill(const struct surf *s, u16 colour);                 /* GR_fillRect */
void sg_copy(const struct surf *from, const struct surf *to);  /* GR_blit: as much as both hold */
/* GR_blitRect: w by h pixels from (sx, sy) of one page to (dx, dy) of
 * another. */
void sg_copy_rect(u8 *src, s16 sx, s16 sy, u16 w, u16 h, u8 *dst, s16 dx, s16 dy);
/* Something else is about to draw on a page, or on memory that is copied
 * to one, in these lines (sg_writing); and has, in this rectangle of a
 * page (sg_touched). Both, each time. */
void sg_writing(u8 *base, s16 top, s16 bottom);
void sg_touched(u8 *base, s16 left, s16 top, s16 right, s16 bottom);
/* What is drawn on the hidden page waits in a list until the page is
 * shown or read, and only what is new of it is drawn then (stage.c, "what
 * is drawn"): on after sg_init. Off: everything is drawn as it is asked
 * for. */
void sg_retain(u16 on);
/* The pages are shown no sooner one after another than the ST would have
 * shown them (stage.c, "the ST's pace"): on or off. sg_cost adds to what
 * the picture being drawn would have cost it, in 256ths of a sixtieth of
 * a second, for work that is not a shape, a copy or a fill. */
void sg_pace(u16 on);
void sg_cost(u16 n);
/* A whole-screen picture file (tools/u6/shapes.py pic) onto a page
 * (LZW_loadFileInto(name, page, 0)). 0 if it could not be read. */
u16 sg_picture(u8 *page, const char *name);

/* A whole-screen picture with a mask (tools/u6/shapes.py overlay) read
 * into memory (LZW_loadFileInto(name, FxBufferPtr) and FX_buildMask), and
 * laid over the page being drawn wherever it has a pixel: all of it
 * (FX_maskedCopy), or what is right of x, rounded down to eight pixels,
 * moved to the page's left edge (FX_wipeColumn(x)). */
u16 sg_overlay_load(const char *name);
void sg_overlay(u16 x);

/* ---- colours ---- */

void sg_palette(const u16 *colours);    /* GR_setPalette: 16 colours, $0RGB */
void sg_palette_next(const u16 *colours);       /* PAL_pending: at the next sg_flip */
void sg_fade_in(const u16 *colours);    /* PAL_fadeInTo: from black, 16 frames */
void sg_fade_out(const u16 *colours);   /* PAL_fadeOutFrom: to black, 18 frames */
void sg_wait_frame(void);               /* WaitVBL */

/* ---- shapes ---- */

#define SG_SLOTS 3                      /* libraries held at a time: the scene's own (the ST's
                                         * PicBufferPtr), a second beside it (PicBufferPtr +
                                         * 40000), and the message panels (BlocksPtr) */
/* Read a library (tools/u6/shapes.py shp) from the DATA folder into a
 * slot, in place of what was there. The number of shapes, or 0. */
u16 sg_load(u16 slot, const char *name);
/* GR_drawShape: shape n of a slot's library with its origin at (x, y) of
 * the surface's page, cut off at the page's sides and top and below the
 * surface's bottom (its other sides do not count, as on the ST). */
void sg_draw(const struct surf *s, s16 x, s16 y, u16 slot, u16 n);

/* ---- keys and the mouse ---- */

u16 sg_has_key(void);                   /* KBD_hasKey */
u16 sg_get_key(void);                   /* KBD_get: waits for one */
void sg_mouse_poll(void);               /* MOUSE_poll */
extern s16 sg_mouse_x, sg_mouse_y;      /* MouseX, MouseY */
extern u8 sg_mouse_left, sg_mouse_right;        /* MouseLeft (1), MouseRight (2) */
void sg_mouse_show(void);               /* MouseShow */
void sg_mouse_hide(void);               /* MouseHide */

/* A test: steps of five words, (asks, kind, a, b, c). At the asks-th
 * sg_has_key since the last step a picture of the screen is written to
 * the DATA folder as INPICnn (its 32,000 bytes and its 16 colours), and
 * then, kind 1: key a goes into the buffer; kind 2: the mouse is at (a,
 * b) with buttons c; kind 0: nothing. (Kind + $100: no picture.) After the last step the program
 * goes on until it ends (the caller then calls sg_script_over itself) or
 * has asked SG_IDLE times more, and sg_script_over is called: it must not
 * return. tools/oracle/st_intro.py does the same to the original. */
#define SG_IDLE 400
void sg_script(const u16 *steps, u16 n);
u16 sg_scripted(void);                  /* under a test? */
extern void sg_script_over(void);

/* ---- text (src/cine/text.c) ---- */

/* A text window, as the ST's record has it: its rectangle, the cursor
 * (page coordinates), the font, ink and paper, a string being put
 * together and where it ends, and how its lines sit (0 from the left, 1
 * to the right, 2 in the middle, 3 spread to both sides). */
struct textwin {
    struct surf *rect;
    s16 x, y;
    u8 *font;
    u8 fg, bg;
    char *buf, *wr;
    u8 align;
};

u8 *tx_load_font(void);                 /* LZW_loadFile("u6.set"): the font, or 0 */
void tx_use(struct textwin *w);         /* TXT_setContext */
void tx_gotoxy(s16 x, s16 y);           /* TXT_gotoxy */
void tx_putch(u16 c);                   /* TXT_putch */
u16 tx_width(u8 c);                     /* a glyph's width */
void tx_clear(void);                    /* TXT_clear */
void tx_clear_line(void);               /* TXT_clearLine */
void tx_clear_to_bottom(void);          /* TXT_clearToBottom */
/* TXT_sprintf(format) is tx_rewind, then the format's pieces with tx_add
 * and tx_add_char, and tx_wrapped where the format has %P;
 * TXT_sprintfAppend is the same without tx_rewind. */
void tx_rewind(void);
void tx_add(const char *s);
void tx_add_char(u8 c);
void tx_wrapped(void);                  /* TXT_printWrapped of the window's string */

/* ---- chance ---- */

void sg_seed(u32 seed);                 /* SeedRand15 */
u16 sg_rand15(void);                    /* Rand15: 0 to 32767 */

#endif
