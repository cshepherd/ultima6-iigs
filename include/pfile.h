/* Buffered file access shaped like the stdio/OSI calls the game makes
 * (open, read, seek, tell, getc, write, close), over GS/OS.
 *
 * Paths are relative to the game's folder (src/platform/gsos/gsfile.c);
 * pf_data_path() maps one of the game's own file names to its place there.
 * Reads of any size go to any 24-bit address. Byte-at-a-time reads come
 * from a per-file 512-byte cache.
 *
 * Errors: every call records an error code for the file (pf_error) and
 * globally (pf_last_error). Codes are GS/OS's ($46 file not found, $44
 * path not found, $4C end of file, $4D position out of range, $48 volume
 * full, $4E access error, ...) or PF_E_* below.
 */
#ifndef PFILE_H
#define PFILE_H

#define PF_MAX_FILES 6

#define PF_E_NO_FD    0xF0   /* all PF_MAX_FILES in use */
#define PF_E_BAD_FD   0xF1   /* not an open file */
#define PF_E_NAME     0xF2   /* name too long or not mappable */

#define PF_SEEK_SET 0
#define PF_SEEK_CUR 1
#define PF_SEEK_END 2

#define PF_READ   0
#define PF_WRITE  1          /* create if missing, truncate */

/* Open `path`; returns a file number 0..PF_MAX_FILES-1, or -1. */
int pf_open(const char *path, int mode);
int pf_close(int fd);
/* Read up to n bytes to dst; returns the count (short at end of file,
 * with error $4C). */
unsigned long pf_read(int fd, void *dst, unsigned long n);
unsigned long pf_write(int fd, const void *src, unsigned long n);
/* Next byte 0..255, or -1 at end of file or on error. */
int pf_getc(int fd);
/* 0 on success; -1 with error $4D if the position would be outside
 * 0..end of file. */
int pf_seek(int fd, long offset, int whence);
long pf_tell(int fd);
long pf_size(int fd);
int pf_destroy(const char *path);
int pf_rename(const char *from, const char *to);
unsigned short pf_error(int fd);
unsigned short pf_last_error(void);
extern unsigned short pf_fail_write;    /* a test's fault (pfile.c) */

/* One of the game's file names ("maptiles.ega", "savegame\\objlist", any
 * case, '\\' or '/' between folders, an ST drive prefix "a:" dropped) to
 * its path under the game's folder: "DATA/MAPTILES.EGA",
 * "DATA/SAVEGAME/OBJLIST". Every name the game uses is already a legal
 * ProDOS name (15 characters, a letter first, letters, digits and '.').
 * Returns 0, or PF_E_NAME. */
unsigned short pf_data_path(const char *st_name, char *out, unsigned short out_len);

#endif
