/* GS/OS probe: an fcc program as a GS/OS load file (tools/fcc/fcc_omf.py),
 * launched by GS/OS as its startup program. Checks what the toolchain and
 * platform layer have to get right before any game code runs: the banks the
 * Loader chose, calls and function pointers across banks, data through
 * pointers, the Toolbox dispatcher, a GS/OS call, and the pf_* file calls
 * on the ULTIMA6 volume (the second drive). Results go to gs_val[] for
 * tests/gsos/check_gsos.py, which finds the data segment by gs_sig
 * (gsos.c) at its offset in a bank; then the probe waits (it does not quit). */
#include <string.h>
#include "gsos.h"
#include "iigs_tool.h"
#include "pfile.h"

#include "gs_ids.h"           /* enum ID_<case>, ID_COUNT (tests/common/case_ids.py) */

unsigned long gs_val[ID_COUNT];
unsigned short gs_stage;
unsigned short gs_count = ID_COUNT;
unsigned short gs_magic;                /* 0x6500 when finished */

#define R(id, v) do { gs_stage = id; gs_val[id] = (unsigned long)(v); } while (0)

unsigned short gs_seg0_fn(unsigned short n);    /* gs_fill.s, segment 0 */

static unsigned short add3(unsigned short n) { return n + 3; }

typedef unsigned short (*fn)(unsigned short);
fn gs_fns[2] = { add3, gs_seg0_fn };

static const char hello[] = "hello, GS/OS";
unsigned short gs_global;

static unsigned short bank_of(unsigned long a) { return (unsigned short)(a >> 16) & 0xFF; }

static int special(unsigned short b) { return b <= 1 || b == 0xE0 || b == 0xE1; }

extern unsigned short gs_data_root;     /* gsfile.c */
/* (WBUF_LEN, not sizeof wbuf, in comparisons with unsigned longs: fcc
 * widens sizeof's 40000 as a signed int, to $FFFF9C40) */
#define WBUF_LEN 40000UL
static unsigned char wbuf[WBUF_LEN];

static unsigned char pattern(unsigned long i) { return (unsigned char)(i * 7 + (i >> 8)); }

static void file_tests(void)
{
    int fd;
    unsigned long i, n;
    int ok;

    char path[40];

    R(ID_PATH_ERR, pf_data_path("savegame\\objlist", path, sizeof path));
    R(ID_PATH_OK, strcmp(path, "DATA/SAVEGAME/OBJLIST") == 0);
    fd = pf_open(path, PF_READ);
    R(ID_SAVE_OPEN_ERR, fd < 0 ? pf_last_error() : 0);
    pf_close(fd);
    pf_data_path("map", path, sizeof path);
    fd = pf_open(path, PF_READ);
    R(ID_DATA_OPEN_ERR, fd < 0 ? pf_last_error() : 0);
    R(ID_DATA_SIZE, pf_size(fd));
    R(ID_DATA_GETC, pf_getc(fd));
    pf_close(fd);

    for (i = 0; i < WBUF_LEN; i++)
        wbuf[i] = pattern(i);
    fd = pf_open("GSTEST.BIN", PF_WRITE);
    R(ID_WRITE_OPEN_ERR, fd < 0 ? pf_last_error() : 0);
    R(ID_WRITE_COUNT, pf_write(fd, wbuf, WBUF_LEN));
    pf_close(fd);
    memset(wbuf, 0, WBUF_LEN);
    fd = pf_open("GSTEST.BIN", PF_READ);
    R(ID_REOPEN_SIZE, pf_size(fd));
    n = pf_read(fd, wbuf, WBUF_LEN);
    ok = n == WBUF_LEN;
    for (i = 0; ok && i < WBUF_LEN; i++)
        ok = wbuf[i] == pattern(i);
    R(ID_READBACK_OK, ok);
    R(ID_SEEK_GETC_OK, pf_seek(fd, 33333, PF_SEEK_SET) == 0 && pf_getc(fd) == pattern(33333)
                       && pf_tell(fd) == 33334);
    pf_close(fd);
    R(ID_DESTROY_ERR, pf_destroy("GSTEST.BIN") == 0 ? 0 : pf_last_error());
    R(ID_GONE_ERR, pf_open("GSTEST.BIN", PF_READ) < 0 ? pf_last_error() : 0);
    R(ID_DATA_ROOT, gs_data_root);
}

int main(void)
{
    unsigned short out[2], err, db, b0, bm;
    unsigned short vers[2];
    unsigned short *p;
    unsigned long total;

    R(ID_ENTRY_USER_ID, gs_user_id);
    err = tool_call(0x0202, 0, 0, out, 1);              /* MMStartUp */
    R(ID_MMSTARTUP_ID_SAME, err == 0 && out[0] == gs_user_id);
    R(ID_DP, gs_dp);
    db = bank_of((unsigned long)&gs_global);
    b0 = bank_of((unsigned long)gs_seg0_fn);
    bm = bank_of((unsigned long)main);
    R(ID_DATA_BANK, db);
    R(ID_SEG0_BANK, b0);
    R(ID_MAIN_BANK, bm);
    R(ID_BANKS_DISTINCT, db != b0 && db != bm && b0 != bm);
    R(ID_BANKS_NOT_SPECIAL, !special(db) && !special(b0) && !special(bm));
    R(ID_SEG0_CALL, gs_seg0_fn(7));
    R(ID_FPTR_CALLS, gs_fns[1](gs_fns[0](7)));
    R(ID_STRING_OK, strlen(hello) == 12 && hello[7] == 'G' && strcmp(hello, "hello, GS/OS") == 0);
    p = &gs_global;
    *p = 0x1234;
    R(ID_GLOBAL_PTR_OK, gs_global == 0x1234);
    err = tool_call(0x1D02, 0, 0, out, 2);              /* TotalMem */
    total = err ? 0 : ((unsigned long)out[1] << 16 | out[0]);
    R(ID_TOTAL_MEM, total);
    R(ID_TOTAL_MEM_OK, total >= 0x100000UL);
    vers[0] = 1;                                        /* pCount */
    vers[1] = 0;
    R(ID_GSOS_VERSION_ERR, gsos_call(GS_GETVERSION, vers));
    R(ID_GSOS_VERSION, vers[1]);
    file_tests();

    gs_stage = ID_COUNT;
    gs_magic = 0x6500;
    for (;;)
        ;
}
