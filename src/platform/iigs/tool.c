/* Toolbox calls, each returning the tool error (0: none). tool_call, the
 * dispatcher itself, mm_master_id and cursor shielding are
 * src/platform/gsos/gsos.c's and asm/gs_glue.s's; QuickDraw II's direct
 * page is noted for the shield in gs_qd_dp. (From the Monkey Island port,
 * minus its ProDOS 8 loader paths.) */
#include "iigs_tool.h"

extern unsigned short gs_qd_dp;

#define HI(x) ((unsigned short)((unsigned long)(x) >> 16))
#define LO(x) ((unsigned short)(unsigned long)(x))
#define LONG_OUT(o) ((unsigned long)(o)[0] | ((unsigned long)(o)[1] << 16))

static unsigned short call0(unsigned short num)
{
    return tool_call(num, 0, 0, 0, 0);
}

static unsigned short call_w(unsigned short num, unsigned short a)
{
    return tool_call(num, &a, 1, 0, 0);
}

static unsigned short call_h(unsigned short num, Handle h)
{
    unsigned short in[2];
    in[0] = HI(h);
    in[1] = LO(h);
    return tool_call(num, in, 2, 0, 0);
}

static unsigned short call_long_result(unsigned short num, unsigned long *r)
{
    unsigned short out[2], err;
    err = tool_call(num, 0, 0, out, 2);
    *r = LONG_OUT(out);
    return err;
}

/* ---- Memory Manager ----------------------------------------------------- */

unsigned short mm_new_handle(unsigned long size, unsigned short id,
                             unsigned short attr, unsigned long addr, Handle *h)
{
    unsigned short in[6], out[2], err;
    in[0] = HI(size);
    in[1] = LO(size);
    in[2] = id;
    in[3] = attr;
    in[4] = HI(addr);
    in[5] = LO(addr);
    err = tool_call(0x0902, in, 6, out, 2);
    *h = err ? (Handle)0 : (Handle)LONG_OUT(out);
    return err;
}

unsigned short mm_dispose_handle(Handle h) { return call_h(0x1002, h); }
unsigned short mm_dispose_all(unsigned short id) { return call_w(0x1102, id); }
unsigned short mm_hlock(Handle h) { return call_h(0x2002, h); }
unsigned short mm_hunlock(Handle h) { return call_h(0x2202, h); }
unsigned short mm_purge_handle(Handle h) { return call_h(0x1202, h); }
unsigned short mm_compact_mem(void) { return call0(0x1F02); }

unsigned short mm_set_purge(unsigned short level, Handle h)
{
    unsigned short in[3];
    in[0] = level;
    in[1] = HI(h);
    in[2] = LO(h);
    return tool_call(0x2402, in, 3, 0, 0);
}

unsigned short mm_get_handle_size(Handle h, unsigned long *size)
{
    unsigned short in[2], out[2], err;
    in[0] = HI(h);
    in[1] = LO(h);
    err = tool_call(0x1802, in, 2, out, 2);
    *size = LONG_OUT(out);
    return err;
}

unsigned short mm_free_mem(unsigned long *b) { return call_long_result(0x1B02, b); }
unsigned short mm_max_block(unsigned long *b) { return call_long_result(0x1C02, b); }
unsigned short mm_total_mem(unsigned long *b) { return call_long_result(0x1D02, b); }


/* ---- QuickDraw II ------------------------------------------------------- */

unsigned short qd_startup(unsigned short dp, unsigned short master_scb,
                          unsigned short max_width, unsigned short id)
{
    unsigned short in[4], err;
    in[0] = dp;
    in[1] = master_scb;
    in[2] = max_width;
    in[3] = id;
    err = tool_call(0x0204, in, 4, 0, 0);
    if (!err)
        gs_qd_dp = dp;
    return err;
}

unsigned short qd_shutdown(void)
{
    gs_qd_dp = 0;
    return call0(0x0304);
}

unsigned short qd_set_color_table(unsigned short table, const unsigned short *colors)
{
    unsigned short in[3];
    in[0] = table;
    in[1] = HI(colors);
    in[2] = LO(colors);
    return tool_call(0x0E04, in, 3, 0, 0);
}

unsigned short qd_set_all_scbs(unsigned short scb) { return call_w(0x1404, scb); }
unsigned short qd_clear_screen(unsigned short c) { return call_w(0x1504, c); }
unsigned short qd_graf_on(void) { return call0(0x0A04); }
unsigned short qd_graf_off(void) { return call0(0x0B04); }
unsigned short qd_init_cursor(void) { return call0(0xCA04); }
unsigned short qd_show_cursor(void) { return call0(0x9104); }
unsigned short qd_hide_cursor(void) { return call0(0x9004); }

unsigned short qd_set_cursor(const void *cursor)
{
    unsigned short in[2];
    in[0] = HI(cursor);
    in[1] = LO(cursor);
    return tool_call(0x8E04, in, 2, 0, 0);
}


/* ---- Event Manager, Misc Tools ------------------------------------------ */

unsigned short em_startup(unsigned short dp, unsigned short queue_size,
                          short xmin, short xmax, short ymin, short ymax,
                          unsigned short id)
{
    unsigned short in[7];
    in[0] = dp;
    in[1] = queue_size;
    in[2] = (unsigned short)xmin;
    in[3] = (unsigned short)xmax;
    in[4] = (unsigned short)ymin;
    in[5] = (unsigned short)ymax;
    in[6] = id;
    return tool_call(0x0206, in, 7, 0, 0);
}

unsigned short em_shutdown(void) { return call0(0x0306); }

unsigned short em_get_next_event(unsigned short mask, EventRecord *ev,
                                 unsigned short *got)
{
    unsigned short in[3], out[1], err;
    in[0] = mask;
    in[1] = HI(ev);
    in[2] = LO(ev);
    err = tool_call(0x0A06, in, 3, out, 1);
    *got = out[0] != 0;
    return err;
}

/* EventAvail: the next event of the mask without taking it; with none,
 * a null event, which still says where the mouse is and whether its
 * buttons are down. */
unsigned short em_event_avail(unsigned short mask, EventRecord *ev,
                              unsigned short *got)
{
    unsigned short in[3], out[1], err;
    in[0] = mask;
    in[1] = HI(ev);
    in[2] = LO(ev);
    err = tool_call(0x0B06, in, 3, out, 1);
    *got = out[0] != 0;
    return err;
}

unsigned short em_flush_events(unsigned short mask, unsigned short stop_mask)
{
    unsigned short in[2], out[1];
    in[0] = mask;
    in[1] = stop_mask;
    return tool_call(0x1506, in, 2, out, 1);
}

unsigned short mt_get_tick(unsigned long *ticks) { return call_long_result(0x2503, ticks); }

/* ReadTimeHex: the four words it leaves, as they come off the stack. */
unsigned short mt_read_time_hex(unsigned short *words)
{
    return tool_call(0x0D03, 0, 0, words, 4);
}

static unsigned short call_long(unsigned short num, unsigned long v)
{
    unsigned short in[2];
    in[0] = HI(v);
    in[1] = LO(v);
    return tool_call(num, in, 2, 0, 0);
}

unsigned short mt_set_heartbeat(unsigned long task) { return call_long(0x1203, task); }
unsigned short mt_del_heartbeat(unsigned long task) { return call_long(0x1303, task); }
unsigned short mt_int_source(unsigned short src) { return call_w(0x2303, src); }
