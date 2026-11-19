/* gr.c - the game's graphics-driver calls in C (gr.h).
 *
 * Written from the ST's routines in GAME.PRG (text+0x30d12 up), which are
 * hand-written 68000 over bitplanes; here the page is two 4-bit pixels a
 * byte. Two flags in the driver's record steer drawing, as on the ST:
 *   D_ECC4->_0f  draw on the back page, not the screen   (ST dat_03ae17)
 *   D_ECC4->_0c  XOR the colour in, not set it            (ST dat_03ae14)
 * GR_1E_putchar ignores both: it always sets, on the screen.
 * These are C for now: correct first. The ones that turn out to matter
 * for speed move to asm/gr_blit.s, as the tile blitter did. */
#include "gr.h"
#include "dbglog.h"
#include "pixmap_tab.h"            /* pixmap_colour[256]: tools/u6/pixmap.py */

extern struct tGr *D_ECC4;

static u16 gr_colour;

void GR_03_exit(void)
{
}

/* GR_06_color, GAME.PRG text+0x30d12. */
void GR_06_color(int c)
{
    gr_colour = (u16)c & 15;
}

/* The page to draw on, for something at (x, y); the map view's cache
 * hears of it (viewcache.h). */
static u8 *target(int x, int y)
{
    if (D_ECC4->_0f) {
        view_back_dirty = 1;
        return gr_back;
    }
    GR_ON_SCREEN(x, y)
    return gr_screen;
}

/* GR_09_point, GAME.PRG text+0x30d24. */
void GR_09_point(int x, int y)
{
    u8 *p = target(x, y) + (u16)y * GR_LINE_BYTES + ((u16)x >> 1);
    u8 c = (u8)gr_colour;

    if (D_ECC4->_0c) {
        *p ^= (x & 1) ? c : (u8)(c << 4);
    } else if (x & 1) {
        *p = (*p & 0xF0) | c;
    } else {
        *p = (*p & 0x0F) | (u8)(c << 4);
    }
}

/* GR_12_fillRect, GAME.PRG text+0x30d9e: both corners inside, either order. */
void GR_12_fillRect(int x0, int y0, int x1, int y1)
{
    u8 *line, *p;
    u8 c = (u8)gr_colour, both = (u8)(c * 0x11);
    u16 xor_mode = D_ECC4->_0c;
    u16 a, b, n, t;
    int y;

    if ((u16)x1 < (u16)x0) { t = x0; x0 = x1; x1 = t; }
    if ((u16)y1 < (u16)y0) { t = y0; y0 = y1; y1 = t; }
    line = target(x0, y0) + (u16)y0 * GR_LINE_BYTES;
    a = ((u16)x0 + 1) >> 1;             /* first whole byte */
    b = ((u16)x1 + 1) >> 1;             /* one past the last whole byte */
    for (y = y0; y <= y1; y++) {
        if (x0 & 1) {                   /* a lone right-hand pixel first */
            p = line + ((u16)x0 >> 1);
            if (xor_mode) *p ^= c; else *p = (*p & 0xF0) | c;
        }
        p = line + a;
        if (xor_mode) {
            for (n = a; n < b; n++)
                *p++ ^= both;
        } else {
            for (n = a; n < b; n++)
                *p++ = both;
        }
        if (!(x1 & 1)) {                /* and a lone left-hand pixel last */
            p = line + ((u16)x1 >> 1);
            if (xor_mode) *p ^= (u8)(c << 4); else *p = (*p & 0x0F) | (u8)(c << 4);
        }
        line += GR_LINE_BYTES;
    }
}

/* GR_15_moveRectY, GAME.PRG text+0x30ea2: scroll the screen rectangle
 * (x0, y0)-(x1, y1) by dy lines. The ST's routine works in 8-pixel
 * columns and only moves up (dy < 0): with dy > 0 it returns having done
 * nothing, and so does this. */
void GR_15_moveRectY(int x0, int y0, int x1, int y1, int dy)
{
    u16 c0 = (u16)x0 >> 3, c1 = (u16)x1 >> 3, t, n, rows;
    u8 *dst;

    if (c1 < c0) { t = c0; c0 = c1; c1 = t; }
    if ((u16)y1 < (u16)y0) { t = y0; y0 = y1; y1 = t; }
    if (dy >= 0 || (u16)(-dy) > (u16)(y1 - y0))
        return;
    n = (c1 - c0 + 1) << 2;             /* bytes a line */
    rows = (u16)(y1 - y0 + 1) - (u16)(-dy);
    GR_ON_SCREEN(c0 << 3, y0)
    dst = gr_screen + (u16)y0 * GR_LINE_BYTES + (c0 << 2);
    gr_copy_rows(dst, dst + (u16)(-dy) * GR_LINE_BYTES, n, rows);
}

/* GR_18_drawPixmap, GAME.PRG text+0x32974: a picture on the screen, its
 * left edge at the 8-pixel column of x. p: width and height, 16 bits each,
 * low byte first, then a byte a pixel, each a colour of the MS-DOS game's
 * 256, drawn as the ST's colour for it (pixmap_colour). */
void GR_18_drawPixmap(void *p, int x, int y)
{
    u8 *src = (u8 *)p;
    u8 *dst = gr_screen + (u16)y * GR_LINE_BYTES + (((u16)x >> 3) << 2);
    u16 w = src[0] | (src[1] << 8), h = src[2] | (src[3] << 8), i;

    GR_ON_SCREEN(x, y)
    src += 4;
    w >>= 1;
    for (; h; h--) {
        for (i = 0; i < w; i++) {
            dst[i] = (u8)((pixmap_colour[src[0]] << 4) | pixmap_colour[src[1]]);
            src += 2;
        }
        dst += GR_LINE_BYTES;
    }
}

/* GR_1E_putchar, GAME.PRG text+0x32a78: an 8x8 character cell on the
 * screen, its set bits in the text colour D_ECC4->_0a and the rest in
 * D_ECC4->_0b. x is a multiple of 8. */
void GR_1E_putchar(int ch, int x, int y)
{
    u8 *font = (u8 *)D_ECC4->_06;
    u8 *p = gr_screen + (u16)y * GR_LINE_BYTES + ((u16)x >> 1);
    u8 fg = D_ECC4->_0a & 15, bg = D_ECC4->_0b & 15;
    u8 pair[4];
    u8 g;
    u16 line;

    if (font == 0)
        return;
    GR_ON_SCREEN(x, y)
    font += ((u16)ch & 0xFF) << 3;
    pair[0] = (u8)(bg * 0x11);
    pair[1] = (u8)((bg << 4) | fg);
    pair[2] = (u8)((fg << 4) | bg);
    pair[3] = (u8)(fg * 0x11);
    for (line = 0; line < 8; line++) {
        g = font[line];
        p[0] = pair[g >> 6];
        p[1] = pair[(g >> 4) & 3];
        p[2] = pair[(g >> 2) & 3];
        p[3] = pair[g & 3];
        p += GR_LINE_BYTES;
    }
}

/* The ST's fun_0322e8 (text+0x322e8): which frame of the animated tile
 * overlays is drawn. */
void GR_27_x(int a)
{
    tile_frame = (u8)(a & 7);
}

/* GR_45_blitToScreen, GAME.PRG text+0x30b60: the back page's rectangle
 * (x0, y0)-(x1, y1) to the screen with its top left at (a, b). Whole
 * bytes: the game passes x0 and a even and x1 odd. */
void GR_45_blitToScreen(int x0, int y0, int x1, int y1, int a, int b)
{
    u8 *src, *dst;
    u16 n, i;
    int y;

    GR_ON_SCREEN(a, b)
    if (a == x0 && b == y0) {
        gr_back_to_screen(x0, y0, x1 + 1, y1 + 1);
        return;
    }
    n = (((u16)x1 + 1) >> 1) - ((u16)x0 >> 1);
    src = gr_back + (u16)y0 * GR_LINE_BYTES + ((u16)x0 >> 1);
    dst = gr_screen + (u16)b * GR_LINE_BYTES + ((u16)a >> 1);
    for (y = y0; y <= y1; y++) {
        for (i = 0; i < n; i++)
            dst[i] = src[i];
        src += GR_LINE_BYTES;
        dst += GR_LINE_BYTES;
    }
}

/* The ST fades the rectangle in (text+0x30c80); here it appears at once. */
void GR_48_fadeToScreen(int x0, int y0, int x1, int y1)
{
    GR_ON_SCREEN(x0, y0)
    gr_back_to_screen(x0, y0, x1 + 1, y1 + 1);
}
