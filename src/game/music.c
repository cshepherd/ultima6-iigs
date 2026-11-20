/* music.c - sound and music: the music plays, and the FM Towns edition's
 * sound effects, when its volume is there.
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
 * (seg_27a1.c C_27A1_335A).
 *
 * The sound effects are the FM Towns edition's (its M.EXP; the addresses
 * below are in its image, docs/fmtowns-audit.md "The sound effects"):
 * the same numbers at the same places as the MS-DOS game's MUS_0065, and
 * the FM Towns' own, 997 and up, at the places it added them (a spell's
 * words, the sounds of things near the party). What each plays is its
 * routine $50D5C's; the sounds themselves are played by
 * src/platform/iigs/bgsfx.c. Without them (no volume, as in every test
 * against the ST) all of this does nothing, and nothing here draws on
 * the game's random numbers. */
#include "u6.h"
#include "bgmusic.h"
#include "bgsfx.h"
#include "bgspeech.h"
#include "soundprefs.h"

/*28BA*/unsigned char MUS_SongIndex = 0;
/*28BB*/unsigned char MUS_Song = 0;
/*28BC*/unsigned char MUS_Clock = 0;/*clocks ring counter*/
/*28BD*/unsigned char MUS_Bell = 0;/*bells ring counter*/
/*28C0*/int MUS_MIndex = 0;

/*IIGS: the spell being cast (the FM Towns' [$17720], set where the spell
is chosen, C_1944_43D5, and nowhere else: a wand's missile says the last
spell cast's words, as there)*/
int MUS_Spell = 0;
/*IIGS: the sounds of things near the party are listened for (MUS_051E)*/
int MUS_Ambient = 0;

static unsigned fx_seed = 0x2F1A;

/*IIGS: the FM Towns' random numbers for its sounds ($51998, lo to hi),
drawn from a generator of their own: the game's are not touched*/
static unsigned fx_rand(unsigned lo, unsigned hi) {
	fx_seed = fx_seed * 25173U + 13849U;
	return lo + (fx_seed >> 4) % (hi - lo + 1);
}

/*IIGS: the FM Towns' $1FFBC, a step of its palette's animation, which
it uses to wait a moment*/
static fx_steps(int n) {
	while(n-- > 0)
		PaletteAnimation();
}

static fx(unsigned sound, int volume) {
	if(volume > 0)
		sfx_play(sound, volume, 0, 1);
}

/*IIGS: what the FM Towns plays for the things near the party: never over
an effect that is playing (they share its stream here; there, each had a
channel of the six)*/
static fx_near(unsigned sound, int volume, unsigned rate) {
	if(volume > 0)
		sfx_play(sound, volume, rate, 0);
}

static fx_loop(unsigned sound, int volume, unsigned rate) {
	if(volume > 0)
		sfx_loop(sound, volume, rate);
	else
		sfx_loop_stop();
}

static unsigned fire_sound = 6;

/*play a sound effect*/
/*IIGS: the FM Towns' $50D5C, with what it plays for each number*/
MUS_0065(int bp08, int bp06) {
	if(!SoundFlag || (sound_off & SOUND_SFX) || sfx_state != SFX_READY)
		return;
	switch(bp08) {
		case 1: fx(SFX1(0), 100); sfx_wait(); break;
		case 4:
			if(fx_rand(0, 5) == 3)
				fx(SFX1(5), 127);
			else
				fx(SFX1(4), 90);
		break;
		case 5: fx(SFX1(9), 110); break;
		case 6:
		case 11: fx(SFX2(37), 110); break;
		case 7: fx(SFX2(3), 127); break;
		case 8:
			if(!speech_talking)
				fx(SFX2(38), 127);
		break;
		case 9:
		case 10: fx(SFX1(5), 127); break;
		case 12: fx(SFX2(39), 96); break;
		case 13: fx(SFX2(5), 100); break;
		case 15: fx(SFX2(0), 127); break;
		case 16:
			if(sfx_last == SFX2(4))
				sfx_wait();
			fx(SFX2(4), 127);
		break;
		case 17: fx(SFX1(2), 127); break;
		case 21:/*raised from the dead*/
			if(sfx_last == SFX2(6))
				sfx_wait();
			fx_steps(3);
			fx(SFX2(7), 80);
		break;
		case 22:
			fx(SFX1(3), 80);
			sfx_wait();
			fx(SFX1(3), 80);
		break;
		case 997: fx(SFX2(40), 110); break;
		case 998: fx(SFX1(10), 110); break;
		case 999:/*a spell: its words, and the sound of its casting*/
			/*(the FM Towns says the words three times over, a moment
			apart, at 31, 127 and 31: an echo, which one stream cannot)*/
			if(bp06 >= 0 && bp06 < 0x80) {
				sfx_words(SpellCode[bp06], 127);
				sfx_wait();
			}
			fx(SFX2(6), 100);
			fx_steps(3);
		break;
		/*the things near the party (MUS_0525)*/
		case 1000: fx_near(SFX1(1), bp06, 0); break;/*a clock: tick*/
		case 1001: fx_near(SFX1(1), bp06, sfx_rate(SFX1(1)) - 2000); break;/*and tock*/
		case 1002:/*a clock striking*/
			if(!speech_talking)
				fx_near(SFX2(1), bp06, 0);
		break;
		case 1003:/*a bell*/
			if(!speech_talking)
				fx_near(SFX2(2), bp06, 0);
		break;
		case 1004: fx_near(SFX1(fire_sound), bp06, 0); break;/*fire*/
		case 1005:/*a fountain*/
			if(!speech_talking)
				fx_loop(SFX2(34), bp06 / 2, 0);
		break;
		case 1006:/*a protection field*/
			if(!speech_talking)
				fx_loop(SFX2(35), bp06, 0);
		break;
		case 1007:/*a water wheel*/
			if(!speech_talking)
				fx_loop(SFX2(36), bp06, 14000);
		break;
		case 1008:/*a drip from a stalagmite*/
			fx_near(SFX1(11), bp06, sfx_rate(SFX1(11)) + fx_rand(0, 10000) - 6800);
		break;
	}
}

/*the things near the party that sound: the six nearest kinds, nearest
first (the FM Towns' $1E304, $1E308, $1E320)*/
static int near_n;
static int near_type[6], near_dist[6];
static unsigned char clock_rest, drip_rest;

/*queue a sound for an object seen at a distance*/
/*IIGS: the FM Towns' $51608*/
MUS_043B(int typeObject, int distance) {
	int i;

	if(
		typeObject != OBJ_09F && typeObject != OBJ_0EA && typeObject != OBJ_0EC &&
		typeObject != OBJ_0A5 && typeObject != OBJ_0C9 && typeObject != OBJ_11F &&
		typeObject != OBJ_13D && typeObject != OBJ_13F
	)
		return;
	if(typeObject == OBJ_13D)/*a fire field sounds as a fire*/
		typeObject = OBJ_0C9;
	for(i = 0; i < near_n; i ++) {
		if(near_type[i] == typeObject) {
			if(distance < near_dist[i])
				near_dist[i] = distance;
			return;
		}
	}
	for(i = 0; i < near_n && distance >= near_dist[i]; i ++);
	if(i >= 6)
		return;
	if(near_n < 6)
		near_n ++;
	if(i < near_n - 1) {
		/*(the farther ones a place on; the last one off, if there were six)*/
		int j;
		for(j = near_n - 1; j > i; j --) {
			near_type[j] = near_type[j - 1];
			near_dist[j] = near_dist[j - 1];
		}
	}
	near_type[i] = typeObject;
	near_dist[i] = distance;
}

/*IIGS: for the redraw of the map (seg_1184.c), which only calls when
MUS_Ambient is set: an object's kind, and its distance from the party if
it is one that sounds*/
MUS_043B_obj(int objNum) {
	int t;

	t = GetType(objNum);
	if(
		t == OBJ_09F || t == OBJ_0EA || t == OBJ_0EC || t == OBJ_0A5 ||
		t == OBJ_0C9 || t == OBJ_11F || t == OBJ_13D || t == OBJ_13F
	)
		MUS_043B(t, COMBAT_getCathesus(objNum, MapX, MapY));
}

/*IIGS: the list emptied before the map is drawn again*/
MUS_051E() {
	near_n = 0;
	MUS_Ambient = SoundFlag && !(sound_off & SOUND_SFX) && sfx_state == SFX_READY;
}

/*IIGS: Open-Apple with N, S or V (seg_0A33.c): the music, the sound
effects or the voices off, or on again, each on its own, and kept for the
next time (soundprefs.h). Control-Z, over all three, is as it was. A song
is not chosen here (that draws on the game's random numbers): the one the
game has asked for, MUS_MIndex, plays again, or is silenced
(bgmusic.c music_tunes_quiet).*/
MUS_Switch(int which) {
	sound_off ^= which;
	switch(which) {
		case SOUND_MUSIC:
			music_tunes_quiet = (sound_off & SOUND_MUSIC) != 0;
			if(SoundFlag && MUS_MIndex)
				music_play(MUS_MIndex);
			CON_printf((sound_off & SOUND_MUSIC)?"Music off\n":"Music on\n");
		break;
		case SOUND_SFX:
			if(sound_off & SOUND_SFX) {
				sfx_quiet();
				MUS_Ambient = 0;
			}
			CON_printf((sound_off & SOUND_SFX)?"Effects off\n":"Effects on\n");
		break;
		case SOUND_VOICES:
			if(sound_off & SOUND_VOICES)
				speech_quiet();
			CON_printf((sound_off & SOUND_VOICES)?"Voices off\n":"Voices on\n");
		break;
	}
	sound_prefs_save();
}

/*the sound sequencer, called from the animation loop*/
/*IIGS: the FM Towns' $50464, as it is called after the map is drawn
(with 1: the clock's tick and the bell are heard)*/
MUS_0525() {
	int i, volume, loop_code, loop_volume, field;

	if(sfx_state != SFX_READY)
		return;
	if(!SoundFlag || (sound_off & SOUND_SFX)) {
		sfx_quiet();
		return;
	}
	sfx_poll();
	if(clock_rest)
		clock_rest --;
	if(drip_rest)
		drip_rest --;
	/*(the FM Towns: the field outsounds a fountain or a water wheel, and
	those two play together; one loop at a time here: the field, else the
	nearer of the other two)*/
	loop_code = 0;
	loop_volume = 0;
	field = 0;
	for(i = 0; !SpellFx[14] && i < near_n; i ++) {
		volume = 127 - (near_dist[i] << 5);
		switch(near_type[i]) {
			case OBJ_09F:/*clock*/
				if(MUS_Clock && (D_0338 & 3) == 0) {
					if(clock_rest)
						break;
					MUS_0065(1002, volume / 2);
					clock_rest = 10;
					MUS_Clock --;
				} else if((D_0338 & 0xf) == 0) {
					MUS_0065(1000, volume);
				} else if((D_0338 & 0xf) == 8) {
					MUS_0065(1001, volume);
				}
			break;
			case OBJ_0EC:/*bell*/
				/*(the FM Towns stops the bell's swinging when it has
				rung its strokes; the ST, whose MUS_0525 is empty, never
				does, and the picture here is the ST's)*/
				if(MUS_Bell && (D_0338 & 0xf) == 0) {
					MUS_0065(1003, volume / 2);
					MUS_Bell --;
				}
			break;
			case OBJ_0A5:/*stalagmite*/
				if(fx_rand(0, 10) == 5 && !drip_rest) {
					MUS_0065(1008, fx_rand(0, 64) + 32);
					drip_rest = 100;
				}
			break;
			case OBJ_0C9:/*fire*/
				if(!sfx_busy()) {
					unsigned k;
					do {
						k = fx_rand(0, 2) + 6;
					} while(k == fire_sound);
					fire_sound = k;
					MUS_0065(1004, volume);
				}
			break;
			case OBJ_13F:/*protection field*/
				field = 1;
				loop_code = 1006;
				loop_volume = 100 - (near_dist[i] << 4);
			break;
			case OBJ_0EA:/*fountain*/
			case OBJ_11F:/*water wheel*/
				if(!field && !loop_code) {
					loop_code = near_type[i] == OBJ_0EA ? 1005 : 1007;
					loop_volume = 100 - (near_dist[i] << 4);
				}
			break;
		}
	}
	if(loop_code)
		MUS_0065(loop_code, loop_volume);
	else
		sfx_loop_stop();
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
/*IIGS: none: where the MS-DOS game has them, the FM Towns has its own
(a spell's casting, a bell, the death's requiem), or nothing*/
OSI_playNoise(int bp0a, int bp08, int bp06) {
}

OSI_playWavedNote(int bp0e, int bp0c, int bp0a, int bp08, int bp06) {
}
