/* music.c - sound and music: silent, but not absent.
 *
 * IIGS: this stands where the MS-DOS source has seg_2F1A.c, which drives
 * the PC speaker and music drivers. On the ST the game's sound-effect
 * entry points (MUS_0065, MUS_043B, MUS_051E, MUS_0525) are already empty
 * stubs, and its music goes to a YM2149 driver of its own. The port's
 * first release is silent (plan, "Deferred"), so nothing here makes a
 * sound.
 *
 * What stays is the choosing of songs (MUS_09A8, MUS_091A), exactly as the
 * ST has it (GAME.PRG text+0xd316, +0xd352): it draws a random number, and
 * leaving that out shifts every random choice the game makes afterwards.
 * (Found by tools/oracle/play_test.py: a command that changes the music
 * sent the two machines' fights different ways.) MUS_MIndex is the song
 * that would be playing. */
#include "u6.h"

/*28BA*/unsigned char MUS_SongIndex = 0;
/*28BB*/unsigned char MUS_Song = 0;
/*28BC*/unsigned char MUS_Clock = 0;/*clocks ring counter*/
/*28BD*/unsigned char MUS_Bell = 0;/*bells ring counter*/
/*28C0*/int MUS_MIndex = 0;

/*play a sound effect*/
MUS_0065(int bp08, int bp06) {
}

/*queue a sound for an object seen at a distance*/
MUS_043B(int typeObject, int distance) {
}

MUS_051E() {
}

/*the sound sequencer, called from the animation loop*/
MUS_0525() {
}

/*play a song?*/
MUS_091A(int si/*bp06*/) {
	if(si == MUS_MIndex)
		return;
	if(MUS_MIndex != 0) {
		/*IIGS: (the driver's "stop")*/
		MUS_MIndex = 0;
	}
	if(si == 0)
		return;
	/*IIGS: (the driver's "start song")*/
	MUS_MIndex = si;
}

/*play an "adequat" song*/
MUS_09A8() {
	int si, di;

	if(!SoundFlag)
		return;
	if(MapZ == 5) {
		si = 11;/*"gargoyle.m"*/
	} else if(MapZ == 0) {
		switch(OSI_rand(0, 3)) {
			case 0: si = 8; /*"stones.m"*/break;
			case 1: si = 1; /*"ultima.m"*/break;
			case 2: si = 5; /*"forest.m"*/break;
			case 3: si = 10;/*"brit.m"*/break;
		}
	} else {
		si = 9;/*"dungeon.m"*/
	}
	di = GetType(Party[Active]);
	if(di == OBJ_19C || di == OBJ_19E)
		si = 6;/*"hornpipe.m"*/
	if(InCombat)
		si = 7;/*"engage.m"*/
	MUS_091A(si);
}

/*init*/
MUS_0A3A(int bp08, int bp06) {
}

/*the PC speaker's effects (OSILIB sound assembly in the MS-DOS source)*/
OSI_playNoise(int bp0a, int bp08, int bp06) {
}

OSI_playWavedNote(int bp0e, int bp0c, int bp0a, int bp08, int bp06) {
}
