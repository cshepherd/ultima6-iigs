/* GS/OS probe cases, in run order (format as tests/abi/abi_cases.h). */
CASE(ENTRY_USER_ID,      INFO)     /* A from the Loader */
CASE(MMSTARTUP_ID_SAME,  1)        /* MMStartUp gives the same ID */
CASE(DP,                 INFO)     /* the Loader's direct page (bank $00) */
CASE(DATA_BANK,          INFO)
CASE(SEG0_BANK,          INFO)     /* crt0, the runtime, gs_fill.s */
CASE(MAIN_BANK,          INFO)     /* this file's code */
CASE(BANKS_DISTINCT,     1)        /* three different banks */
CASE(BANKS_NOT_SPECIAL,  1)        /* none in $00/$01/$E0/$E1 */
CASE(SEG0_CALL,          0x5A07)   /* gs_seg0_fn(7): across banks */
CASE(FPTR_CALLS,         0x5A0A)   /* through a table of function pointers */
CASE(STRING_OK,          1)        /* a string literal, read through a pointer */
CASE(GLOBAL_PTR_OK,      1)        /* a global written through its address */
CASE(TOTAL_MEM,          INFO)     /* TotalMem, by the dispatcher */
CASE(TOTAL_MEM_OK,       1)        /* at least 1 MB */
CASE(GSOS_VERSION_ERR,   0)        /* GetVersionGS */
CASE(GSOS_VERSION,       INFO)
/* the pf_* file calls over GS/OS (gsfile.c), on the ULTIMA6 volume (drive 2) */
CASE(PATH_ERR,           0)        /* pf_data_path("savegame\\objlist") */
CASE(PATH_OK,            1)
CASE(SAVE_OPEN_ERR,      0)        /* DATA/SAVEGAME/OBJLIST, a subfolder */
CASE(DATA_OPEN_ERR,      0)        /* DATA/MAP, read */
CASE(DATA_SIZE,          32256)
CASE(DATA_GETC,          INFO)
CASE(WRITE_OPEN_ERR,     0)        /* GSTEST.BIN: create, truncate */
CASE(WRITE_COUNT,        40000)    /* more than one 32 KB transfer */
CASE(REOPEN_SIZE,        40000)
CASE(READBACK_OK,        1)
CASE(SEEK_GETC_OK,       1)
CASE(DESTROY_ERR,        0)
CASE(GONE_ERR,           0x46)     /* file not found */
CASE(DATA_ROOT,          0x55)     /* 'U': /ULTIMA6 (no DATA beside the probe) */
