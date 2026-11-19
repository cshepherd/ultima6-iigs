;==============================================================================
; cine_blit.s - the two loops of the picture programs (src/cine/cine.h): a
; shape's rows onto a page through their mask, and rows from page to page.
;
; fcc functions, as asm/gr_blit.s has it: JSL in, M/X 16-bit, arguments on
; the stack above the 3-byte return address (a pointer is 4 bytes), RTL
; out, the caller pops. Direct-page cells below $98 are free.
;==============================================================================

                MX      %00

CN_DST          EQU     $00                     ; long pointers
CN_SRC          EQU     $04
CN_MSK          EQU     $08
CN_RB           EQU     $0C                     ; bytes a row
CN_N            EQU     $0E                     ; words a row
CN_ROWS         EQU     $10

; void cine_rows(u8 *dst, const u8 *src, u16 rb, u16 rows)
;
; rows rows of a shape (tools/u6/shapes.py: rb bytes of pixels, then rb
; bytes of mask, row after row) onto a page at dst, a page line (160 bytes)
; apart: where the mask is set the shape's pixel, elsewhere the page's.
;------------------------------------------------------------------------------
                FGX2_EXPORT cine_rows
cine_rows       LDA     4,S
                STA     CN_DST
                LDA     6,S
                STA     CN_DST+2
                LDA     8,S
                STA     CN_SRC
                LDA     10,S
                STA     CN_SRC+2
                STA     CN_MSK+2
                LDA     12,S
                BEQ     :cr_out
                STA     CN_RB
                LSR
                STA     CN_N
                LDA     14,S
                BEQ     :cr_out
                STA     CN_ROWS
:cr_row         LDA     CN_SRC
                CLC
                ADC     CN_RB
                STA     CN_MSK
                LDY     #0
                LDX     CN_N
                BEQ     :cr_tail
:cr_words       LDA     [CN_MSK],Y              ; (a shape's pixels are 0 where its mask is)
                BEQ     :cr_skip
                EOR     #$FFFF
                AND     [CN_DST],Y
                ORA     [CN_SRC],Y
                STA     [CN_DST],Y
:cr_skip        INY
                INY
                DEX
                BNE     :cr_words
:cr_tail        LDA     CN_RB
                LSR
                BCC     :cr_next
                SEP     #$20
                MX      %10
                LDA     [CN_DST],Y
                EOR     [CN_SRC],Y
                AND     [CN_MSK],Y
                EOR     [CN_DST],Y
                STA     [CN_DST],Y
                REP     #$20
                MX      %00
:cr_next        LDA     CN_MSK                  ; the next row follows the mask
                CLC
                ADC     CN_RB
                STA     CN_SRC
                LDA     CN_DST
                CLC
                ADC     #160
                STA     CN_DST
                DEC     CN_ROWS
                BNE     :cr_row
:cr_out         RTL

; void cine_copy_rows(u8 *dst, const u8 *src, u16 n, u16 rows)
;
; rows lines of n bytes from one page to another, both a page line apart.
; By block moves (cine_move, below): whole lines all at once, shorter ones
; a line at a time; a few bytes a line by the loop.
;------------------------------------------------------------------------------
                FGX2_EXPORT cine_copy_rows
cine_copy_rows  LDA     4,S
                STA     CN_DST
                LDA     6,S
                STA     CN_DST+2
                LDA     8,S
                STA     CN_SRC
                LDA     10,S
                STA     CN_SRC+2
                LDA     12,S
                BNE     :cc_some
:cc_none        RTL
:cc_some        STA     CN_RB
                LSR
                STA     CN_N
                LDA     14,S
                BEQ     :cc_none
                STA     CN_ROWS
                LDA     CN_RB
                CMP     #160
                BEQ     :cc_whole
                CMP     #24
                BCC     :cc_row
                JSR     cine_move_banks
:cc_line        LDA     CN_RB
                DEC
                LDX     CN_SRC
                LDY     CN_DST
                JSR     cine_move
                LDA     CN_SRC
                CLC
                ADC     #160
                STA     CN_SRC
                LDA     CN_DST
                CLC
                ADC     #160
                STA     CN_DST
                DEC     CN_ROWS
                BNE     :cc_line
                RTL
:cc_whole       JSR     cine_move_banks
                LDA     CN_ROWS                 ; rows * 160 - 1 bytes more than one
                ASL
                ASL
                ASL
                ASL
                ASL
                STA     CN_N
                ASL
                ASL
                CLC
                ADC     CN_N
                DEC
                LDX     CN_SRC
                LDY     CN_DST
                JSR     cine_move
                RTL
:cc_row         LDY     #0
                LDX     CN_N
                BEQ     :cc_tail
:cc_words       LDA     [CN_SRC],Y
                STA     [CN_DST],Y
                INY
                INY
                DEX
                BNE     :cc_words
:cc_tail        LDA     CN_RB
                LSR
                BCC     :cc_next
                SEP     #$20
                MX      %10
                LDA     [CN_SRC],Y
                STA     [CN_DST],Y
                REP     #$20
                MX      %00
:cc_next        LDA     CN_SRC
                CLC
                ADC     #160
                STA     CN_SRC
                LDA     CN_DST
                CLC
                ADC     #160
                STA     CN_DST
                DEC     CN_ROWS
                BNE     :cc_row
                RTL

; Block moves between any two banks. MVN has its banks in the instruction,
; so the instruction is in memory that can be written: cine_mvn in the
; data segment (src/cine/mvn.c: a spare byte, MVN, RTL). cine_move_banks
; puts the banks of CN_SRC and CN_DST into it; cine_move then moves A + 1
; bytes from offset X to offset Y (and leaves X and Y past them), going
; there with an RTL and coming back by its RTL. Near calls, from this file.
;------------------------------------------------------------------------------
cine_move_banks SEP     #$20
                MX      %10
                LDA     CN_DST+2
                STA     cine_mvn+2
                LDA     CN_SRC+2
                STA     cine_mvn+3
                REP     #$20
                MX      %00
                RTS

cine_move       PHB                             ; (MVN leaves the destination's bank in B)
                PHK                             ; to come back to :cm_back
                PER     :cm_back-1
                PHB                             ; to go to cine_mvn + 1, in the data bank
                PEA     cine_mvn
                RTL
:cm_back        PLB
                RTS

; void cine_span(u8 *dst, const u8 *pix, const u8 *msk, u16 n, u16 rows, u16 stride)
;
; The same two loops for the introduction (src/cine/stage.c), whose shapes
; keep their pixels and their mask apart: rows rows of n bytes onto a page
; at dst, a page line apart; pix and msk go on by stride a row. With msk
; 0 the shape has no mask and its bytes are copied.
;------------------------------------------------------------------------------
CN_STRIDE       EQU     $12

                FGX2_EXPORT cine_span
cine_span       LDA     4,S
                STA     CN_DST
                LDA     6,S
                STA     CN_DST+2
                LDA     8,S
                STA     CN_SRC
                LDA     10,S
                STA     CN_SRC+2
                LDA     12,S
                STA     CN_MSK
                LDA     14,S
                STA     CN_MSK+2
                LDA     16,S
                BEQ     :cs_out
                STA     CN_RB
                LSR
                STA     CN_N
                LDA     18,S
                BEQ     :cs_out
                STA     CN_ROWS
                LDA     20,S
                STA     CN_STRIDE
                LDA     CN_MSK
                ORA     CN_MSK+2
                BEQ     :cs_copy
:cs_row         LDY     #0
                LDX     CN_N
                BEQ     :cs_tail
:cs_words       LDA     [CN_MSK],Y              ; (a shape's pixels are 0 where its mask is:
                BEQ     :cs_skip                ; nothing of it in this word, most often)
                EOR     #$FFFF
                AND     [CN_DST],Y
                ORA     [CN_SRC],Y
                STA     [CN_DST],Y
:cs_skip        INY
                INY
                DEX
                BNE     :cs_words
:cs_tail        LDA     CN_RB
                LSR
                BCC     :cs_next
                SEP     #$20
                MX      %10
                LDA     [CN_DST],Y
                EOR     [CN_SRC],Y
                AND     [CN_MSK],Y
                EOR     [CN_DST],Y
                STA     [CN_DST],Y
                REP     #$20
                MX      %00
:cs_next        LDA     CN_SRC
                CLC
                ADC     CN_STRIDE
                STA     CN_SRC
                LDA     CN_MSK
                CLC
                ADC     CN_STRIDE
                STA     CN_MSK
                LDA     CN_DST
                CLC
                ADC     #160
                STA     CN_DST
                DEC     CN_ROWS
                BNE     :cs_row
:cs_out         RTL

:cs_copy        LDA     CN_RB                   ; no mask: block moves, if the rows are long enough
                CMP     #24
                BCC     :cs_crow
                JSR     cine_move_banks
                LDA     CN_RB
                CMP     #160
                BNE     :cs_cline
                CMP     CN_STRIDE
                BNE     :cs_cline
                LDA     CN_ROWS                 ; a whole page's lines one after another: all at once
                ASL
                ASL
                ASL
                ASL
                ASL
                STA     CN_N
                ASL
                ASL
                CLC
                ADC     CN_N
                DEC
                LDX     CN_SRC
                LDY     CN_DST
                JSR     cine_move
                RTL
:cs_cline       LDA     CN_RB
                DEC
                LDX     CN_SRC
                LDY     CN_DST
                JSR     cine_move
                LDA     CN_SRC
                CLC
                ADC     CN_STRIDE
                STA     CN_SRC
                LDA     CN_DST
                CLC
                ADC     #160
                STA     CN_DST
                DEC     CN_ROWS
                BNE     :cs_cline
                RTL
:cs_crow        LDY     #0
                LDX     CN_N
                BEQ     :cs_ctail
:cs_cwords      LDA     [CN_SRC],Y
                STA     [CN_DST],Y
                INY
                INY
                DEX
                BNE     :cs_cwords
:cs_ctail       LDA     CN_RB
                LSR
                BCC     :cs_cnext
                SEP     #$20
                MX      %10
                LDA     [CN_SRC],Y
                STA     [CN_DST],Y
                REP     #$20
                MX      %00
:cs_cnext       LDA     CN_SRC
                CLC
                ADC     CN_STRIDE
                STA     CN_SRC
                LDA     CN_DST
                CLC
                ADC     #160
                STA     CN_DST
                DEC     CN_ROWS
                BNE     :cs_crow
                RTL

; void cine_fill_rows(u8 *dst, u16 value, u16 n, u16 rows)
;
; rows lines of n bytes at dst, a page line apart, all set to the low byte
; of value.
;------------------------------------------------------------------------------
                FGX2_EXPORT cine_fill_rows
cine_fill_rows  LDA     4,S
                STA     CN_DST
                LDA     6,S
                STA     CN_DST+2
                LDA     8,S
                AND     #$00FF
                STA     CN_SRC
                XBA
                ORA     CN_SRC
                STA     CN_SRC                  ; the byte, twice
                LDA     10,S
                BEQ     :cf_out
                STA     CN_RB
                LSR
                STA     CN_N
                LDA     12,S
                BEQ     :cf_out
                STA     CN_ROWS
:cf_row         LDY     #0
                LDX     CN_N
                BEQ     :cf_tail
                LDA     CN_SRC
:cf_words       STA     [CN_DST],Y
                INY
                INY
                DEX
                BNE     :cf_words
:cf_tail        LDA     CN_RB
                LSR
                BCC     :cf_next
                SEP     #$20
                MX      %10
                LDA     CN_SRC
                STA     [CN_DST],Y
                REP     #$20
                MX      %00
:cf_next        LDA     CN_DST
                CLC
                ADC     #160
                STA     CN_DST
                DEC     CN_ROWS
                BNE     :cf_row
:cf_out         RTL

; void cine_shift_rows(u8 *dst, const u8 *src, u16 rb, u16 rows)
;
; rows rows of rb bytes at src, one after another, moved half a byte (a
; pixel) to the right into rows of rb + 1 bytes at dst: a shape as it lies
; at an odd x (src/cine/stage.c keeps such a copy of a shape once it has
; been drawn there). The half bytes at the two ends are 0.
;------------------------------------------------------------------------------
CN_PREV         EQU     $14

                FGX2_EXPORT cine_shift_rows
cine_shift_rows LDA     4,S
                STA     CN_DST
                LDA     6,S
                STA     CN_DST+2
                LDA     8,S
                STA     CN_SRC
                LDA     10,S
                STA     CN_SRC+2
                LDA     12,S
                BEQ     :sr_out
                STA     CN_RB
                LDA     14,S
                BEQ     :sr_out
                STA     CN_ROWS
:sr_row         LDY     #0
                STZ     CN_PREV
                SEP     #$20
                MX      %10
:sr_byte        LDA     [CN_SRC],Y
                PHA
                LSR
                LSR
                LSR
                LSR
                ORA     CN_PREV
                STA     [CN_DST],Y
                PLA
                ASL
                ASL
                ASL
                ASL
                STA     CN_PREV
                INY
                CPY     CN_RB
                BCC     :sr_byte
                LDA     CN_PREV
                STA     [CN_DST],Y
                REP     #$20
                MX      %00
                LDA     CN_SRC
                CLC
                ADC     CN_RB
                STA     CN_SRC
                LDA     CN_DST
                SEC                             ; (rb + 1)
                ADC     CN_RB
                STA     CN_DST
                DEC     CN_ROWS
                BNE     :sr_row
:sr_out         RTL

; void cine_runs(u8 *dst, const u8 *pix, const u8 *msk, const u8 *runs, u16 rows, u16 stride,
;                u16 first, u16 end, u16 odd, u16 skip, u16 rb)
;
; A shape onto a page by its runs (tools/u6/shapes.py run_table: for each
; row, which stretches of its bytes are wholly the shape's, kind 1, and are
; copied, and which go through the mask, kind 2; the rest is not touched).
; rows rows; pix and msk go on by stride a row, dst by a page line. Of each
; row only the bytes first to end - 1 are drawn (what is cut off at the
; page's sides is outside them), and dst, pix and msk are where byte
; `first` is. skip: rows of runs to pass over before the first row drawn
; (rows cut off above the page). odd: 1 if pix and msk are the shape a
; pixel to the right (cine_shift_rows): the runs are the shape's own, and
; a copied stretch s to e is there the bytes s + 1 to e - 1, with a masked
; byte on each side; a masked stretch is a byte longer. runs 0: a shape
; with no mask, every row one copied stretch 0 to rb.
;------------------------------------------------------------------------------
CN_RUN          EQU     $16                     ; long pointer
CN_FIRST        EQU     $1A
CN_END          EQU     $1C
CN_S            EQU     $1E
CN_E            EQU     $20
CN_ODD          EQU     $22
CN_S0           EQU     $24
CN_E0           EQU     $26
CN_PLAIN        EQU     $28                     ; the row bytes of a shape with no runs, or 0

                FGX2_EXPORT cine_runs
cine_runs       LDA     4,S
                STA     CN_DST
                LDA     6,S
                STA     CN_DST+2
                LDA     8,S
                STA     CN_SRC
                LDA     10,S
                STA     CN_SRC+2
                LDA     12,S
                STA     CN_MSK
                LDA     14,S
                STA     CN_MSK+2
                LDA     16,S
                STA     CN_RUN
                LDA     18,S
                STA     CN_RUN+2
                LDA     22,S
                STA     CN_STRIDE
                LDA     24,S
                STA     CN_FIRST
                LDA     26,S
                STA     CN_END
                LDA     28,S
                STA     CN_ODD
                STZ     CN_PLAIN
                LDA     CN_RUN
                ORA     CN_RUN+2
                BNE     :ru_have
                LDA     32,S
                STA     CN_PLAIN
:ru_have        LDA     20,S
                BNE     :ru_some
                RTL
:ru_some        STA     CN_ROWS
                JSR     cine_move_banks
                LDA     CN_PLAIN
                BNE     :ru_row
                LDA     30,S                    ; rows of runs to pass over
                BEQ     :ru_row
                TAX
:ru_pass        LDA     [CN_RUN]
                TAY
                LDA     CN_RUN
                CLC
                ADC     #2
                STA     CN_RUN
                TYA
                BEQ     :ru_passed
                LDA     CN_RUN
                CLC
                ADC     #2
                STA     CN_RUN
                BRA     :ru_pass
:ru_passed      DEX
                BNE     :ru_pass
:ru_row         LDA     CN_PLAIN
                BEQ     :ru_run
                STZ     CN_S0                   ; no runs: one copied stretch
                STA     CN_E0
                JSR     ru_copy_run
                BRA     :ru_next
:ru_run         LDA     [CN_RUN]
                BEQ     :ru_end
                TAX
                AND     #$00FF
                STA     CN_S0
                LDY     #2
                LDA     [CN_RUN],Y
                STA     CN_E0
                LDA     CN_RUN
                CLC
                ADC     #4
                STA     CN_RUN
                TXA
                AND     #$FF00
                CMP     #$0100
                BNE     :ru_masked
                JSR     ru_copy_run
                BRA     :ru_run
:ru_masked      LDA     CN_S0
                STA     CN_S
                LDA     CN_E0
                CLC
                ADC     CN_ODD
                STA     CN_E
                JSR     ru_mask
                BRA     :ru_run
:ru_end         LDA     CN_RUN
                CLC
                ADC     #2
                STA     CN_RUN
:ru_next        LDA     CN_SRC
                CLC
                ADC     CN_STRIDE
                STA     CN_SRC
                LDA     CN_MSK
                CLC
                ADC     CN_STRIDE
                STA     CN_MSK
                LDA     CN_DST
                CLC
                ADC     #160
                STA     CN_DST
                DEC     CN_ROWS
                BNE     :ru_row
                RTL

; The copied stretch CN_S0 to CN_E0 of the row: as it is, or, a pixel to
; the right, its middle copied and a byte at each end through the mask.
ru_copy_run     LDA     CN_ODD
                BNE     :rc_odd
                LDA     CN_S0
                STA     CN_S
                LDA     CN_E0
                STA     CN_E
                JMP     ru_copy
:rc_odd         LDA     CN_S0
                STA     CN_S
                INC
                STA     CN_E
                JSR     ru_mask
                LDA     CN_S0
                INC
                STA     CN_S
                LDA     CN_E0
                STA     CN_E
                JSR     ru_copy
                LDA     CN_E0
                STA     CN_S
                INC
                STA     CN_E
                JMP     ru_mask

; Bytes CN_S to CN_E - 1 of the row, as far as they are among those drawn:
; their count to CN_N and their place from the row's pointers to Y; carry
; clear if there are none.
ru_clip         LDA     CN_S
                CMP     CN_FIRST
                BCS     :cl_left
                LDA     CN_FIRST
                STA     CN_S
:cl_left        LDA     CN_E
                CMP     CN_END
                BCC     :cl_right
                LDA     CN_END
                STA     CN_E
:cl_right       LDA     CN_E
                SEC
                SBC     CN_S
                BEQ     :cl_none
                BCC     :cl_none
                STA     CN_RB
                LDA     CN_S
                SEC
                SBC     CN_FIRST
                TAY
                SEC
                RTS
:cl_none        CLC
                RTS

ru_copy         JSR     ru_clip
                BCS     :co_some
                RTS
:co_some        LDA     CN_RB
                CMP     #24
                BCC     :co_loop
                TYA                             ; a block move
                CLC
                ADC     CN_SRC
                TAX
                TYA
                CLC
                ADC     CN_DST
                TAY
                LDA     CN_RB
                DEC
                JMP     cine_move
:co_loop        LSR
                TAX
                BEQ     :co_tail
:co_words       LDA     [CN_SRC],Y
                STA     [CN_DST],Y
                INY
                INY
                DEX
                BNE     :co_words
:co_tail        LDA     CN_RB
                LSR
                BCC     :co_done
                SEP     #$20
                MX      %10
                LDA     [CN_SRC],Y
                STA     [CN_DST],Y
                REP     #$20
                MX      %00
:co_done        RTS

ru_mask         JSR     ru_clip
                BCS     :ma_some
                RTS
:ma_some        LDA     CN_RB
                LSR
                TAX
                BEQ     :ma_tail
:ma_words       LDA     [CN_MSK],Y
                BEQ     :ma_skip
                EOR     #$FFFF
                AND     [CN_DST],Y
                ORA     [CN_SRC],Y
                STA     [CN_DST],Y
:ma_skip        INY
                INY
                DEX
                BNE     :ma_words
:ma_tail        LDA     CN_RB
                LSR
                BCC     :ma_done
                SEP     #$20
                MX      %10
                LDA     [CN_DST],Y
                EOR     [CN_SRC],Y
                AND     [CN_MSK],Y
                EOR     [CN_DST],Y
                STA     [CN_DST],Y
                REP     #$20
                MX      %00
:ma_done        RTS

; void cine_glyph(u8 *row, const u8 *glyph, u16 w, u16 h, u16 x, u16 font, u16 window)
;
; A character of the font (src/cine/text.c: w by h bytes, a pixel each)
; onto a page: its top row is the page line at row, its left pixel x.
; font: the two numbers the font's glyphs are drawn in, ink in the low
; byte and paper in the high; window: what they become, the same way.
; Any other number is itself. Every pixel is written.
;
; void cine_glyph_in(row, glyph, w, h, x, font, window, u16 stride): the
; same where the rows are stride bytes apart (the ending's text box).
;------------------------------------------------------------------------------
                FGX2_EXPORT cine_glyph_in
cine_glyph_in   LDA     22,S
                STA     CN_STRIDE
                BRA     gl_any
                FGX2_EXPORT cine_glyph
cine_glyph      LDA     #160
                STA     CN_STRIDE
gl_any          LDA     4,S
                STA     CN_DST
                LDA     6,S
                STA     CN_DST+2
                LDA     8,S
                STA     CN_SRC
                LDA     10,S
                STA     CN_SRC+2
                LDA     12,S
                BNE     :gl_wide
:gl_none        RTL
:gl_wide        STA     CN_N
                LDA     14,S
                BEQ     :gl_none
                STA     CN_ROWS
                LDA     16,S
                STA     CN_S
                LDA     18,S
                STA     CN_E
                LDA     20,S
                STA     CN_S0
:gl_row         LDA     CN_S
                AND     #1
                STA     CN_ODD
                LDA     CN_S
                LSR
                TAY
                LDX     CN_N
                SEP     #$20
                MX      %10
:gl_pixel       LDA     [CN_SRC]
                INC     CN_SRC
                BNE     :gl_same
                INC     CN_SRC+1
:gl_same        CMP     CN_E
                BNE     :gl_paper
                LDA     CN_S0
                BRA     :gl_put
:gl_paper       CMP     CN_E+1
                BNE     :gl_put
                LDA     CN_S0+1
:gl_put         AND     #$0F
                STA     CN_PREV
                LDA     CN_ODD
                BNE     :gl_low
                LDA     CN_PREV                 ; the left pixel of a byte
                ASL
                ASL
                ASL
                ASL
                STA     CN_PREV
                LDA     [CN_DST],Y
                AND     #$0F
                ORA     CN_PREV
                STA     [CN_DST],Y
                INC     CN_ODD
                BRA     :gl_next
:gl_low         LDA     [CN_DST],Y              ; the right one
                AND     #$F0
                ORA     CN_PREV
                STA     [CN_DST],Y
                INY
                STZ     CN_ODD
:gl_next        DEX
                BNE     :gl_pixel
                REP     #$20
                MX      %00
                LDA     CN_DST
                CLC
                ADC     CN_STRIDE
                STA     CN_DST
                DEC     CN_ROWS
                BNE     :gl_row
                RTL

; u16 cine_differ(const u8 *a, const u8 *b, u16 n, u16 rows, u16 *box)
;
; Where two pages are not the same: n bytes a row, rows rows (a page line
; apart) from a and from b. 0 if they are the same throughout; else 1, and
; box is the smallest rectangle with every byte that differs in it: its
; first byte and row, and one past its last byte and row, counted from a.
;
; The first row that differs is looked for from the top and the last from
; the bottom, every byte of them; the rows between are only looked at
; outside the bytes the rectangle has by then.
;------------------------------------------------------------------------------
DF_TMP          EQU     $14
DF_L            EQU     $1A
DF_R            EQU     $1C
DF_T            EQU     $1E
DF_B            EQU     $20
DF_ROW          EQU     $22
DF_C            EQU     $24
DF_LIM          EQU     $26
DF_PA           EQU     $28                     ; long pointers: the corners
DF_PB           EQU     $2C

                FGX2_EXPORT cine_differ
cine_differ     LDA     4,S
                STA     DF_PA
                LDA     6,S
                STA     DF_PA+2
                LDA     8,S
                STA     DF_PB
                LDA     10,S
                STA     DF_PB+2
                LDA     12,S
                STA     CN_N
                BEQ     :same
                LDA     14,S
                STA     CN_ROWS
                BEQ     :same
                STZ     DF_ROW
:top            LDA     DF_ROW
                JSR     df_at
                LDA     CN_N
                STA     DF_LIM
                JSR     df_left
                BCS     :first
                INC     DF_ROW
                LDA     DF_ROW
                CMP     CN_ROWS
                BCC     :top
:same           LDA     #0
                RTL
:first          LDA     DF_ROW
                STA     DF_T
                INC
                STA     DF_B
                LDA     DF_C
                STA     DF_L
                STA     DF_LIM
                JSR     df_right                ; (there is one: that byte, if no other)
                LDA     DF_C
                INC
                STA     DF_R
                LDA     CN_ROWS                 ; from the bottom, the last row that differs
                DEC
                STA     DF_ROW
:bottom         LDA     DF_ROW
                CMP     DF_B
                BCC     :between                ; (none below the first)
                JSR     df_at
                LDA     CN_N
                STA     DF_LIM
                JSR     df_left
                BCS     :last
                DEC     DF_ROW
                BRA     :bottom
:last           LDA     DF_ROW
                INC
                STA     DF_B
                LDA     DF_C
                CMP     DF_L
                BCS     :last_right
                STA     DF_L
:last_right     LDA     DF_R
                STA     DF_LIM
                JSR     df_right
                BCC     :between
                LDA     DF_C
                INC
                CMP     DF_R
                BCC     :between
                STA     DF_R
:between        LDA     DF_T                    ; the rows between: only what is outside
                INC
                STA     DF_ROW
:row            LDA     DF_ROW
                INC
                CMP     DF_B
                BCS     :done
                LDA     DF_ROW
                JSR     df_at
                LDA     DF_L
                STA     DF_LIM
                BEQ     :row_right
                JSR     df_left
                BCC     :row_right
                LDA     DF_C
                STA     DF_L
:row_right      LDA     DF_R
                CMP     CN_N
                BCS     :row_next
                STA     DF_LIM
                JSR     df_right
                BCC     :row_next
                LDA     DF_C
                INC
                CMP     DF_R
                BCC     :row_next
                STA     DF_R
:row_next       INC     DF_ROW
                BRA     :row
:done           LDA     16,S
                STA     CN_DST
                LDA     18,S
                STA     CN_DST+2
                LDA     DF_L
                STA     [CN_DST]
                LDY     #2
                LDA     DF_T
                STA     [CN_DST],Y
                LDY     #4
                LDA     DF_R
                STA     [CN_DST],Y
                LDY     #6
                LDA     DF_B
                STA     [CN_DST],Y
                LDA     #1
                RTL

; CN_DST and CN_SRC to row A of the two.
df_at           ASL
                ASL
                ASL
                ASL
                ASL
                STA     DF_TMP
                ASL
                ASL
                CLC
                ADC     DF_TMP
                STA     DF_TMP
                CLC
                ADC     DF_PA
                STA     CN_DST
                LDA     DF_PA+2
                STA     CN_DST+2
                LDA     DF_TMP
                CLC
                ADC     DF_PB
                STA     CN_SRC
                LDA     DF_PB+2
                STA     CN_SRC+2
                RTS

; The row's bytes 0 to DF_LIM - 1 from the left: carry set and DF_C the
; first that differs, or carry clear.
df_left         LDY     #0
                LDA     DF_LIM
                LSR
                BEQ     :dl_tail
                TAX
:dl_word        LDA     [CN_DST],Y
                CMP     [CN_SRC],Y
                BNE     :dl_hit
                INY
                INY
                DEX
                BNE     :dl_word
:dl_tail        LDA     DF_LIM
                LSR
                BCC     :dl_none
                LDA     [CN_DST],Y
                EOR     [CN_SRC],Y
                AND     #$00FF
                BNE     :dl_got
:dl_none        CLC
                RTS
:dl_hit         EOR     [CN_SRC],Y
                AND     #$00FF
                BNE     :dl_got
                INY
:dl_got         STY     DF_C
                SEC
                RTS

; The row's bytes CN_N - 1 down to DF_LIM (or a byte below it) from the
; right: carry set and DF_C the last that differs, or carry clear.
df_right        LDA     CN_N
                LSR
                BCC     :dr_even
                LDA     CN_N
                DEC
                TAY
                CMP     DF_LIM
                BCC     :dr_none
                LDA     [CN_DST],Y
                EOR     [CN_SRC],Y
                AND     #$00FF
                BNE     :dr_got
:dr_even        LDA     DF_LIM
                AND     #$FFFE
                STA     DF_TMP
                LDA     CN_N
                AND     #$FFFE
                TAY
                SEC
                SBC     DF_TMP
                BCC     :dr_none
                BEQ     :dr_none
                LSR
                TAX
:dr_word        DEY
                DEY
                LDA     [CN_DST],Y
                CMP     [CN_SRC],Y
                BNE     :dr_hit
                DEX
                BNE     :dr_word
:dr_none        CLC
                RTS
:dr_hit         EOR     [CN_SRC],Y
                AND     #$FF00
                BEQ     :dr_got
                INY
:dr_got         STY     DF_C
                SEC
                RTS

; u16 cine_same(const void *a, const void *b, u16 words): 1 if the two are
; the same, words words of them, looked at from the last back (what
; src/cine/stage.c compares differs at its end, if it does).
;------------------------------------------------------------------------------
                FGX2_EXPORT cine_same
cine_same       LDA     4,S
                STA     CN_DST
                LDA     6,S
                STA     CN_DST+2
                LDA     8,S
                STA     CN_SRC
                LDA     10,S
                STA     CN_SRC+2
                LDA     12,S
                ASL
                TAY
                BEQ     :sm_yes
:sm_word        DEY
                DEY
                LDA     [CN_DST],Y
                CMP     [CN_SRC],Y
                BNE     :sm_no
                TYA
                BNE     :sm_word
:sm_yes         LDA     #1
                RTL
:sm_no          LDA     #0
                RTL

; u16 cine_dissolve_some(u16 *state, u16 count)
;
; cine_dissolve's loop (src/cine/cine.c): the register state[0] with the
; taps state[1] gives every number from 1 up once; each that is no more
; than n (state[2]) is a pixel of a rectangle w wide (state[3]) at left,
; top (state[4], [5]), counted along its rows, which is copied from the
; work page to the screen. After count of them (0: never) the register is
; put back in state[0] and 0 returned; 1 when it has been all the way
; round.
;------------------------------------------------------------------------------
DS_V            EQU     $1A
DS_TAP          EQU     $1C
DS_N            EQU     $1E
DS_W7           EQU     $20
DS_LEFT         EQU     $22
DS_TOP          EQU     $24
DS_D            EQU     $26
DS_Q            EQU     $28
DS_REM          EQU     $2A
DS_CNT          EQU     $2C
DS_LEFTN        EQU     $2E
DS_M            EQU     $30
DS_STOP         EQU     $32
DS_X            EQU     $34
DS_T            EQU     $14

                FGX2_EXPORT cine_dissolve_some
cine_dissolve_some
                LDA     4,S
                STA     CN_SRC
                LDA     6,S
                STA     CN_SRC+2
                LDA     8,S
                STA     DS_CNT
                STA     DS_LEFTN
                STZ     DS_STOP
                LDA     [CN_SRC]
                STA     DS_V
                LDY     #2
                LDA     [CN_SRC],Y
                STA     DS_TAP
                LDY     #4
                LDA     [CN_SRC],Y
                STA     DS_N
                LDY     #6
                LDA     [CN_SRC],Y
                ASL
                ASL
                ASL
                ASL
                ASL
                ASL
                ASL
                STA     DS_W7                   ; (w is 320 at most: 128 of them fit)
                LDY     #8
                LDA     [CN_SRC],Y
                STA     DS_LEFT
                LDY     #10
                LDA     [CN_SRC],Y
                STA     DS_TOP
                LDA     gr_back
                STA     CN_MSK
                LDA     gr_back+2
                STA     CN_MSK+2
                LDA     gr_screen
                STA     CN_DST
                LDA     gr_screen+2
                STA     CN_DST+2
:ds_loop        LDA     DS_V
                DEC
                CMP     DS_N
                BCS     :ds_step                ; not a pixel of the rectangle
                STA     DS_REM                  ; its row and column: divided by w
                LDA     DS_W7
                STA     DS_D
                STZ     DS_Q
                LDX     #8
:ds_div         LDA     DS_REM
                CMP     DS_D
                BCC     :ds_less
                SBC     DS_D
                STA     DS_REM
:ds_less        ROL     DS_Q
                LSR     DS_D
                DEX
                BNE     :ds_div
                LDA     DS_Q
                CLC
                ADC     DS_TOP
                ASL
                ASL
                ASL
                ASL
                ASL
                STA     DS_T
                ASL
                ASL
                CLC
                ADC     DS_T
                STA     DS_T                    ; the line's place: 160 times it
                LDA     DS_REM
                CLC
                ADC     DS_LEFT
                STA     DS_X
                LSR
                CLC
                ADC     DS_T
                TAY
                LDA     DS_X
                LSR                             ; carry: the right pixel of the byte
                SEP     #$20
                MX      %10
                LDA     #$F0
                BCC     :ds_half
                LDA     #$0F
:ds_half        STA     DS_M
                LDA     [CN_MSK],Y
                EOR     [CN_DST],Y
                AND     DS_M
                EOR     [CN_DST],Y
                STA     [CN_DST],Y
                REP     #$20
                MX      %00
                LDA     DS_CNT
                BEQ     :ds_step
                DEC     DS_LEFTN
                BNE     :ds_step
                INC     DS_STOP
:ds_step        LSR     DS_V
                BCC     :ds_stepped
                LDA     DS_V
                EOR     DS_TAP
                STA     DS_V
:ds_stepped     LDA     DS_V
                CMP     #1
                BEQ     :ds_done
                LDA     DS_STOP
                BEQ     :ds_loop
                LDA     DS_V
                STA     [CN_SRC]
                LDA     #0
                RTL
:ds_done        STA     [CN_SRC]
                LDA     #1
                RTL

; void cine_nibble_rows(u8 *out, const u8 *in, u16 m, u16 rows)
;
; A copy that lands half a byte from where it came (src/cine/stage.c
; copy_pixels): rows rows of m bytes, a page line apart, each the low half
; of in's byte at its place and the high half of the next one.
;------------------------------------------------------------------------------
                FGX2_EXPORT cine_nibble_rows
cine_nibble_rows
                LDA     4,S
                STA     CN_DST
                LDA     6,S
                STA     CN_DST+2
                LDA     8,S
                STA     CN_SRC
                LDA     10,S
                STA     CN_SRC+2
                LDA     12,S
                STA     CN_N
                BEQ     :nb_out
                LDA     14,S
                STA     CN_ROWS
                BEQ     :nb_out
:nb_row         LDY     #0
                LDX     CN_N
                DEX
                BEQ     :nb_last
:nb_byte        LDA     [CN_SRC],Y
                XBA
                LSR
                LSR
                LSR
                LSR
                STA     [CN_DST],Y              ; (and the byte after it, which the next one puts right)
                INY
                DEX
                BNE     :nb_byte
:nb_last        LDA     [CN_SRC],Y
                XBA
                LSR
                LSR
                LSR
                LSR
                SEP     #$20
                MX      %10
                STA     [CN_DST],Y
                REP     #$20
                MX      %00
                LDA     CN_SRC
                CLC
                ADC     #160
                STA     CN_SRC
                LDA     CN_DST
                CLC
                ADC     #160
                STA     CN_DST
                DEC     CN_ROWS
                BNE     :nb_row
:nb_out         RTL
