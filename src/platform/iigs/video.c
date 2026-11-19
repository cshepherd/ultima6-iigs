/* video.c - super hi-res set-up and the page copy (video.h).
 *
 * The ST game ran in low resolution, 320x200 in 16 colours: the IIGS's
 * 320 mode with one palette, so screen coordinates and colour numbers
 * carry over unchanged. Only the pixel layout differs (the ST's four
 * interleaved bitplanes against two 4-bit pixels a byte), and the
 * converted assets are already in the IIGS layout (tools/u6/tiles.py). */
#include "video.h"
#include "iigs_tool.h"

#define SHR_PIXELS  0xE12000UL
#define SHR_PALETTE 0xE19E00UL

u8 *gr_screen;
u8 *gr_back;

static Handle back_handle, dp_handle;

void *far_ptr(u32 addr)
{
    volatile u32 v = addr;
    return (void *)v;
}

u16 video_init(u16 id)
{
    u16 err, qd_dp;

    /* QuickDraw II's direct page (3 pages) and the Event Manager's (1):
     * one block in bank $00, page-aligned. */
    err = mm_new_handle(0x400, id, attrLocked | attrFixed | attrBank | attrPage | attrNoCross,
                        0, &dp_handle);
    if (err)
        return err;
    qd_dp = (u16)(u32)*dp_handle;
    err = qd_startup(qd_dp, 0x00, 160, id);     /* 320 mode */
    if (err)
        return err;
    err = em_startup(qd_dp + 0x300, 20, 0, 319, 0, 199, id);
    if (err)
        return err;
    /* The back page: inside one bank, like every object (u6types.h). */
    err = mm_new_handle(GR_PAGE_BYTES, id, attrLocked | attrFixed | attrNoCross, 0, &back_handle);
    if (err)
        return err;
    gr_back = (u8 *)*back_handle;
    gr_screen = (u8 *)far_ptr(SHR_PIXELS);
    err = qd_set_all_scbs(0x00);                /* every line: 320 mode, palette 0 */
    qd_init_cursor();
    qd_hide_cursor();
    gr_clear(gr_screen, 0);
    gr_clear(gr_back, 0);
    if (!err)
        err = qd_graf_on();
    return err;
}

void video_shutdown(void)
{
    em_shutdown();
    qd_shutdown();
    if (back_handle)
        mm_dispose_handle(back_handle);
    if (dp_handle)
        mm_dispose_handle(dp_handle);
    back_handle = dp_handle = 0;
}

void video_set_palette(const u16 *colours)
{
    u16 *shr = (u16 *)far_ptr(SHR_PALETTE);
    u16 i;

    for (i = 0; i < 16; i++)
        shr[i] = colours[i] & 0x0FFF;
}

void gr_clear(u8 *page, u16 colour)
{
    u16 *p = (u16 *)page;
    u16 fill = (colour & 15) * 0x1111;
    u16 n;

    for (n = GR_PAGE_BYTES / 2; n; n--)
        *p++ = fill;
}

#ifdef GR_C
void gr_back_to_screen(s16 x0, s16 y0, s16 x1, s16 y1)
{
    u16 first = (u16)x0 >> 1, n = (((u16)x1 + 1) >> 1) - first, i;
    u8 *src = gr_back + (u16)y0 * GR_LINE_BYTES + first;
    u8 *dst = gr_screen + (u16)y0 * GR_LINE_BYTES + first;

    for (; y0 < y1; y0++) {
        for (i = 0; i < n; i++)
            dst[i] = src[i];
        src += GR_LINE_BYTES;
        dst += GR_LINE_BYTES;
    }
}

void gr_copy_rows(u8 *dst, u8 *src, u16 n, u16 rows)
{
    u16 i;

    for (; rows; rows--) {
        for (i = 0; i < n; i++)
            dst[i] = src[i];
        dst += GR_LINE_BYTES;
        src += GR_LINE_BYTES;
    }
}
#endif
