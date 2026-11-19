/* sprite.c - the driver's sprites: missiles in flight, and what else moves
 * across the map view a pixel at a time (gr.h GR_33, GR_36, GR_39).
 *
 * Written from the ST's routines (GAME.PRG text+0x31c1e, +0x31e38,
 * +0x31dc8). There are 16 slots. A slot holds either a picture, 16 x 16
 * pixels made from a tile turned by some angle (GR_33), or what was on
 * the page where a picture is about to go (GR_39); GR_36 draws whichever
 * it is. The game saves, draws, shows the page and puts back
 * (seg_2FC1.c). All of it happens on the back page, as on the ST.
 *
 * A picture is a byte a pixel, a colour or $FF for "leave the page", as
 * the ST has it, so that the turning below is the ST's arithmetic
 * unchanged. The loops are in asm/gr_blit.s (spr_turn, spr_draw,
 * spr_rows); their C is at the end of this file, for the all-C build. */
#include "gr.h"
#include "farmem.h"

void spr_rows(u8 *dst, u8 *src, u16 dst_step, u16 src_step);
void spr_draw(u8 *line, u8 *pix, u16 odd);
void spr_turn(u8 *out, u8 *work, s16 u0, s16 v0, s16 s2, s16 c2);

#define NSPRITES 16
#define CLEAR 0xFF                      /* a pixel that shows the page */

static u8 *spr_work;                    /* a tile, unpacked: 256 pixels */
u8 *spr_pix;                            /* NSPRITES pictures of 256 pixels
                                         * (not static: tools/oracle reads it) */
static u8 *spr_under;                   /* NSPRITES x 16 lines x 16 bytes of page */
static u8 spr_is_under[NSPRITES];       /* the slot holds page, not a picture */

/* 64 * sin(2 pi i / 128), the ST's table at text+0x31b9d. */
static const signed char spr_sin[128] = {
      0,   3,   6,   9,  12,  16,  19,  22,  24,  27,  30,  33,  36,  38,  41,  43,
     45,  47,  49,  51,  53,  55,  56,  58,  59,  60,  61,  62,  63,  63,  64,  64,
     64,  64,  64,  63,  63,  62,  61,  60,  59,  58,  56,  55,  53,  51,  49,  47,
     45,  43,  41,  38,  36,  33,  30,  27,  24,  22,  19,  16,  12,   9,   6,   3,
      0,  -3,  -6,  -9, -12, -16, -19, -22, -24, -27, -30, -33, -36, -38, -41, -43,
    -45, -47, -49, -51, -53, -55, -56, -58, -59, -60, -61, -62, -63, -63, -64, -64,
    -64, -64, -64, -63, -63, -62, -61, -60, -59, -58, -56, -55, -53, -51, -49, -47,
    -45, -43, -41, -38, -36, -33, -30, -27, -24, -22, -19, -16, -12,  -9,  -6,  -3,
};

static u16 ready(void)
{
    if (!spr_work) {
        spr_work = far_alloc_once(256);
        spr_pix = far_alloc_once((u32)NSPRITES * 256);
        spr_under = far_alloc_once((u32)NSPRITES * 256);
    }
    return spr_work && spr_pix && spr_under;
}

/* Tile `tile` as 256 pixels in spr_work; 0 for a tile without a mask,
 * which the ST does not make a sprite of. A half-width tile fills the
 * left 8 pixels of its lines whichever half it is, and the right 8 keep
 * what the last tile left there: the ST's routine skips them. */
static u16 unpack(u16 tile)
{
    u8 *rec = tile_rec[tile & TILE_MASK];
    u8 *w = spr_work, *end = spr_work + 256;
    u16 kind = rec[2] & TK_KIND, h = rec[1], n, b;
    u8 m, p;

    if (kind == TK_OPAQUE)
        return 0;
    for (n = (u16)rec[0] * 16; n; n--)
        *w++ = CLEAR;
    rec += 4;
    n = kind == TK_WIDE ? 8 : 4;        /* bytes of mask, then as many of pixels */
    for (; h; h--) {
        for (b = 0; b < n; b++) {
            m = rec[b];
            p = rec[n + b];
            w[0] = (m & 0xF0) ? CLEAR : (u8)(p >> 4);
            w[1] = (m & 0x0F) ? CLEAR : (u8)(p & 15);
            w += 2;
        }
        if (kind != TK_WIDE)
            w += 8;
        rec += n + n;
    }
    while (w < end)
        *w++ = CLEAR;
    return 1;
}

/* GR_33, GAME.PRG text+0x31c1e: slot i becomes tile `tile` turned by
 * `angle` (128 to the circle) about the point (cx, cy), in sixteenths of
 * a pixel: $7F, $7F is the middle. Each pixel of the picture looks up the
 * tile's pixel at its own place turned back, in 16-bit arithmetic that
 * wraps as the ST's does. */
void GR_33_makeSprite(int i, int tile, int angle, int cx, int cy)
{
    s16 s, c;

    if (i >= NSPRITES || !ready() || !unpack((u16)tile))
        return;
    spr_is_under[i] = 0;
    s = spr_sin[angle & 0x7F];
    c = spr_sin[(angle + 0x20) & 0x7F];
    /* u = x*c - y*s + cx*8 and v = x*s + y*c + cy*8, for x and y from -15
     * to 15 in twos: by adding, from the top left's. */
    spr_turn(spr_pix + ((u16)i << 8), spr_work,
             (s16)(15 * s - 15 * c + (cx << 3)), (s16)(-15 * s - 15 * c + (cy << 3)),
             (s16)(s << 1), (s16)(c << 1));
}

/* Where on the back page slot data for a sprite at (x, y) lies: 16 lines
 * from y - 8, 16 bytes (32 pixels) from the 16-pixel boundary at or left
 * of x - 8. 0 if that is not inside the page (the ST does not ask). */
static u8 *under(int x, int y)
{
    u16 line = (u16)(y - 8), column = (((u16)(x - 8) >> 3) & ~1) << 2;

    if (line > GR_LINES - 16 || column > GR_LINE_BYTES - 16)
        return 0;
    return gr_back + line * GR_LINE_BYTES + column;
}

/* GR_39, GAME.PRG text+0x31dc8: keep the page behind a sprite at (x, y)
 * in slot i. */
void GR_39_saveUnder(int i, int x, int y)
{
    u8 *page = under(x, y);

    if (i >= NSPRITES || !page || !ready())
        return;
    spr_is_under[i] = 1;
    spr_rows(spr_under + ((u16)i << 8), page, 16, GR_LINE_BYTES);
}

/* GR_36, GAME.PRG text+0x31e38: draw slot i with its middle at (x, y):
 * the page GR_39 kept, or the picture GR_33 made, its top left pixel at
 * (x - 8, y - 8). */
void GR_36_putSprite(int i, int x, int y)
{
    u8 *page;

    if (i >= NSPRITES || !ready())
        return;
    view_back_dirty = 1;                /* (viewcache.h) */
    if (spr_is_under[i]) {
        page = under(x, y);
        if (page)
            spr_rows(page, spr_under + ((u16)i << 8), GR_LINE_BYTES, 16);
        return;
    }
    x -= 8;
    y -= 8;
    if ((u16)x > 320 - 16 || (u16)y > GR_LINES - 16)
        return;
    spr_draw(gr_back + (u16)y * GR_LINE_BYTES + ((u16)x >> 1), spr_pix + ((u16)i << 8), x & 1);
}

#ifdef GR_C
void spr_rows(u8 *dst, u8 *src, u16 dst_step, u16 src_step)
{
    u16 n, k;

    for (n = 16; n; n--) {
        for (k = 0; k < 16; k++)
            dst[k] = src[k];
        dst += dst_step;
        src += src_step;
    }
}

void spr_draw(u8 *line, u8 *pix, u16 odd)
{
    u8 *p;
    u16 n, k, o;
    u8 c;

    for (n = 16; n; n--) {
        p = line;
        o = odd;
        for (k = 16; k; k--) {
            c = *pix++;
            if (o) {
                if (c != CLEAR)
                    *p = (*p & 0xF0) | c;
                p++;
                o = 0;
            } else {
                if (c != CLEAR)
                    *p = (*p & 0x0F) | (u8)(c << 4);
                o = 1;
            }
        }
        line += GR_LINE_BYTES;
    }
}

void spr_turn(u8 *out, u8 *work, s16 u0, s16 v0, s16 s2, s16 c2)
{
    s16 u, v;
    u16 x, y, uu, vv;

    for (y = 16; y; y--) {
        u = u0;
        v = v0;
        for (x = 16; x; x--) {
            uu = ((u16)u >> 7) & 0xFF;
            vv = ((u16)v >> 7) & 0xFF;
            *out++ = (uu < 16 && vv < 16) ? work[(vv << 4) + uu] : CLEAR;
            u += c2;
            v += s2;
        }
        u0 -= s2;
        v0 += c2;
    }
}
#endif
