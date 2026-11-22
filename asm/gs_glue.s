;==============================================================================
; gs_glue.s - GS/OS and Toolbox calls for fcc code under GS/OS
; (include/gsos.h; src/platform/gsos/gsos.c holds the statics used here).
;
; fcc functions: JSL in, M/X 16-bit, arguments on the stack above the 3-byte
; return address (a pointer is 4 bytes: offset, then bank and pad), result
; in A, RTL out; the caller pops its arguments. DBR = the data segment.
; GT_PTR is fcc's caller-saved scratch pointer (_fcc_ptr, $E8-$EB of D).
;==============================================================================

                MX      %00
GT_PTR          EQU     $E8

; unsigned gsos_call(unsigned num, void *parms): the stack interface; GS/OS
; pops the call number and pointer. Result: the GS/OS error (0: none).
                FGX2_EXPORT gsos_call
gsos_call       LDA     8,S                     ; parms bank (+ pad)
                AND     #$00FF
                PHA
                LDA     8,S                     ; parms offset (6,S before)
                PHA
                LDA     8,S                     ; num (4,S before)
                PHA
                JSL     $E100B0
                RTL

; unsigned gs_tool_call(unsigned num, const unsigned *in, unsigned nin,
;                       unsigned *out, unsigned nout): the Toolbox
; dispatcher. Pushes nout words of result space, then in[0..nin-1] in
; order (a long goes in as its high word first), calls tool num (function
; << 8 | tool set), then pulls the results into out[0..nout-1] (a long
; comes out low word first). Result: the tool error (0: none).
                FGX2_EXPORT gs_tool_call
gs_tool_call    LDA     4,S
                STA     gs_t_num
                LDA     6,S
                STA     gs_t_in
                LDA     8,S
                STA     gs_t_in+2
                LDA     10,S
                STA     gs_t_nin
                LDA     12,S
                STA     gs_t_out
                LDA     14,S
                STA     gs_t_out+2
                LDA     16,S
                STA     gs_t_nout
                LDX     gs_t_nout               ; result space
:space          BEQ     :args
                PEA     0
                DEX
                BRA     :space
:args           LDA     gs_t_in
                STA     GT_PTR
                LDA     gs_t_in+2
                STA     GT_PTR+2
                LDY     #0
                LDX     gs_t_nin
:push           BEQ     :call
                LDA     [GT_PTR],Y
                PHA
                INY
                INY
                DEX
                BRA     :push
:call           LDX     gs_t_num
                JSL     $E10000
                STA     gs_t_err
                LDA     gs_t_out
                STA     GT_PTR
                LDA     gs_t_out+2
                STA     GT_PTR+2
                LDY     #0
                LDX     gs_t_nout
:pull           BEQ     :done
                PLA
                STA     [GT_PTR],Y
                INY
                INY
                DEX
                BRA     :pull
:done           LDA     gs_t_err
                RTL

; void port_exit_to_loader(int code): leave from any depth: the code to
; gs_exit_code, then QuitGS.
                FGX2_EXPORT port_exit_to_loader
port_exit_to_loader
                LDA     4,S
                STA     gs_exit_code
                LDA     #0
                SEP     #$20
                MX      %10
                PHB
                PLA
                REP     #$20
                MX      %00
                PHA
                PEA     gs_quit_parms
                PEA     $2029
                JSL     $E100B0
:hang           BRA     :hang

; void gs_shield(short top, short left, short bottom, short right) and
; void gs_unshield(void): QuickDraw II's ShieldCursor and UnshieldCursor
; (TN #34): on QuickDraw's direct page (gs_qd_dp), whose $00-$1B ShieldCursor takes
; as MinRect, ImageRef and BoundsRect, so they are saved and restored.
QD_SHIELD       EQU     $E01E98
QD_UNSHIELD     EQU     $E01E9C
                FGX2_EXPORT gs_shield
gs_shield       LDA     4,S                     ; the rectangle, while the
                STA     gs_shield_rect          ; arguments are at 4,S up
                LDA     6,S
                STA     gs_shield_rect+2
                LDA     8,S
                STA     gs_shield_rect+4
                LDA     10,S
                STA     gs_shield_rect+6
                PHB
                PHD
                PHP
                REP     #$30
                PHB                             ; a copy, for after the call
                LDA     gs_qd_dp
                TCD
                LDX     #0
:save           LDA     $00,X                   ; MinRect $00-$07, ImageRef
                STA     gs_qd_save,X            ; $0E-$11, BoundsRect $14-$1B
                INX
                INX
                CPX     #$1C
                BCC     :save
                LDX     #0
:rect           LDA     gs_shield_rect,X
                STA     $00,X
                INX
                INX
                CPX     #8
                BCC     :rect
                LDA     #$2000
                STA     $0E
                LDA     #$00E1
                STA     $10
                STZ     $14                     ; BoundsRect = (0,0)-(200,320)
                STZ     $16
                LDA     #200
                STA     $18
                LDA     #320
                STA     $1A
                LDX     #$200                   ; DirtyFlags, third QD page
                LDA     $EC,X
                AND     #$8000
                STA     $EC,X
                JSL     QD_SHIELD
                REP     #$30
                PLB                             ; the data bank, D again (in
                LDA     gs_qd_dp                ; case ShieldCursor changed them)
                TCD
                LDX     #0
:restore        LDA     gs_qd_save,X
                STA     $00,X
                INX
                INX
                CPX     #$1C
                BCC     :restore
                PLP
                PLD
                PLB
                RTL

                FGX2_EXPORT gs_unshield
gs_unshield     PHB
                PHD
                PHP
                REP     #$30
                LDA     gs_qd_dp
                TCD
                JSL     QD_UNSHIELD
                PLP
                PLD
                PLB
                RTL

; void gs_colours(unsigned short text_bg, unsigned short border): the
; text screen's colours ($E0C022: text in the high nibble, background in
; the low) and the border's (the low nibble of $E0C034, 0-15; its high
; nibble is the clock chip's and is kept). Byte stores: $C023 and $C035
; beside them are the interrupt and shadow registers.
                FGX2_EXPORT gs_colours
gs_colours      PHP                             ; (the arguments now at 5,S and 7,S)
                SEP     #$20
                MX      %10
                LDA     5,S
                STAL    $E0C022
                LDAL    $E0C034
                AND     #$F0
                ORA     7,S
                STAL    $E0C034
                PLP
                MX      %00
                RTL

; void far_clear(void *p, unsigned long size): size bytes (even, at most
; 65536, inside one bank) at p to 0, for far_alloc (src/engine/farmem.c).
; fcc's own loop took half a second a bank at 2.8 MHz.
                FGX2_EXPORT far_clear
far_clear       LDA     4,S
                STA     $00
                LDA     6,S
                STA     $02
                LDA     10,S                    ; size / 2: words
                LSR
                LDA     8,S
                ROR
                TAX
                BEQ     :fc_out
                LDY     #0
                LDA     #0
:fc_word        STA     [$00],Y
                INY
                INY
                DEX
                BNE     :fc_word
:fc_out         RTL
