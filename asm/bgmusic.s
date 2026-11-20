;==============================================================================
; bgmusic.s - calls into NinjaTracker's player where src/platform/iigs/bgmusic.c
; has put it. The player wants JSLs with 16-bit registers; it keeps its own
; data bank and direct page. Its address is not known until it is loaded,
; so each call here pushes where the player is to come back to and then
; "returns" into it (RTL with the entry's address, less one, on the stack).
;
; fcc functions: arguments on the stack above the 3-byte return address.
;==============================================================================

                MX      %00

; unsigned short ntp_prepare(unsigned long player, unsigned long tune, unsigned short doubled)
; The player's NTPprepare (its entry 0): 0, or its error (1 not a tune, 2 a
; version it does not know, 3 too many tracks to double). It leaves where
; the tune's instruments begin in music_tail: the tune's memory from there
; on is no longer needed.
                FGX2_EXPORT ntp_prepare
ntp_prepare     PHB
                PHD                             ; player 7,S 9,S; tune 11,S 13,S; doubled 15,S
                PHK
                PER     np_back-1               ; (three more: player 10,S 12,S)
                SEP     #$20
                MX      %10
                LDA     12,S
                PHA                             ; its bank
                REP     #$20
                MX      %00
                LDA     11,S
                DEC
                PHA                             ; its address, less one (tune 17,S 19,S; doubled 21,S)
                LDA     17,S
                TAX
                LDA     19,S
                TAY
                LDA     21,S
                RTL
np_back         REP     #$30
                BCS     :np_error
                STX     music_tail
                STY     music_tail+2
                LDA     #0
                BRA     :np_done
:np_error       AND     #$00FF
                BNE     :np_done
                LDA     #$00FF
:np_done        PLD
                PLB
                RTL

; unsigned short ntp_call(unsigned long player, unsigned short entry, unsigned short a)
; Any other of the player's entries (3 NTPplay, 18 NTPgetsongpos, 21
; NTPsetplayvolume ...), with `a` in A. What it leaves in A; X and Y go to
; music_regs.
                FGX2_EXPORT ntp_call
ntp_call        PHB
                PHD                             ; player 7,S 9,S; entry 11,S; a 13,S
                PHK
                PER     nc_back-1               ; (player 10,S 12,S)
                SEP     #$20
                MX      %10
                LDA     12,S
                PHA
                REP     #$20
                MX      %00
                LDA     11,S
                CLC
                ADC     15,S
                DEC
                PHA                             ; (a 19,S)
                LDA     19,S
                RTL
nc_back         REP     #$30
                STX     music_regs
                STY     music_regs+2
                PLD
                PLB
                RTL

; void ntp_stream(unsigned long player, unsigned long block)
; The player's NTPstreamsound (its entry 24): the sound `block` describes
; (src/platform/iigs/bgspeech.c) streamed through the sound chip beside the
; tune, on oscillators of its own. X and Y: the block's address.
                FGX2_EXPORT ntp_stream
ntp_stream      PHB
                PHD                             ; player 7,S 9,S; block 11,S 13,S
                PHK
                PER     nt_back-1               ; (player 10,S 12,S)
                SEP     #$20
                MX      %10
                LDA     12,S
                PHA
                REP     #$20
                MX      %00
                LDA     11,S
                CLC
                ADC     #24-1
                PHA                             ; (block 17,S 19,S)
                LDA     17,S
                TAX
                LDA     19,S
                TAY
                RTL
nt_back         REP     #$30
                PLD
                PLB
                RTL

; void doc_halt(unsigned short first, unsigned short count)
; Oscillators first .. first+count-1 halted, with interrupts shut out
; (a line of speech stopped before its buffer is filled again).
                FGX2_EXPORT doc_halt
doc_halt        PHP
                SEI
                LDA     5,S                     ; first
                TAX
                LDA     7,S                     ; count
                TAY
                SEP     #$30
                MX      %11
                LDAL    MU_IRQ_VOLUME
                AND     #$0F
                STAL    MU_SOUND_CTL
:dh_next        CPY     #0
                BEQ     :dh_done
                JSR     mu_ready
                TXA
                ORA     #$A0
                STAL    MU_SOUND_ADDR
                LDA     #$01
                STAL    MU_SOUND_DATA
                INX
                DEY
                BRA     :dh_next
:dh_done        REP     #$30
                MX      %00
                PLP
                RTL

; void doc_volume(unsigned short first, unsigned short count, unsigned short volume)
; Oscillators first .. first+count-1 given a volume (0-255), with
; interrupts shut out (a looped sound made louder or softer as it plays).
                FGX2_EXPORT doc_volume
doc_volume      PHP
                SEI
                LDA     5,S                     ; first
                TAX
                LDA     7,S                     ; count
                TAY
                LDA     9,S                     ; volume
                STA     $80                     ; (direct page below $98: free)
                SEP     #$30
                MX      %11
                LDAL    MU_IRQ_VOLUME
                AND     #$0F
                STAL    MU_SOUND_CTL
:dv_next        CPY     #0
                BEQ     :dv_done
                JSR     mu_ready
                TXA
                ORA     #$40
                STAL    MU_SOUND_ADDR
                LDA     $80
                STAL    MU_SOUND_DATA
                INX
                DEY
                BRA     :dv_next
:dv_done        REP     #$30
                MX      %00
                PLP
                RTL

; unsigned short irq_off(void) / void irq_restore(unsigned short p)
; Interrupts shut out, and let in again as they were: around a change the
; player's interrupt must not see half made (bgsfx.c).
                FGX2_EXPORT irq_off
irq_off         PHP
                SEI
                SEP     #$20
                MX      %10
                PLA                             ; (the status as it was)
                REP     #$20
                MX      %00
                AND     #$00FF
                RTL

                FGX2_EXPORT irq_restore
irq_restore     SEP     #$20
                MX      %10
                LDA     4,S
                PHA
                PLP                             ; (16-bit registers again: they were)
                MX      %00
                RTL

; void ntp_stop(unsigned long player)
;
; The player's own stop (its entry 6) halts its oscillators, gives the
; sound interrupt back to the firmware and lets interrupts in again; an
; interrupt the sound chip had already asked for then goes to the
; firmware, which knows nothing of it: "Unclaimed Sound Interrupt", and
; the system is dead. So first, with interrupts shut out, every oscillator
; is halted here and the chip is asked which of them wants attention (its
; register $E0) until none does.
MU_SOUND_CTL    EQU     $E1C03C
MU_SOUND_DATA   EQU     $E1C03D
MU_SOUND_ADDR   EQU     $E1C03E
MU_IRQ_VOLUME   EQU     $E100CA
                FGX2_EXPORT ntp_stop
ntp_stop        PHB
                PHD
                PHP                             ; player 8,S 10,S
                SEI
                SEP     #$30
                MX      %11
                LDAL    MU_IRQ_VOLUME           ; the chip's registers, not its memory
                AND     #$0F
                STAL    MU_SOUND_CTL
                LDX     #0
:ns_halt        JSR     mu_ready
                TXA
                ORA     #$A0                    ; an oscillator's control register:
                STAL    MU_SOUND_ADDR           ; halted, no interrupt
                LDA     #$01
                STAL    MU_SOUND_DATA
                INX
                CPX     #32
                BCC     :ns_halt
                LDY     #40                     ; (no more often than it could ask)
:ns_drain       JSR     mu_ready
                LDA     #$E0
                STAL    MU_SOUND_ADDR
                LDAL    MU_SOUND_DATA           ; (what was asked for comes a read late)
                JSR     mu_ready
                LDAL    MU_SOUND_DATA
                BMI     :ns_quiet               ; bit 7: no oscillator is asking
                DEY
                BNE     :ns_drain
:ns_quiet       REP     #$30
                MX      %00
                PHK
                PER     ns_back-1               ; (player 11,S 13,S)
                SEP     #$20
                MX      %10
                LDA     13,S
                PHA
                REP     #$20
                MX      %00
                LDA     12,S
                CLC
                ADC     #6-1
                PHA
                RTL
ns_back         REP     #$30
                PLP
                PLD
                PLB
                RTL

                MX      %11
mu_ready        LDAL    MU_SOUND_CTL            ; (bit 7: the chip is busy)
                BMI     mu_ready
                RTS
                MX      %00
