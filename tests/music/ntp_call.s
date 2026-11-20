;==============================================================================
; ntp_call.s - for tests/music/ntp_main.c: the sound chip's own memory
; marked and looked at, to see that the music keeps out of what is not
; its own. (The calls into NinjaTracker's player are the game's:
; asm/bgmusic.s.)
;
; fcc functions: arguments on the stack above the 3-byte return address.
;==============================================================================

                MX      %00

SOUND_CTL       EQU     $E1C03C
SOUND_DATA      EQU     $E1C03D
SOUND_ADDR      EQU     $E1C03E
IRQ_VOLUME      EQU     $E100CA

                MX      %11
ns_ready        LDAL    SOUND_CTL               ; (bit 7: the chip is busy)
                BMI     ns_ready
                RTS
                MX      %00

; void doc_mark(unsigned short page)
; unsigned short doc_marked(unsigned short page)
;
; The sound chip's own memory from `page` (of 256 bytes) to its end is the
; game's, for sound effects and speech: no tune's instruments lie there
; and the player has no business in it. doc_mark fills it with a pattern
; (every byte its address's two halves and $A5, exclusive-ored), and
; doc_marked says how many bytes of it are no longer the pattern.
                FGX2_EXPORT doc_mark
doc_mark        PHP
                SEI
                SEP     #$30
                MX      %11
                LDA     5,S
                TAY
                JSR     dm_at
:dm_page        LDX     #0
:dm_byte        JSR     ns_ready
                TXA
                PHY
                EOR     1,S
                PLY
                EOR     #$A5
                STAL    SOUND_DATA
                INX
                BNE     :dm_byte
                INY
                BNE     :dm_page
                REP     #$30
                MX      %00
                PLP
                RTL

                FGX2_EXPORT doc_marked
doc_marked      PHP
                SEI
                SEP     #$30
                MX      %11
                LDA     5,S
                TAY
                JSR     dm_at
                JSR     ns_ready
                LDAL    SOUND_DATA              ; (what is asked for comes a read late)
                PEA     0                       ; the count
:dk_page        LDX     #0
:dk_byte        JSR     ns_ready
                TXA
                PHY
                EOR     1,S
                PLY
                EOR     #$A5
                PHA
                LDAL    SOUND_DATA
                CMP     1,S
                BEQ     :dk_same
                PLA
                REP     #$20
                MX      %01
                LDA     1,S
                INC
                STA     1,S
                SEP     #$20
                MX      %11
                BRA     :dk_next
:dk_same        PLA
:dk_next        INX
                BNE     :dk_byte
                INY
                BNE     :dk_page
                REP     #$30
                MX      %00
                PLA
                PLP
                RTL

; (the chip's memory at page Y, the address counting up as it is used)
                MX      %11
dm_at           JSR     ns_ready
                LDAL    IRQ_VOLUME
                AND     #$0F
                ORA     #$60
                STAL    SOUND_CTL
                LDA     #0
                STAL    SOUND_ADDR
                TYA
                STAL    SOUND_ADDR+1
                RTS
                MX      %00
