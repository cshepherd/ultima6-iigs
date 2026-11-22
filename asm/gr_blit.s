;==============================================================================
; gr_blit.s - the tile blitter and the back-page copy (src/engine/tiles.h,
; src/platform/iigs/video.h).
;
; fcc's code for these loops takes about 13 ms a tile (3.2 s for one map
; view at 2.8 MHz), so they are in assembly. The C versions stay as the
; reference: gr_put_tile_c is always built, the self-test draws every tile
; with both and compares the bytes (src/engine/selftest.c, make test-blit),
; and make GR=c builds the game with the C versions only.
;
; fcc functions: JSL in, M/X 16-bit, arguments on the stack above the 3-byte
; return address (a pointer is 4 bytes: offset, then bank and pad), result
; in A, RTL out; the caller pops its arguments. DBR = the data segment.
; D = the program's direct page, whose cells below fcc's own ($98 up) are
; free; nothing here is kept across calls.
;==============================================================================

                MX      %00

GT_D0           EQU     $00                     ; long pointers to bytes 0-1,
GT_D2           EQU     $04                     ; 2-3, 4-5 and 6-7 of the
GT_D4           EQU     $08                     ; tile's first line in the
GT_D6           EQU     $0C                     ; page: [GT_Dn],Y, Y the line
GT_H            EQU     $10                     ; lines left
GT_KIND         EQU     $12                     ; the record's kind byte
GT_BASE         EQU     $14                     ; page offset of the cell's top left
GT_FRAME        EQU     $16                     ; overlay frame, 0-7
GT_BANK         EQU     $18                     ; the record's bank
GT_T            EQU     $1A

; void gr_put_tile(u8 *page, u16 tile, s16 x, s16 y)
;
; GR_2D_putTile and GR_42_putTileOffscreen, GAME.PRG text+0x325ca and
; text+0x325c2 (one routine there too, entered with either page).
; A record (tools/u6/tiles.py): first line, lines, kind, byte offset of the
; pixels in the row; then the lines; then, with kind bit 2, an overlay:
; first line, lines, 8 frames of lines x 8 bytes. The record is read with
; DBR on its bank and X its offset; no record crosses a bank.
                FGX2_EXPORT gr_put_tile
gr_put_tile     LDA     8,S                     ; tile
                BIT     #$1800                  ; a drawing mode: tiles.c has
                BEQ     :plain                  ; that, and takes these same
                FGX2_FARJUMP gr_put_tile_mode   ; arguments
:plain          AND     #$07FF
                ASL
                ASL
                TAY
                LDA     tile_rec                ; the table of record pointers,
                STA     GT_D0                   ; in far memory (GT_D0 borrowed)
                LDA     tile_rec+2
                STA     GT_D0+2
                LDA     [GT_D0],Y
                TAX                             ; X = the record
                INY
                INY
                LDA     [GT_D0],Y
                STA     GT_BANK
                LDA     tile_frame
                AND     #$0007
                STA     GT_FRAME
                LDA     12,S                    ; y * 160
                ASL
                ASL
                ASL
                ASL
                ASL
                STA     GT_BASE
                ASL
                ASL
                CLC
                ADC     GT_BASE
                STA     GT_BASE
                LDA     10,S                    ; + x / 2
                LSR
                CLC
                ADC     GT_BASE
                CLC
                ADC     4,S                     ; + the page
                STA     GT_BASE
                LDA     6,S
                STA     GT_D0+2
                STA     GT_D2+2
                STA     GT_D4+2
                STA     GT_D6+2
                PHB
                SEP     #$20
                MX      %10
                LDA     GT_BANK
                PHA
                PLB
                REP     #$20
                MX      %00
                LDA     |0,X                    ; first line, lines
                TAY
                AND     #$00FF
                JSR     gt_lines                ; GT_Dn at that line
                TYA
                XBA
                AND     #$00FF
                STA     GT_H
                LDA     |2,X                    ; kind, byte offset
                TAY
                AND     #$00FF
                STA     GT_KIND
                TYA
                XBA
                AND     #$00FF
                BEQ     :at
                CLC
                ADC     GT_D0
                JSR     gt_cols
:at             INX
                INX
                INX
                INX
                LDY     #0
                LDA     GT_H
                BNE     :some
                BRL     :drawn
:some           LDA     GT_KIND
                AND     #$0003
                BEQ     :opaque
                CMP     #3
                BEQ     :wide

; Half width: 4 bytes of mask, 4 of pixels a line.
:half           LDA     [GT_D0],Y
                AND     |0,X
                ORA     |4,X
                STA     [GT_D0],Y
                LDA     [GT_D2],Y
                AND     |2,X
                ORA     |6,X
                STA     [GT_D2],Y
                TXA
                CLC
                ADC     #8
                TAX
                TYA
                CLC
                ADC     #160
                TAY
                DEC     GT_H
                BNE     :half
                BRL     :drawn

; Opaque: 8 bytes of pixels a line.
:opaque         LDA     |0,X
                STA     [GT_D0],Y
                LDA     |2,X
                STA     [GT_D2],Y
                LDA     |4,X
                STA     [GT_D4],Y
                LDA     |6,X
                STA     [GT_D6],Y
                TXA
                CLC
                ADC     #8
                TAX
                TYA
                CLC
                ADC     #160
                TAY
                DEC     GT_H
                BNE     :opaque
                BRA     :drawn

; Full width with a mask: 8 bytes of mask, 8 of pixels a line.
:wide           LDA     [GT_D0],Y
                AND     |0,X
                ORA     |8,X
                STA     [GT_D0],Y
                LDA     [GT_D2],Y
                AND     |2,X
                ORA     |10,X
                STA     [GT_D2],Y
                LDA     [GT_D4],Y
                AND     |4,X
                ORA     |12,X
                STA     [GT_D4],Y
                LDA     [GT_D6],Y
                AND     |6,X
                ORA     |14,X
                STA     [GT_D6],Y
                TXA
                CLC
                ADC     #16
                TAX
                TYA
                CLC
                ADC     #160
                TAY
                DEC     GT_H
                BNE     :wide

; The overlay, when there is one: its frame ORed over the tile's 16 pixels
; (the ST's), or with kind bit 3 put in place of some (the PC-98's: a line
; is 8 bytes to AND, then 8 to OR).
:drawn          LDA     GT_KIND
                AND     #$0004
                BEQ     :out
                LDA     |0,X                    ; first line, lines
                TAY
                XBA
                AND     #$00FF
                BEQ     :out
                STA     GT_H
                ASL
                ASL
                ASL
                STA     GT_T                    ; a frame's bytes
                LDA     GT_KIND
                AND     #$0008
                BEQ     :sized
                ASL     GT_T                    ; (16 a line)
:sized          INX
                INX
                LDA     GT_FRAME
                BEQ     :frame
:skip           TXA
                CLC
                ADC     GT_T
                TAX
                DEC     GT_FRAME
                BNE     :skip
:frame          TYA
                AND     #$00FF
                JSR     gt_lines
                LDY     #0
                LDA     GT_KIND
                AND     #$0008
                BNE     :repl
:over           LDA     [GT_D0],Y
                ORA     |0,X
                STA     [GT_D0],Y
                LDA     [GT_D2],Y
                ORA     |2,X
                STA     [GT_D2],Y
                LDA     [GT_D4],Y
                ORA     |4,X
                STA     [GT_D4],Y
                LDA     [GT_D6],Y
                ORA     |6,X
                STA     [GT_D6],Y
                TXA
                CLC
                ADC     #8
                TAX
                TYA
                CLC
                ADC     #160
                TAY
                DEC     GT_H
                BNE     :over
:out            PLB
                RTL
:repl           LDA     [GT_D0],Y
                AND     |0,X
                ORA     |8,X
                STA     [GT_D0],Y
                LDA     [GT_D2],Y
                AND     |2,X
                ORA     |10,X
                STA     [GT_D2],Y
                LDA     [GT_D4],Y
                AND     |4,X
                ORA     |12,X
                STA     [GT_D4],Y
                LDA     [GT_D6],Y
                AND     |6,X
                ORA     |14,X
                STA     [GT_D6],Y
                TXA
                CLC
                ADC     #16
                TAX
                TYA
                CLC
                ADC     #160
                TAY
                DEC     GT_H
                BNE     :repl
                PLB
                RTL

; GT_D0..GT_D6 = GT_BASE + A lines (A <= 16), then the four columns.
gt_lines        ASL
                ASL
                ASL
                ASL
                ASL
                STA     GT_T
                ASL
                ASL
                CLC
                ADC     GT_T
                CLC
                ADC     GT_BASE
; GT_D0 = A, and the three after it 2 bytes apart.
gt_cols         STA     GT_D0
                INC
                INC
                STA     GT_D2
                INC
                INC
                STA     GT_D4
                INC
                INC
                STA     GT_D6
                RTS

;------------------------------------------------------------------------------
; void gr_back_to_screen(s16 x0, s16 y0, s16 x1, s16 y1)
;
; The pixels [x0, x1) x [y0, y1) of the back page (gr_back) to the same place
; on the screen (gr_screen), whole bytes. With (8, 8, 168, 168) it is the
; ST's map-view copy, GAME.PRG text+0x30aea.
;------------------------------------------------------------------------------
BS_SRC          EQU     $20
BS_DST          EQU     $24
BS_N            EQU     $28                     ; bytes a line
BS_LINES        EQU     $2A
BS_T            EQU     $2C

                FGX2_EXPORT gr_back_to_screen
gr_back_to_screen
                LDA     4,S                     ; x0 / 2: the first byte
                LSR
                STA     BS_T
                LDA     8,S                     ; (x1 + 1) / 2: one past the last
                INC
                LSR
                SEC
                SBC     BS_T
                BEQ     :out
                BMI     :out
                STA     BS_N
                LDA     10,S
                SEC
                SBC     6,S
                BEQ     :out
                BMI     :out
                STA     BS_LINES
                LDA     6,S                     ; y0 * 160
                ASL
                ASL
                ASL
                ASL
                ASL
                STA     BS_SRC
                ASL
                ASL
                CLC
                ADC     BS_SRC
                CLC
                ADC     BS_T
                STA     BS_T                    ; the rectangle's offset in a page
                CLC
                ADC     gr_back
                STA     BS_SRC
                LDA     gr_back+2
                STA     BS_SRC+2
                LDA     BS_T
                CLC
                ADC     gr_screen
                STA     BS_DST
                LDA     gr_screen+2
                STA     BS_DST+2
:line           LDY     #0
                LDA     BS_N
                LSR
                TAX
                BEQ     :odd
:words          LDA     [BS_SRC],Y
                STA     [BS_DST],Y
                INY
                INY
                DEX
                BNE     :words
:odd            LDA     BS_N
                LSR
                BCC     :next
                SEP     #$20
                MX      %10
                LDA     [BS_SRC],Y
                STA     [BS_DST],Y
                REP     #$20
                MX      %00
:next           LDA     BS_SRC
                CLC
                ADC     #160
                STA     BS_SRC
                LDA     BS_DST
                CLC
                ADC     #160
                STA     BS_DST
                DEC     BS_LINES
                BNE     :line
:out            RTL

; void gr_copy_rows(u8 *dst, u8 *src, u16 n, u16 rows)
;
; rows lines of n bytes (n even) from src to dst, both stepping a page line
; (160 bytes) a row, low addresses first: so within one page it scrolls up.
; GR_15_moveRectY's loop (src/engine/gr.c), which in C took an eighth of a
; fight's time: the text window scrolls a line for every message.
;------------------------------------------------------------------------------
                FGX2_EXPORT gr_copy_rows
gr_copy_rows    LDA     4,S
                STA     BS_DST
                LDA     6,S
                STA     BS_DST+2
                LDA     8,S
                STA     BS_SRC
                LDA     10,S
                STA     BS_SRC+2
                LDA     12,S
                LSR
                BEQ     :cr_out
                STA     BS_N                    ; words a line
                LDA     14,S
                BEQ     :cr_out
                STA     BS_LINES
:cr_line           LDY     #0
                LDX     BS_N
:cr_words          LDA     [BS_SRC],Y
                STA     [BS_DST],Y
                INY
                INY
                DEX
                BNE     :cr_words
                LDA     BS_SRC
                CLC
                ADC     #160
                STA     BS_SRC
                LDA     BS_DST
                CLC
                ADC     #160
                STA     BS_DST
                DEC     BS_LINES
                BNE     :cr_line
:cr_out            RTL

; MOUSE_SERVE()                            (src/engine/mouse.c)
;
; The game calls this for every cell of the map it draws and every time
; round its waiting loops; the mouse is read once a frame. So: has the
; video counter ($C02E, which counts up the frame's lines) started over
; since the last call? If not, back at once; if so, on to mouse.c's
; mouse_frame().
                FGX2_EXPORT MOUSE_SERVE
MOUSE_SERVE     SEP     #$20
                MX      %10
                LDAL    $E0C02E
                CMP     mouse_line
                STA     mouse_line
                REP     #$20
                MX      %00
                BCC     :ms_frame
                RTL
:ms_frame       FGX2_FARJUMP mouse_frame


;==============================================================================
; Sprites (src/engine/sprite.c): the loops of GR_33, GR_36 and GR_39.
;==============================================================================
SP_A            EQU     $20                     ; long pointers
SP_B            EQU     $24
SP_N            EQU     $28
SP_T            EQU     $2A
SP_ODD          EQU     $2C
SP_ROW          EQU     $2E
SP_U            EQU     $30
SP_V            EQU     $32
SP_U0           EQU     $34
SP_V0           EQU     $36
SP_S            EQU     $38
SP_C            EQU     $3A

; void spr_rows(u8 *dst, u8 *src, u16 dst_step, u16 src_step)
;
; 16 rows of 16 bytes from src to dst, each stepping its own way from row
; to row: the page (160) and a sprite slot's store (16), either way round.
                FGX2_EXPORT spr_rows
spr_rows        LDA     4,S
                STA     SP_A
                LDA     6,S
                STA     SP_A+2
                LDA     8,S
                STA     SP_B
                LDA     10,S
                STA     SP_B+2
                LDX     #16
:sr_row         LDY     #14
:sr_word        LDA     [SP_B],Y
                STA     [SP_A],Y
                DEY
                DEY
                BPL     :sr_word
                LDA     SP_A
                CLC
                ADC     12,S
                STA     SP_A
                LDA     SP_B
                CLC
                ADC     14,S
                STA     SP_B
                DEX
                BNE     :sr_row
                RTL

; void spr_draw(u8 *line, u8 *pix, u16 odd)
;
; A sprite's picture, 16 x 16 pixels of a byte each ($FF: leave the page),
; onto a page from the byte at line; odd: the first pixel is the right
; half of that byte.
                FGX2_EXPORT spr_draw
spr_draw        LDA     4,S
                STA     SP_A
                STA     SP_ROW
                LDA     6,S
                STA     SP_A+2
                LDA     8,S
                STA     SP_B
                LDA     10,S
                STA     SP_B+2
                LDA     12,S
                XBA                             ; odd -> bit 7 of the high byte...
                LSR
                STA     SP_T                    ; ...$0080 when odd (kept for each row)
                LDA     #16
                STA     SP_N
                LDY     #0
                SEP     #$20
                MX      %10
:sd_row         LDA     SP_T
                STA     SP_ODD
                LDX     #16
:sd_px          LDA     [SP_B],Y
                INY
                CMP     #$FF
                BEQ     :sd_adv
                BIT     SP_ODD
                BMI     :sd_lo
                ASL
                ASL
                ASL
                ASL
                STA     SP_T+1
                LDA     [SP_A]
                AND     #$0F
                ORA     SP_T+1
                STA     [SP_A]
                BRA     :sd_adv
:sd_lo          STA     SP_T+1
                LDA     [SP_A]
                AND     #$F0
                ORA     SP_T+1
                STA     [SP_A]
:sd_adv         LDA     SP_ODD
                EOR     #$80
                STA     SP_ODD
                BMI     :sd_next                ; now at the right half: same byte
                INC     SP_A
                BNE     :sd_next
                INC     SP_A+1
:sd_next        DEX
                BNE     :sd_px
                REP     #$20
                MX      %00
                LDA     SP_ROW
                CLC
                ADC     #160
                STA     SP_ROW
                STA     SP_A
                SEP     #$20
                MX      %10
                DEC     SP_N
                BNE     :sd_row
                REP     #$20
                MX      %00
                RTL

; void spr_turn(u8 *out, u8 *work, s16 u0, s16 v0, s16 s2, s16 c2)
;
; GR_33's turning (GAME.PRG text+0x31d56): out's 256 pixels from work's
; 16 x 16, each from the place (u, v) >> 7, u and v stepping by (c2, s2)
; along a row and (-s2, c2) from row to row from (u0, v0); $FF where that
; is outside the 16 x 16. The arithmetic is 16 bits and wraps, and of
; (u << 1) >> 8 only the low byte counts, as on the ST.
                FGX2_EXPORT spr_turn
spr_turn        LDA     4,S
                STA     SP_A
                LDA     6,S
                STA     SP_A+2
                LDA     8,S
                STA     SP_B
                LDA     10,S
                STA     SP_B+2
                LDA     12,S
                STA     SP_U0
                LDA     14,S
                STA     SP_V0
                LDA     16,S
                STA     SP_S
                LDA     18,S
                STA     SP_C
                LDA     #16
                STA     SP_N
:st_row         LDA     SP_U0
                STA     SP_U
                LDA     SP_V0
                STA     SP_V
                LDX     #16
:st_px          LDA     SP_U
                ASL
                XBA
                AND     #$00FF
                CMP     #16
                BCS     :st_clear
                STA     SP_T
                LDA     SP_V
                ASL
                XBA
                AND     #$00FF
                CMP     #16
                BCS     :st_clear
                ASL
                ASL
                ASL
                ASL
                ORA     SP_T
                TAY
                LDA     [SP_B],Y
                BRA     :st_put
:st_clear       LDA     #$00FF
:st_put         SEP     #$20
                MX      %10
                STA     [SP_A]
                REP     #$20
                MX      %00
                INC     SP_A
                LDA     SP_U
                CLC
                ADC     SP_C
                STA     SP_U
                LDA     SP_V
                CLC
                ADC     SP_S
                STA     SP_V
                DEX
                BNE     :st_px
                LDA     SP_U0
                SEC
                SBC     SP_S
                STA     SP_U0
                LDA     SP_V0
                CLC
                ADC     SP_C
                STA     SP_V0
                DEC     SP_N
                BNE     :st_row
                RTL

