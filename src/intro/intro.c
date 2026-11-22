/* intro.c - the introduction: the ST's U.PRG as a program of its own.
 *
 * On the ST the loader runs U.PRG first: the opening scenes, then the
 * main menu (Introduction, Create a Character, Transfer a Character,
 * Acknowledgements, Journey Onward), and from there into GAME.PRG. Here
 * it is the program Intro, which quits into the game the same way the
 * game quits into its ending. On the release volume it is the program
 * one starts, "Ultima6", and the game is "U6Game" beside it.
 *
 * The functions are U.PRG's (../ultimavi-decomp decomp/U.c), under the
 * names its symbols give them, each with where it is in that program. It
 * stands on src/cine/stage.c, where each of the ST program's graphics and
 * input calls has its counterpart.
 *
 * Not here: Transfer a Character (from an Ultima V disk); its menu line
 * does nothing. */
#include <string.h>
#include "u6types.h"
#include "stage.h"
#include "video.h"
#include "farmem.h"
#include "pfile.h"
#include "gsos.h"
#include "iigs_tool.h"
#include "dbglog.h"
#include "bgmusic.h"
#include "intro_text.h"

#define IN_READY 0x5536                 /* a test's script is over: the pictures can be fetched */
#define IN_DONE  0x6511
u16 intro_state;                        /* (for tools/oracle/intro_test.py) */
u16 intro_error;

#define MAX_STEPS 96
static u16 test[2 + 5 * MAX_STEPS];     /* DATA/INTROTEST: seed, steps, five words a step */

#define PALETTE(n) (intro_palette + 16 * (n))

void cine_snow(u8 *row, u16 cols, u16 rows);            /* asm/cine_intro.s */
void cine_flask(u8 *row, u16 bytes, u16 rows, const u8 *pattern, u32 *lfsr);

/* shape libraries (stage.h's slots) */
#define LIB_SCENE  0                    /* PicBufferPtr */
#define LIB_SECOND 1                    /* PicBufferPtr + 40000 */
#define LIB_BLOCKS 2                    /* BlocksPtr: the message panels */

/* U.PRG's surface records */
static struct surf ScreenSurface, WorkSurface, WorkSurface2, ClipSurface, TextWinSurface;
static struct surf MsgSurface, MsgSurface2;     /* a message's text box, and where it goes */
static struct surf VellumRect, CharScreenRect[9];       /* (CharScreenRect1 to 8: [1] to [8]) */
static s16 MsgPicX, MsgPicY, MsgPicShape;       /* its panel (BLOCKS.NEW) */
static struct textwin TextWin;
static char text_buf[0x400];            /* (TextWin.buf: malloc(0x400)) */
static u8 *BackgroundPtr;               /* a page's worth of memory that is never shown */

/* the character being made */
static char NewCharName[16], NewCharSex[8];
static s16 NewCharPortrait, PortraitBase;
static s16 NewCharStr, NewCharDex, NewCharInt, NewCharExp, NewCharHP, NewCharLevel;
static u8 NewCharKarma = 0x4B;

/* the gypsy's table */
static struct surf GypsySurface;        /* the scene, kept (a page's worth of memory of its own) */
static struct surf FlaskSurface;        /* the liquid in the flask */
static s16 GypsyVialCount[8];           /* what is left in each virtue's vial, 3 to 0 */
static s16 QuestionOrder[8];
static s16 FlaskCount, FlaskFilled;
static s16 FlaskColours[8];
static u8 FlaskPattern[16];
static u8 PourNow;
#define GypsyOriginY (gypsy_origin_y[0])
#define ShapeBase1 (gypsy_shape_base[0])
#define ShapeBase2 (gypsy_shape_base[1])
#define ShapeBase3 (gypsy_shape_base[2])

static u8 AbortFlag;
static u8 MenuDrawn;
static u8 IntroSeen;                    /* (U.PRG's flag at +0x28f48: the introduction has been played) */

static void full(struct surf *s, u8 *base)
{
    s->base = base;
    s->right = 0x13F;
    s->left = 0;
    s->top = 0;
    s->bottom = 199;
}

/* ---- input (U.PRG text+0x11d6 to 0x1260) ---- */

/* PollKey: a key if one is waiting, 1 for a mouse click (once the button
 * is up again), else 0. (On the ST a digit starts one of the opening
 * scene's animation scripts instead, a leftover of its making.) */
static u8 PollKey(void)
{
    u16 key;

    sg_mouse_poll();
    if (!sg_mouse_left && !sg_mouse_right) {
        if (!sg_has_key())
            return 0;
        key = sg_get_key();
        if ((u8)key >= '0' && (u8)key <= '9')
            return 0;
        return (u8)key;
    }
    while (sg_mouse_left || sg_mouse_right)
        sg_mouse_poll();
    return 1;
}

static u8 PollAbortKey(void)
{
    u8 key = PollKey();

    if (key == 0x1B)
        AbortFlag = 1;
    return key;
}

/* ---- messages (ShowMessage, text+0x7f38; its table is build/gen/intro_text.h) ---- */

/* The words of message n set in their box in the background memory, and
 * where the box and its panel go noted for DrawMessage. */
static void ShowMessage(s16 n)
{
    struct textwin ctx;
    const short *m;
    const char *t;
    u16 i, k;

    ctx = TextWin;
    while (sg_has_key())
        sg_get_key();
    MsgSurface2 = WorkSurface;
    ctx.rect = &MsgSurface;
    ctx.x = ctx.y = 0;
    MsgSurface.left = 0;
    MsgSurface.top = 0;
    ctx.align = 3;
    ctx.fg = 0;
    ctx.bg = 0x1E;
    tx_use(&ctx);
    ctx.wr = ctx.buf;
    for (i = 0; i < INTRO_MESSAGES; i++) {
        m = intro_message[i];
        if (m[0] != n)
            continue;
        MsgPicX = m[1];
        MsgPicY = m[2];
        MsgPicShape = m[3];
        MsgSurface.right = m[4];
        MsgSurface.bottom = m[5];
        MsgSurface2.left = m[6];
        MsgSurface2.top = m[7];
        sg_fill(&MsgSurface, 0x1E);
        *ctx.wr = 0;
        for (k = 0; k < INTRO_STRINGS; k++) {
            for (t = intro_text[i * INTRO_STRINGS + k]; *t; t++) {
                if (t[0] == '%' && t[1] == 's') {       /* the name */
                    tx_add(NewCharName);
                    t++;
                } else {
                    tx_add_char((u8)*t);
                }
            }
        }
        ctx.align = (u8)m[8];
        break;
    }
    tx_wrapped();
    tx_use(&TextWin);
}

/* The panel and the message's box onto the page being drawn (U.PRG
 * text+0xc7c6). */
static void DrawMessage(void)
{
    MsgSurface2.base = ScreenSurface.base;
    WorkSurface.base = ScreenSurface.base;
    sg_draw(&WorkSurface, MsgPicX, MsgPicY, LIB_BLOCKS, (u16)MsgPicShape);
    sg_copy(&MsgSurface, &MsgSurface2);
}

/* ---- typing (TXT_waitKeyWithCursor, text+0x736; TXT_inputLine, text+0x852) ---- */

static u16 is_alnum(u16 c)
{
    return (c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z');
}

static u16 is_punct(u16 c)
{
    return (c > ' ' && c < 0x7F) && !is_alnum(c);
}

/* A key, with a "_" that blinks at the cursor while there is none: on
 * for twenty looks, off for twenty. Only keys that mean something to a
 * line being typed come back. */
static u16 TXT_waitKeyWithCursor(void)
{
    u8 fg = TextWin.fg;
    s16 x = TextWin.x, y = TextWin.y, count = 0;
    u16 key = 0, done = 0;

    while (!done) {
        sg_wait_frame();
        sg_mouse_poll();
        if (++count == 0x14) {
            count = 0;
            tx_gotoxy(x, y);
            tx_putch('_');
            TextWin.fg = TextWin.fg == fg ? TextWin.bg : fg;
        }
        if (sg_has_key()) {
            key = sg_get_key();
            if (key == 8 || key == 0x0D || key == 0x1B || key == ' ')
                done = 1;
            if (key < 0x100 && (is_alnum(key) || is_punct(key)))
                done = 1;
        }
    }
    tx_gotoxy(x, y);
    TextWin.fg = TextWin.bg;
    tx_putch('_');
    TextWin.fg = fg;
    tx_gotoxy(x, y);
    return key;
}

/* A line of at most `most` characters typed into out. 0 if it was given
 * up (Esc, or Return with nothing typed). */
static u16 TXT_inputLine(char *out, s16 most)
{
    static char chars[16];
    static s16 xs[16], ys[16];
    s16 n = 0;
    u16 key;
    u8 fg;

    for (;;) {
        if (most == 1 && n != 0)
            key = 0x0D;
        else
            key = TXT_waitKeyWithCursor() & 0xFF;
        if (key == 0x1B || (key == 0x0D && n == 0))
            return 0;
        if (key == 8 && n != 0) {       /* the last one off the screen again */
            n--;
            tx_gotoxy(xs[n], ys[n]);
            fg = TextWin.fg;
            TextWin.fg = TextWin.bg;
            tx_putch((u8)chars[n]);
            TextWin.fg = fg;
            tx_gotoxy(xs[n], ys[n]);
        }
        if (key == 0x0D) {
            chars[n] = 0;
            strcpy(out, chars);
            return 1;
        }
        if ((is_alnum(key) || key == ' ' || key == '-' || key == '\'' || key == '.' || key == ',')
            && n < most) {
            chars[n] = (char)key;
            xs[n] = TextWin.x;
            ys[n] = TextWin.y;
            if (most != 1)
                tx_putch(key);
            n++;
        }
    }
}

/* ---- the first scene's animations (text+0x1034 to 0x1456) ---- */

/* What moves in the room is played from seven little scripts (build/gen/
 * intro_text.h anim_script, $50 bytes each): a byte below $80 is a frame
 * to draw (shape frame + $10 at the place the frame tables give, in the
 * rectangle AnimSurface), the others are instructions. */
static struct surf AnimSurface;
static s16 AnimScriptNo, AnimScriptPos, AnimOffsetX, AnimLoopStart, AnimLoopCount, AnimPickedFrame;
static s16 AnimLastRandomPos = -1, AnimCurFrame = -1, AnimPhase = 0x0E;
static u16 AnimBlinkCounter;
static u8 AnimStripDrawn;
static s16 AnimFrameY[56];              /* (anim_frame_y, which one instruction changes) */

static void AnimScriptStart(s16 n)
{
    AnimScriptPos = 0;
    AnimScriptNo = n;
}

static void AnimDrawFrame(s16 frame)
{
    AnimSurface.base = ScreenSurface.base;
    sg_draw(&AnimSurface, anim_frame_x[frame] + AnimSurface.left - AnimOffsetX,
            AnimFrameY[frame] + AnimSurface.top, LIB_SCENE, (u16)(frame + 0x10));
}

/* AnimBlitStrip (instruction $82): the television shows snow. Eight
 * pixels at a time black or white by a random byte, in the background
 * memory, and the screen's rectangle of it to AnimSurface. */
static void AnimBlitStrip(void)
{
    struct surf snow;

    snow.base = BackgroundPtr;
    snow.right = 0x11D;
    snow.left = 0xE5;
    snow.top = 0x32;
    snow.bottom = 0x56;
    sg_writing(BackgroundPtr, 0x32, 0x56);
    /* (rows $32 to $56, the groups of eight pixels $E5 >> 3 to $11D >> 3:
     * a random number each, two bits of it a byte) */
    cine_snow(BackgroundPtr + 0x32 * GR_LINE_BYTES + ((0xE5 >> 3) << 2), (0x11D >> 3) - (0xE5 >> 3) + 1,
              0x56 - 0x32 + 1);
    sg_copy(&snow, &AnimSurface);
    AnimStripDrawn = 1;
}

/* AnimScriptStep, text+0x1260: the script on to its next pause. */
static void AnimScriptStep(void)
{
    const u8 *script;
    s16 next, frame, at;
    u16 op, n, done = 0;

    AnimStripDrawn = 0;
    while (!done) {
        script = anim_script + AnimScriptNo * 0x50;
        next = AnimScriptPos + 1;
        op = script[AnimScriptPos];
        frame = (s16)op;
        if (op > 0x7F) {
            frame = AnimCurFrame;
            switch (op) {
            case 0x80:                  /* a loop begins: how often */
                AnimLoopStart = AnimScriptPos + 2;
                AnimLoopCount = script[next];
                next = AnimLoopStart;
                if (AnimLoopCount > 9)
                    AnimLoopCount >>= 1;
                break;
            case 0x81:                  /* and ends */
                if (AnimLoopCount != 0) {
                    AnimLoopCount--;
                    next = AnimLoopStart;
                }
                done = 1;
                break;
            case 0x8A:                  /* pause */
                done = 1;
                break;
            case 0x82:
                AnimScriptPos = next;
                AnimBlitStrip();
                frame = -1;
                done = 1;
                break;
            case 0x83:
                if (AnimPhase-- == 0)
                    AnimPhase = 0x0E;
                AnimFrameY[0x22] = 0x15 - AnimPhase;
                AnimScriptPos = next;
                AnimDrawFrame(0x22);
                AnimFrameY[0x22] = 0x24 - AnimPhase;
                AnimDrawFrame(0x22);
                frame = 0x21;
                break;
            case 0x84:                  /* one of the next n frames, not the same twice */
                AnimScriptPos += 2;
                n = script[next];
                do {
                    at = (s16)(sg_rand15() % n) + AnimScriptPos;
                } while (AnimLastRandomPos == at);
                AnimLastRandomPos = at;
                frame = script[at];
                next = (s16)n + AnimScriptPos;
                break;
            case 0x85:                  /* on to the next script */
                AnimScriptNo = (AnimScriptNo + 1) % 7;
                next = 0;
                break;
            case 0x86:
                frame = AnimPickedFrame;
                break;
            case 0x87:
                AnimPickedFrame = anim_random_frame[sg_rand15() % 9];
                break;
            case 0x88:
                AnimBlinkCounter = (AnimBlinkCounter + 1) & 0xFF;
                if (AnimBlinkCounter & 4)
                    frame = (s16)((AnimBlinkCounter & 0x10) >> 4) + 0x25;
                break;
            case 0x89:
                frame = (s16)(sg_rand15() % 3) + 0x32;
                break;
            }
        }
        AnimScriptPos = next;
        AnimCurFrame = frame;
        if (AnimCurFrame >= 0)
            AnimDrawFrame(AnimCurFrame);
    }
}

/* The clock on the wall shows the time it is (U.PRG text+0x18be): four
 * digits, shapes 2 to 11, and shape 12 for no first digit. A test has no
 * clock (tools/oracle/st_intro.py takes the ST's away too). */
static void DrawClock(const struct surf *s, s16 x)
{
    u16 w[4], hour, minute;

    if (sg_scripted())
        return;
    w[0] = w[1] = 0;
    mt_read_time_hex(w);
    hour = w[1] & 0xFF;
    minute = w[0] >> 8;
    if (hour > 23 || minute > 59)
        return;
    hour = (u16)anim_clock_hour[hour];
    sg_draw(s, x, 0x14, LIB_SCENE, hour < 10 ? 0x0C : hour / 10 + 2);
    sg_draw(s, x + 4, 0x14, LIB_SCENE, hour % 10 + 2);
    sg_draw(s, x + 10, 0x14, LIB_SCENE, minute / 10 + 2);
    sg_draw(s, x + 0x0E, 0x14, LIB_SCENE, minute % 10 + 2);
}

/* ---- the opening scenes (PlayIntroScenes, text+0x19bc) ---- */

static struct surf SceneSurfaceA, SceneSurfaceB, SceneSurfaceC;

static void FlipPageAndRetarget(void)
{
    ScreenSurface.base = sg_flip();
    WorkSurface.base = ScreenSurface.base;
    SceneSurfaceC.base = ScreenSurface.base;
    SceneSurfaceB.base = ScreenSurface.base;
    SceneSurfaceA.base = ScreenSurface.base;
}

/* The room, with what moves in it, onto the page being drawn. */
static void DrawRoom(void)
{
    sg_draw(&SceneSurfaceA, 0, 0, LIB_SCENE, 0);
    sg_draw(&SceneSurfaceC, 0, 0x3F, LIB_SCENE, 0x0D);
    AnimScriptStep();
    if (AnimStripDrawn) {
        sg_draw(&SceneSurfaceC, 0x8F, 0x5B, LIB_SCENE, 0x0E);
        AnimStripDrawn = 0;
    }
}

/* The first scene: at home, five seasons on. 0 if the player has had
 * enough (Esc). */
static u16 SceneAtHome(void)
{
    s16 x, i;
    u16 last;

    AnimSurface = WorkSurface;
    AnimSurface.right = 0x11D;
    AnimSurface.left = 0xE5;
    AnimSurface.top = 0x32;
    AnimSurface.bottom = 0x56;
    AnimScriptStart(2);
    ShowMessage(0);
    sg_draw(&SceneSurfaceA, 0, 0, LIB_SCENE, 0);
    sg_draw(&SceneSurfaceC, 0, 0x3F, LIB_SCENE, 0x0D);
    DrawClock(&WorkSurface, 0xDD);
    ScreenSurface.base = sg_flip();
    sg_fade_in(PALETTE(0));
    WorkSurface.base = ScreenSurface.base;
    SceneSurfaceC.base = ScreenSurface.base;
    SceneSurfaceA.base = ScreenSurface.base;
    PollAbortKey();
    if (AbortFlag)
        return 0;
    AnimOffsetX = 0;
    for (i = 0; i < 0x1E; i++) {
        DrawRoom();
        DrawClock(&WorkSurface, 0xDD);
        FlipPageAndRetarget();
        if (PollAbortKey())
            break;
    }
    if (AbortFlag)
        return 0;
    do {
        DrawRoom();
        DrawMessage();
        DrawClock(&WorkSurface, 0xDD);
        FlipPageAndRetarget();
    } while (!PollAbortKey());
    if (AbortFlag)
        return 0;
    while (sg_has_key())
        sg_get_key();
    ShowMessage(1);
    do {
        DrawRoom();
        DrawMessage();
        DrawClock(&WorkSurface, 0xDD);
        FlipPageAndRetarget();
    } while (!PollAbortKey());
    if (AbortFlag)
        return 0;
    ShowMessage(2);                     /* "Outside, a chill wind rises...": across to the window */
    last = 0;
    x = 0;
    while (!last) {
        last = x == 0x140;
        if (x > 0x86)
            sg_draw(&SceneSurfaceB, ((x - 0x87) * 10) / 0x24 - x + 0x18D, 0, LIB_SCENE, 0x0F);
        sg_draw(&SceneSurfaceA, SceneSurfaceA.left - x, 0, LIB_SCENE, 0);
        sg_draw(&SceneSurfaceB, SceneSurfaceB.left + 0x140 - x, 0, LIB_SCENE, 1);
        sg_draw(&SceneSurfaceC, SceneSurfaceC.left - 2 * x, 0x3F, LIB_SCENE, 0x0D);
        DrawMessage();
        if (AnimSurface.right > 0 && x < 300)
            AnimScriptStep();
        if (AnimSurface.left < 0x10) {
            AnimOffsetX -= AnimSurface.left - 0x10;
            AnimSurface.left = 0;
        } else {
            AnimSurface.left -= 0x10;
        }
        AnimSurface.right -= 0x10;
        DrawClock(&WorkSurface, 0xDD - x);
        FlipPageAndRetarget();
        if (PollAbortKey())
            x = 0x130;
        if (AbortFlag)
            return 0;
        x += 0x10;
        if (x > 0x13F)
            x = 0x140;
    }
    return 1;
}

/* ---- clouds and rain (text+0x1456 to 0x19bc) ---- */

#define RandMod(n) ((s16)(sg_rand15() % (u16)(n)))

static s16 RandXInRect(const struct surf *r) { return r->left + RandMod(r->right - r->left + 1); }
static s16 RandYInRect(const struct surf *r) { return r->top + RandMod(r->bottom - r->top + 1); }

/* Clouds: a few of two shapes drifting across the top of a rectangle,
 * and a long one (shape 0) behind them, going round. */
#define PARTICLES 10
static const struct surf *ParticlesRect;
static s16 ParticleX[PARTICLES], ParticleY[PARTICLES], ParticleShape[PARTICLES];
static s16 ParticleCount, ParticleSpeed, ParticlesBigX, ParticlesBigY;

static void particle_new(s16 i, s16 back)
{
    ParticleX[i] = ParticlesRect->left + RandMod(ParticlesRect->right - ParticlesRect->left) - back;
    ParticleY[i] = RandMod(0x1E);
    ParticleShape[i] = (s16)(sg_rand15() & 1) + 2;
    ParticleX[i] -= 0x8C;
}

static void ParticlesInit(const struct surf *rect, s16 count)
{
    s16 i;

    ParticlesRect = rect;
    ParticleCount = count;
    for (i = 0; i < ParticleCount; i++)
        particle_new(i, 0x104);
    ParticlesBigX = -400;
    ParticlesBigY = -5;
}

static void ParticlesUpdate(void)
{
    s16 i;

    for (i = 0; i < ParticleCount; i++) {
        sg_draw(ParticlesRect, ParticleX[i], ParticleY[i], LIB_SCENE, (u16)ParticleShape[i]);
        if (ParticlesRect->right < ParticleX[i])
            particle_new(i, 0x140);
        ParticleX[i] += ParticleSpeed;
    }
    sg_draw(ParticlesRect, ParticlesBigX, ParticlesBigY, LIB_SCENE, 0);
    sg_draw(ParticlesRect, ParticlesBigX - 0x140, ParticlesBigY, LIB_SCENE, 0);
    ParticlesBigX += ParticleSpeed >> 1;
    if (ParticlesBigX == 0x140)
        ParticlesBigX = 0;
}

/* Rain: drops of four shapes that appear along the top of a rectangle,
 * one in every so many looks, and fall. */
#define SPARKLES 150
static const struct surf *SparklesRect;
static s16 SparkleX[SPARKLES], SparkleY[SPARKLES], SparkleLife[SPARKLES];
static u8 SparkleShape[SPARKLES];
static s16 SparkleMax, SparkleIndex, SparkleLifetime, SparkleRate;

static void SparklesInit(const struct surf *rect, s16 most, s16 lifetime)
{
    SparkleMax = most - 1;
    SparkleIndex = 0;
    SparkleLifetime = lifetime;
    SparklesRect = rect;
}

static void SparklesUpdate(void)
{
    const struct surf *r = SparklesRect;
    s16 i;

    if (SparkleIndex != SparkleMax) {
        i = SparkleIndex;
        if (RandMod(SparkleRate) == 0) {
            SparkleShape[i] = (u8)((sg_rand15() & 3) + 4);
            SparkleX[i] = r->left - 10 + RandMod(r->right - r->left + 0x15);
            SparkleY[i] = RandMod(9) + r->top - 4;
            SparkleLife[i] = SparkleLifetime;
            sg_draw(r, SparkleX[i], SparkleY[i], LIB_SCENE, SparkleShape[i]);
            SparkleIndex++;
        }
    }
    for (i = 0; i < SparkleIndex; i++) {
        if (SparkleLife[i] == 0) {
            SparkleLife[i] = SparkleLifetime;
            SparkleX[i] += 2;
            SparkleY[i] += 10;
            if (r->bottom < SparkleY[i]) {
                SparkleY[i] = RandMod(9) + r->top - 4;
                SparkleX[i] = r->left - 10 + RandMod(r->right - r->left + 0x15);
                SparkleShape[i] = (u8)((sg_rand15() & 3) + 4);
            }
        } else {
            SparkleLife[i]--;
        }
        sg_draw(r, SparkleX[i], SparkleY[i], LIB_SCENE, SparkleShape[i]);
    }
}

#define W(x, y, n) sg_draw(&WorkSurface, (x), (y), LIB_SCENE, (u16)(n))
#define A(x, y, n) sg_draw(&SceneSurfaceA, (x), (y), LIB_SCENE, (u16)(n))

/* The second scene: the storm, seen through the window, then from the
 * door. 0 if the player has had enough. */
static u16 SceneStorm(void)
{
    s16 frames = 0, x = 0, flash = 0, bolt = 0, bolt_x = 0, bolt_y = 0, tree = 0, was, stage = 0;
    u16 done = 0, second = 0;

    sg_load(LIB_SCENE, "intro2.shp");
    sg_overlay_load("intro2a.ovl");     /* the room round the window */
    while (!PollAbortKey())
        ;
    if (AbortFlag)
        return 0;
    sg_palette_next(PALETTE(9));
    SceneSurfaceA.right = 0x101;
    SceneSurfaceA.left = 0x39;
    SceneSurfaceA.top = 0;
    SceneSurfaceA.bottom = 0xB0;
    SceneSurfaceB.top = 0;
    SceneSurfaceB.bottom = 0x2E;
    ParticleSpeed = 8;
    SparkleRate = 4;
    SparklesInit(&WorkSurface, 0x96, 0);
    ParticlesInit(&WorkSurface, 5);
    ShowMessage(3);
    while (!done) {
        was = tree;
        W(0, 0, 1);
        ParticlesUpdate();
        if (RandMod(6) == 0 && frames > 0x3B && flash == 0 && second) {   /* lightning */
            flash = (s16)(sg_rand15() & 3) + 1;
            bolt = (s16)(sg_rand15() & 7);
            bolt_x = RandXInRect(&SceneSurfaceB);
            bolt_y = RandYInRect(&SceneSurfaceB);
        }
        if (flash != 0) {
            s16 dx = RandMod(3), dy = RandMod(3);

            W(dx + bolt_x - 2, dy + bolt_y - 2, bolt + 0x0B);
        }
        W(0, 0x4C, 10);
        W(0, 0, 8);
        while (tree == was)
            tree = RandMod(5) + 8;
        if (stage == 3 || (stage == 4 && x < 0xA0))
            W(0x9E, 0x72, tree + 0x0B);
        SparklesUpdate();
        if (stage < 5) {
            if ((flash == 0 || (sg_rand15() & 1) == 0) && stage != 3)
                W(SceneSurfaceA.left - x, SceneSurfaceA.top, 0x1A);
            else
                W(SceneSurfaceA.left - x, SceneSurfaceA.top, 0x1B);
        }
        switch (stage) {
        case 0:
            sg_overlay(0);
            break;
        case 1: case 2: case 3:
            sg_overlay(0);
            DrawMessage();
            break;
        case 4:                         /* the room slides away */
            sg_overlay((u16)x);
            W(0x140 - x, 0, 0x18);
            W(0x23D - x, 0, 0x19);
            x += 0x10;
            if (x > 0x140) {
                stage = 5;
                x = 0;
            }
            DrawMessage();
            break;
        case 5:
            W(0, 0, 0x18);
            W(0xFD, 0, 0x19);
            DrawMessage();
            break;
        case 6:                         /* the doors open */
            W(-x, 0, 0x18);
            W(x + 0xFD, 0, 0x19);
            x += 4;
            if (x > 0x4B) {
                ShowMessage(8);
                x = 0;
                stage = 7;
            }
            break;
        case 7:
            DrawMessage();
            break;
        }
        second = 1;
        FlipPageAndRetarget();
        if (PollAbortKey()) {
            switch (stage) {
            case 0: case 4: stage++; x = 0; break;
            case 1: ShowMessage(4); stage++; break;
            case 2: ShowMessage(5); stage++; break;
            case 3: ShowMessage(6); stage++; break;
            case 5: stage++; break;
            case 6: ShowMessage(8); stage++; x = 0; break;
            default: done = 1;
            }
        }
        if (AbortFlag)
            return 0;
        if (flash != 0)
            flash--;
        frames = frames == 1000 ? 900 : frames + 1;
        if (frames > 0x27 && stage == 0)
            stage = 1;
    }
    return 1;
}

/* The third scene: the circle of stones, the moonstone, the gate. 0 if
 * the player has had enough. */
static u16 SceneStones(void)
{
    s16 y, n, i;
    u16 last, key;

    PollAbortKey();
    if (AbortFlag)
        return 0;
    sg_fill(&ScreenSurface, 0);
    sg_fill(&WorkSurface, 0);
    sg_load(LIB_SCENE, "intro3.shp");
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_palette(PALETTE(1));
    PollAbortKey();
    if (AbortFlag)
        return 0;
    ShowMessage(9);
    W(0, 0, 0);
    ScreenSurface.base = sg_flip();
    WorkSurface.base = ScreenSurface.base;
    PollAbortKey();
    if (AbortFlag)
        return 0;
    for (i = 0; i < 3; i++) {
        W(0, 0, 0);
        FlipPageAndRetarget();
        if (PollAbortKey())
            break;
    }
    if (AbortFlag)
        return 0;
    do {
        W(0, 0, 0);
        DrawMessage();
        FlipPageAndRetarget();
    } while (!PollAbortKey());
    if (AbortFlag)
        return 0;
    ScreenSurface.bottom = 0x46;
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    ScreenSurface.bottom = 199;
    SceneSurfaceA = WorkSurface;
    SceneSurfaceA.bottom = 0x65;
    ShowMessage(10);                    /* the stone is picked up */
    y = 199;
    last = 0;
    while (!last) {
        last = y == 0x54;
        W(0, 0, 0);
        W(0xBD, y, 1);
        W(0x96, 100, 3);
        DrawMessage();
        FlipPageAndRetarget();
        if (PollAbortKey())
            y = 0x5C;
        if (AbortFlag)
            return 0;
        y -= 8;
        if (y < 0x55)
            y = 0x54;
    }
    ShowMessage(0x0B);
    while (!PollAbortKey())
        ;
    y = 0x65;                           /* the gate rises */
    last = 0;
    while (!last) {
        last = y == 6;
        W(0, 0, 5);
        W(0x5E, 0x66, 4);
        W(0xBD, 0x54, 1);
        A(0x7C, y, 2);
        DrawMessage();
        FlipPageAndRetarget();
        if (PollAbortKey())
            y = 10;
        if (AbortFlag)
            return 0;
        y -= 4;
        if (y < 7)
            y = 6;
    }
    y = 0x54;                           /* the hand goes down */
    last = 0;
    while (!last) {
        last = y == 0xCC;
        W(0, 0, 5);
        W(0x5E, 0x66, 4);
        W(0xBD, y, 1);
        A(0x7C, 5, 2);
        DrawMessage();
        FlipPageAndRetarget();
        if (PollAbortKey())
            y = 0xC4;
        y += 8;
        if (y > 0xCB)
            y = 0xCC;
    }
    while (!PollAbortKey())
        ;
    if (AbortFlag)
        return 0;
    last = 0;                           /* the view rises to a face in the gate */
    y = 0;
    while (!last) {
        W(0, -y, 5);
        W(0x5E, 0x66 - y, 4);
        A(0x7C, 5 - y, 2);
        WorkSurface.top = 199 - y;
        sg_fill(&WorkSurface, 0);
        WorkSurface.top = 0;
        W(0x9B, 200 - 2 * y, 6);
        FlipPageAndRetarget();
        key = PollAbortKey();
        last = key != 0 || y == 0x3F;
        if (AbortFlag)
            return 0;
        y += 4;
        if (y > 0x3E)
            y = 0x3F;
    }
    ShowMessage(0x0C);
    do {
        W(0, -0x3F, 5);
        W(0x5E, 0x27, 4);
        A(0x7C, -0x3A, 2);
        WorkSurface.top = 0x87;
        sg_fill(&WorkSurface, 0);
        WorkSurface.top = 0;
        W(0x9B, 0x4A, 6);
        DrawMessage();
        FlipPageAndRetarget();
    } while (!PollAbortKey());
    if (AbortFlag)
        return 0;
    sg_fill(&WorkSurface, 0);
    y = 0x3F;                           /* and down again */
    last = 0;
    while (!last) {
        W(0, -y, 5);
        W(0x5E, 0x66 - y, 4);
        A(0x7C, 5 - y, 2);
        WorkSurface.top = 199 - y;
        sg_fill(&WorkSurface, 0);
        WorkSurface.top = 0;
        W(0x9B, 200 - 2 * y, 6);
        FlipPageAndRetarget();
        key = PollAbortKey();
        last = key != 0 || y == 0;
        if (AbortFlag)
            return 0;
        y -= 4;
        if (y < 1)
            y = 0;
    }
    ShowMessage(0x0D);
    do {
        W(0, 0, 5);
        W(0x5E, 0x66, 4);
        A(0x7C, 5, 2);
        DrawMessage();
        FlipPageAndRetarget();
    } while (!PollAbortKey());
    if (AbortFlag)
        return 0;
    for (n = 0x0E; n <= 0x0F; n++) {    /* the gate quivers, then more */
        ShowMessage(n);
        do {
            s16 dx, dy;

            W(0, 0, 5);
            W(0x5E, 0x66, 4);
            dx = (s16)(sg_rand15() & 1);
            dy = (s16)(sg_rand15() & (n == 0x0E ? 1 : 3));
            A(dx + 0x7C, dy + 5, 2);
            DrawMessage();
            FlipPageAndRetarget();
        } while (!PollAbortKey());
        if (AbortFlag)
            return 0;
    }
    SceneSurfaceB.bottom = SceneSurfaceA.bottom - SceneSurfaceA.top;
    SceneSurfaceB.right = SceneSurfaceA.right - SceneSurfaceA.left;
    SceneSurfaceB.left = 0;
    last = 0;                           /* into the gate */
    n = 0;
    while (!last) {
        s16 dx, dy;

        W(0, 0, 5);
        W(0x5E, 0x66, 4);
        dx = (s16)(sg_rand15() & 1);
        dy = (s16)(sg_rand15() & 3);
        A(dx + 0x7C, dy + 5, 2);
        W(-2, 0x12 - n, n / 3 + 7);
        FlipPageAndRetarget();
        key = PollAbortKey();
        last = key != 0 || n == 0x3B;
        if (AbortFlag)
            return 0;
        n++;
        if (n > 0x3A)
            n = 0x3B;
    }
    W(0, 0, 5);
    W(0x5E, 0x66, 4);
    A(0x7C, 5, 2);
    PollAbortKey();
    if (AbortFlag)
        return 0;
    W(-2, -0x2A, 0x1A);
    FlipPageAndRetarget();
    PollAbortKey();
    if (AbortFlag)
        return 0;
    PollAbortKey();
    if (AbortFlag)
        return 0;
    y = 5;                              /* the gate sinks */
    last = 0;
    while (!last) {
        last = y == 0x65;
        W(0, 0, 5);
        W(0x5E, 0x66, 4);
        A(0x7C, y, 2);
        FlipPageAndRetarget();
        if (PollAbortKey())
            y = 0x61;
        if (AbortFlag)
            return 0;
        y += 4;
        if (y > 100)
            y = 0x65;
    }
    sg_fill(&WorkSurface, 0);
    while (!PollAbortKey()) {
        W(0, 0, 0);
        W(0x96, 100, 3);
        FlipPageAndRetarget();
    }
    return 1;
}

static void PlayIntroScenes(void)
{
    static const u16 black[16] = {0};
    u16 i;

    SceneSurfaceC = WorkSurface;
    SceneSurfaceB = WorkSurface;
    SceneSurfaceA = WorkSurface;
    MsgSurface.right = 0x13F;
    MsgSurface.left = 0;
    MsgSurface.top = 0;
    MsgSurface.bottom = 0x1F;
    MsgSurface.base = BackgroundPtr;
    PollAbortKey();
    if (!AbortFlag) {
        music_play(2);                  /* "bootup" */
        sg_load(LIB_SCENE, "intro1.shp");
        sg_picture(sg_drawn(), "intro1a.pic");          /* "ORIGIN" */
        /* The fade below starts from black, as the ST's screen was; here
         * QuickDraw II's own bright palette is still loaded, and the page
         * would show in it for a tick before the fade's first step. */
        sg_palette(black);
        ScreenSurface.base = sg_flip();
        sg_fade_in(PALETTE(10));
        WorkSurface.base = ScreenSurface.base;
        for (i = 0; i < 0x32; i++) {
            PollAbortKey();
            if (AbortFlag)
                goto out;
            sg_wait_frame();
        }
        sg_picture(sg_drawn(), "intro1b.pic");          /* "presents" */
        sg_fade_out(PALETTE(10));
        ScreenSurface.base = sg_flip();
        sg_fade_in(PALETTE(11));
        WorkSurface.base = ScreenSurface.base;
        for (i = 0; i < 0x32; i++) {
            PollAbortKey();
            if (AbortFlag)
                goto out;
            sg_wait_frame();
        }
        sg_fade_out(PALETTE(11));
        sg_fill(&ScreenSurface, 0);
        sg_fill(&WorkSurface, 0);
        PollAbortKey();
        if (AbortFlag)
            goto out;
        if (!SceneAtHome() || !SceneStorm() || !SceneStones())
            goto out;
out:
        sg_fill(&ScreenSurface, 0);
        sg_fill(&WorkSurface, 0);
    }
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_palette(PALETTE(0));
    music_play(0);
}

/* ---- the introduction (PlayIntroOpening, text+0x4ec2) ---- */

/* InterpolateStep, text+0xcc2a: n values a step nearer their targets, all
 * arriving together (the one with furthest to go moves one each step).
 * The first call of a journey sets it up; 0 when they are there. */
#define INTERP_MOST 8
static u8 interp_idle = 1;
static s16 interp_err[INTERP_MOST], interp_delta[INTERP_MOST], interp_dir[INTERP_MOST];
static s16 interp_max, interp_left;

static u16 InterpolateStep(s16 *v, const s16 *target, s16 n)
{
    s16 i, d;

    if (interp_idle) {
        interp_max = 0;
        for (i = 0; i < n; i++) {
            d = v[i] - target[i];
            if (d < 0) {
                d = -d;
                interp_dir[i] = 1;
            } else {
                interp_dir[i] = -1;
            }
            interp_delta[i] = d;
            if (interp_max < d)
                interp_max = d;
        }
        for (i = 0; i < n; i++)
            interp_err[i] = interp_max >> 1;
        interp_idle = 0;
        interp_left = interp_max;
    }
    if (interp_left-- == 0) {
        interp_idle = 1;
        return 0;
    }
    for (i = 0; i < n; i++) {
        interp_err[i] += interp_delta[i];
        if (interp_max < interp_err[i]) {
            interp_err[i] -= interp_max;
            v[i] += interp_dir[i];
        }
    }
    return 1;
}

/* PollAbortKeyBackPage, text+0x6b80; DrainInput, text+0x4eb6;
 * WaitFramesOrKey, text+0x4e92. */
static u8 PollAbortKeyBackPage(void)
{
    SceneSurfaceA = ScreenSurface;
    SceneSurfaceA.base = sg_other();
    return PollAbortKey();
}

static void DrainInput(void)
{
    while (PollAbortKeyBackPage())
        ;
}

static void WaitFramesOrKey(s16 n)
{
    for (; n; n--)
        if (PollAbortKeyBackPage())
            break;
}

/* The gargoyles' two hands that hold the Avatar (U.PRG text+0x4e20), a
 * little off their places. */
static void Hands(s16 left, s16 right, s16 down)
{
    WorkSurface = ScreenSurface;
    W(left - 8, down + 0x4D, 3);
    W(right + 0xB6, down + 0x4F, 4);
    sg_wait_frame();
}

/* They sway: each a step along its line two times in three, turning
 * back at `limit` from the middle. */
static s16 sway_x, sway_y, sway_dx, sway_dy;

static void Sway(s16 limit)
{
    if (sg_rand15() % 3)
        sway_x += sway_dx;
    if ((sway_x < 1 ? -sway_x : sway_x) == limit) {
        sway_dx = -sway_dx;
        sway_x += sway_dx;
    }
    if (sg_rand15() % 3)
        sway_y += sway_dy;
    if ((sway_y < 1 ? -sway_y : sway_y) == limit) {
        sway_dy = -sway_dy;
        sway_y += sway_dy;
    }
}

static void SwayingHands(void)          /* (and how far down, by chance) */
{
    s16 down = 6 - (s16)(sg_rand15() % 4);

    Hands(sway_x, sway_y, down);
}

/* The altar scene's fixtures over the plain: the priest (8) with his book
 * (11, or 10 when it is shut), the stone (9), the ground in front (5) and
 * the brazier (12). */
static void AltarScene(u16 with_gate, u16 book)
{
    W(0, 0, 6);
    if (with_gate)
        W(0x78, 0x3A, 7);
    Hands(sway_x, sway_y, 4);
    W(0x90, 0x1E, 8);
    W(0xDE, 0x2C, book);
    W(0x31, 0x44, 9);
    W(0, 0x70, 5);
    W(0xD2, 0x84, 0x0C);
}

static void wait_back(void)             /* do { } while (!PollAbortKeyBackPage()) */
{
    while (!PollAbortKeyBackPage())
        ;
}

static void PlayIntroOpening(void)
{
    static const s16 hands_at[4] = { -8, 77, 182, 79 };
    static s16 Pos[23];                 /* OpeningSpritePos */
    s16 y, e, xx, i, m;
    u16 done;

    AbortFlag = 0;
    MsgSurface.top = 0;
    MsgSurface.left = 0;
    MsgSurface.right = 0x13F;
    MsgSurface.bottom = 0x37;
    MsgSurface.base = BackgroundPtr;
    WorkSurface = ScreenSurface;
    sg_fill(&ScreenSurface, 0);
    sg_fill(&WorkSurface, 0);
    sg_load(LIB_SCENE, "intro.shp");
    sg_palette(PALETTE(2));
    music_play(3);                      /* "intro" */
    W(0, 0, 6);
    W(0, 0x70, 5);
    ScreenSurface.base = sg_flip();
    WorkSurface.base = ScreenSurface.base;
    Pos[0x15] = 0xC1;
    Pos[0x16] = (s16)(sg_rand15() % 0xFF) + 1;
    Pos[0x14] = 0;
    SceneSurfaceA = ScreenSurface;
    ScreenSurface.base = sg_drawn();
    ShowMessage(200);
    WaitFramesOrKey(10);
    ScreenSurface.base = sg_swap();
    DrawMessage();
    DrainInput();
    while (!PollAbortKey())
        ;
    if (AbortFlag)
        goto out;
    ShowMessage(0xC9);
    DrawMessage();
    ScreenSurface.base = sg_swap();
    DrainInput();
    while (!PollAbortKey())
        ;
    if (AbortFlag)
        goto out;
    Pos[0] = -0x54;                     /* the hands come in from both sides */
    Pos[1] = 0x6D;
    Pos[2] = 0x140;
    Pos[3] = 200;
    WorkSurface = ScreenSurface;
    done = 0;
    DrainInput();
    do {
        if (PollAbortKeyBackPage()) {
            while (InterpolateStep(Pos, hands_at, 4))
                ;
            done = 1;
        }
        if (AbortFlag)
            goto out;
        if (!done)
            done = InterpolateStep(Pos, hands_at, 4) == 0;
        W(0, 0, 6);
        W(Pos[0], Pos[1], 3);
        W(Pos[2], Pos[3], 4);
        W(0, 0x70, 5);
        FlipPageAndRetarget();
    } while (!done);
    ShowMessage(0xCA);
    DrawMessage();
    FlipPageAndRetarget();
    W(0, 0, 6);
    Hands(0, 0, 0);
    W(0, 0x70, 5);
    ShowMessage(0xCB);
    DrawMessage();
    DrainInput();
    wait_back();
    if (AbortFlag)
        goto out;
    FlipPageAndRetarget();
    W(0, 0, 6);
    Hands(0, 0, 0);
    W(0x31, 0x44, 9);
    W(0, 0x70, 5);
    W(0xD2, 0x84, 0x0C);
    ShowMessage(0xCC);
    DrawMessage();
    DrainInput();
    wait_back();
    if (AbortFlag)
        goto out;
    FlipPageAndRetarget();
    DrainInput();
    wait_back();
    if (AbortFlag)
        goto out;
    ShowMessage(0xCD);                  /* the priest steps down */
    DrainInput();
    e = 0x46;
    y = 0x8D;
    done = 0;
    while (!done) {
        done = y == 0x1E;
        xx = e + (s16)(sg_rand15() % 8) - 3;
        if (y > 0x3C || e == 0)
            xx = e;
        W(0, 0, 6);
        Hands(0, 0, 4);
        W(xx + 0x90, y, 8);
        W(xx + 0xDE, y + 0x0E, 0x0B);
        W(0x31, 0x44, 9);
        W(0, 0x70, 5);
        W(0xD2, 0x84, 0x0C);
        FlipPageAndRetarget();
        if (e != 0) {
            if (e < 2)
                e = 0;
            else
                e -= 2;
        }
        if (PollAbortKeyBackPage())
            y = 0x20;
        if (AbortFlag)
            goto out;
        y -= 2;
        if (y < 0x1F)
            y = 0x1E;
    }
    sway_x = sway_y = 0;
    sway_dx = sway_dy = 1;
    for (m = 0xCD; m <= 0xCF; m++) {
        if (m != 0xCD)
            ShowMessage(m);
        DrainInput();
        do {
            AltarScene(0, 0x0B);
            DrawMessage();
            FlipPageAndRetarget();
            Sway(3);
        } while (!PollAbortKeyBackPage());
        if (AbortFlag)
            goto out;
    }
    ShowMessage(0xD0);                  /* the gate rises behind him */
    DrainInput();
    y = 0x86;
    done = 0;
    while (!done) {
        done = y == 0x3A;
        W(0, 0, 6);
        W(0x78, y, 7);
        Hands(sway_x, sway_y, 4);
        W(0x90, 0x1E, 8);
        W(0xDE, 0x2C, 0x0B);
        W(0x31, 0x44, 9);
        W(0, 0x70, 5);
        W(0xD2, 0x84, 0x0C);
        DrawMessage();
        FlipPageAndRetarget();
        Sway(3);
        if (PollAbortKeyBackPage())
            y = 0x3C;
        if (AbortFlag)
            goto out;
        y -= 2;
        if (y < 0x3B)
            y = 0x3A;
    }
    wait_back();
    if (AbortFlag)
        goto out;
    AltarScene(1, 0x0B);
    FlipPageAndRetarget();
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    ShowMessage(0xD1);                  /* four thoughts, in the dark */
    DrawMessage();
    ScreenSurface.base = sg_flip();
    WorkSurface.base = ScreenSurface.base;
    DrainInput();
    wait_back();
    if (AbortFlag)
        goto out;
    for (m = 0xD2; m <= 0xD4; m++) {
        sg_fade_out(PALETTE(2));
        sg_fill(&ScreenSurface, 0);
        ShowMessage(m);
        DrawMessage();
        ScreenSurface.base = sg_flip();
        sg_fade_in(PALETTE(2));
        WorkSurface.base = ScreenSurface.base;
        DrainInput();
        wait_back();
        if (AbortFlag)
            goto out;
    }
    sg_fade_out(PALETTE(2));
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_fade_in(PALETTE(2));
    WorkSurface = ScreenSurface;
    W(0, 0, 6);
    W(0x78, 0x3A, 7);
    Hands(0, 0, 4);
    W(0x90, 0x1E, 8);
    W(0xDE, 0x2C, 0x0B);
    W(0x31, 0x44, 9);
    W(0, 0x70, 5);
    W(0xD2, 0x84, 0x0C);
    DrainInput();
    for (i = 0; i < 10; i++) {
        AltarScene(1, 0x0B);
        FlipPageAndRetarget();
        Sway(3);
        if (PollAbortKeyBackPage())
            break;
        if (AbortFlag)
            goto out;
    }
    W(0, 0, 6);                         /* the book is shut */
    W(0x78, 0x3A, 7);
    Hands(0, 0, 4);
    W(0x90, 0x1E, 8);
    W(0xDE, 0x2C, 10);
    W(0x31, 0x44, 9);
    W(0, 0x70, 5);
    W(0xD2, 0x84, 0x0C);
    for (i = 0; i < 0x0B; i++)
        FlipPageAndRetarget();
    ShowMessage(0xD5);
    DrainInput();
    do {
        AltarScene(1, 10);
        DrawMessage();
        FlipPageAndRetarget();
        Sway(3);
    } while (!PollAbortKeyBackPage());
    if (AbortFlag)
        goto out;
    DrainInput();                       /* the priest falls */
    y = 0x1E;
    done = 0;
    e = 0;
    while (!done) {
        done = y == 0x8D;
        e += (s16)(sg_rand15() % 9) - 3;
        W(0, 0, 6);
        W(0x78, 0x3A, 7);
        SwayingHands();
        W(e + 0x90, y, 8);
        W(e + 0xDE, y + 0x0E, 10);
        W(0x31, 0x44, 9);
        W(0, 0x70, 5);
        W(0xD2, 0x84, 0x0C);
        FlipPageAndRetarget();
        Sway(4);
        if (PollAbortKeyBackPage())
            y = 0x89;
        if (AbortFlag)
            goto out;
        y += 4;
        if (y > 0x8C)
            y = 0x8D;
    }
    Pos[4] = -0x20;                     /* three friends out of the gate */
    Pos[5] = 0x7A;
    Pos[6] = 0x44;
    Pos[7] = 0x7A;
    Pos[8] = 0xA8;
    Pos[9] = 0xCA;
    Pos[0x0C] = 99;
    Pos[0x0D] = 0x28;
    Pos[0x0E] = 0xB7;
    Pos[0x0F] = 0x35;
    Pos[0x10] = 0xF0;
    Pos[0x11] = 0x3E;
    done = 0;
    DrainInput();
    do {
        if (PollAbortKeyBackPage()) {
            while (InterpolateStep(Pos + 4, Pos + 0x0C, 6))
                ;
            done = 1;
        }
        if (AbortFlag)
            goto out;
        for (i = 0; i < 3 && !done; i++)
            done = InterpolateStep(Pos + 4, Pos + 0x0C, 6) == 0;
        W(0, 0, 6);
        W(0x78, 0x3A, 7);
        SwayingHands();
        W(Pos[4], Pos[5], 0);
        W(Pos[6], Pos[7], 2);
        W(Pos[8], Pos[9], 1);
        W(0x31, 0x44, 9);
        W(0, 0x70, 5);
        W(0xD2, 0x84, 0x0C);
        FlipPageAndRetarget();
        Sway(4);
    } while (!done);
    ShowMessage(0xD6);
    DrainInput();
    do {
        W(0, 0, 6);
        W(0x78, 0x3A, 7);
        SwayingHands();
        W(99, 0x28, 0);
        W(0xB7, 0x35, 2);
        W(0xF0, 0x3E, 1);
        W(0x31, 0x44, 9);
        W(0, 0x70, 5);
        W(0xD2, 0x84, 0x0C);
        DrawMessage();
        FlipPageAndRetarget();
        Sway(4);
    } while (!PollAbortKeyBackPage());
    if (AbortFlag)
        goto out;
    Pos[4] = 99;                        /* and all back into it */
    Pos[5] = 0x28;
    Pos[6] = 0xB7;
    Pos[7] = 0x35;
    Pos[8] = 0xF0;
    Pos[9] = 0x3E;
    Pos[10] = 0x31;
    Pos[0x0B] = 0x44;
    Pos[0x0C] = 0x12;
    Pos[0x0D] = 0x8E;
    Pos[0x0E] = 0x12;
    Pos[0x0F] = 0x8E;
    Pos[0x10] = 0x76;
    Pos[0x11] = 0x7A;
    Pos[0x12] = 0x31;
    Pos[0x13] = 0x8A;
    done = 0;
    DrainInput();
    do {
        if (PollAbortKeyBackPage()) {
            while (InterpolateStep(Pos + 4, Pos + 0x0C, 8))
                ;
            done = 1;
        }
        if (AbortFlag)
            goto out;
        for (i = 0; i < 3 && !done; i++)
            done = InterpolateStep(Pos + 4, Pos + 0x0C, 8) == 0;
        W(0, 0, 6);
        W(0x78, 0x3A, 7);
        SwayingHands();
        W(Pos[4], Pos[5], 0);
        W(Pos[6], Pos[7], 2);
        W(Pos[8], Pos[9], 1);
        W(Pos[10], Pos[0x0B], 9);
        W(0, 0x70, 5);
        FlipPageAndRetarget();
        Sway(4);
    } while (!done);
    for (m = 0xD7; m <= 0xD8; m++) {
        ShowMessage(m);
        DrainInput();
        do {
            W(0, 0, 6);
            W(0x78, 0x3A, 7);
            SwayingHands();
            W(0, 0x70, 5);
            DrawMessage();
            FlipPageAndRetarget();
            Sway(4);
        } while (!PollAbortKeyBackPage());
        if (AbortFlag)
            goto out;
    }
    ShowMessage(0xD9);                  /* the gate wanes */
    DrainInput();
    y = 0x3A;
    done = 0;
    while (!done) {
        done = y == 0x86;
        W(0, 0, 6);
        W(0x78, y, 7);
        SwayingHands();
        W(0, 0x70, 5);
        DrawMessage();
        FlipPageAndRetarget();
        Sway(4);
        if (PollAbortKeyBackPage())
            y = 0x85;
        if (AbortFlag)
            goto out;
        y++;
        if (y > 0x85)
            y = 0x86;
    }
    for (m = 0xDA; m <= 0xDB; m++) {
        ShowMessage(m);
        DrainInput();
        do {
            W(0, 0, 6);
            SwayingHands();
            W(0, 0x70, 5);
            DrawMessage();
            FlipPageAndRetarget();
            Sway(4);
        } while (!PollAbortKeyBackPage());
        if (AbortFlag)
            goto out;
    }
    DrainInput();
    for (i = 0; i < 10; i++) {
        W(0, 0, 6);
        SwayingHands();
        W(0, 0x70, 5);
        FlipPageAndRetarget();
        Sway(4);
        if (PollAbortKeyBackPage() || AbortFlag)
            break;
    }
out:
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_palette(PALETTE(0));
    AbortFlag = 0;
    MenuDrawn = 0;
    music_play(0);
}

/* ---- the main menu (MainMenu, text+0xaa8) ---- */

static u16 in_rect(const struct surf *r)
{
    return sg_mouse_x <= r->right && r->left <= sg_mouse_x && r->top <= sg_mouse_y && sg_mouse_y <= r->bottom;
}

/* Which line was chosen: 0 Introduction, 1 Create a Character, 2 Transfer
 * a Character, 3 Acknowledgements, 4 Journey Onward; 5 to leave. */
static s16 MainMenu(void)
{
    static const s16 tops[5] = { 0x57, 0x6C, 0x80, 0x95, 0xA9 };
    static const s16 bottoms[5] = { 0x6B, 0x7F, 0x94, 0xA8, 0xC1 };
    struct surf t, line;
    s16 chosen = 0, seen_x, seen_y, i;
    u16 key, on_line = 0, done = 0;

    sg_load(LIB_SCENE, "mainmenu.shp");
    sg_load(LIB_SECOND, "title.shp");
    music_play(1);                      /* "ultima", unless it plays already */
    sg_palette(PALETTE(5));
    if (!MenuDrawn) {
        t.base = WorkSurface.base;
        t.right = 0x13F; t.left = 0; t.top = 0; t.bottom = 0x3F;
        sg_draw(&t, 0x13, 0, LIB_SECOND, 0);            /* "Ultima VI" */
        ScreenSurface.base = sg_flip();
        sg_copy(&WorkSurface, &ScreenSurface);
        WorkSurface = ScreenSurface;
        t.base = ScreenSurface.base;
        t.right = 0x108; t.left = 0x3B; t.top = 0x2F; t.bottom = 0x4B;
        sg_draw(&t, 0x3B, 0x2F, LIB_SECOND, 1);         /* "The False Prophet" */
        t.base = WorkSurface.base;
        t.right = 0x12B; t.left = 0x31; t.top = 0x53; t.bottom = 0xC4;
        sg_draw(&t, 0x31, 0x53, LIB_SCENE, 0);          /* the five lines */
        ScreenSurface.base = sg_flip();
        MenuDrawn = 1;
    }
    AbortFlag = 0;
    WorkSurface.base = sg_other();
    sg_mouse_show();
    line.base = 0;
    line.right = 0x106;
    line.left = 0x3A;
    seen_x = sg_mouse_x + 1;
    seen_y = sg_mouse_y;
    while (!done) {
        sg_mouse_poll();
        if (seen_x != sg_mouse_x || seen_y != sg_mouse_y) {
            seen_y = sg_mouse_y;
            seen_x = sg_mouse_x;
            on_line = 0;
            for (i = 0; i < 5; i++) {
                line.top = tops[i];
                line.bottom = bottoms[i];
                if (in_rect(&line)) {
                    on_line = 1;
                    chosen = i;
                }
            }
        }
        if (sg_has_key()) {
            key = sg_get_key();
            if (key >= 'a' && key <= 'z')
                key -= 'a' - 'A';
            switch (key) {
            /* (The ST's menu looks for the MS-DOS game's two-part arrow
             * codes, which its own keyboard never makes, so its arrows do
             * nothing. Here they do what was meant; nothing shows which
             * line is chosen on the ST either.) */
            case 0x148: case 0x14B:
                if (chosen)
                    chosen--;
                break;
            case 0x14D: case 0x150:
                if (chosen != 4)
                    chosen++;
                break;
            case 0x0D: done = 1; break;
            case 0x11: chosen = 5; done = 1; break;     /* Control-Q */
            case 'A': chosen = 3; done = 1; break;
            case 'C': chosen = 1; done = 1; break;
            case 'I': chosen = 0; done = 1; break;
            case 'J': chosen = 4; done = 1; break;
            case 'T': chosen = 2; done = 1; break;
            /* (the menu plays any of the game's songs: 1 to 9, then 0,
             * minus and equals for the tenth to the twelfth) */
            case '1': case '2': case '3': case '4': case '5':
            case '6': case '7': case '8': case '9':
                music_play(key - '0');
                break;
            case '0': music_play(10); break;
            case '-': music_play(11); break;
            case '=': music_play(12); break;
            }
        }
        if ((sg_mouse_left || sg_mouse_right) && on_line)
            done = 1;
    }
    sg_mouse_hide();
    if (chosen != 3)                    /* (it plays on under the acknowledgements) */
        music_play(0);
    return chosen;
}

/* ---- making a character (text+0x2f28 to 0x461c, and 0x74d6) ---- */

static void base_to(const struct surf *from, struct surf *to)  /* (RECT_copyToAll, one at a time) */
{
    to->base = from->base;
}

/* "M" to "Male" and "F" to "Female", and each to the other (U.PRG text+
 * 0x71bc: called twice to spell out what was typed, once to change it). */
static void other_sex(void)
{
    if (NewCharSex[0] == 'F')
        strcpy(NewCharSex, "Male");
    else if (NewCharSex[0] == 'M')
        strcpy(NewCharSex, "Female");
}

/* AskNameAndSex, text+0x2f28. 0 if the player gave up. */
static u16 AskNameAndSex(void)
{
    struct surf box;
    s16 y0;
    u16 got;

    box.base = ScreenSurface.base;
    box.right = VellumRect.right;
    box.left = VellumRect.left;
    box.top = VellumRect.top;
    box.bottom = VellumRect.bottom;
    sg_fill(&box, 0x1E);
    TextWin.fg = 0;
    TextWin.bg = 0x1E;
    box.right -= 0x10;
    box.left += 0x10;
    box.top += 0x10;
    box.bottom -= 0x10;
    box.base = ScreenSurface.base;
    TextWin.rect = &box;
    tx_clear();
    TextWin.align = 2;
    tx_rewind();
    tx_add("By what name shalt thou be called?\n\n");
    tx_wrapped();
    base_to(&ScreenSurface, &box);
    y0 = TextWin.y;
    for (;;) {
        TextWin.x = TextWin.rect->left;
        TextWin.y = y0;
        tx_clear_to_bottom();
        TextWin.x = 0x35;
        if (!TXT_inputLine(NewCharName, 0x0D)) {
            TextWin.rect = &TextWinSurface;     /* (the ST leaves it pointing into its stack) */
            return 0;
        }
        TextWin.x = TextWin.rect->left;
        tx_clear_line();
        TextWin.align = 2;
        tx_rewind();
        tx_add(NewCharName);
        tx_add("\n\n");
        tx_wrapped();
        tx_rewind();
        tx_add("And art thou Male, or Female?\n\n");
        tx_wrapped();
        do {
            TextWin.x = 0x9D;
            tx_clear_line();
            got = TXT_inputLine(NewCharSex, 1);
            if (NewCharSex[0] >= 'a' && NewCharSex[0] <= 'z')
                NewCharSex[0] -= 'a' - 'A';
            if (NewCharSex[0] == 'M' || NewCharSex[0] == 'F')
                break;
        } while (got);
        if (got) {
            other_sex();
            other_sex();
            TextWin.rect = &TextWinSurface;
            return 1;
        }
    }
}

/* WaitKeyOrClick, text+0x9dc: one of the keys, or a click in the
 * rectangle that goes with one; which. */
static u16 WaitKeyOrClick(const struct surf *rects, const char *keys)
{
    u16 held = sg_mouse_left || sg_mouse_right, key, i;
    s16 on, chosen = -1;

    do {
        if (!sg_mouse_left && !sg_mouse_right)
            held = 0;
        if (sg_has_key()) {
            key = sg_get_key();
            if (key >= 'a' && key <= 'z')
                key -= 'a' - 'A';
            for (i = 0; keys[i]; i++)
                if ((u8)keys[i] == key)
                    return i;
        }
        sg_mouse_poll();
        on = -1;
        for (i = 0; keys[i]; i++) {
            if (sg_mouse_x <= rects[i].right && rects[i].left <= sg_mouse_x
                && rects[i].top <= sg_mouse_y && sg_mouse_y <= rects[i].bottom) {
                on = (s16)i;
                break;
            }
        }
        if ((sg_mouse_left || sg_mouse_right) && !held && on != -1)
            chosen = on;
    } while (chosen == -1);
    return (u16)chosen;
}

/* ConfirmCharacter, text+0x74d6 (as it is for a new character): the name,
 * a portrait, and four buttons: Sex, Portrait, Continue, Abort. 1 to go
 * on with this character, 0 to start again. */
static u16 ConfirmCharacter(void)
{
    static char keys[6] = { 'S', 'P', 'C', 'A', 0x1B, 0 };
    struct surf portrait;
    struct surf *r = CharScreenRect;
    s16 bottom;
    u16 i;
    char c;

    portrait.base = ScreenSurface.base;
    VellumRect.base = ScreenSurface.base;
    sg_mouse_hide();
    portrait.right = 0x102;
    portrait.left = 0xC3;
    portrait.top = 0x76;
    portrait.bottom = 0xAD;
    r[3].right = r[2].right = 0x123;
    r[3].left = r[2].left = 0x1E;
    r[2].top = 0x57;
    r[2].bottom = 99;
    r[3].top = 99;
    r[3].bottom = 0xAE;
    r[6].right = r[5].right = r[4].right = 0x97;
    r[4].left = 0x5E;
    r[5].left = 0x3E;
    r[6].left = 0x56;
    r[7].right = 0x97;
    r[7].left = 0x50;
    r[4].top = 0x70;
    r[5].top = 0x81;
    r[6].top = 0x92;
    r[4].bottom = 0x7F;
    r[5].bottom = 0x90;
    r[6].bottom = 0xA1;
    r[7].top = 0xA3;
    r[7].bottom = 0xB2;
    r[8].base = r[7].base;              /* (field by field: fcc has no r[8] = r[7]) */
    r[8].right = r[7].right;
    r[8].left = r[7].left;
    r[8].top = r[7].top;
    r[8].bottom = r[7].bottom;
    WorkSurface.base = ScreenSurface.base;
    for (i = 2; i <= 8; i++)
        base_to(&WorkSurface, r + i);
    sg_fill(&VellumRect, 0x1E);
    bottom = r[3].bottom;
    r[3].base = ScreenSurface.base;
    r[3].top -= 1;
    r[3].bottom = r[3].top;
    sg_fill(r + 3, 0x1E);
    TextWin.fg = 0;
    TextWin.bg = 0x1E;
    r[3].bottom = bottom;
    r[3].top += 1;
    TextWin.rect = r + 2;
    TextWin.x = r[2].left;
    TextWin.y = r[2].top + 2;
    TextWin.align = 2;
    tx_rewind();
    tx_add(NewCharName);
    tx_wrapped();
    sg_draw(&VellumRect, r[4].left, r[4].top, LIB_SCENE, 3);
    sg_draw(&VellumRect, r[5].left, r[5].top, LIB_SCENE, 0x12);
    sg_draw(&VellumRect, r[6].left, r[6].top, LIB_SCENE, 0x10);
    sg_draw(&VellumRect, r[7].left, r[7].top, LIB_SCENE, 4);
    for (i = 1; i <= 8; i++)
        base_to(&ScreenSurface, r + i);
    for (;;) {
        sg_mouse_hide();
        sg_fill(&portrait, 0x1E);
        NewCharPortrait = (NewCharSex[0] == 'F' ? 0 : 6) + PortraitBase;
        sg_draw(&portrait, portrait.left, portrait.top, LIB_SECOND, (u16)NewCharPortrait);
        sg_mouse_show();
        c = keys[WaitKeyOrClick(r + 4, keys) & 0xFF];
        if (c == 0x1B || c == 'A') {
            sg_mouse_hide();
            return 0;
        }
        if (c == 'C') {
            sg_mouse_hide();
            return 1;
        }
        if (c == 'P')
            PortraitBase = (PortraitBase + 1) % 6;
        else if (c == 'S')
            other_sex();
    }
}

/* ---- the gypsy (text+0x305a to 0x3d00) ---- */

/* The flask's liquid shimmers: every pixel of it is one of the colours
 * poured in, picked by a shift register of the program's own that
 * nothing else uses (LFSR_next, text+0xe574). */
static u32 lfsr = 0x075BCD15UL;

/* (LFSR_next: the register doubled, $1D872B41 turned over in it if a bit
 * fell out of the top or nothing is left; its upper half is the number.
 * asm/cine_intro.s cine_flask does it, twice a byte.) */

/* FlaskAddPotion, text+0x305a. */
static void FlaskAddPotion(s16 colour)
{
    s16 i, k;

    FlaskSurface.top -= 4;
    FlaskColours[FlaskCount++] = colour;
    for (k = 1; k <= FlaskCount; k++)
        for (i = 0; i < 0x10 / FlaskCount; i++)
            FlaskPattern[(i * k) & 15] = (u8)FlaskColours[k - 1];
}

/* FlaskDraw, text+0x30b6: the liquid made afresh in the background
 * memory, whole groups of eight pixels across (as the ST's bytes of a
 * bitplane are), and its rectangle copied to the page being drawn. */
static void FlaskDraw(void)
{
    struct surf made;
    u16 top = (u16)FlaskSurface.top, bottom = (u16)FlaskSurface.bottom;
    u16 first = (u16)FlaskSurface.left >> 3, last = (u16)FlaskSurface.right >> 3, k;

    made.base = BackgroundPtr;
    made.right = FlaskSurface.right;
    made.left = FlaskSurface.left;
    made.top = FlaskSurface.top;
    made.bottom = FlaskSurface.bottom;
    sg_writing(BackgroundPtr, FlaskSurface.top, FlaskSurface.bottom);
    if (bottom > GR_LINES - 1)
        bottom = GR_LINES - 1;
    if (top <= bottom && first <= last) {
        cine_flask(BackgroundPtr + top * GR_LINE_BYTES + (first << 2), (last - first + 1) << 2,
                   bottom - top + 1, FlaskPattern, &lfsr);
        /* (the ST takes about 2.8 sixtieths of a second for 1,024 pixels
         * of this, by its times with the flask small and large: 0.7 of a
         * 256th a pixel) */
        k = ((last - first + 1) << 1) * (bottom - top + 1);     /* a quarter of its pixels */
        sg_cost((k << 1) + (k >> 1) + (k >> 2));
    }
    FlaskSurface.base = ScreenSurface.base;
    sg_copy(&made, &FlaskSurface);
}

/* The liquid in a vial that is being tipped (U.PRG text+0x31ae): which
 * of four sets of pictures goes with the vial's picture. */
static void DrawVialLiquid(s16 vial, s16 shape, s16 x, s16 y)
{
    static s16 set;                     /* (the ST leaves it as it was for a picture it does not list) */
    s16 left, base;

    switch (shape) {
    case 9: case 0x11: set = 0; break;
    case 10: case 0x12: set = 1; break;
    case 0x0B: case 0x0C: case 0x0D: case 0x0E: set = 3; break;
    case 0x10: case 0x2E: set = 2; break;
    case 0x0F: case 0x25: return;
    }
    left = GypsyVialCount[vial] - 1;
    base = ShapeBase3;
    if (vial > 5 && set != 3)
        base = ShapeBase2;
    if (left >= 0 && left < 3) {
        WorkSurface.base = ScreenSurface.base;
        sg_draw(&WorkSurface,
                gypsy_vial_offset_x[vial] + gypsy_pour_x[set * 24 + left * 8 + vial] + x,
                GypsyOriginY + gypsy_pour_offset[set * 3 + left] + y,
                LIB_SCENE, (u16)(gypsy_pour_shape[set * 24 + left * 8 + vial] + base));
    }
}

/* GypsyDrawScene, text+0x32e6: the table with its eight vials and the
 * flask, one of them (vial) at step `step` of being lifted, tipped into
 * the flask and put back (0 and 16: at rest). `again` when the same step
 * is being drawn a second time: nothing is poured. 0 if the step has no
 * picture of its own for a vial as empty as this one. */
static u16 GypsyDrawScene(s16 vial, s16 step, s16 again)
{
    s16 x = 0, y = 0, shape = 0, s = step % 16, v, k, base;
    u16 skip = 0;

    WorkSurface.base = ScreenSurface.base;
    PourNow = 0;
    switch (s) {
    case 0:
        x = gypsy_anim_x[vial];
        y = 0x56;
        shape = gypsy_anim_shape[vial];
        break;
    case 1: case 0x0F:
        sg_draw(&WorkSurface, gypsy_anim_x[vial] + gypsy_vial_offset_x[vial] - 6, GypsyOriginY + 0x29,
                LIB_SCENE, (u16)(gypsy_shape_a[vial] + ShapeBase1));
        x = gypsy_anim_x[vial];
        y = 0x56;
        shape = gypsy_anim_shape[8 + vial];
        break;
    case 2: case 0x0E:
        sg_draw(&WorkSurface, gypsy_anim_x[vial] + gypsy_vial_offset_x[vial] - 6, GypsyOriginY + 0x29,
                LIB_SCENE, (u16)(gypsy_shape_b[vial] + ShapeBase1));
        x = gypsy_anim_x[vial];
        y = 0x31;
        shape = gypsy_anim_shape[8 + vial];
        break;
    case 3: case 0x0D:
        sg_draw(&WorkSurface, gypsy_anim_x[vial] + gypsy_vial_offset_x[vial] - 6, GypsyOriginY + 0x29,
                LIB_SCENE, (u16)(gypsy_shape_b[vial] + ShapeBase1));
        x = gypsy_anim_x[8 + vial];
        shape = gypsy_anim_shape[16 + vial];
        y = 0x2D;
        break;
    case 4: case 0x0C:
        sg_draw(&WorkSurface, gypsy_vial_x[vial], GypsyOriginY + 0x29, LIB_SCENE,
                (u16)(gypsy_shape_c[vial] + ShapeBase1));
        x = gypsy_anim_x[16 + vial];
        y = gypsy_anim_y[vial];
        shape = gypsy_anim_shape[24 + vial];
        break;
    case 5: case 0x0B:
        sg_draw(&WorkSurface, gypsy_vial_x[vial], GypsyOriginY + 0x29, LIB_SCENE,
                (u16)(gypsy_shape_c[vial] + ShapeBase1));
        x = gypsy_anim_x[24 + vial];
        y = gypsy_anim_y[8 + vial];
        shape = gypsy_anim_shape[32 + vial];
        if (s == 0x0B && !again)
            GypsyVialCount[vial]--;
        if (GypsyVialCount[vial] == 2 && s == 0x0B)
            skip = 1;
        if (GypsyVialCount[vial] == 3)
            PourNow = 1;
        break;
    case 6: case 0x0A:
        sg_draw(&WorkSurface, gypsy_vial_x[vial], GypsyOriginY + 0x29, LIB_SCENE,
                (u16)(gypsy_shape_c[vial] + ShapeBase1));
        x = gypsy_anim_x[32 + vial];
        y = gypsy_anim_y[16 + vial];
        shape = gypsy_anim_shape[40 + vial];
        if ((GypsyVialCount[vial] == 1 || GypsyVialCount[vial] == 2) && s == 0x0A)
            skip = 1;
        if (GypsyVialCount[vial] == 2)
            PourNow = 1;
        if (GypsyVialCount[vial] == 3)
            skip = 1;
        break;
    case 7: case 9:
        sg_draw(&WorkSurface, gypsy_vial_x[vial], GypsyOriginY + 0x29, LIB_SCENE,
                (u16)(gypsy_shape_c[vial] + ShapeBase1));
        x = gypsy_anim_x[40 + vial];
        y = gypsy_anim_y[24 + vial];
        shape = gypsy_anim_shape[48 + vial];
        if (GypsyVialCount[vial] == 1 && s == 9)
            skip = 1;
        if (GypsyVialCount[vial] == 2)
            skip = 1;
        if (GypsyVialCount[vial] == 3)
            skip = 1;
        break;
    case 8:
        sg_draw(&WorkSurface, gypsy_vial_x[vial], GypsyOriginY + 0x29, LIB_SCENE,
                (u16)(gypsy_shape_c[vial] + ShapeBase1));
        x = gypsy_anim_x[40 + vial];
        y = gypsy_anim_y[24 + vial];
        shape = gypsy_anim_shape[48 + vial];
        if (GypsyVialCount[vial] == 1)
            PourNow = 1;
        skip = GypsyVialCount[vial] == 2;
        if (GypsyVialCount[vial] == 3)
            skip = 1;
        break;
    }
    if (s > 3 && s < 0x0D)
        x -= gypsy_vial_offset_x[vial];
    if (skip)
        return 0;
    DrawVialLiquid(vial, shape, x, y);
    sg_draw(&WorkSurface, x + gypsy_vial_offset_x[vial], y + GypsyOriginY, LIB_SCENE,
            (u16)(shape + ShapeBase2));
    for (v = 0; v < 8; v++) {
        if (v == vial)
            continue;
        if (GypsyVialCount[v] > 0)
            sg_draw(&WorkSurface, gypsy_anim_x[v] + gypsy_vial_offset_x[v] + 3, GypsyOriginY + 0x61,
                    LIB_SCENE, (u16)(GypsyVialCount[v] - 3 + gypsy_level_offset[v] + ShapeBase3));
        sg_draw(&WorkSurface, gypsy_anim_x[v] + gypsy_vial_offset_x[v], GypsyOriginY + 0x56, LIB_SCENE,
                (u16)(gypsy_anim_shape[v] + ShapeBase2));
    }
    if (s < 9 && PourNow && !again) {
        FlaskAddPotion(gypsy_virtue_colour[vial]);
        FlaskFilled++;
    }
    if (FlaskFilled)
        FlaskDraw();
    sg_draw(&WorkSurface, 0x8E, GypsyOriginY + 0x4C, LIB_SCENE, (u16)(ShapeBase2 + 7));
    if (PourNow) {
        base = vial > 5 ? ShapeBase2 : ShapeBase3;
        k = 3 - GypsyVialCount[vial];
        if (k >= 0 && k < 3)
            sg_draw(&WorkSurface, gypsy_level_shape_b[k * 8 + vial], GypsyOriginY + gypsy_used_shape[k],
                    LIB_SCENE, (u16)(gypsy_level_shape_a[k * 8 + vial] + base));
    }
    return 1;
}

/* ShuffleWords, text+0x39ba. */
static void ShuffleWords(s16 *w, s16 n)
{
    s16 times, a, b, t;

    for (times = (s16)(sg_rand15() % (u16)(n * n)) + n; times != 0; times--) {
        a = (s16)(sg_rand15() % (u16)n);
        b = (s16)(sg_rand15() % (u16)n);
        t = w[a];
        w[a] = w[b];
        w[b] = t;
    }
}

/* GypsyGetChoice, text+0x3a1c: the message onto the kept scene, and the
 * scene drawn over and over until a key or a click: the key (in capitals),
 * 'A' or 'B' for a click on those letters, 1 for a click elsewhere. */
static s16 GypsyGetChoice(s16 with_mouse)
{
    struct surf a, b;
    s16 key = 0;
    u16 done = 0, first = 1;

    a.base = b.base = WorkSurface.base;
    a.right = 0x125; a.left = 0x116; a.top = 0xAE; a.bottom = 0xBC;
    b.right = 0x136; b.left = 0x127; b.top = 0xAE; b.bottom = 0xBC;
    WorkSurface.base = ScreenSurface.base;
    ClipSurface.base = ScreenSurface.base;
    ScreenSurface.base = GypsySurface.base;
    DrawMessage();
    ScreenSurface.base = ClipSurface.base;
    if (with_mouse)
        sg_mouse_show();
    while (!done) {
        WorkSurface.base = ScreenSurface.base;
        sg_copy(&GypsySurface, &ScreenSurface);
        sg_mouse_poll();
        GypsyDrawScene(0, 0, 1);
        sg_mouse_poll();
        sg_mouse_poll();
        if (with_mouse)
            sg_mouse_hide();
        ScreenSurface.base = sg_flip();
        if (with_mouse)
            sg_mouse_show();
        if (first) {
            first = 0;
            sg_copy(&WorkSurface, &ScreenSurface);
        }
        sg_mouse_poll();
        if (sg_mouse_left || sg_mouse_right) {
            while (sg_mouse_left || sg_mouse_right)
                sg_mouse_poll();
            if (in_rect(&a))
                key = 'A';
            else if (in_rect(&b))
                key = 'B';
            else
                key = 1;
            done = 1;
        }
        if (sg_has_key()) {
            key = (s16)sg_get_key();
            if (key >= 'a' && key <= 'z')
                key -= 'a' - 'A';
            done = 1;
        }
    }
    if (with_mouse)
        sg_mouse_hide();
    return key;
}

/* GypsyAskAB, text+0x3b6e: the letters A and B into the message's box,
 * and the answer: the virtue it stands for. */
static s16 GypsyAskAB(s16 question)
{
    s16 key;

    WorkSurface.base = ScreenSurface.base;
    sg_draw(&MsgSurface, 0x10F, 0x29, LIB_SCENE, (u16)(ShapeBase1 + 6));
    sg_draw(&MsgSurface, 0x120, 0x29, LIB_SCENE, (u16)(ShapeBase1 + 7));
    do {
        key = GypsyGetChoice(1) & 0xFF;
    } while (key != 'A' && key != 'B');
    if (question < 105 || question > 132)
        return 0;
    return key == 'A' ? gypsy_virtue_a[question - 105] : gypsy_virtue_b[question - 105];
}

/* ApplyVirtueBonus, text+0x3bf8: what the virtue adds, and its vial
 * lifted, poured into the flask and put back. */
static void ApplyVirtueBonus(s16 virtue)
{
    s16 step, k;

    NewCharStr += gypsy_str_bonus[virtue];
    NewCharDex += gypsy_dex_bonus[virtue];
    NewCharInt += gypsy_int_bonus[virtue];
    if (virtue == 7)
        NewCharKarma += 3;
    sg_mouse_poll();
    WorkSurface.base = ScreenSurface.base;
    ClipSurface.base = ScreenSurface.base;
    sg_copy(&GypsySurface, &ScreenSurface);
    ScreenSurface.base = GypsySurface.base;
    DrawMessage();
    ScreenSurface.base = ClipSurface.base;
    sg_mouse_poll();
    for (step = 0; step < 0x11; step++) {
        if (!GypsyDrawScene(virtue, step, 0))
            continue;
        sg_mouse_poll();
        sg_mouse_poll();
        ScreenSurface.base = sg_flip();
        sg_mouse_poll();
        for (k = 0; k < 2; k++) {
            WorkSurface.base = ScreenSurface.base;
            sg_copy(&GypsySurface, &ScreenSurface);
            sg_mouse_poll();
            GypsyDrawScene(virtue, step, 1);
            sg_mouse_poll();
            sg_mouse_poll();
            ScreenSurface.base = sg_flip();
            sg_mouse_poll();
        }
        WorkSurface.base = ScreenSurface.base;
        sg_copy(&GypsySurface, &ScreenSurface);
        sg_mouse_poll();
    }
}

/* StoreCharacterInSavegame, text+0x2db8: the new Avatar into the saved
 * game's OBJLIST (the ST's file as it is: its words are big-endian). 0
 * when done; 1 if the saved game has an Avatar made already (a game is in
 * progress), and then nothing is written. */
#define OBJLIST_MOST 0x2000
static u16 StoreCharacterInSavegame(void)
{
    static u8 *list;
    char path[40];
    u32 size;
    u16 i;
    int fd;

    if (!list)
        list = (u8 *)far_alloc((u32)OBJLIST_MOST);
    if (!list || pf_data_path("savegame\\objlist", path, sizeof path) != 0)
        return 1;
    fd = pf_open(path, PF_READ);
    if (fd < 0)
        return 1;
    size = pf_read(fd, list, (u32)OBJLIST_MOST);
    pf_close(fd);
    if (size < 0x1C73 || list[0x1C72] != 0)
        return 1;
    list[0x901] = (u8)NewCharStr;
    list[0xA01] = (u8)NewCharDex;
    list[0xB01] = (u8)NewCharInt;
    list[0x13F2] = (u8)(NewCharInt * 2);
    list[0x1C71] = NewCharSex[0] == 'F';
    list[0x1BF9] = NewCharKarma;
    for (i = 0; i < 14; i++)
        list[0xF00 + i] = (u8)NewCharName[i];
    list[0xC03] = (u8)(NewCharExp % 0x100);
    list[0xC02] = (u8)(NewCharExp / 0x100);
    if (NewCharHP > 0xFF)
        NewCharHP = 0xFF;
    list[0xE01] = (u8)NewCharHP;
    list[0xFF2] = (u8)NewCharLevel;
    list[0x1C72] = (u8)(NewCharPortrait + 1);
    fd = pf_open(path, PF_WRITE);
    if (fd < 0)
        return 1;
    pf_write(fd, list, size);
    pf_close(fd);
    return 0;
}

/* ---- a new game (the IIGS's own: the ST sends the player to its install
 * program) ---- */

/* The ST's program will not make a character when the saved game has an
 * Avatar already: "A game is already in progress. Please run the install
 * program to create a new game", and that only after the gypsy has asked
 * all her questions. There is no install program here. The volume has the
 * game's first saved game, with no Avatar, in DATA/NEWGAME (the Makefile
 * makes it from the ST disk's), and Create a Character asks at its start
 * whether to begin anew, and if so puts those files in place of the saved
 * game before the new Avatar is stored. */
#define COPY_MOST 0x8000UL
static u8 begin_anew;

static u16 game_in_progress(void)
{
    char path[40];
    u8 portrait = 0;
    int fd;

    if (pf_data_path("savegame\\objlist", path, sizeof path) != 0)
        return 0;
    fd = pf_open(path, PF_READ);
    if (fd < 0)
        return 0;
    if (pf_seek(fd, 0x1C72L, PF_SEEK_SET) != 0 || pf_read(fd, &portrait, 1UL) != 1)
        portrait = 0;
    pf_close(fd);
    return portrait != 0;
}

/* One file of DATA/NEWGAME over the one of that name in DATA/SAVEGAME. 0
 * if there is no such file. */
static u16 copy_new(const char *name, u8 *room)
{
    char from[40], to[40], st[24];
    u32 size;
    int fd;

    strcpy(st, "newgame\\");
    strcpy(st + 8, name);
    if (pf_data_path(st, from, sizeof from) != 0)
        return 0;
    strcpy(st, "savegame\\");
    strcpy(st + 9, name);
    if (pf_data_path(st, to, sizeof to) != 0)
        return 0;
    fd = pf_open(from, PF_READ);
    if (fd < 0)
        return 0;
    size = pf_read(fd, room, COPY_MOST);
    pf_close(fd);
    fd = pf_open(to, PF_WRITE);
    if (fd < 0)
        return 0;
    pf_write(fd, room, size);
    pf_close(fd);
    return 1;
}

static u16 have_new_game(void)
{
    char path[40];
    int fd;

    if (pf_data_path("newgame\\objlist", path, sizeof path) != 0)
        return 0;
    fd = pf_open(path, PF_READ);
    if (fd < 0)
        return 0;
    pf_close(fd);
    return 1;
}

static void new_saved_game(void)
{
    static char name[9] = "objblkaa";
    u8 *room = (u8 *)far_alloc(COPY_MOST);
    char a, b;

    if (!room)
        return;
    for (a = 'a'; a <= 'h'; a++) {
        for (b = 'a'; b <= 'i'; b++) {
            name[6] = a;
            name[7] = b;
            copy_new(name, room);
        }
    }
    copy_new("objlist", room);
}

/* "A game is already in progress. Begin a new one in its place?" on the
 * vellum. 1 for yes. */
static u16 AskBeginAnew(void)
{
    struct surf box;
    u16 key;

    box.base = ScreenSurface.base;
    box.right = VellumRect.right;
    box.left = VellumRect.left;
    box.top = VellumRect.top;
    box.bottom = VellumRect.bottom;
    sg_fill(&box, 0x1E);
    TextWin.fg = 0;
    TextWin.bg = 0x1E;
    box.right -= 0x10;
    box.left += 0x10;
    box.top += 0x10;
    box.bottom -= 0x10;
    TextWin.rect = &box;
    tx_clear();
    TextWin.align = 2;
    tx_rewind();
    tx_add("A game is already in progress.\n\nBegin a new one in its place? (Y/N)");
    tx_wrapped();
    do {
        key = sg_get_key();
        if (key >= 'a' && key <= 'z')
            key -= 'a' - 'A';
    } while (key != 'Y' && key != 'N' && key != 0x1B);
    TextWin.rect = &TextWinSurface;
    return key == 'Y';
}

static void wait_key(void)              /* do { } while (!PollKey()) */
{
    while (!PollKey())
        ;
}

/* The second half of CreateCharacter: a walk in the woods to the gypsy's
 * wagon, her eight vials and seven questions, the flask drunk, and the
 * character stored. 0 if it was. */
static u16 MeetTheGypsy(void)
{
    s16 x, i, q, v;
    u16 last, failed;

    sg_load(LIB_SCENE, "woods.shp");
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_palette(PALETTE(3));
    WorkSurface.base = ScreenSurface.base;
    sg_draw(&WorkSurface, 0, 0, LIB_SCENE, 0);
    ScreenSurface.base = sg_flip();
    MsgSurface.base = BackgroundPtr;
    ShowMessage(100);
    do {
        WorkSurface.base = ScreenSurface.base;
        sg_draw(&WorkSurface, 0, 0, LIB_SCENE, 0);
        DrawMessage();
        ScreenSurface.base = sg_flip();
    } while (!PollKey());
    x = 0;                              /* the path goes by, to the wagon */
    last = 0;
    while (!last) {
        last = x == 0xBF;
        WorkSurface.base = ScreenSurface.base;
        sg_draw(&WorkSurface, WorkSurface.left - x, 0, LIB_SCENE, 0);
        sg_draw(&WorkSurface, WorkSurface.left + 0x140 - x, 0, LIB_SCENE, 1);
        ScreenSurface.base = sg_flip();
        if (PollKey())
            x = 0xAF;
        x += 0x10;
        if (x > 0xBE)
            x = 0xBF;
    }
    for (i = 0x65; i <= 0x66; i++) {
        ShowMessage(i);
        do {
            WorkSurface.base = ScreenSurface.base;
            sg_draw(&WorkSurface, WorkSurface.left - 0xBF, 0, LIB_SCENE, 0);
            sg_draw(&WorkSurface, WorkSurface.left + 0x81, 0, LIB_SCENE, 1);
            DrawMessage();
            ScreenSurface.base = sg_flip();
        } while (!PollKey());
    }
    WorkSurface.base = ScreenSurface.base;
    sg_draw(&WorkSurface, WorkSurface.left - 0xBF, 0, LIB_SCENE, 0);
    sg_draw(&WorkSurface, WorkSurface.left + 0x81, 0, LIB_SCENE, 1);
    ScreenSurface.base = sg_flip();
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_fill(&ScreenSurface, 0);
    sg_palette(PALETTE(4));
    sg_load(LIB_SCENE, "gypsy.shp");
    WorkSurface.base = ScreenSurface.base;
    NewCharStr = NewCharDex = NewCharInt = 0x0F;
    for (i = 0; i < 8; i++) {
        QuestionOrder[i] = i;
        GypsyVialCount[i] = 3;
        FlaskPattern[i] = 0xFF;
    }
    FlaskFilled = 0;
    FlaskCount = 0;
    FlaskSurface.right = 0xAC;
    FlaskSurface.left = 0x93;
    FlaskSurface.top = FlaskSurface.bottom = GypsyOriginY + 0x7F;
    base_to(&WorkSurface, &FlaskSurface);
    sg_draw(&WorkSurface, 0, GypsyOriginY, LIB_SCENE, 0);
    full(&GypsySurface, GypsySurface.base);
    sg_copy(&ScreenSurface, &GypsySurface);
    GypsyDrawScene(0, 0, 1);
    ScreenSurface.base = sg_flip();
    ShowMessage(0x67);
    GypsyGetChoice(0);
    ShowMessage(0x68);
    GypsyGetChoice(0);
    /* Seven questions, each between two virtues: four between the eight
     * in a random order, two between the four chosen, one between the
     * two. Each answer pours its virtue's vial into the flask. */
    ShuffleWords(QuestionOrder, 8);
    for (i = 0; i < 4; i++) {
        q = gypsy_question_for_pair[QuestionOrder[i * 2] * 8 + QuestionOrder[i * 2 + 1]];
        ShowMessage(q);
        v = GypsyAskAB(q);
        ApplyVirtueBonus(v);
        QuestionOrder[i] = v;
    }
    ShuffleWords(QuestionOrder, 4);
    for (i = 0; i < 2; i++) {
        q = gypsy_question_for_pair[QuestionOrder[i * 2] * 8 + QuestionOrder[i * 2 + 1]];
        ShowMessage(q);
        v = GypsyAskAB(q);
        ApplyVirtueBonus(v);
        QuestionOrder[i] = v;
    }
    q = gypsy_question_for_pair[QuestionOrder[0] * 8 + QuestionOrder[1]];
    ShowMessage(q);
    v = GypsyAskAB(q);
    ApplyVirtueBonus(v);
    ShowMessage(0x85);
    GypsyGetChoice(0);
    sg_fill(&ScreenSurface, 0);         /* the flask, large */
    ScreenSurface.base = sg_flip();
    sg_palette(PALETTE(8));
    FlaskSurface.right = 0xCB;
    FlaskSurface.left = 0x74;
    FlaskSurface.top = 0x23;
    FlaskSurface.bottom = 0x7F;
    FlaskDraw();
    WorkSurface.base = ScreenSurface.base;
    sg_draw(&WorkSurface, 0, 0, LIB_SCENE, 0xC6);
    ShowMessage(0x86);
    ScreenSurface.base = sg_flip();
    do {
        WorkSurface.base = ScreenSurface.base;
        FlaskDraw();
        sg_draw(&WorkSurface, 0, 0, LIB_SCENE, 0xC6);
        DrawMessage();
        ScreenSurface.base = sg_flip();
    } while (!PollKey());
    FlaskDraw();
    WorkSurface.base = ScreenSurface.base;
    sg_draw(&WorkSurface, 0, 0, LIB_SCENE, 0xC6);
    ScreenSurface.base = sg_flip();
    sg_fade_out(PALETTE(8));
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    WorkSurface.base = ScreenSurface.base;
    sg_draw(&WorkSurface, 0, 0, LIB_SCENE, 199);        /* the shore of another world */
    ShowMessage(0x87);
    WorkSurface.base = ScreenSurface.base;
    DrawMessage();
    ScreenSurface.base = sg_flip();
    sg_palette(PALETTE(7));
    ShowMessage(0x88);
    wait_key();
    WorkSurface.base = ScreenSurface.base;
    sg_draw(&WorkSurface, 0, 0, LIB_SCENE, 199);
    DrawMessage();
    ScreenSurface.base = sg_flip();
    ShowMessage(0x89);
    wait_key();
    WorkSurface.base = ScreenSurface.base;
    sg_draw(&WorkSurface, 0, 0, LIB_SCENE, 199);
    DrawMessage();
    ScreenSurface.base = sg_flip();
    wait_key();
    WorkSurface.base = ScreenSurface.base;
    sg_draw(&WorkSurface, 0, 0, LIB_SCENE, 199);
    ScreenSurface.base = sg_flip();
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_fill(&ScreenSurface, 0);
    WorkSurface = ScreenSurface;
    sg_palette(PALETTE(0));
    NewCharExp = 0x172;
    NewCharHP = 0x5A;
    NewCharLevel = 3;
    MsgSurface.top = 0;
    MsgSurface.left = 0;
    MsgSurface.right = 0x13F;
    MsgSurface.bottom = 0x37;
    MsgSurface.base = BackgroundPtr;
    if (begin_anew)
        new_saved_game();
    failed = StoreCharacterInSavegame();
    if (failed) {                       /* "A game is already in progress..." */
        ShowMessage(0x3E6);
        DrawMessage();
        ScreenSurface.base = sg_flip();
        WorkSurface = ScreenSurface;
        wait_key();
        sg_fill(&WorkSurface, 0);
        ScreenSurface.base = sg_flip();
        WorkSurface = ScreenSurface;
        sg_fill(&WorkSurface, 0);
    }
    return failed;
}

/* CreateCharacter, text+0x3d00. 0 when a character has been made and
 * stored; 1 when the player gave up. */
static u16 CreateCharacter(void)
{
    struct surf saved;
    u16 gave_up = 0;

    WorkSurface.base = sg_other();
    sg_fill(&WorkSurface, 0);
    ScreenSurface.base = sg_swap();
    VellumRect.right = CharScreenRect[1].right = 0x124;
    VellumRect.left = CharScreenRect[1].left = 0x1C;
    VellumRect.top = CharScreenRect[1].top = 0x57;
    VellumRect.bottom = CharScreenRect[1].bottom = 0xBD;
    WorkSurface2 = ClipSurface;
    ClipSurface.base = ScreenSurface.base;
    WorkSurface.base = ScreenSurface.base;
    WorkSurface2.base = ScreenSurface.base;
    VellumRect.base = ScreenSurface.base;
    CharScreenRect[1].base = ScreenSurface.base;
    base_to(&WorkSurface, &WorkSurface2);
    MsgSurface.top = 0;
    MsgSurface.left = 0;
    MsgSurface.right = 0x13F;
    MsgSurface.bottom = 0x37;
    MsgSurface.base = ScreenSurface.base;
    saved.base = BackgroundPtr;         /* what the vellum covers, kept */
    saved.right = ClipSurface.right - ClipSurface.left;
    saved.left = 0;
    saved.top = 0;
    saved.bottom = ClipSurface.bottom - ClipSurface.top;
    sg_load(LIB_SCENE, "vellum1.shp");
    sg_load(LIB_SECOND, "montage.shp");
    sg_copy(&ClipSurface, &saved);
    ClipSurface.base = ScreenSurface.base;
    WorkSurface2.base = ScreenSurface.base;
    sg_fill(&ClipSurface, 0);
    sg_palette(PALETTE(6));
    sg_draw(&WorkSurface2, WorkSurface2.left, WorkSurface2.top, LIB_SCENE, 0);
    PortraitBase = 0;
    music_play(4);                      /* "create" */
    begin_anew = 0;                     /* (IIGS: "a new game", above) */
    if (game_in_progress() && have_new_game()) {
        if (AskBeginAnew())
            begin_anew = 1;
        else
            gave_up = 1;
    }
    while (!gave_up) {
        if (!AskNameAndSex()) {
            gave_up = 1;
            break;
        }
        if (ConfirmCharacter())
            break;
    }
    if (!gave_up) {
        gave_up = MeetTheGypsy();
        music_play(0);
        return gave_up;
    }
    ClipSurface.base = ScreenSurface.base;
    sg_fill(&ClipSurface, 0);
    sg_copy(&saved, &ClipSurface);
    ScreenSurface.base = sg_flip();
    music_play(0);
    MenuDrawn = 0;
    return 1;
}

/* ---- the acknowledgements (ShowCredits, text+0x4684) ---- */

/* A heading in one colour, and the colour for the names after it
 * (TXT_sprintf("%F...%P%F", 12, 0x3d)). */
static void heading(const char *words)
{
    TextWin.fg = 0x0C;
    tx_rewind();
    tx_add(words);
    tx_wrapped();
    TextWin.fg = 0x3D;
}

static void names(const char *a, const char *b, const char *c, const char *d)
{
    tx_rewind();
    tx_add(a);
    if (b) tx_add(b);
    if (c) tx_add(c);
    if (d) tx_add(d);
    tx_wrapped();
}

static void ShowCredits(void)
{
    struct surf title, saved, page;

    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_copy(&WorkSurface, &ScreenSurface);
    WorkSurface = ScreenSurface;
    title = ScreenSurface;
    MenuDrawn = 0;
    sg_palette(PALETTE(6));
    title.right = 0x124;
    title.left = 0x1C;
    title.top = 0x59;
    title.bottom = 0xBD;
    WorkSurface2 = ClipSurface;
    base_to(&WorkSurface, &WorkSurface2);
    sg_fill(&WorkSurface2, 0);
    saved.base = BackgroundPtr;         /* (the ST keeps it at the start of its picture memory) */
    saved.right = ClipSurface.right - ClipSurface.left;
    saved.left = 0;
    saved.top = 0;
    saved.bottom = ClipSurface.bottom - ClipSurface.top;
    sg_load(LIB_SECOND, "vellum1.shp");
    ClipSurface.base = sg_other();
    sg_copy(&ClipSurface, &saved);
    sg_fill(&ClipSurface, 0);
    WorkSurface2.base = sg_drawn();
    sg_draw(&WorkSurface2, WorkSurface2.left, WorkSurface2.top, LIB_SECOND, 0);
    TextWin.rect = &title;
    TextWin.fg = 0;
    TextWin.bg = 0x1E;
    TextWin.x = title.left;
    TextWin.y = title.top;
    TextWin.align = 2;
    names("Ultima VI\nA Lord British Production", 0, 0, 0);
    page = title;                       /* a rule under it */
    page.top = page.bottom = TextWin.y + 9;
    sg_fill(&page, 0);
    title.top = TextWin.y + 0x0E;
    page = title;
    page.base = ScreenSurface.base;
    TextWin.rect = &page;
    WorkSurface.base = ScreenSurface.base;
    tx_clear();
    TextWin.y += 1;
    heading("Produced by\n");
    names("Richard Garriott and Warren Spector\n\n", 0, 0, 0);
    heading("Executive Producer\n");
    names("Dallas Snell\n\n", 0, 0, 0);
    heading("Programming\n");
    names("Cheryl Chen    John Miles\n", "(Amiga & ST) Abersoft Ltd\n", 0, 0);
    ScreenSurface.base = sg_flip();
    sg_copy(&WorkSurface, &ScreenSurface);
    page.base = ScreenSurface.base;
    tx_clear();
    heading("\n\nWriting\n");
    names("Stephen Beeman    Dr. Cat    'Manda Dee\n", "Richard Garriott    Greg Malone\n",
          "John Miles    Herman Miller\n", "Todd Porter    Warren Spector\n");
    wait_key();
    ScreenSurface.base = sg_flip();
    page.base = ScreenSurface.base;
    tx_clear();
    heading("Art\n");
    names("Keith Berdak    Daniel Bourbonnais\n", "Jeff Dee    'Manda Dee\n",
          "Glen Johnson    Denis Loubet\n\n", 0);
    heading("Music\n");
    names("Ken Arnold    Iolo Fitzowen\n", "Herman Miller    Todd Porter\n",
          "(Amiga & ST) Matt Furniss\n", 0);
    wait_key();
    ScreenSurface.base = sg_flip();
    page.base = ScreenSurface.base;
    tx_clear();
    heading("Quality Assurance\n");
    names("Paul Malone    Mike Romero\n", "Marc Schaefgen    John Watson\n\n", 0, 0);
    heading("Additional Support\n");
    names("Michelle Caddel    Melanie Fleming\n", "Alan Gardner    Jeff Hillhouse\n",
          "Sherry Hunter    Steve Muchow\n", "Cheryl Neeld");
    wait_key();
    ClipSurface.base = ScreenSurface.base;
    ScreenSurface.base = sg_flip();
    wait_key();
    sg_fill(&ClipSurface, 0);
    sg_copy(&saved, &ClipSurface);
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    sg_fill(&ScreenSurface, 0);
    ScreenSurface.base = sg_flip();
    TextWin.rect = &TextWinSurface;     /* (the ST leaves it pointing into its stack) */
}

/* ---- the program (main, text+0x304) ---- */

void sg_script_over(void)
{
    intro_state = IN_READY;
    for (;;)
        ;
}

static u16 read_words(const char *name, u16 *out, u16 most)
{
    char path[32];
    u32 n = 0;
    int fd;

    if (pf_data_path(name, path, sizeof path) != 0)
        return 0;
    fd = pf_open(path, PF_READ);
    if (fd < 0)
        return 0;
    n = pf_read(fd, out, (u32)most * 2);
    pf_close(fd);
    return (u16)(n >> 1);
}

/* The game's program: "U6Game" where the introduction is the program that
 * is started (the release volume: this program is its "Ultima6"), else
 * "Ultima6" (the volume the tests use, where this program is "Intro"). */
static const char *game_program(void)
{
    return gs_beside("U6Game") ? "U6Game" : "Ultima6";
}

static void leave(u16 id, const char *next)
{
    if (sg_scripted())                  /* a test: this is as far as it goes */
        sg_script_over();
    if (next && gs_quit_into(next) != 0)
        dbg_log("no path to %s", next);
    music_shutdown();
    video_shutdown();
    mm_dispose_all(id);
    gs_screen_settle();                 /* (unless the game comes next) */
    intro_state = IN_DONE;
}

int main(void)
{
    u16 id = MM_AUX(mm_master_id(), 2);
    u16 n, err, quit = 0, paced, music;
    u32 ticks = 0;

    gs_screen_black();                  /* (the border, and the text screen when quitting into the game) */
    far_init(id);
    err = video_init(id);
    if (err) {
        gs_screen_settle();
        intro_error = err;
        intro_state = IN_DONE;
        return (int)err;
    }
    n = read_words("introtest", test, 2 + 5 * MAX_STEPS);
    paced = n >= 2 && (test[1] & 0x8000) != 0;   /* (a test that wants the ST's pace kept) */
    music = n < 2 || (test[1] & 0x4000) != 0;    /* (and one that wants the music played) */
    test[1] &= 0x3FFF;
    if (n >= 2 && test[1] && test[1] <= MAX_STEPS && n >= 2 + 5 * test[1]) {
        sg_seed((u32)test[0]);
        sg_script(test + 2, test[1]);
        dbg_log("the introduction: a test, seed $%04x, %u steps", test[0], test[1]);
    } else {
        mt_get_tick(&ticks);
        sg_seed(ticks & 0xFFFF);
        paced = 1;
        music = 1;
    }
    sg_pace(paced);
    if (music)
        music_init();
    if (!sg_init() || !sg_load(LIB_BLOCKS, "blocks.shp")) {
        dbg_log("the introduction's pages or pictures could not be had: $%04x", pf_last_error());
        intro_error = 0xE001;
        leave(id, 0);
        return (int)intro_error;
    }
    full(&ScreenSurface, sg_drawn());
    full(&WorkSurface, ScreenSurface.base);
    full(&TextWinSurface, ScreenSurface.base);
    BackgroundPtr = (u8 *)far_alloc((u32)GR_PAGE_BYTES);
    GypsySurface.base = (u8 *)far_alloc((u32)GR_PAGE_BYTES);
    TextWin.rect = &TextWinSurface;
    TextWin.font = tx_load_font();
    TextWin.fg = 0x0F;
    TextWin.bg = 0;
    TextWin.buf = TextWin.wr = text_buf;
    TextWin.align = 3;
    tx_use(&TextWin);
    for (n = 0; n < 56; n++)
        AnimFrameY[n] = anim_frame_y[n];
    if (!BackgroundPtr || !GypsySurface.base || !TextWin.font) {
        dbg_log("the introduction's font could not be had: $%04x", pf_last_error());
        intro_error = 0xE002;
        leave(id, 0);
        return (int)intro_error;
    }
    ClipSurface.base = ScreenSurface.base;
    ClipSurface.right = 0x12E;
    ClipSurface.left = 0x12;
    ClipSurface.top = 0x50;
    ClipSurface.bottom = 0xC5;
    sg_mouse_hide();
    MenuDrawn = 0;
    PlayIntroScenes();
    while (!quit) {
        switch (MainMenu()) {
        case 0:                         /* Introduction */
            PlayIntroOpening();
            IntroSeen = 1;
            break;
        case 1:                         /* Create a Character */
            if (CreateCharacter() == 0) {
                WorkSurface = ScreenSurface;
                if (!IntroSeen)
                    PlayIntroOpening();
                leave(id, game_program());
                return 0;
            }
            break;
        case 2:                         /* Transfer a Character: not on the IIGS */
            break;
        case 3:                         /* Acknowledgements */
            ShowCredits();
            break;
        case 4:                         /* Journey Onward */
            leave(id, game_program());
            return 0;
        default:
            quit = 1;
        }
    }
    leave(id, 0);
    return 0;
}
