/* ntp_main.c - a tune of build/music played on the IIGS by NinjaTracker's
 * own player, for tests/music/ntp_test.py to listen to in MAME.
 *
 * The player and the tune are loaded and started by the game's own music
 * code (src/platform/iigs/bgmusic.c): the player from DATA/NTPPLAYER, put
 * wherever there is room, and the tune from DATA/SONG.NTP. It plays
 * until it is stopped: after the number of seconds in DATA/NTPTEST (a
 * word; 0 or no file: for ever).
 *
 * DATA/NTPTEST's second word, if it has one and it is not 0: the page (of
 * 256 bytes) from which the sound chip's memory is to be left alone by
 * the music, kept for sound effects and speech. It is filled with a
 * pattern before the tune is prepared, and ntp_marked is how many of its
 * bytes were something else when the tune had been played and stopped.
 *
 * Its third word, if it is not 0: nothing is played (the player is read
 * in and that is all). ntp_spins counts the times round the loop that
 * waits for the seconds to pass: with a tune and without, the two say what
 * part of the machine's time the player takes.
 *
 * ntp_state says how far it got ($5501 playing, $6511 stopped), ntp_error
 * why not (bgmusic.h's music_error). */
#include "gsos.h"
#include "iigs_tool.h"
#include "pfile.h"
#include "dbglog.h"
#include "bgmusic.h"

unsigned short ntp_state;
unsigned short ntp_error;
unsigned short ntp_marked;
unsigned long ntp_spins;

extern unsigned long music_player, music_tune, music_tune_size, music_tail;

void doc_mark(unsigned short page);                     /* ntp_call.s */
unsigned short doc_marked(unsigned short page);

int main(void)
{
    unsigned short seconds = 0, test[3];
    unsigned long start = 0, now = 0;
    char path[40];
    int fd;

    test[0] = test[1] = test[2] = 0;
    if (pf_data_path("ntptest", path, sizeof path) == 0 && (fd = pf_open(path, PF_READ)) >= 0) {
        pf_read(fd, test, 6UL);
        pf_close(fd);
        seconds = test[0];
    }
    ntp_error = music_init();
    if (ntp_error)
        goto out;
    if (test[1])
        doc_mark(test[1]);
    if (!test[2]) {
        ntp_error = music_play_file("song.ntp", 0);     /* round and round */
        if (ntp_error)
            goto out;
        dbg_log("the tune (%lu bytes) at $%06lx, kept to its first %lu", music_tune_size, music_tune,
                music_tail - music_tune);
    }
    ntp_state = 0x5501;
    mt_get_tick(&start);
    for (;;) {
        mt_get_tick(&now);
        ntp_spins++;
        if (seconds && now - start >= (unsigned long)seconds * 60)
            break;
    }
    music_shutdown();
    if (test[1]) {
        ntp_marked = doc_marked(test[1]);
        dbg_log("the sound chip's memory from $%02x00 up: %u bytes of it changed", test[1], ntp_marked);
    }
out:
    if (ntp_error)
        dbg_log("the tune could not be played: $%04x", ntp_error);
    ntp_state = 0x6511;
    for (;;)
        ;
}
