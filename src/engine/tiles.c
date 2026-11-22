/* tiles.c - loading TILES.GS and drawing tiles (tiles.h).
 *
 * The ST kept its tiles as bitplane words and built each pixel at draw
 * time (GAME.PRG fun_0323e8, GR_2D_putTile). Here tools/u6/tiles.py has
 * already turned every tile into super hi-res bytes, with a ready mask
 * for the ones with holes, so drawing a line is a copy, or an AND and an
 * OR. The file comes in pages of at most 32 KB, each read into a block
 * of its own that lies inside one bank (u6types.h). */
#include <string.h>
#include "tiles.h"
#include "video.h"
#include "pfile.h"
#include "iigs_tool.h"

#define MAX_PAGES 32

u8 **tile_rec;
u8 tile_frame;
u32 tiles_bytes;

static u8 *page_base[MAX_PAGES];

/* The shores, tiles 16-47: each shows a water tile through a mask, and
 * the file has it once for each picture the water can show (tools/u6/
 * tiles.py). All the water tiles step together, so the picture that
 * fitted the last shore is tried first for the next. */
#define MAX_SHORE_PICTURES 8

struct shore_picture {
    u8 *water;                          /* the water picture's record */
    u8 *rec;                            /* the shore's, to go with it */
};

struct shore {
    u16 tile, water;
    struct shore_picture picture[MAX_SHORE_PICTURES];
};

static struct shore *shores;            /* in far memory */
static u16 nshores, shore_pictures, shore_hint;

struct tiles_head {                     /* TILES.GS, the first 44 bytes */
    char magic[4];
    u16 version, tiles, pages, page_max;
    u16 palette[16];
};

struct page_entry {
    u32 offset;
    u16 size, pad;
};

struct tile_entry {
    u16 offset;
    u8 page, kind;
};

struct shore_entry {                    /* a shore's picture in the file */
    u16 picture;
    u16 offset;
    u8 page, kind;
};

/* In place of the ST's tile loader, GAME.PRG text+0x323e8. */
u16 tiles_load(u16 id)
{
    static struct tiles_head head;
    static struct page_entry pages[MAX_PAGES];
    static struct tile_entry entry;
    static struct shore_entry sentry;
    static u16 counts[2], pair[2];
    struct shore *sh;
    char path[32];
    Handle h;
    u16 err, i, k;
    int fd;

    pf_data_path("tiles.gs", path, sizeof path);
    fd = pf_open(path, PF_READ);
    if (fd < 0)
        return pf_last_error();
    err = TILES_E_FORMAT;
    if (pf_read(fd, &head, sizeof head) != sizeof head)
        goto out;
    if (memcmp(head.magic, "U6GT", 4) != 0 || head.version != 2 || head.tiles != NTILES
        || head.pages == 0 || head.pages > MAX_PAGES)
        goto out;
    if (pf_read(fd, pages, (u32)head.pages * 8) != (u32)head.pages * 8)
        goto out;
    err = mm_new_handle((u32)NTILES * 4, id, attrLocked | attrFixed | attrNoCross, 0, &h);
    if (err)
        goto out;
    tile_rec = (u8 **)*h;
    for (i = 0; i < head.pages; i++) {
        err = mm_new_handle(pages[i].size, id, attrLocked | attrFixed | attrNoCross, 0, &h);
        if (err)
            goto out;
        page_base[i] = (u8 *)*h;
        tiles_bytes += pages[i].size;
    }
    err = TILES_E_FORMAT;
    for (i = 0; i < NTILES; i++) {
        if (pf_read(fd, &entry, 4) != 4 || entry.page >= head.pages
            || entry.offset >= pages[entry.page].size)
            goto out;
        tile_rec[i] = page_base[entry.page] + entry.offset;
    }
    if (pf_read(fd, counts, 4) != 4 || counts[1] == 0 || counts[1] > MAX_SHORE_PICTURES)
        goto out;
    err = mm_new_handle((u32)counts[0] * sizeof(struct shore), id,
                        attrLocked | attrFixed | attrNoCross, 0, &h);
    if (err)
        goto out;
    shores = (struct shore *)*h;
    err = TILES_E_FORMAT;
    for (i = 0; i < counts[0]; i++) {
        sh = &shores[i];
        if (pf_read(fd, pair, 4) != 4 || pair[0] >= NTILES || pair[1] >= NTILES)
            goto out;
        sh->tile = pair[0];
        sh->water = pair[1];
        for (k = 0; k < counts[1]; k++) {
            if (pf_read(fd, &sentry, 6) != 6 || sentry.picture >= NTILES
                || sentry.page >= head.pages || sentry.offset >= pages[sentry.page].size)
                goto out;
            sh->picture[k].water = tile_rec[sentry.picture];
            sh->picture[k].rec = page_base[sentry.page] + sentry.offset;
        }
    }
    nshores = counts[0];
    shore_pictures = counts[1];
    for (i = 0; i < head.pages; i++) {
        if (pf_seek(fd, (long)pages[i].offset, PF_SEEK_SET) != 0
            || pf_read(fd, page_base[i], pages[i].size) != pages[i].size)
            goto out;
    }
    video_set_palette(head.palette);
    err = 0;
out:
    pf_close(fd);
    return err;
}

/* GR_4B, GAME.PRG text+0x32222. */
void tile_remap(u16 to, u16 from)
{
    if (from < 0x200)
        tile_rec[to] = tile_rec[from];
}

/* GR_3F, GAME.PRG text+0x322ca: bring the shores up to date with the
 * water, after the animations have stepped. The ST copies the water's
 * picture into each shore's through a mask; here each shore's tile is
 * pointed at the record made for that picture. */
void tile_shores(void)
{
    struct shore *sh = shores;
    u8 *now;
    u16 i, k, n;

    for (i = nshores; i; i--, sh++) {
        now = tile_rec[sh->water];
        k = shore_hint;
        for (n = shore_pictures; n; n--) {
            if (sh->picture[k].water == now) {
                tile_rec[sh->tile] = sh->picture[k].rec;
                shore_hint = k;
                break;
            }
            if (++k == shore_pictures)
                k = 0;
        }
    }
}

/* The reference for asm/gr_blit.s gr_put_tile. */
void gr_put_tile_c(u8 *page, u16 tile, s16 x, s16 y)
{
    u8 *rec = tile_rec[tile & TILE_MASK];
    u8 *dst, *over;
    u16 h, kind, i;

    dst = page + ((u16)y + rec[0]) * GR_LINE_BYTES + ((u16)x >> 1) + rec[3];
    h = rec[1];
    kind = rec[2];
    rec += 4;
    switch (kind & TK_KIND) {
    case TK_OPAQUE:
        for (; h; h--) {
            for (i = 0; i < 8; i++)
                dst[i] = rec[i];
            rec += 8;
            dst += GR_LINE_BYTES;
        }
        break;
    case TK_WIDE:
        for (; h; h--) {
            for (i = 0; i < 8; i++)
                dst[i] = (dst[i] & rec[i]) | rec[8 + i];
            rec += 16;
            dst += GR_LINE_BYTES;
        }
        break;
    default:
        for (; h; h--) {
            for (i = 0; i < 4; i++)
                dst[i] = (dst[i] & rec[i]) | rec[4 + i];
            rec += 8;
            dst += GR_LINE_BYTES;
        }
        break;
    }
    if (kind & TK_REPLACE) {
        /* The PC-98's: the frame's colours in place of some pixels. */
        h = rec[1];
        dst = page + ((u16)y + rec[0]) * GR_LINE_BYTES + ((u16)x >> 1);
        over = rec + 2 + (u16)tile_frame * h * 16;
        for (; h; h--) {
            for (i = 0; i < 8; i++)
                dst[i] = (dst[i] & over[i]) | over[8 + i];
            over += 16;
            dst += GR_LINE_BYTES;
        }
    } else if (kind & TK_OVERLAY) {
        /* The ST ORs the frame's bits into bitplane 3 of the tile's 16
         * pixels: colour bit 3, a nibble of 8 here. */
        h = rec[1];
        dst = page + ((u16)y + rec[0]) * GR_LINE_BYTES + ((u16)x >> 1);
        over = rec + 2 + (u16)tile_frame * h * 8;
        for (; h; h--) {
            for (i = 0; i < 8; i++)
                dst[i] |= over[i];
            over += 8;
            dst += GR_LINE_BYTES;
        }
    }
}

/* GR_2D_putTile's other mode, GAME.PRG text+0x326a2: with bits 11-12 of
 * the tile number set, what is drawn of a masked tile is not its picture
 * but its black: the pixels inside its outline that are colour 0, in one
 * colour (11, 4 or 3), and nothing else. The game draws people that way
 * under their picture when invisible, protected or cursed (ShowObjects,
 * seg_1184.c). A tile without a mask is drawn as ever, as on the ST.
 * (The ST draws a right-half tile's black 8 pixels left of its picture;
 * here it is under it.) gr_put_tile comes here for these. */
void gr_put_tile_mode(u8 *page, u16 tile, s16 x, s16 y)
{
    u8 *rec = tile_rec[tile & TILE_MASK];
    u8 *dst;
    u16 h, kind = rec[2] & TK_KIND, n, i;
    u8 both, m, p, keep;

    if (kind == TK_OPAQUE) {
        gr_put_tile(page, tile & TILE_MASK, x, y);
        return;
    }
    both = (tile & 0xF800) == 0x0800 ? 0xBB : (tile & 0xF800) == 0x1000 ? 0x44 : 0x33;
    dst = page + ((u16)y + rec[0]) * GR_LINE_BYTES + ((u16)x >> 1) + rec[3];
    h = rec[1];
    n = kind == TK_WIDE ? 8 : 4;        /* bytes of mask, then as many of pixels */
    rec += 4;
    for (; h; h--) {
        for (i = 0; i < n; i++) {
            m = rec[i];
            p = rec[n + i];
            keep = 0;                   /* the pixels to leave alone */
            if ((m | p) & 0xF0)
                keep = 0xF0;
            if ((m | p) & 0x0F)
                keep |= 0x0F;
            dst[i] = (dst[i] & keep) | (both & (u8)~keep);
        }
        rec += n + n;
        dst += GR_LINE_BYTES;
    }
}

#ifdef GR_C
void gr_put_tile(u8 *page, u16 tile, s16 x, s16 y)
{
    if (tile & TILE_MODE)
        gr_put_tile_mode(page, tile, x, y);
    else
        gr_put_tile_c(page, tile, x, y);
}
#endif
