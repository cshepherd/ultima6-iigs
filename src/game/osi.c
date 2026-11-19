/* osi.c - the game's file calls, random numbers and clock (osi_file.h).
 *
 * IIGS: in place of the MS-DOS source's OSILIB assembly (osi_file, rand,
 * delay) and the ST's equivalents (GAME.PRG OSI_open .. OSI_rename,
 * text+0x35eb2 up; OSI_rand, text+0x308). Files go through include/pfile.h.
 *
 * A failed call records what failed in D_0332 (the GS/OS error, or -1 for
 * a transfer that came up short), D_0334 (which call, numbered as the
 * MS-DOS error handler C_0903_0430 expects: 4 delete, 5 read, 6 write) and
 * D_0336 (the file), then calls that handler. On the ST a file that would
 * not open meant "wrong disk": it asked for the disk and tried again for
 * ever. Here it is an error. */
#include "u6.h"
#include "pfile.h"
#include "iigs_tool.h"
#include "dbglog.h"

int D_0332 = 0;
int D_0334 = 0;
char *D_0336 = "";

#define F_OPEN   1
#define F_CREATE 3
#define F_DELETE 4
#define F_READ   5
#define F_WRITE  6
#define F_RENAME 7

static char osi_path[48];

static void failed(int fn, int code, char *name)
{
	D_0334 = fn;
	D_0332 = code;
	if(name)
		D_0336 = name;
	C_0903_0430();
}

static int open_as(char *path, int mode, int fn)
{
	int fd;

	if(pf_data_path(path, osi_path, sizeof osi_path) != 0) {
		failed(fn, PF_E_NAME, path);
		return -1;
	}
	fd = pf_open(osi_path, mode);
	if(fd < 0) {
		failed(fn, pf_last_error(), path);
		return -1;
	}
	return fd;
}

int OSI_open(char *path)
{
	return open_as(path, PF_READ, F_OPEN);
}

int OSI_create(char *path)
{
	return open_as(path, PF_WRITE, F_CREATE);
}

int OSI_close(int handle)
{
	if(handle < 0)
		return -1;
	return pf_close(handle);
}

unsigned long OSI_read(int handle, unsigned long offset, unsigned long length, void *buf)
{
	unsigned long n;

	if(handle < 0)
		return 0;
	if(offset != 0xFFFFFFFFUL)
		pf_seek(handle, (long)offset, PF_SEEK_SET);
	n = pf_read(handle, buf, length);
	if(n != length)
		failed(F_READ, -1, 0);
	return n;
}

unsigned long OSI_write(int handle, unsigned long offset, unsigned long length, void *buf)
{
	unsigned long n;

	if(handle < 0)
		return 0;
	if(offset != 0xFFFFFFFFUL)
		pf_seek(handle, (long)offset, PF_SEEK_SET);
	n = pf_write(handle, buf, length);
	if(n != length)
		failed(F_WRITE, -1, 0);
	return n;
}

unsigned long OSI_fileSize(int handle)
{
	return handle < 0 ? 0 : (unsigned long)pf_size(handle);
}

int OSI_delete(char *path)
{
	if(pf_data_path(path, osi_path, sizeof osi_path) != 0 || pf_destroy(osi_path) != 0) {
		/* (deleting a file that is not there is the usual case: 2, as MS-DOS) */
		failed(F_DELETE, pf_last_error() == 0x46 ? 2 : pf_last_error(), path);
		return -1;
	}
	return 0;
}

int OSI_rename(char *from, char *to)
{
	static char to_path[48];

	if(pf_data_path(from, osi_path, sizeof osi_path) != 0
	|| pf_data_path(to, to_path, sizeof to_path) != 0
	|| pf_rename(osi_path, to_path) != 0) {
		failed(F_RENAME, pf_last_error(), from);
		return -1;
	}
	return 0;
}

void be16_fix(void *p, unsigned n)
{
	unsigned char *b = (unsigned char *)p;
	unsigned char t;

	for(; n; n--) {
		t = b[0];
		b[0] = b[1];
		b[1] = t;
		b += 2;
	}
}

/* ---- random numbers: the ST's (GAME.PRG text+0x304..0x35f) ----
 * A 32-bit seed, 1 at start; OSI_randomize sets its low word (made odd);
 * each number multiplies the seed by 65539 and takes its high word, and
 * OSI_rand reduces that into lo..hi by remainder. Kept exactly, so that a
 * run started from the same seed makes the same choices as the ST. */
unsigned long osi_seed = 1;
unsigned long osi_rand_calls = 0;/* how many numbers were drawn (tests) */
/* (tests) if set (src/engine/main.c, stage 3): the two arguments of each
 * of the first 8192 draws, to lay beside a trace of the ST's
 * (tools/oracle/rand_trace.py) when the two games draw differently */
unsigned *osi_rand_log = 0;

void OSI_randomize(unsigned seed)
{
	osi_seed = (osi_seed & 0xFFFF0000UL) | (seed | 1);
}

/* The result is an int, as the game's source takes it to be (it has no
 * declaration of this function, and compares what comes back with numbers
 * that can be negative: "GetInt(a) / 2 + 15 - GetInt(b) > OSI_rand(1, 30)").
 * Declared unsigned, as it once was here, every such comparison went
 * unsigned and a creature of little wit never lost one. Inside, the
 * arithmetic is the ST's, unsigned. */
int OSI_rand(int lo_, int hi_)
{
	unsigned lo = lo_, hi = hi_;
	unsigned r, t, range;

	osi_seed = osi_seed * 3 + (osi_seed << 16);
	if(osi_rand_log && osi_rand_calls < 8192) {
		t = (unsigned)osi_rand_calls << 1;
		osi_rand_log[t] = lo;
		osi_rand_log[t + 1] = hi;
	}
	osi_rand_calls++;
	r = (unsigned)(osi_seed >> 16);
	if(hi < lo) {/* either order, as on the ST */
		t = lo;
		lo = hi;
		hi = t;
	}
	range = hi - lo + 1;
	if(range == 0)
		return (int)lo;/* all 65536 values: the ST skips its division and returns lo */
	return (int)(lo + r % range);
}

/* The clock, for seeding. */
unsigned OSI_clock()
{
	unsigned long t = 0;

	mt_get_tick(&t);
	return (unsigned)t;
}

/* Empty on the ST as well (GAME.PRG OSI_delay, OSI_delay_clean). */
OSI_delay(int n)
{
}

OSI_delay_clean()
{
}
