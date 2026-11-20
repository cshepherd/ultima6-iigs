/* bgspeech.c - the FM Towns edition's voices, played as the game prints
 * the lines they speak (bgspeech.h).
 *
 * A script's file (tools/speech/u6speech.py speech_file): "U6SP", a
 * version, the number of lines, the sound chip's frequency setting for
 * them and their rate in Hz; then twelve bytes a line, sorted by where it
 * begins: its first and last offsets in the ST's script, where its sound
 * is in the file and how long; then the sounds, unsigned bytes, never 0
 * (the chip ends a sound at a 0), each a whole number of 256 bytes.
 *
 * A line is read whole into one buffer and handed to the music's player
 * (NTPstreamsound), which streams it through 512 bytes of the sound chip's
 * memory at $C000, kept free of the music, on oscillators 24 (its clock),
 * 25 and 26 (left and right), which no tune uses. One line at a time: one
 * that is due while another is speaking waits its turn (speech_poll), up
 * to QUEUE of them. */
#include <string.h>
#include "iigs_tool.h"
#include "gsos.h"
#include "pfile.h"
#include "dbglog.h"
#include "bgmusic.h"
#include "bgspeech.h"

#define SPEECH_ID  MM_AUX(mm_master_id(), 7)
#define CLIP_MOST  0x18000UL            /* the longest line, 7.8 s, is 86 KB */
#define LINES_MOST 128
#define QUEUE      6
#define STREAM_OSC 24                   /* its clock; the next two play */
#define STREAM_OSCS 3
#define STREAM_PAGE 0xC0                /* $C000, at the top of the sound chip's memory */
#define VOLUME     0xF0

unsigned short speech_state, speech_error, speech_said, speech_last;
unsigned short speech_script = 0xFFFF;
unsigned short speech_talking;

void ntp_stream(unsigned long player, unsigned long block);    /* asm/bgmusic.s */
void doc_halt(unsigned short first, unsigned short count);

static int fd = -1;
static unsigned short count, fc, rate;
static unsigned short starts[LINES_MOST];
static unsigned long where[LINES_MOST], length[LINES_MOST];
static unsigned char table[12 * LINES_MOST];
static unsigned short queue[QUEUE], queued;
static unsigned long speaking_until;    /* a tick count */
/* the conversation's pauses carried on by themselves (speech_wait) */
#define AUTO_AFTER 45                   /* sixtieths of a second after the voice has ended */
#define AUTO_SHOWN 60                   /* and at least this long after the pause began */
static unsigned short waiting, said_mark;
static unsigned long waiting_since;
static Handle clip_h;
static unsigned long clip;
static unsigned char block[13 + 2 * 2];

static unsigned short word_at(const unsigned char *p)
{
    return (unsigned short)(p[0] | (unsigned short)p[1] << 8);
}

static unsigned long long_at(const unsigned char *p)
{
    return (unsigned long)word_at(p) | (unsigned long)word_at(p + 2) << 16;
}

/* What GS/OS has, to the log, when the volume is not there: each device's
 * name, size in blocks, slot and the volume on it (DInfo, Volume). */
#define LO(x) ((unsigned short)(unsigned long)(x))
#define HI(x) ((unsigned short)((unsigned long)(x) >> 16))
static void log_devices(void)
{
    static unsigned short dev[20], vol[20], di[11], vp[5];
    static char name[32];
    unsigned short n, k, e;

    for (n = 1; n < 24; n++) {
        dev[0] = 36;                    /* (a result buffer: its size, then a GS/OS string) */
        di[0] = 8;                      /* DInfo: devNum, devName, characteristics, totalBlocks, */
        di[1] = n;                      /* slotNum, unitNum, version, deviceID */
        di[2] = LO(dev);
        di[3] = HI(dev);
        if (gsos_call(0x202C, di) != 0)
            break;
        for (k = 0; k < dev[1] && k < 30; k++)
            name[k] = ((char *)(dev + 2))[k];
        name[k] = 0;
        vol[0] = 36;
        vol[1] = 0;
        vp[0] = 2;                      /* Volume: devName (a GS/OS string), volName */
        vp[1] = LO(dev + 1);
        vp[2] = HI(dev + 1);
        vp[3] = LO(vol);
        vp[4] = HI(vol);
        e = gsos_call(0x2008, vp);
        ((char *)(vol + 2))[vol[1] < 30 ? vol[1] : 30] = 0;
        dbg_log("speech: device %u %s: %lu blocks, slot %u unit %u, id $%04x; volume %s ($%04x)", n, name,
                (unsigned long)di[5] | (unsigned long)di[6] << 16, di[7], di[8], di[10],
                e ? "-" : (char *)(vol + 2), e);
    }
}

unsigned short speech_init(void)
{
    int f;

    if (speech_state != SPEECH_NONE)
        return 0;
    if (music_state == MUSIC_NONE) {
        speech_error = 0xE200;
        return speech_error;
    }
    f = pf_open("/U6SPEECH/INFO", PF_READ);
    if (f < 0) {
        speech_error = 0xE200;
        dbg_log("speech: no /U6SPEECH/INFO ($%04x: $45 no volume, $46 no file)", pf_last_error());
        log_devices();
        return speech_error;
    }
    pf_close(f);
    speech_state = SPEECH_READY;
    music_keep_running = 1;             /* (the player streams the voices) */
    dbg_log("speech: the volume U6SPEECH is there");
    return 0;
}

/* (a piece at a time, none across the end of a bank: bgmusic.c says why) */
static unsigned short read_far(int f, unsigned long base, unsigned long size)
{
    unsigned long done, piece;

    for (done = 0; done < size; done += piece) {
        piece = size - done;
        if (piece > 0x4000UL)
            piece = 0x4000UL;
        if (piece > 0x10000UL - ((base + done) & 0xFFFFUL))
            piece = 0x10000UL - ((base + done) & 0xFFFFUL);
        if (pf_read(f, (void *)(base + done), piece) != piece)
            return 1;
    }
    return 0;
}

static void silence(void)
{
    doc_halt(STREAM_OSC, STREAM_OSCS);
    speaking_until = 0;
    music_hold_until = 0;
}

static void close_script(void)
{
    if (fd >= 0)
        pf_close(fd);
    fd = -1;
    count = 0;
    queued = 0;
    speech_script = 0xFFFF;
}

void speech_begin(unsigned short script)
{
    char path[24];
    unsigned char head[12];
    unsigned short i;

    speech_talking = 1;
    waiting = 0;
    said_mark = speech_said;
    if (speech_state != SPEECH_READY)
        return;
    silence();                          /* (no voice of the last conversation's over this one) */
    close_script();
    strcpy(path, "/U6SPEECH/S000");
    path[11] = (char)('0' + script / 100);
    path[12] = (char)('0' + script / 10 % 10);
    path[13] = (char)('0' + script % 10);
    fd = pf_open(path, PF_READ);
    if (fd < 0)
        return;                         /* (a character with no voice) */
    if (pf_read(fd, head, 12UL) != 12 || memcmp(head, "U6SP", 4) != 0 || word_at(head + 4) != 1
        || word_at(head + 6) > LINES_MOST) {
        speech_error = 0xE201;
        close_script();
        return;
    }
    count = word_at(head + 6);
    fc = word_at(head + 8);
    rate = word_at(head + 10);
    if (pf_read(fd, table, 12UL * count) != 12UL * count) {
        speech_error = 0xE201;
        close_script();
        return;
    }
    for (i = 0; i < count; i++) {
        starts[i] = word_at(table + 12 * i);
        where[i] = long_at(table + 12 * i + 4);
        length[i] = long_at(table + 12 * i + 8);
    }
    if (!clip_h) {
        if (mm_new_handle(CLIP_MOST, SPEECH_ID, attrLocked | attrFixed, 0UL, &clip_h) != 0) {
            speech_error = 0xE100;
            clip_h = 0;
            close_script();
            return;
        }
        clip = (unsigned long)*clip_h;
    }
    speech_script = script;
}

static void say(unsigned short i)
{
    unsigned long now = 0, n = length[i];

    if (music_state != MUSIC_PLAYING || n == 0 || n > CLIP_MOST)
        return;
    doc_halt(STREAM_OSC, STREAM_OSCS); /* (its buffer is about to be filled again) */
    if (pf_seek(fd, (long)where[i], PF_SEEK_SET) != 0 || read_far(fd, clip, n)) {
        speech_error = 0xE202;
        return;
    }
    block[0] = (unsigned char)clip;     /* where the sound is, how long, at what frequency */
    block[1] = (unsigned char)(clip >> 8);
    block[2] = (unsigned char)(clip >> 16);
    block[3] = 0;
    block[4] = (unsigned char)n;
    block[5] = (unsigned char)(n >> 8);
    block[6] = (unsigned char)(n >> 16);
    block[7] = 0;
    block[8] = (unsigned char)fc;
    block[9] = (unsigned char)(fc >> 8);
    block[10] = STREAM_PAGE;            /* its buffer in the chip's memory */
    block[11] = STREAM_OSC;
    block[12] = 2;                      /* two play it: */
    block[13] = VOLUME;
    block[14] = 0x00;                   /* the left, */
    block[15] = VOLUME;
    block[16] = 0x10;                   /* and the right */
    ntp_stream(music_player, (unsigned long)block);
    mt_get_tick(&now);
    speaking_until = now + n * 60UL / rate + 2;
    music_hold_until = speaking_until;
    speech_said++;
    speech_last = starts[i];
}

void speech_printed(unsigned short pc)
{
    unsigned short lo = 0, hi = count, mid, at = pc - 1;
    unsigned long now = 0;

    if (fd < 0 || count == 0)
        return;
    while (lo < hi) {                   /* (sorted: where each line begins) */
        mid = (lo + hi) >> 1;
        if (starts[mid] < at)
            lo = mid + 1;
        else
            hi = mid;
    }
    if (lo >= count || starts[lo] != at)
        return;
    mt_get_tick(&now);
    if (queued == 0 && now >= speaking_until) {
        say(lo);
        return;
    }
    if (queued < QUEUE)
        queue[queued++] = lo;
}

void speech_poll(void)
{
    unsigned long now = 0;
    unsigned short i, next;

    if (queued == 0)
        return;
    mt_get_tick(&now);
    if (now < speaking_until)
        return;
    next = queue[0];
    for (i = 1; i < queued; i++)
        queue[i - 1] = queue[i];
    queued--;
    say(next);
}

void speech_wait(unsigned short on)
{
    if (on) {
        waiting = 1;
        mt_get_tick(&waiting_since);
    } else {
        waiting = 0;
        said_mark = speech_said;        /* (the next pause: only if a line is spoken before it) */
    }
}

unsigned short speech_auto_key(void)
{
    unsigned long now = 0;

    if (!waiting || !speech_talking || speech_state != SPEECH_READY || speech_said == said_mark || queued)
        return 0;
    mt_get_tick(&now);
    return now >= speaking_until + AUTO_AFTER && now >= waiting_since + AUTO_SHOWN;
}

void speech_end(void)
{
    /* (its last line plays on: the music waits for it, music_hold_until) */
    speech_talking = 0;
    waiting = 0;
    close_script();
}

void speech_quiet(void)
{
    if (speech_state != SPEECH_READY)
        return;
    silence();
    queued = 0;
}

void speech_shutdown(void)
{
    if (speech_state == SPEECH_NONE)
        return;
    silence();
    close_script();
    if (clip_h)
        mm_dispose_handle(clip_h);
    clip_h = 0;
    speech_state = SPEECH_NONE;
}
