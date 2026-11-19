;==============================================================================
; crt0gs.s - GS/OS (S16) entry for fcc-compiled programs.
;
; tools/fcc/fcc_omf.py makes the
; load file's first code segment a JML here. The Loader enters with
; A = the program's user ID, D = its direct-page/stack segment (bank $00)
; and S at the top of it. Nothing here is at a fixed address:
;   - DBR = the data segment's bank, by FGX2_CALLEE_ENTER's relocated
;     immediate;
;   - D stays the Loader's page: fcc keeps its scratch at $98-$FF of it;
;   - _fcc_stkfloor = D + $200: the stack may come down to 2 pages
;     above the direct page.
; fcc's loop safepoints read $00:030A; fccbuild compiles without them and
; fcc_omf.py disarms the prebuilt library's, so that byte (the system's
; under GS/OS) is never acted on, and is not written here.
; main()'s result goes to gs_exit_code, then GS/OS Quit (no parameters).
;==============================================================================

                FGX2_EXPORT _gs_start
_gs_start       CLC
                XCE
                REP     #$30
                MX      %00
                PHA                             ; the user ID
                FGX2_CALLEE_ENTER gs_start;1    ; DBR = the data segment
                SEP     #$20
                MX      %10
                PLA                             ; (the Loader's DBR, pushed)
                REP     #$20
                MX      %00
                PLA
                STA     gs_user_id
                TDC
                STA     gs_dp
                CLC
                ADC     #$0200
                STA     _fcc_stkfloor
                STZ     _fcc_dbr
                PHB
                SEP     #$20
                MX      %10
                PLA
                STA     _fcc_dbr
                REP     #$20
                MX      %00
                STZ     _fcc_sfp
                STZ     _fcc_sfp+2
                FGX2_FARCALL main
                STA     gs_exit_code
                LDA     #0                      ; QuitGS: $2029, its block
                SEP     #$20                    ; (pCount 0) in the data bank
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
