/* bram_main.c - the IIGS's battery RAM set for the speech's test: slot 5
 * "Your Card" in place of the built-in SmartPort, so that a second disk
 * card there (tools/mame/mamerun.py image3, the speech's volume) is seen.
 *
 * Done by the Misc Tool Set's WriteBParam, as the Control Panel does it,
 * so that the battery RAM's checksum is the ROM's own. MAME keeps the
 * battery RAM in nvram/apple2gs/rtc when it ends; the harness keeps that
 * file and gives it to the runs that need it.
 *
 * bram_state: $5501 written ($6511 if the value read back is not 1),
 * bram_before: what the slot's setting was. */
#include "gsos.h"
#include "iigs_tool.h"

#define SLOT5 0x25                      /* parameter: slot 5, 0 built-in, 1 your card */

unsigned short bram_state, bram_before, bram_after;

int main(void)
{
    unsigned short in[2], out[1];

    in[0] = SLOT5;
    out[0] = 0xFFFF;
    tool_call(0x0C03, in, 1, out, 1);   /* ReadBParam(parameter) */
    bram_before = out[0];
    in[0] = 1;                          /* WriteBParam(data, parameter) */
    in[1] = SLOT5;
    tool_call(0x0B03, in, 2, 0, 0);
    in[0] = SLOT5;
    tool_call(0x0C03, in, 1, out, 1);
    bram_after = out[0];
    bram_state = bram_after == 1 ? 0x5501 : 0x6511;
    for (;;)
        ;
}
