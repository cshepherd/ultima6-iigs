/* ending.c - the ending: the ST's END.PRG, which its loader runs when the
 * game is over (GAME.PRG RunEnding, text+0x31726), as a GS/OS program of
 * its own that the game quits into (src/game/seg_0903.c C_0903_0A1E).
 *
 * This file is END.PRG's main (text+0x138c) and ShowMessage (text+0x304),
 * read from ../ultimavi-decomp (decomp/END.c, asm/END.s); what they stand
 * on is src/cine. The pictures are the ST's END.NEW, converted at build
 * time (END.GS); the words are END.PRG's, taken out at build time
 * (build/gen/end_text.h); neither is in the repository. Silent, as the
 * game is: where the ST starts a tune there is a comment.
 *
 * How long the quest took comes from the game in DATA/ENDTIME (three
 * words: days, months, years), which the ST passes as arguments.
 *
 * A test (tools/oracle/ending_test.py) puts DATA/ENDTEST there: the same
 * three words, a count, and that many numbers for cine_script, which then
 * answers the program's "was anything pressed?" in place of the keyboard
 * and keeps a picture each time, as tools/oracle/st_ending.py does to the
 * original. The two sets of pictures must be the same. */
#include "u6types.h"
#include "cine.h"
#include "video.h"
#include "farmem.h"
#include "pfile.h"
#include "iigs_tool.h"
#include "gsos.h"
#include "dbglog.h"
#include "bgmusic.h"
#include "end_text.h"

#define END_READY 0x5536                /* what the test's runner waits for in end_state */
#define END_DONE  0x6511
u16 end_state, end_error;

#define MAX_POLLS 64
static u16 test[4 + MAX_POLLS];         /* DATA/ENDTEST */
static u16 when[3];                     /* DATA/ENDTIME */
static u16 days, months, years;

/* ---- the messages (ShowMessage) ---- */

struct message {                        /* where its panel goes, which shape that is, where the
                                         * text goes on it and how deep and how set */
    s16 x, y, top;
    u16 shape, height, align;
};

static const struct message layout[END_MESSAGES] = {
    { 0, 0xA0, 0xAE, 11, 16, CINE_CENTRE },
    { 1, 0x85, 0x92, 10, 40, CINE_JUSTIFY },
    { 1, 0x97, 0xA3, 12, 24, CINE_JUSTIFY },
    { 0, 0xA0, 0xAE, 11, 16, CINE_CENTRE },
    { 1, 0x85, 0x8E, 10, 48, CINE_JUSTIFY },
    { 1, 0x97, 0xA3, 12, 24, CINE_JUSTIFY },
    { 0, 0xA0, 0xAE, 11, 16, CINE_CENTRE },
    { 0, 0x98, 0xA2, 11, 16, CINE_JUSTIFY },
    { 1, 0x85, 0x8E, 10, 48, CINE_JUSTIFY },
    { 0, 0xA0, 0xAE, 11, 16, CINE_CENTRE },
    { 0, 0x98, 0xA2, 11, 16, CINE_CENTRE },
    { 1, 0x97, 0xA3, 12, 24, CINE_JUSTIFY },
    { 1, 0x85, 0x92, 10, 40, CINE_JUSTIFY },
    { 1, 0x85, 0x92, 10, 40, CINE_JUSTIFY },
    { 1, 0x85, 0x92, 10, 40, CINE_JUSTIFY },
    { 1, 0x44, 0x4D, 10, 48, CINE_CENTRE }
};

static const struct message *now;       /* the message showing */
static char years_text[32], months_text[32], days_text[32];

/* "three days": the number in words, as END.PRG has them (to twenty-nine;
 * past its table the ST prints what lies behind it, and this the figure). */
static void count_text(char *out, u16 n, const char *what)
{
    const char *s;
    char digits[6];
    u16 i = 0, k = 0;

    if (n < END_NUMBERS) {
        for (s = end_number[n]; *s; s++)
            out[i++] = *s;
    } else {
        do {
            digits[k++] = (char)('0' + n % 10);
            n /= 10;
        } while (n);
        while (k)
            out[i++] = digits[--k];
        n = 2;
    }
    out[i++] = ' ';
    for (s = what; *s; s++)
        out[i++] = *s;
    if (n != 1)
        out[i++] = 's';
    out[i] = 0;
}

/* One of the last message's strings, its %s filled in. */
static void add_with(const char *s, const char *arg)
{
    char line[96];
    u16 i = 0;

    for (; *s && i < sizeof line - 34; s++) {
        if (s[0] == '%' && s[1] == 's') {
            while (*arg)
                line[i++] = *arg++;
            s++;
        } else {
            line[i++] = *s;
        }
    }
    line[i] = 0;
    cine_text_add(line);
}

static void show_message(u16 n)
{
    u16 i;
    const char **m;

    cine_flush();
    now = &layout[n];
    /* (ink 0 on paper $1F: its low four bits, colour 15) */
    cine_text_box(304, now->height, 0, 15, now->align);
    m = end_message + n * END_STRINGS;
    if (n < END_MESSAGES - 1) {
        for (i = 0; i < END_STRINGS; i++)
            cine_text_add(m[i]);
    } else {                            /* "...in one year, two months,\nand three days.\n..." */
        cine_text_add(m[0]);
        cine_text_add(m[1]);
        cine_text_add(m[2]);
        if (years_text[0])
            add_with(m[3], years_text);
        if (months_text[0])
            add_with(m[4], months_text);
        if (years_text[0] || months_text[0])
            cine_text_add(m[5]);
        add_with(m[6], days_text);
        cine_text_add(m[7]);
    }
    cine_text_set();
}

/* The message's panel and its text onto the work page (text+0x1244). */
static void panel(void)
{
    cine_draw(now->x, now->y, now->shape, 199);
    cine_text_draw(8, now->top);
}

/* The work page to the screen, all but the window in the wall, which
 * changes only by dissolving (CopyToBackPage, text+0x1340). */
static void to_screen(void)
{
    cine_show(0xD8, 0, 0x13F, 0x50);
    cine_show(0, 0, 0x69, 0x50);
    cine_show(0, 0x51, 0x13F, 199);
    cine_frame();
}

/* The window in the wall, work page to screen (SceneSurface4 to 5). */
static void window(void)
{
    cine_dissolve(0x6A, 0, 0xDA, 0x5D, 0x1E * 5 + 1);
}

/* n looks at the keyboard, or fewer if something is pressed (text+0x12b2). */
static void pause(u16 n)
{
    for (; n; n--)
        if (cine_poll())
            return;
}

/* The shapes of END.NEW. */
#define VORTEX 0                        /* the stars the Codex hangs in, the size of the window */
#define CODEX_SHUT 1
#define CODEX_OPEN 2
#define GATE 3                          /* a red moon gate */
#define WALL 4                          /* the wall's carving, behind the window */
#define LENS_LEFT 5
#define LENS_RIGHT 6
#define HALL 7                          /* the whole screen, with the window cut out */
#define BRITISH 8                       /* Lord British and Nystul */
#define BRITISH_LENS 9                  /* Lord British holding his lens up */
#define KING 13                         /* the Gargoyle king */
#define KING_LENS 14

static void ending(void)
{
    s16 y;
    u16 stage = 0, flag = 0, moving, got, done;

    cine_palette(end_palette);
    cine_draw(0x6A, 0, WALL, 199);
    cine_draw(0, 0, HALL, 199);
    cine_draw(0x49, 0x57, LENS_LEFT, 199);
    cine_draw(0xDA, 0x57, LENS_RIGHT, 199);
    show_message(0);
    cine_show(0, 0, 0x13F, 199);
    panel();
    pause(0x1E);
    to_screen();

    /* The gate rises out of the floor on the left. */
    y = 0x7D;
    do {
        done = y == -0xC;
        cine_draw(0, 0, HALL, 199);
        cine_draw(9, y, GATE, 0x7D);
        cine_draw(0x49, 0x57, LENS_LEFT, 199);
        cine_draw(0xDA, 0x57, LENS_RIGHT, 199);
        panel();
        to_screen();
        if (cine_poll())
            y = -9;
        y -= 3;
        if (y < -0xB)
            y = -0xC;
    } while (!done);
    show_message(1);
    while (cine_poll() == 0)
        ;

    done = 0;
    do {
        moving = 0;
        cine_draw(0, 0, HALL, 199);
        if (stage < 2 && y < 0x7D) {
            cine_draw(9, y, GATE, 0x7D);
            if (stage == 1) {           /* and sinks again */
                y += 3;
                moving++;
            }
        }
        if (stage == 6 || stage == 7) { /* the second gate, on the right */
            moving++;
            cine_draw(0xE6, y, GATE, 0x7D);
            y -= 3;
            if (y < -0xC)
                y = -0xC;
        }
        if (stage == 8 && y < 0x7D) {
            moving++;
            y += 3;
            cine_draw(0xE6, y, GATE, 0x7D);
        }
        if (stage > 6 && stage < 0xB)
            cine_draw(0xAF, 0, KING, 199);
        if (stage < 0xB)
            cine_draw(0xDA, 0x57, LENS_RIGHT, 199);
        else
            cine_draw(0xDC, 0, KING_LENS, 199);
        if (stage < 4) {
            cine_draw(0, 0, BRITISH, 199);
            cine_draw(0x49, 0x57, LENS_LEFT, 199);
        } else {
            cine_draw(0, 0, BRITISH_LENS, 199);
        }
        if (stage != 0xE)
            panel();
        to_screen();
        if (stage == 4 && flag != 1) {  /* the Codex appears among the stars */
            pause(5);
            cine_draw(0x6A, 0, VORTEX, 0x5D);
            window();
            cine_draw(0x97, 0x1D, CODEX_SHUT, 0x5D);
            window();
            cine_flush();
            flag = 1;
        }
        if (stage == 0xC && flag != 2) {    /* and opens */
            pause(5);
            music_play(12);             /* "end" */
            cine_draw(0x85, 0x17, CODEX_OPEN, 0x5D);
            window();
            cine_flush();
            flag = 2;
        }
        if (stage == 0xE && flag != 3) {    /* and is gone: the wall again */
            pause(0x1E);
            cine_draw(0x6A, 0, VORTEX, 0x5D);
            window();
            cine_draw(0x6A, 0, WALL, 0x5D);
            window();
            flag = 3;
            done = 1;
        }
        got = moving;
        while (got == 0)                /* nothing moves: until something is pressed */
            got = cine_poll();
        got = cine_poll();
        if (got != 0 || moving == 0) {
            if (stage + 1 == 6) {
                stage = 6;
                show_message(7);
                music_play(11);         /* "gargoyle" */
                y = 0x7D;
            } else if (stage + 1 == 7) {
                stage = 7;
                show_message(8);
                y = -0xC;
            } else if (stage + 1 == 0xE) {
                stage = 0xE;
            } else if (stage + 1 == 0xF) {
                stage = 0xF;
                done = 1;
            } else {
                stage++;
                show_message(stage + 1);
            }
        }
    } while (!done);

    cine_fill(0);
    show_message(0xF);
    cine_fill(0);
    panel();
    cine_show(0, 0, 0x13F, 199);
    cine_flush();
    while (cine_poll() == 0)
        ;
    music_play(0);
}

/* ---- the program ---- */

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

int main(void)
{
    u16 id = MM_AUX(mm_master_id(), 2);
    u16 n, err, paced, music;

    gs_screen_black();                  /* (as the game left it, if it came from there) */
    far_init(id);
    err = video_init(id);
    if (err) {
        gs_screen_settle();
        end_error = err;
        end_state = END_DONE;
        return (int)err;
    }
    n = read_words("endtest", test, 4 + MAX_POLLS);
    paced = n < 4 || (test[3] & 0x8000) != 0;   /* (a test keeps the ST's pace only if it says so) */
    music = n < 4 || (test[3] & 0x4000) != 0;   /* (and has the music played only if it says so) */
    if (n >= 4)
        test[3] &= 0x3FFF;
    if (n >= 4 && test[3] <= MAX_POLLS && n >= 4 + test[3]) {
        days = test[0];
        months = test[1];
        years = test[2];
        cine_script(test + 4, test[3]);
    } else {
        paced = 1;
        music = 1;
    }
    cine_pace(paced);
    /* The time the game left (a test with $FFFF days wants it too: one
     * that came here through the game). */
    if ((n < 4 || test[0] == 0xFFFF) && read_words("endtime", when, 3) == 3) {
        days = when[0];
        months = when[1];
        years = when[2];
    }
    dbg_log("the ending: %u days, %u months, %u years; %u test pictures", days, months, years,
            n >= 4 ? test[3] : 0);
    if (years)
        count_text(years_text, years, "year");
    if (months)
        count_text(months_text, months, "month");
    count_text(days_text, days, "day");
    if (!cine_load_font() || cine_load_shapes("end.gs") < 15) {
        dbg_log("the ending's font or pictures could not be read: $%04x", pf_last_error());
        end_error = 0xE001;
    } else {
        if (music)
            music_init();
        music_play(10);                 /* "brit", as the ST's main() starts it */
        ending();
    }
    end_state = END_READY;
    while (cine_script_done())          /* a test: here for the pictures to be fetched */
        ;
    music_shutdown();
    video_shutdown();
    mm_dispose_all(id);
    gs_screen_settle();
    end_state = END_DONE;
    return (int)end_error;
}
