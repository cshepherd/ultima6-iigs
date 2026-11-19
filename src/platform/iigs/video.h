/* video.h - the display: super hi-res 320x200, 16 colours, and the back
 * page the game composes the map view in. */
#ifndef VIDEO_H
#define VIDEO_H

#include "u6types.h"

#define GR_LINE_BYTES 160               /* a line: 320 pixels, two to a byte */
#define GR_LINES      200
#define GR_PAGE_BYTES 32000

/* The two surfaces, both 160 bytes a line, left pixel in the high nibble.
 * gr_screen is the super hi-res buffer itself ($E1:2000). gr_back is the
 * game's second page: the ST allocated 32,000 bytes for it (DAT_000575d2),
 * drew tiles into it (GR_42_putTileOffscreen) and copied finished
 * rectangles to the screen (GR_45_blitToScreen). */
extern u8 *gr_screen;
extern u8 *gr_back;

/* Tools up (QuickDraw II, Event Manager), the screen cleared and shown,
 * the back page allocated; id is the Memory Manager ID to allocate under.
 * Returns a tool error, 0 for none. */
u16 video_init(u16 id);
void video_shutdown(void);

/* 16 colour words ($0RGB) to palette 0, which every line uses. */
void video_set_palette(const u16 *colours);

/* Copy the rectangle of pixels [x0, x1) x [y0, y1) from the back page to
 * the screen, same place. x0 and x1 are rounded out to whole bytes. */
void gr_back_to_screen(s16 x0, s16 y0, s16 x1, s16 y1);

/* rows lines of n bytes (n even) from src to dst, each a page line apart,
 * low addresses first: within one page, a scroll up. */
void gr_copy_rows(u8 *dst, u8 *src, u16 n, u16 rows);

/* Fill a whole page with one colour (0-15). */
void gr_clear(u8 *page, u16 colour);

#endif
