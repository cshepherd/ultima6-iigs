# Ultima VI for Apple IIGS — FM Towns Speech Extraction and Dialogue Cue Integration

**Engineering handoff for Claude**  
**Project:** Native Apple IIGS Ultima VI port derived from the Atari ST version  
**Status:** A silent port reportedly plays through, with IIgs mouse support, opening cinematic, and ending cinematic. **Do not restart or rewrite the working port.**  
**Goal:** Add optional voiced dialogue using the FM Towns English speech assets, synchronized to the existing Atari ST conversation engine. Music/tracker work and most sound effects are separate follow-on efforts.

## Core discovery

The FM Towns release contains both the voice recordings **and the cues linking those recordings to dialogue**. Nuvie already implements their interpretation. Its FM Towns conversations use inline `~P<number>` commands. In Nuvie's `ConverseInterpret.cpp`, the text formatter recognizes these markers and calls:

```cpp
converse->get_speech()->play_speech(
    converse->script_num,
    (int)strtol(&c_str[i+1], NULL, 10)
);
```

Nuvie's `ConverseSpeech::play_speech` interprets the argument as a **one-based** sample number, subtracts one for a zero-based archive index, and selects `speech/char<actor>.sam`. It also remaps **201 (wisps) to 229** and **202 (guards) to 228** for the audio filenames. A `~P12` marker therefore requests entry **11** of the appropriate `.sam` archive. This is an example of cue syntax, not a claim that any particular dialogue line contains `~P12`.

**Key implication:** Parse FM Towns conversations as the authority for voice cues. Do not infer the speech sample order from the order of rendered dialogue lines, and do not attempt to time-align recordings manually.

## Input materials and reference code

- Existing working Apple IIGS port source and build environment — **must be provided/located**; examine its actual conversation parser and its audio/DOC infrastructure before modifying it.
- User's Atari ST reverse-engineering archive `ultimavi-decomp.zip`, especially:
  - `ultimavi-decomp/extracted/disk4/CONVERSE.A`
  - `ultimavi-decomp/extracted/disk4/CONVERSE.B`
  - `ultimavi-decomp/decomp/GAME.c`
  - `ultimavi-decomp/reference/u6-decompiled/SRC/` (DOS comparison source, as needed)
- User-supplied, lawfully obtained **FM Towns Ultima VI disc image or extracted data directory** — **not yet provided**. Do not claim extraction or matching is verified until actual FM Towns files are examined.
- Nuvie implementation references:
  - https://github.com/nuvie/nuvie/blob/master/ConverseInterpret.cpp — `get_formatted_text`, `~P` recognition
  - https://github.com/nuvie/nuvie/blob/master/ConverseSpeech.cpp — file naming, special NPC mappings, one-based sample number conversion, speech queue
  - https://github.com/nuvie/nuvie/blob/master/files/U6Lib_n.cpp — Ultima VI indexed resource archives
  - https://github.com/nuvie/nuvie/blob/master/files/U6Lzw.cpp — Ultima VI LZW decoding
  - https://github.com/nuvie/nuvie/blob/master/Converse.cpp — conversation scripts, record and actor indexing
  - https://github.com/nuvie/nuvie/blob/master/sound/mixer/decoder/FMtownsDecoderStream.cpp and `.h` — PCM handling and one playback-rate reference
  - https://github.com/nuvie/nuvie/blob/master/sound/TownsSfxManager.cpp — optional later SFX extraction

**Important source caution:** The Atari ST `decomp/GAME.c` is *Ghidra pseudocode for analysis*, not directly buildable source. Match functions/behavior against the **actual compiled IIgs port**, rather than assuming that source is the current port implementation.

## Confirmed format facts versus matters to test

| Item | Evidence / current understanding | Action |
|---|---|---|
| FM Towns conversation cue | `~P` followed by decimal sample number inside dialogue text | Parse original script data, retain cue-to-text context |
| Voice asset path | `speech/charN.sam` | Confirm case/canonical names on extracted disc |
| Archive index | `U6Lib_n::open(filename, 4)`; 4-byte offsets, upper byte can contain flags; low 24 bits are offsets | Reuse/reference Nuvie parser and validate boundaries |
| Compression | `.sam` records are LZW-decompressed via `U6Lzw` | Verify decompressed sizes and no corrupt entries |
| PCM | Signed 8-bit mono samples | Export to WAV for inspection, preserve raw bytes for conversion |
| Speech playback rate | Nuvie speech exporter interpolates into 44.1 kHz WAV; effective source rate appears around 16 kHz | **Determine empirically** with representative recordings and source math before resampling |
| SFX playback rate | Nuvie's `FMtownsDecoderStream::getRate()` returns **14,700 Hz** | Do not automatically apply SFX rate to speech |
| ST conversation files | `CONVERSE.A` and `.B` exist in `extracted/disk4`; indexed resource files | Confirm exact script indices, decode and offsets |
| Cross-platform dialogue equivalence | Likely substantial but not necessarily byte-identical | Match by NPC, control flow, textual context; report every uncertainty |
| Disc filesystem | Data may be in an ISO-compatible track in ISO/BIN+CUE/CHD form | Inspect actual image and track layout rather than guessing |

## Work plan

### Phase 0 — Inspect, preserve, and establish baseline

1. Identify the current IIgs repo/branch, build instructions, conversation loader, script interpreter, text-output path, and existing DOC/PCM playback support.
2. Build the current port unchanged and perform one baseline conversation (or use an existing test harness). Preserve a clean branch/commit.
3. Inspect FM Towns disc layout. For CHD, `chdman extractcd -i image.chd -o image.cue -ob image.bin` can recover tracks; follow the CUE sheet to extract the correct data track. Handle ISO directly if present. Don't treat audio tracks as filesystem data.
4. Find `CONVERSE.A`, `CONVERSE.B`, and `SPEECH/CHAR*.SAM` on the disc. Record filenames, file counts, file sizes, checksums, and any language/version differences.
5. Confirm whether the ST port's conversation data or script interpreter has been modified since the supplied ST decompilation.

**Deliverable:** `docs/fmtowns-audit.md` with verified disc layout, actual file paths, audio estimates, and the specific existing IIgs source files/functions to instrument.

### Phase 1 — Build host-side asset extractors (Mac CLI; not IIgs code)

Implement the following independent, repeatable commands in Python, TypeScript, Rust, or C++ — pick the language best suited to the existing toolchain:

```text
u6speech inspect <fmtowns-dir>
u6speech extract-audio <fmtowns-dir> --out build/speech-wav
u6speech dump-dialogue <fmtowns-dir> --edition towns --out build/towns-dialogue.json
u6speech dump-dialogue <st-dir> --edition st --out build/st-dialogue.json
u6speech match build/towns-dialogue.json build/st-dialogue.json --out build/speech-matches.json
u6speech pack build/speech-matches.json build/speech-wav --out build/iigs-speech
```

These are proposed command names, not existing utilities.

**Archive parser requirements:** correctly parse little-endian four-byte offset entries, where relevant mask high-byte flags and low 24-bit offsets; tolerate zero offsets, sparse/missing records, and no preceding total-size field in Ultima VI libraries; derive item lengths from the next valid offset and total filesize; reject malformed pointers, oversized allocations, and decompression bombs. Follow `U6Lib_n.cpp`, rather than implementing a generic ZIP/LZW reader.

**Audio extractor requirements:** resolve `charN.sam` archives and sample entries, LZW-decompress each sample, emit audit-friendly filenames such as `npc_###/sample_####.wav` with both marker-number and zero-based index recorded in the manifest; set accurate mono PCM WAV headers; include source checksum, byte length, duration, and sample rate. Also preserve or optionally dump raw signed 8-bit PCM. Provide a `--rate` override until speech pitch/speed are confirmed. Do not package thousands of audio files into the IIgs runtime layout prematurely.

**Dialogue dump requirements:** decompress/parse both versions of `CONVERSE.A/B`, preserving **actor/script ID, archive file and record index, source bytecode offset or stable instruction location, original unexpanded text, rendering/control tokens, cue marker position, and conditional branch context**. For the FM Towns output, capture `~P<number>` markers before stripping them from displayed text. Preserve multiple cues per output fragment and empty spoken fragments. For ST, identify the most stable point where outgoing dialogue text can be traced to a specific script instruction.

**Deliverable:** deterministic host-side tools plus `towns-dialogue.json`, `st-dialogue.json`, `speech-samples.json` and sample listening set. No modifications to gameplay yet.

### Phase 2 — Map FM Towns speech cues to Atari ST dialogue

Build an offline matcher. Prefer, in order:

1. **NPC/actor identity and known special-case aliases.** Map `CONVERSE.A` records for lower actor IDs and `CONVERSE.B` records for higher IDs using actual script indexing, not filename alone. Nuvie's convention is IDs `<=98` in A and `>=99` in B with an offset; verify the game's exact record conventions.
2. **Conversation structure:** use per-script bytecode or print-operation sequence, branches, nearby keyword clauses, and variable/conditional context.
3. **Normalized, literal dialogue:** remove only display/voice-control formatting, normalize whitespace/quotes/case, preserve meaningful words and interpolated placeholders (`$P`, `$N`, etc.). Use text similarity as evidence, not as the sole identifier.
4. **Neighbouring lines and branch context** to distinguish repeated phrases like “Yes,” “No,” greetings, or common farewell text.
5. **Manual adjudication:** leave ambiguous matches unresolved; generate a review report with both versions' source snippets and candidate scores.

Outputs should preserve these fields at minimum:

```json
{
  "npc_id": 42,
  "st": { "archive": "CONVERSE.A", "record": 42, "location": "<validated-offset-or-print-id>" },
  "towns": { "archive": "CONVERSE.A", "record": 42, "location": "<validated-offset>", "cue": "~P12" },
  "speech": { "file": "speech/char42.sam", "index_zero_based": 11 },
  "match": { "status": "verified", "method": "script+text", "confidence": 1.0 }
}
```

This record is **illustrative only**, not a verified in-game mapping. Use real source IDs, offsets, and filenames once inspected. No silent auto-mapping below an explicit confidence threshold. Include a CSV of unresolved entries, duplicate target locations, missing speech files, and cues with no ST equivalent.

**Important:** Different branches can print identical visible strings; don't use a global `NPC + text-prefix -> sample` table unless there is no stable script-location identifier available. The ideal runtime key is `NPC ID + ST script instruction/print-site`, with branch/occurrence disambiguation where required.

**Deliverable:** verified `speech-matches.json`, unambiguous cue coverage counts, and an actionable `unmatched.csv`.

### Phase 3 — Generate compact, IIgs-ready assets

Implement an offline packer that consumes **verified** mappings and emits:

- A compact sorted speech-cue index keyed by the stable dialogue event identifier available in the actual IIgs port.
- One or more contiguous audio resource/data files for fast GS/OS reads. Store a directory index of `(audio-id, file/volume, offset, length, rate, flags)`; decide whether to divide large data across multiple files after examining disk target constraints.
- 8-bit PCM mono at an established playback rate. Audition the source rate and 11,025 Hz vs ~14.7/16 kHz on actual DOC playback before choosing. Ensure correct DOC sample encoding/conversion, padding and DMA/oscillator buffering.
- A generated text/CSV debug map from game-dialogue location to `charN.sam` and sample number.

Preserve speech intelligibility. Start by implementing **one NPC and a small number of clips** in a test pack before deciding whether to include every dialogue sample. Avoid LZW decompression in the IIgs hot path unless benchmarks prove it advantageous. Do not load the entire speech set into RAM or DOC waveform RAM.

**Deliverable:** `SPEECH.IDX`, speech data file(s), and an asset-build manifest that records source checksums and exact conversion parameters.

### Phase 4 — Integrate into the existing IIgs conversation engine

Add the smallest possible hook to the already-functional port:

```c
/* Pseudocode, not an API that already exists. */
void on_dialogue_emit(uint16_t npc_id, uint32_t stable_print_id,
                      const char *visible_text) {
    const SpeechCue *cue = speech_index_lookup(npc_id, stable_print_id);
    if (cue && speech_enabled)
        speech_queue(cue->audio_id);
}
```

- Add the hook where the engine **emits** a conversation script's text, preserving the original player-visible text and control flow.
- If stable print IDs cannot be extracted, add logging/instrumentation first; use normalized-text matching only as a clearly labeled fallback with ambiguity checks.
- Use a **single spoken-line queue** initially; never allow new NPC samples to trample an unfinished voice buffer. Define behavior for next text page, new NPC, conversation exit, skip/advance, scene change, pause and save/load.
- Stream from GS/OS with double buffering or equivalent, reusing proven Monkey Island PCM/DOC code where available. Keep audio timing independent of rendering and conversation VM execution.
- Offer an **Enable Speech** setting, keep the silent-port behavior unchanged when speech assets are absent, and consider ducking tracker music during voiced lines rather than blocking music outright.
- Log missing cue, missing asset, and stream underrun errors without breaking gameplay.
- Profile 16 MHz first, then 48 MHz; do not assume a successful emulator run proves real-hardware disk I/O timing.

**Deliverable:** a short demonstrable, voiced dialogue in the real IIgs game, with the original gameplay still working when speech is disabled.

### Phase 5 — Validation and expansion

- Test a cross-section of NPCs, branches, `yes/no` answers, keywords, variable substitutions, mid-sentence cue markers, repeated text, guards and wisps, NPCs with no speech, and NPCs with multiple `.sam` samples.
- Verify there is **no wrong-voice cross-talk** when changing NPCs or entering/leaving conversations.
- A/B-listen several original FM Towns recordings against Mac-extracted WAV and IIgs output for pitch, timing, clipping, signedness and quality.
- Verify cue matching uses the *actual* path taken through the ST script, not just the human-readable dialogue string.
- Track `total cues`, `samples extractable`, `verified matches`, `ambiguous`, `unmatched`, `missing assets`, and `IIgs runtime failures`; report totals, not anecdotes.
- Run a silent-mode regression test of gameplay, cinematics, saves/loads and mouse input.
- Expand coverage only when automatic matches and manually inspected exceptions produce reliable results.

**Acceptance gate for initial speech milestone:** an NPC speaks the right clip for the right printed line in multiple conditional dialogue branches; skipping or exiting cannot play speech from the wrong conversation; silence mode is unaffected; and the audio stream is stable on targeted hardware.

## Optional follow-on: FM Towns effects (not part of first speech milestone)

Nuvie's `TownsSfxManager.cpp` documents the source effects banks `sounds1.dat` / `sounds2.dat` and known sample assignments. Extract these with the same offline tooling, map the existing IIgs game effect events to appropriate samples, and reserve DOC playback capacity for effects. This is **separate from dialogue synchronization** and should not delay the first working voiced NPC.

## Implementation conventions for Claude

1. **Inspect before editing.** Locate the *current* Apple IIgs source, the FM Towns assets, and the ST `CONVERSE` resources. Confirm real file layouts, record counts and cue syntax before writing integration code.
2. **Protect the existing game.** Preserve the silent port as a functional fallback. Make narrow, reviewable commits: extractor, manifest, matcher, packer, IIgs hook, audio runtime, test coverage.
3. **Build tools for repeatability.** Source assets are inputs; generated audio and indexes must be reproducible. Include unit tests around archive offset flags, missing entries, LZW decompression, one-based versus zero-based numbering, and non-English/port-specific differences.
4. **Never fabricate mappings.** Low-confidence or missing cues are silent by default and explicitly reported.
5. **Be clear about rights.** Do not commit or distribute the original CD image, ripped PCM, or converted voice clips into public source repositories without appropriate redistribution authorization. Source code and build scripts can be shared separately.
6. **Show tangible increments.** Stop after each milestone to report build commands, actual coverage, playable sample paths and remaining blockers; don't claim final coverage before inspecting the disc.

## The first concrete task

**Start with a proof of concept, not a full conversion.** On the Mac:

1. Inspect and list the FM Towns `SPEECH/` directory and `CONVERSE.A/B`.
2. Extract **one** `charN.sam` into several numbered WAVs using the Nuvie reference format.
3. Decode the corresponding FM Towns conversation script and print real `~P` markers with nearby dialogue text and script offsets.
4. Decode that NPC's Atari ST dialogue from `ultimavi-decomp/extracted/disk4/CONVERSE.A/B`.
5. Produce and manually verify a small `ST print site -> FM Towns sample` mapping.
6. Only then inspect the actual IIgs dialogue-rendering path and wire up one speech cue.

If FM Towns files or current IIgs port sources are missing, implement/document only the demonstrable offline portions and clearly list the files needed for the next step. **Do not invent filenames, extracted samples, matching results or integration outcomes.**
