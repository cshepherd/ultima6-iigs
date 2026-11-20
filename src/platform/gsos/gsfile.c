/* The GS/OS back end of the pf_* file calls (include/pfile_be.h; the
 * buffering is src/platform/iigs/pfile.c): class 1 calls through
 * gsos_call, whose parameter blocks and buffers may be anywhere, so reads
 * go straight to the caller's memory.
 *
 * Paths (pf_data_path's "DATA/MAPTILES.EGA", "DATA/SAVEGAME/OBJLIST") are
 * relative to the game's folder: prefix 9, the folder this program was
 * launched from, when it holds DATA (the program beside its data, as
 * installed); else the volume /ULTIMA6 (the program elsewhere, as the
 * tests' startup program on a System 6 volume). A path that begins with
 * '/' is a full one, taken as it is ("/U6SPEECH/S005", the speech's own
 * volume). '/' separates throughout: GS/OS takes the first separator it
 * meets. */
#include <string.h>
#include "gsos.h"
#include "pfile.h"
#include "pfile_be.h"

const unsigned short pfb_chunk = 0x8000;

#define GS_CREATE      0x2001
#define GS_DESTROY     0x2002
#define GS_CHANGEPATH  0x2004
#define GS_GETFILEINFO 0x2006
#define GS_OPEN        0x2010
#define GS_READ        0x2012
#define GS_WRITE       0x2013
#define GS_CLOSE       0x2014
#define GS_SETMARK     0x2016
#define GS_SETEOF      0x2018
#define GS_GETEOF      0x2019

#define LO(x) ((unsigned short)(unsigned long)(x))
#define HI(x) ((unsigned short)((unsigned long)(x) >> 16))

static const char *root;                /* "9/" or "/ULTIMA6/" */
unsigned short gs_data_root;            /* '9' or 'U', once chosen (for tests) */
static unsigned short gpath[1 + 64];    /* a GS/OS string: length word, text */

/* path (relative) under the root, as a GS/OS string in gpath. */
static unsigned short put_path(const char *path)
{
    unsigned short n = (unsigned short)strlen(path), r;
    char *p = (char *)(gpath + 1);
    unsigned short pb[4];

    if (root == 0) {
        root = "9/";
        strcpy(p, "9/DATA");
        gpath[0] = 6;
        pb[0] = 2;                      /* GetFileInfo: pathname, access */
        pb[1] = LO(gpath);
        pb[2] = HI(gpath);
        if (gsos_call(GS_GETFILEINFO, pb) != 0)
            root = "/ULTIMA6/";
        gs_data_root = root[0] == '9' ? '9' : 'U';
    }
    r = path[0] == '/' ? 0 : (unsigned short)strlen(root);
    if (n == 0 || r + n > 2 * 64)
        return PF_E_NAME;
    memcpy(p, root, r);
    memcpy(p + r, path, n);
    gpath[0] = r + n;
    return 0;
}

/* When this program quits, GS/OS is to start the program `name` that
 * lies beside the DATA folder (the game quits into its ending this way,
 * as the ST's loader runs END.PRG after GAME.PRG). 0, or PF_E_NAME. */
extern unsigned short gs_quit_parms[4];
static unsigned short next_path[1 + 32];

unsigned short gs_quit_into(const char *name)
{
    unsigned short e = put_path(name);

    if (e || gpath[0] > 62)
        return PF_E_NAME;
    memcpy(next_path, gpath, 2 + gpath[0]);
    gs_quit_parms[0] = 2;               /* pathname, flags */
    gs_quit_parms[1] = LO(next_path);
    gs_quit_parms[2] = HI(next_path);
    gs_quit_parms[3] = 0;
    return 0;
}

/* Is there a file `name` beside the DATA folder? */
unsigned short gs_beside(const char *name)
{
    unsigned short pb[4];

    if (put_path(name))
        return 0;
    pb[0] = 2;                          /* GetFileInfo: pathname, access */
    pb[1] = LO(gpath);
    pb[2] = HI(gpath);
    return gsos_call(GS_GETFILEINFO, pb) == 0;
}

static unsigned short set_mark(unsigned short ref, unsigned long pos)
{
    unsigned short pb[5];
    pb[0] = 3;                          /* refNum, base (0: from the start), displacement */
    pb[1] = ref;
    pb[2] = 0;
    pb[3] = LO(pos);
    pb[4] = HI(pos);
    return gsos_call(GS_SETMARK, pb);
}

unsigned short pfb_open(const char *path, int mode, unsigned short *ref, unsigned long *eof)
{
    unsigned short pb[7], e;

    if ((e = put_path(path)) != 0)
        return e;
    if (mode == PF_WRITE) {
        pb[0] = 4;                      /* pathname, access $C3, type BIN, aux 0 */
        pb[1] = LO(gpath);
        pb[2] = HI(gpath);
        pb[3] = 0xC3;
        pb[4] = 0x06;
        pb[5] = 0;
        pb[6] = 0;
        e = gsos_call(GS_CREATE, pb);
        if (e && e != 0x47)             /* $47: duplicate pathname */
            return e;
    }
    pb[0] = 2;                          /* refNum (out), pathname */
    pb[1] = 0;
    pb[2] = LO(gpath);
    pb[3] = HI(gpath);
    if ((e = gsos_call(GS_OPEN, pb)) != 0)
        return e;
    *ref = pb[1];
    pb[0] = mode == PF_WRITE ? 3 : 2;   /* SetEOF: refNum, base, 0; GetEOF: refNum, eof */
    pb[1] = *ref;
    pb[2] = pb[3] = pb[4] = 0;
    e = gsos_call(mode == PF_WRITE ? GS_SETEOF : GS_GETEOF, pb);
    if (e) {
        pfb_close(*ref);
        return e;
    }
    *eof = mode == PF_WRITE ? 0 : ((unsigned long)pb[3] << 16 | pb[2]);
    return 0;
}

unsigned short pfb_close(unsigned short ref)
{
    unsigned short pb[2];
    pb[0] = 1;
    pb[1] = ref;
    return gsos_call(GS_CLOSE, pb);
}

/* Read or Write: refNum, dataBuffer, requestCount, transferCount (out). */
static unsigned short xfer(unsigned short call, unsigned short ref, unsigned long pos,
                           const void *buf, unsigned short n, unsigned short *done)
{
    unsigned short pb[8], e;

    *done = 0;
    if ((e = set_mark(ref, pos)) != 0)
        return e;
    pb[0] = 4;
    pb[1] = ref;
    pb[2] = LO(buf);
    pb[3] = HI(buf);
    pb[4] = n;
    pb[5] = 0;
    pb[6] = pb[7] = 0;
    e = gsos_call(call, pb);
    *done = pb[6];
    return e;
}

unsigned short pfb_read(unsigned short ref, unsigned long pos, void *dst, unsigned short n,
                        unsigned short *got)
{
    unsigned short e = xfer(GS_READ, ref, pos, dst, n, got);
    return e == 0x4C ? 0 : e;           /* EOF: a short count, reported by the caller */
}

unsigned short pfb_write(unsigned short ref, unsigned long pos, const void *src, unsigned short n,
                         unsigned short *put)
{
    return xfer(GS_WRITE, ref, pos, src, n, put);
}

unsigned short pfb_destroy(const char *path)
{
    unsigned short pb[3], e;
    if ((e = put_path(path)) != 0)
        return e;
    pb[0] = 1;
    pb[1] = LO(gpath);
    pb[2] = HI(gpath);
    return gsos_call(GS_DESTROY, pb);
}

/* ChangePath: pathname, newPathname. */
unsigned short pfb_rename(const char *from, const char *to)
{
    static unsigned short gpath2[1 + 64];
    unsigned short pb[5], e;

    if ((e = put_path(to)) != 0)
        return e;
    memcpy(gpath2, gpath, sizeof gpath);
    if ((e = put_path(from)) != 0)
        return e;
    pb[0] = 2;
    pb[1] = LO(gpath);
    pb[2] = HI(gpath);
    pb[3] = LO(gpath2);
    pb[4] = HI(gpath2);
    return gsos_call(GS_CHANGEPATH, pb);
}
