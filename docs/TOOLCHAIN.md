# Toolchain and harness

The compiler, build pipeline and MAME harness come from the Monkey Island
port (`../somi-iigs-port/iigs`), reduced to what a GS/OS program needs. Its
`docs/COMPILER_EVAL.md` and `docs/GSOS_PLAN.md` have the full history; this
is what matters day to day.

## Pipeline

```
C --fcc--> Merlin source --fgx_static--> FGX3 binary --fcc_omf.py--> OMF (S16, ExpressLoad)
```

- **fcc** is the FGX project's C compiler (`$FGX/toolchain/fcc`, default
  `~/Desktop/work/fgx`). It emits Merlin 32 source.
- **`tools/fcc/fccbuild.py`** drives it: compiles each `.c` with
  `--signed-char -fno-safepoints`, splits the output into one file per
  function (so the linker can spread functions across banks), links with
  `fgx_static.py` and FGX's `libfgx`, and calls `fcc_omf.py`.
- **`tools/fcc/fcc_omf.py`** writes the load file: an entry stub, one
  bank-aligned segment per FGX segment, a direct-page/stack segment, and
  the `~ExpressLoad` table.
- **`asm/crt0gs.s`** is the entry: sets the data bank, records the user ID
  and direct page, calls `main`, then `QuitGS`.

The fcc in use is fgx branch `fcc/somi-eval-fixes` (commit `1e437a5c4`
plus the uncommitted index-base-bank fix, the Monkey Island port's
`toolchain/patches/fcc/0004`). It is not pinned here; a build depends on
what `../fgx` holds.

## fcc's rules

| Rule | Consequence |
|---|---|
| `int` is 16 bits, `long` 32, a pointer 4 bytes (offset, bank, pad) | use `u8`/`u16`/`u32` (`src/engine/u6types.h`) for anything from a file or the ST |
| Pointer arithmetic changes the 16-bit offset only | **no object may cross a bank.** Allocate with `attrNoCross` (`far_alloc`); split anything over 64 KB into pages (as `TILES.GS` is); form addresses over 64 KB as `unsigned long` |
| All globals are in one 64 KB data bank | big tables go behind pointers to far memory (`src/game/bss.c`) |
| **A struct is padded to an even size, and ints in it are aligned** | `struct {char raw[3];}` is 4 bytes. Never read or write a struct to a file; never assume a record's size |
| `char` is signed with `--signed-char`, which fccbuild always passes | as on the ST and MS-DOS compilers |
| An undeclared function returns `int`: a pointer's bank is lost | declare every function that returns a pointer; fcc warns at the call |
| No `##` in the preprocessor | generate such code (`tests/common/case_ids.py`) |
| No struct return by value; no `const` inside a declarator | use out parameters |
| Pointer to `long` needs a cast | `(unsigned long)p` |
| `640 * 0x1000UL` is folded as `int` first | write long constants out |
| `sizeof` of an object over 32,767 bytes widens as a signed int | `(unsigned long)(unsigned)sizeof(x)`, or a `UL` constant |
| A call's arguments are worked out last to first (operands left to right) | where two arguments have side effects whose order matters, give them statements of their own. The ST's compiler went first to last, and the game's random numbers showed it (`docs/PORTING.md`). `tools/check_game_source.py` follows the call graph for calls with two arguments that can each draw one |
| A global array is indexed with `abs,X`: an index below 0 reads or writes the **next bank**, not the bytes before the array | old code that reads `table[-1]` by accident gets a byte of code, different in every build. Guard the index (`MONSTER_flags`, `src/game/seg_3522.h`); `tools/run_game.py --guard` finds such accesses as they happen |
| A function used without a declaration returns `int`, and one declared `unsigned` makes every comparison with it unsigned | declare what the old source assumed: `int OSI_rand()` |
| **A struct passed by value to a function with no prototype in sight goes as its address** (2 bytes), while the function, defined with a struct parameter, takes the struct itself (4 bytes) from the stack | declare every function that takes a struct, where all its callers see it. The game has one, `AddObj`, declared nowhere in the MS-DOS source: every object it made for another file was made of what lay on the stack (`src/game/u6.h`). With the prototype the call is right |
| **A function that runs off its end returns 0** | old code that leaves out `return` and counts on the last call's result still being in the register (AX, or D0 on the ST) gets 0. Write the `return` (`AddObj`, `src/game/seg_1184.c`). `tools/check_game_source.py` finds this, the row above and the two below |
| `(int)` of a pointer keeps its offset and drops its bank | old code that parks a pointer in an int or a long by way of `(int)` (the conversation interpreter did, `seg_1703.c`) gets a pointer into bank 0 back. Cast through `(unsigned long)` |
| FGX's `toupper` and `tolower` are macros that read their argument two or three times | nothing with a side effect inside: `tolower(*p++)` walks more than one character. The engine's own `stricmp` had it (`src/engine/libc_extra.c`), and every case-blind comparison in the game was wrong |
| One C file name per program | `fccbuild.py` refuses two `x.c` |
| The code is unoptimized: roughly 2.5 times the 68000's size, and slow | inner loops go in assembly, with the C kept as a checked reference (`asm/gr_blit.s`, `src/engine/selftest.c`) |

Forms fcc does not parse (each has a spelling it does):

| Not this | This |
|---|---|
| `(table[i]).field` | `table[i].field` |
| `a[8] = a[7];` and `&a[i]` for an array of structs ("struct-array indexed access requires '.field'") | the fields one by one; `a + i` |
| `p = table_of_struct_pointers[k]; p += n;` (an internal error: "struct-pointer stride with unknown struct id") | pick the pointer in a small function that returns `struct x *` |
| `static const char *t[4][8] = { { "a", ... } }` ("expected integer constant in initializer") | one dimension: `t[4 * 8]` |
| `array3d[i]` as a pointer (partial decay) | `&array3d[i][0][0]` |
| `rec->arr[i].sub.raw[j]` read as a value | through `p = &rec->arr[i]` |
| `((T *)p)->arr[y][x]` | a pointer variable of type `T *` |
| `x = table[expr].structmember;` | `CoordCpy`, or `(table + (expr))->member` |
| `*((char *)p)++` (a cast as an lvalue) | a `char *` variable |
| `f(table[i])` with a struct element by value | `f(*(table + i))` |

**One form it compiles wrongly without complaint**, found by the
comparison with the ST (`docs/PORTING.md`):

```c
struct coord { unsigned char raw[3]; };
struct in { unsigned char a; struct coord c; int d; };
struct big { struct in inner[0xc00]; };
extern struct coord *ObjPos;
extern struct big *ScratchBuf;
void f(int si, int bp) { ObjPos[si] = ScratchBuf->inner[bp].c; }
```

becomes a 2-byte store at `&ObjPos + 2 * si`: the pointer is taken for an
array of ints at its own address. Assignment between plain struct
variables, chained assignment and struct arguments by value were checked
in the generated code and are right (a struct argument only where the
function's prototype is in sight: see the rules above). Until fcc is fixed, copy struct
elements of tables through pointers (`CoordCpy` in `src/game/u6.h`).

Measured here: one map view (about 240 tiles and a 12.8 KB copy to the
screen) took 3.2 s with fcc's C and takes 0.23 s with the assembly, at
2.8 MHz.

## The linker's segment limit

FGX's linker refuses a program of more than 8 segments, because an FGX
task has 8 bank slots. The game is 11 code segments. A GS/OS load file has
no such limit, so `fccbuild.py` links through copies of FGX's
`fgx_static.py` and `fgx_ld.py` with that number raised (`MAX_SEGS` there),
made in the build folder; `$FGX` is not modified. Each edit must match the
FGX source exactly once or the build stops. An option in FGX's linker
would replace this.

When the link fails on an unknown name, Merlin reports only the first.
`tools/fcc/undefined.py build/work asm/*.s` lists them all from fcc's
output.

## Assembly called from C

JSL in, A and X/Y 16 bits, arguments on the stack above the 3-byte return
address (first argument at `4,S`; a pointer is offset then bank), result
in A, RTL out, the caller pops. DBR is the data segment, so C globals are
plain absolute operands. D is the program's direct page: fcc uses `$98`
up, the cells below are free scratch. `|0,X` forces an absolute operand in
Merlin 32. Export with `FGX2_EXPORT name`.

More that `asm/objlist.s` and `asm/gr_blit.s` rely on:

- A C global indexed by X needs the colon form, `LDA: Table,X`, as fcc
  writes it; `LDA #Table` gives its address.
- `FGX2_FARCALL name` calls a C function (push the arguments last first,
  pop them after); `FGX2_FARJUMP name` leaves for one with the stack as
  it is, which is how an assembly routine hands the cases it does not
  take, or its slow path, to C (`C_1184_02FA`, `gr_put_tile`).
- A function returning a pointer leaves the bank in fcc's `_fcc_fpr0`;
  assembly here returns offsets and counts instead.
- `[dp],Y` carries into the bank byte and C's pointer arithmetic does
  not: they agree only inside one block, which is all `far_alloc` gives.
  `Table,X` with a negative X leaves the bank; form the address and use
  `|0,X` where an index can be negative.
- A static in C gets a prefixed name; what assembly reads is not static
  (`D_05EA`, `D_06F4`).
- Local labels (`:name`) must be unique in the file if the profile is to
  name them: the map calls duplicates `ozunid_N`.

## Running it

GS/OS programs load wherever the Loader puts them, so nothing is at a
known address. Tests find the data segment by a signature (`gs_sig`,
`include/gsos.h`) at its offset in a bank, and read map symbols relative
to that bank (`tools/mame/mamerun.py`, `find=` and `REL`).

| Tool | Use |
|---|---|
| `tools/run_game.py` | boot the game headless under GS/OS: log, variables, screenshot, keys and mouse, profile, the view and self-test checks |
| `tools/oracle/play_test.py` | the same keys on the original in Hatari and here, and everything compared (`docs/PORTING.md`) |
| `tests/gsos/check_gsos.py` | the toolchain/platform probe |
| `tools/mame/run-mame.sh` | play in a MAME window (Ample), with the claudebridge Lua bridge |
| `tools/mame/mame-lua` | send Lua to that MAME: read memory, registers, set breakpoints |

Constraints carried over:

- System 6.0.1 does not start in MAME on the Apple II SCSI Card; use the
  CFFA 2.0 (`-sl7 cffa2`), drive 1 the System volume, drive 2 the game's.
- A third disk (the speech's volume) goes on a second CFFA 2.0 in slot 5
  (`mamerun.run(image3=)`), and the IIGS sees it only with slot 5 set to
  "Your Card" in its battery RAM: by default slots 1 to 6 are its own
  ports. `build/gsos/slot5.rtc` is that battery RAM, made by the machine
  (`tests/gsos/bram_main.c` calls WriteBParam, so the checksum is the
  ROM's; no guess at its algorithm matched); `bram_in=` gives it to a
  run. MAME then names drives in slot order: slot 5's are hard1 and
  hard2, slot 7's hard3 and hard4. GS/OS reads such a volume only as far as
  32 MB (65,535 blocks) there: a file past that comes back as something
  else (`docs/fmtowns-audit.md`, "The speech's volume").
- The bridge uses fixed `/tmp` paths: one bridged MAME at a time.
- When a GS/OS startup program quits, GS/OS shows its program launcher
  rather than starting it again.
- MAME hands over zeroed RAM; a real IIGS does not. `mamerun.run(garbage=)`
  fills RAM first. The Monkey Island port's first real-hardware crash was
  code relying on those zeroes.
