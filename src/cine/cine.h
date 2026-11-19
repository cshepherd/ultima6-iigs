/* cine.h - what the ST's picture programs stand on, here: END.PRG (the
 * ending; src/ending) and, some day, U.PRG (the introduction). Both are
 * the same small engine under their own scripts: a library of shapes
 * drawn through masks onto a hidden page, rectangles of that page copied
 * or dissolved onto the screen, and text set in a proportional font.
 *
 * The pages are video.h's: the work page (gr_back) is where everything is
 * composed, the screen (gr_screen) what is shown. On the ST they are the
 * two pages GR_frontPage() and GR_backPage() return, the same way round
 * (END.PRG ST_InitScreen, text+0x6a54: the program draws on the page that
 * is not showing). */
#ifndef CINE_H
#define CINE_H

#include "u6types.h"

/* ---- shapes (tools/u6/shapes.py made the file from the ST's library) ---- */

/* Read a shape file from the DATA folder ("END.GS") into far memory.
 * The number of shapes, or 0. */
u16 cine_load_shapes(const char *name);

/* Shape n onto the work page with its top left at (x, y), rows below
 * `bottom` left out (END.PRG GR_drawShape: the surface's last row). Rows
 * above the page are left out too. A shape made only for even x, or only
 * for odd, is not drawn at the other. */
void cine_draw(s16 x, s16 y, u16 n, s16 bottom);

/* ---- pages ---- */

/* The rectangle left..right by top..bottom (inclusive; left even, right
 * odd) of the work page to the screen (GR_blit between two surfaces on
 * the two pages). */
void cine_show(s16 left, s16 top, s16 right, s16 bottom);
/* A picture is done: wait, if need be, until the ST would have had it
 * (cine.c, "the ST's pace"). cine_pace: whether to (not in a test). */
void cine_frame(void);
void cine_pace(u16 on);

/* The same, a pixel at a time in no order the eye can follow, over about
 * `frames` frames (END.PRG text+0x6398). What it leaves is cine_show's. */
void cine_dissolve(s16 left, s16 top, s16 right, s16 bottom, u16 frames);

/* The whole work page one colour. */
void cine_fill(u16 colour);

/* The 16 colours ($0RGB). */
void cine_palette(const u16 *colours);

/* ---- text (END.PRG TXT_...: text+0x266e to 0x31d8) ---- */

#define CINE_LEFT    0                  /* how a line sits in its box */
#define CINE_RIGHT   1
#define CINE_CENTRE  2
#define CINE_JUSTIFY 3

/* Read the font (the ST's U6.SET, LZW-packed) from the DATA folder. 0 if
 * it cannot be had. */
u16 cine_load_font(void);

/* A box of text, width by height pixels (width a multiple of 4, at most
 * 304 by 48), filled with the colour `paper`; the words that follow are
 * set in it in the colour `ink`. */
void cine_text_box(u16 width, u16 height, u16 ink, u16 paper, u16 align);

/* More words for the box (appended to what it has). */
void cine_text_add(const char *s);

/* Set the words in the box: broken into lines at spaces and at '\n',
 * each line placed as the box's alignment says. */
void cine_text_set(void);

/* The box onto the work page, its top left at (x, y); x even. */
void cine_text_draw(s16 x, s16 y);

/* ---- input ---- */

/* Has a key been pressed or the mouse button clicked? The key, or 1 for
 * the mouse, or 0 (END.PRG PollInput). Under a test (cine_script) the
 * answer is the script's, and a picture is kept at each "yes". */
u16 cine_poll(void);

/* Forget what is waiting. */
void cine_flush(void);

/* A test: the n-th poll from now answers "a key", after a picture of the
 * screen has been written to the DATA folder as ENDPICnn (its 32,000
 * bytes and its 16 colours); then the same for the next number; when the
 * numbers run out, cine_script_done says so and every poll answers no.
 * tools/oracle/st_ending.py does the same to the original. */
void cine_script(const u16 *polls, u16 n);
u16 cine_script_done(void);

#endif
