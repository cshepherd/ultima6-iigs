/* disk.c - which disk a file is on: nothing to do.
 *
 * IIGS: this stands where the MS-DOS source has seg_32C3.c (drive and
 * floppy management) and the ST its own disk prompts. Everything is in
 * one folder on one volume here, so DISK_confirm, which asked for a floppy,
 * returns at once. D_2E9E, the state of a save that ran out of disk space,
 * and DISK_full, which asks what to do then, are the game's own and stay. */
#include "u6.h"

int D_2E9E = ' ';

void (*D_3004)() = 0;

/*DISK_0097*/DISK_confirm(int di) {
}

/*DISK_0211*/DISK_full() {
	int si;

	D_0340 = 0;
	CON_printf("Disk full.  Do you want to Save the game and continue, ");
	CON_printf("or Restore your last saved game? ");
	do {
		si = CON_getch();
	} while(si != 'S' && si != 'R');
	D_2E9E = si;
	if(si == 'S')
		CON_printf("S\n\nSaving...\n");
	else
		CON_printf("R\n\nRestoring...\n");
}
