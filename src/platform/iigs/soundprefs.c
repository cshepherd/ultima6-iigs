/* soundprefs.c - the music, the sound effects and the voices switched off
 * or on, kept in DATA/SAVEGAME/SOUNDPREFS (soundprefs.h): "U6PF", a version
 * word (1) and a word of SOUND_* bits switched off. */
#include <string.h>
#include "pfile.h"
#include "dbglog.h"
#include "soundprefs.h"

#define PREFS_NAME "savegame\\soundprefs"

unsigned short sound_off;

void sound_prefs_load(void)
{
    char path[40];
    unsigned char b[8];
    int fd;

    sound_off = 0;
    if (pf_data_path(PREFS_NAME, path, sizeof path) != 0 || (fd = pf_open(path, PF_READ)) < 0)
        return;
    if (pf_read(fd, b, 8UL) == 8 && memcmp(b, "U6PF", 4) == 0 && b[4] == 1 && b[5] == 0)
        sound_off = (unsigned short)(b[6] | b[7] << 8) & (SOUND_MUSIC | SOUND_SFX | SOUND_VOICES);
    pf_close(fd);
    dbg_log("sound: switched off $%x (SOUNDPREFS)", sound_off);
}

void sound_prefs_save(void)
{
    char path[40];
    unsigned char b[8];
    int fd;

    memcpy(b, "U6PF", 4);
    b[4] = 1;
    b[5] = 0;
    b[6] = (unsigned char)sound_off;
    b[7] = (unsigned char)(sound_off >> 8);
    if (pf_data_path(PREFS_NAME, path, sizeof path) != 0 || (fd = pf_open(path, PF_WRITE)) < 0)
        return;
    if (pf_write(fd, b, 8UL) != 8)
        dbg_log("sound: SOUNDPREFS not written");
    pf_close(fd);
}
