/* bgmusic.h - the game's background music on the IIGS's sound chip.
 *
 * The tunes are NTP files and what plays them is NinjaForce's
 * NinjaTracker+ player, both made by `make music` and both files of the
 * volume: DATA/NTPPLAYER and DATA/NAME.NTP (docs/PORTING.md, "Music").
 * A volume without them, or a machine without the memory, is a silent
 * game: every call here then does nothing.
 *
 * The player runs from the sound chip's interrupt. It must be stopped
 * before the program ends (music_shutdown), or the next interrupt goes
 * to code that is no longer there. */
#ifndef MUSIC_H
#define MUSIC_H

/* Read the player in. 0, or why there will be no music (music_error). */
unsigned short music_init(void);

/* Play one of the game's songs, round and round until another is asked
 * for: its number as the game has it (the MS-DOS game's list of files,
 * bgmusic.c), 1 "ultima" to 12 "end"; 0 is silence. The one that is
 * playing already is left to play on. */
unsigned short music_play(unsigned short song);

/* DATA/name, an NTP file; once: not round and round. */
unsigned short music_play_file(const char *name, unsigned short once);

void music_stop(void);
void music_shutdown(void);              /* stop, and give the player's memory back */

/* For the speech (bgspeech.c), which the player streams beside its tune
 * and so needs it running: with music_keep_running set, silence (song 0)
 * is a silent tune, DATA/SILENCE.NTP, not the player stopped. A change of
 * tune waits until music_hold_until (a tick count, mt_get_tick's): the
 * line being spoken is not cut off. */
extern unsigned short music_keep_running;
extern unsigned long music_hold_until;
extern unsigned long music_player;      /* where the player is */

/* Where some of the player's tables are, from its start (the file has them:
 * tools/music/ntpreloc.py; all 0 if it does not). The first a byte for each
 * oscillator (10 while it clocks a stream), the others a word for each
 * stream, by its first oscillator: where it reads next (low word, high
 * word), and where it ends. For the sound effects (bgsfx.c). */
#define MUSIC_TABLES      5
#define MUSIC_T_JOB       0
#define MUSIC_T_PTR       1
#define MUSIC_T_PTR_HI    2
#define MUSIC_T_END       3
#define MUSIC_T_END_HI    4
extern unsigned short music_tables[MUSIC_TABLES];

/* For a test that listens to the sound effects: every song is the silent
 * tune (the player runs, for them, and nothing else is heard). */
extern unsigned short music_tunes_quiet;
#define MUSIC_SILENCE 14                /* music_song while the silent tune plays */

#define MUSIC_NONE    0                 /* no player */
#define MUSIC_READY   1
#define MUSIC_PLAYING 2
extern unsigned short music_state;
extern unsigned short music_song;       /* the song playing, 0 for none */
extern unsigned short music_error;      /* $E1xx no memory (the Memory Manager's xx), $E2xx a
                                         * file (00 not there, 01 not what it should be, 02 cut
                                         * short), $E3xx the player would not have the tune */
extern unsigned short music_changes;    /* tunes started so far */

#endif
