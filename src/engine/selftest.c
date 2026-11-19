/* selftest.c - the tile blitters checked against each other (selftest.h).
 *
 * Two areas of the back page, 18 lines of 12 bytes each: the tile's cell
 * (16 lines of 8 bytes) with one line above and below and 2 bytes either
 * side. Both get the same pattern, the assembly draws into one and the C
 * reference into the other, and every byte must agree, so a stray write
 * next to the cell shows as well as a wrong pixel. */
#include "selftest.h"
#include "tiles.h"
#include "video.h"
#include "farmem.h"

#define AREA_LINES 18
#define AREA_BYTES 12
#define ASM_X 16                        /* the cells' pixel positions */
#define C_X   96
#define CELL_Y 8

u16 st_bad;
u16 st_first = 0xFFFF;
u16 st_drawn;
u16 *st_sum;

/* The background: the byte at line l, column c of a cell (-1 <= l <= 16,
 * -2 <= c <= 9) is l * 29 + c * 7 + $35. Kept in step with
 * tests/host/test_tiles.py. */
static void pattern(u8 *area)
{
    s16 l, c;
    u8 v;

    for (l = -1; l <= 16; l++) {
        v = (u8)(l * 29 - 14 + 0x35);
        for (c = 0; c < AREA_BYTES; c++) {
            area[c] = v;
            v += 7;
        }
        area += GR_LINE_BYTES;
    }
}

static u16 differ(u8 *a, u8 *b)
{
    u16 l, c;

    for (l = 0; l < AREA_LINES; l++) {
        for (c = 0; c < AREA_BYTES; c++)
            if (a[c] != b[c])
                return 1;
        a += GR_LINE_BYTES;
        b += GR_LINE_BYTES;
    }
    return 0;
}

/* Draw tile t both ways, x 8 pixels further right when shift is set;
 * 1 if the two areas differ. */
static u16 both(u16 t, u16 shift)
{
    u8 *a = gr_back + (CELL_Y - 1) * GR_LINE_BYTES + (ASM_X >> 1) - 2;
    u8 *b = gr_back + (CELL_Y - 1) * GR_LINE_BYTES + (C_X >> 1) - 2;

    if (shift) {
        a += 4;
        b += 4;
        shift = 8;
    }
    pattern(a);
    pattern(b);
    gr_put_tile(gr_back, t, ASM_X + shift, CELL_Y);
    gr_put_tile_c(gr_back, t, C_X + shift, CELL_Y);
    st_drawn++;
    if (differ(a, b)) {
        st_bad++;
        if (st_first == 0xFFFF)
            st_first = t;
        return 1;
    }
    return 0;
}

u16 selftest_tiles(void)
{
    u8 keep = tile_frame;
    u16 t, l, c, sum, run, shift;
    u8 *cell;

    if (st_sum == 0)
        st_sum = (u16 *)far_alloc((u32)NTILES * 4);
    st_bad = 0;
    st_drawn = 0;
    st_first = 0xFFFF;
    for (t = 0; t < NTILES; t++) {
        tile_frame = (u8)(t & 7);
        shift = (t >> 3) & 1;
        both(t, shift);
        cell = gr_back + CELL_Y * GR_LINE_BYTES + ((C_X + (shift ? 8 : 0)) >> 1);
        sum = run = 0;
        for (l = 0; l < 16; l++) {
            for (c = 0; c < 8; c++) {
                sum += cell[c];
                run += sum;
            }
            cell += GR_LINE_BYTES;
        }
        if (st_sum) {
            st_sum[t * 2] = sum;
            st_sum[t * 2 + 1] = run;
        }
        if (tile_rec[t][2] & TK_OVERLAY) {
            for (l = 0; l < 8; l++) {
                tile_frame = (u8)l;
                both(t, !shift);
            }
        }
    }
    tile_frame = keep;
    return st_bad;
}
