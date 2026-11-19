/* libc_extra.c - C library routines the game uses and FGX's libc lacks. */
#include <ctype.h>

/* Compare ignoring case (Turbo C's stricmp). */
int stricmp(const char *a, const char *b)
{
    int ca, cb;

    /* (tolower is a macro here, and reads its argument twice or three
     * times: "tolower(*a++)", as this once had it, walked two characters
     * a turn and compared the wrong ones. Every case-blind comparison in
     * the game was wrong: a mantra, the word "look" in a conversation.) */
    do {
        ca = (unsigned char)*a++;
        cb = (unsigned char)*b++;
        ca = tolower(ca);
        cb = tolower(cb);
    } while (ca && ca == cb);
    return ca - cb;
}
