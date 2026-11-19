/* cine.c - shapes, pages and text for the picture programs (cine.h). */
#include "cine.h"
#include "video.h"
#include "farmem.h"
#include "pfile.h"
#include "iigs_tool.h"
#include "dbglog.h"

void cine_rows(u8 *dst, const u8 *src, u16 rb, u16 rows);          /* asm/cine_blit.s */
void cine_runs(u8 *dst, const u8 *pix, const u8 *msk, const u8 *runs, u16 rows, u16 stride,
               u16 first, u16 end, u16 odd, u16 skip, u16 rb);
u16 cine_dissolve_some(u16 *state, u16 count);
void cine_glyph_in(u8 *row, const u8 *glyph, u16 w, u16 h, u16 x, u16 font, u16 window, u16 stride);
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
/* (and its runs, for a shape big enough to have them: which stretches of
 * each row are copied and which go through the mask) */
static u8 *runs_even[MAX_SHAPES], *runs_odd[MAX_SHAPES];
struct runs_entry {                     /* the file's second table, 12 bytes a shape */
    u32 even_at;
    u16 even_bytes;
    u32 odd_at;
    u16 odd_bytes;
};
static struct runs_entry more[MAX_SHAPES];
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
        && pf_read(fd, shapes, (u32)count * 16) == (u32)count * 16
        && pf_read(fd, more, (u32)count * 12) == (u32)count * 12) {
        for (i = 0; i < count; i++) {
            shape_even[i] = shape_odd[i] = 0;
            /* (without its runs a shape is drawn all the same) */
            runs_even[i] = runs_odd[i] = 0;
            if (more[i].even_bytes)
                runs_even[i] = read_block(fd, more[i].even_at, (u32)more[i].even_bytes);
            if (more[i].odd_bytes)
                runs_odd[i] = read_block(fd, more[i].odd_at, (u32)more[i].odd_bytes);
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

/* ---- the ST's pace ----
 *
 * As src/cine/stage.c has it ("the ST's pace"): a picture is shown no
 * sooner after the last than the ST would have taken over it, by the same
 * reckoning; here a picture is done when the work page has gone to the
 * screen (cine_frame), which the ST copies too. A test does without. */
#define METER_FRAME 1100
static u16 meter;
static u8 metering;
static u32 shown;

void cine_pace(u16 on) { metering = (u8)on; }

static void meter_add(u16 n)
{
    meter = meter > 0xFFFF - n ? 0xFFFF : meter + n;
}

/* (a shape of rb bytes a row at x: by its size, and more if the ST has
 * to shift it) */
static void meter_shape(u16 x, u16 rb, u16 rows)
{
    u16 a = 0;

    if (!metering)
        return;
    if (rb >= 8 && rows >= 8)
        a = (rb * (rows >> 1)) >> 4;    /* 64 pixels each */
    /* (END.PRG's shapes cost it a quarter more than U.PRG's, by its own times) */
    meter_add(((x & 15) ? (a << 2) + (a << 1) : a) + 18);
}

void cine_frame(void)
{
    u32 now = 0;
    u16 need;

    if (metering) {
        need = meter > 0xFFFF - METER_FRAME - 128 ? 255 : (u16)(meter + METER_FRAME + 128) >> 8;
        do {
            mt_get_tick(&now);
        } while (now - shown < (u32)need);
    }
    meter = 0;
    mt_get_tick(&shown);
}

void cine_draw(s16 x, s16 y, u16 n, s16 bottom)
{
    u8 *src, *dst;
    const u8 *runs;
    u16 rb, rows, skip = 0;

    if (n >= nshapes || x < 0)
        return;
    if (x & 1) {
        src = shape_odd[n];
        rb = shapes[n].odd_bytes;
        runs = runs_odd[n];
    } else {
        src = shape_even[n];
        rb = shapes[n].even_bytes;
        runs = runs_even[n];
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
    dst = gr_back + (u16)y * GR_LINE_BYTES + (u16)(x >> 1);
    if (runs)
        cine_runs(dst, src, src + rb, runs, rows, rb * 2, 0, rb, 0, skip, rb);
    else
        cine_rows(dst, src, rb, rows);
    meter_shape((u16)x, rb, rows);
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
    u32 n = (u32)w * h;
    u16 bits = 8, each;
    u16 state[6];                       /* cine_dissolve_some's: the register, its taps, n, w, left, top */
    u32 tick = 0, now = 0;

    if (n == 0 || n > 0xFFFFUL || w > 320)
        return;
    while (bits < 16 && (1UL << bits) <= n)
        bits++;
    state[0] = 1;
    state[1] = taps[bits - 8];
    state[2] = (u16)n;
    state[3] = w;
    state[4] = (u16)left;
    state[5] = (u16)top;
    each = frames ? (u16)(n / frames) : 0;
    mt_get_tick(&tick);
    /* (the pixel for each number the register gives that is below n, its
     * place the number's row and column in the rectangle; asm/cine_blit.s
     * does `each` of them at a time: the ST waits a frame after that
     * many) */
    while (!cine_dissolve_some(state, each)) {
        do {
            mt_get_tick(&now);
        } while (now == tick);
        tick = now;
    }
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
    if (w && (s16)(cur_x + w - 1) <= win_right && (s16)(cur_y + h - 1) <= win_bottom) {
        /* all of it in the box: the loop below, in assembly */
        cine_glyph_in(box + (u16)cur_y * BOX_BYTES, g, w, h, (u16)cur_x, font[2] | (u16)font[3] << 8,
                      (u16)(box_ink & 0xFF) | (u16)box_paper << 8, BOX_BYTES);
        h = 0;
    }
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
    if (metering) {                     /* (a copy: a third of a 256th for 64 pixels) */
        i = (n * (rows >> 1)) >> 4;
        meter_add((i >> 2) + (i >> 4));
    }
}

/* ---- input ---- */

static const u16 *script;
static u16 script_n, script_count;
u16 cine_script_step;                   /* the step a test's script is at (not static: a
                                         * timing run follows it) */
#define script_i cine_script_step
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
        if (++script_count < (script[script_i] & 0x7FFF))
            return 0;
        if (!(script[script_i] & 0x8000))       /* (a timing run wants none: writing one takes a second) */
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
