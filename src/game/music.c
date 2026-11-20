/* music.c - sound and music: the music plays, the effects are silent.
 *
 * IIGS: this stands where the MS-DOS source has seg_2F1A.c, which drives
 * the PC speaker and music drivers. On the ST the game's sound-effect
 * entry points (MUS_0065, MUS_043B, MUS_051E, MUS_0525) are already empty
 * stubs, and its music goes to a YM2149 driver of its own; here it goes
 * to the sound chip by way of NinjaTracker's player
 * (src/platform/iigs/bgmusic.c), if the volume has the tunes.
 *
 * The choosing of songs (MUS_09A8, MUS_091A) is exactly as the ST has it
 * (GAME.PRG text+0xd316, +0xd352): it draws a random number, and leaving
 * that out shifts every random choice the game makes afterwards. (Found
 * by tools/oracle/play_test.py: a command that changes the music sent the
 * two machines' fights different ways.) MUS_MIndex is the song the game
 * has asked for, whether or not there is music to play it.
 *
 * The songs' numbers are the MS-DOS game's list of files:
 *	1 ultima.m   2 bootup.m    3 intro.m   4 create.m    5 forest.m
 *	6 hornpipe.m 7 engage.m    8 stones.m  9 dungeon.m  10 brit.m
 *	11 gargoyle.m 12 end.m
 * and 13, which only the ST has: a musical instrument is being used
 * (seg_27a1.c C_27A1_335A). */
#include "u6.h"
#include "bgmusic.h"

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
		music_play(0);/*IIGS: (the driver's "stop")*/
		MUS_MIndex = 0;
	}
	if(si == 0)
		return;
	music_play(si);/*IIGS: (the driver's "start song")*/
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
