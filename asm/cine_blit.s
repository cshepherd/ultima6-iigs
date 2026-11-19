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
:cr_words       LDA     [CN_DST],Y
                EOR     [CN_SRC],Y
                AND     [CN_MSK],Y
                EOR     [CN_DST],Y
                STA     [CN_DST],Y
                INY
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
                BEQ     :cc_out
                STA     CN_RB
                LSR
                STA     CN_N
                LDA     14,S
                BEQ     :cc_out
                STA     CN_ROWS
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
:cc_out         RTL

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
:cs_words       LDA     [CN_DST],Y
                EOR     [CN_SRC],Y
                AND     [CN_MSK],Y
                EOR     [CN_DST],Y
                STA     [CN_DST],Y
                INY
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

:cs_copy        LDY     #0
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
                BNE     :cs_copy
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
