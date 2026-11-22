/* mouse.c - the mouse and its pointer: the game's MOUSE_ calls
 * (src/game/mouse.h).
 *
 * On the ST the keyboard processor's packets move the pointer's position
 * (KBD_ikbdPacket, GAME.PRG text+0x36edc), the vertical blank interrupt
 * redraws the pointer where it now is (text+0x36b08), and MOUSE_SERVE
 * (text+0x36998) only copies position and buttons into the game's Mouse
 * record.
 *
 * Here the pointer is the system's cursor, as in the Monkey Island port:
 * the game's ten pointers are given to QuickDraw II as cursor records
 * (SetCursor), and the Event Manager moves the cursor with the mouse at
 * interrupt time, whatever the game is doing. What is left for this file:
 *
 * - keeping the cursor off what the game draws. The game draws straight
 *   into the screen's memory, and so does QuickDraw when it moves the
 *   cursor; the game says where it is about to draw (CON_mouseOffAt, a
 *   rectangle: mouse_keep_out) or that it draws anywhere (HideMouse:
 *   MOUSE_HIDE), and when it is done (MOUSE_SHOW). A rectangle is
 *   QuickDraw's ShieldCursor (TN #34): the cursor is taken away only if it
 *   is in it, or comes into it. They nest, by a count, as on the ST;
 *
 * - telling the game where the mouse is and what its buttons do
 *   (MOUSE_SERVE, once a frame; mouse_input, for the game's input loop,
 *   which is where clicks are taken from the Event Manager's queue, so
 *   that one made while the game was busy is not lost);
 *
 * - the pointer for the place: the game chooses (its own C_0C9C_01FB, as
 *   the ST's interrupt has it do) when the mouse has moved.
 *
 * The ten pointers are pictures inside the ST program; the build takes
 * them from it (tools/u6/pointer.py, build/gen/pointer_tab.h). */
#include "u6types.h"
#include "video.h"
#include "iigs_tool.h"
#include "farmem.h"
#define far                             /* (the game's header is MS-DOS C) */
#define cdecl
#include "mouse.h"
#include "pfile.h"
#include "pointer_tab.h"

extern struct tMouse Mouse;             /* the game's record: buttons, x, y */
extern void C_0C9C_01FB(void);          /* the game: which pointer, for where it is */

#define btn0Up    0x0080                /* EventRecord modifiers: a button is up */
#define btn1Up    0x0040
#define appleKey  0x0100
#define optionKey 0x0800

s16 mouse_x, mouse_y;                   /* where the mouse is, 0-319, 0-199
                                         * (not static: tools/run_game.py steers by them) */
#define raw_x mouse_x
#define raw_y mouse_y
s16 mouse_shown;                        /* above 0: the pointer is to be seen */
#define shown mouse_shown
u8 mouse_line;                          /* the video counter at MOUSE_SERVE's last call */

/* ---- the pointers as QuickDraw II cursors ------------------------------- */

/* A cursor record for 320 mode: height, width in words, the image and then
 * the mask (height lines of that width each, four bits a pixel, and a
 * blank word at the end of every line: 16 pixels are 5 words), the hot
 * spot (v, h). Under the mask QuickDraw draws the complement of the
 * image's pixel, so the image holds colour ^ $F; outside it, image 0
 * leaves the screen alone. One record a pointer, in far memory, each in a
 * place of the largest's size. QuickDraw keeps the address it is given. */
#define CUR_WORDS 5
#define CUR_LINE  (CUR_WORDS * 2)
#define CUR_BYTES (4 + 2 * 16 * CUR_LINE + 4)
static u8 *records;
static u16 shape;                       /* the pointer the game wants */
static u16 shape_set = 0xFFFF;          /* the one QuickDraw has */

/* The pointers' colours are the ST's numbers. A volume whose palette is
 * not the ST's (the PC-98 edition's look, tools/u6/pc98.py) has
 * DATA/POINTERS.MAP: 16 bytes, the colour to draw for each. */
static u8 pointer_colour[16] = { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15 };

static void colour_map(void)
{
    char path[32];
    u8 map[16];
    u16 i;
    int fd;

    if (pf_data_path("pointers.map", path, sizeof path) != 0 || (fd = pf_open(path, PF_READ)) < 0)
        return;
    if (pf_read(fd, map, 16UL) == 16)
        for (i = 0; i < 16; i++)
            pointer_colour[i] = map[i] & 15;
    pf_close(fd);
}

static void prepare(void)
{
    u16 s, row, rows, i, m, at;
    u8 *r, *image, *mask, c;

    records = far_alloc_once((u32)POINTER_SHAPES * CUR_BYTES);  /* (all 0) */
    if (!records)
        return;
    colour_map();
    for (s = 0; s < POINTER_SHAPES; s++) {
        r = records + s * CUR_BYTES;
        rows = pointer_height[s];
        r[0] = (u8)rows;
        r[2] = CUR_WORDS;
        image = r + 4;
        mask = image + rows * CUR_LINE;
        for (row = 0; row < rows; row++) {
            m = pointer_mask[s * 16 + row];
            for (i = 0; m; i++, m <<= 1) {
                if (m & 0x8000) {
                    at = row * CUR_LINE + (i >> 1);
                    c = pointer_pix[s * 128 + row * 8 + (i >> 1)];
                    c = pointer_colour[(i & 1) ? (c & 15) : (c >> 4)] ^ 15;
                    if (i & 1) {
                        image[at] |= c;
                        mask[at] |= 0x0F;
                    } else {
                        image[at] |= (u8)(c << 4);
                        mask[at] |= 0xF0;
                    }
                }
            }
        }
        r = mask + rows * CUR_LINE;     /* the hot spot: where the mouse is in the picture */
        r[0] = (u8)-pointer_yoff[s];
        r[2] = (u8)-pointer_xoff[s];
    }
}

/* ---- seen, kept out of a rectangle, or hidden --------------------------- */

#define FREE     0                      /* QuickDraw shows it and moves it */
#define KEPT_OUT 1                      /* shielded: not in `keep`, for the moment */
#define HIDDEN   2                      /* HideCursor: nowhere */
u8 mouse_state = HIDDEN;                /* (video_init leaves the cursor hidden once;
                                         * not static: a test may want to see it) */
#define state mouse_state
static s16 keep[4];                     /* left, top, right, bottom, inclusive */

/* Give QuickDraw the pointer the game wants, if it has another. Not while
 * the cursor is shielded (SetCursor draws). */
static void use_shape(void)
{
    if (state == KEPT_OUT || shape == shape_set)
        return;
    if (!records)
        prepare();
    if (!records)
        return;                         /* (the system's arrow, then) */
    qd_set_cursor(records + shape * CUR_BYTES);
    shape_set = shape;
}

static void reveal(void)
{
    if (state == KEPT_OUT) {
        qd_unshield();
        state = FREE;
        use_shape();
    } else if (state == HIDDEN) {
        use_shape();
        qd_show_cursor();
        state = FREE;
    }
}

static void hide(void)
{
    if (state == KEPT_OUT)
        qd_unshield();
    if (state != HIDDEN)
        qd_hide_cursor();
    state = HIDDEN;
}

/* MOUSE_SHOW and MOUSE_HIDE, GAME.PRG text+0x36254 and +0x36248. */
MOUSE_SHOW()
{
    if (++shown == 1)
        reveal();
}

MOUSE_HIDE()
{
    if (shown == 1 || state == KEPT_OUT)
        hide();
    shown--;
}

/* The game is about to draw in the rectangle (CON_mouseOffAt, seg_0C9C.c;
 * inclusive corners): the pointer is not to be in it until MOUSE_SHOW.
 * The MS-DOS game asks MOUSE_IN_AREA and hides the pointer if it is there
 * now, which will not do for one that moves by itself; the ST hides it
 * always, which makes it flicker wherever it is. One level of this is a
 * shield; a second, for a rectangle not inside the first, hides. */
void mouse_keep_out(int x0, int y0, int x1, int y1)
{
    if (shown == 1) {
        if (x0 < 0) x0 = 0;
        if (y0 < 0) y0 = 0;
        if (x1 > 2 * GR_LINE_BYTES - 1) x1 = 2 * GR_LINE_BYTES - 1;
        if (y1 > GR_LINES - 1) y1 = GR_LINES - 1;
        keep[0] = x0;
        keep[1] = y0;
        keep[2] = x1;
        keep[3] = y1;
        qd_shield(y0, x0, y1 + 1, x1 + 1);
        state = KEPT_OUT;
    } else if (state == KEPT_OUT && (x0 < keep[0] || y0 < keep[1] || x1 > keep[2] || y1 > keep[3])) {
        hide();
    }
    shown--;
}

/* MOUSE_POINTER, GAME.PRG text+0x363d0: which pointer to show (the ST
 * takes the number alone; the MS-DOS game passes its pointer file too). */
MOUSE_POINTER(void far *data, unsigned index)
{
    if (index < POINTER_SHAPES) {
        shape = index;
        use_shape();
    }
}

/* A test's mouse. The game asks after the mouse in one place for its
 * commands, at the top of its input loop (CON_waitInput: MOUSE_INPUT, in
 * seg_0C9C.c), once each time round. A script says what the mouse is
 * doing from the n-th time on: where it is and which buttons are down (1
 * left, 2 right). The original is given the same script at the same
 * place (tools/oracle/st_frame.py capture --mouse), so that both games
 * see the same clicks at the same moments. With no script, mouse_input
 * is MOUSE_SERVE. */
#define MOUSE_SCRIPT 64
static u16 script[4 * MOUSE_SCRIPT];    /* per step: from which time, x, y, buttons */
static u16 script_n, script_i, input_n, script_buttons;
static s16 script_x, script_y;
static u8 scripted;
void mouse_frame(void);

void mouse_script(const u16 *steps, u16 n)
{
    u16 i;

    if (n > MOUSE_SCRIPT)
        n = MOUSE_SCRIPT;
    for (i = 0; i < 4 * n; i++)
        script[i] = steps[i];
    script_n = n;
    script_i = 0;
}

/* How many steps a test's script has (0: no script). */
u16 mouse_script_steps(void)
{
    return script_n;
}

/* Steps of the script not yet reached: the game is not "idle" for a test
 * while there are any (kbd.c). */
u16 mouse_script_left(void)
{
    return script_n - script_i;
}

/* A button's event from the Event Manager's queue (here, and kbd.c meets
 * them while it looks for keys). A press is kept, with where it was made,
 * until the game's input loop next asks; the last one counts, as with
 * keys typed ahead. */
#define CLICK_KEPT 180                  /* ticks: one older than this is forgotten */
static u16 click;                       /* buttons of a press not yet shown to the game, or 0 */
static s16 click_x, click_y;
static u32 click_when;
u16 mouse_click_age = 0xFFFF;           /* ticks from the last press taken to the game's asking
                                         * (not static: for a test to read) */

/* Which of the game's buttons are down, by an event's modifiers: 1 left,
 * 2 right. The IIGS's mouse has one button: with Open-Apple or Option
 * held it is the right one (as in the Monkey Island port); a second
 * button, where there is one, is the right one too. */
static u16 buttons_of(u16 modifiers)
{
    u16 b = 0;

    if (!(modifiers & btn0Up))
        b = (modifiers & (appleKey | optionKey)) ? 2 : 1;
    if (!(modifiers & btn1Up))
        b |= 2;
    return b;
}

void mouse_event(const EventRecord *ev)
{
    if (ev->what != mouseDownEvt)
        return;
    click = buttons_of(ev->modifiers);
    if (!click)
        click = 1;
    click_x = ev->where_h;
    click_y = ev->where_v;
    click_when = ev->when;
}

static void set_buttons(u16 b)
{
    Mouse.f_00 = (b & 1) != 0;
    Mouse.f_01 = (b & 2) ? 2 : 0;
}

void mouse_input(void)
{
    static EventRecord ev;
    const u16 *step;
    u32 now;
    u16 got;

    if (script_n) {
        input_n++;
        while (script_i < script_n && script[4 * script_i] == input_n) {
            step = script + 4 * script_i++;
            scripted = 1;
            script_x = step[1];
            script_y = step[2];
            script_buttons = step[3];
            mouse_frame();
        }
        MOUSE_SERVE();
        return;
    }
    MOUSE_SERVE();
    /* The buttons: what has happened to them since the last time here.
     * After the last event the record is the mouse as it is now. */
    for (;;) {
        got = 0;
        em_get_next_event(0x0006, &ev, &got);
        if (!got)
            break;
        mouse_event(&ev);
    }
    if (click) {
        now = 0;
        mt_get_tick(&now);
        mouse_click_age = now - click_when > 0xFFFE ? 0xFFFE : (u16)(now - click_when);
        if (now - click_when >= CLICK_KEPT)
            click = 0;
    }
    if (click) {                        /* pressed, there, whatever it does now */
        set_buttons(click);
        Mouse.f_02 = click_x;
        Mouse.f_04 = click_y;
        click = 0;
    } else {
        set_buttons(buttons_of(ev.modifiers));
        Mouse.f_02 = ev.where_h;
        Mouse.f_04 = ev.where_v;
    }
}

/* MOUSE_SERVE is in asm/gr_blit.s: the game calls it 121 times while it
 * draws its map, and it comes here once a frame (or straight here in the
 * all-C build). The game's Mouse record is brought up to date and, if the
 * mouse has moved, the game chooses the pointer for the new place. (The
 * cursor itself is there already.) */
void mouse_frame(void)
{
    static EventRecord ev;
    static s16 seen_x = -1, seen_y = -1;
    u16 got;

    if (scripted) {                     /* a test's mouse (above) */
        raw_x = script_x;
        raw_y = script_y;
        set_buttons(script_buttons);
    } else {
        em_event_avail(0, &ev, &got);
        raw_x = ev.where_h;
        raw_y = ev.where_v;
        set_buttons(buttons_of(ev.modifiers));
    }
    Mouse.f_02 = raw_x;
    Mouse.f_04 = raw_y;
    if (raw_x != seen_x || raw_y != seen_y) {
        seen_x = raw_x;
        seen_y = raw_y;
        C_0C9C_01FB();
    }
}

#ifdef GR_C
MOUSE_SERVE()
{
    u8 now = *(u8 *)0xE0C02EUL;

    if (now < mouse_line)
        mouse_frame();
    mouse_line = now;
}
#endif

/* For a test's snapshot of the screen: the pointer off it, for good. */
void mouse_away(void)
{
    hide();
    shown = -100;
}
