/* gr.h - the game's graphics-driver calls, by the names its source uses.
 *
 * In the MS-DOS source (reference/u6-decompiled/SRC/gr.h) GR_xx(...) is a
 * call through the graphics driver's jump table, entry xx. The ST linked
 * its driver in, and the decompilation names the routines GR_xx_<what>;
 * the functions here take those names, with ours where the ST has none.
 * Game code keeps writing GR_xx(...).
 *
 * Coordinates are pixels on the 320x200 screen, colours 0-15, and both
 * ends of a rectangle are inside it (x0..x1, y0..y1), as the game passes
 * them. Implemented in src/engine/gr.c, sprite.c, tiles.c and
 * asm/gr_blit.s. */
#ifndef GR_H
#define GR_H

#include "tiles.h"
#include "video.h"
#include "viewcache.h"

/* The driver's record, which the game reads and writes through D_ECC4.
 * Only the fields the game touches mean anything here. */
struct tGr {
	unsigned char _00[6];
	void *_06;              /* character data (U6.CH): 256 x 8 bytes */
	unsigned char _0a, _0b; /* text foreground / background colour */
	unsigned char _0c;
	unsigned char _0d;
	unsigned char _0e;      /* tile animation: on/off */
	unsigned char _0f;
	void (*_10)();
	unsigned char _14[8];
	void *_1c;
	void *_20;
	void (*_24)();
	void (*_28)();
	void (*_2c)();
	void (*_30)();
};

struct tPixmap {
	int width, height;
	unsigned char data[0x1000];
};

void GR_03_exit(void);
void GR_06_color(int c);
void GR_09_point(int x, int y);
void GR_12_fillRect(int x0, int y0, int x1, int y1);
void GR_15_moveRectY(int x0, int y0, int x1, int y1, int dy);
void GR_18_drawPixmap(void *p, int x, int y);
void GR_1E_putchar(int ch, int x, int y);
void GR_27_x(int a);
void GR_33_makeSprite(int i, int tile, int angle, int cx, int cy);
void GR_36_putSprite(int i, int x, int y);
void GR_39_saveUnder(int i, int x, int y);
void GR_45_blitToScreen(int x0, int y0, int x1, int y1, int a, int b);
void GR_48_fadeToScreen(int x0, int y0, int x1, int y1);

#define GR_03()                 GR_03_exit()
#define GR_06(c)                GR_06_color(c)
#define GR_09(x, y)             GR_09_point((x), (y))
#define GR_12(x0, y0, x1, y1)   GR_12_fillRect((x0), (y0), (x1), (y1))
#define GR_15(x0, y0, x1, y1, dy) GR_15_moveRectY((x0), (y0), (x1), (y1), (dy))
#define GR_18(p, x, y)          GR_18_drawPixmap((p), (x), (y))
#define GR_1E(ch, x, y)         GR_1E_putchar((ch), (x), (y))
#define GR_27(a)                GR_27_x(a)
/* What the map view's cache must hear of (viewcache.h): drawing inside
 * the screen's map window, and any drawing on the back page. */
#define GR_IN_VIEW(x, y)        ((unsigned)(x) < 176 && (unsigned)(y) < 176)
#define GR_ON_SCREEN(x, y)      { if(GR_IN_VIEW(x, y)) view_scr_dirty = 1; }

/* GR_2D_putTile (GAME.PRG text+0x325ca): a tile on the screen. */
#define GR_2D(tile, x, y) \
	do { GR_ON_SCREEN(x, y) gr_put_tile(gr_screen, (tile), (x), (y)); } while(0)
/* Sprites (sprite.c). */
#define GR_33(i, tile, angle, cx, cy) GR_33_makeSprite((i), (tile), (angle), (cx), (cy))
#define GR_36(i, x, y)          GR_36_putSprite((i), (x), (y))
#define GR_39(i, x, y)          GR_39_saveUnder((i), (x), (y))
/* GR_3F (text+0x322ca): the shores follow the water's animation. */
#define GR_3F()                 tile_shores()
/* GR_42_putTileOffscreen (text+0x325c2): a tile on the back page. */
#define GR_42(tile, x, y) \
	do { view_back_dirty = 1; gr_put_tile(gr_back, (tile), (x), (y)); } while(0)
#define GR_45(x0, y0, x1, y1, a, b) GR_45_blitToScreen((x0), (y0), (x1), (y1), (a), (b))
#define GR_48(x0, y0, x1, y1)   GR_48_fadeToScreen((x0), (y0), (x1), (y1))
/* GR_4B (text+0x32222): show one tile as another's picture. */
#define GR_4B(to, from)         tile_remap((to), (from))
/* GR_4E: nothing on the ST (text+0x31b4e is a lone rts). */
#define GR_4E()

#endif
