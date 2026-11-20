/* kbd.c - keys from the Event Manager, as the game's codes (kbd.h).
 *
 * The first time the game asks and no key is waiting, the program has
 * reached its first idle moment; tests take that as "ready". */
#include "bgspeech.h"
#include "bgsfx.h"
#include "kbd.h"
#include "iigs_tool.h"
#include "farmem.h"
#include "dbglog.h"

#define keyPad   0x2000                 /* EventRecord modifiers */
#define appleKey 0x0100

/* PC scan codes of A-Z, for Alt (here: Open-Apple) with a letter. */
static const u8 alt_scan[26] = {
    0x1E, 0x30, 0x2E, 0x20, 0x12, 0x21, 0x22, 0x23, 0x17, 0x24, 0x25, 0x26, 0x32,
    0x31, 0x18, 0x19, 0x10, 0x13, 0x1F, 0x14, 0x16, 0x2F, 0x11, 0x2D, 0x15, 0x2C
};

/* Keypad digits 1-9 as the PC's cursor pad. */
static const u16 pad_code[9] = {
    0x14F, 0x150, 0x151, 0x14B, 0, 0x14D, 0x147, 0x148, 0x149
};

extern u16 u6_test[2];                  /* main.c: DATA/U6TEST's seed and stage */
extern void mouse_away(void);           /* mouse.c */
extern void mouse_event(const EventRecord *ev);
extern u16 mouse_script_left(void);
extern u16 mouse_script_steps(void);
extern unsigned long osi_seed;          /* src/game/osi.c */
unsigned long osi_seed_idle;            /* osi_seed at the first idle moment (tests) */
static u8 seed_taken;
static u8 far_noted;

/* A test's script is over (stages 3 and 4): stop here for good, the
 * pointer off the screen (it is compared without). First the leak check
 * (farmem.c): no block of far memory should have been taken again and
 * again since the first key. */
static void at_rest(void)
{
    u16 times;
    u32 size = far_leak(&times);

    if (size)
        dbg_log("far memory: a block of %lu bytes was taken %u times during play", size, times);
    mouse_away();
    u6_state = U6_READY;
    for (;;)
        ;
}
#define MOUSE_STUCK 400
static u16 empty_polls;
static u16 idle_polls;

static u16 queue[KBD_QUEUE];
static u16 queued, taken;

void kbd_preload(const u16 *codes, u16 n)
{
    u16 i;

    if (n > KBD_QUEUE)
        n = KBD_QUEUE;
    for (i = 0; i < n; i++)
        queue[i] = codes[i];
    queued = n;
    taken = 0;
}

static u16 translate(u16 ch, u16 mods)
{
    if ((mods & keyPad) && ch >= '1' && ch <= '9' && pad_code[ch - '1'])
        return pad_code[ch - '1'];
    if (mods & appleKey) {
        if (ch >= 'a' && ch <= 'z')
            return 0x100 + alt_scan[ch - 'a'];
        if (ch >= 'A' && ch <= 'Z')
            return 0x100 + alt_scan[ch - 'A'];
        /* The game's function keys (F1 to F8 a party member's pack, F10
         * the party), which this keyboard has not: Open-Apple and a digit. */
        if (ch >= '1' && ch <= '9')
            return 0x13B + (ch - '1');
        if (ch == '0')
            return 0x144;
    }
    switch (ch) {
    case 0x0B: return 0x148;            /* up */
    case 0x0A: return 0x150;            /* down */
    case 0x08: return 0x14B;            /* left */
    case 0x15: return 0x14D;            /* right */
    case 0x7F: return 0x10E;            /* delete: backspace, as both games code it */
    }
    return ch;
}

/* One key from the Event Manager, or 0. */
static u16 next_event(void)
{
    static EventRecord ev;
    u16 got = 0;

    /* Keys, and the mouse button's events with them, which go to mouse.c
     * (it keeps the last press for the game's input loop): left in the
     * queue they would fill it. */
    for (;;) {
        got = 0;
        em_get_next_event(0x002E, &ev, &got);
        if (!got || ev.what == keyDownEvt || ev.what == autoKeyEvt)
            break;
        mouse_event(&ev);
    }
    return got ? translate((u16)ev.message & 0x7F, ev.modifiers) : 0;
}

/* As both originals have it (MS-DOS OSILIB KBD.ASM; ST GAME.PRG
 * text+0x3639e): with mode set, which is how commands are read, every key
 * waiting is taken and the last one returned, so typing ahead does not pile
 * up commands; with mode 0, as when a line of text is typed, one key.
 * A test's queued keys are handed out one a call either way, as if each
 * were typed just in time (the ST is patched to match when it is given a
 * key script: tools/oracle/st_frame.py). */
int C_31FA_000C(int mode)
{
    u16 k, last;

    if (!far_noted) {                   /* (for at_rest's leak check) */
        far_noted = 1;
        far_watch();
    }
    speech_poll();                      /* (a line of speech that was waiting its turn) */
    sfx_poll();                         /* (a looped sound kept going) */
    if (taken < queued)
        return (int)queue[taken++];
    last = next_event();
    if (mode) {
        while (last != 0 && (k = next_event()) != 0)
            last = k;
    }
    if (last == 0 && speech_auto_key())
        return ' ';                     /* (a conversation's pause, its voice ended: bgspeech.h) */
    if (last == 0 && mouse_script_steps()) {
        /* A test with a mouse (mouse.c). A click can leave the game waiting
         * for a key in a loop where it never looks at the mouse as the
         * script counts it, so the script never ends: on the MOUSE_STUCK-th
         * empty poll the test ends here, whatever is left of it, and the
         * seed to compare is the one of this moment.
         * tools/oracle/st_frame.py ends the ST's at the same poll. */
        if (++empty_polls >= MOUSE_STUCK && u6_test[1] >= 3) {
            dbg_log("test: mouse script cut short at %u empty polls, %u steps left",
                    empty_polls, mouse_script_left());
            osi_seed_idle = osi_seed;
            at_rest();
        }
        if (mouse_script_left())
            return 0;                   /* (not idle yet) */
    }
    if (last == 0 && !seed_taken) {
        /* The first time no key is waiting: a test's script is done. The
         * random seed as it stands now is the one to compare with the ST's
         * at the same point: from here on the idle animation draws numbers
         * too, as often as there is time. */
        seed_taken = 1;
        osi_seed_idle = osi_seed;
    }
    if (last == 0 && u6_state == 0) {
        /* Idle for the first time. Stages 3 and 4 (a test, main.c): let three
         * idle rounds finish, so the map has been rebuilt and redrawn,
         * then stop right here for good: a snapshot taken at any later
         * moment finds the game's tables whole, not half rebuilt. */
        if (u6_test[1] < 3 || ++idle_polls >= 4) {
            if (u6_test[1] >= 3)
                at_rest();
            u6_state = U6_READY;
        }
    }
    return (int)last;
}

u16 kbd_wait(void)
{
    int k;

    do {
        k = C_31FA_000C(1);
    } while (k == 0);
    return (u16)k;
}
