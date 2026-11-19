# Ultima VI for Apple IIGS — source-audited port plan

**Basis:** `ultimavi-decomp.zip`, inspected 18 November 2026.  
**Scope:** Native GS/OS, silent first release; use Atari ST gameplay/16-color assets; aim for usable 16 MHz, optimize further for 48 MHz.  
**Important distinction:** `decomp/*.c` is Ghidra pseudocode, **not compilable Lattice C source**. The ZIP also contains a separate, hand-reconstructed, historically buildable **DOS C** implementation at `reference/u6-decompiled/SRC/` that is a promising logic-port reference. The ST compiler's identification as Lattice C 5 is inferred from ABI and runtime signatures, not confirmed by a banner.

## 1. Inventory and evidence

| Source | Inspected evidence | Significance |
|---|---|---|
| `README.md` | Four Atari ST executables; all reassembled byte-identically; GAME has 609 of 653 functions named; 522 of 653 paired with DOS functions | Excellent cross-reference, but byte-identical **assembly**, not a working C build |
| `decomp/GAME.c` | 35,910 lines; readable symbols and many function descriptions | Main game gameplay, drivers, world streaming, save/load |
| `decomp/U.c` | 12,883 lines | Intro, menu, character generation; **defer** |
| `decomp/END.c` | 7,040 lines | Ending; **defer** |
| `decomp/ULTIMA6.c` | 2,138 lines | TOS program launcher; **replace**, not port |
| `reference/u6-decompiled/SRC/` | PC reconstructed C; modules `seg_0A33.c` (game loop), `seg_101C.c` (map), `seg_1100.c` (visibility), headers | Better starting language for game logic than Ghidra output; still DOS-oriented and full of `far`/`huge` conventions |
| `symbols/` and `decomp/*.functions.csv` | Names, types, source matches, graph, OS dependencies | Build machine-readable function inventory and migration tracker |
| `extracted/` | ST PRGs; `MAP`, `CHUNKS`, tile files, `SAVEGAME/OBJLIST`, dialogue files | Actual game content is present for tests and offline conversion |

**True size:** four Ghidra C files sum to **57,971 lines**. This is not 57,971 lines of ready-to-compile C.

### Source anchors in `decomp/GAME.c`

| Function | Approximate line | Role / target |
|---|---:|---|
| `main` | 30320 | Startup: requires `JJS` and time arguments; initializes UI and loads state |
| `ST_InitScreen` | 33078 | ST hardware and large allocations; replace for IIgs |
| `FUN_000423e8` | 30955 | Reads `MAPTILES.EGA`, `MASKTYPE.EGA`, `TILEINDX.EGA`, `ANIMMASK.EGA`, `OBJTILES.EGA` |
| `LoadTileTables` | 30185 | Tile metadata and animation tables |
| `DrawMapArea` | 769 | 11×11 16×16-tile scene and object compositing |
| `GR_42_putTileOffscreen` | 31011 | ST offscreen tile renderer; shares code shape with `GR_2D_putTile` |
| `GR_2D_putTile` | 31317 | ST onscreen tile renderer |
| `GR_45_blitToScreen` | 29678 | ST backbuffer-to-screen copying |
| `InitChunkCache` / `cacheChunk` | 5018 / 4824 | 64-entry map-chunk cache (64 bytes per chunk) |
| `LoadMapRegion` / `RefreshTileMap` | 4867 / 4945 | Map streaming and 40×40 tile region staging |
| `BuildMapView` | 5620 | Visibility and 11×11 viewport assembly |
| `LoadGameData` | 2351 | `schedule`, `basetile`, `savegame\\objlist`, region and map initialization |
| `GameLoop` / `CMD_Move` | 1638 / 24334 | Turn processing and movement |
| `CON_waitInput` | 3412 | Keyboard/mouse/UI event translation |
| `SaveGame` | 2432 | Persists packed game state to OBJLIST and object blocks |
| `OSI_open` / `OSI_read` / `OSI_write` | 32522 / 32661 / 32676 | File-platform seam |
| `MUS_0065_playSound` | 8832 | Already a no-op in ST game |

### Rough memory pressure

`GAME.PRG` TOS header: text 232,596 + initialized data 21,380 + BSS 150,684 = **404,660 bytes** (~395 KiB). `ST_InitScreen` additionally requests `0x40C20` (265,248 bytes), `0x12B42` (76,610 bytes), and a 32,000-byte screen buffer. Combined: **778,518 bytes (~760 KiB)** *before* extra allocations, stack, OS costs, and changed IIgs code size. The first two buffers correspond to tile/resource-loading usage in `FUN_000423e8`. The original buffer figures are **not** IIgs memory requirements; they establish a pressure baseline. **Plan for ≥2 MB during development, ideally 4 MB+ for headroom**, and determine the real minimum empirically.

## 2. Recommended architecture

**Hybrid engine reconstruction:**

1. **Core logic:** port selected readable PC reconstructed C into clean portable C/C89 with explicit `uint8_t`, `uint16_t`, and `uint32_t` semantics; check every function against the paired ST decomp before trusting it. Avoid carrying DOS far-pointer or direct BIOS conventions into core types. Preserve the ST behavior when it diverges from DOS.
2. **IIgs platform layer:** GS/OS startup, resource and save-file I/O, time and RNG abstraction, keyboard/mouse input, memory allocation, SHR screen/palette, no-op music/sound functions.
3. **Data layer:** read original `MAP`, `CHUNKS`, `SCHEDULE`, `BASETILE`, `TILEFLAG`, `U6.CH`, tile/resource files and `SAVEGAME/OBJLIST` through explicit little-endian (where appropriate) / packed-field decoders. Do *not* blindly map C structs over files; validate actual record formats and alignment against the ST reference.
4. **Graphics:** offline converter reads Atari/PC-derived `.EGA` tile/mask/index resources and emits 4bpp IIgs-friendly tile data plus mask metadata. Runtime keeps tile IDs, animation/remap tables, 11×11 view builder, object stacking, and a SHR compositor; do not reproduce the ST bitplane memory layout internally.
5. **Banked memory:** handles, bank-aware table indices, and 24-bit addresses for assets; avoid assuming arbitrary `malloc()` returns a single C-addressable array larger than 64 KB. Define ownership, reloadability, and layout for every major allocation.

## 3. Milestones and objective gates

### M0 — Reference and build harness
- [ ] Freeze pristine originals and extracted assets; establish hashes.
- [ ] Create native IIgs project, `platform/`, `engine/`, `assets/`, `tests/` with a stub-only executable.
- [ ] Add a machine-readable function map joining `symbols/`, function CSVs, and PC C locations.
- [ ] Capture ST reference snapshots (game view, save data, after one movement) using an Atari ST emulator, if available.
- **Gate:** GS/OS application starts and exits cleanly; platform stubs compile; test fixtures committed.

### M1 — Graphics/data proof of concept (first critical gate)
- [ ] Document `MAPTILES.EGA`, `OBJTILES.EGA`, `TILEINDX.EGA`, `MASKTYPE.EGA` and `ANIMMASK.EGA` from `FUN_000423e8` and tile draw routines.
- [ ] Write host-side asset converter and visual/tile-hash verification.
- [ ] Convert ST palette values into SHR palette words; retain the original 16-color intent.
- [ ] Implement SHR 16×16 opaque/masked tile rendering, preferably with source data already packed in IIgs pixel order.
- [ ] Render a representative static 11×11 map and object-layer composition.
- **Gate:** same recognizable 176×176 scene as ST; masks and tile remapping work; no sound.

### M2 — Map/cache and resource I/O
- [ ] Port `OSI_open/read/write/create/close` semantics and seek/random access to GS/OS.
- [ ] Implement `LoadMapRegion`, `cacheChunk`, `RefreshTileMap`, and `BuildMapView` from mapped portable logic.
- [ ] Implement LZW and other compression use cases (e.g., the `decompress`/`LZW_readCompressed` path), validated against known assets.
- [ ] Ensure game data can span 64 KB banks without invalid native pointer arithmetic.
- **Gate:** arbitrary world positions and at least one dungeon viewport can render from original assets.

### M3 — Direct playable-game startup
- [ ] Replace ST `main` argument/`JJS` handoff with a GS/OS launch configuration and/or test save.
- [ ] Load `U6.CH`, `SCHEDULE`, `BASETILE`, `SAVEGAME/OBJLIST` with explicit binary layout handling.
- [ ] Port `OBJ_initLists`, object relinking, party position extraction, and map initialization.
- [ ] Implement keyboard controls first (mouse can come later); adapt `CON_waitInput` and game command dispatch.
- [ ] Port minimal `GameLoop`, `CMD_Move`, redraw on move, advance-turn support; use no-op `MUS_*` functions.
- **Gate:** load a valid existing save and walk around Britannia on IIgs.

### M4 — Full silent playability
- [ ] Inventory and equipment pages; get/drop/use/look interactions.
- [ ] NPC scheduling, collision/passability, AI and pathfinding.
- [ ] Conversations and script interpreter (`TalkDriver`, `execute_op`, `parse_factor`) using `CONVERSE.A/B`.
- [ ] Combat, spellcasting, status effects and special environments; transitions and dungeons.
- [ ] Mouse input, animations, UI polish.
- **Gate:** end-to-end gameplay mechanics pass a handpicked multi-area test matrix; still silent.

### M5 — Save compatibility and robustness
- [ ] Implement `SaveGame` / `RestoreGame`, packed object block serialization and atomic/safe save strategy.
- [ ] Keep original save fixtures read-only; test round trips and compare meaningful game-state fields.
- [ ] Verify game exits, loading after crash, path casing, long-running region loading, and memory leak checks.
- **Gate:** repeated save/load works across multiple map changes and combat/dialogue states.

### M6 — Performance and packaging
- [ ] Profile tile redraw, bank crossings, decompression, AI/pathfinding, text, and file seeks at 16 MHz.
- [ ] Add dirty-region compositor or cached tile updates only after measuring.
- [ ] Publish a GS/OS application and installer/asset-conversion instructions; verify 16 and 48 MHz builds.
- **Gate:** measured acceptable responsiveness at 16 MHz without major feature regressions.

### Deferred
- **Sound/music:** no-op the `MUS_*` entry points, including song driver setup. Add Ensoniq later if desired.
- **`U.PRG` and `END.PRG`:** character creator, introduction, and ending after core game is stable. Native IIgs modules need not mirror the original three-program ST chain.

## 4. Highest-risk assumptions

| Risk | Why it matters | Early mitigation |
|---|---|---|
| Source recovery effort | `decomp/GAME.c` contains Ghidra-only helpers (`CONCAT`, `undefined*`, register artifacts), and PC C assumes Turbo C | Build selective clean C from the PC reconstruction + ST comparison; never plan on compiling Ghidra pseudocode wholesale |
| Banked memory | Original game uses multi-hundred-KiB flat allocations and pointer tables | Design far/banked resource API first; test graphics resource access across 64 KB boundaries |
| Resource graphics format | ST shares `.EGA` filenames but runtime blits are ST planar | Convert offline; compare generated tile images with ST frames before gameplay work |
| Binary saved-state layouts | Raw reads into C globals risk endian/alignment mistakes | Fixed-width serialized records and field-by-field tests |
| Cross-version drift | DOS and ST are very similar, not proven identical | Pair functions using existing CSV/symbol evidence; retain ST behavior wherever it differs |
| Scope | 653 game functions includes substantial RPG logic | Explicit vertical slice before full content; sound, intro and ending out of initial scope |

## 5. What to implement first

**First work item:** a small host asset-inspection/conversion tool, plus a GS/OS framebuffer demonstration that paints a few decoded tiles and an 11×11 scene. Read `FUN_000423e8`, `GR_2D_putTile`, `GR_42_putTileOffscreen`, `GR_45_blitToScreen`, `DrawMapArea`, and the tile metadata. Output 4bpp data and deterministic tile checksums. This establishes the most platform-dependent component before investing in gameplay translation.

**Second work item:** implement and test `MAP`/`CHUNKS` streaming, preferably on both macOS host and GS/OS, using the mapped `seg_101C.c` logic.

**Third work item:** reconstruct enough globals/object initialization, save loading and input to put the avatar on the map and process one movement turn.

### Decision after M1

If assets convert cleanly and the banked framebuffer path is fast, proceed with the hybrid source port. If the first 10–20 game-logic functions require extensive per-function translation due to DOS memory assumptions, schedule a clean-room-style C re-expression of the core against ST behavior rather than spending months mechanically patching decompiler output.

---

**Bottom line:** The original compiler being (probably) Lattice C 5 is helpful for ABI identification, but does not provide the direct source reuse that Monkey Island offered. The embedded PC reconstructed C, 522 mapped ST/PC function pairs, and complete ST assembly rebuild are the strongest assets. A silent native IIgs version looks technically credible, but the decisive early proof is **resource decode + bank-safe rendering + one loaded movable character**.
