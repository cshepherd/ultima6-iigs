/* Apple IIGS Toolbox calls from C.
 *
 * Every call goes through tool_call (asm/gs_glue.s), which pushes the
 * words, dispatches through $E1:0000 and pops the results, so each wrapper
 * can return the tool error code (0 = ok).
 *
 * Handles are 32-bit pointers to a master pointer. A handle that is not
 * locked may move (CompactMem, any allocation) or be purged; never keep
 * a dereferenced pointer across a call that can allocate unless the
 * handle is locked.
 */
#ifndef IIGS_TOOL_H
#define IIGS_TOOL_H

typedef void **Handle;

/* Raw call: `in` holds nin words in push order (a long is pushed high
 * word first); `out` receives nout result words in pull order (a long
 * result arrives low word first). */
unsigned short tool_call(unsigned short num, const unsigned short *in,
                         unsigned short nin, unsigned short *out,
                         unsigned short nout);

/* Memory Manager attribute bits (Toolbox Reference vol. 1, fig. 12-8). */
#define attrLocked  0x8000u
#define attrFixed   0x4000u
#define attrPurge1  0x0100u
#define attrPurge2  0x0200u
#define attrPurge3  0x0300u
#define attrNoCross 0x0010u
#define attrNoSpec  0x0008u
#define attrPage    0x0004u
#define attrAddr    0x0002u
#define attrBank    0x0001u

unsigned short mm_new_handle(unsigned long size, unsigned short id,
                             unsigned short attr, unsigned long addr, Handle *h);
unsigned short mm_dispose_handle(Handle h);
unsigned short mm_dispose_all(unsigned short id);
unsigned short mm_hlock(Handle h);
unsigned short mm_hunlock(Handle h);
unsigned short mm_set_purge(unsigned short level, Handle h);
unsigned short mm_purge_handle(Handle h);
unsigned short mm_compact_mem(void);
unsigned short mm_get_handle_size(Handle h, unsigned long *size);
unsigned short mm_free_mem(unsigned long *bytes);
unsigned short mm_max_block(unsigned long *bytes);
unsigned short mm_total_mem(unsigned long *bytes);

/* The GS/OS Loader's user ID for the program; what we allocate goes under
 * IDs derived from it (MM_AUX, IIGS TN #17), so DisposeAll on one of them
 * never frees the program. */
unsigned short mm_master_id(void);
#define MM_AUX(id, n) ((unsigned short)(((id) & 0xF0FFu) | ((n) << 8)))

unsigned short qd_startup(unsigned short dp, unsigned short master_scb,
                          unsigned short max_width, unsigned short id);
unsigned short qd_shutdown(void);
unsigned short qd_set_color_table(unsigned short table, const unsigned short *colors);
unsigned short qd_set_all_scbs(unsigned short scb);
unsigned short qd_clear_screen(unsigned short color_word);
unsigned short qd_graf_on(void);
unsigned short qd_graf_off(void);
unsigned short qd_init_cursor(void);
unsigned short qd_show_cursor(void);
unsigned short qd_hide_cursor(void);
/* SetCursor: a cursor record (height, width in words, image, mask, hot
 * spot v, h). QuickDraw keeps the pointer: the record must stay put. */
unsigned short qd_set_cursor(const void *cursor);

/* Event Manager. */
typedef struct {
    unsigned short what;
    unsigned long message;
    unsigned long when;
    short where_v, where_h;
    unsigned short modifiers;
} EventRecord;

#define nullEvt      0
#define mouseDownEvt 1
#define mouseUpEvt   2
#define keyDownEvt   3
#define autoKeyEvt   5
#define everyEvent   0xFFFFu

unsigned short em_startup(unsigned short dp, unsigned short queue_size,
                          short xmin, short xmax, short ymin, short ymax,
                          unsigned short id);
unsigned short em_shutdown(void);
/* *got = 1 if an event was returned. */
unsigned short em_get_next_event(unsigned short mask, EventRecord *ev,
                                 unsigned short *got);
unsigned short em_event_avail(unsigned short mask, EventRecord *ev,
                              unsigned short *got);
unsigned short em_flush_events(unsigned short mask, unsigned short stop_mask);
unsigned short mt_get_tick(unsigned long *ticks);
/* ReadTimeHex: four words as they come off the stack: second (low byte)
 * and minute; hour and year - 1900; day - 1 and month - 1; a zero byte
 * and the day of the week. */
unsigned short mt_read_time_hex(unsigned short *words);
/* Heartbeat tasks (a record: link, count, $A55A, code) and IntSource
 * (2: enable VBL interrupts). task is a 24-bit address. */
unsigned short mt_set_heartbeat(unsigned long task);
unsigned short mt_del_heartbeat(unsigned long task);
unsigned short mt_int_source(unsigned short src);

/* QuickDraw II cursor shielding (TN #34) around direct framebuffer
 * writes. Calls must alternate: shield, draw, unshield. Coordinates are
 * global 320-mode pixels; bottom/right are exclusive. Requires
 * qd_startup() to have succeeded. */
void qd_shield(short top, short left, short bottom, short right);
void qd_unshield(void);

#endif
