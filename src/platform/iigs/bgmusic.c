/* bgmusic.c - the game's background music: NinjaTracker's player, read in
 * and put where there is room, and the tunes handed to it (bgmusic.h).
 *
 * The player is assembled for one address and the game cannot count on
 * that address being free, so DATA/NTPPLAYER carries a list of the bytes
 * in it that depend on where it lies (tools/music/ntpreloc.py: each the
 * high byte of an address of its own). It goes wherever the Memory
 * Manager has a block that begins a page and stays inside a bank, and
 * the block's page is added to each of those bytes.
 *
 * A tune is read whole into a block of its own (it may be longer than a
 * bank; the player does not mind), and the player copies its instruments
 * into the sound chip's memory when it is given the tune. One of the
 * game's songs stays in memory afterwards for as long as the memory is
 * not wanted for anything else ("kept", below).
 *
 * The songs' numbers are the game's own: the MS-DOS game's list of music
 * files (its seg_2F1A.c), which the ST's programs kept, with a thirteenth
 * for when a musical instrument is used. The ST has seven tunes for the
 * thirteen and plays the same one for 13 as for 2; so does this. */
#include <string.h>
#include "iigs_tool.h"
#include "pfile.h"
#include "dbglog.h"
#include "bgmusic.h"

#define MUSIC_ID MM_AUX(mm_master_id(), 6)
#define IRQ_SOUND ((volatile unsigned char *)0xE1002CUL)

unsigned short music_state, music_song, music_error, music_changes;
unsigned long music_player, music_tune, music_tune_size;
unsigned long music_tail;               /* (asm/bgmusic.s) where the tune's instruments begin */
unsigned short music_regs[2];           /* (asm/bgmusic.s) X and Y as the player's last call left them */
unsigned short music_ticks[2];          /* [0]: sixtieths of a second the last tune took to read (or
                                         * to find already read) */
unsigned short music_keep_running;
unsigned long music_hold_until;
unsigned short music_tables[MUSIC_TABLES];
unsigned short music_tunes_quiet;

unsigned short ntp_prepare(unsigned long player, unsigned long tune, unsigned short doubled);
unsigned short ntp_call(unsigned long player, unsigned short entry, unsigned short a);
void ntp_stop(unsigned long player);

#define NTP_PLAY 3                      /* the player's entries, as its source lists them */

static char *song_file[MUSIC_SILENCE] = {
    "ultima", "bootup", "intro", "create", "forest", "hornpipe",
    "engage", "stones", "dungeon", "brit", "gargoyle", "end", "bootup", "silence"
};

static Handle player_h, tune_h;
static unsigned short tool_started;
static unsigned long user_before;

/* (a piece at a time, none across the end of a bank: the address is
 * worked out as a number, since fcc's pointers do not carry into the
 * bank byte) */
static unsigned short read_far(int fd, unsigned long base, unsigned long size)
{
    unsigned long done, piece;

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

static unsigned short failed(int fd, unsigned short code)
{
    if (fd >= 0)
        pf_close(fd);
    if (player_h && music_state == MUSIC_NONE) {
        mm_dispose_handle(player_h);
        player_h = 0;
    }
    if (tune_h) {
        mm_dispose_handle(tune_h);
        tune_h = 0;
    }
    music_error = code;
    return code;
}

unsigned short music_init(void)
{
    static unsigned short head[3], places[64];
    char path[40];
    unsigned char *code;
    unsigned short n, k, i, page, err;
    int fd;

    if (music_state != MUSIC_NONE)
        return 0;
    music_error = 0;
    if (pf_data_path("ntpplayer", path, sizeof path) != 0 || (fd = pf_open(path, PF_READ)) < 0)
        return failed(-1, 0xE200);
    if (pf_read(fd, head, 6UL) != 6 || head[0] != 0x504E || head[1] < 64)
        return failed(fd, 0xE201);
    err = mm_new_handle((unsigned long)head[1], MUSIC_ID,
                        attrLocked | attrFixed | attrPage | attrNoCross, 0UL, &player_h);
    if (err)
        return failed(fd, 0xE100 | (err & 0xFF));
    music_player = (unsigned long)*player_h;
    if (read_far(fd, music_player, (unsigned long)head[1]))
        return failed(fd, 0xE202);
    code = (unsigned char *)music_player;
    page = (unsigned short)(music_player >> 8) & 0xFF;
    for (n = head[2]; n; n -= k) {
        k = n > 64 ? 64 : n;
        if (pf_read(fd, places, (unsigned long)k * 2) != (unsigned long)k * 2)
            return failed(fd, 0xE202);
        for (i = 0; i < k; i++) {
            if (places[i] >= head[1])
                return failed(fd, 0xE201);
            code[places[i]] += (unsigned char)page;
        }
    }
    /* (where its tables are, for bgsfx.c; an older file has none) */
    for (i = 0; i < MUSIC_TABLES; i++)
        music_tables[i] = 0;
    n = head[1];
    if (pf_read(fd, head, 4UL) == 4 && head[0] == 0x534E && head[1] == MUSIC_TABLES
        && pf_read(fd, places, 2UL * MUSIC_TABLES) == 2UL * MUSIC_TABLES) {
        for (i = 0; i < MUSIC_TABLES; i++)
            music_tables[i] = places[i] < n ? places[i] : 0;
    }
    pf_close(fd);
    music_state = MUSIC_READY;
    dbg_log("music: the player (%u bytes) at $%06lx", n, music_player);
    return 0;
}

/* The Sound Tool Set, if it is started, is first to be told of a sound
 * interrupt and gives what is not its own to a "user" routine; with none,
 * the system dies: "Unclaimed Sound Interrupt". The player only knows the
 * firmware's vector ($E1002C), which it points at its handler when it is
 * given a tune: that handler is made the tool set's user routine as well
 * (SetUserSoundIRQV, which returns the one before, to be put back). */
static unsigned short set_user_irq(unsigned long routine, unsigned long *before)
{
    unsigned short in[2], out[2], err;

    in[0] = (unsigned short)(routine >> 16);
    in[1] = (unsigned short)routine;
    out[0] = out[1] = 0;
    err = tool_call(0x1308, in, 2, out, 2);
    if (before)
        *before = (unsigned long)out[0] | (unsigned long)out[1] << 16;
    return err;
}

static unsigned short set_handle_size(Handle h, unsigned long size)
{
    unsigned short in[4];

    in[0] = (unsigned short)(size >> 16);
    in[1] = (unsigned short)size;
    in[2] = (unsigned short)((unsigned long)h >> 16);
    in[3] = (unsigned short)(unsigned long)h;
    return tool_call(0x1902, in, 4, 0, 0);
}

/* A song's file, once read, is kept for the next time the song is wanted:
 * reading sixty thousand bytes takes a second or more, a good half of
 * what a change of song costs, and the game goes back and forth between
 * the same few. It is kept only as long as nobody needs the memory: the
 * block is one the Memory Manager may purge (and move, when it is not the
 * one being played). */
static Handle kept[MUSIC_SILENCE];
static unsigned short playing_kept;     /* tune_h is one of them */
#define KEEP_PURGE 2

static void let_go(void)
{
    if (!tune_h)
        return;
    if (playing_kept) {
        mm_hunlock(tune_h);
        mm_set_purge(KEEP_PURGE, tune_h);
    } else {
        mm_dispose_handle(tune_h);
    }
    tune_h = 0;
}

void music_stop(void)
{
    unsigned long now = 0, until;

    if (music_state != MUSIC_PLAYING)
        return;
    /* (the line being spoken first: no longer than a line can be) */
    mt_get_tick(&now);
    until = music_hold_until;
    if (until > now + 600UL)
        until = now + 600UL;
    while (now < until)
        mt_get_tick(&now);
    music_hold_until = 0;
    ntp_stop(music_player);
    if (tool_started)
        set_user_irq(user_before, 0);
    let_go();
    music_song = 0;
    music_state = MUSIC_READY;
}

/* DATA/name read into a block of its own, locked; 0 if it could not be
 * (music_error says why). keep: one the Memory Manager may move, to be
 * kept afterwards. */
static Handle read_tune(const char *name, unsigned short keep, unsigned long *size_out)
{
    char path[40];
    unsigned short err;
    Handle h;
    long size;
    int fd;

    if (pf_data_path(name, path, sizeof path) != 0 || (fd = pf_open(path, PF_READ)) < 0) {
        failed(-1, 0xE200);
        return 0;
    }
    size = pf_size(fd);
    if (size <= 0) {
        failed(fd, 0xE201);
        return 0;
    }
    err = mm_new_handle((unsigned long)size, MUSIC_ID, keep ? attrLocked : attrLocked | attrFixed, 0UL, &h);
    if (err) {
        failed(fd, 0xE100 | (err & 0xFF));
        return 0;
    }
    if (read_far(fd, (unsigned long)*h, (unsigned long)size)) {
        mm_dispose_handle(h);
        failed(fd, 0xE202);
        return 0;
    }
    pf_close(fd);
    *size_out = (unsigned long)size;
    return h;
}

/* The tune in tune_h (locked) given to the player and started. */
static unsigned short start(unsigned long size, unsigned short once)
{
    unsigned long routine;
    unsigned short err, out[1];

    music_tune = (unsigned long)*tune_h;
    music_tune_size = size;
    music_tail = 0;
    err = ntp_prepare(music_player, music_tune, 0);
    if (err) {
        playing_kept = 0;               /* (not a tune: not worth keeping) */
        return failed(-1, 0xE300 | (err & 0xFF));
    }
    out[0] = 0;
    tool_call(0x0608, 0, 0, out, 1);    /* SoundToolStatus */
    tool_started = out[0];
    if (tool_started) {
        routine = (unsigned long)IRQ_SOUND[1] | (unsigned long)IRQ_SOUND[2] << 8
                  | (unsigned long)IRQ_SOUND[3] << 16;
        set_user_irq(routine, &user_before);
    }
    ntp_call(music_player, NTP_PLAY, once);
    /* (the instruments are in the sound chip now: only the notes are
     * needed. A tune that is not kept is cut down to them.) */
    if (!playing_kept && music_tail > music_tune && music_tail - music_tune < size)
        set_handle_size(tune_h, music_tail - music_tune);
    music_state = MUSIC_PLAYING;
    music_error = 0;
    music_changes++;
    return 0;
}

unsigned short music_play_file(const char *name, unsigned short once)
{
    unsigned long size = 0, t0 = 0, t1 = 0;

    music_stop();
    if (music_state == MUSIC_NONE)
        return music_error ? music_error : 0xE200;
    mt_get_tick(&t0);
    tune_h = read_tune(name, 0, &size);
    if (!tune_h)
        return music_error;
    mt_get_tick(&t1);
    music_ticks[0] = (unsigned short)(t1 - t0);
    playing_kept = 0;
    return start(size, once);
}

unsigned short music_play(unsigned short song)
{
    char name[16];
    unsigned long size = 0, t0 = 0, t1 = 0;
    unsigned short err;
    Handle h;

    if (song == 13)                     /* (a musical instrument used: the ST's tune for 2) */
        song = 2;
    if (music_tunes_quiet)
        song = 0;
    if (song == 0 || song > 12) {
        if (!music_keep_running || music_state == MUSIC_NONE) {
            music_stop();
            return 0;
        }
        song = MUSIC_SILENCE;           /* (the player kept going for the speech) */
    }
    if (music_state == MUSIC_PLAYING && song == music_song)
        return 0;
    if (music_state == MUSIC_NONE)
        return music_error;
    music_stop();
    mt_get_tick(&t0);
    h = kept[song - 1];
    if (h && (unsigned long)*h == 0UL) {  /* the memory was wanted: purged */
        mm_dispose_handle(h);
        h = kept[song - 1] = 0;
    }
    if (h) {
        mm_hlock(h);
        mm_set_purge(0, h);
        mm_get_handle_size(h, &size);
    } else {
        strcpy(name, song_file[song - 1]);
        strcat(name, ".ntp");
        h = read_tune(name, 1, &size);
        if (!h) {
            dbg_log("music: song %u (%s) not read: $%04x", song, name, music_error);
            return music_error;
        }
        kept[song - 1] = h;
    }
    mt_get_tick(&t1);
    music_ticks[0] = (unsigned short)(t1 - t0);
    tune_h = h;
    playing_kept = 1;
    err = start(size, 0);
    if (err) {
        dbg_log("music: song %u not played: $%04x", song, err);
        kept[song - 1] = 0;
    } else {
        music_song = song;
    }
    return err;
}

void music_shutdown(void)
{
    unsigned short i;

    music_hold_until = 0;
    music_stop();
    if (music_state == MUSIC_NONE)
        return;
    mm_dispose_all(MUSIC_ID);           /* the player and every tune kept */
    player_h = 0;
    for (i = 0; i < MUSIC_SILENCE; i++)
        kept[i] = 0;
    music_state = MUSIC_NONE;
}
