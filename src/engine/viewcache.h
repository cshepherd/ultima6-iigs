/* viewcache.h - drawing the map view without drawing what is already
 * there.
 *
 * The game draws its view the simple way (DrawMapArea, C_0A33_09CE in
 * src/game/seg_0A33.c): every one of the 121 cells' tiles onto the back
 * page, the frame over the outer ones, and the 160 x 160 window to the
 * screen; and it does so after everything that happens, and when nothing
 * does, for the animations. On the ST that is quick. Here it was a third
 * of the time of a fight, and what makes the keys slow to answer.
 *
 * So the view keeps, for each cell, a signature of what was last drawn
 * there: the tiles' pictures (which record each tile number shows now,
 * its drawing mode, the overlay frame if it has one) and whether the
 * frame is over it. A cell whose signature has not changed is not drawn
 * again, and only cells drawn since they were last shown are copied to
 * the screen. What the cache cannot know about makes it forget:
 *   - anything else drawing on the back page (the game uses it as scratch
 *     paper too: GR_42 elsewhere, sprites, points): view_back_dirty, and
 *     the next pass draws every cell;
 *   - anything else drawing inside the screen's map window:
 *     view_scr_dirty, and the next pass copies the whole window.
 * The drawing calls set these (gr.h, gr.c, sprite.c).
 *
 * With view_verify set (the play tests set it), every pass is checked:
 * each cell is drawn afresh on a spare page and compared with the back
 * page and with the screen; a difference is logged ("view cache: ...")
 * and counted in view_bad.
 *
 * The all-C build (make GR=c, OBJ_C) has none of this: the macros below
 * are then the original calls. */
#ifndef VIEWCACHE_H
#define VIEWCACHE_H

#include "u6types.h"

#define VIEW_CELLS 121

extern u8 view_back_dirty, view_scr_dirty, view_verify;
extern u8 view_new[VIEW_CELLS];         /* drawn in this pass */
extern u16 view_bad;

/* Start a pass. clock_tile: a tile whose cell is drawn every time (the
 * game draws the clock's hands over it). */
void view_begin(u16 clock_tile);

/* 1 if the back page already shows cell (i, j) as the game is about to
 * draw it (with the frame over it if frame is not 0); else 0, and the
 * cell is taken as drawn in this pass. asm/objlist.s. */
u16 view_cell_same(u16 i, u16 j, u16 frame);

/* Something was drawn over cell (i, j) after its tiles. */
void view_cell_touched(u16 i, u16 j);

/* End a pass: copy to the screen what it does not show yet (keeping the
 * mouse pointer out of the way of each piece as it goes). */
void view_show(void);

/* The whole window has just been copied some other way (a fade). */
void view_shown_all(void);

#ifdef OBJ_C
#define VIEW_BEGIN(clock)           
#define VIEW_CELL_SAME(i, j, on)    0
#define VIEW_TOUCHED(i, j)          
#define VIEW_FRAME(tile, i, j)      { GR_42(tile, TIL2SCR(i), TIL2SCR(j)); }
#define VIEW_SHOW() \
	{ int view_off = CON_mouseOffAt(8, 8, 167, 167); GR_45(8, 8, 167, 167, 8, 8); CON_mouseOn(view_off); }
#define VIEW_SHOWN_ALL()            
#define VIEW_COPY_ALL()             
#define VIEW_OWN(statement)         { statement; }
#define GR_42V(tile, x, y)          GR_42(tile, x, y)
#else
#define VIEW_BEGIN(clock)           view_begin(clock)
#define VIEW_CELL_SAME(i, j, on) \
	view_cell_same((i), (j), (on) && ((i) == 0 || (i) == 10 || (j) == 0 || (j) == 10))
#define VIEW_TOUCHED(i, j)          view_cell_touched((i), (j))
#define VIEW_FRAME(tile, i, j) \
	{ if(view_new[(j) * 11 + (i)]) GR_42V(tile, TIL2SCR(i), TIL2SCR(j)); }
#define VIEW_SHOW()                 view_show()
#define VIEW_SHOWN_ALL()            view_shown_all()
/* this pass must copy the whole window */
#define VIEW_COPY_ALL()             (view_scr_dirty = 1)
/* the view's own drawing by other means: not a reason to forget */
#define VIEW_OWN(statement) \
	{ u8 view_keep = view_back_dirty; statement; view_back_dirty = view_keep; }
/* GR_42 from the view's own loop */
#define GR_42V(tile, x, y)          gr_put_tile(gr_back, (tile), (x), (y))
#endif

#endif
