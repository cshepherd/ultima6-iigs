/* viewcache.c - the map view's cell cache (viewcache.h). The signatures
 * are worked out in assembly (asm/objlist.s view_cell_same); this is the
 * rest, and the checking. */
#include <string.h>
#include "viewcache.h"
#include "gr.h"
#include "farmem.h"
#include "dbglog.h"

/* the game's view (src/game/u6.h): the ground tile of each cell, the head
 * of its list of object tiles, and the lists */
extern int Tile_11x11[11][11];
extern unsigned char Obj_11x11[11][11];
extern int D_D5DC[];
extern unsigned char D_E5E0[];

u16 view_sig_a[VIEW_CELLS], view_sig_b[VIEW_CELLS];     /* 0, 0: not known */
u8 view_new[VIEW_CELLS];
u8 view_shown[VIEW_CELLS];              /* the screen shows the back page's cell */
u8 view_back_dirty = 1, view_scr_dirty = 1, view_verify;
u16 view_clock_tile;
u16 view_bad;

static void view_check(void);

void view_begin(u16 clock_tile)
{
    view_clock_tile = clock_tile;
    if (view_back_dirty) {
        memset(view_sig_a, 0, sizeof view_sig_a);
        memset(view_sig_b, 0, sizeof view_sig_b);
        view_back_dirty = 0;
    }
}

void view_cell_touched(u16 i, u16 j)
{
    u16 c = j * 11 + i;

    if (i < 11 && j < 11) {
        view_sig_a[c] = view_sig_b[c] = 0;
        view_new[c] = 1;
        view_shown[c] = 0;
    }
}

void view_shown_all(void)
{
    memset(view_shown, 1, VIEW_CELLS);
    view_scr_dirty = 0;
}

/* The mouse pointer (mouse.c): out of a rectangle, and back. */
extern void mouse_keep_out(int x0, int y0, int x1, int y1);
extern int MOUSE_SHOW(void);

/* The part of cells (i, j) to (k - 1, j) inside the window (8, 8)-(167,
 * 167), to the screen. */
static void show_cells(u16 i, u16 k, u16 j)
{
    s16 x0 = i << 4, y0 = j << 4, x1 = k << 4, y1 = y0 + 16;

    if (x0 < 8) x0 = 8;
    if (y0 < 8) y0 = 8;
    if (x1 > 168) x1 = 168;
    if (y1 > 168) y1 = 168;
    mouse_keep_out(x0, y0, x1 - 1, y1 - 1);
    gr_back_to_screen(x0, y0, x1, y1);
    MOUSE_SHOW();
}

void view_show(void)
{
    u16 i, j, c, k, n = 0;

    if (!view_scr_dirty) {
        for (c = 0; c < VIEW_CELLS; c++)
            if (!view_shown[c])
                n++;
    }
    if (view_scr_dirty || n > 50) {     /* (one copy is quicker than 50) */
        mouse_keep_out(8, 8, 167, 167);
        gr_back_to_screen(8, 8, 168, 168);
        MOUSE_SHOW();
        view_shown_all();
    } else if (n) {
        /* Each run of cells in a row by itself, and the mouse pointer out
         * of the way of that run only: this is done many times a second
         * (whatever moves on the map), and a pointer taken off the whole
         * window each time flickers wherever on the map it is. */
        c = 0;
        for (j = 0; j < 11; j++) {
            for (i = 0; i < 11; i++, c++) {
                if (!view_shown[c]) {
                    for (k = i; k < 11 && !view_shown[c]; k++, c++)
                        view_shown[c] = 1;
                    show_cells(i, k, j);
                    i = k - 1;
                    c--;
                }
            }
        }
    }
    if (view_verify && !view_back_dirty) {
        mouse_keep_out(8, 8, 167, 167);  /* (the check reads the screen) */
        view_check();
        MOUSE_SHOW();
    }
}

/* ---- the check ---- */

static u8 *spare;                       /* a page to draw each cell on afresh */

/* The frame's tile over cell (i, j), 0 inside (DrawMapArea's TIL_1B0 to
 * TIL_1B7). */
static u16 frame_tile(u16 i, u16 j)
{
    if (j == 0)
        return i == 0 ? 0x1B0 : i == 10 ? 0x1B2 : 0x1B1;
    if (j == 10)
        return i == 0 ? 0x1B3 : i == 10 ? 0x1B5 : 0x1B4;
    return i == 0 ? 0x1B6 : i == 10 ? 0x1B7 : 0;
}

static u16 cell_differs(u8 *a, u8 *b, u16 x0, u16 y0, u16 x1, u16 y1)
{
    u16 x, y;

    for (y = y0; y < y1; y++) {
        for (x = x0 >> 1; x < x1 >> 1; x++)
            if (a[y * GR_LINE_BYTES + x] != b[y * GR_LINE_BYTES + x])
                return 1;
    }
    return 0;
}

static void view_check(void)
{
    u16 i, j, c = 0, n, x, y, x0, y0, x1, y1;

    if (!spare)
        spare = far_alloc(GR_PAGE_BYTES);
    if (!spare)
        return;
    for (j = 0; j < 11; j++) {
        for (i = 0; i < 11; i++, c++) {
            if (view_sig_a[c] == 0 && view_sig_b[c] == 0)
                continue;               /* a cell with more on it than tiles */
            x = i << 4;
            y = j << 4;
            gr_put_tile(spare, Tile_11x11[j][i], x, y);
            for (n = Obj_11x11[j][i]; n; n = D_E5E0[n])
                gr_put_tile(spare, D_D5DC[n], x, y);
            if (frame_tile(i, j))
                gr_put_tile(spare, frame_tile(i, j), x, y);
            if (cell_differs(spare, gr_back, x, y, x + 16, y + 16)) {
                if (view_bad++ < 4)
                    dbg_log("view cache: cell %u,%u of the back page is stale", i, j);
            }
            x0 = x < 8 ? 8 : x;
            y0 = y < 8 ? 8 : y;
            x1 = x + 16 > 168 ? 168 : x + 16;
            y1 = y + 16 > 168 ? 168 : y + 16;
            if (cell_differs(gr_back, gr_screen, x0, y0, x1, y1)) {
                if (view_bad++ < 4)
                    dbg_log("view cache: cell %u,%u of the screen is stale", i, j);
            }
        }
    }
}
