/* bss.c - the game's uninitialized globals.
 *
 * IIGS: the MS-DOS source has these in BSS.ASM, sized in bytes; here they
 * are C definitions with the types src/game/u6.h declares, in the same
 * order. Differences from the MS-DOS layout, all forced by fcc or the
 * machine:
 *  - a "far *" there is a plain pointer here, 4 bytes; main() points each
 *    at memory of its own, as the MS-DOS main does (__MemAlloc);
 *  - struct coord is 4 bytes, not 3 (fcc rounds structs up), so ObjPos is
 *    12 KB, not 9;
 *  - the five object tables (ObjStatus, ObjPos, ObjShapeType, Amount,
 *    Link: 3072 entries each, 33 KB) are pointers to far memory as well.
 *    With them here the game's globals would not fit fcc's one 64 KB
 *    data bank;
 *  - the screen and driver records that only the MS-DOS drivers used are
 *    not here.
 * Nothing may depend on the order or adjacency of these. */
#include "u6.h"


/*module seg_0903*/
/*3236*/char Names[16][14];/*[savegame\objlist]*/
/*3316*/unsigned char DEXTE[0x100];/*[savegame\objlist]*/
/*3416*/struct tMouse Mouse;
/*342F*/unsigned char *Leader;/*[savegame\objlist]*/
/*3433*/unsigned char INTEL[0x100];/*[savegame\objlist]*/
/*3533*/unsigned char Party[17];/*[savegame\objlist]*/
/*3544*/unsigned char *NPCMode;/*[savegame\objlist]*/
/*3548*/unsigned *ObjShapeType;/*IIGS: [0xc00], far memory*/
/*4D4C*/unsigned char *NPCFlag;/*[savegame\objlist]*/
/*4D50*/unsigned char *TalkBuf;
/*4EE4*/int *Amount;/*IIGS: [0xc00], far memory*/
/*66E4*/unsigned char HitPoints[0x100];/*[savegame\objlist]*/
/*67E4*/unsigned int D_67E4[MAX_ANIM];/*part of animdata*/
/*6824*/int *BaseTile;
/*6828*/struct coord *ObjPos;/*IIGS: [0xc00], far memory*/
/*8C28*/struct tSchedule *Schedule;
/*8C30*/int *OrigShapeType;/*[savegame\objlist]*/
struct t_8C42 *D_8C42;/*[savegame\objlist]*/
/*8C46*/unsigned char *TileFlag;
/*8C4A*/unsigned char STREN[0x100];/*[savegame\objlist]*/
/*8D4A*/char MovePts[0x100];/*[savegame\objlist]*/
/*8E4C*/unsigned char *Level;/*[savegame\objlist]*/
/*8E50*/unsigned char PartySize;/*[savegame\objlist]*/
/*8E51*/unsigned char AreaTiles[AREA_H][AREA_W];/*current tile map?*/
/*9491*/unsigned char *SchedIndex;/*[savegame\objlist]*/
unsigned char D_9495[MAX_ANIM];/*part of animdata*/
/*94B5*/unsigned char AreaFlags[AREA_H][AREA_W];
/*9AF5*/unsigned char MAGIC[0x100];/*[savegame\objlist]*/
/*9BF5*/unsigned ExpPoints[0x100];/*[savegame\objlist]*/
int D_9DF5[MAX_ANIM];/*part of animdata*/
/*9E35*/unsigned char *NPCComMode;/*[savegame\objlist]*/
/*9E39*/struct t_9E39 *ScratchBuf;
/*9FAB*/unsigned char NPCStatus[0x100];/*[savegame\objlist]*/
/*A0AB*/unsigned char *ObjStatus;/*[savegame\objlist]*//*IIGS: [0xc00], far memory*/
/*ACAB*/unsigned char AreaLight[AREA_H][AREA_W];
/*B2EB*/unsigned char TalkFlags[0x100];/*[savegame\objlist]*/
/*B3EB*/unsigned char *TerrainType;
unsigned char *D_B3EF;
unsigned char D_B3F7[MAX_ANIM];/*part of animdata*/
/*B417*/unsigned char *TypeWeight;
/*B41F*/int NumAnimData;
/*B421*/int SchedPointer[0x101];
void *D_B623;
unsigned char D_B628[5];
/*B64E*/unsigned char PromptCnt;
int D_B64F;
unsigned char D_B651[41];
unsigned char D_B67A[41];
/*B62D*/unsigned char StateAnimData[33];
/*B6A3,B6A5*/int PointerX,PointerY;
unsigned char D_B6A7[4];/*incatation word x*/
unsigned char D_B6AB[4];/*incatation word y*/
struct tSelection Selection;
struct tClipInfo D_B6B5[4];
/*B6D9*/int AdvanceDir;
unsigned char D_B6DB[4];/*incantation*/
int D_B6DF;
/*B6E1*/int VarInt[10+26];
int D_B729;
int D_B72B;
/*B72D*/char *VarStr[10+26];
/*B775*/struct tSurface MouseArea;

/*module seg_101c*/
int D_B784[CHUNKS_CACHE_MAX];/*cached chunks "age"?*/
unsigned char *D_B7A4;/*currently loaded chunk map*/
int D_B7A8[CHUNKS_CACHE_MAX];/*chunks cache list*/
unsigned char D_B7C8[CHUNKS_CACHE_MAX][8][8];/*chunks cache*/
/*BBC8,BBCA*/int AreaX,AreaY;

/*module seg_1100*/
unsigned char D_BBCC[256];
unsigned char D_BCCC[256];
/*BDCC*/int AreaOffset;

/*module seg_1184*/
int D_BDCE[4];/*current search area*/
int D_BDD6;/*last monster index?*/
int D_BDD8;
/*BDDA*/int *Link;/*IIGS: [0xc00], far memory*/
int D_D5DA;/*last object index?*/
int D_D5DC[0x100];
char D_D7DC[25];
/*D7F5*/int Tile_11x11[11][11];
/*D8E7*/int MapObjPtr[AREA_H][AREA_W];
/*E567*/unsigned char Obj_11x11[11][11];
unsigned char D_E5E0[0x100];
int D_E6E0;/*remaining object indexes?*/
int D_E6E2;/*remaining monster indexes?*/
/*E6E4*/int Equipment[8];
/*E6F4*/int WeightEquip;
/*E6F6*/unsigned char InvenSize;
/*E6F7*/int WeightInven;
/*E6F9*/unsigned char Party_1Hand[16];
int D_E709;
/*E70B*/int NPC_1Hand;
/*E70D*/int ShowNPCInven;
int D_E70F[12];/*"backpack" slots*/
unsigned char D_E728[10];
unsigned char D_E732[50];
char D_E764[50];
int D_E796[2];/*interlocutor/locutor*/
unsigned char D_E79C;
unsigned long D_E79D;
int D_E7A1;
long D_E7A7;
/*E7AB*/int Talk_PC;
char D_E7AD[10][100];
/*EB96*/int Spellbook[2];
/*EB9A*/int SpellList[8];
unsigned char D_EBAA;
int D_EBAB;/*previous StatusDisplay(for seg_1944)*/
unsigned char D_EBAD[3];
unsigned char D_EBB0;
unsigned char D_EBB1;
unsigned char D_EBB3;
/*EBB2*/char SpellResult;
/*EBB4*/unsigned char SeanceFlag;
unsigned char D_EBB5;
unsigned char D_EBB6[8];
unsigned char D_EBBE[8];
/*EBC6*/unsigned char PTH_Cur;
/*EBC7*/int PTH_Top;
/*EBC9*/unsigned char PTH_Index;
/*EBCA*/int PTH_AnX;
/*EBCC*/int PTH_Found;
/*EBCE*/int PTH_AnY;
/*EBD0*/unsigned char PTH_Min;
/*EBD1*/int PTH_direct;
/*EBD3*/int PTH_object;
unsigned char D_EBD5[16];
/*EBE5*/int PartyGravityX;
/*EBE7*/int PartyGravityY;
int D_EBE9;/*PartyTarget#1*/
/*EBEB*/int EnemiesGravityX;
int D_EBED;/*PartyTarget#0*/
/*EBEF*/int EnemiesGravityY;
int D_EBF1;/*EnemyTarget#1*/
int D_EBF3;
int D_EBF5;/*PartyTarget#2*/
int D_EBF7;/*EnemyTarget#0*/
int D_EBF9;/*EnemyTarget#2*/
/*EBFB*/int EnemiesNum;
int D_EBFE[2];/*missile x,y?*/
int D_EC02[3],D_EC08[3];/*3xcrossbow bolts aim x,y*/
int D_EC0E[8];
int D_EC1E[64];
int D_EC9E;

/*module seg_2f1a*/

/*module seg_2fc1 */

/*module seg_32c3*/

/*IIGS: globals the MS-DOS source defines in its assembly files (SEG_155X.ASM
and the OSILIB driver glue) rather than in BSS.ASM*/
unsigned char D_07CC = 0;/*first party member listed in the status area*/
int D_2FFC = 0;
int D_2FFE = 0;
int D_ECBC[4];/*main map clipping?left,right,top,bottom*/
