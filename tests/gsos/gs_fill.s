;==============================================================================
; gs_fill.s - the GS/OS probe's segment-0 code: one function the probe calls
; across banks, then padding that fills segment 0, so fgx_pack places the
; probe's C code in a bank of its own.
;==============================================================================
                MX      %00

; unsigned gs_seg0_fn(unsigned n): $5A00 + n.
                FGX2_EXPORT gs_seg0_fn
gs_seg0_fn      LDA     4,S
                CLC
                ADC     #$5A00
                RTL

                DS      $E600
