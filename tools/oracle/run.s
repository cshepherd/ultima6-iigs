| RUN.PRG: start GAME.PRG the way the ST loader (ULTIMA6.PRG) does, with
| "JJS" and three numbers. The numbers are addresses of the loader's
| buffers, into which the game writes the date for the ending (RunEnding,
| text+0x31726); nothing touches them before that, so zeroes do here.
| Position independent: tools/oracle/st_frame.py wraps the assembled bytes
| in a GEMDOS header with no relocation table.
        .text
start:  movea.l 4(%sp),%a5              | our basepage
        lea     stack_top(%pc),%sp
        move.l  #0x100+end_of_all-start,-(%sp)  | keep the basepage and this
        move.l  %a5,-(%sp)
        clr.w   -(%sp)
        move.w  #0x4a,-(%sp)            | Mshrink: the rest is the game's
        trap    #1
        lea     12(%sp),%sp
        clr.l   -(%sp)                  | environment: ours
        pea     cmdline(%pc)
        pea     fname(%pc)
        clr.w   -(%sp)                  | load and go
        move.w  #0x4b,-(%sp)            | Pexec
        trap    #1
        lea     16(%sp),%sp
        clr.w   -(%sp)                  | Pterm0
        trap    #1
fname:  .asciz  "GAME.PRG"
cmdline: .byte  9
        .asciz  "JJS 0 0 0"
        .even
        .space  1024
stack_top:
end_of_all:
