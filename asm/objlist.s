;==============================================================================
; objlist.s - the game's walks along its object list, in assembly.
;
; The game keeps every object in one linked list sorted by place (Link),
; and finds what is at a place, or in a rectangle, by walking it
; (src/game/seg_1184.c). fcc's code for those walks was a quarter of the
; time of a step or a combat turn, so the ones here replace their C. The C
; stays in the source beside each (under #ifdef OBJ_C; make GR=c builds
; with it), and is what these must do, to the last side effect: the
; comparison with the ST (make test-st) is run with these.
;
; Calling convention: asm/gr_blit.s. The far tables, through long pointers
; in direct page cells of ours:
;   ObjStatus[n]   a byte: & $18 is 0 for an object lying on the map
;   ObjPos[n]      4 bytes here (3 and a pad): x = w0 & $3FF,
;                  y = (w1 >> 2) & $3FF, z = w1 >> 12, w1 the word at +1
;   Link[n]        a word: the next object, negative at the end
;==============================================================================

                MX      %00

OL_STAT         EQU     $30                     ; -> ObjStatus
OL_POS          EQU     $34                     ; -> ObjPos
OL_LINK         EQU     $38                     ; -> Link
OL_CUR          EQU     $3C                     ; the object looked at
OL_X            EQU     $3E
OL_Y            EQU     $40
OL_W            EQU     $42
OL_FOUND        EQU     $44

; The three pointers into direct page.
ol_pointers     LDA     ObjStatus
                STA     OL_STAT
                LDA     ObjStatus+2
                STA     OL_STAT+2
                LDA     ObjPos
                STA     OL_POS
                LDA     ObjPos+2
                STA     OL_POS+2
                LDA     Link
                STA     OL_LINK
                LDA     Link+2
                STA     OL_LINK+2
                RTS

; int GetMonsterClass(int objType)         (seg_2E2D.c)
;
; The index of objType in D_3522_0000, a list of words ended by 0; -1 if it
; is not there.
                FGX2_EXPORT GetMonsterClass
GetMonsterClass LDX     #0
:mc_next           LDA:    D_3522_0000,X
                BEQ     :mc_none
                CMP     4,S
                BEQ     :mc_found
                INX
                INX
                BRA     :mc_next
:mc_found          TXA
                LSR
                RTL
:mc_none           LDA     #$FFFF
                RTL

; int NextArea(void)                       (seg_1184.c)
;
; The next object, from D_0703 up to but not D_0705, that lies on the map
; inside the rectangle D_BDCE (x and y taken & D_05CA) on level D_BDD8; -1
; when there is none. D_0703 is left at the object after the one returned,
; and both are set to -1 once D_0703 has reached D_0705.
                FGX2_EXPORT NextArea
NextArea        LDA     D_0703
                BPL     :na_go
                LDA     #$FFFF
                RTL
:na_go             STA     OL_CUR
                JSR     ol_pointers
                LDA     #$FFFF
                STA     OL_FOUND
:na_loop           LDA     OL_CUR
                CMP     D_0705
                BEQ     :na_done
                TAY
                BMI     :na_done
                LDA     [OL_STAT],Y
                AND     #$0018
                BNE     :na_next
                TYA
                ASL
                ASL
                TAY
                LDA     [OL_POS],Y
                AND     #$03FF
                AND     D_05CA
                STA     OL_X
                SEC                             ; x >= D_BDCE[0]
                SBC     D_BDCE
                BVC     :na_x0
                EOR     #$8000
:na_x0             BMI     :na_next
                LDA     D_BDCE+4                ; x <= D_BDCE[2]
                SEC
                SBC     OL_X
                BVC     :na_x1
                EOR     #$8000
:na_x1             BMI     :na_next
                INY
                LDA     [OL_POS],Y
                STA     OL_W
                LSR
                LSR
                AND     #$03FF
                AND     D_05CA
                STA     OL_Y
                SEC                             ; y >= D_BDCE[1]
                SBC     D_BDCE+2
                BVC     :na_y0
                EOR     #$8000
:na_y0             BMI     :na_next
                LDA     D_BDCE+6                ; y <= D_BDCE[3]
                SEC
                SBC     OL_Y
                BVC     :na_y1
                EOR     #$8000
:na_y1             BMI     :na_next
                LDA     OL_W                    ; z == D_BDD8
                XBA
                LSR
                LSR
                LSR
                LSR
                AND     #$000F
                CMP     D_BDD8
                BNE     :na_next
                LDA     OL_CUR
                STA     OL_FOUND
:na_next           LDA     OL_CUR                  ; on to Link[cur], found or not
                ASL
                TAY
                LDA     [OL_LINK],Y
                STA     OL_CUR
                LDA     OL_FOUND
                BMI     :na_loop
:na_done           LDA     OL_CUR
                STA     D_0703
                CMP     D_0705
                BNE     :na_out
                LDA     #$FFFF
                STA     D_0703
                STA     D_0705
:na_out            LDA     OL_FOUND
                RTL

; int C_1184_02FA(int x, int y, int bp06)  (seg_1184.c)
;
; Where in the list the place (x, y) of the level in memory begins. This is
; the usual case only: the place is inside the 40 x 40 area whose cells
; MapObjPtr indexes. With bp06 0: the cell's first object, or the first
; object of the next cell that has one (MapObjPtr's last word if none).
; A place outside the area goes to the C (C_1184_02FA_c), which takes the
; same arguments.
                FGX2_EXPORT C_1184_02FA
C_1184_02FA     LDA     4,S                     ; (x - AreaX) & $3FF
                SEC
                SBC     AreaX
                AND     #$03FF
                CMP     #40
                BCS     :fa_c
                STA     OL_X
                LDA     6,S                     ; (y - AreaY) & $3FF
                SEC
                SBC     AreaY
                AND     #$03FF
                CMP     #40
                BCS     :fa_c
                ASL                             ; 2 * (40 * y + x)
                ASL
                ASL
                ASL
                STA     OL_Y                    ; 16 y
                ASL
                ASL                             ; 64 y
                CLC
                ADC     OL_Y                    ; 80 y
                CLC
                ADC     OL_X
                CLC
                ADC     OL_X
                TAX
                LDA     8,S                     ; bp06
                BNE     :fa_before
                LDA:    MapObjPtr,X
                BPL     :fa_out
:fa_scan           CPX     #$063F*2                ; j < $63F, and the cell empty
                BCS     :fa_last
                LDA:    MapObjPtr,X
                CMP     #$FFFF
                BNE     :fa_out
                INX
                INX
                BRA     :fa_scan
:fa_last           LDA:    MapObjPtr,X
:fa_out            RTL
:fa_c              FGX2_FARJUMP C_1184_02FA_c

; bp06 not 0: the object to put one at (x, y) after. From the last object
; of the nearest cell before this one that has any ($100, the list's head,
; if none), along the list up to the first object of the next cell that
; has one, stopping before the first object lying on the map at or past
; (x, y) in reading order.
:fa_before         STX     OL_W                    ; 2 j
                JSR     ol_pointers
                LDX     OL_W
:fa_back           DEX                             ; i = j - 1 down to 0
                DEX
                BMI     :fa_head
                LDA:    MapObjPtr,X
                CMP     #$FFFF
                BEQ     :fa_back
                BRA     :fa_from
:fa_head           LDA     #$0100
:fa_from           STA     OL_CUR                  ; i
                LDX     OL_W
:fa_fwd            CPX     #$063F*2
                BCS     :fa_to
                LDA:    MapObjPtr,X
                CMP     #$FFFF
                BNE     :fa_to
                INX
                INX
                BRA     :fa_fwd
:fa_to             LDA:    MapObjPtr,X
                STA     OL_FOUND                ; j: where to stop
:fa_walk           LDA     OL_CUR
                ASL
                TAY
                LDA     [OL_LINK],Y             ; bp_08 = Link[i]
                BMI     :fa_done
                CMP     OL_FOUND
                BEQ     :fa_done
                STA     OL_X                    ; bp_08
                TAY
                LDA     [OL_STAT],Y
                AND     #$0018
                BNE     :fa_step
                TYA
                ASL
                ASL
                TAY
                INY
                LDA     [OL_POS],Y
                LSR
                LSR
                AND     #$03FF
                SEC                             ; its y against y
                SBC     6,S
                BEQ     :fa_samey
                BPL     :fa_done                ; past: stop
                BRA     :fa_step
:fa_samey          DEY
                LDA     [OL_POS],Y
                AND     #$03FF
                SEC
                SBC     4,S
                BPL     :fa_done                ; at or past x: stop
:fa_step           LDA     OL_X
                STA     OL_CUR
                BRA     :fa_walk
:fa_done           LDA     OL_CUR
                RTL

; void C_1184_2ECC(void)                   (seg_1184.c)
;
; MapObjPtr afresh: -1 in every cell, then, along the whole list, each
; object lying on the map inside the area (whatever its level) into its
; cell if the cell is still empty.
                FGX2_EXPORT C_1184_2ECC
C_1184_2ECC     JSR     ol_pointers
                LDA     #$FFFF
                LDX     #3198
:mp_fill           STA:    MapObjPtr,X
                DEX
                DEX
                BPL     :mp_fill
                LDY     #$0100*2                ; the list starts at Link[$100]
                LDA     [OL_LINK],Y
:mp_loop           BMI     :mp_out
                STA     OL_CUR
                TAY
                LDA     [OL_STAT],Y
                AND     #$0018
                BNE     :mp_next
                TYA
                ASL
                ASL
                TAY
                LDA     [OL_POS],Y
                SEC
                SBC     AreaX
                AND     #$03FF
                CMP     #40
                BCS     :mp_next
                STA     OL_X
                INY
                LDA     [OL_POS],Y
                LSR
                LSR
                AND     #$03FF
                SEC
                SBC     AreaY
                AND     #$03FF
                CMP     #40
                BCS     :mp_next
                ASL
                ASL
                ASL
                ASL
                STA     OL_Y
                ASL
                ASL
                CLC
                ADC     OL_Y
                CLC
                ADC     OL_X
                CLC
                ADC     OL_X
                TAX
                LDA:    MapObjPtr,X
                CMP     #$FFFF
                BNE     :mp_next
                LDA     OL_CUR
                STA:    MapObjPtr,X
:mp_next           LDA     OL_CUR
                ASL
                TAY
                LDA     [OL_LINK],Y
                BRA     :mp_loop
:mp_out            RTL

; int look_find(char *table, int tile)     (GetTileString, seg_1184.c)
;
; table is LOOK.LZD unpacked: entries of a word, a tile number, and a text
; ended by 0, in rising order. The offset in it of the text of the first
; entry whose number is not below tile. (The C walks it a character at a
; time; a name late in the table took a fiftieth of a second.)
LK_P            EQU     $48

                FGX2_EXPORT look_find
look_find       LDA     4,S
                STA     LK_P
                LDA     6,S
                STA     LK_P+2
                LDY     #0
:lk_entry       LDA     [LK_P],Y
                INY
                INY
                SEC                             ; number < tile (signed): on
                SBC     8,S
                BVC     :lk_cmp
                EOR     #$8000
:lk_cmp         BPL     :lk_found
                SEP     #$20
                MX      %10
:lk_skip        LDA     [LK_P],Y
                INY
                CMP     #0
                BNE     :lk_skip
                REP     #$20
                MX      %00
                BRA     :lk_entry
:lk_found       TYA
                RTL

; int npc_next(int i)                      (C_1E0F_4E0A, seg_1E0F.c)
;
; The first of the 256 actors, from i on, that could take a turn now, $100
; if none: it exists (ObjShapeType), its mode is not AI_MOTIONLESS (0), it
; is not paralyzed (NPCStatus & 2) or dead (& $10), nor asleep (& 4) unless
; on a schedule (mode $80), has movement points left (MovePts, a signed
; byte, > 0), lies on the map and is on level MapZ. The game looks for one
; again after every turn any actor takes.
NP_MODE         EQU     $4C                     ; -> NPCMode
NP_TYPE         EQU     $50                     ; -> ObjShapeType

                FGX2_EXPORT npc_next
npc_next        JSR     ol_pointers
                LDA     NPCMode
                STA     NP_MODE
                LDA     NPCMode+2
                STA     NP_MODE+2
                LDA     ObjShapeType
                STA     NP_TYPE
                LDA     ObjShapeType+2
                STA     NP_TYPE+2
                LDA     4,S
                TAX
:np_loop        CPX     #$0100
                BCS     :np_out
                TXA
                ASL
                TAY
                LDA     [NP_TYPE],Y
                BEQ     :np_next
                TXY
                LDA     [NP_MODE],Y
                AND     #$00FF
                BEQ     :np_next
                STA     OL_W
                LDA:    NPCStatus,X
                BIT     #$0012
                BNE     :np_next
                BIT     #$0004
                BEQ     :np_awake
                LDA     OL_W
                CMP     #$0080
                BNE     :np_next
:np_awake       LDA:    MovePts,X
                AND     #$00FF
                BEQ     :np_next
                CMP     #$0080
                BCS     :np_next
                LDA     [OL_STAT],Y
                AND     #$0018
                BNE     :np_next
                TXA
                ASL
                ASL
                TAY
                INY
                LDA     [OL_POS],Y
                XBA
                LSR
                LSR
                LSR
                LSR
                AND     #$000F
                CMP     MapZ
                BNE     :np_next
:np_out         TXA
                RTL
:np_next        INX
                BRA     :np_loop

;==============================================================================
; void C_1100_0131(int x, int y, int dist, int bp06)      (seg_1100.c)
;
; What can be seen, or is lit, from (x, y) of the 40 x 40 area in memory:
; a flood from cell to cell through whatever does not block sight, with
; the cells to do in a ring of 256 (D_BBCC, D_BCCC, visited_r, visited_w).
; The C is in seg_1100.c with __IsVisible and __SetVisited, which are the
; two subroutines here; this was a sixth of the time of a step.
;   bp06 1: the party's view: cells get flag $80, within the view's frame
;        2: the same without the frame (the peer gem)
;        0: a light source: only as far as its strength, dist, carries
; Every cell done gets light: AreaLight += 4 - D_05EA[|dx|][|dy|] + dist,
; held to 0..4. (D_05EA is read past its 8 rows when a cell is farther
; than 7, as the C reads it.)
;==============================================================================
FF_X            EQU     $54                     ; the flood's centre
FF_Y            EQU     $56
FF_DIST         EQU     $58
FF_MODE         EQU     $5A
FF_SX           EQU     $5C                     ; the cell being done
FF_SY           EQU     $5E
FF_OFF          EQU     $60                     ; 40 * y + x of the cell looked at
FF_DIR          EQU     $62
FF_T            EQU     $64
FF_TF           EQU     $66                     ; -> TileFlag
FF_VX           EQU     $6A                     ; the middle of the view
FF_VY           EQU     $6C
FF_PX           EQU     $6E                     ; the cell looked at
FF_PY           EQU     $70
FF_FL           EQU     $72

                FGX2_EXPORT C_1100_0131
C_1100_0131     LDA     4,S
                STA     FF_X
                STA     FF_PX
                LDA     6,S
                STA     FF_Y
                STA     FF_PY
                LDA     8,S
                STA     FF_DIST
                LDA     10,S
                STA     FF_MODE
                LDA     TileFlag
                STA     FF_TF
                LDA     TileFlag+2
                STA     FF_TF+2
                LDA     ViewX
                CLC
                ADC     #5
                STA     FF_VX
                LDA     ViewY
                CLC
                ADC     #5
                STA     FF_VY
                LDA     FF_Y                    ; 40 y + x
                ASL
                ASL
                ASL
                STA     FF_T
                ASL
                ASL
                CLC
                ADC     FF_T
                CLC
                ADC     FF_X
                STA     FF_OFF
                JSR     ff_visible              ; from the cell itself, or if it
                BCC     :ff_beside              ; blocks, from the ones east and
                JSR     ff_visit                ; south of it
                BRA     :ff_ring
:ff_beside      INC     FF_OFF
                INC     FF_PX
                JSR     ff_visible
                BCC     :ff_south
                JSR     ff_visit
:ff_south       LDA     FF_OFF
                CLC
                ADC     #39
                STA     FF_OFF
                DEC     FF_PX
                INC     FF_PY
                JSR     ff_visible
                BCC     :ff_ring
                JSR     ff_visit
:ff_ring        LDA     visited_w               ; low byte w, high byte r
                XBA
                AND     #$00FF
                TAX                             ; X = r
                SEP     #$20
                MX      %10
                CMP     visited_w
                REP     #$20
                MX      %00
                BNE     :ff_cell
                RTL
:ff_cell        LDA:    D_BBCC,X
                AND     #$00FF
                STA     FF_SX
                STA     FF_PX
                LDA:    D_BCCC,X
                AND     #$00FF
                STA     FF_SY
                STA     FF_PY
                SEP     #$20
                MX      %10
                INC     visited_r
                REP     #$20
                MX      %00
                LDA     FF_SY
                ASL
                ASL
                ASL
                STA     FF_T
                ASL
                ASL
                CLC
                ADC     FF_T
                CLC
                ADC     FF_SX
                STA     FF_OFF
                JSR     ff_far                  ; light
                STA     FF_T
                LDA     #4
                SEC
                SBC     FF_T
                CLC
                ADC     FF_DIST
                BPL     :ff_pos
                LDA     #0
:ff_pos         CMP     #5
                BCC     :ff_lit
                LDA     #4
:ff_lit         LDX     FF_OFF
                SEP     #$20
                MX      %10
                CLC
                ADC:    AreaLight,X
                STA:    AreaLight,X
                LDA     FF_MODE
                BEQ     :ff_noflag
                LDA:    AreaFlags,X
                ORA     #$80
                STA:    AreaFlags,X
:ff_noflag      REP     #$20
                MX      %00
                JSR     ff_visible
                BCC     :ff_ring
                STZ     FF_DIR
:ff_dir         LDX     FF_DIR                  ; on to the next of the 8 around
                LDA:    D_062C,X
                JSR     ff_sext
                CLC
                ADC     FF_SX
                STA     FF_SX
                STA     FF_PX
                LDX     FF_DIR
                LDA:    D_0634,X
                JSR     ff_sext
                CLC
                ADC     FF_SY
                STA     FF_SY
                STA     FF_PY
                LDX     FF_DIR
                LDA:    D_063C,X
                JSR     ff_sext
                CLC
                ADC     FF_OFF
                STA     FF_OFF
                LDA     FF_SX                   ; (outside the area nothing is
                CMP     #40                     ; ever queued: ff_visit's test,
                BCS     :ff_nextdir             ; made first)
                LDA     FF_SY
                CMP     #40
                BCS     :ff_nextdir
                LDX     FF_OFF
                LDA:    AreaFlags,X
                AND     #$0040
                BNE     :ff_nextdir
                LDA     FF_MODE
                CMP     #1
                BNE     :ff_not1
                LDA     FF_VX                   ; inside the view's frame:
                SEC                             ; ViewX - 1 <= x <= ViewX + 11
                SBC     #6
                SEC
                SBC     FF_SX
                BEQ     :ff_x0ok
                BPL     :ff_nextdir
:ff_x0ok        LDA     FF_VX
                CLC
                ADC     #6
                CMP     FF_SX
                BCC     :ff_nextdir
                LDA     FF_VY
                SEC
                SBC     #6
                SEC
                SBC     FF_SY
                BEQ     :ff_y0ok
                BPL     :ff_nextdir
:ff_y0ok        LDA     FF_VY
                CLC
                ADC     #6
                CMP     FF_SY
                BCC     :ff_nextdir
                BRA     :ff_queue
:ff_not1        CMP     #2
                BEQ     :ff_queue
                JSR     ff_far                  ; D_05EA[..] <= dist + 3
                STA     FF_T
                LDA     FF_DIST
                CLC
                ADC     #3
                SEC
                SBC     FF_T
                BMI     :ff_nextdir
:ff_queue       JSR     ff_visit
:ff_nextdir     INC     FF_DIR
                LDA     FF_DIR
                CMP     #8
                BCS     :ff_ringj
                BRL     :ff_dir
:ff_ringj       BRL     :ff_ring

; A byte in A's low half, as a signed word.
ff_sext         AND     #$00FF
                CMP     #$0080
                BCC     :fx_out
                ORA     #$FF00
:fx_out         RTS

; A = D_05EA[|FF_SX - FF_X|][|FF_SY - FF_Y|], signed.
ff_far          LDA     FF_SX
                SEC
                SBC     FF_X
                BPL     :fr_dx
                EOR     #$FFFF
                INC
:fr_dx          ASL
                ASL
                ASL
                STA     FF_T
                LDA     FF_SY
                SEC
                SBC     FF_Y
                BPL     :fr_dy
                EOR     #$FFFF
                INC
:fr_dy          CLC
                ADC     FF_T
                TAX
                LDA:    D_05EA,X
                BRA     ff_sext

; __IsVisible: carry set if sight goes on through the cell (FF_PX, FF_PY),
; whose offset is FF_OFF. Not through a cell flagged $20, nor an opaque
; tile unless the cell is flagged 4; a window (or a cell flagged $10) only
; when the viewer stands right at it.
ff_visible      LDX     FF_OFF
                LDA:    AreaFlags,X
                AND     #$00FF
                STA     FF_FL
                BIT     #$0020
                BNE     :fv_no
                LDA:    AreaTiles,X
                AND     #$00FF
                TAY
                LDA     [FF_TF],Y
                TAY                             ; the tile's flags
                BIT     #$0008
                BNE     :fv_window
                LDA     FF_FL
                BIT     #$0010
                BNE     :fv_window
                BIT     #$0004
                BNE     :fv_yes
                TYA
                BIT     #$0004
                BNE     :fv_no
:fv_yes         SEC
                RTS
:fv_no          CLC
                RTS
:fv_window      LDA     FF_VX
                CMP     FF_PX
                BNE     :fv_w2
                LDA     FF_VY
                SEC
                SBC     FF_PY
                BPL     :fv_a1
                EOR     #$FFFF
                INC
:fv_a1          CMP     #2
                BCC     :fv_yes
:fv_w2          LDA     FF_VY
                CMP     FF_PY
                BNE     :fv_no
                LDA     FF_VX
                SEC
                SBC     FF_PX
                BPL     :fv_a2
                EOR     #$FFFF
                INC
:fv_a2          CMP     #2
                BCC     :fv_yes
                BRA     :fv_no

; __SetVisited: the cell (FF_PX, FF_PY), offset FF_OFF, into the ring, and
; flagged $40 so that it goes in once; not if it is outside the area, and
; when the ring is full the entry is written but not counted.
ff_visit        LDA     FF_PX
                CMP     #40
                BCS     :fs_out
                LDA     FF_PY
                CMP     #40
                BCS     :fs_out
                LDA     visited_w
                AND     #$00FF
                TAX
                SEP     #$20
                MX      %10
                LDA     FF_PX
                STA:    D_BBCC,X
                LDA     FF_PY
                STA:    D_BCCC,X
                TXA
                INC
                CMP     visited_r
                BEQ     :fs_full
                STA     visited_w
                LDX     FF_OFF
                LDA:    AreaFlags,X
                ORA     #$40
                STA:    AreaFlags,X
:fs_full        REP     #$20
                MX      %00
:fs_out         RTS

; int obj_next_far(int n, int x, int y, int z)     (C_1184_19AA, seg_1184.c)
;
; From object n along the list: the first one lying on the map that is not
; within 20 of (x, y) on level z (x - 20 <= its x < x + 20, and so for y);
; -1 at the list's end. The game drops what the party has left behind
; after every step, and this is the looking.
FN_XL           EQU     $74
FN_XH           EQU     $76
FN_YL           EQU     $78
FN_YH           EQU     $7A

                FGX2_EXPORT obj_next_far
obj_next_far    JSR     ol_pointers
                LDA     6,S
                SEC
                SBC     #20
                STA     FN_XL
                CLC
                ADC     #40
                STA     FN_XH
                LDA     8,S
                SEC
                SBC     #20
                STA     FN_YL
                CLC
                ADC     #40
                STA     FN_YH
                LDA     4,S
:fn_loop        BMI     :fn_end
                STA     OL_CUR
                TAY
                LDA     [OL_STAT],Y
                AND     #$0018
                BNE     :fn_next
                TYA
                ASL
                ASL
                TAY
                LDA     [OL_POS],Y
                AND     #$03FF
                STA     OL_X
                SEC
                SBC     FN_XL                   ; x - 20 > its x
                BMI     :fn_found
                LDA     OL_X
                SEC
                SBC     FN_XH                   ; x + 20 <= its x
                BPL     :fn_found
                INY
                LDA     [OL_POS],Y
                STA     OL_W
                LSR
                LSR
                AND     #$03FF
                STA     OL_Y
                SEC
                SBC     FN_YL
                BMI     :fn_found
                LDA     OL_Y
                SEC
                SBC     FN_YH
                BPL     :fn_found
                LDA     OL_W
                XBA
                LSR
                LSR
                LSR
                LSR
                AND     #$000F
                CMP     10,S
                BNE     :fn_found
:fn_next        LDA     OL_CUR
                ASL
                TAY
                LDA     [OL_LINK],Y
                BRA     :fn_loop
:fn_found       LDA     OL_CUR
                RTL
:fn_end         LDA     #$FFFF
                RTL

; int NextLoc(void)                        (seg_1184.c)
;
; The next object at the place FindLoc named (D_06F8), from D_06F4 along
; the list: one lying right there, or one a cell to the east, south or
; south-east whose tile is two cells wide, high or both and so covers the
; place (D_0658 then says which part: 1, 1 or 2, 3). -1 when there is no
; other. The list is in reading order, so when an object of another place
; turns up the walk jumps once to where the row below starts (D_06F6
; remembers), and the second time is over.
; The four places are kept as the two words an object's position reads as
; (bytes 0-1 and 1-2), made the way the C's SetCoordX and SetCoordY make
; them, overflow into the next field included.
NL_W0           EQU     $7C                     ; the object's position
NL_W1           EQU     $7E
NL_Z            EQU     $80
NL_X            EQU     $82
NL_Y            EQU     $84
NL_HERE         EQU     $86                     ; the place: W0, W1
NL_EAST         EQU     $8A
NL_SOUTH        EQU     $8E
NL_SE           EQU     $92

                FGX2_EXPORT NextLoc
NextLoc         JSR     ol_pointers
                LDA     ObjShapeType
                STA     NP_TYPE
                LDA     ObjShapeType+2
                STA     NP_TYPE+2
                LDA     BaseTile
                STA     NP_MODE                 ; (borrowed: -> BaseTile)
                LDA     BaseTile+2
                STA     NP_MODE+2
                LDA     TileFlag
                STA     FF_TF
                LDA     TileFlag+2
                STA     FF_TF+2
                LDA     #$FFFF
                STA     OL_FOUND
                LDA     D_06F8
                STA     NL_HERE
                AND     #$03FF
                STA     NL_X
                LDA     D_06F8+1
                STA     NL_HERE+2
                LSR
                LSR
                AND     #$03FF
                STA     NL_Y
                LDA     D_06F8+1
                XBA
                LSR
                LSR
                LSR
                LSR
                AND     #$000F
                STA     NL_Z
                LDA     NL_X                    ; east: x + 1 into bytes 0-1
                INC
                STA     OL_X
                LDA     NL_HERE
                AND     #$FC00
                ORA     OL_X
                STA     NL_EAST
                XBA
                AND     #$00FF
                STA     OL_X
                LDA     NL_HERE+2
                AND     #$FF00
                ORA     OL_X
                STA     NL_EAST+2
                LDA     NL_Y                    ; south: y + 1 into bytes 1-2
                INC
                ASL
                ASL
                STA     OL_Y
                LDA     NL_HERE+2
                AND     #$F003
                ORA     OL_Y
                STA     NL_SOUTH+2
                AND     #$00FF
                XBA
                STA     OL_X
                LDA     NL_HERE
                AND     #$00FF
                ORA     OL_X
                STA     NL_SOUTH
                LDA     NL_EAST+2               ; south-east: both, x first
                AND     #$F003
                ORA     OL_Y
                STA     NL_SE+2
                AND     #$00FF
                XBA
                STA     OL_X
                LDA     NL_EAST
                AND     #$00FF
                ORA     OL_X
                STA     NL_SE
:nl_loop        LDA     D_06F4
                BPL     :nl_have
                BRL     :nl_end
:nl_have        STA     OL_CUR
                TAY
                LDA     [OL_STAT],Y
                AND     #$0018
                BEQ     :nl_onmap
                BRL     :nl_step
:nl_onmap       TYA
                ASL
                ASL
                TAY
                LDA     [OL_POS],Y
                STA     NL_W0
                INY
                LDA     [OL_POS],Y
                STA     NL_W1
                XBA
                LSR
                LSR
                LSR
                LSR
                AND     #$000F
                CMP     NL_Z
                BEQ     :nl_level
                BRL     :nl_step
:nl_level       LDA     NL_W0
                CMP     NL_HERE
                BNE     :nl_e
                LDA     NL_W1
                CMP     NL_HERE+2
                BNE     :nl_e
                LDA     OL_CUR
                STA     OL_FOUND
                BRL     :nl_step
:nl_e           LDA     NL_W0
                CMP     NL_EAST
                BNE     :nl_s
                LDA     NL_W1
                CMP     NL_EAST+2
                BNE     :nl_s
                JSR     nl_flags
                AND     #$0080                  ; two cells wide
                BEQ     :nl_step
                LDA     #1
                BRA     :nl_hit
:nl_s           LDA     NL_W0
                CMP     NL_SOUTH
                BNE     :nl_se
                LDA     NL_W1
                CMP     NL_SOUTH+2
                BNE     :nl_se
                JSR     nl_flags
                BIT     #$0040                  ; two cells high
                BEQ     :nl_step
                AND     #$0080
                BEQ     :nl_s1
                LDA     #2
                BRA     :nl_hit
:nl_s1          LDA     #1
                BRA     :nl_hit
:nl_se          LDA     NL_W0
                CMP     NL_SE
                BNE     :nl_other
                LDA     NL_W1
                CMP     NL_SE+2
                BNE     :nl_other
                JSR     nl_flags
                AND     #$00C0                  ; both
                CMP     #$00C0
                BNE     :nl_step
                LDA     #3
:nl_hit         STA     D_0658
                LDA     OL_CUR
                STA     OL_FOUND
                BRA     :nl_step
:nl_other       LDA     D_06F6                  ; an object of some other place
                BNE     :nl_stop
                PEA     0                       ; C_1184_02FA(x, y + 1, 0)
                LDA     NL_Y
                INC
                PHA
                LDA     NL_X
                PHA
                FGX2_FARCALL C_1184_02FA
                TAX
                PLA
                PLA
                PLA
                STX     D_06F4
                LDA     #1
                STA     D_06F6
                BRL     :nl_loop
:nl_stop        LDA     #$FFFF
                STA     D_06F4
                BRA     :nl_end
:nl_step        LDA     OL_CUR
                ASL
                TAY
                LDA     [OL_LINK],Y
                STA     D_06F4
                LDA     OL_FOUND
                BPL     :nl_end
                BRL     :nl_loop
:nl_end         LDA     OL_FOUND
                RTL

; A = TileFlag[BaseTile[type] + frame] of the object OL_CUR.
nl_flags        LDA     OL_CUR
                ASL
                TAY
                LDA     [NP_TYPE],Y
                STA     OL_W
                AND     #$03FF
                ASL
                TAY
                LDA     [NP_MODE],Y
                STA     OL_X
                LDA     OL_W
                XBA
                AND     #$00FF
                LSR
                LSR
                CLC
                ADC     OL_X
                TAY
                LDA     [FF_TF],Y
                RTS

; int COMBAT_getCathesus(int objNum, int x, int y)        (seg_2337.c)
;
; How far the object is from (x, y): the larger of the two distances.
                FGX2_EXPORT COMBAT_getCathesus
COMBAT_getCathesus
                LDA     ObjPos
                STA     OL_POS
                LDA     ObjPos+2
                STA     OL_POS+2
                LDA     4,S
                ASL
                ASL
                TAY
                LDA     [OL_POS],Y
                AND     #$03FF
                SEC
                SBC     6,S
                BPL     :gc_dx
                EOR     #$FFFF
                INC
:gc_dx          STA     OL_X
                INY
                LDA     [OL_POS],Y
                LSR
                LSR
                AND     #$03FF
                SEC
                SBC     8,S
                BPL     :gc_dy
                EOR     #$FFFF
                INC
:gc_dy          CMP     OL_X                    ; (both are 0 or more)
                BCS     :gc_out
                LDA     OL_X
:gc_out         RTL

; void area_clear(void)                    (C_1100_0306, seg_1100.c)
;
; AreaFlags and AreaLight to 0 in the 24 x 24 cells from (8, 8): the part
; of the area the view can show, before it is worked out again.
                FGX2_EXPORT area_clear
area_clear      LDX     #8*40+8
                LDY     #24
:ac_row         STZ:    AreaFlags,X
                STZ:    AreaFlags+2,X
                STZ:    AreaFlags+4,X
                STZ:    AreaFlags+6,X
                STZ:    AreaFlags+8,X
                STZ:    AreaFlags+10,X
                STZ:    AreaFlags+12,X
                STZ:    AreaFlags+14,X
                STZ:    AreaFlags+16,X
                STZ:    AreaFlags+18,X
                STZ:    AreaFlags+20,X
                STZ:    AreaFlags+22,X
                STZ:    AreaLight,X
                STZ:    AreaLight+2,X
                STZ:    AreaLight+4,X
                STZ:    AreaLight+6,X
                STZ:    AreaLight+8,X
                STZ:    AreaLight+10,X
                STZ:    AreaLight+12,X
                STZ:    AreaLight+14,X
                STZ:    AreaLight+16,X
                STZ:    AreaLight+18,X
                STZ:    AreaLight+20,X
                STZ:    AreaLight+22,X
                TXA
                CLC
                ADC     #40
                TAX
                DEY
                BNE     :ac_row
                RTL

; void area_obj_flags(int objNum, int x0, int y0)   (C_1100_0306, seg_1100.c)
;
; What an object does to sight and light at its cell of the area, whose
; corner is the map's (x0, y0): into AreaFlags there, from its tile's
; flags: $10 a window, else $20 opaque, else 4 a "ba" tile (D_B3EF & $20);
; 8 a wall (TerrainType & 4); bits 0-1 its light if brighter than what is
; there. A tile two cells high or wide also marks the cell north or west:
; $20 if the tile before it is opaque, 8 if it is a wall.
AO_TILE         EQU     $74                     ; the tile; its TileFlag byte
AO_TF           EQU     $76
AO_CELL         EQU     $78                     ; the cell's address in AreaFlags
AO_X            EQU     $7A
AO_Y            EQU     $7C

                FGX2_EXPORT area_obj_flags
area_obj_flags  JSR     ol_pointers
                LDA     ObjShapeType
                STA     NP_TYPE
                LDA     ObjShapeType+2
                STA     NP_TYPE+2
                LDA     BaseTile
                STA     NP_MODE                 ; (borrowed: -> BaseTile)
                LDA     BaseTile+2
                STA     NP_MODE+2
                LDA     TileFlag
                STA     FF_TF
                LDA     TileFlag+2
                STA     FF_TF+2
                LDA     4,S
                STA     OL_CUR
                ASL
                ASL
                TAY
                LDA     [OL_POS],Y              ; x, y in the area
                AND     #$03FF
                SEC
                SBC     6,S
                STA     AO_X
                INY
                LDA     [OL_POS],Y
                LSR
                LSR
                AND     #$03FF
                SEC
                SBC     8,S
                STA     AO_Y
                ASL                             ; &AreaFlags[y][x]
                ASL
                ASL
                STA     AO_CELL
                ASL
                ASL
                CLC
                ADC     AO_CELL
                CLC
                ADC     AO_X
                CLC
                ADC     #AreaFlags
                STA     AO_CELL
                LDA     OL_CUR                  ; the tile: BaseTile[type] + frame
                ASL
                TAY
                LDA     [NP_TYPE],Y
                STA     OL_W
                AND     #$03FF
                ASL
                TAY
                LDA     [NP_MODE],Y
                STA     AO_TILE
                LDA     OL_W
                XBA
                AND     #$00FF
                LSR
                LSR
                CLC
                ADC     AO_TILE
                STA     AO_TILE
                TAY
                LDA     [FF_TF],Y
                AND     #$00FF
                STA     AO_TF
                LDX     AO_CELL
                SEP     #$20
                MX      %10
                BIT     #$08                    ; a window
                BEQ     :ao_opa
                LDA     #$10
                BRA     :ao_set
:ao_opa         BIT     #$04                    ; opaque
                BEQ     :ao_ba
                LDA     #$20
                BRA     :ao_set
:ao_ba          REP     #$20
                MX      %00
                LDA     D_B3EF
                STA     OL_STAT                 ; (borrowed: -> D_B3EF)
                LDA     D_B3EF+2
                STA     OL_STAT+2
                LDY     AO_TILE
                SEP     #$20
                MX      %10
                LDA     [OL_STAT],Y
                AND     #$20
                BEQ     :ao_before
                LDA     #$04
:ao_set         ORA     |0,X
                STA     |0,X
:ao_before      REP     #$20
                MX      %00
                LDA     FF_TF                   ; the tile before it opaque?
                DEC                             ; (TileFlag - 1)[tile]: tile 0
                STA     OL_STAT                 ; reads the byte before the
                LDA     FF_TF+2                 ; table, as the C does)
                STA     OL_STAT+2
                LDY     AO_TILE
                LDA     [OL_STAT],Y
                AND     #$0004
                BEQ     :ao_wall
                LDA     #$0020
                JSR     ao_beside
:ao_wall        LDA     TerrainType
                STA     OL_STAT                 ; (borrowed: -> TerrainType)
                LDA     TerrainType+2
                STA     OL_STAT+2
                LDY     AO_TILE
                LDA     [OL_STAT],Y
                AND     #$0004
                BEQ     :ao_light
                LDX     AO_CELL
                SEP     #$20
                MX      %10
                LDA     |0,X
                ORA     #$08
                STA     |0,X
                REP     #$20
                MX      %00
                LDA     #$0008
                JSR     ao_beside
:ao_light       LDA     AO_TF
                AND     #$0003
                BEQ     :ao_out
                STA     OL_W
                LDX     AO_CELL
                LDA     |0,X
                AND     #$0003
                CMP     OL_W
                BCS     :ao_out
                SEP     #$20
                MX      %10
                LDA     |0,X
                AND     #$FC
                ORA     OL_W
                STA     |0,X
                REP     #$20
                MX      %00
:ao_out         RTL

; OR the bit in A into the cell north of AO_CELL if the tile is two cells
; high (and y is not 0), and into the cell west if it is two wide (and x
; is not 0).
ao_beside       STA     OL_Y
                LDA     AO_TF
                AND     #$0040
                BEQ     :ab_w
                LDA     AO_Y
                BEQ     :ab_w
                LDA     AO_CELL
                SEC
                SBC     #40
                TAX
                SEP     #$20
                MX      %10
                LDA     |0,X
                ORA     OL_Y
                STA     |0,X
                REP     #$20
                MX      %00
:ab_w           LDA     AO_TF
                AND     #$0080
                BEQ     :ab_out
                LDA     AO_X
                BEQ     :ab_out
                LDX     AO_CELL
                DEX
                SEP     #$20
                MX      %10
                LDA     |0,X
                ORA     OL_Y
                STA     |0,X
                REP     #$20
                MX      %00
:ab_out         RTS

;==============================================================================
; int view_cell_same(int i, int j, int frame)      (src/engine/viewcache.h)
;
; The signature of what DrawMapArea is about to draw in cell (i, j) of the
; view, against the one kept from the last time the cell was drawn: 1 if
; they are equal, else 0 with the new one kept and the cell marked as
; drawn in this pass (view_new) and not yet on the screen (view_shown).
; What goes in, in drawing order: for the ground tile and each object tile
; of the cell, the record the tile number shows now (tile_rec: animations
; point tiles at other pictures), its drawing mode (bits 11-15), and the
; overlay frame if the record has an overlay; and frame, whether the
; view's frame is drawn over the cell. Two 16-bit halves, rotated and
; mixed, never both 0: 0, 0 is "not known". A cell with the clock's tile
; (view_clock_tile) is never the same: the game draws the hands on it.
;==============================================================================
VC_C            EQU     $74                     ; the cell, 11 j + i
VC_A            EQU     $76
VC_B            EQU     $78
VC_REC          EQU     $7A                     ; -> a tile's record
VC_TR           EQU     $7E                     ; -> tile_rec
VC_VOL          EQU     $82
VC_N            EQU     $84
VC_T            EQU     $86

                FGX2_EXPORT view_cell_same
view_cell_same  LDA     6,S
                ASL
                STA     VC_C                    ; 2 j
                ASL
                ASL                             ; 8 j
                CLC
                ADC     VC_C
                CLC
                ADC     6,S                     ; 11 j
                CLC
                ADC     4,S
                STA     VC_C
                LDA     tile_rec
                STA     VC_TR
                LDA     tile_rec+2
                STA     VC_TR+2
                LDA     8,S
                EOR     #$1234
                STA     VC_A
                STZ     VC_B
                STZ     VC_VOL
                LDA     VC_C
                ASL
                TAX
                LDA:    Tile_11x11,X
                JSR     vc_mix
                LDX     VC_C
                LDA:    Obj_11x11,X
:vc_obj         AND     #$00FF
                BEQ     :vc_end
                STA     VC_N
                ASL
                TAX
                LDA:    D_D5DC,X
                JSR     vc_mix
                LDX     VC_N
                LDA:    D_E5E0,X
                BRA     :vc_obj
:vc_end         LDA     VC_C
                ASL
                TAX
                LDA     VC_VOL
                BNE     :vc_always
                LDA     VC_A
                ORA     VC_B
                BNE     :vc_cmp
                INC     VC_A
:vc_cmp         LDA     VC_A
                CMP:    view_sig_a,X
                BNE     :vc_keep
                LDA     VC_B
                CMP:    view_sig_b,X
                BNE     :vc_keep
                LDX     VC_C
                SEP     #$20
                MX      %10
                STZ:    view_new,X
                REP     #$20
                MX      %00
                LDA     #1
                RTL
:vc_always      STZ     VC_A
                STZ     VC_B
:vc_keep        LDA     VC_A
                STA:    view_sig_a,X
                LDA     VC_B
                STA:    view_sig_b,X
                LDX     VC_C
                SEP     #$20
                MX      %10
                LDA     #1
                STA:    view_new,X
                STZ:    view_shown,X
                REP     #$20
                MX      %00
                LDA     #0
                RTL

; Tile number A (with its mode bits) into the signature.
vc_mix          STA     VC_T
                AND     #$07FF
                CMP     view_clock_tile
                BNE     :vm_rec
                INC     VC_VOL
:vm_rec         ASL
                ASL
                TAY
                LDA     [VC_TR],Y
                STA     VC_REC
                INY
                INY
                LDA     [VC_TR],Y
                STA     VC_REC+2
                LDA     VC_A                    ; a = rol(a, 3) ^ record
                ASL
                ADC     #0
                ASL
                ADC     #0
                ASL
                ADC     #0
                EOR     VC_REC
                STA     VC_A
                LDA     VC_B                    ; b = rol(b, 5) + bank + mode
                ASL
                ADC     #0
                ASL
                ADC     #0
                ASL
                ADC     #0
                ASL
                ADC     #0
                ASL
                ADC     #0
                CLC
                ADC     VC_REC+2
                STA     VC_B
                LDA     VC_T
                AND     #$F800
                CLC
                ADC     VC_B
                STA     VC_B
                LDY     #2                      ; an overlay: its frame too
                LDA     [VC_REC],Y
                AND     #$0004
                BEQ     :vm_out
                LDA     tile_frame
                AND     #$0007
                INC
                STA     VC_T
                XBA
                ORA     VC_T
                EOR     VC_A
                STA     VC_A
:vm_out         RTS

;==============================================================================
; ShowObjects' helpers (seg_1184.c): the game lists what is in view afresh
; for every redraw that follows a change, and most of that was looking.
;==============================================================================

; void view_lists_reset(void)
;
; The view's object lists empty: every list entry free, each pointing at
; the next (D_E5E0[i] = i + 1), and no cell with a list (Obj_11x11 = 0).
                FGX2_EXPORT view_lists_reset
view_lists_reset
                SEP     #$20
                MX      %10
                LDX     #0
:vr_free        TXA
                INC
                STA:    D_E5E0,X
                INX
                CPX     #256
                BCC     :vr_free
                LDX     #120
:vr_cell        STZ:    Obj_11x11,X
                DEX
                BPL     :vr_cell
                REP     #$20
                MX      %00
                RTL

; int obj_plain(int objNum)
;
; 1 if the object is one ShowObjects just shows: not an actor (those can
; be invisible to others, dragged under, protected, cursed), not
; invisible, and not of a type it treats specially ($133 and $AB erupt,
; $188 plays music, $7B is a mirror, $18A and $18C the lenses). Then
; so_tile is its tile (BaseTile[type] + frame) and so_x, so_y its cell in
; the view (its place - the party's + 5). Else 0, and the C goes the long
; way.
                FGX2_EXPORT obj_plain
obj_plain       LDA     4,S
                CMP     #$0100
                BCS     :op_try
:op_no          LDA     #0
                RTL
:op_try         TAY
                JSR     ol_pointers
                LDA     [OL_STAT],Y
                AND     #$0002
                BNE     :op_no
                LDA     ObjShapeType
                STA     NP_TYPE
                LDA     ObjShapeType+2
                STA     NP_TYPE+2
                LDA     BaseTile
                STA     NP_MODE                 ; (borrowed: -> BaseTile)
                LDA     BaseTile+2
                STA     NP_MODE+2
                TYA
                ASL
                TAY
                LDA     [NP_TYPE],Y
                STA     OL_W
                AND     #$03FF
                CMP     #$0133
                BEQ     :op_no
                CMP     #$00AB
                BEQ     :op_no
                CMP     #$0188
                BEQ     :op_no
                CMP     #$007B
                BEQ     :op_no
                CMP     #$018A
                BEQ     :op_no
                CMP     #$018C
                BEQ     :op_no
                ASL
                TAY
                LDA     [NP_MODE],Y
                STA     so_tile
                LDA     OL_W
                XBA
                AND     #$00FF
                LSR
                LSR
                CLC
                ADC     so_tile
                STA     so_tile
                LDA     4,S
                ASL
                ASL
                TAY
                LDA     [OL_POS],Y
                AND     #$03FF
                SEC
                SBC     MapX
                CLC
                ADC     #5
                STA     so_x
                INY
                LDA     [OL_POS],Y
                LSR
                LSR
                AND     #$03FF
                SEC
                SBC     MapY
                CLC
                ADC     #5
                STA     so_y
                LDA     #1
                RTL

; int show_cell_next(int k)
;
; ShowObjects' last pass goes over the view's 121 cells, column by column
; (k = 11 * column + row), and does something at few of them. The first k
; from the one given where it might: the ground tile is a wall
; (TerrainType & 4) with the cell east or the cell south of it unseen
; (AreaFlags & $80 clear) and the cell has objects; or the cell is in half
; light (AreaLight 1 to 3). 121 if there is none.
SC_K            EQU     $74
SC_I            EQU     $76                     ; column
SC_J            EQU     $78                     ; row
SC_AREA         EQU     $7A                     ; 40 * (row + ViewY) + column + ViewX
SC_TT           EQU     $7C                     ; -> TerrainType

                FGX2_EXPORT show_cell_next
show_cell_next  LDA     TerrainType
                STA     SC_TT
                LDA     TerrainType+2
                STA     SC_TT+2
                LDA     4,S
                STA     SC_K
                LDX     #0                      ; column = k / 11, row = k % 11
:sc_div         CMP     #11
                BCC     :sc_divd
                SBC     #11
                INX
                BRA     :sc_div
:sc_divd        STA     SC_J
                STX     SC_I
:sc_cell        LDA     SC_K
                CMP     #121
                BCS     :sc_out
                LDA     SC_J                    ; the cell in the area
                CLC
                ADC     ViewY
                ASL
                ASL
                ASL
                STA     SC_AREA
                ASL
                ASL
                CLC
                ADC     SC_AREA
                CLC
                ADC     SC_I
                CLC
                ADC     ViewX
                STA     SC_AREA
                TAX
                LDA:    AreaLight,X
                AND     #$00FF
                BEQ     :sc_wall
                CMP     #4
                BCC     :sc_out                 ; half light
:sc_wall        LDA     SC_J                    ; Obj_11x11[row][column]
                ASL
                STA     OL_W
                ASL
                ASL
                CLC
                ADC     OL_W
                CLC
                ADC     SC_J
                CLC
                ADC     SC_I
                TAX
                LDA:    Obj_11x11,X
                AND     #$00FF
                BEQ     :sc_next
                TXA
                ASL
                TAX
                LDA:    Tile_11x11,X
                TAY
                LDA     [SC_TT],Y
                AND     #$0004
                BEQ     :sc_next
                LDX     SC_AREA
                LDA:    AreaFlags+1,X           ; east
                AND     #$0080
                BEQ     :sc_out
                LDA:    AreaFlags+40,X          ; south
                AND     #$0080
                BEQ     :sc_out
:sc_next        INC     SC_K
                INC     SC_J
                LDA     SC_J
                CMP     #11
                BCC     :sc_cell
                STZ     SC_J
                INC     SC_I
                BRA     :sc_cell
:sc_out         LDA     SC_K
                RTL

; int MONSTER_flags(int cls)               (seg_3522.h)
;
; A creature class's flags, D_3522_0242[cls]; for no class (-1), what the
; ST reads there: the two bytes before the table, the last two entries of
; D_3522_0202, as a big-endian word.
                FGX2_EXPORT MONSTER_flags
MONSTER_flags   LDA     4,S
                BMI     :mf_none
                ASL
                TAX
                LDA:    D_3522_0242,X
                RTL
:mf_none        LDA     D_3522_0202+62
                XBA
                RTL

