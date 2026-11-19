/* Buffered file access shaped like the calls the game makes (see
 * include/pfile.h): positions, a per-file 512-byte cache for
 * byte-at-a-time reads, errors, and name mapping. The calls themselves are
 * the back end's (include/pfile_be.h). */
#include <string.h>
#include "pfile.h"
#include "pfile_be.h"

#define CACHE_LEN 512u

struct pfile {
    unsigned char open;
    unsigned short ref;         /* the back end's reference */
    unsigned short err;
    unsigned long pos;          /* logical position */
    unsigned long eof;          /* file length */
    unsigned long cache_pos;    /* file offset of cache[0] */
    unsigned short cache_len;   /* valid bytes in cache */
    unsigned short cnext;       /* pf_getc's fast path: cache[cnext] is at pos, */
    unsigned short cleft;       /* with cleft bytes from there; 0 = recompute */
    unsigned char cache[CACHE_LEN];
};

static struct pfile files[PF_MAX_FILES];
static unsigned short last_err;

static unsigned short fail(struct pfile *f, unsigned short err)
{
    if (f)
        f->err = err;
    last_err = err;
    return err;
}

static struct pfile *get(int fd)
{
    if (fd < 0 || fd >= PF_MAX_FILES || !files[fd].open) {
        last_err = PF_E_BAD_FD;
        return 0;
    }
    return &files[fd];
}

int pf_open(const char *path, int mode)
{
    unsigned short e, ref;
    unsigned long eof;
    int fd;
    struct pfile *f;

    for (fd = 0; fd < PF_MAX_FILES && files[fd].open; fd++)
        ;
    if (fd == PF_MAX_FILES) {
        fail(0, PF_E_NO_FD);
        return -1;
    }
    if ((e = pfb_open(path, mode, &ref, &eof)) != 0) {
        fail(0, e);
        return -1;
    }
    f = &files[fd];
    memset(f, 0, sizeof *f);
    f->open = 1;
    f->ref = ref;
    f->eof = eof;
    last_err = 0;
    return fd;
}

int pf_close(int fd)
{
    struct pfile *f = get(fd);
    unsigned short e;
    if (!f)
        return -1;
    e = pfb_close(f->ref);
    f->open = 0;
    fail(0, e);
    return e ? -1 : 0;
}

unsigned long pf_read(int fd, void *dst, unsigned long n)
{
    struct pfile *f = get(fd);
    unsigned char *out = (unsigned char *)dst;
    unsigned long done = 0;
    unsigned short got, err;
    if (f)
        f->cleft = 0;                  /* pf_getc fast path: recompute */

    if (!f)
        return 0;
    f->err = 0;
    while (done < n) {
        unsigned long want = n - done;
        if (f->pos >= f->cache_pos && f->pos < f->cache_pos + f->cache_len) {
            unsigned short off = (unsigned short)(f->pos - f->cache_pos);
            unsigned short avail = f->cache_len - off;
            unsigned short k = want < avail ? (unsigned short)want : avail;
            memcpy(out + done, f->cache + off, k);
            done += k;
            f->pos += k;
            continue;
        }
        if (want >= CACHE_LEN) {
            /* Large reads skip the cache. */
            unsigned short chunk = want > pfb_chunk ? pfb_chunk : (unsigned short)want;
            err = pfb_read(f->ref, f->pos, out + done, chunk, &got);
            if (err) { fail(f, err); break; }
            done += got;
            f->pos += got;
            if (got < chunk) { fail(f, 0x4C); break; }
        } else {
            err = pfb_read(f->ref, f->pos, f->cache, CACHE_LEN, &got);
            if (err) { fail(f, err); break; }
            f->cache_pos = f->pos;
            f->cache_len = got;
            if (got == 0) { fail(f, 0x4C); break; }
        }
    }
    if (!f->err)
        last_err = 0;
    return done;
}

int pf_getc(int fd)
{
    struct pfile *f = get(fd);
    unsigned char c;
    unsigned short off;
    if (!f)
        return -1;
    /* Fast path: no 32-bit arithmetic but the position step. Every other
     * call that moves pos or refills the cache zeroes cleft. */
    if (f->cleft) {
        f->cleft--;
        f->pos++;
        return f->cache[f->cnext++];
    }
    if (f->pos >= f->cache_pos && f->pos < f->cache_pos + f->cache_len) {
        off = (unsigned short)(f->pos - f->cache_pos);
        f->cnext = off + 1;
        f->cleft = f->cache_len - off - 1;
        f->pos++;
        return f->cache[off];
    }
    return pf_read(fd, &c, 1) == 1 ? c : -1;
}

/* A test's fault: if not 0, the pf_fail_write-th write of at least one
 * byte from now writes nothing and reports the volume full ($48), once
 * (src/engine/main.c sets it from DATA/U6TEST; tools/run_game.py
 * --fail-write). What a program does about a failed write cannot be
 * tried any other way: the volume is a file MAME grows as it likes. */
unsigned short pf_fail_write = 0;

unsigned long pf_write(int fd, const void *src, unsigned long n)
{
    struct pfile *f = get(fd);
    const unsigned char *in = (const unsigned char *)src;
    unsigned long done = 0;
    unsigned short e, chunk, put;
    if (f)
        f->cleft = 0;                  /* pf_getc fast path: recompute */

    if (!f)
        return 0;
    if (n && pf_fail_write && --pf_fail_write == 0) {
        fail(f, 0x48);
        return 0;
    }
    f->err = 0;
    f->cache_len = 0;
    while (done < n) {
        chunk = (n - done) > pfb_chunk ? pfb_chunk : (unsigned short)(n - done);
        e = pfb_write(f->ref, f->pos, in + done, chunk, &put);
        done += put;
        f->pos += put;
        if (f->pos > f->eof)
            f->eof = f->pos;
        if (e) { fail(f, e); break; }
    }
    if (!f->err)
        last_err = 0;
    return done;
}

int pf_seek(int fd, long offset, int whence)
{
    struct pfile *f = get(fd);
    long base;
    if (f)
        f->cleft = 0;                  /* pf_getc fast path: recompute */
    if (!f)
        return -1;
    base = whence == PF_SEEK_SET ? 0 : whence == PF_SEEK_CUR ? (long)f->pos : (long)f->eof;
    if (base + offset < 0 || (unsigned long)(base + offset) > f->eof) {
        fail(f, 0x4D);
        return -1;
    }
    f->pos = (unsigned long)(base + offset);
    f->err = 0;
    last_err = 0;
    return 0;
}

long pf_tell(int fd)
{
    struct pfile *f = get(fd);
    return f ? (long)f->pos : -1;
}

long pf_size(int fd)
{
    struct pfile *f = get(fd);
    return f ? (long)f->eof : -1;
}

int pf_destroy(const char *path)
{
    unsigned short e = pfb_destroy(path);
    fail(0, e);
    return e ? -1 : 0;
}

int pf_rename(const char *from, const char *to)
{
    unsigned short e = pfb_rename(from, to);
    fail(0, e);
    return e ? -1 : 0;
}

unsigned short pf_error(int fd)
{
    struct pfile *f = get(fd);
    return f ? f->err : PF_E_BAD_FD;
}

unsigned short pf_last_error(void) { return last_err; }

unsigned short pf_data_path(const char *name, char *out, unsigned short out_len)
{
    const char *s = name;
    unsigned short n = 5, part = 0;

    if (s[0] && s[1] == ':')            /* an ST drive: "a:" */
        s += 2;
    while (*s == '\\' || *s == '/')
        s++;
    if (*s == 0 || out_len < 6)
        return PF_E_NAME;
    memcpy(out, "DATA/", 5);
    for (; *s; s++) {
        char c = *s;
        if (n + 1 >= out_len)
            return PF_E_NAME;
        if (c == '\\' || c == '/') {
            if (part == 0)
                return PF_E_NAME;
            out[n++] = '/';
            part = 0;
            continue;
        }
        if (c >= 'a' && c <= 'z')
            c -= 'a' - 'A';
        if (!((c >= 'A' && c <= 'Z') || (part && ((c >= '0' && c <= '9') || c == '.'))))
            return PF_E_NAME;
        if (++part > 15)
            return PF_E_NAME;
        out[n++] = c;
    }
    out[n] = 0;
    return part ? 0 : PF_E_NAME;
}
