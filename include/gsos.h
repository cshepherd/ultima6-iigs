/* gsos.h - the start-up state asm/crt0gs.s records, and the calls
 * asm/gs_glue.s makes. */
#ifndef GSOS_H
#define GSOS_H

#define GS_SIG 0x55364753UL             /* gs_sig (gsos.c): tests find the data bank by it */
extern unsigned long gs_sig;

/* Name the program GS/OS is to start when this one quits: one that lies
 * beside the DATA folder (src/platform/gsos/gsfile.c). 0 if it could. */
unsigned short gs_quit_into(const char *name);
unsigned short gs_beside(const char *name);     /* 1 if there is such a file there */
void gs_colours(unsigned short text_bg, unsigned short border); /* $E0C022, $E0C034 (asm/gs_glue.s) */
void gs_screen_black(void);     /* the text screen and the border black: a hand-over shows nothing */
void gs_screen_settle(void);    /* leaving for good: the Control Panel's colours back */
extern unsigned short gs_user_id;       /* the Loader's user ID for us */
extern unsigned short gs_dp;            /* our direct page (bank $00) */
extern unsigned short gs_exit_code;     /* main()'s result */

/* GS/OS class 1 call num with its parameter block; the GS/OS error. */
unsigned short gsos_call(unsigned short num, void *parms);

#define GS_GETVERSION 0x202A
#define GS_QUIT       0x2029

#endif
