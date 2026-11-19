/* pfile_be.h - the operating-system half of the pf_* file calls
 * (include/pfile.h). src/platform/iigs/pfile.c keeps the buffering,
 * positions and errors; the back end does the calls
 * (src/platform/gsos/gsfile.c). Errors are GS/OS's codes or PF_E_*. */
#ifndef PFILE_BE_H
#define PFILE_BE_H

/* The most one pfb_read or pfb_write moves. */
extern const unsigned short pfb_chunk;

/* Open path (PF_WRITE: create if missing, then truncate); *ref is the
 * back end's reference, *eof the length (0 for PF_WRITE). */
unsigned short pfb_open(const char *path, int mode, unsigned short *ref, unsigned long *eof);
unsigned short pfb_close(unsigned short ref);
/* Up to n (<= pfb_chunk) bytes at pos to dst (any 24-bit address); *got
 * the count, short at end of file without an error. */
unsigned short pfb_read(unsigned short ref, unsigned long pos, void *dst, unsigned short n,
                        unsigned short *got);
unsigned short pfb_write(unsigned short ref, unsigned long pos, const void *src, unsigned short n,
                         unsigned short *put);
unsigned short pfb_destroy(const char *path);
unsigned short pfb_rename(const char *from, const char *to);

#endif
