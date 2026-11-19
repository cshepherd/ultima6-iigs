/* stage.c - pages, shapes, colours, keys and chance for the introduction
 * (stage.h). */
#include <string.h>
#include "stage.h"
#include "video.h"
#include "farmem.h"
#include "pfile.h"
#include "iigs_tool.h"
#include "dbglog.h"
#include "pointer_tab.h"

void cine_span(u8 *dst, const u8 *pix, const u8 *msk, u16 n, u16 rows, u16 stride);    /* asm/cine_blit.s */
void cine_shift_rows(u8 *dst, const u8 *src, u16 rb, u16 rows);
void cine_runs(u8 *dst, const u8 *pix, const u8 *msk, const u8 *runs, u16 rows, u16 stride,
               u16 first, u16 end, u16 odd, u16 skip, u16 rb);
void cine_copy_rows(u8 *dst, const u8 *src, u16 n, u16 rows);
void cine_fill_rows(u8 *dst, u16 value, u16 n, u16 rows);
u16 cine_differ(const u8 *a, const u8 *b, u16 n, u16 rows, u16 *box);
u16 cine_same(const void *a, const void *b, u16 words);
void cine_nibble_rows(u8 *out, const u8 *in, u16 m, u16 rows);

#define WIDTH 320

/* ---- pages ---- */

static u8 *page[2];
static u16 drawn = 1;                   /* the ST's GR_pageIndex */
static u16 showing;                     /* the page the screen is a copy of */
static u8 pointer_on;                   /* the system's cursor is on the screen */

static void flush(void);                /* ("what is drawn", below) */
static u16 lists_init(void);
struct op;
static void meter_op(const struct op *o);

u8 *sg_drawn(void) { return page[drawn]; }
u8 *sg_other(void) { return page[drawn ^ 1]; }

u8 *sg_swap(void)
{
    drawn ^= 1;
    return page[drawn];
}

/* A rectangle of a page to the screen, whole bytes (the screen is a copy
 * of the page, so the pixels beside it are the same already), with the
 * pointer out of the way. */
static void to_screen(const u8 *base, s16 left, s16 top, s16 right, s16 bottom)
{
    u16 at, n;

    if (left < 0) left = 0;
    if (top < 0) top = 0;
    if (right > WIDTH - 1) right = WIDTH - 1;
    if (bottom > GR_LINES - 1) bottom = GR_LINES - 1;
    if (left > right || top > bottom)
        return;
    at = (u16)top * GR_LINE_BYTES + ((u16)left >> 1);
    n = ((u16)right >> 1) - ((u16)left >> 1) + 1;
    if (pointer_on)
        qd_shield(top, left & ~1, bottom + 1, (right | 1) + 1);
    cine_copy_rows(gr_screen + at, base + at, n, (u16)(bottom - top + 1));
    if (pointer_on)
        qd_unshield();
}

/* ---- what has changed ----
 *
 * Copying a page to the screen is the dearest thing there is here (seven
 * frames of a 2.8 MHz machine for a whole one; the ST only says which
 * page to show), so no more of it is copied than may be different. The
 * screen is the showing page; `unequal` is where the two pages may not be
 * the same, a few rectangles (left and right even, right and bottom past
 * the end): everything drawn on either is added to it, and when the
 * hidden page is shown it is that much of it the screen is given. To
 * keep it from only ever growing, what of it is not known to be new is
 * looked at then, the two pages side by side, and only what really
 * differs stays ("settle", below). */
#define REG_MOST 6
struct region {
    u16 n;
    s16 r[REG_MOST * 4];
};
static struct region unequal, dirty, was;
static struct region redrawn;           /* what of the hidden page has been drawn again for this picture */
static u8 screen_stale = 1;             /* the screen has not been given a whole page yet */

static void region_add(struct region *g, s16 x0, s16 y0, s16 x1, s16 y1)
{
    s16 *r, *last;
    u16 i, best = 0;
    s16 grow, least = 0x7FFF, w, h;

    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > WIDTH) x1 = WIDTH;
    if (y1 > GR_LINES) y1 = GR_LINES;
    x0 &= ~1;
    x1 = (x1 + 1) & ~1;
    if (x0 >= x1 || y0 >= y1)
        return;
    for (i = 0, r = g->r; i < g->n; i++, r += 4)        /* inside one it has */
        if (x0 >= r[0] && y0 >= r[1] && x1 <= r[2] && y1 <= r[3])
            return;
    for (;;) {
        /* one with any that it touches, and the two as one from then on */
        for (i = 0, r = g->r; i < g->n; i++, r += 4)
            if (x0 <= r[2] && r[0] <= x1 && y0 <= r[3] && r[1] <= y1)
                break;
        if (i == g->n) {
            if (g->n < REG_MOST)
                break;
            /* no room for another: with the one that grows least for it */
            for (i = 0, r = g->r; i < g->n; i++, r += 4) {
                w = (x1 > r[2] ? x1 : r[2]) - (x0 < r[0] ? x0 : r[0]);
                h = (y1 > r[3] ? y1 : r[3]) - (y0 < r[1] ? y0 : r[1]);
                grow = w + h - (r[2] - r[0]) - (r[3] - r[1]);
                if (grow < least) {
                    least = grow;
                    best = i;
                }
            }
            r = g->r + 4 * best;
            least = 0x7FFF;
        }
        if (r[0] < x0) x0 = r[0];
        if (r[1] < y0) y0 = r[1];
        if (r[2] > x1) x1 = r[2];
        if (r[3] > y1) y1 = r[3];
        g->n--;
        last = g->r + 4 * g->n;
        r[0] = last[0];
        r[1] = last[1];
        r[2] = last[2];
        r[3] = last[3];
    }
    r = g->r + 4 * g->n;
    r[0] = x0;
    r[1] = y0;
    r[2] = x1;
    r[3] = y1;
    g->n++;
}

/* What a copy from one piece of memory to a page puts there depends on
 * what the memory had at the time. Every piece that is drawn on has a
 * number for each 32 lines of it that goes up when they are: a copy's
 * source is the same as last time if its number is. (A piece too many to
 * keep track of is never the same.) */
#define BASES 6
#define BANDS 7
static u8 *base_of[BASES];
static u32 serial[BASES * BANDS];
static u32 serial_now;
static u16 bases;

static u16 base_index(const u8 *base)
{
    u16 i;

    for (i = 0; i < bases; i++)
        if (base_of[i] == base)
            return i;
    if (bases < BASES) {
        base_of[bases] = (u8 *)base;
        return bases++;
    }
    return BASES;
}

static void bump(const u8 *base, s16 top, s16 bottom)
{
    u16 i = base_index(base), k, last;

    if (top < 0) top = 0;
    if (bottom > GR_LINES - 1) bottom = GR_LINES - 1;
    if (i == BASES || top > bottom)
        return;
    serial_now++;
    last = (u16)bottom >> 5;
    for (k = (u16)top >> 5; k <= last; k++)
        serial[i * BANDS + k] = serial_now;
}

static u32 serial_of(const u8 *base, s16 top, s16 bottom)
{
    u16 i = base_index(base), k, last;
    u32 most = 0;

    if (top < 0) top = 0;
    if (bottom > GR_LINES - 1) bottom = GR_LINES - 1;
    if (i == BASES || top > bottom)
        return ++serial_now;
    last = (u16)bottom >> 5;
    for (k = (u16)top >> 5; k <= last; k++)
        if (serial[i * BANDS + k] > most)
            most = serial[i * BANDS + k];
    return most;
}

/* ---- pixels ---- */

/* A rectangle of a page (all of it on the page) in one colour. */
static void fill_pixels(u8 *base, s16 left, s16 top, s16 right, s16 bottom, u16 colour)
{
    u8 c = (u8)(colour & 15), *p;
    u16 rows, y, first, last;

    rows = (u16)(bottom - top + 1);
    p = base + (u16)top * GR_LINE_BYTES;
    first = ((u16)left + 1) >> 1;       /* whole bytes: first to last */
    last = ((u16)right + 1) >> 1;
    if (last > first)
        cine_fill_rows(p + first, (u16)(c * 0x11), last - first, rows);
    if ((left & 1) || !(right & 1)) {   /* a half byte at an end */
        for (y = 0; y < rows; y++) {
            if (left & 1)
                p[(u16)left >> 1] = (u8)((p[(u16)left >> 1] & 0xF0) | c);
            if (!(right & 1))
                p[(u16)right >> 1] = (u8)((p[(u16)right >> 1] & 0x0F) | (c << 4));
            p += GR_LINE_BYTES;
        }
    }
}

static u8 pixel_at(const u8 *row, u16 x)
{
    return (x & 1) ? (u8)(row[x >> 1] & 15) : (u8)(row[x >> 1] >> 4);
}

static void set_pixel(u8 *row, u16 x, u8 c)
{
    u8 *p = row + (x >> 1);

    *p = (x & 1) ? (u8)((*p & 0xF0) | c) : (u8)((*p & 0x0F) | (c << 4));
}

/* The width GR_blitRect really copies (U.PRG text+0xe176). It works in
 * words of 16 pixels, shifting between source and destination, and does
 * as many words as the wider of the two spans: when the source starts
 * further into its word than the destination does and so spans a word
 * more, a whole word more is written, 16 pixels past the rectangle's
 * right edge. (The television's snow does it, half off the screen's left
 * edge, in the first scene.) Kept inside the page here. */
static u16 copied_width(s16 sx, s16 dx, u16 w)
{
    u16 s = (u16)sx & 15, d = (u16)dx & 15;

    if (w && s > d && ((s + w - 1) >> 4) > ((d + w - 1) >> 4))
        w += 16;
    if (sx >= 0 && (u16)sx + w > WIDTH)
        w = WIDTH - (u16)sx;
    if (dx >= 0 && (u16)dx + w > WIDTH)
        w = WIDTH - (u16)dx;
    return w;
}

/* w by h pixels from (sx, sy) of one page to (dx, dy) of another, all of
 * both on their pages. */
static void copy_pixels(const u8 *src, u16 sx, u16 sy, u16 w, u16 h, u8 *dst, u16 dx, u16 dy)
{
    const u8 *s;
    u8 *d;
    u16 y, x, m;

    s = src + sy * GR_LINE_BYTES;
    d = dst + dy * GR_LINE_BYTES;
    if (((sx ^ dx) & 1) && w >= 4) {
        /* half a byte apart (a message's box at an odd x, most often):
         * every byte of the page is half of one of the source's and half
         * of the next, but for a pixel by itself at an end */
        if (dx & 1) {                   /* the first, in a low half */
            for (y = 0; y < h; y++)
                set_pixel(d + y * GR_LINE_BYTES, dx, pixel_at(s + y * GR_LINE_BYTES, sx));
            m = (w - 1) >> 1;
            if (m)
                cine_nibble_rows(d + ((dx + 1) >> 1), s + (sx >> 1), m, h);
            m = (w - 1) & 1;
        } else {
            m = w >> 1;
            cine_nibble_rows(d + (dx >> 1), s + (sx >> 1), m, h);
            m = w & 1;
        }
        if (m)                          /* the last, in a high half */
            for (y = 0; y < h; y++)
                set_pixel(d + y * GR_LINE_BYTES, dx + w - 1, pixel_at(s + y * GR_LINE_BYTES, sx + w - 1));
        return;
    }
    if ((sx ^ dx) & 1) {                /* (a sliver: a pixel at a time) */
        for (y = 0; y < h; y++) {
            for (x = 0; x < w; x++)
                set_pixel(d, dx + x, pixel_at(s, sx + x));
            s += GR_LINE_BYTES;
            d += GR_LINE_BYTES;
        }
        return;
    }
    if (sx & 1) {                       /* the half byte before the whole ones */
        for (y = 0; y < h; y++)
            set_pixel(d + y * GR_LINE_BYTES, dx, pixel_at(s + y * GR_LINE_BYTES, sx));
        sx++;
        dx++;
        w--;
    }
    if (w & 1) {                        /* and the one after */
        for (y = 0; y < h; y++)
            set_pixel(d + y * GR_LINE_BYTES, dx + w - 1, pixel_at(s + y * GR_LINE_BYTES, sx + w - 1));
        w--;
    }
    if (w)
        cine_copy_rows(d + (dx >> 1), s + (sx >> 1), w >> 1, h);
}

/* The overlay: its pixels, then its mask, 32,000 bytes each; and its runs
 * (as a shape's: tools/u6/shapes.py). */
#define OVERLAY_RUNS 0x1000
static u8 *overlay, *overlay_runs;
static u8 overlay_has_runs;
static u16 overlay_gen;                 /* how many have been read */
/* Outside this rectangle every pixel of it is the picture's (from the
 * runs: a row's stretches that are not plain copies). */
static u8 hole_known;
static s16 hole_x0, hole_y0, hole_x1, hole_y1;

static void find_hole(u16 size)
{
    const u8 *p = overlay_runs, *end = overlay_runs + size;
    u16 row, s, e, at, kind, low = GR_LINE_BYTES, high = 0, top = GR_LINES, bottom = 0;

    hole_known = 0;
    for (row = 0; row < GR_LINES; row++) {
        at = 0;                         /* the row so far is plain copies up to here */
        for (;;) {
            if (p + 2 > end)
                return;
            s = p[0] | (u16)p[1] << 8;
            p += 2;
            if (s == 0)
                break;
            if (p + 2 > end)
                return;
            e = p[0] | (u16)p[1] << 8;
            p += 2;
            kind = s >> 8;
            s &= 0xFF;
            if (kind != 1 && s < at)
                at = s;
            if (s > at || kind != 1) {  /* a gap before it, or it goes through the mask */
                if (at < low) low = at;
                if ((kind == 1 ? s : e) > high) high = kind == 1 ? s : e;
                if (row < top) top = row;
                bottom = row + 1;
            }
            at = e;
        }
        if (at < GR_LINE_BYTES) {       /* and the rest of the row */
            if (at < low) low = at;
            high = GR_LINE_BYTES;
            if (row < top) top = row;
            bottom = row + 1;
        }
    }
    if (low < high && top < bottom) {
        hole_x0 = (s16)(low * 2);
        hole_x1 = (s16)(high * 2);
        hole_y0 = (s16)top;
        hole_y1 = (s16)bottom;
        hole_known = 1;
    }
}

u16 sg_overlay_load(const char *name)
{
    char path[32];
    u8 head[8];
    u32 n = 0;
    u16 size = 0;
    int fd;

    flush();                            /* (what is still to be drawn with the one it has) */
    overlay_gen++;
    hole_known = 0;
    if (!overlay)
        overlay = (u8 *)far_alloc_dirty(2UL * GR_PAGE_BYTES);
    if (!overlay || pf_data_path(name, path, sizeof path) != 0)
        return 0;
    fd = pf_open(path, PF_READ);
    if (fd < 0)
        return 0;
    overlay_has_runs = 0;
    if (pf_read(fd, head, 8UL) == 8 && head[0] == 'U' && head[1] == '6')
        n = pf_read(fd, overlay, 2UL * GR_PAGE_BYTES);
    if (n == 2UL * GR_PAGE_BYTES && pf_read(fd, &size, 2UL) == 2 && size && size <= OVERLAY_RUNS) {
        if (!overlay_runs)
            overlay_runs = (u8 *)far_alloc((u32)OVERLAY_RUNS);
        overlay_has_runs = overlay_runs && pf_read(fd, overlay_runs, (u32)size) == size;
        if (overlay_has_runs)
            find_hole(size);
    }
    pf_close(fd);
    return n == 2UL * GR_PAGE_BYTES;
}

/* ---- colours ---- */

static u16 colours[16];

void sg_wait_frame(void)
{
    u32 tick = 0, now = 0;

    mt_get_tick(&tick);
    do {
        mt_get_tick(&now);
    } while (now == tick);
}

void sg_palette(const u16 *c)
{
    u16 i;

    for (i = 0; i < 16; i++)
        colours[i] = c[i] & 0x0FFF;
    video_set_palette(colours);
}

/* PAL_fadeInStep, U.PRG text+0xed16, a frame each: every channel is the
 * colour's less a level that goes from 15 down to 0, and not below 0. */
void sg_fade_in(const u16 *c)
{
    u16 level, i, v, r, g, b;

    for (level = 15; level != 0xFFFF; level--) {
        for (i = 0; i < 16; i++) {
            v = c[i];
            r = (v >> 8) & 15;
            g = (v >> 4) & 15;
            b = v & 15;
            r = r > level ? r - level : 0;
            g = g > level ? g - level : 0;
            b = b > level ? b - level : 0;
            colours[i] = (r << 8) | (g << 4) | b;
        }
        sg_wait_frame();
        video_set_palette(colours);
    }
}

/* PAL_fadeOutStep, text+0xedb2: 18 frames, each showing the colours and
 * then taking one from every channel that has any. */
void sg_fade_out(const u16 *c)
{
    u16 step, i, v;

    for (i = 0; i < 16; i++)
        colours[i] = c[i] & 0x0FFF;
    for (step = 0; step < 18; step++) {
        sg_wait_frame();
        video_set_palette(colours);
        for (i = 0; i < 16; i++) {
            v = colours[i];
            if (v & 0x00F) v -= 0x001;
            if (v & 0x0F0) v -= 0x010;
            if (v & 0xF00) v -= 0x100;
            colours[i] = v;
        }
    }
    video_set_palette(colours);         /* (what the screen has: black) */
}

/* ---- shapes ---- */

struct shape {                          /* the file's table, 16 bytes a shape; at: its pixels in memory */
    s16 x0, y0;
    u16 width, height, rb, flags;
    u8 *at;
};

/* A slot's shapes lie in blocks of a bank each, one after another, a
 * shape whole in one block; the blocks are taken as they are needed and
 * kept for the next library in the slot. */
#define BLOCKS 10
#define BLOCK_BYTES 0x10000UL
static struct shape shapes0[200], shapes1[24], shapes2[8];
static const u16 slot_room[SG_SLOTS] = { 200, 24, 8 };

/* (not an array of the three: fcc loses the struct's size on the way from
 * an array of pointers to pointer arithmetic) */
static struct shape *shapes_of(u16 slot)
{
    if (slot == 0)
        return shapes0;
    return slot == 1 ? shapes1 : shapes2;
}

static u16 slot_count[SG_SLOTS];
static u16 slot_gen[SG_SLOTS];          /* how many libraries the slot has had */
static u8 *block[SG_SLOTS][BLOCKS];
static u16 slot_block[SG_SLOTS];        /* the block being filled, and how full */
static u32 slot_used[SG_SLOTS];

/* size bytes of a slot's memory, or 0 if it has no more. */
static u8 *slot_memory(u16 slot, u32 size)
{
    u16 b = slot_block[slot];
    u8 *p;

    if (size > BLOCK_BYTES)
        return 0;
    if (slot_used[slot] + size > BLOCK_BYTES) {
        b++;
        if (b >= BLOCKS)
            return 0;
        slot_block[slot] = b;
        slot_used[slot] = 0;
    }
    if (!block[slot][b])
        block[slot][b] = (u8 *)far_alloc_dirty(BLOCK_BYTES);   /* (all of it is written before it is read) */
    if (!block[slot][b])
        return 0;
    p = block[slot][b] + (u16)slot_used[slot];
    slot_used[slot] += size;
    return p;
}

/* What else is kept of a shape: its runs (tools/u6/shapes.py run_table:
 * which stretches of each row are copied and which go through the mask;
 * a big shape with a mask has them), and the shape as it lies at an odd
 * x: each row a byte longer, everything half a byte to the right, its
 * pixels and then its mask. That is made the first time the shape is
 * drawn at an odd x and kept with the library (a shape without a mask
 * gets one here, for the two half bytes at its ends), so that drawing
 * there is the same whole-byte work as anywhere. */
struct extra {
    u8 *odd;
    u8 *runs;
};
static struct extra extra0[200], extra1[24], extra2[8];

static struct extra *extra_of(u16 slot)
{
    if (slot == 0)
        return extra0;
    return slot == 1 ? extra1 : extra2;
}

static u8 *odd_make(u16 slot, struct extra *ex, const struct shape *sh)
{
    u16 rb = sh->rb, h = sh->height, wide = rb + 1, r;
    u8 *p = slot_memory(slot, (u32)wide * h * 2), *m;

    if (!p)
        return 0;                       /* (no memory: the row-at-a-time way, below) */
    cine_shift_rows(p, sh->at, rb, h);
    m = p + wide * h;
    if (sh->flags & 1) {
        cine_fill_rows(m, 0xFF, wide * h, 1);
        for (r = 0; r < h; r++) {
            m[r * wide] = 0x0F;
            m[r * wide + rb] = 0xF0;
        }
    } else {
        cine_shift_rows(m, sh->at + rb * h, rb, h);
    }
    ex->odd = p;
    return p;
}

u16 sg_load(u16 slot, const char *name)
{
    static u8 more[200 * 6];            /* the file's second table: where each shape's runs are, and how long */
    char path[32];
    struct shape *sh;
    struct extra *ex;
    u16 count = 0, i, n;
    u32 size, file_at;
    int fd;

    if (slot >= SG_SLOTS)
        return 0;
    flush();                            /* (what is still to be drawn from the one it has) */
    slot_gen[slot]++;
    slot_count[slot] = 0;
    slot_block[slot] = 0;
    slot_used[slot] = 0;
    if (pf_data_path(name, path, sizeof path) != 0)
        return 0;
    fd = pf_open(path, PF_READ);
    if (fd < 0)
        return 0;
    sh = shapes_of(slot);
    ex = extra_of(slot);
    if (pf_read(fd, &count, 2UL) != 2 || count > slot_room[slot]
        || pf_read(fd, sh, (u32)count * 16) != (u32)count * 16
        || pf_read(fd, more, (u32)count * 6) != (u32)count * 6) {
        dbg_log("%s: its %u shapes cannot be read into slot %u", name, count, slot);
        count = 0;
    }
    for (i = 0; i < count; i++) {
        ex[i].odd = 0;
        ex[i].runs = 0;
        file_at = (u32)sh[i].at;        /* (the file has the place in itself there) */
        size = (u32)sh[i].rb * sh[i].height;
        if (!(sh[i].flags & 1))
            size *= 2;
        sh[i].at = slot_memory(slot, size);
        if (!sh[i].at)
            break;
        if (pf_seek(fd, (long)file_at, PF_SEEK_SET) != 0 || pf_read(fd, sh[i].at, size) != size)
            break;
        n = more[i * 6 + 4] | (u16)more[i * 6 + 5] << 8;
        if (n) {                        /* its runs follow it (without them it is drawn all the same) */
            ex[i].runs = slot_memory(slot, (u32)n);
            if (ex[i].runs && pf_read(fd, ex[i].runs, (u32)n) != n)
                break;
        }
    }
    pf_close(fd);
    if (i != count) {
        dbg_log("%s: shape %u of %u could not be had", name, i, count);
        return 0;
    }
    slot_count[slot] = count;
    return count;
}

/* One row of a shape for an odd x, or cut at a half byte: n bytes as the
 * page has them from its byte `first` on, pixels and mask, of the shape's
 * pixels a to b - 1 (which lie at x + a and on). */
static u8 row_pix[GR_LINE_BYTES + 2], row_msk[GR_LINE_BYTES + 2];

static void build_row(const u8 *pix, const u8 *msk, u16 rb, s16 x, u16 a, u16 b, u16 first, u16 n)
{
    u16 j, i;
    s16 q;
    u8 p, m, lo, hi;

    if (x & 1) {
        /* page byte j is the low half of shape byte q and the high half
         * of shape byte q + 1, q = j - (x + 1) / 2 */
        q = (s16)first - ((x + 1) >> 1);
        for (j = 0; j < n; j++, q++) {
            lo = hi = 0;
            p = m = 0;
            if (q >= 0 && (u16)q < rb) {
                p = (u8)(pix[q] << 4);
                m = msk ? (u8)(msk[q] << 4) : 0xF0;
            }
            if (q + 1 >= 0 && (u16)(q + 1) < rb) {
                p |= (u8)(pix[q + 1] >> 4);
                m |= msk ? (u8)(msk[q + 1] >> 4) : 0x0F;
            }
            row_pix[j] = p;
            row_msk[j] = m;
        }
    } else {
        q = (s16)first - (x >> 1);
        for (j = 0; j < n; j++, q++) {
            if (q >= 0 && (u16)q < rb) {
                row_pix[j] = pix[q];
                row_msk[j] = msk ? msk[q] : 0xFF;
            } else {
                row_pix[j] = row_msk[j] = 0;
            }
        }
    }
    /* nothing outside a to b - 1 */
    i = (u16)(x + (s16)a);              /* the first pixel's place on the page */
    if (i & 1) {
        row_msk[0] &= 0x0F;
        row_pix[0] &= 0x0F;             /* (the pixels are 0 where the mask is: cine_span counts on it) */
    }
    i = (u16)(x + (s16)b);              /* one past the last */
    if (i & 1) {
        row_msk[n - 1] &= 0xF0;
        row_pix[n - 1] &= 0xF0;
    }
}

/* ---- what is drawn ----
 *
 * The ST's program draws every picture whole, back to front, on the page
 * that does not show, and then shows it. Most of a picture is what that
 * page had two pictures ago. So what is drawn on the hidden page is not
 * drawn at once but noted, an "op" each: a shape, a rectangle of colour,
 * a copy from other memory, the overlay. When the page is to be shown
 * (or read, or drawn on in some other way) the list is set beside the
 * one the page was last drawn from. An op that is in both, in the same
 * order, puts the same pixels where they already are; so only the
 * rectangles of the ops that are in one list and not the other are drawn
 * again, everything in the list that touches them, in order. The page is
 * then just what drawing it all would have made it, and those rectangles
 * are all of it that the screen need be given.
 *
 * (Each op writes pixels that depend on nothing but itself, which is why
 * doing a list twice is doing it once. What is not like that - text, a
 * copy within the page - is drawn at once, and the page's list no longer
 * says what is on it: the next one is drawn whole.) */
#define OP_DRAW    1
#define OP_FILL    2
#define OP_COPY    3
#define OP_OVERLAY 4
struct op {
    u16 kind;                           /* and, the high byte, a shape's slot or a rectangle's colour */
    u16 n;                              /* the shape; the overlay's bytes left out */
    s16 x, y;                           /* the shape's corner on the page; a copy's source less its place */
    u16 gen;                            /* which library, or overlay, of those read */
    u16 pad;
    u32 serial;                         /* a copy: its source's number when it was asked for */
    u8 *src;                            /* and its source */
    s16 x0, y0, x1, y1;                 /* what of the page it draws on (x1, y1 past the end) */
};
#ifdef STAGE_STATS
#define STATS_OP(o) do { stats_op(o); if (metering) meter_op(o); } while (0)
#else
#define STATS_OP(o) do { if (metering) meter_op(o); } while (0)
#endif
#define OP_WORDS 14
#define OPS 256
#define LIST_SHORT 24

static struct op *list0, *list1, *list2;
static u8 list_cur = 2, list_old[2] = { 0, 1 };  /* which is this picture's, and each page's last */
static u16 old_n[2];
static u8 old_ok[2];                    /* the page is what its list made it */
static u16 cur_n, cur_done;             /* this picture's ops, and how many are on the page already */
static u8 cur_bad;                      /* the hidden page has been drawn on past the list */
static u8 cur_copies;                   /* a copy is waiting in the list */
static u8 retained;
static struct op scratch;               /* an op that is drawn at once */

#ifdef STAGE_STATS
/* For each step of a test's script: pages shown, of them drawn whole (no
 * list to go by), ops, and how much was drawn again and how much given to
 * the screen, in units of 256 pixels. */
static u16 st_flips, st_whole, st_ops, st_drawn, st_shown, st_compared;
/* and what was asked for, as the ST would have drawn it: shapes, copies
 * and fills, how many and how much (units of 64 pixels); overlays */
static u16 st_n[8];
static u32 st_a[8];

/* (shapes four ways: 1 through a mask and not at a multiple of 16 pixels,
 * 5 the same at one, 6 and 7 the two with no mask) */
static void stats_op(const struct op *o)
{
    u16 k = o->kind & 0xFF;
    const struct shape *sh;

    if (k == OP_DRAW) {
        sh = shapes_of(o->kind >> 8);
        sh += o->n;
        if (!(o->x & 15))
            k = 5;
        if (sh->flags & 1)
            k = k == 5 ? 7 : 6;
    }
    st_n[k]++;
    st_a[k] += ((u32)(u16)(o->x1 - o->x0) * (u16)(o->y1 - o->y0)) >> 6;
}

static u16 area_of(const struct region *g)
{
    u16 k, sum = 0;
    const s16 *r;

    for (k = 0, r = g->r; k < g->n; k++, r += 4)
        sum += (u16)(((u32)(u16)(r[2] - r[0]) * (u16)(r[3] - r[1])) >> 8);
    return sum;
}

static void stats_step(u16 step)
{
    u16 k;

    /* (how much: in units of 1,024 pixels) */
    dbg_log("s%u f%u w%u d%u s%u c%u D%u/%u A%u/%u O%u/%u P%u/%u C%u/%u F%u/%u V%u", step, st_flips,
            st_whole, st_drawn, st_shown, st_compared,
            st_n[1], (u16)(st_a[1] >> 4), st_n[5], (u16)(st_a[5] >> 4), st_n[6], (u16)(st_a[6] >> 4),
            st_n[7], (u16)(st_a[7] >> 4), st_n[OP_COPY], (u16)(st_a[OP_COPY] >> 4), st_n[OP_FILL],
            (u16)(st_a[OP_FILL] >> 4), st_n[OP_OVERLAY]);
    st_flips = st_whole = st_ops = st_drawn = st_shown = st_compared = 0;
    for (k = 0; k < 8; k++) {
        st_n[k] = 0;
        st_a[k] = 0;
    }
}
#endif

/* ---- the ST's pace ----
 *
 * The ST program draws as fast as it can and that is how fast its scenes
 * go: two to ten pictures a second. An accelerated IIGS is several times
 * quicker than that, and with the list above even a plain one is where
 * little changes. So each picture is shown no sooner after the last than
 * the ST would have taken to draw it, by a reckoning fitted to the
 * original (tools/oracle/st_intro.py --timing over 56 loops of the three
 * scene scripts, within a tenth as a rule): for a picture 2.7 sixtieths
 * of a second; for a shape 0.054 and, for each 1,024 pixels of it, 0.30
 * if it is not at a multiple of 16 pixels across (the ST shifts it then)
 * and 0.05 if it is; for 1,024 pixels copied 0.02 and filled 0.05; for
 * the overlay 3.6. `meter` is the sum for the picture being drawn, in
 * 256ths of a sixtieth. A test does without (sg_pace). */
#define METER_FLIP    686
#define METER_SHAPE   14
#define METER_OVERLAY 909
static u16 meter;
static u8 metering;

void sg_pace(u16 on) { metering = (u8)on; }

void sg_cost(u16 n)
{
    if (meter > 0xFFFF - n)
        meter = 0xFFFF;
    else
        meter += n;
}

static void meter_op(const struct op *o)
{
    u16 w = (u16)(o->x1 - o->x0), h = (u16)(o->y1 - o->y0), a = 0, kind = o->kind & 0xFF;

    if (kind == OP_OVERLAY) {
        sg_cost(METER_OVERLAY);
        return;
    }
    if (w >= 16 && h >= 8)
        a = ((w >> 1) * (h >> 1)) >> 4;                 /* 64 pixels each */
    if (kind == OP_DRAW)
        a = ((o->x & 15) ? (a << 2) + (a >> 1) + (a >> 2) : (a >> 1) + (a >> 2)) + METER_SHAPE;
    else if (kind == OP_COPY)
        a = (a >> 2) + (a >> 4);
    else
        a = (a >> 1) + (a >> 2);
    sg_cost(a);
}

static struct op *list(u16 i)
{
    if (i == 0)
        return list0;
    return i == 1 ? list1 : list2;
}

static u16 lists_init(void)
{
    list0 = (struct op *)far_alloc((u32)OPS * sizeof(struct op));
    list1 = (struct op *)far_alloc((u32)OPS * sizeof(struct op));
    list2 = (struct op *)far_alloc((u32)OPS * sizeof(struct op));
    return list0 != 0 && list1 != 0 && list2 != 0;
}

void sg_retain(u16 on)
{
    if (!on)
        flush();
    retained = on && list0 && list1 && list2;
}

/* Where the next thing drawn on a page is written down: in the list, if
 * the page is the hidden one; else in `scratch`, to be drawn at once. */
static struct op *op_for(const u8 *base)
{
    struct op *o;

    if (!retained || base != page[showing ^ 1])
        return &scratch;
    if (cur_n == OPS) {                 /* no room: what there is goes on the page, and is forgotten */
        flush();
        cur_n = cur_done = 0;
        cur_bad = 1;
    }
    o = list(list_cur);
    o += cur_n;
    return o;
}

static void blit_draw(u8 *base, const struct op *o, s16 x0, s16 y0, s16 x1, s16 y1)
{
    u16 slot = o->kind >> 8;
    const struct shape *sh = shapes_of(slot);
    struct extra *ex = extra_of(slot);
    const u8 *pix, *msk, *odd;
    u8 *dst;
    s16 x = o->x;
    /* the shape's pixels a to b - 1 of its rows row0 on, h of them */
    u16 a = (u16)(x0 - x), b = (u16)(x1 - x), row0 = (u16)(y0 - o->y), h = (u16)(y1 - y0);
    u16 first, bytes, r, wide, from;

    sh += o->n;
    ex += o->n;
    first = (u16)x0 >> 1;
    dst = base + (u16)y0 * GR_LINE_BYTES + first;
    if (x & 1) {
        /* its copy for an odd x, drawn a pixel to the left of where it
         * is asked for: whole bytes, whatever is cut off */
        odd = ex->odd;
        wide = sh->rb + 1;
        from = (a + 1) >> 1;
        if (!odd)
            odd = odd_make(slot, ex, sh);
        if (odd) {
            bytes = (b >> 1) - from + 1;
            pix = odd + row0 * wide + from;
            msk = odd + (sh->height + row0) * wide + from;
            if (ex->runs || ((sh->flags & 1) && sh->rb >= 12))
                cine_runs(dst, pix, msk, ex->runs, h, wide, from, from + bytes, 1, row0, sh->rb);
            else
                cine_span(dst, pix, msk, bytes, h, wide);
            return;
        }
    }
    pix = sh->at + row0 * sh->rb;
    msk = (sh->flags & 1) ? (const u8 *)0 : sh->at + (sh->height + row0) * sh->rb;
    bytes = ((u16)(x1 - 1) >> 1) - first + 1;
    if (!(x & 1) && !(a & 1) && (!(b & 1) || b == sh->width)) {
        /* whole bytes of the shape as they are (a last half byte past an
         * odd width has no mask): by its runs if it has them */
        from = a >> 1;
        if (msk && ex->runs)
            cine_runs(dst, pix + from, msk + from, ex->runs, h, sh->rb, from, from + bytes, 0, row0, sh->rb);
        else
            cine_span(dst, pix + from, msk ? msk + from : msk, bytes, h, sh->rb);
    } else {
        for (r = 0; r < h; r++) {
            build_row(pix, msk, sh->rb, x, a, b, first, bytes);
            cine_span(dst, row_pix, row_msk, bytes, 1, 0);
            pix += sh->rb;
            if (msk)
                msk += sh->rb;
            dst += GR_LINE_BYTES;
        }
    }
}

static void blit_overlay(u8 *base, u16 off, s16 x0, s16 y0, s16 x1, s16 y1)
{
    u16 at = (u16)y0 * GR_LINE_BYTES + ((u16)x0 >> 1);
    u16 first = off + ((u16)x0 >> 1), end = off + ((u16)(x1 + 1) >> 1), rows = (u16)(y1 - y0);
    const u8 *pix = overlay + (u16)y0 * GR_LINE_BYTES + first;

    if (overlay_has_runs)
        cine_runs(base + at, pix, pix + GR_PAGE_BYTES, overlay_runs, rows, GR_LINE_BYTES, first, end, 0,
                  (u16)y0, GR_LINE_BYTES);
    else
        cine_span(base + at, pix, pix + GR_PAGE_BYTES, end - first, rows, GR_LINE_BYTES);
}

/* As much of an op as lies in a rectangle, onto the page. */
static void blit(u8 *base, const struct op *o, s16 x0, s16 y0, s16 x1, s16 y1)
{
    if (x0 < o->x0) x0 = o->x0;
    if (y0 < o->y0) y0 = o->y0;
    if (x1 > o->x1) x1 = o->x1;
    if (y1 > o->y1) y1 = o->y1;
    if (x0 >= x1 || y0 >= y1)
        return;
    switch (o->kind & 0xFF) {
    case OP_DRAW:
        blit_draw(base, o, x0, y0, x1, y1);
        break;
    case OP_FILL:
        fill_pixels(base, x0, y0, x1 - 1, y1 - 1, o->kind >> 8);
        break;
    case OP_COPY:
        copy_pixels(o->src, (u16)(x0 + o->x), (u16)(y0 + o->y), (u16)(x1 - x0), (u16)(y1 - y0), base,
                    (u16)x0, (u16)y0);
        break;
    case OP_OVERLAY:
        blit_overlay(base, o->n, x0, y0, x1, y1);
        break;
    }
}

#define same(p, q) cine_same((p), (q), OP_WORDS)

/* An op's rectangle into `dirty`: its own while they are few; after that
 * they are many small things all over (rain), and what they span is as
 * good, and quicker to have. */
#define APART 10
static u16 apart;
static s16 span_x0, span_y0, span_x1, span_y1;

static void dirty_add(const struct op *o)
{
    if (o->x1 <= o->x0)
        return;
    if (apart < APART) {
        apart++;
        region_add(&dirty, o->x0, o->y0, o->x1, o->y1);
        return;
    }
    if (o->x0 < span_x0) span_x0 = o->x0;
    if (o->y0 < span_y0) span_y0 = o->y0;
    if (o->x1 > span_x1) span_x1 = o->x1;
    if (o->y1 > span_y1) span_y1 = o->y1;
}

/* What the whole overlay will cover is not drawn under it: the ops before
 * it (that are not on the page yet) are cut down to its hole. */
static void occlude(void)
{
    struct op *first = list(list_cur), *o;
    u16 i, m = cur_n;

    if (!hole_known)
        return;
    o = first + cur_n;
    for (i = cur_n; i > cur_done; ) {
        i--;
        o--;
        if (o->kind == OP_OVERLAY && o->n == 0) {
            m = i;
            break;
        }
    }
    if (m == cur_n)
        return;
    for (i = cur_done, o = first + cur_done; i < m; i++, o++) {
        if (o->x0 < hole_x0) o->x0 = hole_x0;
        if (o->y0 < hole_y0) o->y0 = hole_y0;
        if (o->x1 > hole_x1) o->x1 = hole_x1;
        if (o->y1 > hole_y1) o->y1 = hole_y1;
        if (o->x0 >= o->x1 || o->y0 >= o->y1)
            o->x1 = o->x0;              /* (none of it shows) */
    }
}

/* `dirty`: the rectangles of the ops that two lists do not have in
 * common. The lists are the same at their starts and their ends as a
 * rule, and what is between is taken one for one. */
static void diff(struct op *a, u16 an, struct op *b, u16 bn)
{
    struct op *p, *q;
    u16 pre = 0, suf = 0, i;

    dirty.n = 0;
    apart = 0;
    span_x0 = WIDTH;
    span_y0 = GR_LINES;
    span_x1 = span_y1 = 0;
    p = a;
    q = b;
    while (pre < an && pre < bn && same(p, q)) {
        pre++;
        p++;
        q++;
    }
    p = a + an;
    q = b + bn;
    while (suf < an - pre && suf < bn - pre) {
        p--;
        q--;
        if (!same(p, q))
            break;
        suf++;
    }
    an -= suf;
    bn -= suf;
    p = a + pre;
    q = b + pre;
    for (i = pre; i < an || i < bn; i++, p++, q++) {
        if (i < an && i < bn && same(p, q))
            continue;
        if (i < an)
            dirty_add(p);
        if (i < bn)
            dirty_add(q);
    }
    region_add(&dirty, span_x0, span_y0, span_x1, span_y1);
}

/* A quarter of a rectangle's width by a quarter of its height. */
static u16 size_of(const s16 *r)
{
    return ((u16)(r[2] - r[0]) >> 2) * ((u16)(r[3] - r[1]) >> 2);
}

/* `dirty` as one rectangle, if its rectangles fill most of what they
 * span: once through the list is less work than once for each. */
static void dirty_gather(void)
{
    s16 box[4];
    s16 *r;
    u16 k, sum = 0;

    if (dirty.n < 2)
        return;
    box[0] = WIDTH; box[1] = GR_LINES; box[2] = box[3] = 0;
    for (k = 0, r = dirty.r; k < dirty.n; k++, r += 4) {
        sum += size_of(r);
        if (r[0] < box[0]) box[0] = r[0];
        if (r[1] < box[1]) box[1] = r[1];
        if (r[2] > box[2]) box[2] = r[2];
        if (r[3] > box[3]) box[3] = r[3];
    }
    if (sum >= size_of(box) / 2) {
        dirty.n = 0;
        region_add(&dirty, box[0], box[1], box[2], box[3]);
    }
}


/* The ops that are not on the hidden page yet, onto it. */
static void flush(void)
{
    u16 p_i = showing ^ 1, i, k;
    struct op *first, *o;
    u8 *base = page[p_i];
    s16 x0, y0, x1, y1;
    s16 *r;

    if (cur_done == cur_n)
        return;
    first = list(list_cur);
    occlude();
    if (cur_done == 0 && old_ok[p_i] && !cur_bad) {
        diff(first, cur_n, list(list_old[p_i]), old_n[p_i]);
        dirty_gather();
        for (k = 0, r = dirty.r; k < dirty.n; k++, r += 4)
            for (i = 0, o = first; i < cur_n; i++, o++)
                blit(base, o, r[0], r[1], r[2], r[3]);
    } else {
        /* nothing to go by: each of them, all of it */
        x0 = WIDTH; y0 = GR_LINES; x1 = y1 = 0;
        for (i = cur_done, o = first + cur_done; i < cur_n; i++, o++) {
            if (o->x1 <= o->x0)
                continue;
            blit(base, o, o->x0, o->y0, o->x1, o->y1);
            if (o->x0 < x0) x0 = o->x0;
            if (o->y0 < y0) y0 = o->y0;
            if (o->x1 > x1) x1 = o->x1;
            if (o->y1 > y1) y1 = o->y1;
        }
        dirty.n = 0;
        region_add(&dirty, x0, y0, x1, y1);
    }
#ifdef STAGE_STATS
    st_ops += cur_n - cur_done;
    st_drawn += area_of(&dirty);
    if (!(cur_done == 0 && old_ok[p_i] && !cur_bad))
        st_whole++;
#endif
    for (k = 0, r = dirty.r; k < dirty.n; k++, r += 4) {
        region_add(&unequal, r[0], r[1], r[2], r[3]);
        region_add(&redrawn, r[0], r[1], r[2], r[3]);
        bump(base, r[1], r[3] - 1);
    }
    cur_done = cur_n;
    cur_copies = 0;
}

/* A page (or other memory) is about to be drawn on, lines top to bottom,
 * and not by way of the list: what waits in the list goes first if this
 * could change what it draws. */
static void writing(const u8 *base, s16 top, s16 bottom)
{
    if (cur_done != cur_n && (cur_copies || base == page[showing ^ 1]))
        flush();
    bump(base, top, bottom);
}

void sg_writing(u8 *base, s16 top, s16 bottom) { writing(base, top, bottom); }

/* ...and has been, in this rectangle. */
void sg_touched(u8 *base, s16 left, s16 top, s16 right, s16 bottom)
{
    u16 hidden = showing ^ 1;

    if (base == page[showing]) {
        to_screen(base, left, top, right, bottom);
        old_ok[showing] = 0;
    } else if (base == page[hidden]) {
        old_ok[hidden] = 0;
        cur_bad = 1;
    } else {
        return;
    }
    region_add(&unequal, left, top, right + 1, bottom + 1);
}

u16 sg_init(void)
{
    page[0] = (u8 *)far_alloc((u32)GR_PAGE_BYTES);
    page[1] = (u8 *)far_alloc((u32)GR_PAGE_BYTES);
    drawn = 1;
    showing = 0;
    if (!page[0] || !page[1])
        return 0;
    base_index(page[0]);
    base_index(page[1]);
    retained = (u8)lists_init();
    return 1;
}

static const u16 *palette_next;
static u32 flipped;                     /* when a page was last shown */

void sg_palette_next(const u16 *c) { palette_next = c; }

/* Where the two pages are not the same in a rectangle (whole bytes),
 * added to a region. */
static void differing(struct region *g, s16 x0, s16 y0, s16 x1, s16 y1)
{
    u16 box[4], at;
    s16 y, y2;

    if (x0 >= x1 || y0 >= y1)
        return;
#ifdef STAGE_STATS
    st_compared += (u16)(((u32)(u16)(x1 - x0) * (u16)(y1 - y0)) >> 8);
#endif
    for (y = y0; y < y1; y = y2) {      /* (in bands: two far corners are not one big rectangle) */
        y2 = y + 40;
        if (y2 > y1)
            y2 = y1;
        at = (u16)y * GR_LINE_BYTES + ((u16)x0 >> 1);
        if (cine_differ(page[0] + at, page[1] + at, (u16)(x1 - x0) >> 1, (u16)(y2 - y), box))
            region_add(g, x0 + (s16)(2 * box[0]), y + (s16)box[1], x0 + (s16)(2 * box[2]), y + (s16)box[3]);
    }
}

/* The hidden page is about to be shown. `dirty` is where its list and the
 * other page's say they differ (nothing, if either has none): that is
 * taken as it is. The rest of `unequal` is what was drawn on one page a
 * while ago, and usually on the other since: the pages are compared
 * there, and what is the same is `unequal` no longer. */
static void settle(void)
{
    s16 *u, *x, *best;
    u16 i, k;
    s16 w, h, most, top, bottom;

    was = unequal;
    unequal = dirty;
    for (i = 0, u = was.r; i < was.n; i++, u += 4) {
        best = 0;
        most = 0;
        for (k = 0, x = dirty.r; k < dirty.n; k++, x += 4) {
            if (u[0] >= x[0] && u[1] >= x[1] && u[2] <= x[2] && u[3] <= x[3])
                break;                  /* all of it is in one of those */
            w = (u[2] < x[2] ? u[2] : x[2]) - (u[0] > x[0] ? u[0] : x[0]);
            h = (u[3] < x[3] ? u[3] : x[3]) - (u[1] > x[1] ? u[1] : x[1]);
            if (w > 0 && h > 0 && w + h > most) {
                most = w + h;
                best = x;
            }
        }
        if (k < dirty.n)
            continue;
        if (!best) {
            differing(&unequal, u[0], u[1], u[2], u[3]);
            continue;
        }
        /* what of it is outside the one it shares most with: above, below,
         * left and right */
        top = u[1];
        bottom = u[3];
        if (best[1] > top) {
            differing(&unequal, u[0], top, u[2], best[1]);
            top = best[1];
        }
        if (best[3] < bottom) {
            differing(&unequal, u[0], best[3], u[2], bottom);
            bottom = best[3];
        }
        if (best[0] > u[0])
            differing(&unequal, u[0], top, best[0], bottom);
        if (best[2] < u[2])
            differing(&unequal, best[2], top, u[2], bottom);
    }
}

u8 *sg_flip(void)
{
    u16 p_i = drawn, i, need;
    s16 *r;
    u8 t;
    u32 now = 0;

    flush();
    if (palette_next) {                 /* (GR_showPage: the palette first) */
        sg_palette(palette_next);
        palette_next = 0;
    }
    if (p_i != showing) {
        /* this picture's list is what the page is drawn from now */
        if (cur_bad) {
            old_ok[p_i] = 0;
        } else if (cur_n) {
            t = list_old[p_i];
            list_old[p_i] = list_cur;
            list_cur = t;
            old_n[p_i] = cur_n;
            old_ok[p_i] = 1;
        }
        cur_n = cur_done = 0;
        cur_bad = 0;
        /* where the two pages differ for sure: by their lists, if they
         * are short; else what has just been drawn again will do */
        if (old_ok[p_i] && old_ok[showing] && old_n[p_i] <= LIST_SHORT && old_n[showing] <= LIST_SHORT)
            diff(list(list_old[p_i]), old_n[p_i], list(list_old[showing]), old_n[showing]);
        else
            dirty = redrawn;
        redrawn.n = 0;
        settle();
#ifdef STAGE_STATS
        st_flips++;
        st_shown += screen_stale ? 250 : area_of(&unequal);
#endif
        if (screen_stale) {
            to_screen(page[p_i], 0, 0, WIDTH - 1, GR_LINES - 1);
            screen_stale = 0;
        } else {
            for (i = 0, r = unequal.r; i < unequal.n; i++, r += 4)
                to_screen(page[p_i], r[0], r[1], r[2] - 1, r[3] - 1);
        }
        showing = p_i;
    }
    drawn ^= 1;
    sg_wait_frame();                    /* (GR_showPage waits for the frame) */
    if (metering) {
        /* no sooner after the last one than the ST would have had it */
        need = (u16)(meter + METER_FLIP + 128) >> 8;
        if (meter > 0xFFFF - METER_FLIP - 128)
            need = 255;
        do {
            mt_get_tick(&now);
        } while (now - flipped < (u32)need);
    }
    meter = 0;
    mt_get_tick(&flipped);
    return page[drawn];
}

void sg_fill(const struct surf *s, u16 colour)
{
    s16 left = s->left, right = s->right, top = s->top, bottom = s->bottom;
    struct op *o;

    if (left < 0) left = 0;
    if (top < 0) top = 0;
    if (right > WIDTH - 1) right = WIDTH - 1;
    if (bottom > GR_LINES - 1) bottom = GR_LINES - 1;
    if (left > right || top > bottom)
        return;
    o = op_for(s->base);
    o->kind = OP_FILL | (colour & 15) << 8;
    o->n = 0;
    o->x = o->y = 0;
    o->gen = o->pad = 0;
    o->serial = 0;
    o->src = 0;
    o->x0 = left;
    o->y0 = top;
    o->x1 = right + 1;
    o->y1 = bottom + 1;
    if (o != &scratch) {
        STATS_OP(o);
        cur_n++;
        return;
    }
    writing(s->base, top, bottom);
    fill_pixels(s->base, left, top, right, bottom, colour);
    sg_touched(s->base, left, top, right, bottom);
}

void sg_copy_rect(u8 *src, s16 sx, s16 sy, u16 w, u16 h, u8 *dst, s16 dx, s16 dy)
{
    u8 *hidden = page[showing ^ 1];
    struct op *o;

    if (sx < 0 || dx < 0 || (u16)sx >= WIDTH || (u16)dx >= WIDTH)
        return;
    w = copied_width(sx, dx, w);
    if (w == 0 || h == 0 || sy < 0 || dy < 0
        || (u16)sx + w > WIDTH || (u16)dx + w > WIDTH || (u16)sy + h > GR_LINES || (u16)dy + h > GR_LINES)
        return;
    if (src == hidden) {                /* what is to be on it has to be, to be read */
        flush();
        o = &scratch;
    } else {
        o = op_for(dst);
    }
    if (o != &scratch) {
        o->kind = OP_COPY;
        o->n = 0;
        o->x = sx - dx;
        o->y = sy - dy;
        o->gen = o->pad = 0;
        o->serial = serial_of(src, sy, sy + (s16)h - 1);
        o->src = src;
        o->x0 = dx;
        o->y0 = dy;
        o->x1 = dx + (s16)w;
        o->y1 = dy + (s16)h;
        cur_copies = 1;
        STATS_OP(o);
        cur_n++;
        return;
    }
    writing(dst, dy, dy + (s16)h - 1);
    copy_pixels(src, (u16)sx, (u16)sy, w, h, dst, (u16)dx, (u16)dy);
    sg_touched(dst, dx, dy, dx + (s16)w - 1, dy + (s16)h - 1);
}

void sg_copy(const struct surf *from, const struct surf *to)
{
    u16 w = (u16)(from->right - from->left + 1), h = (u16)(from->bottom - from->top + 1);
    u16 w2 = (u16)(to->right - to->left + 1), h2 = (u16)(to->bottom - to->top + 1);

    if (w2 < w) w = w2;
    if (h2 < h) h = h2;
    sg_copy_rect(from->base, from->left, from->top, w, h, to->base, to->left, to->top);
}

u16 sg_picture(u8 *base, const char *name)
{
    char path[32];
    u8 head[8];
    u32 n = 0;
    int fd;

    if (pf_data_path(name, path, sizeof path) != 0)
        return 0;
    fd = pf_open(path, PF_READ);
    if (fd < 0)
        return 0;
    writing(base, 0, GR_LINES - 1);
    /* (eight bytes that say what it is: tools/u6/shapes.py pic) */
    if (pf_read(fd, head, 8UL) == 8 && head[0] == 'U' && head[1] == '6')
        n = pf_read(fd, base, (u32)GR_PAGE_BYTES);
    pf_close(fd);
    sg_touched(base, 0, 0, WIDTH - 1, GR_LINES - 1);
    return n == (u32)GR_PAGE_BYTES;
}

void sg_overlay(u16 x)
{
    u16 off = (x >> 3) << 2;            /* bytes of the picture left out at its left */
    struct op *o;

    if (!overlay || off >= GR_LINE_BYTES)
        return;
    o = op_for(page[drawn]);
    o->kind = OP_OVERLAY;
    o->n = off;
    o->x = o->y = 0;
    o->gen = overlay_gen;
    o->pad = 0;
    o->serial = 0;
    o->src = 0;
    o->x0 = 0;
    o->y0 = 0;
    o->x1 = (s16)(WIDTH - 2 * off);
    o->y1 = GR_LINES;
    if (o != &scratch) {
        STATS_OP(o);
        cur_n++;
        return;
    }
    writing(page[drawn], 0, GR_LINES - 1);
    blit_overlay(page[drawn], off, 0, 0, o->x1, GR_LINES);
    sg_touched(page[drawn], 0, 0, o->x1 - 1, GR_LINES - 1);
}

void sg_draw(const struct surf *s, s16 x, s16 y, u16 slot, u16 n)
{
    const struct shape *sh;
    struct op *o;
    s16 limit, h, a, b, top;

    if (slot >= SG_SLOTS || n >= slot_count[slot])
        return;
    sh = shapes_of(slot);
    sh += n;
    x -= sh->x0;
    y -= sh->y0;
    h = (s16)sh->height;
    top = y;
    if (top < 0) {                      /* rows above the page */
        if (-top >= h)
            return;
        h += top;
        top = 0;
    }
    limit = s->bottom + 1;              /* rows below the surface */
    if (limit > GR_LINES)
        limit = GR_LINES;
    if (top >= limit)
        return;
    if (top + h > limit)
        h = limit - top;
    a = x < 0 ? -x : 0;                 /* the shape's pixels a to b - 1 are on the page */
    b = (s16)sh->width;
    if (x + b > WIDTH)
        b = WIDTH - x;
    if (a >= b)
        return;
    o = op_for(s->base);
    o->kind = OP_DRAW | slot << 8;
    o->n = n;
    o->x = x;
    o->y = y;
    o->gen = slot_gen[slot];
    o->pad = 0;
    o->serial = 0;
    o->src = 0;
    o->x0 = x + a;
    o->y0 = top;
    o->x1 = x + b;
    o->y1 = top + h;
    if (o != &scratch) {
        STATS_OP(o);
        cur_n++;
        return;
    }
    writing(s->base, top, top + h - 1);
    blit_draw(s->base, o, o->x0, o->y0, o->x1, o->y1);
    sg_touched(s->base, o->x0, top, o->x1 - 1, top + h - 1);
}

/* ---- keys and the mouse ---- */

#define RING 100                        /* the ST's keyboard buffer (KBD_ring) */
static u16 ring[RING];
static u8 ring_read, ring_write;

s16 sg_mouse_x, sg_mouse_y;
u8 sg_mouse_left, sg_mouse_right;
static s16 raw_x, raw_y;                /* MOUSE_rawX, MOUSE_rawY, MOUSE_rawButtons */
static u16 raw_buttons;
static u16 click;                       /* a press from the event queue, not yet polled */

static const u16 *script;
static u16 script_n, script_count;
u16 sg_script_step;                     /* the step a test's script is at (not static: a
                                         * timing run follows it) */
#define script_i sg_script_step

#define btn0Up    0x0080                /* EventRecord modifiers */
#define btn1Up    0x0040
#define appleKey  0x0100
#define optionKey 0x0800
#define controlKey 0x0200

static void push_key(u16 key)
{
    u8 next = (u8)((ring_write + 1) % RING);

    if (next != ring_read) {
        ring[ring_write] = key;
        ring_write = next;
    }
}

/* The IIGS's key as the ST's keyboard routine codes it (the game's own
 * table: src/engine/kbd.c): the arrows $148, $150, $14B, $14D. */
static u16 translate(u16 ch, u16 modifiers)
{
    if (!(modifiers & controlKey)) {
        switch (ch) {
        case 0x0B: return 0x148;
        case 0x0A: return 0x150;
        case 0x08: return 0x14B;
        case 0x15: return 0x14D;
        case 0x7F: return 0x08;         /* delete: backspace */
        }
    }
    return ch;
}

static u16 buttons_of(u16 modifiers)
{
    u16 b = 0;

    if (!(modifiers & btn0Up))
        b = (modifiers & (appleKey | optionKey)) ? 2 : 1;
    if (!(modifiers & btn1Up))
        b = 2;
    return b;
}

/* What the Event Manager has: keys into the buffer, the last press of
 * the mouse kept for the next poll; then the mouse as it is. */
static void pump(void)
{
    static EventRecord ev;
    u16 got;

    for (;;) {
        got = 0;
        em_get_next_event(0x002E, &ev, &got);
        if (!got)
            break;
        if (ev.what == keyDownEvt || ev.what == autoKeyEvt) {
            push_key(translate((u16)ev.message & 0x7F, ev.modifiers));
        } else if (ev.what == mouseDownEvt) {
            click = buttons_of(ev.modifiers);
            if (!click)
                click = 1;
        }
    }
    raw_x = ev.where_h;
    raw_y = ev.where_v;
    raw_buttons = buttons_of(ev.modifiers);
}

u16 sg_scripted(void) { return script_n != 0; }

void sg_script(const u16 *steps, u16 n)
{
    script = steps;
    script_n = n;
    script_i = script_count = 0;
}

static void keep_picture(u16 n)
{
    char name[12], path[32];
    int fd;

    name[0] = 'i'; name[1] = 'n'; name[2] = 'p'; name[3] = 'i'; name[4] = 'c';
    name[5] = (char)('0' + n / 10);
    name[6] = (char)('0' + n % 10);
    name[7] = 0;
    if (pf_data_path(name, path, sizeof path) != 0)
        return;
    fd = pf_open(path, PF_WRITE);
    if (fd < 0) {
        dbg_log("picture %u: cannot create %s", n, path);
        return;
    }
    pf_write(fd, gr_screen, (u32)GR_PAGE_BYTES);
    pf_write(fd, colours, 32UL);
    pf_close(fd);
}

u16 sg_has_key(void)
{
    const u16 *step;

    if (script_n) {
        script_count++;
        if (script_i < script_n && script_count >= script[5 * script_i]) {
            step = script + 5 * script_i;
            if (!(step[1] & 0x100))     /* (a timing run wants none: writing one takes a second) */
                keep_picture(script_i);
            if ((step[1] & 0xFF) == 1) {
                push_key(step[2]);
            } else if ((step[1] & 0xFF) == 2) {
                raw_x = (s16)step[2];
                raw_y = (s16)step[3];
                raw_buttons = step[4];
            }
            script_count = 0;
#ifdef STAGE_STATS
            stats_step(script_i);
#endif
            script_i++;
        }
        /* After the last step the program goes on by itself: to its end
         * (the caller says so with sg_script_over), or until it has asked
         * SG_IDLE times more and is plainly waiting. */
        if (script_i >= script_n && script_count >= SG_IDLE)
            sg_script_over();
    } else {
        pump();
    }
    return ring_read != ring_write;
}

u16 sg_get_key(void)
{
    u16 key;

    while (!sg_has_key())
        ;
    key = ring[ring_read];
    ring_read = (u8)((ring_read + 1) % RING);
    return key;
}

void sg_mouse_poll(void)
{
    u16 b;

    if (!script_n)
        pump();
    b = raw_buttons;
    if (click) {                        /* pressed since the last look, whatever it does now */
        b = click;
        click = 0;
    }
    sg_mouse_x = raw_x;
    sg_mouse_y = raw_y;
    sg_mouse_left = b == 1;
    sg_mouse_right = b == 2 ? 2 : 0;
}

/* The pointer: the system's cursor wearing the game's arrow (the game's
 * pointer 0, build/gen/pointer_tab.h; src/engine/mouse.c has the record's
 * layout). A test has none. */
#define CUR_WORDS 5
#define CUR_LINE  (CUR_WORDS * 2)
static u8 arrow[4 + 2 * 16 * CUR_LINE + 4];
static u8 arrow_made;

static void make_arrow(void)
{
    u16 row, rows = pointer_height[0], i, m, at;
    u8 *image = arrow + 4, *mask = image + rows * CUR_LINE, c;

    arrow[0] = (u8)rows;
    arrow[2] = CUR_WORDS;
    for (row = 0; row < rows; row++) {
        m = pointer_mask[row];
        for (i = 0; m; i++, m <<= 1) {
            if (m & 0x8000) {
                at = row * CUR_LINE + (i >> 1);
                c = pointer_pix[row * 8 + (i >> 1)];
                c = ((i & 1) ? (c & 15) : (c >> 4)) ^ 15;
                if (i & 1) {
                    image[at] |= c;
                    mask[at] |= 0x0F;
                } else {
                    image[at] |= (u8)(c << 4);
                    mask[at] |= 0xF0;
                }
            }
        }
    }
    mask[rows * CUR_LINE] = (u8)-pointer_yoff[0];
    mask[rows * CUR_LINE + 2] = (u8)-pointer_xoff[0];
    arrow_made = 1;
}

void sg_mouse_show(void)
{
    if (script_n || pointer_on)
        return;
    if (!arrow_made) {
        make_arrow();
        qd_set_cursor(arrow);
    }
    qd_show_cursor();
    pointer_on = 1;
}

void sg_mouse_hide(void)
{
    if (!pointer_on)
        return;
    qd_hide_cursor();
    pointer_on = 0;
}

/* ---- chance ---- */

/* Rand15, U.PRG text+0xcdaa: seed = seed * $41C64E6D + $3039, and its bits
 * 16 to 30. sg_rand15 itself is asm/cine_intro.s: the 65816 has no
 * multiply, and a 32-bit one in C was a thousand cycles of each number
 * (the television's snow asks for three hundred a picture). It adds up
 * four of these instead: b * $41C64E6D for each byte b. */
u32 sg_seed_value;
u32 sg_rand_tab[256];

void sg_seed(u32 s)
{
    u32 v = 0;
    u16 i;

    if (!sg_rand_tab[1]) {
        for (i = 0; i < 256; i++) {
            sg_rand_tab[i] = v;
            v += 0x41C64E6DUL;
        }
    }
    sg_seed_value = s;
}
