/* cine.c - shapes, pages and text for the picture programs (cine.h). */
#include "cine.h"
#include "video.h"
#include "farmem.h"
#include "pfile.h"
#include "iigs_tool.h"
#include "dbglog.h"

void cine_rows(u8 *dst, const u8 *src, u16 rb, u16 rows);          /* asm/cine_blit.s */
void cine_copy_rows(u8 *dst, const u8 *src, u16 n, u16 rows);
void *decompress(int handle, unsigned long offset, void *dest, unsigned work);  /* src/engine/lzw.c */

/* ---- shapes ---- */

#define MAX_SHAPES 32

struct shape_entry {                    /* the file's table, 16 bytes a shape */
    u16 width, height, even_bytes, odd_bytes;
    u32 even_at, odd_at;
};

static struct shape_entry shapes[MAX_SHAPES];
static u8 *shape_even[MAX_SHAPES], *shape_odd[MAX_SHAPES];
static u16 nshapes;

static u8 *read_block(int fd, u32 at, u32 size)
{
    u8 *p = (u8 *)far_alloc(size);

    if (p && (pf_seek(fd, (long)at, PF_SEEK_SET) != 0 || pf_read(fd, p, size) != size))
        return 0;
    return p;
}

u16 cine_load_shapes(const char *name)
{
    char path[32];
    u16 count = 0, i;
    u32 size;
    int fd;

    nshapes = 0;
    if (pf_data_path(name, path, sizeof path) != 0)
        return 0;
    fd = pf_open(path, PF_READ);
    if (fd < 0)
        return 0;
    if (pf_read(fd, &count, 2) == 2 && count <= MAX_SHAPES
        && pf_read(fd, shapes, (u32)count * 16) == (u32)count * 16) {
        for (i = 0; i < count; i++) {
            shape_even[i] = shape_odd[i] = 0;
            if (shapes[i].even_bytes) {
                size = (u32)shapes[i].even_bytes * 2 * shapes[i].height;
                shape_even[i] = read_block(fd, shapes[i].even_at, size);
                if (!shape_even[i])
                    break;
            }
            if (shapes[i].odd_bytes) {
                size = (u32)shapes[i].odd_bytes * 2 * shapes[i].height;
                shape_odd[i] = read_block(fd, shapes[i].odd_at, size);
                if (!shape_odd[i])
                    break;
            }
        }
        if (i == count)
            nshapes = count;
    }
    pf_close(fd);
    return nshapes;
}

void cine_draw(s16 x, s16 y, u16 n, s16 bottom)
{
    u8 *src;
    u16 rb, rows, skip;

    if (n >= nshapes || x < 0)
        return;
    if (x & 1) {
        src = shape_odd[n];
        rb = shapes[n].odd_bytes;
    } else {
        src = shape_even[n];
        rb = shapes[n].even_bytes;
    }
    if (!src || (u16)(x >> 1) + rb > GR_LINE_BYTES)
        return;
    rows = shapes[n].height;
    if (bottom > GR_LINES - 1)
        bottom = GR_LINES - 1;
    if (y < 0) {                        /* rows above the page */
        skip = (u16)(-y);
        if (skip >= rows)
            return;
        src += skip * (rb * 2);
        rows -= skip;
        y = 0;
    }
    if (y > bottom)
        return;
    if (rows > (u16)(bottom - y + 1))
        rows = (u16)(bottom - y + 1);
    cine_rows(gr_back + (u16)y * GR_LINE_BYTES + (u16)(x >> 1), src, rb, rows);
}

/* ---- pages ---- */

void cine_show(s16 left, s16 top, s16 right, s16 bottom)
{
    u16 at = (u16)top * GR_LINE_BYTES + (u16)(left >> 1);

    cine_copy_rows(gr_screen + at, gr_back + at, (u16)((right >> 1) - (left >> 1) + 1),
                   (u16)(bottom - top + 1));
}

void cine_fill(u16 colour)
{
    gr_clear(gr_back, colour);
}

/* Every number from 1 to 2^bits - 1 once, in an order that looks like
 * none: a shift register with these feedback taps (bits 8 to 16). */
static const u16 taps[9] = {
    0x00B8, 0x0110, 0x0240, 0x0500, 0x0E08, 0x1C80, 0x3802, 0x6000, 0xB400
};

void cine_dissolve(s16 left, s16 top, s16 right, s16 bottom, u16 frames)
{
    u16 w = (u16)(right - left + 1), h = (u16)(bottom - top + 1);
    u32 n = (u32)w * h, k;
    u16 bits = 8, v = 1, tap, each, left_in_frame, x, y, at;
    u8 m, *s, *d;
    u32 tick = 0, now = 0;

    while (bits < 16 && (1UL << bits) <= n)
        bits++;
    tap = taps[bits - 8];
    each = frames ? (u16)(n / frames) : 0;
    left_in_frame = each;
    mt_get_tick(&tick);
    do {
        k = (u32)v - 1;
        if (k < n) {
            y = (u16)(k / w);
            x = (u16)left + (u16)(k - (u32)y * w);
            at = ((u16)top + y) * GR_LINE_BYTES + (x >> 1);
            m = (x & 1) ? 0x0F : 0xF0;
            s = gr_back + at;
            d = gr_screen + at;
            *d = (u8)((*d & ~m) | (*s & m));
            if (each && --left_in_frame == 0) {     /* the ST waits a frame here */
                left_in_frame = each;
                do {
                    mt_get_tick(&now);
                } while (now == tick);
                tick = now;
            }
        }
        v = (v & 1) ? (v >> 1) ^ tap : v >> 1;
    } while (v != 1);
}

/* ---- text ---- */

#define BOX_BYTES 152                   /* a line of the box: 304 pixels */
#define BOX_LINES 48

static u8 box[BOX_BYTES * BOX_LINES];
static char words[0x400];               /* (the ST's TextWin.buf: malloc(0x400)) */
static u16 words_len;
static u8 *font;                        /* height (a word, low byte first), its own ink and
                                         * paper, 256 widths at +4, each glyph's place in the
                                         * file at +$104 (low bytes) and +$204 (high): width
                                         * by height bytes, a pixel each */
static s16 win_right, win_bottom, cur_x, cur_y;
static u16 box_ink, box_paper, box_align;
static s16 seg_start, seg_end, used_width, avail_width;

u16 cine_load_font(void)
{
    char path[32];
    u32 size = 0;
    int fd;

    font = 0;
    if (pf_data_path("u6.set", path, sizeof path) != 0)
        return 0;
    fd = pf_open(path, PF_READ);
    if (fd < 0)
        return 0;
    if (pf_read(fd, &size, 4) == 4 && size >= 0x304 && size < 0x10000UL) {
        font = (u8 *)far_alloc(size);
        if (font && !decompress(fd, 0L, font, 0))
            font = 0;
    }
    pf_close(fd);
    return font != 0;
}

void cine_text_box(u16 width, u16 height, u16 ink, u16 paper, u16 align)
{
    u16 i, fill = (paper & 15) * 0x11;

    if (width > BOX_BYTES * 2)
        width = BOX_BYTES * 2;
    if (height > BOX_LINES)
        height = BOX_LINES;
    win_right = (s16)width - 1;
    win_bottom = (s16)height - 1;
    box_ink = ink & 15;
    box_paper = paper & 15;
    box_align = align;
    cur_x = cur_y = 0;
    words_len = 0;
    words[0] = 0;
    for (i = 0; i < BOX_BYTES * BOX_LINES; i++)
        box[i] = (u8)fill;
}

void cine_text_add(const char *s)
{
    while (*s && words_len < sizeof words - 1)
        words[words_len++] = *s++;
    words[words_len] = 0;
}

static u16 width_of(u8 c)
{
    return font[4 + c];
}

static void newline(void)
{
    u16 h = font[0] | (u16)font[1] << 8;

    cur_x = 0;
    if (win_bottom > (s16)(h + cur_y))  /* (the ST scrolls the box otherwise: no text here does) */
        cur_y += h;
}

/* TXT_putch and TXT_drawGlyph. */
static void put(u8 c)
{
    u16 h, w, row, col, v, x, at;
    u8 *g, *p;

    if (c == 13) {
        cur_x = 0;
        return;
    }
    if (c == 10) {
        newline();
        return;
    }
    h = font[0] | (u16)font[1] << 8;
    w = width_of(c);
    while ((s16)(w + cur_x - 1) > win_right && cur_x != 0)
        newline();
    g = font + (font[0x104 + c] | (u16)font[0x204 + c] << 8);
    for (row = 0; row < h && (s16)(cur_y + row) <= win_bottom; row++) {
        for (col = 0; col < w; col++) {
            v = *g++;
            if (v == font[2])
                v = box_ink;
            else if (v == font[3])
                v = box_paper;
            v &= 15;
            x = (u16)cur_x + col;
            if ((s16)x > win_right)
                continue;
            at = (u16)(cur_y + row) * BOX_BYTES + (x >> 1);
            p = box + at;
            if (x & 1)
                *p = (u8)((*p & 0xF0) | v);
            else
                *p = (u8)((*p & 0x0F) | (v << 4));
        }
    }
    cur_x += (s16)w;
    if (cur_x >= win_right)
        cur_x = win_right;
}

static void emit_plain(s16 from)
{
    for (; from < seg_end && words[from]; from++)
        put((u8)words[from]);
}

static void emit_justified(void)
{
    s16 u = seg_start;
    u16 gap, spaces, step, extra;
    u8 c;

    if (used_width < avail_width && words[seg_end - 1] != 0 && words[seg_end - 1] != '\n') {
        for (; words[seg_start] == ' '; seg_start++) {
            put(' ');
            used_width -= (s16)width_of(' ');
        }
        while ((c = (u8)words[seg_start]) != ' ') {
            put(c);
            used_width -= (s16)width_of(c);
            seg_start++;
        }
        gap = (u16)((win_right - cur_x + 1) - used_width);
        spaces = 0;
        for (u = seg_start; u < seg_end; u++)
            if (words[u] == ' ')
                spaces++;
        u = seg_start;
        if (spaces) {
            step = gap / spaces;
            extra = gap % spaces;
            for (; u < seg_end; u++) {
                c = (u8)words[u];
                if (c == 0)
                    break;
                put(c);
                if (c == ' ') {
                    cur_x += (s16)step;
                    if (extra) {
                        extra--;
                        cur_x++;
                    }
                }
            }
            return;
        }
    }
    emit_plain(u);
}

/* TXT_layoutString. */
void cine_text_set(void)
{
    s16 pos = 0, u, x;
    u8 c;

    if (!font)
        return;
    for (;;) {
        seg_start = seg_end = pos;
        u = pos;
        if (words[pos]) {               /* the line has its first word whatever its width */
            do {
                c = (u8)words[u];
                seg_end = u + 1;
                if (c == 0 || c == '\n')
                    break;
                seg_end = u;
                u++;
            } while (c != ' ');
        }
        x = cur_x;
        u = pos;
        do {                            /* and as many more as fit */
            c = (u8)words[u];
            if (c == 0 || c == '\n') {
                seg_end = u + 1;
                break;
            }
            if (c == ' ')
                seg_end = u;
            u++;
            x += (s16)width_of(c);
        } while (x < win_right);
        avail_width = win_right - cur_x + 1;
        used_width = 0;
        for (u = pos; u < seg_end; u++)
            used_width += (s16)width_of((u8)words[u]);
        if (box_align == CINE_LEFT) {
            emit_plain(seg_start);
        } else if (box_align == CINE_RIGHT) {
            cur_x = 0;
            if (words[seg_start] && used_width <= avail_width)
                cur_x = win_right - used_width + 1;
            emit_plain(seg_start);
        } else if (box_align == CINE_CENTRE) {
            if (words[seg_start] && used_width <= avail_width)
                cur_x += (s16)((u16)(avail_width - used_width + 1) >> 1);
            emit_plain(seg_start);
        } else {
            emit_justified();
        }
        pos = seg_end;
        c = (u8)words[seg_end - 1];
        if (c != 0 && c != '\n') {
            newline();
            while (words[pos] == ' ')
                pos++;
        }
        if (c == 0)
            return;
    }
}

void cine_text_draw(s16 x, s16 y)
{
    u16 rows = (u16)win_bottom + 1, n = ((u16)win_right + 2) >> 1, i;

    if (y < 0 || x < 0)
        return;
    if (y + (s16)rows > GR_LINES)
        rows = (u16)(GR_LINES - y);
    for (i = 0; i < rows; i++)
        cine_copy_rows(gr_back + ((u16)y + i) * GR_LINE_BYTES + (u16)(x >> 1), box + i * BOX_BYTES, n, 1);
}

/* ---- input ---- */

static const u16 *script;
static u16 script_n, script_i, script_count;
static u16 colours[16];

void cine_palette(const u16 *c)
{
    u16 i;

    for (i = 0; i < 16; i++)
        colours[i] = c[i];
    video_set_palette(colours);
}

void cine_script(const u16 *polls, u16 n)
{
    script = polls;
    script_n = n;
    script_i = script_count = 0;
}

u16 cine_script_done(void)
{
    return script_n && script_i >= script_n;
}

static void keep_picture(u16 n)
{
    char name[12], path[32];
    int fd;

    name[0] = 'e'; name[1] = 'n'; name[2] = 'd'; name[3] = 'p'; name[4] = 'i'; name[5] = 'c';
    name[6] = (char)('0' + n / 10);
    name[7] = (char)('0' + n % 10);
    name[8] = 0;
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

u16 cine_poll(void)
{
    static EventRecord ev;
    u16 got = 0;

    if (script_n) {
        if (script_i >= script_n)
            return 0;
        if (++script_count < script[script_i])
            return 0;
        keep_picture(script_i);
        script_i++;
        script_count = 0;
        return 1;
    }
    em_get_next_event(0x002A, &ev, &got);       /* mouse down, key down, auto-key */
    if (!got)
        return 0;
    if (ev.what == mouseDownEvt)
        return 1;
    return ((u16)ev.message & 0x7F) ? ((u16)ev.message & 0x7F) : 1;
}

void cine_flush(void)
{
    if (!script_n)
        em_flush_events(0xFFFF, 0);
}
