/* main.c - the IIGS program's start and end. The game itself is GameMain
 * (src/game/seg_0903.c), written from the ST's main.
 *
 * asm/crt0gs.s calls main() with the Tool Locator, Memory Manager and
 * Misc Tools already up (GS/OS starts them for every program).
 *
 * For tests (tools/run_game.py): DATA/U6TEST, when it is there, holds a
 * random seed and a stage number, two words, then optionally a count and
 * that many key codes for the game to find waiting (kbd.h). A stage other
 * than 0 makes
 * GameMain return at a fixed point of the start-up instead of playing
 * (stages 1 and 2, seg_0903.c), and the program then waits with u6_state
 * = U6_READY: at T it runs the self-test, at any other key it quits. With
 * stage 0 the game plays, and u6_state becomes U6_READY the first time it
 * finds no key waiting (kbd.c). Stage 3 plays too, and freezes once it
 * has been idle for a few rounds, to be read at leisure; on the way it
 * checks the map view's cache at every redraw (viewcache.h). Stage 4 is
 * stage 3 without the checking, for timing. */
#include "u6types.h"
#include "gsos.h"
#include "iigs_tool.h"
#include "video.h"
#include "dbglog.h"
#include "tiles.h"
#include "selftest.h"
#include "bgmusic.h"
#include "bgspeech.h"
#include "bgsfx.h"
#include "soundprefs.h"
#include "farmem.h"
#include "pfile.h"
#include "kbd.h"
#include "viewcache.h"

extern unsigned *osi_rand_log;          /* src/game/osi.c */

#define MOUSE_SCRIPT 64                 /* mouse.c */
void mouse_script(const u16 *steps, u16 n);

int GameMain(unsigned test_seed, unsigned stage);

u16 u6_state;                           /* U6_READY, U6_TESTED, U6_DONE (kbd.h) */
u16 u6_error;                           /* the first error, 0 for none */
u16 u6_test[2];                         /* DATA/U6TEST: seed, stage */
static u16 scripted;                    /* there is such a file: a test */
#define TEST_MUSIC 0x8000               /* in its stage: the test wants the music played */
#define TEST_QUIET 0x4000               /* and with it: the songs silent (the sound effects heard alone) */

static u16 fail(char *what, u16 err)
{
    if (err && !u6_error) {
        u6_error = err;
        dbg_log("%s failed: $%04x", what, err);
    }
    return err;
}

static void read_test_file(void)
{
    /* seed, stage; a count and the key codes; a count and the mouse's
     * script, 4 words a step (mouse.c mouse_script); which write is to
     * fail (pfile.c pf_fail_write) */
    static u16 keys[1 + KBD_QUEUE + 1 + 4 * MOUSE_SCRIPT + 1];
    u16 fail_at = 0;
    int fd = pf_open("DATA/U6TEST", PF_READ);
    u16 steps = 0;
    u32 n;

    if (fd < 0)
        return;
    scripted = 1;
    if (pf_read(fd, u6_test, 4) != 4)
        u6_test[0] = u6_test[1] = 0;
    n = pf_read(fd, keys, sizeof keys);
    pf_close(fd);
    if (n >= 2 && keys[0] <= KBD_QUEUE && n >= 2 + (u32)keys[0] * 2) {
        kbd_preload(keys + 1, keys[0]);
        if (n >= 4 + (u32)keys[0] * 2) {
            steps = keys[1 + keys[0]];
            if (steps <= MOUSE_SCRIPT && n >= 4 + (u32)keys[0] * 2 + (u32)steps * 8) {
                mouse_script(keys + 2 + keys[0], steps);
                if (n >= 6 + (u32)keys[0] * 2 + (u32)steps * 8)
                    fail_at = keys[2 + keys[0] + 4 * steps];
            } else {
                steps = 0;
            }
        }
    } else {
        keys[0] = 0;
    }
    dbg_log("test: seed $%04x, stage %u, %u keys, %u mouse steps", u6_test[0], u6_test[1],
            keys[0], steps);
    if (fail_at) {
        dbg_log("test: write %u is to fail", fail_at);
        pf_fail_write = fail_at;
    }
}

/* Leave from anywhere inside the game (GameExit(code) there): the same
 * shutdown as main's, then QuitGS. */
void port_exit_to_loader(int code);

void GameExit(int code)
{
    dbg_log("GameExit(%d)", code);
    if (code && !u6_error)
        u6_error = 0xE000 | (u16)code;
    dbg_log_save();
    sfx_shutdown();
    speech_shutdown();
    music_shutdown();
    video_shutdown();
    mm_dispose_all(MM_AUX(mm_master_id(), 2));
    gs_screen_settle();                 /* (unless the ending comes next) */
    u6_state = U6_DONE;
    port_exit_to_loader(code);
}

/* The quest is done (src/game/seg_0903.c C_0903_0A1E). The ST's game
 * hands its loader the time it took and ends, and the loader runs END.PRG
 * with it; here the time goes to DATA/ENDTIME (three words: days, months,
 * years) and the game quits into the program U6End (src/ending). */
void port_run_ending(int days, int months, int years)
{
    static u16 t[3];
    char path[32];
    int fd;

    t[0] = (u16)days;
    t[1] = (u16)months;
    t[2] = (u16)years;
    dbg_log("the ending: %d days, %d months, %d years", days, months, years);
    if (pf_data_path("endtime", path, sizeof path) == 0 && (fd = pf_open(path, PF_WRITE)) >= 0) {
        pf_write(fd, t, 6UL);
        pf_close(fd);
    }
    if (gs_quit_into("U6End") != 0)
        dbg_log("no path to the ending");
    GameExit(0);
}

int main(void)
{
    u16 id = MM_AUX(mm_master_id(), 2);
    u32 t0 = 0, t1 = 0, mem = 0;
    u16 key, screen;

    gs_screen_black();                  /* (the border; the text screen when quitting into the ending) */
    far_init(id);
    screen = !fail("video", video_init(id));
    if (screen && !fail("tiles", tiles_load(id))) {
        read_test_file();
        /* Music, if the volume has it. A test is played in silence (the
         * tunes are read from disk at every change, and what is checked
         * does not depend on them) unless it asks. */
        sound_prefs_load();             /* (the player's switches: Open-Apple-N, -S, -V) */
        if ((u6_test[1] & TEST_QUIET) || (sound_off & SOUND_MUSIC))
            music_tunes_quiet = 1;
        if ((!scripted || (u6_test[1] & TEST_MUSIC)) && music_init() == 0) {
            speech_init();              /* (the FM Towns' voices, if their volume is there) */
            sfx_init();                 /* (and its sound effects) */
        }
        u6_test[1] &= ~(TEST_MUSIC | TEST_QUIET);
        mt_get_tick(&t0);
        view_verify = u6_test[1] == 3;  /* a test: check the view's cache as it goes */
        if (u6_test[1] == 3)            /* and keep what random numbers are asked for */
            osi_rand_log = (unsigned *)far_alloc(32768UL);
        GameMain(u6_test[0], u6_test[1] >= 3 ? 0 : u6_test[1]);
        mt_get_tick(&t1);
        mm_free_mem(&mem);
        dbg_log("game returned after %lu ticks; far memory %lu, tiles %lu, free %lu",
                t1 - t0, far_total, tiles_bytes, mem);
    }
    u6_state = U6_READY;
    while (screen && !u6_error) {       /* (kbd_wait needs the Event Manager) */
        key = kbd_wait();
        if (key != 't' && key != 'T')
            break;
        mt_get_tick(&t0);
        selftest_tiles();
        mt_get_tick(&t1);
        dbg_log("self-test: %u drawings, %u differ (first: tile %u), %lu ticks",
                st_drawn, st_bad, st_first, t1 - t0);
        u6_state = U6_TESTED;
    }
    dbg_log_save();
    sfx_shutdown();
    speech_shutdown();
    music_shutdown();
    video_shutdown();
    fail("DisposeAll", mm_dispose_all(id));
    gs_screen_settle();
    u6_state = U6_DONE;
    return u6_error;
}
