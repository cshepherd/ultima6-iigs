/* mvn.c - the block move instruction of asm/cine_blit.s (cine_move): MVN
 * has its two banks in the instruction itself, so it lives here, in memory
 * the program may write, and is gone to and come back from by RTL. A spare
 * byte (the RTL that goes there adds one to its address), MVN dst, src
 * (the banks are put in before each run of moves), RTL. */
unsigned char cine_mvn[6] = { 0x00, 0x54, 0x00, 0x00, 0x6B, 0x00 };
