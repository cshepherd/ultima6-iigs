/* gsos.c - the program's GS/OS statics and its Toolbox entry.
 * asm/crt0gs.s fills the start-up state; asm/gs_glue.s uses the gs_t_*
 * words. */
#include "gsos.h"
#include "iigs_tool.h"

/* Tests find our data segment (the Loader picks its bank) by this value
 * at its offset (tools/mame/mamerun.py find=). */
unsigned long gs_sig = GS_SIG;
unsigned short gs_user_id, gs_dp, gs_exit_code;
/* QuitGS's block: pCount, then the program to start next (a GS/OS string)
 * and flags. pCount 0, "back to whoever started us", unless gs_quit_into
 * (gsfile.c) has named one. */
unsigned short gs_quit_parms[4];
unsigned short gs_t_num, gs_t_nin, gs_t_nout, gs_t_err;
unsigned long gs_t_in, gs_t_out;
unsigned short gs_qd_dp;                /* QuickDraw II's, once started (tool.c) */
unsigned short gs_shield_rect[4], gs_qd_save[14];

void gs_shield(short top, short left, short bottom, short right);
void gs_unshield(void);

unsigned short gs_tool_call(unsigned short num, const unsigned short *in,
                            unsigned short nin, unsigned short *out,
                            unsigned short nout);

/* tool_call as include/iigs_tool.h declares it, straight to the
 * dispatcher. */
unsigned short tool_call(unsigned short num, const unsigned short *in,
                         unsigned short nin, unsigned short *out,
                         unsigned short nout)
{
    return gs_tool_call(num, in, nin, out, nout);
}

/* The Loader's user ID names our code; derived IDs (MM_AUX) name what we
 * allocate, so DisposeAll on one of them never frees the program. */
unsigned short mm_master_id(void)
{
    return gs_user_id;
}

void qd_shield(short top, short left, short bottom, short right)
{
    gs_shield(top, left, bottom, right);
}

void qd_unshield(void)
{
    gs_unshield();
}

/* While one of our programs quits into the next (the introduction into
 * the game, the game into its ending), GS/OS shows the text screen: black
 * on black inside a black border, it is not seen. The colours stay so
 * after the last of ours has gone, so they are put back then. */
void gs_screen_black(void)
{
    gs_colours(0x00, 0);
}

/* On the way out: unless another of our programs comes next, the
 * Control Panel's text, background and border colours (battery RAM
 * parameters $1A, $1B and $1C, after the two serial ports' $00-$17 and
 * the display's type and columns: Misc Tools' ReadBParam). */
void gs_screen_settle(void)
{
    unsigned short in[1], out[1], c[3], i;

    if (gs_quit_parms[0])               /* (gs_quit_into: one comes next) */
        return;
    for (i = 0; i < 3; i++) {
        in[0] = 0x1A + i;
        if (tool_call(0x0C03, in, 1, out, 1) != 0)
            return;
        c[i] = out[0] & 15;
    }
    gs_colours((unsigned short)(c[0] << 4 | c[1]), c[2]);
}
