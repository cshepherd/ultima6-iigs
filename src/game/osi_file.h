/* osi_file.h - the game's file calls (IIGS: in place of the MS-DOS source's
 * OSI_FILE.H; implemented in src/game/osi.c over include/pfile.h).
 *
 * The arguments are in the MS-DOS order (handle first). An offset of -1
 * carries on from where the last call on that handle stopped; any other
 * offset is from the start of the file. A name is one of the game's own
 * ("savegame\\objlist"); it is mapped onto the volume by pf_data_path. */
#ifndef __OSI_FILE_H__
#define __OSI_FILE_H__

/* Error management, as in the MS-DOS source: the last error code, where
 * it arose (1 open, 2 read, 3 write, 4 create), and the file's name. */
extern int D_0332;
extern int D_0334;
extern char *D_0336;

int OSI_open(char *path);                       /* a handle, or -1 */
int OSI_create(char *path);
int OSI_close(int handle);
unsigned long OSI_read(int handle, unsigned long offset, unsigned long length, void *buf);
unsigned long OSI_write(int handle, unsigned long offset, unsigned long length, void *buf);
unsigned long OSI_fileSize(int handle);
int OSI_delete(char *path);
int OSI_rename(char *from, char *to);

/* IIGS: n big-endian 16-bit words at p turned to this machine's order,
 * or back (the same operation). The ST files hold every 16-bit number
 * high byte first; see src/game/gamefile.c. */
void be16_fix(void *p, unsigned n);

/* The ST's random numbers (GAME.PRG text+0x308..0x35f): a value from lo
 * to hi inclusive; OSI_randomize sets the seed's low word. */
int OSI_rand(int lo, int hi);
void OSI_randomize(unsigned seed);
unsigned OSI_clock();
/* The MS-DOS source has a second entry to each of these two. */
#define OSI_Rand OSI_rand
#define OSI_Read OSI_read

/* LZW (src/engine/lzw.c): expand the compressed data that starts at
 * offset of an open file into dest; the last argument, the MS-DOS
 * decoder's work segment, is ignored. Returns dest, or 0 on bad data. */
void far *decompress(int handle, unsigned long offset, void far *dest, unsigned work);

#endif
