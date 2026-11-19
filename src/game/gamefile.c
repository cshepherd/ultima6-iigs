/* gamefile.c - the ST's file records (gamefile.h). IIGS only: there is no
 * such file in the MS-DOS source, whose game reads its tables raw. */
#include "u6.h"
#include "gamefile.h"

void CoordCpy(struct coord far *dst, struct coord far *src)
{
	dst->raw[0] = src->raw[0];
	dst->raw[1] = src->raw[1];
	dst->raw[2] = src->raw[2];
}

#define CHUNK 64                        /* records moved per file call */

void GF_readWords(int fh, void far *dst, unsigned n)
{
	OSI_read(fh, -1, (unsigned long)n * 2, dst);
	be16_fix(dst, n);
}

void GF_writeWords(int fh, void far *src, unsigned n)
{
	be16_fix(src, n);
	OSI_write(fh, -1, (unsigned long)n * 2, src);
	be16_fix(src, n);
}

void GF_readCoords(int fh, struct coord far *dst, unsigned n)
{
	static unsigned char buf[CHUNK * 3];
	unsigned i, k;
	unsigned char *b;

	while(n) {
		k = n > CHUNK ? CHUNK : n;
		OSI_read(fh, -1, (unsigned long)k * 3, buf);
		b = buf;
		for(i = 0; i < k; i++) {
			dst->raw[0] = b[0];
			dst->raw[1] = b[1];
			dst->raw[2] = b[2];
			b += 3;
			dst++;
		}
		n -= k;
	}
}

void GF_writeCoords(int fh, struct coord far *src, unsigned n)
{
	static unsigned char buf[CHUNK * 3];
	unsigned i, k;
	unsigned char *b;

	while(n) {
		k = n > CHUNK ? CHUNK : n;
		b = buf;
		for(i = 0; i < k; i++) {
			b[0] = src->raw[0];
			b[1] = src->raw[1];
			b[2] = src->raw[2];
			b += 3;
			src++;
		}
		OSI_write(fh, -1, (unsigned long)k * 3, buf);
		n -= k;
	}
}

void GF_readSchedule(int fh, unsigned n)
{
	static unsigned char buf[CHUNK * 5];
	struct tSchedule far *dst = Schedule;
	unsigned i, k;
	unsigned char *b;

	while(n) {
		k = n > CHUNK ? CHUNK : n;
		OSI_read(fh, -1, (unsigned long)k * 5, buf);
		b = buf;
		for(i = 0; i < k; i++) {
			dst->time = b[0];
			dst->action = b[1];
			dst->xyz.raw[0] = b[2];
			dst->xyz.raw[1] = b[3];
			dst->xyz.raw[2] = b[4];
			b += 5;
			dst++;
		}
		n -= k;
	}
}

/* ---- the saved variables ----
 * The block as the file has it, $82 bytes. Offsets are from IsOnQuest
 * (D_2C4A.h gives each variable's MS-DOS address; the ST's block is laid
 * out the same, with its words big-endian). */
#define STATE_BYTES 0x82

static unsigned char state[STATE_BYTES];

static unsigned get16(unsigned at)
{
	return ((unsigned)state[at] << 8) | state[at + 1];
}

static void put16(unsigned at, unsigned v)
{
	state[at] = (unsigned char)(v >> 8);
	state[at + 1] = (unsigned char)v;
}

void GF_readState(int fh)
{
	int i, j;

	OSI_read(fh, -1, STATE_BYTES, state);
	IsOnQuest = state[0x00];
	NextSleep = state[0x01];
	Time_M = state[0x02];
	Time_H = state[0x03];
	Date_D = state[0x04];
	Date_M = state[0x05];
	Date_Y = get16(0x06);
	KARMA = state[0x08];
	WindDir = state[0x09];
	Active = state[0x0a];
	D_2C55 = state[0x0b];
	MapX = get16(0x0c);
	MapY = get16(0x0e);
	MapZ = get16(0x10);
	for(i = 0; i < 16; i++)
		SpellFx[i] = state[0x12 + i];
	D_2C6C = get16(0x22);
	D_2C6E = state[0x24];
	CaughtFish = state[0x25];
	DrunkCounter = state[0x26];
	MustRingBell = state[0x27];
	SoundFlag = get16(0x28);
	for(i = 0; i < 8; i++)
		for(j = 0; j < 3; j++)
			D_2C74[i][j] = get16(0x2a + (i * 3 + j) * 2);
	D_2CA4 = get16(0x5a);
	D_2CA6 = get16(0x5c);
	D_2CA8 = get16(0x5e);
	for(i = 0; i < 8; i++) {
		PathObject[i] = state[0x60 + i];
		PathCounter[i] = state[0x68 + i];
		PathTries[i] = state[0x70 + i];
	}
	InCombat = state[0x78];
	D_2CC3 = state[0x79];
	D_2CC4 = state[0x7a];
	DefaultCommand = state[0x7b];
	D_2CC6 = state[0x7c];
	D_2CC7 = state[0x7d];
	D_2CC8 = state[0x7e];
	D_2CC9 = state[0x7f];
	D_2CCA = state[0x80];
	D_2CCB = state[0x81];
}

void GF_writeState(int fh)
{
	int i, j;

	state[0x00] = IsOnQuest;
	state[0x01] = NextSleep;
	state[0x02] = Time_M;
	state[0x03] = Time_H;
	state[0x04] = Date_D;
	state[0x05] = Date_M;
	put16(0x06, Date_Y);
	state[0x08] = KARMA;
	state[0x09] = WindDir;
	state[0x0a] = Active;
	state[0x0b] = D_2C55;
	put16(0x0c, MapX);
	put16(0x0e, MapY);
	put16(0x10, MapZ);
	for(i = 0; i < 16; i++)
		state[0x12 + i] = SpellFx[i];
	put16(0x22, D_2C6C);
	state[0x24] = D_2C6E;
	state[0x25] = CaughtFish;
	state[0x26] = DrunkCounter;
	state[0x27] = MustRingBell;
	put16(0x28, SoundFlag);
	for(i = 0; i < 8; i++)
		for(j = 0; j < 3; j++)
			put16(0x2a + (i * 3 + j) * 2, D_2C74[i][j]);
	put16(0x5a, D_2CA4);
	put16(0x5c, D_2CA6);
	put16(0x5e, D_2CA8);
	for(i = 0; i < 8; i++) {
		state[0x60 + i] = PathObject[i];
		state[0x68 + i] = PathCounter[i];
		state[0x70 + i] = PathTries[i];
	}
	state[0x78] = InCombat;
	state[0x79] = D_2CC3;
	state[0x7a] = D_2CC4;
	state[0x7b] = DefaultCommand;
	state[0x7c] = D_2CC6;
	state[0x7d] = D_2CC7;
	state[0x7e] = D_2CC8;
	state[0x7f] = D_2CC9;
	state[0x80] = D_2CCA;
	state[0x81] = D_2CCB;
	OSI_write(fh, -1, STATE_BYTES, state);
}

/* ---- object blocks ----
 * In place: the file's records are the smaller, so unpacking goes from the
 * last record down and packing from the first up, and neither overwrites
 * a record it has yet to read. */
void GF_unpackObjects(unsigned n)
{
	unsigned char far *src = (unsigned char far *)ScratchBuf + (n - 1) * 8;
	unsigned char b[8];
	unsigned i, k;

	for(i = n; i; i--) {
		for(k = 0; k < 8; k++)
			b[k] = src[k];
		ScratchBuf->inner[i - 1]._00 = b[0];
		ScratchBuf->inner[i - 1]._01.raw[0] = b[1];
		ScratchBuf->inner[i - 1]._01.raw[1] = b[2];
		ScratchBuf->inner[i - 1]._01.raw[2] = b[3];
		ScratchBuf->inner[i - 1]._04 = ((unsigned)b[4] << 8) | b[5];
		ScratchBuf->inner[i - 1]._06 = ((unsigned)b[6] << 8) | b[7];
		src -= 8;
	}
}

void GF_packObjects(unsigned n)
{
	unsigned char far *dst = (unsigned char far *)ScratchBuf;
	struct t_9E39_inner far *rec;
	unsigned char b[8];
	unsigned i, k, v;

	for(i = 0; i < n; i++) {
		/* (through a pointer: fcc does not read x->a[i].b.c[j]) */
		rec = &ScratchBuf->inner[i];
		b[0] = rec->_00;
		b[1] = rec->_01.raw[0];
		b[2] = rec->_01.raw[1];
		b[3] = rec->_01.raw[2];
		v = rec->_04;
		b[4] = (unsigned char)(v >> 8);
		b[5] = (unsigned char)v;
		v = rec->_06;
		b[6] = (unsigned char)(v >> 8);
		b[7] = (unsigned char)v;
		for(k = 0; k < 8; k++)
			dst[k] = b[k];
		dst += 8;
	}
}
