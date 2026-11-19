/*
 * Ultima VI - The False Prophet
 * Copyright (c) 1990 Origin Systems, Inc. and Richard Gariott
 * reverse-coded by Ergonomy Joe in 2013
 */
/*
 * IIGS: the game's start-up module. Of the MS-DOS source's seg_0903.c this
 * keeps the tables and the functions that are the game's own; what set up
 * MS-DOS (video card, mouse driver, config file, memory arena, drives) is
 * gone, and main() is GameMain(), written from the ST's main (GAME.PRG
 * text+0x317c6), which the IIGS start-up calls with the screen already up
 * (src/engine/main.c). Memory comes from far_alloc (src/engine/farmem.c)
 * instead of one arena, and files that the ST or MS-DOS read "into the
 * arena" get a block of their own.
 */
#include "u6.h"
#include "farmem.h"
#include "dbglog.h"

/*====---- ----====*/
/*0194*/int IsZFile = 0;
char *D_0198[] = {
	/*01EC*/"paper.bmp",/*main screen*/
	/*01F6*/"newmagic.bmp",/*small scroll*/
	/*0203*/"u6face0.bmp",
	/*020F*/"stats.bmp",
	/*0219*/"worldmap.bmp"
};
/*01A2*/char DirIncrX[] = { 0, 1, 1, 1, 0,-1,-1,-1};
/*01AA*/char DirIncrY[] = {-1,-1, 0, 1, 1, 1, 0,-1};
/*01B2*/char *DirNames[] = {
	/*0226*/"North",
	/*022C*/"Northeast",
	/*0236*/"East",
	/*023B*/"Southeast",
	/*0245*/"South",
	/*024B*/"Southwest",
	/*0255*/"West",
	/*025A*/"Northwest"
};
int D_01C6 = 1;
int D_01CA = 0;/*music adapter?*/
int D_01CE = 0;/*gr flag*/
/*01D0*/unsigned char MouseOn = 1;
char D_01D1 = 0;
unsigned char D_01D2 = 0;
/*====---- ----====*/

/*IIGS: the graphics driver's record, which the MS-DOS game gets from the
driver (GR_00). D_ECC4 points at it.*/
static struct tGr D_GrInfo;
struct tGr far *D_ECC4 = &D_GrInfo;

/*C_0903_0001*/static __MemAlloc(void far **pptr, unsigned long size) {
	*pptr = far_alloc(size);
	if(*pptr == 0) {
		/*not enough memory*/
		dbg_log("out of memory: %lu bytes", size);
		OSI_delay_clean();
		GR_03();
		GameExit(1);/*IIGS: was exit(1); the C library's exit is FGX's*/
	}
}

/*IIGS: as the ST has it (GAME.PRG LoadFile, text+0x35cfe): without a
buffer, the file gets memory of its own, which is never given back. The
length of a compressed file is its first 4 bytes, low byte first.*/
/*C_0903_00DE*/void far *LoadFile(char *fname, void far *pBuffer) {
	int fh;
	void far *pRetBuff;
	unsigned long fsize;

	fh = OSI_open(fname);
	if(fh < 0)
		return 0;
	pRetBuff = pBuffer;
	if(IsZFile) {
		if(pBuffer == 0) {
			fsize = 0;
			OSI_read(fh, 0, 4, &fsize);
			pRetBuff = far_alloc(fsize);
		}
		if(pRetBuff)
			decompress(fh, 0L, pRetBuff, 0);
	} else {
		fsize = OSI_fileSize(fh);
		if(pBuffer == 0)
			pRetBuff = far_alloc(fsize);
		if(pRetBuff)
			OSI_read(fh, 0, fsize, pRetBuff);
	}
	OSI_close(fh);
	return pRetBuff;
}

/*some OSI_callback handler?*/
/*IIGS: called by the OSI_ file functions when one fails (src/game/osi.c),
as MS-DOS calls it through D_032E. A failed write is taken for a full disk,
as there.*/
void C_0903_0430() {
	int si;
	struct tClipInfo *di;

	dbg_log("disk error: function %d, error $%x, file %s", D_0334, D_0332, D_0336);
	if(D_0332 == -1 && D_0334 == 5/*OSI_read*/)
		if(D_01C6)
			return;
	if(D_0332 == 2 && D_0334 == 4/*OSI_delete*/)
		return;
	si = 0;
	if(D_01D1) {
		di = D_04DF;
		CON_setClip(&(D_B6B5[3]));
		if(D_0332 == -1 && D_0334 == 6/*OSI_write*/) {
			DISK_full();
		} else {
			CON_printf(/*0264*/"DISK ERROR!!!! Function: %d, error: %d, file: ", D_0334, D_0332);
			CON_printf(D_0336);
			CON_printf("\n");
			si = CON_getch();
		}
		CON_setClip(di);
	}
	if(si != 3 && si != 27)
		D_0332 = 0;
}

/*IIGS: the tile pictures are tiles_load's (src/engine/tiles.c, in place
of the driver's GR_2A; main() has called it). ANIMDATA's words are
big-endian in the ST's file.*/
static C_0903_04DB() {
	int si, di;

	DISK_confirm(DISK_4);
	si = OSI_open(/*0295*/"animdata");
	OSI_read(si, 0, 2, &NumAnimData);
	OSI_read(si, -1, MAX_ANIM * sizeof(int), D_67E4);
	OSI_read(si, -1, MAX_ANIM * sizeof(int), D_9DF5);
	OSI_read(si, -1, MAX_ANIM, D_9495);/*anim tile mask*/
	OSI_read(si, -1, MAX_ANIM, D_B3F7);/*anim tile shift*/
	OSI_close(si);
	be16_fix(&NumAnimData, 1);
	be16_fix(D_67E4, MAX_ANIM);
	be16_fix(D_9DF5, MAX_ANIM);

	DISK_confirm(DISK_4);
	di = OSI_open(/*029E*/"tileflag");
	OSI_read(di, 0, 0x800, TerrainType);
	OSI_read(di, -1, 0x800, TileFlag);
	OSI_read(di, -1, 0x400, TypeWeight);
	OSI_read(di, -1, 0x800, D_B3EF);
	OSI_close(di);
}

/*display "paper.bmp"*/
/*IIGS: the page is on the volume as screen memory, PAPER.GS, made from
PAPER.BMP when the volume is built (tools/u6/pixmap.py), and is read
straight into the screen. The ST and MS-DOS games expand the file's 64,000
pixels and draw them (GR_18) at every start, which took 12 seconds here.*/
C_0903_070B() {
	int si;

	DISK_confirm(DISK_4);
	si = OSI_open("paper.gs");
	if(si < 0)
		return;
	OSI_read(si, 0, GR_PAGE_BYTES, gr_screen);
	OSI_close(si);
}

/*palette related*/
/*IIGS: nothing to do (the MS-DOS source reloads the VGA palette here)*/
C_0903_0776() {
}

/*fire/water*/
/*IIGS: the ST's version (GAME.PRG text+0x3170c) is the MS-DOS source's
non-VGA branch: the driver steps its animated overlays (GR_27).*/
/*C_0903_0820*/PaletteAnimation() {
	if(SpellFx[14] != 0)
		return;
	GR_27((unsigned char)(D_01D2 ++));
}

/*go to ending?*/
/*IIGS: as the ST (GAME.PRG RunEnding, text+0x31726): how long the quest
took, counted from the day it began (7-4-161; a month borrowed is 13,
and the days are not borrowed for at all, as there), and out, to the
program that is the ending (src/engine/main.c, src/ending). The MS-DOS
source runs "end.exe" with other arguments.*/
extern void port_run_ending(int days, int months, int years);
C_0903_0A1E() {
	int years, months, days;

	years = Date_Y - 0xa1;
	months = Date_M - 7;
	days = Date_D - 4;
	if(months < 0) {
		months = Date_M + 6;
		years = Date_Y - 0xa2;
	}
	if(days < 0)
		days = 0;/*IIGS: the ST passes the negative number on, and END.PRG reads its table of words before its start*/
	port_run_ending(days, months, years);
}

/*IIGS: where the ST's main checks its arguments and brings up the ST, the
platform has done its part already. test_seed: if not 0, the random
numbers start from it instead of the clock, so a run can be compared with
the ST started the same way (tools/oracle).*/
/*C_0903_0C5E*/GameMain(unsigned test_seed, unsigned stage) {
	int si;

	OSI_randomize(test_seed ? test_seed : OSI_clock());

	D_ECC4->_06 = LoadFile(/*02EB*/"U6.CH", 0L);
	D_01D1 = 1;
	CON_createClip(&(D_B6B5[0]), 0, 0, 39, 24);

	/*IIGS: (through unsigned: fcc widens a sizeof over 32767 as a negative int)*/
	__MemAlloc(&ScratchBuf, (unsigned long)(unsigned)sizeof(struct t_9E39));
	PTH_init();
	C_0903_070B();
	CON_createClip(&(D_B6B5[1]), 22,  1, 38, 12);
	CON_createClip(&(D_B6B5[3]), 22, 14, 38, 23);
	CON_setClip(&(D_B6B5[3]));
	D_04DF->_attr |= 1;
	D_04DF->_attr |= 0x20;
	D_04DF->_attr |= 4;

	__MemAlloc(&TerrainType, 0x800);
	__MemAlloc(&TileFlag, 0x800);
	__MemAlloc(&BaseTile, 0x800);
	__MemAlloc(&TypeWeight, 0x400);
	__MemAlloc(&D_B3EF, 0x800);

	__MemAlloc(&Schedule, 600L * sizeof(struct tSchedule));
	__MemAlloc(&NPCMode, 0x100);
	__MemAlloc(&NPCComMode, 0x100);
	__MemAlloc(&SchedIndex, 0x100);
	__MemAlloc(&Leader, 0x100);
	__MemAlloc(&NPCFlag, 0x100);
	__MemAlloc(&OrigShapeType, 0x100 * sizeof(int));
	__MemAlloc(&Level, 0x100);
	__MemAlloc(&D_8C42, 0x100);
	__MemAlloc(&D_B7A4, 0x600);

	__MemAlloc(&TalkBuf, 0x2800);

	/*IIGS: the object tables, near data in the MS-DOS game (bss.c)*/
	__MemAlloc(&ObjStatus, 0xc00);
	__MemAlloc(&ObjPos, 0xc00L * sizeof(struct coord));
	__MemAlloc(&ObjShapeType, 0xc00 * sizeof(int));
	__MemAlloc(&Amount, 0xc00 * sizeof(int));
	__MemAlloc(&Link, 0xc00 * sizeof(int));

	C_1184_3B1D();

	C_0903_04DB();

	/*draw icons*/
	for(si = 0; si < 9; si ++)
		GR_2D(TIL_190 + si, TIL2SCR(si) + 8, 176);
	GR_2D(TIL_19E, 152, 176);
	/* */
	D_2FFC = 1;
	C_101C_052D();
	C_0C9C_042A();/*load game?*/
	for(si = 0; si < NumAnimData; si ++)
		GR_4B(D_67E4[si], D_9DF5[si]);
	if(stage == 1)
		return;/*IIGS: a test stops here, with the saved game loaded*/

	if(D_2CCB == 0) {
		CON_printf(/*02F1*/"You must first create or transfer a character. ");
		D_049C = 0;
		CON_getch();
		return;/*IIGS: (there is no character creation to go to yet)*/
	}

	C_1E0F_512A();

	C_0A33_1355(0);
	if(stage == 2)
		return;/*IIGS: a test stops here, before the first command*/

	ShowMouse
	if(InCombat)
		COMBAT_begin();
	else
		MUS_09A8();/*play a random song?*/

	/*-- game loop --*/
	C_0A33_1CB4();
	/*-- --*/

	MUS_091A(0);
	C_1184_26E2();
	OSI_delay_clean();
}
