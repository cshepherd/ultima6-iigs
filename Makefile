# Ultima VI for the Apple IIGS (GS/OS) - build driver.
#
#   make            the game: build/Ultima6 (S16, ExpressLoad), the volume
#                   build/ultima6.po, and build/sys.po (System 6 booting
#                   straight into the game, for tests)
#   make test       every test below but test-st
#   make test-host  the asset tools against the original files
#   make test-gsos  the toolchain/platform probe under GS/OS (headless MAME)
#   make test-game  the game under GS/OS: it starts from the saved game with
#                   no error, every tile draws alike in assembly, in C and
#                   on the host, it quits cleanly, and the party walks
#   make test-st    against the original: GAME.PRG runs in Hatari from the
#                   same random seed, and the IIGS's variables must equal
#                   the ST's at each start-up stage and after each key
#                   script of tests/play (needs hatari, m68k-elf binutils)
#   make shot       boot the game headless, write build/shot.png
#   make run        play it in a MAME window (tools/mame/run-mame.sh)
#   make function-map  refresh docs/function_map.csv from the decompilation
#   make clean
#
# Needs: fcc from FGX ($(FGX)), merlin32, cadius, MAME with Apple IIGS ROM 03
# (Ample's roms), a System 6 volume ($(GSOS_DISK)), and the original game
# files extracted from the Atari ST disks ($(GAME_DATA)). None of the game's
# data is in this repository. See README.md.

FGX       ?= $(HOME)/Desktop/work/fgx
GAME_DATA ?= $(HOME)/Desktop/work/ultimavi-decomp/extracted
DECOMP    ?= $(HOME)/Desktop/work/ultimavi-decomp
GSOS_DISK ?= $(HOME)/Desktop/work/ddiigs/assets/system6.hdv

# GR=c builds the C reference blitters instead of asm/gr_blit.s, in a tree
# of its own, so the two never mix.
GR        ?= asm
B         := build$(if $(filter c,$(GR)),/gr-c)
# Snapshots of the original game (tools/oracle/st_frame.py), shared by both
# trees: $(ORACLE) at its first idle moment, s1 and s2 at the start-up
# stages, s0 at the first idle moment again; the last three started from
# TEST_SEED, as the IIGS runs they are compared with are.
ORACLE    := build/oracle
TEST_SEED := 0x1235
PY        := python3 -I
CADIUS    := tools/cadius_strict.sh
FCC_BUILD := FGX=$(FGX) $(PY) tools/fcc/fccbuild.py
VOL       := ULTIMA6

# A recipe that fails leaves nothing behind to be taken for its result
# (a volume half filled, say).
.DELETE_ON_ERROR:

.PHONY: pc98 test-pc98 speech speech-volume speech-test-volume sfx-volume test-speech test-sfx music test-music all test test-host test-gsos test-game test-oracle test-data test-state test-play test-ending test-intro test-st shot run function-map release test-release release-shot clean
all: $(B)/Ultima6 $(B)/ultima6.po $(B)/sys.po

# ---- the original game files ------------------------------------------------

# Staged under their ProDOS names, hashes checked against the baseline.
$(B)/data/manifest.txt: tools/u6/game_files.py tests/fixtures/st_files.sha256
	$(PY) tools/u6/game_files.py stage $(GAME_DATA) $(B)/data --baseline tests/fixtures/st_files.sha256

# ---- shared pieces ----------------------------------------------------------

FCC_RT     := asm/crt0gs.s asm/gs_glue.s tools/fcc/fccbuild.py tools/fcc/fcc_omf.py \
              tools/fcc/fcc_engine.py $(FGX)/toolchain/fcc
PLATFORM_C := src/platform/gsos/gsos.c src/platform/gsos/gsfile.c \
              src/platform/iigs/pfile.c src/platform/iigs/tool.c
# The background music: NinjaTracker's player loaded and called ("the
# music", below, makes the player's file and the tunes).
MUSIC_C    := src/platform/iigs/bgmusic.c
MUSIC_ASM  := asm/bgmusic.s
HEADERS    := $(wildcard include/*.h src/engine/*.h src/platform/*/*.h)

# enum ID_<case> for a probe, from its cases header (fcc has no ##).
$(B)/gen/gs_ids.h: tests/gsos/gs_cases.h tests/common/case_ids.py tests/common/cases.py
	$(PY) tests/common/case_ids.py $< -o $@

# ---- converted assets --------------------------------------------------------

# What the IIGS reads instead of the ST's tile files (docs/TILE_FORMAT.md).
U6TOOLS := tools/u6/u6st.py
GSDATA  := $(B)/gsdata/TILES.GS\#060000 $(B)/gsdata/PAPER.GS\#060000 $(B)/gsdata/END.GS\#060000 \
           $(B)/gsdata/INTRO.SHP\#060000 $(B)/gsdata/NEWGAME/OBJLIST\#060000

$(B)/gsdata/TILES.GS\#060000: tools/u6/tiles.py $(U6TOOLS) $(B)/data/manifest.txt
	$(PY) tools/u6/tiles.py convert $(B)/data '$@'

# The page everything is drawn on, as screen memory (tools/u6/pixmap.py).
$(B)/gsdata/PAPER.GS\#060000: tools/u6/pixmap.py $(U6TOOLS) $(B)/data/manifest.txt
	$(PY) tools/u6/pixmap.py screen $(B)/data paper.bmp '$@'

# The ending's pictures (the ST's END.NEW) as the ending program reads them
# (tools/u6/shapes.py; the list says which shapes it draws at odd x), and
# its words, palette and number words out of END.PRG (tools/u6/endtext.py).
$(B)/gsdata/END.GS\#060000: tools/u6/shapes.py $(U6TOOLS) $(B)/data/manifest.txt
	$(PY) tools/u6/shapes.py gs $(B)/data END.NEW '$@' "1,2,3+,5,10,12,13"

$(B)/gen/end_text.h: tools/u6/endtext.py $(U6TOOLS)
	@mkdir -p $(@D)
	$(PY) tools/u6/endtext.py $(GAME_DATA) $@

# The introduction's pictures (the .NEW files of the ST's first disk): the
# shape libraries and the three whole-screen pictures, as the introduction
# program reads them (tools/u6/shapes.py shp, pic). ST name:name here
# (ProDOS has no "_"). One rule makes them all; the volume takes whatever
# is in the folder. And its words and palettes out of U.PRG.
INTRO_LIBS := TITLE:TITLE MAINMENU:MAINMENU BLOCKS:BLOCKS VELLUM1:VELLUM1 MONTAGE:MONTAGE WOODS:WOODS \
              GYPSY:GYPSY INTRO_1:INTRO1 INTRO_2:INTRO2 INTRO_3:INTRO3 INTRO:INTRO
INTRO_PICS := INTRO_1A:INTRO1A INTRO_1B:INTRO1B
$(B)/gsdata/INTRO.SHP\#060000: tools/u6/shapes.py $(U6TOOLS)
	@mkdir -p $(@D)
	@for p in $(INTRO_LIBS); do \
	    $(PY) tools/u6/shapes.py shp $(GAME_DATA) $${p%%:*}.NEW "$(B)/gsdata/$${p##*:}.SHP#060000" || exit 1; done
	@for p in $(INTRO_PICS); do \
	    $(PY) tools/u6/shapes.py pic $(GAME_DATA) $${p%%:*}.NEW "$(B)/gsdata/$${p##*:}.PIC#060000" || exit 1; done
	@$(PY) tools/u6/shapes.py overlay $(GAME_DATA) INTRO_2A.NEW "$(B)/gsdata/INTRO2A.OVL#060000"

# A saved game to begin a new game from: the ST disk's own, which is the
# game's first moment, with its Avatar taken out (OBJLIST $1C72: the
# portrait + 1, 0 for "none yet"). Create a Character puts it in place of
# a game in progress (src/intro/intro.c).
$(B)/gsdata/NEWGAME/OBJLIST\#060000: $(B)/data/manifest.txt Makefile
	@rm -rf $(@D) && mkdir -p $(@D)
	@cp $(B)/data/SAVEGAME/*\#060000 $(@D)/
	@$(PY) -c "import sys; p = sys.argv[1]; b = bytearray(open(p, 'rb').read()); b[0x1C72] = 0; open(p, 'wb').write(b)" '$@'

$(B)/gen/intro_text.h: tools/u6/introtext.py tools/u6/endtext.py $(U6TOOLS)
	@mkdir -p $(@D)
	$(PY) tools/u6/introtext.py $(GAME_DATA) $@

# The ST's table of pixmap colours, for src/engine/gr.c.
$(B)/gen/pixmap_tab.h: tools/u6/pixmap.py $(U6TOOLS)
	$(PY) tools/u6/pixmap.py header $@

# The game's mouse pointers, which are pictures inside the ST program
# itself, for src/engine/mouse.c.
$(B)/gen/pointer_tab.h: tools/u6/pointer.py
	$(PY) tools/u6/pointer.py header $(GAME_DATA) $@

# ---- the game ---------------------------------------------------------------

# src/game is the game itself, from the MS-DOS source (tools/u6/import_pc.py);
# src/engine and src/platform are what it stands on here.
GAME_C    := $(wildcard src/game/*.c) $(wildcard src/engine/*.c) src/platform/iigs/video.c \
             src/platform/iigs/dbglog.c $(MUSIC_C) src/platform/iigs/bgspeech.c src/platform/iigs/bgsfx.c src/platform/iigs/soundprefs.c $(PLATFORM_C)
GAME_ASM  := asm/gs_glue.s $(MUSIC_ASM) $(if $(filter c,$(GR)),,asm/gr_blit.s asm/objlist.s)
GAME_DEFS := $(if $(filter c,$(GR)),-DGR_C -DOBJ_C)
GAME_INC  := -Isrc/game -Isrc/engine -Isrc/platform/iigs -Iinclude
HEADERS   += $(wildcard src/game/*.h)

$(B)/Ultima6: $(GAME_C) $(GAME_ASM) $(HEADERS) $(FCC_RT) $(B)/gen/pixmap_tab.h $(B)/gen/pointer_tab.h
	@mkdir -p $(@D)
	$(FCC_BUILD) --express -o $@ --map $(B)/Ultima6.map --work $(B)/work \
	    $(GAME_DEFS) $(GAME_INC) -I$(B)/gen $(GAME_C) $(GAME_ASM)

# ---- the ending -------------------------------------------------------------

# The ST's END.PRG as a program of its own (src/ending), on what the ST's
# picture programs share (src/cine). The game quits into it.
ENDING_C   := src/ending/ending.c src/cine/cine.c src/cine/mvn.c src/engine/farmem.c src/engine/lzw.c \
              src/platform/iigs/video.c src/platform/iigs/dbglog.c $(MUSIC_C) $(PLATFORM_C)
ENDING_ASM := asm/gs_glue.s asm/cine_blit.s $(MUSIC_ASM)
HEADERS    += src/cine/cine.h

$(B)/Ending: $(ENDING_C) $(ENDING_ASM) $(HEADERS) $(FCC_RT) $(B)/gen/end_text.h
	@mkdir -p $(@D)
	$(FCC_BUILD) --express -o $@ --map $(B)/Ending.map --work $(B)/work-ending \
	    -DGR_C -Isrc/cine -Isrc/engine -Isrc/platform/iigs -Iinclude -I$(B)/gen $(ENDING_C) $(ENDING_ASM)

# ---- the introduction -----------------------------------------------------------

# The ST's U.PRG as a program of its own (src/intro), on src/cine/stage.c.
# It quits into the game.
INTRO_C   := src/intro/intro.c src/cine/stage.c src/cine/text.c src/cine/mvn.c src/engine/farmem.c \
             src/engine/lzw.c \
             src/platform/iigs/video.c src/platform/iigs/dbglog.c $(MUSIC_C) $(PLATFORM_C)
INTRO_ASM := asm/gs_glue.s asm/cine_blit.s asm/cine_intro.s $(MUSIC_ASM)
HEADERS   += src/cine/stage.h

# (make INTRO_DEFS=-DSTAGE_STATS, after touching src/cine/stage.c: a test's
# log then says, for each step of its script, what was drawn, drawn again,
# compared and given to the screen.)
$(B)/Intro: $(INTRO_C) $(INTRO_ASM) $(HEADERS) $(FCC_RT) $(B)/gen/intro_text.h $(B)/gen/pointer_tab.h
	@mkdir -p $(@D)
	$(FCC_BUILD) --express -o $@ --map $(B)/Intro.map --work $(B)/work-intro \
	    -DGR_C $(INTRO_DEFS) -Isrc/cine -Isrc/engine -Isrc/platform/iigs -Iinclude -I$(B)/gen $(INTRO_C) $(INTRO_ASM)

# The music's files for the volume, if there are tunes to make them from
# (MUSIC_SRC; "the music", below, makes them): DATA/NTPPLAYER and a
# DATA/NAME.NTP for each of the game's songs, under the names of the
# MS-DOS game's music files (src/platform/iigs/bgmusic.c). Without them
# the game is silent (`make MUSIC_SRC=none` for such a volume).
MUSIC_SRC ?= u6midi
SONGS     := U6-THEME:ULTIMA U6-BOOT:BOOTUP U6-INTRO:INTRO U6-CREAT:CREATE U6-FORES:FOREST \
             U6-HORNP:HORNPIPE U6-MELEE:ENGAGE U6-STONE:STONES U6-DUNG:DUNGEON U6-BRIT:BRIT \
             U6-GARG:GARGOYLE U6-END:END
GSMUSIC   := $(if $(wildcard $(MUSIC_SRC)/U6-THEME.MID),$(B)/gsmusic/NTPPLAYER\#060000)

$(B)/gsmusic/NTPPLAYER\#060000: $(foreach p,$(SONGS),$(B)/music/$(firstword $(subst :, ,$(p))).ntp) \
                                $(B)/music/SILENCE.ntp $(B)/music/ntpplayer
	@mkdir -p $(B)/gsmusic
	@for p in $(SONGS) SILENCE:SILENCE; do cp $(B)/music/$${p%%:*}.ntp "$(B)/gsmusic/$${p##*:}.NTP#060000" || exit 1; done
	cp $(B)/music/ntpplayer "$@"

# A tune of nothing, which the player plays while the speech needs it and
# the game wants no music (tools/music/silence.py).
$(B)/music/SILENCE.mod: tools/music/silence.py
	@mkdir -p $(@D)
	$(PY) tools/music/silence.py $@

# The volume as it would be installed: the programs beside their DATA folder.
$(B)/ultima6.po: $(B)/Ultima6 $(B)/Ending $(B)/Intro $(B)/data/manifest.txt $(GSDATA) $(GSMUSIC) tools/make_volume.sh
	tools/make_volume.sh $@ $(VOL) $(B)/data $(B)/Ultima6 $(B)/gsdata $(if $(GSMUSIC),$(B)/gsmusic)
	@mkdir -p $(B)/stage && cp $(B)/Ending $(B)/stage/U6End\#B30000 && cp $(B)/Intro $(B)/stage/Intro\#B30000
	$(CADIUS) ADDFILE $@ /$(VOL)/ $(B)/stage/U6End\#B30000 --quiet >/dev/null
	$(CADIUS) ADDFILE $@ /$(VOL)/ $(B)/stage/Intro\#B30000 --quiet >/dev/null

# ---- the PC-98 edition's look ------------------------------------------------
#
# The same game with the PC-98 edition's tiles and palette (tools/u6/pc98.py,
# from its disks' files, tools/u6/pc98disk.py): a volume of its own,
# ultima6-pc98.po, the program unchanged. The disks (PC98_SRC: their .hdm
# images) are not in the repository, nor is anything made from them.
# (Their names have spaces, which make's lists cannot hold: the folder is
# what the rule depends on, and the shell names the images.)
PC98_SRC   ?= pc98

$(B)/pc98/extracted.txt: $(PC98_SRC) tools/u6/pc98disk.py
	@ls "$(PC98_SRC)"/*.hdm >/dev/null 2>&1 || { echo "no PC-98 disk images in $(PC98_SRC)/"; exit 1; }
	@mkdir -p $(@D)
	$(PY) tools/u6/pc98disk.py extract "$(PC98_SRC)"/*.hdm --out $(@D) > $@

$(B)/gsdata-pc98/TILES.GS\#060000: tools/u6/tiles.py tools/u6/pc98.py $(U6TOOLS) $(B)/pc98/extracted.txt \
                                   $(B)/data/manifest.txt
	$(PY) tools/u6/tiles.py convert $(B)/data '$@' --pc98 $(B)/pc98

# Its pictures in the ST's files' forms, so the program reads them as ever:
# the frame (PAPER.GS), the spellbook's parchment and the portraits; and a
# file the ST's volume has not, the mouse pointers' colours (POINTERS.MAP).
PC98_PICS := PAPER.GS NEWMAGIC.BMP PORTRAIT.A PORTRAIT.B PORTRAIT.Z
PC98_NEW  := POINTERS.MAP

$(B)/gsdata-pc98/pictures.txt: tools/u6/pc98.py $(U6TOOLS) $(B)/pc98/extracted.txt
	$(PY) tools/u6/pc98.py pictures $(B)/pc98 $(@D)
	@ls $(@D) > $@

$(B)/ultima6-pc98.po: $(B)/ultima6.po $(B)/gsdata-pc98/TILES.GS\#060000 $(B)/gsdata-pc98/pictures.txt
	cp $(B)/ultima6.po $@
	@for f in TILES.GS $(PC98_PICS); do \
	    $(CADIUS) DELETEFILE $@ /$(VOL)/DATA/$$f --quiet >/dev/null || exit 1; done
	@for f in TILES.GS $(PC98_PICS) $(PC98_NEW); do \
	    $(CADIUS) ADDFILE $@ /$(VOL)/DATA/ "$(B)/gsdata-pc98/$$f#060000" --quiet >/dev/null || exit 1; done

pc98: $(B)/ultima6-pc98.po

# What the self-test must compute with those tiles, and the test: every tile
# drawn alike in assembly and in C, in every frame, and as the host draws it.
$(B)/expect/tiles-pc98.sums: tools/u6/tiles.py tools/u6/pc98.py $(U6TOOLS) $(B)/pc98/extracted.txt \
                             $(B)/data/manifest.txt
	$(PY) tools/u6/tiles.py sums $(B)/data $@ --pc98 $(B)/pc98

test-pc98: $(B)/sys.po $(B)/ultima6-pc98.po $(B)/expect/tiles-pc98.sums
	$(RUN) --data-volume $(B)/ultima6-pc98.po --stage 1 --selftest $(B)/expect/tiles-pc98.sums --quit \
	    --shot $(B)/shot-pc98.png

# For the ending's test: System 6 with the ending as its startup program.
$(B)/sys-ending.po: $(B)/Ending tools/gsos_image.sh
	tools/gsos_image.sh $(GSOS_DISK) $< $@

# And for the introduction's.
$(B)/sys-intro.po: $(B)/Intro tools/gsos_image.sh
	tools/gsos_image.sh $(GSOS_DISK) $< $@

# ---- the release image ---------------------------------------------------------
#
# build/release/ultima6.po: the volume above with the program's Finder icon
# (an ankh, drawn by tools/make_icon.py, in a resource fork that
# tools/gsos_rfork.py builds; and the volume's Icons/Desktop file, so the
# Finder shows it before the program has ever been launched), ultima6.hdv,
# the same bytes under the name a CFFA3000 takes for a hard disk, and
# VERSION.txt. It holds the game's data as converted from your own disks:
# it is yours to use, not to pass on. RELEASE_LOOK picks the game's look:
# pc98 (the default: the PC-98 edition's tiles, palette and pictures,
# ultima6-pc98.po above, so its disks must be in PC98_SRC) or st.
REL := $(B)/release
RELEASE_LOOK ?= pc98
ifeq ($(RELEASE_LOOK),pc98)
RELEASE_BASE := $(B)/ultima6-pc98.po
RELEASE_ART  := the Atari ST's, with the PC-98 edition's tiles, palette and pictures
else ifeq ($(RELEASE_LOOK),st)
RELEASE_BASE := $(B)/ultima6.po
RELEASE_ART  := the Atari ST's
else
$(error RELEASE_LOOK is pc98 or st, not "$(RELEASE_LOOK)")
endif
$(B)/gen/icon-32.bin: tools/make_icon.py
	@mkdir -p $(@D)
	$(PY) tools/make_icon.py $(B)/gen
$(B)/gen/icon-16.bin: $(B)/gen/icon-32.bin ;
$(B)/gen/Desktop.rfork: $(B)/gen/Ultima6.rfork ;
$(B)/gen/Ultima6.rfork: $(B)/gen/icon-32.bin $(B)/gen/icon-16.bin tools/gsos_rfork.py
	$(PY) tools/gsos_rfork.py --name ULTIMA6 --large $(B)/gen/icon-32.bin --small $(B)/gen/icon-16.bin \
	    -o $@ --desktop $(B)/gen/Desktop.rfork --path :$(VOL):Ultima6

# On the release volume the program one starts, "Ultima6" (with the icon),
# is the introduction, as the ST's loader starts U.PRG; the game is
# "U6Game" beside it, and the introduction quits into it
# (src/intro/intro.c game_program). The volume the tests use has the game
# as "Ultima6" and the introduction as "Intro". On both the ending is
# "U6End".
release: $(RELEASE_BASE) $(B)/Intro $(B)/gen/Ultima6.rfork $(B)/gen/Desktop.rfork
	@rm -rf $(REL) && mkdir -p $(REL)/stage
	cp $(RELEASE_BASE) $(REL)/ultima6.po
	$(CADIUS) DELETEFILE $(REL)/ultima6.po /$(VOL)/Ultima6 --quiet >/dev/null
	$(CADIUS) DELETEFILE $(REL)/ultima6.po /$(VOL)/Intro --quiet >/dev/null
	cp $(B)/Ultima6 $(REL)/stage/U6Game\#B30000
	$(CADIUS) ADDFILE $(REL)/ultima6.po /$(VOL)/ $(REL)/stage/U6Game\#B30000 --quiet >/dev/null
	cp $(B)/Intro $(REL)/stage/Ultima6\#B30000
	cp $(B)/gen/Ultima6.rfork $(REL)/stage/Ultima6\#B30000_ResourceFork.bin
	$(CADIUS) ADDFILE $(REL)/ultima6.po /$(VOL)/ $(REL)/stage/Ultima6\#B30000 --quiet >/dev/null
	$(CADIUS) CREATEFOLDER $(REL)/ultima6.po /$(VOL)/Icons --quiet >/dev/null
	: > $(REL)/stage/Desktop\#C90003
	cp $(B)/gen/Desktop.rfork $(REL)/stage/Desktop\#C90003_ResourceFork.bin
	$(CADIUS) ADDFILE $(REL)/ultima6.po /$(VOL)/Icons/ $(REL)/stage/Desktop\#C90003 --quiet >/dev/null
	@rm -rf $(REL)/stage
	cp $(REL)/ultima6.po $(REL)/ultima6.hdv
	@{ echo "Ultima VI for the Apple IIGS"; \
	   echo "version  $$(git describe --tags --always --dirty 2>/dev/null || echo 'not under version control')"; \
	   echo "built    $$(date -u +%Y-%m-%dT%H:%M:%SZ)"; \
	   echo "GS/OS:   open $(VOL), then Ultima6 (S16; System 6, 2 MB or more; 8 MHz or more advised)"; \
	   echo "ultima6.hdv is ultima6.po under the CFFA3000's hard-disk extension"; \
	   echo "look     $(RELEASE_LOOK)"; \
	   echo "The DATA folder is the game's, converted from the disks this was built from: $(RELEASE_ART)."; \
	   shasum -a 256 $(REL)/ultima6.po $(REL)/ultima6.hdv; } > $(REL)/VERSION.txt
	@cat $(REL)/VERSION.txt
	@$(CADIUS) CATALOG $(REL)/ultima6.po | grep -E "Ultima6|Desktop|Free :"

# The release volume's own arrangement tried: from the introduction into
# the game ("U6Game" there) by the keyboard.
test-release: release $(B)/sys-intro.po
	$(PY) tests/game/intro_chain.py --build $(B) --volume $(REL)/ultima6.po

# The release volume as the Finder shows it, to look at: build/release/finder.
release-shot: release
	$(PY) tools/finder_shot.py $(GSOS_DISK) $(REL)/ultima6.po $(REL)/finder

# For tests: System 6 with the game as its startup program, so GS/OS boots
# straight into it (it finds its data on /$(VOL), the second drive).
$(B)/sys.po: $(B)/Ultima6 tools/gsos_image.sh
	tools/gsos_image.sh $(GSOS_DISK) $< $@

# ---- the game's tests ---------------------------------------------------------

RUN := $(PY) tools/run_game.py --build $(B) --seed $(TEST_SEED)

# What the self-test's per-tile sums must be: the host's decoding of the ST
# files, with the tile remaps the game makes at start-up.
$(B)/expect/tiles.sums: tools/u6/tiles.py $(U6TOOLS) $(B)/data/manifest.txt
	@mkdir -p $(@D)
	$(PY) tools/u6/tiles.py sums $(B)/data $@

# 1. With the saved game loaded (stage 1, where the tile remaps are still
#    the start-up ones the sums assume): the tile self-test, a clean quit.
# 2. Play: three arrow keys, and the party is no longer where it started
#    (MapY 352 in the saved game).
# 3. The mouse: the pointer taken two cells south of the Avatar and the
#    button pressed there for two frames only (so it is the Event
#    Manager's queue that tells the game, not the button as it finds it),
#    and again the party has moved.
# No error may be recorded in any.
test-game: $(B)/sys.po $(B)/ultima6.po $(B)/expect/tiles.sums
	$(RUN) --stage 1 --selftest $(B)/expect/tiles.sums --quit --shot $(B)/shot-loaded.png
	$(RUN) --stage 0 --wait 12 --key "0:<down>" --key "14:<down>" --key "28:<right>" --after 14 \
	    --expect-not MapY=352 --shot $(B)/shot.png
	$(RUN) --zip --stage 0 --wait 3 --mouse "0:88,124:click=2" --mouse-frames 1500 --after 3 \
	    --expect-not MapY=352 --shot $(B)/shot-mouse.png
	$(PY) tests/game/failed_write.py --build $(B) --seed $(TEST_SEED)

# ---- the original game as the reference (needs hatari, m68k-elf binutils) -----

ORACLE_DEPS := tools/oracle/st_frame.py tools/oracle/run.s tests/fixtures/st_files.sha256
ST_CAPTURE  := $(PY) tools/oracle/st_frame.py capture --data $(GAME_DATA)

$(ORACLE)/st.ram: $(ORACLE_DEPS)
	$(ST_CAPTURE) $(ORACLE)
$(ORACLE)/s0/st.ram $(ORACLE)/s1/st.ram $(ORACLE)/s2/st.ram: $(ORACLE)/s%/st.ram: $(ORACLE_DEPS)
	$(ST_CAPTURE) $(ORACLE)/s$* --stage $* --seed $(TEST_SEED)

# The tile decoder against the ST's screen: the game's own view buffers, read
# from the snapshot and drawn by the host tools, are the ST's map window,
# pixel for pixel.
test-oracle: $(ORACLE)/st.ram $(B)/data/manifest.txt
	@mkdir -p $(B)/expect
	$(PY) tools/u6/scene.py render $(B)/data $(B)/expect/st-view.png --st-ram $(ORACLE) \
	    --raw $(B)/expect/st-view.raw
	$(PY) tools/oracle/st_frame.py compare $(ORACLE) --view $(B)/expect/st-view.raw
	$(PY) tools/oracle/st_frame.py shores $(ORACLE) --data $(B)/data

# The game's logic against the ST's: from the same seed, the variables in
# tools/oracle/state_vars.py are equal with the saved game loaded (stage 1)
# and ready for the first command (stage 2); at the first idle moment
# (stage 0) all but what idle animation changes, which depends on timing.
test-state: $(B)/sys.po $(B)/ultima6.po $(ORACLE)/s0/st.ram $(ORACLE)/s1/st.ram $(ORACLE)/s2/st.ram
	for n in 1 2; do \
	    $(RUN) --stage $$n --state $(B)/state$$n.json || exit 1; \
	    $(PY) tools/oracle/compare_state.py $(ORACLE)/s$$n $(B)/state$$n.json || exit 1; \
	done
	$(RUN) --stage 3 --wait 1 --state $(B)/state0.json
	$(PY) tools/oracle/compare_state.py $(ORACLE)/s0 $(B)/state0.json --idle

# And in play: each key script of tests/play/scripts.txt, on both.
# JOBS scripts at a time (each a Hatari run and then a MAME run); JOBS=1 for one after another.
JOBS ?= 4
test-play: $(B)/sys.po $(B)/ultima6.po
	$(PY) tools/oracle/play_test.py --all tests/play/scripts.txt --build $(B) --seed $(TEST_SEED) \
	    --jobs $(JOBS)

# The tables the game starts with: the ST program's own against the build's
# (the source is the MS-DOS game's, and its numbers need not be the ST's).
test-data: $(B)/Ultima6
	$(PY) tools/oracle/compare_data.py --build $(B) --decomp $(DECOMP) --extracted $(GAME_DATA)

# The ending against the ST's END.PRG, picture by picture: started by
# itself, with keys pressed at awkward moments, and reached through the game
# from the end of the quest.
test-ending: $(B)/sys.po $(B)/sys-ending.po $(B)/ultima6.po
	$(PY) tools/oracle/ending_test.py --build $(B)
	$(PY) tools/oracle/ending_test.py --build $(B) --days 1 --months 0 --years 0 \
	    --polls 3,7,2,40,5,1,9,60,4,4,30,2,2,80,1,6,3,12,1,1,1,1,1,1,1,1,1,1,1,1,2,2,2,2,2,2,2,2,2,2
	$(PY) tools/oracle/ending_test.py --build $(B) --through-game

# The introduction against the ST's U.PRG, picture by picture (the script:
# "at the n-th asking for a key, a picture, and this key"): the opening
# pictures and the menu; the acknowledgements; the three opening scenes
# from end to end; the introduction (its pictures in the dark are taken
# 450 askings after a fade: the ST's colours are a frame late there); the
# name, sex and portrait screens; and the whole
# of character creation, where the saved game each leaves must be the same
# too. The last two from a saved game with no Avatar (--fresh): with one,
# the ST refuses in the end and the IIGS asks at the start.
INTRO_TEST := $(PY) tools/oracle/intro_test.py --build $(B)
test-intro: $(B)/sys-intro.po $(B)/sys.po $(B)/ultima6.po
	$(INTRO_TEST) --name menu "3:esc 200:- 400:- 50:-"
	$(INTRO_TEST) --name logos "30:- 40:- 20:esc 100:- 7:j"
	$(INTRO_TEST) --name credits "1:esc 30:a 20:- 10:space 20:- 10:space 20:- 10:space 20:- 10:space 60:-"
	$(INTRO_TEST) --name scenes --seconds 3000 "30:- 60:- 20:- 45:space 20:space 30:space 20:- 30:- 10:space \
	    10:- 10:space 10:- 10:space 5:- 5:- 25:- 5:space 8:- 25:- 5:space 15:- 5:space 8:- 20:- 5:space 10:- \
	    30:- 20:space 8:- 15:- 5:space 8:- 15:- 5:space 8:- 5:space 8:- 5:space 20:- 20:- 25:- 20:- 20:- 5:space \
	    100:-"
	$(INTRO_TEST) --name arrival --seconds 3000 "1:esc 30:i 8:- 20:- 5:space 15:- 5:space 20:- 40:- 10:space \
	    15:- 5:space 15:- 5:space 10:- 5:space 20:- 20:- 30:- 5:space 12:- 5:space 12:- 5:space 15:- 40:- 5:space \
	    12:- 5:space 450:- 5:space 450:- 5:space 450:- 5:space 30:- 5:space 10:- 30:- 30:- 20:space 15:- 40:- \
	    10:space 12:- 5:space 30:- 60:- 10:space 12:- 5:space 60:-"
	$(INTRO_TEST) --name vellum --fresh "1:esc 30:c 25:B 3:o 3:b 45:- 5:return 30:m 20:- 10:p 10:s 10:- 5:a 30:esc 60:-"
	$(INTRO_TEST) --name gypsy --fresh "1:esc 30:c 25:B 3:o 3:b 5:return 30:m 20:c 12:- 8:a 6:- 14:- 20:a \
	    20:a 20:a 20:- 10:a 25:a 25:b 25:a 25:b 25:b 25:a 25:a 25:a 12:- 8:a 20:a 20:a 20:a"
	@# IIGS only: the same character made over a game in progress ("Begin a
	@# new one in its place?" y), which must leave the saved game the ST
	@# left from a fresh one; and from the introduction into the game by
	@# the real keyboard.
	$(INTRO_TEST) --name anew --iigs-only build/oracle/intro-gypsy/OBJLIST "1:esc 30:c 20:- 5:y 25:B 3:o \
	    3:b 5:return 30:m 20:c 12:- 8:a 6:- 14:- 20:a 20:a 20:a 20:- 10:a 25:a 25:b 25:a 25:b 25:b 25:a 25:a \
	    25:a 12:- 8:a 20:a 20:a 20:a"
	$(PY) tests/game/intro_chain.py --build $(B)

test-st: test-oracle test-data test-state test-play test-ending test-intro

# ---- music ------------------------------------------------------------------

# The game's tunes, from MIDI files of them (MUSIC_SRC: not in the
# repository, like the rest of the game's data) to modules and from those
# to NinjaTracker's NTP files, which its player plays on the IIGS's sound
# chip. tools/music/mid2mod.py makes the module and its instruments;
# NinjaForce's own converter (NTP_SRC, a NinjaTracker+ distribution; PHP)
# makes the NTP file and says in the .txt beside it what it did. Every
# instrument must fit the sound chip's memory as it is: nothing streamed.
# MUSIC_SF2: a SoundFont of the Roland MT-32, which the game's music was
# written for; the instruments are then cut from it (the first .sf2 in
# MUSIC_SRC, if there is one; `make MUSIC_SF2= music` for the made ones).
# MUSIC_RESERVE: bytes at the top of the sound chip's 64 KB that no tune's
# instruments may lie in ($$C000 up, a quarter of it): the game's, for
# sound effects and speech streamed through it or kept there. The player
# writes only where a tune's instruments are, so it stays as it is from
# tune to tune. $(B)/music/SUMMARY.txt has what each tune takes and
# leaves; the converter's own account of a tune is the .txt beside it.
MUSIC_SRC  ?= u6midi
MUSIC_SF2  ?= $(firstword $(wildcard $(MUSIC_SRC)/*.sf2))
MUSIC_RESERVE ?= 16384
NTP_SRC    ?= $(HOME)/Desktop/work/gs-mcp/data/examples/ninjatrackerplus
# The player's source (Merlin32): assembled as it is, to run at $$0F0000.
NTP_PLAYER_SRC ?= $(HOME)/Desktop/work/ddiigs/src/ninjatrackerp.s
MUSIC_TOOLS := tools/music/mid2mod.py tools/music/waves.py tools/music/midi.py tools/music/sampler.py \
               tools/music/sf2.py
TUNES      := $(patsubst $(MUSIC_SRC)/%.MID,%,$(wildcard $(MUSIC_SRC)/*.MID))

$(B)/music/%.mod: $(MUSIC_SRC)/%.MID $(MUSIC_TOOLS) $(MUSIC_SF2)
	@mkdir -p $(@D)
	$(PY) tools/music/mid2mod.py $< $@ $(if $(MUSIC_SF2),--sf2 "$(MUSIC_SF2)" --reserve $(MUSIC_RESERVE))

$(B)/music/%.ntp: $(B)/music/%.mod
	php -d error_reporting='E_ALL&~E_DEPRECATED' $(NTP_SRC)/ntpconverter.php $< STREAM_FORBIDDEN > $(B)/music/$*.txt \
	    || { cat $(B)/music/$*.txt; exit 1; }
	@grep -q "streamed=yes" $(B)/music/$*.txt && { echo "$*: an instrument is streamed"; exit 1; } || true

music: $(TUNES:%=$(B)/music/%.ntp)
	@$(PY) tools/music/ntpinfo.py $(B)/music $(B)/music/SUMMARY.txt --reserve $(MUSIC_RESERVE)

# The player, from its source, with the list of what in it depends on where
# it is loaded (tools/music/ntpreloc.py: copies of the source are assembled
# in a folder of the build's, since Merlin 32 writes beside what it
# assembles). This is DATA/NTPPLAYER.
$(B)/music/ntpplayer: $(NTP_PLAYER_SRC) tools/music/ntpreloc.py
	@mkdir -p $(B)/music/player
	$(PY) tools/music/ntpreloc.py $< $(B)/music/player $@

# A program that plays one of them with the player itself, for the test.
NTP_TEST_SRC := tests/music/ntp_main.c src/platform/iigs/dbglog.c $(MUSIC_C) $(PLATFORM_C) asm/gs_glue.s \
                $(MUSIC_ASM) tests/music/ntp_call.s

$(B)/music/ntptest: $(NTP_TEST_SRC) $(HEADERS) $(FCC_RT)
	@mkdir -p $(@D)
	$(FCC_BUILD) --express -o $@ --map $(B)/music/ntptest.map --work $(B)/music/work-ntp \
	    -Isrc/engine -Isrc/platform/iigs -Iinclude -I$(B)/gen $(NTP_TEST_SRC)

$(B)/music/sys-ntp.po: $(B)/music/ntptest tools/gsos_image.sh
	tools/gsos_image.sh $(GSOS_DISK) $< $@

# Every note of each MIDI file is in its module, at its pitch and time
# (tools/music/modplay.py --against); and two of the tunes are played on
# the IIGS in MAME by NinjaTracker's player and listened to: the same
# notes at the same times as the module (tests/music/ntp_test.py). Then
# the game itself, started with its music on: what the machine plays must
# be the songs the game says it chose (tests/music/game_music.py; with
# --program intro or ending it listens to those programs the same way).
test-music: music $(B)/music/sys-ntp.po $(B)/music/ntpplayer $(B)/ultima6.po $(B)/sys.po
	@for t in $(TUNES); do $(PY) tools/music/modplay.py $(B)/music/$$t.mod --against $(MUSIC_SRC)/$$t.MID \
	    | grep against || exit 1; done
	$(PY) tests/music/ntp_test.py --build $(B) --song U6-HORNP --seconds 30 --reserve $(MUSIC_RESERVE)
	$(PY) tests/music/ntp_test.py --build $(B) --song U6-THEME --seconds 40 --reserve $(MUSIC_RESERVE)
	$(PY) tests/music/game_music.py --build $(B)

shot: $(B)/sys.po $(B)/ultima6.po
	$(PY) tools/run_game.py --build $(B) --wait 25 --shot $(B)/shot.png

run: $(B)/sys.po $(B)/ultima6.po
	BUILD=$(B) tools/mame/run-mame.sh

# ---- speech (the FM Towns edition's) ----------------------------------------

# The host tools' findings (tools/speech/u6speech.py; docs/fmtowns-audit.md),
# from which the speech's volume below is made. FMTOWNS_SRC is the
# folder with the FM Towns disc in it, its .cue and .bin (git-ignored, like
# everything taken from it; a folder because the disc's name has spaces).
# build/speech: the list of every line of speech, both editions'
# conversations, and where each spoken line goes in the ST's scripts
# (speech-matches.json, unmatched.csv).
FMTOWNS_SRC ?= fmtowns
SPEECH_TOOLS := tools/speech/u6speech.py tools/speech/u6conv.py tools/speech/iso.py tools/u6/u6st.py

$(B)/speech/speech-samples.json: $(SPEECH_TOOLS)
	@test -d "$(FMTOWNS_SRC)" || { echo "no FM Towns disc: FMTOWNS_SRC (its folder)"; exit 1; }
	@mkdir -p $(@D)
	$(PY) tools/speech/u6speech.py extract-audio "$(FMTOWNS_SRC)" --out $(@D) --list-only

$(B)/speech/towns-dialogue.json: $(SPEECH_TOOLS)
	@test -d "$(FMTOWNS_SRC)" || { echo "no FM Towns disc: FMTOWNS_SRC (its folder)"; exit 1; }
	@mkdir -p $(@D)
	$(PY) tools/speech/u6speech.py dump-dialogue "$(FMTOWNS_SRC)" --edition towns --out $@

$(B)/speech/st-dialogue.json: $(SPEECH_TOOLS)
	@mkdir -p $(@D)
	$(PY) tools/speech/u6speech.py dump-dialogue $(GAME_DATA) --edition st --out $@

$(B)/speech/speech-matches.json: $(B)/speech/towns-dialogue.json $(B)/speech/st-dialogue.json \
                                 $(B)/speech/speech-samples.json
	$(PY) tools/speech/u6speech.py match $(B)/speech/towns-dialogue.json $(B)/speech/st-dialogue.json \
	    --out $@ --unmatched $(B)/speech/unmatched.csv --samples $(B)/speech/speech-samples.json

speech: $(B)/speech/speech-matches.json

# The speech's volume, U6SPEECH: an HFS volume (GS/OS reads it through its
# HFS FST) with a file of each speaking script's lines at 11,001 Hz, and
# SFX, the FM Towns' sound effects at that rate (tools/speech/u6speech.py
# pack, tools/speech/hfs.py), for a disk of its own beside the game's. The
# game finds it by name; without it, it is silent as before. The test's is
# the same for six characters only (and all the effects). U6SPEECH-SFX is
# the effects alone, about 1 MB, for a player who wants no voices: the same
# volume name, used instead of the whole (or, the same, delete or move the
# whole volume's Snnn files; keep SFX and INFO).
SPEECH_PACK := tools/speech/hfs.py $(SPEECH_TOOLS)
SPEECH_TEST_NPCS := 5 19 32 54 92 105

$(B)/speech/U6SPEECH.hdv: $(B)/speech/speech-matches.json $(SPEECH_PACK)
	$(PY) tools/speech/u6speech.py pack "$(FMTOWNS_SRC)" $< --out $@

$(B)/speech/U6SPEECH-TEST.hdv: $(B)/speech/speech-matches.json $(SPEECH_PACK)
	$(PY) tools/speech/u6speech.py pack "$(FMTOWNS_SRC)" $< --out $@ $(SPEECH_TEST_NPCS:%=--npc %)

$(B)/speech/U6SPEECH-SFX.hdv: $(B)/speech/speech-matches.json $(SPEECH_PACK)
	$(PY) tools/speech/u6speech.py pack "$(FMTOWNS_SRC)" $< --out $@ --no-voices

speech-volume: $(B)/speech/U6SPEECH.hdv
speech-test-volume: $(B)/speech/U6SPEECH-TEST.hdv
sfx-volume: $(B)/speech/U6SPEECH-SFX.hdv

# Two conversations in the game on the emulated IIGS, heard (tests/speech/
# game_speech.py): Lord British's greeting must be what the machine plays,
# and talk32's lines one after another, none over another.
test-speech: $(B)/speech/U6SPEECH-TEST.hdv $(B)/gsos/slot5.rtc $(B)/sys.po $(B)/ultima6.po
	$(PY) tests/speech/game_speech.py --build $(B)

# The sound effects in the game, heard (tests/speech/game_sfx.py): a spell's
# words and casting, a clock's ticks, a fountain looping past its length;
# the player's switches (Open-Apple-N, -S, -V) and the effects-only volume.
test-sfx: $(B)/speech/U6SPEECH-TEST.hdv $(B)/speech/U6SPEECH-SFX.hdv $(B)/gsos/slot5.rtc $(B)/sys.po $(B)/ultima6.po
	$(PY) tests/speech/game_sfx.py --build $(B)

# ---- GS/OS probe ------------------------------------------------------------

# Built twice: plain OMF (p) and with ~ExpressLoad (x). Each replaces the
# startup program of a copy of the System 6 volume, so GS/OS boots straight
# into it; the game's volume is the second drive.
GS_PROBE_SRC := tests/gsos/gs_main.c $(PLATFORM_C) asm/gs_glue.s tests/gsos/gs_fill.s

$(B)/gsos/gsprobe-p.omf $(B)/gsos/gsprobe-x.omf: $(B)/gsos/gsprobe-%.omf: $(GS_PROBE_SRC) \
        tests/gsos/gs_cases.h $(B)/gen/gs_ids.h $(HEADERS) $(FCC_RT)
	@mkdir -p $(@D)
	$(FCC_BUILD) $(if $(filter x,$*),--express) -o $@ --map $(B)/gsos/gsprobe-$*.map \
	    --work $(B)/gsos/probe-$* -Iinclude -I$(B)/gen $(GS_PROBE_SRC)

$(B)/gsos/gsprobe-%.po: $(B)/gsos/gsprobe-%.omf tools/gsos_image.sh
	tools/gsos_image.sh $(GSOS_DISK) $< $@

# The battery RAM the speech's test boots with: slot 5 set to "Your Card",
# by the IIGS's own Toolbox (tests/gsos/bram_main.c), for a second disk card
# there with the speech's volume (tools/mame/mamerun.py image3).
BRAM_SRC := tests/gsos/bram_main.c $(PLATFORM_C) asm/gs_glue.s

$(B)/gsos/bram.omf: $(BRAM_SRC) $(HEADERS) $(FCC_RT)
	@mkdir -p $(@D)
	$(FCC_BUILD) -o $@ --map $(B)/gsos/bram.map --work $(B)/gsos/bram-work -Iinclude -I$(B)/gen $(BRAM_SRC)

$(B)/gsos/bram.po: $(B)/gsos/bram.omf tools/gsos_image.sh
	tools/gsos_image.sh $(GSOS_DISK) $< $@

$(B)/gsos/slot5.rtc: $(B)/gsos/bram.po tools/mame/bram.py
	$(PY) tools/mame/bram.py $(B)/gsos/bram.po $(B)/gsos/bram.map $@

$(B)/gsos/data.po: $(B)/data/manifest.txt tools/make_volume.sh
	@mkdir -p $(@D)
	tools/make_volume.sh $@ $(VOL) $(B)/data

test-gsos: $(B)/gsos/gsprobe-p.po $(B)/gsos/gsprobe-x.po $(B)/gsos/data.po
	for v in p x; do \
	    $(PY) tests/gsos/check_gsos.py --image $(B)/gsos/gsprobe-$$v.po --map $(B)/gsos/gsprobe-$$v.map \
	        --image2 $(B)/gsos/data.po --cases tests/gsos/gs_cases.h --magic 0x6500 || exit 1; \
	done

# The asset tools against the original files: the decoded tiles must match
# the recorded checksums (tests/fixtures/tiles.crc).
test-host: $(B)/data/manifest.txt
	$(PY) tools/u6/tiles.py crc $(B)/data | cmp - tests/fixtures/tiles.crc
	$(PY) tests/host/test_tiles.py $(B)/data
	$(PY) tests/host/test_pc98.py
	$(PY) tools/check_game_source.py
	$(PY) tests/speech/test_speech_tools.py

test: test-host test-gsos test-game

# The migration tracker: every GAME.PRG function, its MS-DOS counterpart and
# where the IIGS source has it. Regenerate after porting something.
function-map:
	$(PY) tools/u6/function_map.py $(DECOMP)

clean:
	rm -rf build
