;==============================================================================
; cine_intro.s - the introduction's own loops (src/cine/stage.c, src/intro):
; its random numbers, the television's snow and the liquid in the gypsy's
; flask. On the ST each is a multiply or a few shifts a pixel; in C here
; they were most of a second a picture.
;
; fcc functions, as asm/cine_blit.s has it.
;==============================================================================

                MX      %00

IN_DST          EQU     $00                     ; long pointers
IN_SRC          EQU     $04
IN_N            EQU     $0E
IN_ROWS         EQU     $10
FL_PAT          EQU     $30                     ; the flask's 16 colours
FL_LF           EQU     $40                     ; and its shift register
FL_HI           EQU     $44
RN              EQU     $48                     ; five bytes
SN_BITS         EQU     $4E
SN_COLS         EQU     $50

; u16 sg_rand15(void)
;
; Rand15, U.PRG text+0xcdaa: the seed times $41C64E6D and $3039 more, and
; its bits 16 to 30. The product is four of sg_rand_tab's (b * $41C64E6D,
; b 0 to 255: src/cine/stage.c makes it), one for each byte of the seed,
; each a byte further up.
;------------------------------------------------------------------------------
                FGX2_EXPORT sg_rand15
sg_rand15       JSR     rn_next
                RTL

rn_next         LDA     sg_seed_value
                AND     #$00FF
                ASL
                ASL
                TAX
                LDA     sg_rand_tab,X
                STA     RN
                LDA     sg_rand_tab+2,X
                STA     RN+2
                STZ     RN+4
                LDA     sg_seed_value+1
                AND     #$00FF
                ASL
                ASL
                TAX
                CLC
                LDA     RN+1
                ADC     sg_rand_tab,X
                STA     RN+1
                LDA     RN+3
                ADC     sg_rand_tab+2,X
                STA     RN+3
                LDA     sg_seed_value+2
                AND     #$00FF
                ASL
                ASL
                TAX
                CLC
                LDA     RN+2
                ADC     sg_rand_tab,X
                STA     RN+2
                LDA     sg_seed_value+3
                AND     #$00FF
                ASL
                ASL
                TAX
                CLC
                LDA     RN+3
                ADC     sg_rand_tab,X
                STA     RN+3
                CLC
                LDA     RN
                ADC     #$3039
                STA     sg_seed_value
                LDA     RN+2
                ADC     #0
                STA     sg_seed_value+2
                AND     #$7FFF
                RTS

; void cine_snow(u8 *row, u16 cols, u16 rows)
;
; AnimBlitStrip's snow (src/intro/intro.c): rows of cols groups of eight
; pixels (four bytes) from row, a page line apart; each group from the low
; byte of a random number, two bits a byte from the top down: $80 the left
; pixel white (15), $40 the right.
;------------------------------------------------------------------------------
                FGX2_EXPORT cine_snow
cine_snow       LDA     4,S
                STA     IN_DST
                LDA     6,S
                STA     IN_DST+2
                LDA     8,S
                STA     SN_COLS
                BEQ     :sn_out
                LDA     10,S
                STA     IN_ROWS
                BEQ     :sn_out
:sn_row         LDY     #0
                LDA     SN_COLS
                STA     IN_N
:sn_col         PHY
                JSR     rn_next
                PLY
                STA     SN_BITS
                LDX     #4
                SEP     #$20
                MX      %10
:sn_byte        LDA     #0
                ASL     SN_BITS
                BCC     :sn_right
                LDA     #$F0
:sn_right       ASL     SN_BITS
                BCC     :sn_put
                ORA     #$0F
:sn_put         STA     [IN_DST],Y
                INY
                DEX
                BNE     :sn_byte
                REP     #$20
                MX      %00
                DEC     IN_N
                BNE     :sn_col
                LDA     IN_DST
                CLC
                ADC     #160
                STA     IN_DST
                DEC     IN_ROWS
                BNE     :sn_row
:sn_out         RTL

; void cine_flask(u8 *row, u16 bytes, u16 rows, const u8 *pattern, u32 *lfsr)
;
; FlaskDraw's liquid (src/intro/intro.c): rows of bytes bytes from row, a
; page line apart, every pixel pattern[n & 15] where n is the next number
; of the shift register (LFSR_next, U.PRG text+0xe574: doubled, and
; $1D872B41 turned over in it if a bit fell out of the top or nothing is
; left; n is its upper half).
;------------------------------------------------------------------------------
                FGX2_EXPORT cine_flask
cine_flask      LDA     4,S
                STA     IN_DST
                LDA     6,S
                STA     IN_DST+2
                LDA     8,S
                STA     IN_N
                BNE     :fl_some
:fl_none        RTL
:fl_some        LDA     10,S
                STA     IN_ROWS
                BEQ     :fl_none
                LDA     12,S
                STA     IN_SRC
                LDA     14,S
                STA     IN_SRC+2
                LDY     #14
:fl_pat         TYX
                LDA     [IN_SRC],Y
                STA     FL_PAT,X
                DEY
                DEY
                BPL     :fl_pat
                LDA     16,S
                STA     IN_SRC
                LDA     18,S
                STA     IN_SRC+2
                LDA     [IN_SRC]
                STA     FL_LF
                LDY     #2
                LDA     [IN_SRC],Y
                STA     FL_LF+2
:fl_row         LDY     #0
:fl_byte        ASL     FL_LF                   ; the left pixel
                ROL     FL_LF+2
                BCS     :fl_turn1
                LDA     FL_LF
                ORA     FL_LF+2
                BNE     :fl_have1
:fl_turn1       LDA     FL_LF
                EOR     #$2B41
                STA     FL_LF
                LDA     FL_LF+2
                EOR     #$1D87
                STA     FL_LF+2
:fl_have1       LDA     FL_LF+2
                AND     #$000F
                TAX
                LDA     FL_PAT,X
                ASL
                ASL
                ASL
                ASL
                AND     #$00F0
                STA     FL_HI
                ASL     FL_LF                   ; the right one
                ROL     FL_LF+2
                BCS     :fl_turn2
                LDA     FL_LF
                ORA     FL_LF+2
                BNE     :fl_have2
:fl_turn2       LDA     FL_LF
                EOR     #$2B41
                STA     FL_LF
                LDA     FL_LF+2
                EOR     #$1D87
                STA     FL_LF+2
:fl_have2       LDA     FL_LF+2
                AND     #$000F
                TAX
                LDA     FL_PAT,X
                AND     #$000F
                ORA     FL_HI
                SEP     #$20
                MX      %10
                STA     [IN_DST],Y
                REP     #$20
                MX      %00
                INY
                CPY     IN_N
                BCC     :fl_byte
                LDA     IN_DST
                CLC
                ADC     #160
                STA     IN_DST
                DEC     IN_ROWS
                BNE     :fl_row
                LDA     FL_LF                   ; the register as it is left
                STA     [IN_SRC]
                LDY     #2
                LDA     FL_LF+2
                STA     [IN_SRC],Y
                RTL
