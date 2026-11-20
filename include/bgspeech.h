/* bgspeech.h - the FM Towns edition's voices in the game's conversations.
 *
 * The lines are on a volume of their own, U6SPEECH (an HFS volume made by
 * tools/speech/u6speech.py pack; docs/fmtowns-audit.md): a file for each
 * script that speaks, Snnn, with the places in the ST's script where each
 * of its lines begins and ends. The game says which script it runs and
 * what it prints (src/game/seg_1703.c); when the first letter of a line is
 * printed, its voice starts, or waits for the one before to end. The
 * voices go through the sound chip by the music's player (bgmusic.c),
 * which keeps running for them.
 *
 * Without the volume, or without the music's player, every call here does
 * nothing. */
#ifndef BGSPEECH_H
#define BGSPEECH_H

unsigned short speech_init(void);       /* 0, or why there will be no speech */
void speech_begin(unsigned short script);   /* a conversation with this script begins */
void speech_printed(unsigned short pc);     /* the script's byte before `pc` was printed */
void speech_end(void);                  /* the conversation is over (its last line plays on) */
void speech_poll(void);                 /* the game is waiting: the next line, if one is due */

/* A conversation's pause for a key (its script's wait, the text window's
 * "more", a '*'): speech_wait(1) before, speech_wait(0) after. If a line
 * was spoken since the pause before, the pause goes on by itself once the
 * voice has ended: speech_auto_key is then 1, and the key wait (kbd.c)
 * gives a space as if it were typed. A key typed goes on at once, as ever;
 * a pause after words with no voice waits for one. */
void speech_wait(unsigned short on);
unsigned short speech_auto_key(void);
void speech_quiet(void);                /* stop the voice now (the player switched voices off) */
void speech_shutdown(void);

#define SPEECH_NONE  0
#define SPEECH_READY 1
extern unsigned short speech_state;
extern unsigned short speech_error;     /* $E2xx a file (00 not there, 01 not what it should be),
                                         * $E1xx no memory */
extern unsigned short speech_said;      /* lines started so far */
extern unsigned short speech_last;      /* the last one started: where it begins in its script */
extern unsigned short speech_script;    /* the script whose lines are at hand, $FFFF none */
extern unsigned short speech_talking;   /* in a conversation (speech_begin to speech_end), voiced or not */

#endif
