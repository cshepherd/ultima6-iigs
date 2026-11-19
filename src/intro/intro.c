/* intro.c - the introduction: the ST's U.PRG as a program of its own.
 *
 * On the ST the loader runs U.PRG first: the opening scenes, then the
 * main menu (Introduction, Create a Character, Transfer a Character,
 * Acknowledgements, Journey Onward), and from there into GAME.PRG. Here
 * it is the program Intro, which quits into the game the same way the
 * game quits into its ending.
 *
 * The functions are U.PRG's (../ultimavi-decomp decomp/U.c), under the
 * names its symbols give them, each with where it is in that program. It
 * stands on src/cine/stage.c, where each of the ST program's graphics and
 * input calls has its counterpart.
 *
 * Not here yet: the scenes after the two opening pictures, the
 * introduction proper, character creation, the acknowledgements. Their
 * menu lines do nothing. Transfer a Character (from an Ultima V disk) is
 * not planned. */
#include <string.h>
#include "u6types.h"
#include "stage.h"
#include "video.h"
#include "farmem.h"
#include "pfile.h"
#include "gsos.h"
#include "iigs_tool.h"
#include "dbglog.h"
#include "intro_text.h"

#define IN_READY 0x5536                 /* a test's script is over: the pictures can be fetched */
#define IN_DONE  0x6511
u16 intro_state;                        /* (for tools/oracle/intro_test.py) */
u16 intro_error;

#define MAX_STEPS 96
static u16 test[2 + 5 * MAX_STEPS];     /* DATA/INTROTEST: seed, steps, five words a step */

#define PALETTE(n) (intro_palette + 16 * (n))

/* shape libraries (stage.h's slots) */
#define LIB_SCENE  0                    /* PicBufferPtr */
#define LIB_SECOND 1                    /* PicBufferPtr + 40000 */
#define LIB_BLOCKS 2                    /* BlocksPtr: the message panels */

/* U.PRG's surface records */
static struct surf ScreenSurface, WorkSurface, ClipSurface;

static u8 AbortFlag;
static u8 MenuDrawn;
static u8 IntroSeen;                    /* (U.PRG's flag at +0x28f48: the introduction has been played) */

static void full(struct surf *s, u8 *base)
{
    s->base = base;
    s->right = 0x13F;
    s->left = 0;
    s->top = 0;
    s->bottom = 199;
}

/* ---- input (U.PRG text+0x11d6 to 0x1260) ---- */

/* PollKey: a key if one is waiting, 1 for a mouse click (once the button
 * is up again), else 0. (On the ST a digit starts one of the opening
 * scene's animation scripts instead, a leftover of its making.) */
static u8 PollKey(void)
{
    u16 key;

    sg_mouse_poll();
    if (!sg_mouse_left && !sg_mouse_right) {
        if (!sg_has_key())
            return 0;
        key = sg_get_key();
        if ((u8)key >= '0' && (u8)key <= '9')
            return 0;
        return (u8)key;
    }
    while (sg_mouse_left || sg_mouse_right)
        sg_mouse_poll();
    return 1;
}

static u8 PollAbortKey(void)
{
    u8 key = PollKey();

    if (key == 0x1B)
        AbortFlag = 1;
    return key;
}

/* ---- the opening scenes (PlayIntroScenes, text+0x19bc) ---- */

static void PlayIntroScenes(void)
{
    u16 i;

    PollAbortKey();
    if (!AbortFlag) {
        sg_picture(sg_drawn(), "intro1a.pic");          /* "ORIGIN" */
        ScreenSurface.base = sg_flip();
        sg_fade_in(PALETTE(10));
        WorkSurface.base = ScreenSurface.base;
        for (i = 0; i < 0x32; i++) {
            PollAbortKey();
            if (AbortFlag)
                goto out;
            sg_wait_frame();
        }
        sg_picture(sg_drawn(), "intro1b.pic");          /* "presents" */
        sg_fade_out(PALETTE(10));
        ScreenSurface.base = sg_flip();
        sg_fade_in(PALETTE(11));
        WorkSurface.base = ScreenSurface.base;
        for (i = 0; i < 0x32; i++) {
            PollAbortKey();
            if (AbortFlag)
                goto out;
            sg_wait_frame();
        }
        sg_fade_out(PALETTE(11));
        sg_fill(&ScreenSurface, 0);
        sg_fill(&WorkSurface, 0);
        PollAbortKey();
        /* (the scenes that follow: not here yet) */
out:
        sg_fill(&ScreenSurface, 0);
        sg_fill(&WorkSurface, 0);
    }
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_palette(PALETTE(0));
}

/* ---- the main menu (MainMenu, text+0xaa8) ---- */

static u16 in_rect(const struct surf *r)
{
    return sg_mouse_x <= r->right && r->left <= sg_mouse_x && r->top <= sg_mouse_y && sg_mouse_y <= r->bottom;
}

/* Which line was chosen: 0 Introduction, 1 Create a Character, 2 Transfer
 * a Character, 3 Acknowledgements, 4 Journey Onward; 5 to leave. */
static s16 MainMenu(void)
{
    static const s16 tops[5] = { 0x57, 0x6C, 0x80, 0x95, 0xA9 };
    static const s16 bottoms[5] = { 0x6B, 0x7F, 0x94, 0xA8, 0xC1 };
    struct surf t, line;
    s16 chosen = 0, seen_x, seen_y, i;
    u16 key, on_line = 0, done = 0;

    sg_load(LIB_SCENE, "mainmenu.shp");
    sg_load(LIB_SECOND, "title.shp");
    sg_palette(PALETTE(5));
    if (!MenuDrawn) {
        t.base = WorkSurface.base;
        t.right = 0x13F; t.left = 0; t.top = 0; t.bottom = 0x3F;
        sg_draw(&t, 0x13, 0, LIB_SECOND, 0);            /* "Ultima VI" */
        ScreenSurface.base = sg_flip();
        sg_copy(&WorkSurface, &ScreenSurface);
        WorkSurface = ScreenSurface;
        t.base = ScreenSurface.base;
        t.right = 0x108; t.left = 0x3B; t.top = 0x2F; t.bottom = 0x4B;
        sg_draw(&t, 0x3B, 0x2F, LIB_SECOND, 1);         /* "The False Prophet" */
        t.base = WorkSurface.base;
        t.right = 0x12B; t.left = 0x31; t.top = 0x53; t.bottom = 0xC4;
        sg_draw(&t, 0x31, 0x53, LIB_SCENE, 0);          /* the five lines */
        ScreenSurface.base = sg_flip();
        MenuDrawn = 1;
    }
    AbortFlag = 0;
    WorkSurface.base = sg_other();
    sg_mouse_show();
    line.base = 0;
    line.right = 0x106;
    line.left = 0x3A;
    seen_x = sg_mouse_x + 1;
    seen_y = sg_mouse_y;
    while (!done) {
        sg_mouse_poll();
        if (seen_x != sg_mouse_x || seen_y != sg_mouse_y) {
            seen_y = sg_mouse_y;
            seen_x = sg_mouse_x;
            on_line = 0;
            for (i = 0; i < 5; i++) {
                line.top = tops[i];
                line.bottom = bottoms[i];
                if (in_rect(&line)) {
                    on_line = 1;
                    chosen = i;
                }
            }
        }
        if (sg_has_key()) {
            key = sg_get_key();
            if (key >= 'a' && key <= 'z')
                key -= 'a' - 'A';
            switch (key) {
            /* (The ST's menu looks for the MS-DOS game's two-part arrow
             * codes, which its own keyboard never makes, so its arrows do
             * nothing. Here they do what was meant; nothing shows which
             * line is chosen on the ST either.) */
            case 0x148: case 0x14B:
                if (chosen)
                    chosen--;
                break;
            case 0x14D: case 0x150:
                if (chosen != 4)
                    chosen++;
                break;
            case 0x0D: done = 1; break;
            case 0x11: chosen = 5; done = 1; break;     /* Control-Q */
            case 'A': chosen = 3; done = 1; break;
            case 'C': chosen = 1; done = 1; break;
            case 'I': chosen = 0; done = 1; break;
            case 'J': chosen = 4; done = 1; break;
            case 'T': chosen = 2; done = 1; break;
            }
        }
        if ((sg_mouse_left || sg_mouse_right) && on_line)
            done = 1;
    }
    sg_mouse_hide();
    return chosen;
}

/* ---- the program (main, text+0x304) ---- */

void sg_script_over(void)
{
    intro_state = IN_READY;
    for (;;)
        ;
}

static u16 read_words(const char *name, u16 *out, u16 most)
{
    char path[32];
    u32 n = 0;
    int fd;

    if (pf_data_path(name, path, sizeof path) != 0)
        return 0;
    fd = pf_open(path, PF_READ);
    if (fd < 0)
        return 0;
    n = pf_read(fd, out, (u32)most * 2);
    pf_close(fd);
    return (u16)(n >> 1);
}

static void leave(u16 id, const char *next)
{
    if (next && gs_quit_into(next) != 0)
        dbg_log("no path to %s", next);
    video_shutdown();
    mm_dispose_all(id);
    intro_state = IN_DONE;
}

int main(void)
{
    u16 id = MM_AUX(mm_master_id(), 2);
    u16 n, err, quit = 0;
    u32 ticks = 0;

    far_init(id);
    err = video_init(id);
    if (err) {
        intro_error = err;
        intro_state = IN_DONE;
        return (int)err;
    }
    n = read_words("introtest", test, 2 + 5 * MAX_STEPS);
    if (n >= 2 && test[1] && test[1] <= MAX_STEPS && n >= 2 + 5 * test[1]) {
        sg_seed((u32)test[0]);
        sg_script(test + 2, test[1]);
        dbg_log("the introduction: a test, seed $%04x, %u steps", test[0], test[1]);
    } else {
        mt_get_tick(&ticks);
        sg_seed(ticks & 0xFFFF);
    }
    if (!sg_init() || !sg_load(LIB_BLOCKS, "blocks.shp")) {
        dbg_log("the introduction's pages or pictures could not be had: $%04x", pf_last_error());
        intro_error = 0xE001;
        leave(id, 0);
        return (int)intro_error;
    }
    full(&ScreenSurface, sg_drawn());
    full(&WorkSurface, ScreenSurface.base);
    ClipSurface.base = ScreenSurface.base;
    ClipSurface.right = 0x12E;
    ClipSurface.left = 0x12;
    ClipSurface.top = 0x50;
    ClipSurface.bottom = 0xC5;
    sg_mouse_hide();
    MenuDrawn = 0;
    PlayIntroScenes();
    while (!quit) {
        switch (MainMenu()) {
        case 0:                         /* Introduction: not here yet */
            IntroSeen = 1;
            break;
        case 1:                         /* Create a Character: not here yet */
        case 2:                         /* Transfer a Character */
        case 3:                         /* Acknowledgements: not here yet */
            break;
        case 4:                         /* Journey Onward */
            leave(id, "Ultima6");
            return 0;
        default:
            quit = 1;
        }
    }
    leave(id, 0);
    return 0;
}
