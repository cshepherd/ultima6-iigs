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
void cine_copy_rows(u8 *dst, const u8 *src, u16 n, u16 rows);
void cine_fill_rows(u8 *dst, u16 value, u16 n, u16 rows);

#define WIDTH 320

/* ---- pages ---- */

static u8 *page[2];
static u16 drawn = 1;                   /* the ST's GR_pageIndex */
static u16 showing;                     /* the page the screen is a copy of */
static u8 pointer_on;                   /* the system's cursor is on the screen */

u16 sg_init(void)
{
    page[0] = (u8 *)far_alloc((u32)GR_PAGE_BYTES);
    page[1] = (u8 *)far_alloc((u32)GR_PAGE_BYTES);
    drawn = 1;
    showing = 0;
    return page[0] != 0 && page[1] != 0;
}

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

void sg_touched(u8 *base, s16 left, s16 top, s16 right, s16 bottom)
{
    if (base == page[showing])
        to_screen(base, left, top, right, bottom);
}

static const u16 *palette_next;

void sg_palette_next(const u16 *c) { palette_next = c; }

u8 *sg_flip(void)
{
    showing = drawn;
    drawn ^= 1;
    if (palette_next) {                 /* (GR_showPage: the palette first) */
        sg_palette(palette_next);
        palette_next = 0;
    }
    to_screen(page[showing], 0, 0, WIDTH - 1, GR_LINES - 1);
    sg_wait_frame();                    /* (GR_showPage waits for the frame) */
    return page[drawn];
}

void sg_fill(const struct surf *s, u16 colour)
{
    s16 left = s->left, right = s->right, top = s->top, bottom = s->bottom;
    u8 c = (u8)(colour & 15), *p;
    u16 rows, y, first, last;

    if (left < 0) left = 0;
    if (top < 0) top = 0;
    if (right > WIDTH - 1) right = WIDTH - 1;
    if (bottom > GR_LINES - 1) bottom = GR_LINES - 1;
    if (left > right || top > bottom)
        return;
    rows = (u16)(bottom - top + 1);
    p = s->base + (u16)top * GR_LINE_BYTES;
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
    sg_touched(s->base, left, top, right, bottom);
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

void sg_copy_rect(u8 *src, s16 sx, s16 sy, u16 w, u16 h, u8 *dst, s16 dx, s16 dy)
{
    u8 *s, *d;
    u16 y, x;

    if (sx < 0 || dx < 0 || (u16)sx >= WIDTH || (u16)dx >= WIDTH)
        return;
    w = copied_width(sx, dx, w);
    if (w == 0 || h == 0 || sy < 0 || dy < 0
        || (u16)sx + w > WIDTH || (u16)dx + w > WIDTH || (u16)sy + h > GR_LINES || (u16)dy + h > GR_LINES)
        return;
    s = src + (u16)sy * GR_LINE_BYTES;
    d = dst + (u16)dy * GR_LINE_BYTES;
    if (((u16)sx ^ (u16)dx) & 1) {      /* half a byte apart: a pixel at a time */
        for (y = 0; y < h; y++) {
            for (x = 0; x < w; x++)
                set_pixel(d, (u16)dx + x, pixel_at(s, (u16)sx + x));
            s += GR_LINE_BYTES;
            d += GR_LINE_BYTES;
        }
        return;
    }
    if (sx & 1) {                       /* the half byte before the whole ones */
        for (y = 0; y < h; y++)
            set_pixel(d + y * GR_LINE_BYTES, (u16)dx, pixel_at(s + y * GR_LINE_BYTES, (u16)sx));
        sx++;
        dx++;
        w--;
    }
    if (w & 1) {                        /* and the one after */
        for (y = 0; y < h; y++)
            set_pixel(d + y * GR_LINE_BYTES, (u16)dx + w - 1, pixel_at(s + y * GR_LINE_BYTES, (u16)sx + w - 1));
        w--;
    }
    if (w)
        cine_copy_rows(d + ((u16)dx >> 1), s + ((u16)sx >> 1), w >> 1, h);
}

void sg_copy(const struct surf *from, const struct surf *to)
{
    u16 w = (u16)(from->right - from->left + 1), h = (u16)(from->bottom - from->top + 1);
    u16 w2 = (u16)(to->right - to->left + 1), h2 = (u16)(to->bottom - to->top + 1);

    if (w2 < w) w = w2;
    if (h2 < h) h = h2;
    sg_copy_rect(from->base, from->left, from->top, w, h, to->base, to->left, to->top);
    if (from->left >= 0 && to->left >= 0)
        w = copied_width(from->left, to->left, w);
    sg_touched(to->base, to->left, to->top, to->left + (s16)w - 1, to->top + (s16)h - 1);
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
    /* (eight bytes that say what it is: tools/u6/shapes.py pic) */
    if (pf_read(fd, head, 8UL) == 8 && head[0] == 'U' && head[1] == '6')
        n = pf_read(fd, base, (u32)GR_PAGE_BYTES);
    pf_close(fd);
    sg_touched(base, 0, 0, WIDTH - 1, GR_LINES - 1);
    return n == (u32)GR_PAGE_BYTES;
}

/* The overlay: its pixels, then its mask, 32,000 bytes each. */
static u8 *overlay;

u16 sg_overlay_load(const char *name)
{
    char path[32];
    u8 head[8];
    u32 n = 0;
    int fd;

    if (!overlay)
        overlay = (u8 *)far_alloc(2UL * GR_PAGE_BYTES);
    if (!overlay || pf_data_path(name, path, sizeof path) != 0)
        return 0;
    fd = pf_open(path, PF_READ);
    if (fd < 0)
        return 0;
    if (pf_read(fd, head, 8UL) == 8 && head[0] == 'U' && head[1] == '6')
        n = pf_read(fd, overlay, 2UL * GR_PAGE_BYTES);
    pf_close(fd);
    return n == 2UL * GR_PAGE_BYTES;
}

void sg_overlay(u16 x)
{
    u16 off = (x >> 3) << 2;            /* bytes of the picture left out at its left */

    if (!overlay || off >= GR_LINE_BYTES)
        return;
    cine_span(page[drawn], overlay + off, overlay + GR_PAGE_BYTES + off, GR_LINE_BYTES - off, GR_LINES,
              GR_LINE_BYTES);
    sg_touched(page[drawn], 0, 0, (s16)(WIDTH - 1 - 2 * off), GR_LINES - 1);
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
#define BLOCKS 6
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
static u8 *block[SG_SLOTS][BLOCKS];

u16 sg_load(u16 slot, const char *name)
{
    char path[32];
    struct shape *sh;
    u16 count = 0, i, b = 0;
    u32 size, used = 0, file_at;
    int fd;

    if (slot >= SG_SLOTS)
        return 0;
    slot_count[slot] = 0;
    if (pf_data_path(name, path, sizeof path) != 0)
        return 0;
    fd = pf_open(path, PF_READ);
    if (fd < 0)
        return 0;
    sh = shapes_of(slot);
    if (pf_read(fd, &count, 2UL) != 2 || count > slot_room[slot]
        || pf_read(fd, sh, (u32)count * 16) != (u32)count * 16) {
        dbg_log("%s: its %u shapes cannot be read into slot %u", name, count, slot);
        count = 0;
    }
    for (i = 0; i < count; i++) {
        file_at = (u32)sh[i].at;        /* (the file has the place in itself there) */
        size = (u32)sh[i].rb * sh[i].height;
        if (!(sh[i].flags & 1))
            size *= 2;
        if (size > BLOCK_BYTES)
            break;
        if (used + size > BLOCK_BYTES) {
            b++;
            used = 0;
        }
        if (b >= BLOCKS)
            break;
        if (!block[slot][b])
            block[slot][b] = (u8 *)far_alloc(BLOCK_BYTES);
        if (!block[slot][b])
            break;
        sh[i].at = block[slot][b] + (u16)used;
        if (pf_seek(fd, (long)file_at, PF_SEEK_SET) != 0 || pf_read(fd, sh[i].at, size) != size)
            break;
        used += size;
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
    if (i & 1)
        row_msk[0] &= 0x0F;
    i = (u16)(x + (s16)b);              /* one past the last */
    if (i & 1)
        row_msk[n - 1] &= 0xF0;
}

void sg_draw(const struct surf *s, s16 x, s16 y, u16 slot, u16 n)
{
    const struct shape *sh;
    const u8 *pix, *msk;
    u8 *dst;
    s16 limit, h, a, b;
    u16 row0 = 0, first, bytes, r;

    if (slot >= SG_SLOTS || n >= slot_count[slot])
        return;
    sh = shapes_of(slot);
    sh += n;
    x -= sh->x0;
    y -= sh->y0;
    h = (s16)sh->height;
    if (y < 0) {                        /* rows above the page */
        if (-y >= h)
            return;
        row0 = (u16)-y;
        h += y;
        y = 0;
    }
    limit = s->bottom + 1;              /* rows below the surface */
    if (limit > GR_LINES)
        limit = GR_LINES;
    if (y >= limit)
        return;
    if (y + h > limit)
        h = limit - y;
    a = x < 0 ? -x : 0;                 /* the shape's pixels a to b - 1 are on the page */
    b = (s16)sh->width;
    if (x + b > WIDTH)
        b = WIDTH - x;
    if (a >= b)
        return;
    pix = sh->at + row0 * sh->rb;
    msk = (sh->flags & 1) ? (const u8 *)0 : sh->at + (sh->height + row0) * sh->rb;
    first = (u16)(x + a) >> 1;
    bytes = ((u16)(x + b - 1) >> 1) - first + 1;
    dst = s->base + (u16)y * GR_LINE_BYTES + first;
    if (!(x & 1) && !(a & 1) && (!(b & 1) || b == (s16)sh->width)) {
        /* whole bytes of the shape as they are (a last half byte past an
         * odd width has no mask) */
        cine_span(dst, pix + ((u16)a >> 1), msk ? msk + ((u16)a >> 1) : msk, bytes, (u16)h, sh->rb);
    } else {
        for (r = 0; r < (u16)h; r++) {
            build_row(pix, msk, sh->rb, x, (u16)a, (u16)b, first, bytes);
            cine_span(dst, row_pix, row_msk, bytes, 1, 0);
            pix += sh->rb;
            if (msk)
                msk += sh->rb;
            dst += GR_LINE_BYTES;
        }
    }
    sg_touched(s->base, x + a, y, x + b - 1, y + h - 1);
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
static u16 script_n, script_i, script_count;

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
            keep_picture(script_i);
            if (step[1] == 1) {
                push_key(step[2]);
            } else if (step[1] == 2) {
                raw_x = (s16)step[2];
                raw_y = (s16)step[3];
                raw_buttons = step[4];
            }
            script_count = 0;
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

static u32 seed;

void sg_seed(u32 s) { seed = s; }

/* Rand15, U.PRG text+0xcdaa. */
u16 sg_rand15(void)
{
    seed = seed * 0x41C64E6DUL + 0x3039UL;
    return (u16)(seed >> 16) & 0x7FFF;
}
