/* bgsfx.h - the FM Towns edition's sound effects, played on the IIGS's
 * sound chip beside the music and the voices (bgsfx.c).
 *
 * They are the file SFX of the speech's volume, U6SPEECH
 * (tools/speech/u6speech.py pack): the FM Towns' two libraries of sounds,
 * SOUNDS1.DAT and SOUNDS2.DAT, made at the speech's rate. Which sound the
 * game plays when, and how loud, is the FM Towns' and is the game's
 * business (src/game/music.c, docs/fmtowns-audit.md "The sound effects");
 * this only plays them. Without the volume, or the music's player, or the
 * memory, sfx_state stays SFX_NONE and every call does nothing. */
#ifndef BGSFX_H
#define BGSFX_H

/* A sound: the n-th of SOUNDS1.DAT or of SOUNDS2.DAT. */
#define SFX1(n) (n)
#define SFX2(n) (0x80 + (n))

/* Read the table and the first library's sounds in. 0, or why not
 * (sfx_error). Needs the music's player (music_init) first. */
unsigned short sfx_init(void);
void sfx_shutdown(void);

/* A sound once: volume 0-127 (the FM Towns'), rate 0 for its own or the
 * rate in Hz it is to be played at as if made for it (its pitch changed).
 * cut: stop the one playing for it; else, while one plays, nothing. */
void sfx_play(unsigned short sound, unsigned short volume, unsigned short rate, unsigned short cut);

/* A spell's words (its letters, A for An to Z for Zu: SOUNDS2 8 to 33),
 * one after another with a short silence, as the FM Towns says them. */
void sfx_words(const unsigned char *letters, unsigned short volume);

unsigned short sfx_busy(void);          /* a sound of sfx_play's or sfx_words' still playing */
void sfx_wait(void);                    /* until it is over (no more than its length) */
unsigned short sfx_rate(unsigned short sound);  /* the rate it was made for, in Hz (0: none) */

/* A sound round and round, until another or sfx_loop_stop: on oscillators
 * and a buffer of its own, beside sfx_play's. The same sound again only
 * changes its volume. */
void sfx_loop(unsigned short sound, unsigned short volume, unsigned short rate);
void sfx_loop_stop(void);
extern unsigned short sfx_looping;      /* the sound looping, or SFX_NO_LOOP */
#define SFX_NO_LOOP 0xFFFF

/* Often (at least once a second or two while a sound loops): keeps the
 * looped sound going (bgsfx.c says how). */
void sfx_poll(void);

void sfx_quiet(void);                   /* everything stopped */

#define SFX_NONE  0
#define SFX_READY 1
extern unsigned short sfx_state;
extern unsigned short sfx_error;        /* $E1xx memory, $E2xx the file (00 none, 01 not
                                         * what it should be, 02 cut short) */
extern unsigned short sfx_played;       /* sounds started so far (the tests read it) */
extern unsigned short sfx_last;         /* the last one started */

#endif
