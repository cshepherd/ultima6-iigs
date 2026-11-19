/* gamefile.h - the ST's file records, to and from this program's memory.
 *
 * IIGS: the MS-DOS and ST games read and write their tables straight
 * between file and memory. That cannot be done here, for two reasons:
 *  - the ST's files hold every 16-bit number high byte first, and the
 *    65816 wants it low byte first (the packed 3-byte positions are byte
 *    for byte the same on all three machines);
 *  - fcc pads structs: a position is 4 bytes in memory and 3 in a file, a
 *    schedule entry 6 and 5, an object record 10 and 8.
 * So each kind of record is read and written here, field by field. All of
 * these carry on from the file's current position, as OSI_read with an
 * offset of -1 does. What is written is the ST's format again: a game
 * saved here has the layout of an ST save. */
#ifndef GAMEFILE_H
#define GAMEFILE_H

/* n big-endian words. */
void GF_readWords(int fh, void far *dst, unsigned n);
void GF_writeWords(int fh, void far *src, unsigned n);

/* n positions, 3 bytes each in the file. */
void GF_readCoords(int fh, struct coord far *dst, unsigned n);
void GF_writeCoords(int fh, struct coord far *src, unsigned n);

/* n schedule entries, 5 bytes each in the file, into Schedule[]. */
void GF_readSchedule(int fh, unsigned n);

/* The saved game's block of variables, IsOnQuest up to D_2CCC ($82 bytes;
 * D_2C4A.c). */
void GF_readState(int fh);
void GF_writeState(int fh);

/* An object block's records in ScratchBuf: n file records of 8 bytes
 * (status, 3 position bytes, type/frame word, quantity/quality word)
 * spread out in place into ScratchBuf->inner[], and back. */
void GF_unpackObjects(unsigned n);
void GF_packObjects(unsigned n);

#endif
