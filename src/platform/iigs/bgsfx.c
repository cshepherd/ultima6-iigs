/* bgsfx.c - the FM Towns edition's sound effects (bgsfx.h).
 *
 * The file, SFX on the speech's volume (tools/speech/u6speech.py
 * sfx_file): "U6FX", a version, how many places each library has, the
 * sound chip's frequency setting for the speech's rate and that rate in
 * Hz; then twelve bytes a place, the first library's then the second's:
 * where its sound is in the file, how long, the rate it was made for on
 * the FM Towns; then the sounds, unsigned bytes never 0, each followed by
 * TAIL bytes of silence (the player stops a stream as it copies the block
 * that reaches the end: what it cuts off is the silence).
 *
 * The first library's twelve short sounds are read in at the start and
 * played from where they lie. The second's are read when they are wanted,
 * into SHOT, which they share with a spell's words (sfx_words). Both go
 * through the music's player (NTPstreamsound), as the voices do
 * (bgspeech.c), on oscillators and a buffer of the sound chip's of their
 * own: 27 (the stream's clock), 28 and 29, at $C200. A looped sound has
 * 20, 21 and 22, at $C400.
 *
 * The player plays a stream to its end and stops; it has no loop for one.
 * A looped sound is therefore read into LOOP several times over, one copy
 * after another, and streamed as one long sound; sfx_poll, called often,
 * looks at where the player is in it (its tables, music_tables) and, once
 * it is past the first copy, puts it back by whole copies, with interrupts
 * shut out: the bytes there are the same, so nothing is heard, and the end
 * is never reached as long as sfx_poll comes before the copies run out
 * (LOOP_AHEAD of them: five seconds or more). */
#include <string.h>
#include "iigs_tool.h"
#include "pfile.h"
#include "dbglog.h"
#include "bgmusic.h"
#include "bgsfx.h"

#define SFX_ID      MM_AUX(mm_master_id(), 8)
#define PLACES_MOST 64
#define TAIL        512UL
#define SHOT_MOST   0x1C000UL           /* the longest, the party raised from the dead, is 109 KB */
#define LOOP_MOST   0x1E000UL
#define LOOP_AHEAD  55000UL             /* (bytes: five seconds at the speech's rate) */
#define SHOT_OSC    27
#define LOOP_OSC    20
#define SHOT_PAGE   0xC2
#define LOOP_PAGE   0xC4
#define STREAMING   10                  /* the player's job for a stream's clock (ninjatrackerp.s) */
#define WORDS_GAP   200UL               /* silence between syllables, at the FM Towns' rate ($50C88) */

unsigned short sfx_state, sfx_error, sfx_played, sfx_last;
unsigned short sfx_looping = SFX_NO_LOOP;

void ntp_stream(unsigned long player, unsigned long block);    /* asm/bgmusic.s */
void doc_halt(unsigned short first, unsigned short count);
void doc_volume(unsigned short first, unsigned short count, unsigned short volume);
unsigned short irq_off(void);
void irq_restore(unsigned short p);

static int fd = -1;
static unsigned short n1, n2, fc, rate;
static unsigned long where[PLACES_MOST], length[PLACES_MOST];
static unsigned short made_for[PLACES_MOST];
static unsigned long one_at[PLACES_MOST];  /* the first library's sounds, in memory */
static Handle one_h, shot_h, loop_h;
static unsigned long one, shot, loop_buf;
static unsigned char block[13 + 2 * 2];

/* what plays */
static unsigned long shot_until;        /* tick count */
static unsigned short shot_changes;     /* music_changes when it began (a new tune stops every stream) */
static unsigned long loop_len, loop_total;
static unsigned short loop_fc, loop_vol, loop_changes;

static unsigned short word_at(const unsigned char *p)
{
    return (unsigned short)(p[0] | (unsigned short)p[1] << 8);
}

static unsigned long long_at(const unsigned char *p)
{
    return (unsigned long)word_at(p) | (unsigned long)word_at(p + 2) << 16;
}

/* (a piece at a time, none across the end of a bank: bgmusic.c says why) */
static unsigned short read_far(unsigned long at, unsigned long base, unsigned long size)
{
    unsigned long done, piece;

    if (pf_seek(fd, (long)at, PF_SEEK_SET) != 0)
        return 1;
    for (done = 0; done < size; done += piece) {
        piece = size - done;
        if (piece > 0x4000UL)
            piece = 0x4000UL;
        if (piece > 0x10000UL - ((base + done) & 0xFFFFUL))
            piece = 0x10000UL - ((base + done) & 0xFFFFUL);
        if (pf_read(fd, (void *)(base + done), piece) != piece)
            return 1;
    }
    return 0;
}

/* A sound that could not be read is not tried again: the fire, a fountain
 * would otherwise go to the disk at every step of the animation. */
static void unreadable(unsigned short i)
{
    sfx_error = 0xE202;
    length[i] = 0;
    dbg_log("sfx: place %u can't be read", i);
}

static unsigned short failed(unsigned short code)
{
    sfx_shutdown();
    sfx_error = code;
    dbg_log("sfx: none ($%04x)", code);
    return code;
}

static unsigned short new_block(unsigned long size, Handle *h, unsigned long *at)
{
    unsigned short err;

    err = mm_new_handle(size, SFX_ID, attrLocked | attrFixed, 0UL, h);
    if (err) {
        *h = 0;
        return 0xE100 | (err & 0xFF);
    }
    *at = (unsigned long)**h;
    return 0;
}

unsigned short sfx_init(void)
{
    unsigned char head[14], entry[12];
    unsigned long total;
    unsigned short i, err;

    if (sfx_state != SFX_NONE)
        return 0;
    sfx_error = 0;
    if (music_state == MUSIC_NONE || music_tables[MUSIC_T_JOB] == 0)
        return failed(0xE200);
    fd = pf_open("/U6SPEECH/SFX", PF_READ);
    if (fd < 0)
        return failed(0xE200);
    if (pf_read(fd, head, 14UL) != 14 || memcmp(head, "U6FX", 4) != 0 || word_at(head + 4) != 1) {
        dbg_log("sfx: SFX begins %02x %02x %02x %02x, version %u", head[0], head[1], head[2], head[3],
                word_at(head + 4));
        return failed(0xE201);
    }
    n1 = word_at(head + 6);
    n2 = word_at(head + 8);
    fc = word_at(head + 10);
    rate = word_at(head + 12);
    if (n1 + n2 > PLACES_MOST || n2 < 34 || fc == 0 || rate == 0) {
        dbg_log("sfx: SFX has %u and %u places, fc %u, rate %u", n1, n2, fc, rate);
        return failed(0xE201);
    }
    total = 0;
    for (i = 0; i < n1 + n2; i++) {
        if (pf_read(fd, entry, 12UL) != 12)
            return failed(0xE202);
        where[i] = long_at(entry);
        length[i] = long_at(entry + 4);
        made_for[i] = word_at(entry + 8);
        if (length[i] && made_for[i] == 0) {
            dbg_log("sfx: SFX's place %u has no rate", i);
            return failed(0xE201);
        }
        if (i < n1 && length[i])
            total += length[i] + TAIL;
    }
    err = new_block(total, &one_h, &one);
    if (!err)
        err = new_block(SHOT_MOST, &shot_h, &shot);
    if (!err)
        err = new_block(LOOP_MOST, &loop_h, &loop_buf);
    if (err)
        return failed(err);
    total = 0;
    for (i = 0; i < n1; i++) {
        one_at[i] = one + total;
        if (!length[i])
            continue;
        if (read_far(where[i], one + total, length[i] + TAIL))
            return failed(0xE202);
        total += length[i] + TAIL;
    }
    sfx_state = SFX_READY;
    music_keep_running = 1;             /* (the player streams them) */
    dbg_log("sfx: %u and %u sounds, %lu bytes of the first kept", n1, n2, total);
    return 0;
}

void sfx_shutdown(void)
{
    if (sfx_state != SFX_NONE)
        sfx_quiet();
    sfx_state = SFX_NONE;
    if (fd >= 0)
        pf_close(fd);
    fd = -1;
    if (one_h)
        mm_dispose_handle(one_h);
    if (shot_h)
        mm_dispose_handle(shot_h);
    if (loop_h)
        mm_dispose_handle(loop_h);
    one_h = shot_h = loop_h = 0;
}

/* The place in the table of a sound, or $FFFF. */
static unsigned short place(unsigned short sound)
{
    unsigned short i;

    if (sound < 0x80)
        i = sound < n1 ? sound : 0xFFFF;
    else
        i = sound - 0x80 < n2 ? n1 + sound - 0x80 : 0xFFFF;
    if (i != 0xFFFF && length[i] == 0)
        i = 0xFFFF;
    return i;
}

unsigned short sfx_rate(unsigned short sound)
{
    unsigned short i;

    if (sfx_state != SFX_READY || (i = place(sound)) == 0xFFFF)
        return 0;
    return made_for[i];
}

/* The chip's frequency setting for a sound made for `made` Hz to sound as
 * if made for `want` (0: its own). */
static unsigned short fc_for(unsigned short made, unsigned short want)
{
    unsigned long f;

    if (want == 0 || made == 0)
        return fc;
    f = (unsigned long)fc * want / made;
    return f < 1 ? 1 : f > 0xFFFFUL ? 0xFFFF : (unsigned short)f;
}

static void stream(unsigned long at, unsigned long n, unsigned short f, unsigned short page,
                   unsigned short osc, unsigned short volume)
{
    unsigned short v = volume > 127 ? 254 : volume * 2;

    block[0] = (unsigned char)at;       /* where the sound is, how long, at what frequency */
    block[1] = (unsigned char)(at >> 8);
    block[2] = (unsigned char)(at >> 16);
    block[3] = 0;
    block[4] = (unsigned char)n;
    block[5] = (unsigned char)(n >> 8);
    block[6] = (unsigned char)(n >> 16);
    block[7] = 0;
    block[8] = (unsigned char)f;
    block[9] = (unsigned char)(f >> 8);
    block[10] = (unsigned char)page;    /* its buffer in the chip's memory */
    block[11] = (unsigned char)osc;
    block[12] = 2;                      /* two play it: */
    block[13] = (unsigned char)v;
    block[14] = 0x00;                   /* the left, */
    block[15] = (unsigned char)v;
    block[16] = 0x10;                   /* and the right */
    ntp_stream(music_player, (unsigned long)block);
}

static unsigned char job(unsigned short osc)
{
    return *(unsigned char *)(music_player + music_tables[MUSIC_T_JOB] + osc);
}

unsigned short sfx_busy(void)
{
    unsigned long now = 0;

    if (sfx_state != SFX_READY || music_state != MUSIC_PLAYING || shot_changes != music_changes)
        return 0;
    mt_get_tick(&now);
    return now < shot_until && job(SHOT_OSC) == STREAMING;
}

void sfx_wait(void)
{
    while (sfx_busy())
        sfx_poll();
}

static void started(unsigned short sound, unsigned long n, unsigned short f)
{
    unsigned long now = 0;

    mt_get_tick(&now);                  /* (n bytes at rate x f / fc a second) */
    shot_until = now + n * 60UL * fc / ((unsigned long)rate * f) + 2;
    shot_changes = music_changes;
    sfx_played++;
    sfx_last = sound;
}

void sfx_play(unsigned short sound, unsigned short volume, unsigned short want, unsigned short cut)
{
    unsigned short i, f;
    unsigned long n, at;

    if (sfx_state != SFX_READY || music_state != MUSIC_PLAYING || volume == 0)
        return;
    if ((i = place(sound)) == 0xFFFF)
        return;
    if (!cut && sfx_busy())
        return;
    n = length[i] + TAIL;
    if (n > SHOT_MOST)
        return;
    doc_halt(SHOT_OSC, 3);              /* (its buffer may be about to be filled again) */
    if (i < n1) {
        at = one_at[i];
    } else {
        if (read_far(where[i], shot, n)) {
            unreadable(i);
            return;
        }
        at = shot;
    }
    f = fc_for(made_for[i], want);
    stream(at, n, f, SHOT_PAGE, SHOT_OSC, volume);
    started(sound, n, f);
}

void sfx_words(const unsigned char *letters, unsigned short volume)
{
    unsigned short i, k;
    unsigned long n, gap;

    if (sfx_state != SFX_READY || music_state != MUSIC_PLAYING || !letters || !letters[0])
        return;
    doc_halt(SHOT_OSC, 3);
    n = 0;
    for (k = 0; letters[k]; k++) {
        if (letters[k] < 'A' || letters[k] > 'Z' || (i = place(SFX2(8 + letters[k] - 'A'))) == 0xFFFF)
            return;
        /* the syllable, and from the silence after it in the file the
         * gap before the next (or the tail, after the last) */
        gap = letters[k + 1] ? WORDS_GAP * rate / made_for[i] : TAIL;
        if (gap > TAIL)
            gap = TAIL;
        if (n + length[i] + gap > SHOT_MOST)
            return;
        if (read_far(where[i], shot + n, length[i] + gap)) {
            unreadable(i);
            return;
        }
        n += length[i] + gap;
    }
    stream(shot, n, fc, SHOT_PAGE, SHOT_OSC, volume);
    started(0xFFFE, n, fc);
}

/* ---- the looped sound ---- */

static void loop_start(void)
{
    stream(loop_buf, loop_total, loop_fc, LOOP_PAGE, LOOP_OSC, loop_vol);
    loop_changes = music_changes;
}

void sfx_loop(unsigned short sound, unsigned short volume, unsigned short want)
{
    unsigned short i, copies, k;
    unsigned long n;

    if (sfx_state != SFX_READY || music_state != MUSIC_PLAYING)
        return;
    if (sound == sfx_looping) {
        if (volume != loop_vol) {
            loop_vol = volume;
            doc_volume(LOOP_OSC + 1, 2, volume > 127 ? 254 : volume * 2);
        }
        return;
    }
    sfx_loop_stop();
    if ((i = place(sound)) == 0xFFFF || volume == 0)
        return;
    n = length[i];
    copies = (unsigned short)((LOOP_AHEAD + n - 1) / n) + 1;
    while (copies > 1 && n * copies + TAIL > LOOP_MOST)
        copies--;
    if (n * copies + TAIL > LOOP_MOST)
        return;
    for (k = 0; k < copies; k++) {      /* (the last with its tail of silence) */
        if (read_far(where[i], loop_buf + n * k, k + 1 < copies ? n : n + TAIL)) {
            unreadable(i);
            return;
        }
    }
    loop_len = n;
    loop_total = n * copies + TAIL;
    loop_fc = fc_for(made_for[i], want);
    loop_vol = volume;
    sfx_looping = sound;
    loop_start();
    sfx_played++;
    sfx_last = sound;
}

void sfx_loop_stop(void)
{
    if (sfx_looping == SFX_NO_LOOP)
        return;
    doc_halt(LOOP_OSC, 3);
    sfx_looping = SFX_NO_LOOP;
}

void sfx_poll(void)
{
    unsigned short p, *lo, *hi;
    unsigned long at;

    if (sfx_state != SFX_READY || sfx_looping == SFX_NO_LOOP || music_state != MUSIC_PLAYING)
        return;
    if (loop_changes != music_changes || job(LOOP_OSC) != STREAMING) {
        loop_start();                   /* (a new tune stopped it, or the poll came late) */
        return;
    }
    lo = (unsigned short *)(music_player + music_tables[MUSIC_T_PTR] + 2 * LOOP_OSC);
    hi = (unsigned short *)(music_player + music_tables[MUSIC_T_PTR_HI] + 2 * LOOP_OSC);
    p = irq_off();
    at = (unsigned long)*lo | (unsigned long)*hi << 16;
    if (at >= loop_buf + loop_len && at < loop_buf + loop_total) {
        at -= (at - loop_buf) / loop_len * loop_len;
        *lo = (unsigned short)at;
        *hi = (unsigned short)(at >> 16);
    }
    irq_restore(p);
}

void sfx_quiet(void)
{
    if (sfx_state != SFX_READY)
        return;
    sfx_loop_stop();
    doc_halt(SHOT_OSC, 3);
    shot_until = 0;
}
