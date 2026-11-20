/* soundprefs.h - the player's switches for the music, the sound effects
 * and the voices, each on its own (Open-Apple with N, S or V in the game:
 * src/game/music.c MUS_Switch), kept from one session to the next in
 * DATA/SAVEGAME/SOUNDPREFS (soundprefs.c).
 *
 * Control-Z, the original's, still turns all sound off and on over these,
 * and is kept in the saved game where it always was; the saved game itself
 * is not changed. */
#ifndef SOUNDPREFS_H
#define SOUNDPREFS_H

#define SOUND_MUSIC  1
#define SOUND_SFX    2
#define SOUND_VOICES 4

extern unsigned short sound_off;        /* SOUND_* switched off by the player */

void sound_prefs_load(void);            /* at the start: none there, all on */
void sound_prefs_save(void);            /* after a switch (a write that fails is let go) */

#endif
