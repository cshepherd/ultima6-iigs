/* text.c - the introduction's text (stage.h): U.PRG's TXT_ routines, text+
 * 0xcb9e to 0xdde2, on a window that is a rectangle of a page.
 *
 * The font is the ST's U6.SET, LZW-packed: its height (a word, low byte
 * first), the two colour numbers its glyphs are drawn in (ink at +2,
 * paper at +3), 256 widths at +4, each glyph's place in the file at +$104
 * (low bytes) and +$204 (high bytes); a glyph is width by height bytes, a
 * pixel each. */
#include "stage.h"
#include "video.h"
#include "farmem.h"
#include "pfile.h"

void *decompress(int handle, unsigned long offset, void *dest, unsigned work);  /* src/engine/lzw.c */
void cine_glyph(u8 *row, const u8 *glyph, u16 w, u16 h, u16 x, u16 font, u16 window);  /* asm/cine_blit.s */

static struct textwin *cur;             /* TXT_cur */

u8 *tx_load_font(void)
{
    char path[32];
    u8 *font = 0;
    u32 size = 0;
    int fd;

    if (pf_data_path("u6.set", path, sizeof path) != 0)
        return 0;
    fd = pf_open(path, PF_READ);
    if (fd < 0)
        return 0;
    if (pf_read(fd, &size, 4UL) == 4 && size >= 0x304 && size < 0x10000UL) {
        font = (u8 *)far_alloc(size);
        if (font && !decompress(fd, 0L, font, 0))
            font = 0;
    }
    pf_close(fd);
    return font;
}

void tx_use(struct textwin *w) { cur = w; }             /* TXT_setContext */

static u16 height(void)
{
    return cur->font[0] | (u16)cur->font[1] << 8;
}

u16 tx_width(u8 c) { return cur->font[4 + c]; }

void tx_gotoxy(s16 x, s16 y)                            /* TXT_gotoxy */
{
    cur->x = x;
    cur->y = y;
}

/* TXT_newline: to the window's left edge and a line down, if there is
 * one (the ST would scroll the window otherwise, with a routine that is
 * empty). */
static void newline(void)
{
    u16 h = height();

    cur->x = cur->rect->left;
    if (cur->rect->bottom > (s16)(h + cur->y))
        cur->y += (s16)h;
}

/* TXT_drawGlyph: the glyph at the cursor, every pixel of it (the font's
 * ink and paper numbers are the window's ink and paper; any other is
 * itself), and the cursor past it, but not past the window's right. */
static void glyph(u8 c)
{
    const u8 *font = cur->font, *g;
    u8 *base = cur->rect->base, *p;
    u16 h = height(), w = font[4 + c], row, col, x, v;
    s16 y = cur->y;

    g = font + (font[0x104 + c] | (u16)font[0x204 + c] << 8);
    if (w)
        sg_writing(base, y, y + (s16)h - 1);
    if (w && y >= 0 && y + (s16)h <= GR_LINES && cur->x >= 0 && cur->x + (s16)w <= 320) {
        /* all of it on the page: the loop below, in assembly */
        cine_glyph(base + (u16)y * GR_LINE_BYTES, g, w, h, (u16)cur->x, font[2] | (u16)font[3] << 8,
                   (u16)(cur->fg & 0xFF) | (u16)cur->bg << 8);
        h = 0;
    }
    for (row = 0; row < h; row++, y++) {
        if (y < 0 || y >= GR_LINES || cur->x < 0 || cur->x + (s16)w > 320) {
            g += w;
            continue;
        }
        p = base + (u16)y * GR_LINE_BYTES;
        x = (u16)cur->x;
        for (col = 0; col < w; col++, x++) {
            v = *g++;
            if (v == font[2])
                v = cur->fg;
            else if (v == font[3])
                v = cur->bg;
            v &= 15;
            if (x & 1)
                p[x >> 1] = (u8)((p[x >> 1] & 0xF0) | v);
            else
                p[x >> 1] = (u8)((p[x >> 1] & 0x0F) | (v << 4));
        }
    }
    if (w)
        sg_touched(base, cur->x, cur->y, cur->x + (s16)w - 1, cur->y + (s16)height() - 1);
    cur->x += (s16)w;
    if (cur->rect->right <= cur->x)
        cur->x = cur->rect->right;
}

void tx_putch(u16 c)                                    /* TXT_putch */
{
    u16 guard = 0;

    c &= 0xFF;
    if (c == 13) {
        cur->x = cur->rect->left;
        return;
    }
    if (c == 10) {
        newline();
        return;
    }
    /* (the ST goes on to new lines until the glyph fits: for ever, if a
     * glyph is wider than its window or there is no line left) */
    while ((s16)(tx_width((u8)c) + cur->x - 1) > cur->rect->right && guard++ < 2)
        newline();
    glyph((u8)c);
}

/* TXT_clearLineAt: the line at y from x to the window's right, in the
 * paper colour. (One row more than the font is high, as there.) */
static void clear_line_at(s16 x, s16 y)
{
    struct surf line;

    line.base = cur->rect->base;
    line.right = cur->rect->right;
    line.left = x;
    line.top = y;
    line.bottom = y + (s16)height();
    sg_fill(&line, cur->bg);
}

void tx_clear_line(void)                                /* TXT_clearLine */
{
    clear_line_at(cur->x, cur->y);
}

/* TXT_clearLinesFromCursor: the cursor's line from the cursor on, and
 * every line below it down to the window's bottom, whole. */
void tx_clear_to_bottom(void)                           /* TXT_clearToBottom */
{
    s16 x = cur->x, y;

    for (y = cur->y; y < cur->rect->bottom; y += (s16)height()) {
        clear_line_at(x, y);
        x = cur->rect->left;
    }
}

void tx_clear(void)                                     /* TXT_clear */
{
    cur->x = cur->rect->left;
    cur->y = cur->rect->top;
    tx_clear_to_bottom();
}

/* The window's string (TXT_sprintf writes it, "%P" in it prints it). */
void tx_rewind(void)
{
    cur->wr = cur->buf;
    *cur->wr = 0;
}

void tx_add_char(u8 c)                                  /* TXT_putcToBuffer */
{
    *cur->wr++ = (char)c;
    *cur->wr = 0;
}

void tx_add(const char *s)
{
    while (*s)
        tx_add_char((u8)*s++);
}

/* ---- TXT_layoutString and what it calls, text+0xdb02 ---- */

static const char *str;
static u16 seg_start, seg_end, used_width, avail_width, win_right;

static void emit_line(u16 from)
{
    for (; from < seg_end && str[from]; from++)
        tx_putch((u8)str[from]);
}

static void emit_justified(void)
{
    u16 u = seg_start, gap, spaces, step, extra;
    u8 c;

    if (used_width < avail_width && str[seg_end - 1] != 0 && str[seg_end - 1] != '\n') {
        for (; str[seg_start] == ' '; seg_start++) {
            tx_putch(' ');
            used_width -= tx_width(' ');
        }
        while ((c = (u8)str[seg_start]) != ' ') {
            tx_putch(c);
            used_width -= tx_width(c);
            seg_start++;
        }
        gap = (u16)(win_right - (u16)cur->x + 1) - used_width;
        spaces = 0;
        for (u = seg_start; u < seg_end; u++)
            if (str[u] == ' ')
                spaces++;
        u = seg_start;
        if (spaces) {
            step = (gap / spaces) & 0xFF;
            extra = (gap % spaces) & 0xFF;
            for (; u < seg_end; u++) {
                c = (u8)str[u];
                if (c == 0)
                    break;
                tx_putch(c);
                if (c == ' ') {
                    cur->x += (s16)step;
                    if (extra) {
                        extra--;
                        cur->x++;
                    }
                }
            }
            return;
        }
    }
    emit_line(u);
}

void tx_wrapped(void)                                   /* TXT_printWrapped(the window's string) */
{
    u16 pos = 0, u, x;
    u8 c;

    str = cur->buf;
    win_right = (u16)cur->rect->right;
    for (;;) {
        seg_start = seg_end = pos;
        u = pos;
        if (str[pos]) {                 /* the line has its first word whatever its width */
            do {
                c = (u8)str[u];
                seg_end = u + 1;
                if (c == 0 || c == '\n')
                    break;
                seg_end = u;
                u++;
            } while (c != ' ');
        }
        x = (u16)cur->x;
        u = pos;
        do {                            /* and as many more as fit */
            c = (u8)str[u];
            if (c == 0 || c == '\n') {
                seg_end = u + 1;
                break;
            }
            if (c == ' ')
                seg_end = u;
            u++;
            x += tx_width(c);
        } while (x < win_right);
        avail_width = win_right - (u16)cur->x + 1;
        used_width = 0;
        for (u = pos; u < seg_end; u++)
            used_width += tx_width((u8)str[u]);
        if (cur->align == 0) {
            emit_line(seg_start);
        } else if (cur->align == 1) {   /* to the right */
            x = (u16)cur->rect->left;
            if (str[seg_start] && used_width <= avail_width)
                x = win_right - used_width + 1;
            cur->x = (s16)x;
            emit_line(seg_start);
        } else if (cur->align == 2) {   /* in the middle */
            if (str[seg_start] && used_width <= avail_width)
                cur->x += (s16)((u16)(avail_width - used_width + 1) >> 1);
            emit_line(seg_start);
        } else {
            emit_justified();
        }
        pos = seg_end;
        c = (u8)str[seg_end - 1];
        if (c != 0 && c != '\n') {
            newline();
            while (str[pos] == ' ')
                pos++;
        }
        if (c == 0)
            return;
    }
}
