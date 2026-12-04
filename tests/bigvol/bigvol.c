/* bigvol.c - how much of a large disk image does this IIGS's disk card
 * read? A GS/OS program: lists the disks GS/OS has, then reads the first,
 * middle and last sector of every file of the volume BIGTEST
 * (make_volume.py), each of which says where it belongs, and shows the
 * volume as a map, a row for every 32 MB. It writes to no disk. */
#include "gsos.h"
#include "pfile.h"

#define GS_VOLUME 0x2008
#define GS_DINFO  0x202C
#define LO(x) ((unsigned short)(unsigned long)(x))
#define HI(x) ((unsigned short)((unsigned long)(x) >> 16))
#define MAGIC 0x54474942UL
#define FILES_MOST 192

/* for tests (found by gs_sig) */
unsigned short bv_good, bv_wrong, bv_error, bv_first = 0xFFFF, bv_files, bv_done;
unsigned short bv_firsterr;
unsigned long bv_asked, bv_got;         /* the first wrong sector: the one wanted, the one read */

static unsigned short row, col;
static unsigned short sector[256];
static unsigned short devbuf[34], volbuf[34];

static unsigned char *io(unsigned long a)
{
    volatile unsigned long v = a;
    return (unsigned char *)v;
}

static void at(unsigned short r, unsigned short c) { row = r; col = c; }

static void ch(char c)
{
    unsigned long a = 0xE00400UL + ((unsigned long)(row & 7) << 7) + (row >> 3) * 40 + col;

    if (col < 40 && row < 24)
        *io(a) = (unsigned char)(c | 0x80);
    col++;
}

static void str(const char *s) { while (*s) ch(*s++); }

static void num(unsigned long n, unsigned short width)
{
    char d[12];
    unsigned short k = 0;

    do {
        d[k++] = (char)('0' + (unsigned short)(n % 10));
        n /= 10;
    } while (n);
    while (width > k) {
        ch(' ');
        width--;
    }
    while (k)
        ch(d[--k]);
}

static void text_screen(void)
{
    unsigned short r, c;

    *io(0xE0C029UL) = (unsigned char)(*io(0xE0C029UL) & 0x7F);  /* super hi-res off */
    *io(0xE0C000UL) = 0;                /* 80STORE off */
    *io(0xE0C00CUL) = 0;                /* 40 columns */
    *io(0xE0C051UL) = 0;                /* text */
    *io(0xE0C054UL) = 0;                /* page 1 */
    for (r = 0; r < 24; r++) {
        at(r, 0);
        for (c = 0; c < 40; c++)
            ch(' ');
    }
}

/* A line for each disk of GS/OS's: slot, blocks, its volume's name. */
static void disks(void)
{
    unsigned short pb[12], vb[12], d, k, r = 2;

    at(1, 0);
    str("DISKS   SLOT  BLOCKS  VOLUME");
    for (d = 1; d < 40 && r < 9; d++) {
        pb[0] = 8;
        pb[1] = d;
        devbuf[0] = 66;
        pb[2] = LO(devbuf);
        pb[3] = HI(devbuf);
        if (gsos_call(GS_DINFO, pb) != 0)
            break;
        if (!(pb[4] & 0x0080))          /* a block device */
            continue;
        vb[0] = 6;
        vb[1] = LO(devbuf + 1);
        vb[2] = HI(devbuf + 1);
        volbuf[0] = 66;
        vb[3] = LO(volbuf);
        vb[4] = HI(volbuf);
        if (gsos_call(GS_VOLUME, vb) != 0)
            continue;                   /* nothing in it */
        at(r++, 0);
        num((unsigned long)d, 4);
        num((unsigned long)(pb[7] & 7), 7);
        num((unsigned long)vb[5] | (unsigned long)vb[6] << 16, 9);
        str("  ");
        for (k = 0; k < volbuf[1] && k < 18; k++)
            ch(((char *)(volbuf + 2))[k]);
    }
}

/* Sector s of file n, already open: 0 right, 1 another sector, 2 an error. */
static unsigned short check(int fd, unsigned short n, unsigned short s)
{
    unsigned long want;

    if (pf_seek(fd, (long)s << 9, PF_SEEK_SET) != 0 || pf_read(fd, sector, 512UL) != 512UL) {
        if (!bv_firsterr)
            bv_firsterr = pf_last_error();
        return 2;
    }
    if (sector[0] == LO(MAGIC) && sector[1] == HI(MAGIC) && sector[2] == n && sector[3] == s
        && sector[250] == sector[0] && sector[252] == n && sector[253] == s)
        return 0;
    if (bv_first == 0xFFFF && sector[0] == LO(MAGIC) && sector[1] == HI(MAGIC)) {
        want = ((unsigned long)n << 11) + s;
        bv_asked = want;
        bv_got = ((unsigned long)sector[2] << 11) + sector[3];
    }
    return 1;
}

static void files(void)
{
    char path[16];
    unsigned short n, r, e, k;
    int fd;

    for (n = 0; n < FILES_MOST; n++) {
        path[0] = '/';
        for (k = 0; k < 7; k++)
            path[1 + k] = "BIGTEST"[k];
        path[8] = '/';
        path[9] = 'F';
        path[10] = (char)('0' + n / 100);
        path[11] = (char)('0' + n / 10 % 10);
        path[12] = (char)('0' + n % 10);
        path[13] = 0;
        fd = pf_open(path, PF_READ);
        if (fd < 0) {
            e = pf_last_error();
            if (n == 0 || e == 0x46) {  /* no volume, or past the last file */
                if (n == 0)
                    bv_firsterr = e;
                break;
            }
            if (!bv_firsterr)
                bv_firsterr = e;
            r = 2;
        } else {
            r = check(fd, n, 0);
            if (!r)
                r = check(fd, n, 1024);
            if (!r)
                r = check(fd, n, 2047);
            pf_close(fd);
        }
        bv_files++;
        if (r == 0)
            bv_good++;
        else {
            if (r == 1)
                bv_wrong++;
            else
                bv_error++;
            if (bv_first == 0xFFFF)
                bv_first = n;
        }
        if ((n & 31) == 0) {
            at(11 + (n >> 5), 0);
            num((unsigned long)n, 3);
            str(" MB ");
        }
        at(11 + (n >> 5), 7 + (n & 31));
        ch(r == 0 ? '.' : r == 1 ? 'X' : 'E');
    }
}

static void verdict(void)
{
    at(18, 0);
    if (bv_files == 0) {
        str("NO VOLUME BIGTEST. GS/OS ERROR ");
        num((unsigned long)bv_firsterr, 0);
        return;
    }
    num((unsigned long)bv_good, 0);
    str(" MB RIGHT, ");
    num((unsigned long)bv_wrong, 0);
    str(" WRONG, ");
    num((unsigned long)bv_error, 0);
    str(" ERRORS");
    at(20, 0);
    if (bv_good == bv_files) {
        str("PASS: THE WHOLE VOLUME READS RIGHT");
        return;
    }
    str("FAIL: FIRST FAULT AT ");
    num((unsigned long)bv_first, 0);
    str(" MB");
    at(21, 0);
    if (bv_got != bv_asked) {
        str("WANTED SECTOR ");
        num(bv_asked, 0);
        str(", GOT ");
        num(bv_got, 0);
    } else if (bv_firsterr) {
        str("GS/OS ERROR ");
        num((unsigned long)bv_firsterr, 0);
    }
}

int main(void)
{
    text_screen();
    at(0, 0);
    str("LARGE VOLUME TEST");
    disks();
    at(10, 0);
    str("BIGTEST: . RIGHT  X WRONG  E ERROR");
    files();
    verdict();
    at(23, 0);
    str("PRESS A KEY TO QUIT");
    bv_done = 0xB16;
    *io(0xE0C010UL) = 0;
    while (!(*io(0xE0C000UL) & 0x80))
        ;
    *io(0xE0C010UL) = 0;
    *io(0xE0C00DUL) = 0;                /* 80 columns again */
    return 0;
}
