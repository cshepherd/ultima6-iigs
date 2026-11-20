#!/usr/bin/env python3
"""The FM Towns Ultima VI's speech, and where it belongs in the Atari
ST's conversations (host side; nothing here runs on the IIGS).

    u6speech.py inspect TOWNS
    u6speech.py extract-audio TOWNS --out DIR [--npc N]... [--raw] [--list-only]
    u6speech.py dump-dialogue SOURCE --edition towns|st --out FILE.json
    u6speech.py match TOWNS.json ST.json --out MATCHES.json [--unmatched FILE.csv] [--samples SAMPLES.json]
    u6speech.py show MATCHES.json --npc N
    u6speech.py pack TOWNS MATCHES.json --out VOLUME.hfs [--npc N]... [--no-voices]   (with the sound effects, SFX)

TOWNS is the disc: its .cue, .bin or .iso (read as it is, tools/speech/
iso.py) or a folder its files were copied to. The ST's files are a folder
(../ultimavi-decomp/extracted).

What the disc has, as found there (docs/fmtowns-audit.md):

- SPEECH/CHARn.SAM, one for each character who speaks: a library (u6conv.py)
  of that character's lines, each LZW-packed. Unpacked, a line is a word,
  its sampling rate (16000 in every one), then the sound: a byte a sample,
  sign and magnitude (bit 7 the sign, as the FM Towns' sound chip takes
  them), not two's complement.
- CONVERSE.A and .B, the same scripts as the ST's with the spoken lines
  marked: "~L12" where line 12 of this character begins, "~P12" where it
  ends, at which the game plays entry 11 of the character's library.
  (CONVERSE.C and .D are the same in Japanese, with JSPEECH.)

The ST's scripts have no such marks, and their text is not quite the FM
Towns': the two are laid side by side (`match`) and each "~P" is given
the place in the ST's script where the same words end. That place, the
character's number and an offset in its script, is what the IIGS's game
has in hand when it prints the words (Talk_PC, src/game/seg_1703.c).
"""
import argparse
import csv
import difflib
import hashlib
import json
import os
import re
import struct
import sys
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import iso  # noqa: E402
import u6conv  # noqa: E402

# Characters whose script and speech have different numbers: the wisps'
# script is 201 and the guards' 202 (CONVERSE.B's places 102 and 103, which
# the game loads for any wisp or guard: src/game/seg_2FC1.c), and their
# lines are CHAR229.SAM and CHAR228.SAM. `inspect` checks it by counting.
SPEECH_FILE = {201: 229, 202: 228}
NEAR = 0.80                             # a cue whose words agree less with the ST's is left silent


# ---- where the files come from ----

class Source:
    """A disc image or a folder: read(name) is a file's bytes, names()
    the paths there, upper case."""

    def __init__(self, path):
        self.path = path
        self.disc = None
        if os.path.isdir(path):
            self.root = path
            images = [f for f in sorted(os.listdir(path)) if f.lower().endswith(".cue")]
            if images and not any(f.upper() == "CONVERSE.A" for f in os.listdir(path)):
                self.disc = iso.Disc(os.path.join(path, images[0]))
        else:
            self.disc = iso.Disc(path)
        if self.disc:
            self.index = {p.upper(): e for p, e in self.disc.walk()}

    def names(self):
        if self.disc:
            return sorted(self.index)
        out = []
        for base, _, files in os.walk(self.root):
            for f in files:
                out.append(os.path.relpath(os.path.join(base, f), self.root).replace(os.sep, "/").upper())
        return sorted(out)

    def read(self, name):
        if self.disc:
            if name.upper() not in self.index:
                raise FileNotFoundError(f"{name} is not on the disc")
            return self.disc.read(self.index[name.upper()])
        for base, _, files in os.walk(self.root):
            for f in files:
                p = os.path.join(base, f)
                if os.path.relpath(p, self.root).replace(os.sep, "/").upper() == name.upper():
                    return open(p, "rb").read()
        raise FileNotFoundError(f"{name} not found under {self.root}")


def libraries(source):
    return {name: u6conv.Library(source.read(name), name) for name in ("CONVERSE.A", "CONVERSE.B")}


def scripts_of(libs):
    """{character's number: script bytes}"""
    out = {}
    for i in range(len(libs["CONVERSE.A"].items)):
        s = libs["CONVERSE.A"].unpacked(i)
        if s is not None:
            out[i] = s
    for i in range(len(libs["CONVERSE.B"].items)):
        s = libs["CONVERSE.B"].unpacked(i)
        if s is not None:
            out[99 + i] = s
    return out


def speech_name(npc):
    return f"SPEECH/CHAR{SPEECH_FILE.get(npc, npc)}.SAM"


# ---- the sound ----

def pcm_of(line):
    """(rate, samples as signed numbers -127..127) of an unpacked line."""
    if len(line) < 2:
        raise ValueError("a line of speech shorter than its header")
    rate = struct.unpack_from("<H", line, 0)[0]
    return rate, [(-(b & 0x7F) if b & 0x80 else b) for b in line[2:]]


def write_wav(path, rate, samples):
    w = wave.open(path, "wb")
    w.setnchannels(1)
    w.setsampwidth(1)
    w.setframerate(rate)
    w.writeframes(bytes(128 + v for v in samples))      # (a WAV of 8 bits is unsigned)
    w.close()


# ---- the spoken lines of an FM Towns script ----

MARK = re.compile(rb"~([LP])(\d+)")
HINT = re.compile(rb"\+\d+[A-Za-z]+\+")   # ("+5mantra+": a word the FM Towns' menu offers; not printed)


def cues(script):
    """Every "~Pn" of a script: [{cue, p_at, l_at, text, ops_inside}], in
    the script's order. text: what is printed between the "~Ln" before it
    (or, without one, the cue before or the start of that run of text)
    and the "~Pn", commands left out."""
    toks = u6conv.tokens(script)
    keys = u6conv.keyword_spans(toks)
    out = []
    last_l = {}                         # line number: offset of its "~L" (after the mark)
    last_p = None
    for kind, at, body in toks:
        if kind != "text" or at in keys:
            continue
        for m in MARK.finditer(body):
            n = int(m.group(2))
            if m.group(1) == b"L":
                last_l[n] = at + m.end()
                continue
            p_at = at + m.start()
            l_at = last_l.pop(n, None)
            begin = l_at if l_at is not None else max(at, last_p or 0)
            between = script[begin:p_at]
            text = bytearray()
            ops = False
            for k2, a2, b2 in u6conv.tokens(between):
                if k2 == "text":
                    text += b2
                else:
                    ops = True
            out.append(dict(cue=n, p_at=p_at, l_at=l_at, ops_inside=ops,
                            text=MARK.sub(b"", bytes(text)).decode("ascii", "replace").strip()))
            last_p = at + m.end()
    return out


# ---- a script as a row of words, to be laid beside another ----

WORD = re.compile(rb"[A-Za-z0-9$#']+")
ANCHORS = {0xA1, 0xA2, 0xA3, 0xB0, 0xB6, 0xCB, 0xEE, 0xEF, 0xF1, 0xF2, 0xF6, 0xF7, 0xF8, 0xF9, 0xFB, 0xFC}


def row(script):
    """[(item, start, end)] and {offset of a "~P": index of the item it
    follows}. item: ("w", word) for a printed word (lower case), ("k",
    word) for a keyword the player may say, ("o", command) for a command
    that shapes the conversation. start, end: the word's offsets in the
    script; end takes in the punctuation that closes it."""
    toks = u6conv.tokens(script)
    keys = u6conv.keyword_spans(toks)
    items, marks = [], {}
    for kind, at, body in toks:
        if kind == "op":
            if body[0] in ANCHORS:
                items.append((("o", body[0]), at, at + len(body)))
            continue
        clean = bytearray(body)
        for m in list(MARK.finditer(body)) + list(HINT.finditer(body)):
            clean[m.start():m.end()] = b" " * (m.end() - m.start())
        for m in MARK.finditer(body):
            if m.group(1) == b"P":
                marks[at + m.start()] = None
        pending = sorted(o for o in marks if marks[o] is None and at <= o < at + len(body))
        for m in WORD.finditer(bytes(clean)):
            while pending and pending[0] <= at + m.start():
                marks[pending.pop(0)] = len(items) - 1
            word = m.group().decode("ascii").lower().strip("'")
            if not word:
                continue
            end = m.end()
            while end < len(clean) and clean[end:end + 1] in b".,!?;:\"')`":
                end += 1
            items.append((("k" if at in keys else "w", word), at + m.start(), at + end))
        for o in pending:
            marks[o] = len(items) - 1
    return items, marks


def words_of(text):
    return [w.lower().strip("'") for w in re.findall(r"[A-Za-z0-9$#']+", text) if w.strip("'")]


# ---- inspect ----

def cmd_inspect(args):
    src = Source(args.source)
    names = src.names()
    sams = sorted((n for n in names if re.fullmatch(r"SPEECH/CHAR\d+\.SAM", n)),
                  key=lambda n: int(re.search(r"\d+", n).group()))
    print(f"{args.source}: {len(names)} files" + (f", volume {src.disc.volume}" if src.disc else ""))
    for name in ("CONVERSE.A", "CONVERSE.B", "CONVERSE.C", "CONVERSE.D"):
        if name in names:
            data = src.read(name)
            lib = u6conv.Library(data, name)
            print(f"  {name}: {len(data)} bytes, sha1 {hashlib.sha1(data).hexdigest()[:12]}, "
                  f"{sum(i is not None for i in lib.items)} scripts in {len(lib.items)} places")
    scripts = scripts_of(libraries(src))
    total = packed = unpacked = 0
    rates, counts = {}, {}
    for name in sams:
        data = src.read(name)
        lib = u6conv.Library(data, name)
        n = int(re.search(r"\d+", name).group())
        counts[n] = sum(i is not None for i in lib.items)
        packed += len(data)
        for item in lib.items:
            if item is None:
                continue
            total += 1
            unpacked += struct.unpack_from("<L", item, 0)[0] - 2
        if args.rates:
            for i, item in enumerate(lib.items):
                if item is not None:
                    r = struct.unpack_from("<H", lib.unpacked(i), 0)[0]
                    rates[r] = rates.get(r, 0) + 1
    print(f"  SPEECH: {len(sams)} files, {total} lines, {packed:,} bytes packed, {unpacked:,} samples")
    if rates:
        print("  sampling rates in the lines' headers: " + ", ".join(f"{r} Hz x{c}" for r, c in sorted(rates.items())))
        rate = max(rates, key=rates.get)
        print(f"  that is {unpacked / rate / 3600:.2f} hours")
    n_cues = 0
    bad = []
    for npc, script in sorted(scripts.items()):
        cs = cues(script)
        n_cues += len(cs)
        have = counts.get(SPEECH_FILE.get(npc, npc), 0)
        most = max((c["cue"] for c in cs), default=0)
        if most > have:
            bad.append(f"script {npc} asks for line {most}, its file has {have}")
    spoken = {npc for npc, s in scripts.items() if cues(s)}
    files_for = {SPEECH_FILE.get(npc, npc) for npc in spoken}
    print(f"  scripts: {len(scripts)}, {len(spoken)} of them with spoken lines, {n_cues} \"~P\" marks in all")
    print("  speech files no script asks for: " + (", ".join(str(n) for n in sorted(set(counts) - files_for)) or "none"))
    print("  scripts with marks and no speech file: "
          + (", ".join(str(n) for n in sorted(spoken) if SPEECH_FILE.get(n, n) not in counts) or "none"))
    for line in bad:
        print("  " + line)
    return 0


# ---- extract-audio ----

def cmd_extract(args):
    src = Source(args.source)
    names = [n for n in src.names() if re.fullmatch(r"SPEECH/CHAR\d+\.SAM", n)]
    wanted = set(args.npc)
    manifest = []
    for name in sorted(names, key=lambda n: int(re.search(r"\d+", n).group())):
        n = int(re.search(r"\d+", name).group())
        if wanted and n not in wanted:
            continue
        data = src.read(name)
        lib = u6conv.Library(data, name)
        folder = os.path.join(args.out, f"char_{n:03d}")
        if not args.list_only:
            os.makedirs(folder, exist_ok=True)
        for i, item in enumerate(lib.items):
            if item is None:
                continue
            line = lib.unpacked(i)
            rate, samples = pcm_of(line)
            if args.rate:
                rate = args.rate
            out = os.path.join(folder, f"line_{i + 1:03d}.wav")
            if not args.list_only:
                write_wav(out, rate, samples)
                if args.raw:
                    open(out[:-4] + ".raw", "wb").write(line[2:])
            manifest.append(dict(file=name, speech_file=n, index_zero_based=i, marker_number=i + 1,
                                 rate=rate, samples=len(samples), seconds=round(len(samples) / rate, 3),
                                 packed_bytes=len(item), sha1=hashlib.sha1(line).hexdigest(),
                                 peak=max((abs(v) for v in samples), default=0),
                                 wav=None if args.list_only else os.path.relpath(out, args.out)))
    os.makedirs(args.out, exist_ok=True)
    json.dump(dict(source=os.path.basename(args.source), encoding="8-bit sign and magnitude, one channel",
                   lines=manifest), open(os.path.join(args.out, "speech-samples.json"), "w"), indent=1)
    print(f"{len(manifest)} lines of {len({m['speech_file'] for m in manifest})} characters in {args.out} "
          f"({sum(m['seconds'] for m in manifest) / 60:.1f} minutes)")
    return 0


# ---- dump-dialogue ----

def cmd_dump(args):
    if args.edition == "towns":
        src = Source(args.source)
        libs = libraries(src)
    else:
        import u6st
        libs = {name: u6conv.Library(u6st.read(args.source, name), name) for name in ("CONVERSE.A", "CONVERSE.B")}
    out = []
    for npc, script in sorted(scripts_of(libs).items()):
        archive, record = u6conv.script_place(npc)
        try:
            _, name, desc, main = u6conv.header(script)
        except ValueError:
            name, desc, main = "", 0, 0
        toks = u6conv.tokens(script)
        keys = u6conv.keyword_spans(toks)
        entry = dict(npc=npc, archive=archive, record=record, name=name, size=len(script),
                     sha1=hashlib.sha1(script).hexdigest(), description_at=desc, main_at=main,
                     tokens=[dict(at=at, kind="keyword" if at in keys else kind,
                                  **({"text": body.decode("ascii", "replace")} if kind == "text"
                                     else {"hex": body.hex()}))
                             for kind, at, body in toks])
        if args.edition == "towns":
            entry["cues"] = cues(script)
            entry["speech_file"] = speech_name(npc)
        entry["script_hex"] = script.hex()
        out.append(entry)
    json.dump(dict(edition=args.edition, source=os.path.basename(os.path.abspath(args.source)), scripts=out),
              open(args.out, "w"), indent=1)
    n = sum(len(e.get("cues", ())) for e in out)
    print(f"{args.out}: {len(out)} scripts" + (f", {n} spoken lines marked" if args.edition == "towns" else ""))
    return 0


# ---- match ----

def match_script(towns, st):
    """A script of each edition laid side by side: for every cue of the FM
    Towns', where the same words end in the ST's, and how sure that is."""
    t_items, t_marks = row(towns)
    s_items, _ = row(st)
    sm = difflib.SequenceMatcher(None, [i[0] for i in t_items], [i[0] for i in s_items], autojunk=False)
    to_st = {}
    for a, b, n in sm.get_matching_blocks():
        for k in range(n):
            to_st[a + k] = b + k
    # the index of the first item of each cue
    starts = {}
    for c in cues(towns):
        begin = c["l_at"]
        if begin is None:
            begin = c["p_at"] - 1
            while begin > 0 and u6conv.is_text(towns[begin - 1]) and not MARK.match(towns, begin - 1):
                begin -= 1
        starts[c["p_at"]] = begin
    out = []
    for c in cues(towns):
        last = t_marks.get(c["p_at"])
        r = dict(cue=c["cue"], towns_at=c["p_at"], towns_text=c["text"], ops_inside=c["ops_inside"],
                 status="unmatched", confidence=0.0, st_at=None, st_text="", why="")
        out.append(r)
        want = words_of(c["text"])
        if last is None or not want:
            r["why"] = "no words in the line"
            continue
        first = last
        while first > 0 and t_items[first - 1][1] >= starts[c["p_at"]]:
            first -= 1
        mine = [k for k in range(first, last + 1) if t_items[k][0][0] == "w"]
        hit = [k for k in mine if k in to_st]
        if not hit:
            r["why"] = "none of its words found in the ST's script in this place"
            continue
        a, b = to_st[hit[0]], to_st[hit[-1]]
        got = [s_items[k][0][1] for k in range(a, b + 1) if s_items[k][0][0] == "w"]
        said = [t_items[k][0][1] for k in mine]
        ratio = difflib.SequenceMatcher(None, said, got, autojunk=False).ratio()
        ends = hit[-1] == mine[-1]      # its last word is the ST's too
        # what is on either side agrees as well
        before = first > 0 and to_st.get(first - 1) == a - 1
        after = last + 1 < len(t_items) and to_st.get(last + 1) == b + 1
        r["st_at"] = s_items[b][2]
        r["st_from"] = s_items[a][1]
        r["st_text"] = st[s_items[a][1]:s_items[b][2]].decode("ascii", "replace")
        r["confidence"] = round(ratio, 3)
        # (IF, ELSE, ENDIF; a $CB in a line is only a wait for a key, which
        # the FM Towns leaves out)
        branches = any(x in (0xA1, 0xA2, 0xA3) for x in st[s_items[a][1]:s_items[b][2]])
        if branches and not c["ops_inside"]:
            # The ST chooses between words inside this line ("prince" or
            # "princess") where the FM Towns has a line, and a recording,
            # for each choice: one place in the ST's script, two voices.
            r["why"] = "the ST chooses between words inside the line; the FM Towns recorded each choice apart"
            continue
        if said == got:
            r["status"] = "exact" if (len(said) >= 3 or before or after) else "unmatched"
            if r["status"] == "unmatched":
                r["why"] = "a word or two, and nothing around them agrees: could be anywhere"
        elif ratio >= NEAR and ends:
            r["status"] = "near"
        else:
            r["why"] = ("its last word is not the ST's" if ratio >= NEAR else
                        f"the ST's words there agree only {ratio:.2f}")
    return out


def cmd_match(args):
    towns = json.load(open(args.towns))
    st = json.load(open(args.st))
    st_scripts = {e["npc"]: e for e in st["scripts"]}
    durations = {}
    if args.samples:
        for line in json.load(open(args.samples))["lines"]:
            durations[(line["speech_file"], line["marker_number"])] = line["seconds"]
    records, rows = [], []
    totals = dict(cues=0, exact=0, near=0, unmatched=0, no_script=0)
    per = []
    for e in towns["scripts"]:
        if not e.get("cues"):
            continue
        npc = e["npc"]
        other = st_scripts.get(npc)
        if other is None:
            totals["cues"] += len(e["cues"])
            totals["no_script"] += len(e["cues"])
            for c in e["cues"]:
                rows.append([npc, e["name"], c["cue"], "no-st-script", 0, c["text"], "", "the ST has no script of this number"])
            continue
        found = match_script(bytes.fromhex(e["script_hex"]), bytes.fromhex(other["script_hex"]))
        counts = dict(exact=0, near=0, unmatched=0)
        for r in found:
            totals["cues"] += 1
            totals[r["status"]] += 1
            counts[r["status"]] += 1
            file_no = SPEECH_FILE.get(npc, npc)
            rec = dict(npc_id=npc, name=e["name"],
                       st=dict(archive=other["archive"], record=other["record"], location=r["st_at"],
                               text_from=r.get("st_from"), text=r["st_text"]),
                       towns=dict(archive=e["archive"], record=e["record"], location=r["towns_at"],
                                  cue=f"~P{r['cue']}", text=r["towns_text"], ops_inside=r["ops_inside"]),
                       speech=dict(file=f"SPEECH/CHAR{file_no}.SAM", index_zero_based=r["cue"] - 1,
                                   seconds=durations.get((file_no, r["cue"]))),
                       match=dict(status=r["status"], method="script order and words",
                                  confidence=r["confidence"], why=r["why"]))
            records.append(rec)
            if r["status"] == "unmatched":
                rows.append([npc, e["name"], r["cue"], "unmatched", r["confidence"], r["towns_text"],
                             r["st_text"], r["why"]])
        per.append((npc, e["name"], len(found), counts))
    # two cues at one place in the ST's script: only one can be played there
    seen = {}
    for rec in records:
        if rec["match"]["status"] == "unmatched":
            continue
        key = (rec["npc_id"], rec["st"]["location"])
        if key in seen and seen[key]["speech"]["index_zero_based"] != rec["speech"]["index_zero_based"]:
            for r2 in (seen[key], rec):
                rows.append([r2["npc_id"], r2["name"], r2["towns"]["cue"][2:], "same-place",
                             r2["match"]["confidence"], r2["towns"]["text"], r2["st"]["text"],
                             f"two lines end at {key[1]} of the ST's script"])
            rec["match"]["status"] = "unmatched"
            rec["match"]["why"] = "another line ends at the same place"
            totals[seen[key]["match"]["status"] if False else "unmatched"] += 0
        else:
            seen[key] = rec
    final = dict(exact=0, near=0, unmatched=0)
    for rec in records:
        final[rec["match"]["status"]] += 1
    json.dump(dict(towns=towns["source"], st=st["source"], near_threshold=NEAR,
                   totals=dict(cues=totals["cues"], no_st_script=totals["no_script"], **final),
                   matches=records), open(args.out, "w"), indent=1)
    if args.unmatched:
        with open(args.unmatched, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["npc", "name", "cue", "kind", "confidence", "fm_towns_text", "st_text_there", "why"])
            w.writerows(rows)
    print(f"{totals['cues']} spoken lines in {len(per)} scripts: {final['exact']} exact, {final['near']} near "
          f"(the words agree {NEAR:.2f} or better and end alike), {final['unmatched']} left silent"
          + (f", {totals['no_script']} with no ST script" if totals["no_script"] else ""))
    if args.verbose:
        for npc, name, n, c in per:
            print(f"  {npc:3d} {name:18.18s} {n:3d} lines: {c['exact']:3d} exact {c['near']:3d} near {c['unmatched']:3d} silent")
    return 0


# ---- pack: the IIGS's speech volume ----
#
# The sound chip plays the speech through NinjaTracker's NTPstreamsound
# (src/platform/iigs/bgspeech.c): its oscillators step through a 512-byte
# buffer at resolution 1, so a sample is played every 512 / FC of the
# chip's scans, and with all 32 oscillators on (the player's setting) it
# scans 7,159,090 / 8 / 34 times a second. FC 214 is the nearest to
# 11,025 Hz: 11,000.9. Everything is made at that rate, so it is at its
# own pitch on the machine.

DOC_SCAN = 7159090.5 / 8 / 34
FC = 214
RATE = DOC_SCAN * FC / 512
CLIP_ROUND = 256                        # a line is padded with silence to a whole number of these
TO_SIGNED = bytes((-(b & 0x7F) if b & 0x80 else b) & 0xFF for b in range(256))   # sign and magnitude to two's complement


def resample_exact(line):
    """One sound of the disc's (header word and sign-and-magnitude bytes)
    as the chip will play it: unsigned bytes at RATE, never 0, no more."""
    import subprocess
    rate = struct.unpack_from("<H", line, 0)[0]
    raw = line[2:].translate(TO_SIGNED)
    r = subprocess.run(["sox", "-q", "-t", "s8", "-r", str(rate), "-c", "1", "-",
                        "-t", "u8", "-r", f"{RATE:.3f}", "-c", "1", "-", "vol", "0.95"],
                       input=raw, capture_output=True, check=True)
    return r.stdout.replace(b"\0", b"\1")


def resample(line):
    """A line of speech: resample_exact's, padded with silence to a whole
    number of CLIP_ROUND bytes."""
    out = resample_exact(line)
    return out + b"\x80" * (-len(out) % CLIP_ROUND)


def speech_file(lines, fc=FC):
    """A script's file: "U6SP", a version, the count, FC, the rate in Hz,
    then for each line (sorted by where it starts) its start and end in
    the ST's script, where its sound is in this file and how long, as
    words and longs; then the sounds."""
    head_len = 12 + 12 * len(lines)
    table, body = b"", b""
    for start, end, sound in lines:
        table += struct.pack("<HHLL", start, end, head_len + len(body), len(sound))
        body += sound
    return struct.pack("<4sHHHH", b"U6SP", 1, len(lines), fc, int(round(RATE))) + table + body


# ---- the sound effects (docs/fmtowns-audit.md, "The sound effects") ----
#
# SOUNDS1.DAT is one LZW item, unpacked a library; SOUNDS2.DAT a library
# whose items are not packed. Each sound is as the speech's: a word, its
# rate, then sign-and-magnitude bytes. They go to one file on the speech's
# volume, SFX, made at the speech's rate. After each, SFX_TAIL bytes of
# silence: the player stops a stream when it has copied the block that
# reaches the end, before the last block or two are heard
# (ninjatrackerp.s interrupt_streamsound), and what it cuts is then that.

SFX_TAIL = 512


def sfx_items(src):
    """The two libraries' sounds as stored (None for an empty place), each
    list cut after its last sound."""
    one = u6conv.Library(struct.pack("<L", 4) + src.read("SOUNDS1.DAT"), "SOUNDS1.DAT").unpacked(0)
    lists = [u6conv.Library(one, "SOUNDS1.DAT (unpacked)").items,
             u6conv.Library(src.read("SOUNDS2.DAT"), "SOUNDS2.DAT").items]
    out = []
    for items in lists:
        items = list(items)
        while items and items[-1] is None:
            items.pop()
        out.append(items)
    return out


def sfx_file(lists, fc=FC):
    """SFX: "U6FX", a version, how many places in each library, FC, the
    rate in Hz; then for each place (the first library's, then the
    second's) where its sound is in the file, how long it is (without its
    tail of silence) and the rate it was made for on the FM Towns, as a
    long, a long and two words (the second 0); then the sounds."""
    from concurrent.futures import ThreadPoolExecutor
    flat = [item for items in lists for item in items]
    with ThreadPoolExecutor(max_workers=8) as pool:
        sounds = list(pool.map(lambda it: resample_exact(it) if it else b"", flat))
    head_len = 14 + 12 * len(flat)
    table, body = b"", b""
    for item, sound in zip(flat, sounds):
        rate = struct.unpack_from("<H", item, 0)[0] if item else 0
        table += struct.pack("<LLHH", head_len + len(body) if sound else 0, len(sound), rate, 0)
        if sound:
            body += sound + b"\x80" * SFX_TAIL
    head = struct.pack("<4sHHHHH", b"U6FX", 1, len(lists[0]), len(lists[1]), fc, int(round(RATE)))
    return head + table + body, sounds


def cmd_pack(args):
    from concurrent.futures import ThreadPoolExecutor
    import hfs
    src = Source(args.source)
    data = json.load(open(args.matches))
    by_script = {}
    for r in data["matches"]:
        if r["match"]["status"] == "unmatched":
            continue
        if args.no_voices or (args.npc and r["npc_id"] not in args.npc):
            continue
        by_script.setdefault(r["npc_id"], []).append(r)
    files, seconds, lines_total = [], 0.0, 0
    for npc in sorted(by_script):
        recs = by_script[npc]
        lib = u6conv.Library(src.read(recs[0]["speech"]["file"]), recs[0]["speech"]["file"])
        chosen = {}
        for r in sorted(recs, key=lambda r: r["st"]["text_from"]):
            start = r["st"]["text_from"]
            if start not in chosen:     # (two lines that begin at one place: the first)
                chosen[start] = r
        work = [(start, r["st"]["location"], lib.unpacked(r["speech"]["index_zero_based"]))
                for start, r in sorted(chosen.items())]
        with ThreadPoolExecutor(max_workers=8) as pool:
            sounds = list(pool.map(lambda w: resample(w[2]), work))
        lines = [(start, end, sound) for (start, end, _), sound in zip(work, sounds)]
        files.append((f"S{npc:03d}", speech_file(lines)))
        seconds += sum(len(x) for _, _, x in lines) / RATE
        lines_total += len(lines)
    scripts = len(files)
    sfx, sounds = sfx_file(sfx_items(src))
    files.append(("SFX", sfx))
    files.append(("INFO", json.dumps(dict(version=1, rate=round(RATE, 1), fc=FC, scripts=scripts,
                                          lines=lines_total, effects=sum(1 for s in sounds if s)))
                  .encode("ascii")))
    # (SFX and INFO first: in MAME, GS/OS reads the volume on the slot-5
    # CFFA2 only as far as 32 MB, its 65,535 blocks; docs/fmtowns-audit.md)
    info = hfs.make(args.out, args.volume, files, first=("SFX", "INFO"))
    print(f"{args.out}: volume {args.volume}, {scripts} scripts, {lines_total} lines, "
          f"{seconds / 60:.1f} minutes at {RATE:.1f} Hz; {sum(1 for s in sounds if s)} sound effects "
          f"({len(sfx):,} bytes); {info['sectors'] * 512:,} bytes")
    return 0


def cmd_show(args):
    data = json.load(open(args.matches))
    for rec in data["matches"]:
        if rec["npc_id"] != args.npc:
            continue
        m = rec["match"]
        print(f"{rec['towns']['cue']:>5s} {m['status']:9s} {m['confidence']:.2f}  ST at {rec['st']['location']}"
              + (f"  ({rec['speech']['seconds']} s)" if rec["speech"].get("seconds") else ""))
        print(f"      towns: {rec['towns']['text']!r}"[:200])
        if rec["st"]["text"] != rec["towns"]["text"]:
            print(f"      st:    {rec['st']['text']!r}"[:200] + (f"   [{m['why']}]" if m["why"] else ""))
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("inspect")
    p.add_argument("source")
    p.add_argument("--rates", action="store_true", help="unpack every line to read its sampling rate (a minute)")
    p.set_defaults(run=cmd_inspect)
    p = sub.add_parser("extract-audio")
    p.add_argument("source")
    p.add_argument("--out", required=True)
    p.add_argument("--npc", type=int, action="append", default=[], help="only this speech file's number")
    p.add_argument("--rate", type=int, help="write this rate in the WAVs instead of the lines' own")
    p.add_argument("--raw", action="store_true", help="the bytes as they are as well (.raw)")
    p.add_argument("--list-only", action="store_true",
                   help="no sound files: only speech-samples.json, the list of every line")
    p.set_defaults(run=cmd_extract)
    p = sub.add_parser("dump-dialogue")
    p.add_argument("source")
    p.add_argument("--edition", choices=("towns", "st"), required=True)
    p.add_argument("--out", required=True)
    p.set_defaults(run=cmd_dump)
    p = sub.add_parser("match")
    p.add_argument("towns")
    p.add_argument("st")
    p.add_argument("--out", required=True)
    p.add_argument("--unmatched")
    p.add_argument("--samples", help="extract-audio's speech-samples.json, for the lines' lengths")
    p.add_argument("--verbose", action="store_true")
    p.set_defaults(run=cmd_match)
    p = sub.add_parser("pack")
    p.add_argument("source")
    p.add_argument("matches")
    p.add_argument("--out", required=True)
    p.add_argument("--volume", default="U6SPEECH")
    p.add_argument("--npc", type=int, action="append", default=[], help="only this script's lines")
    p.add_argument("--no-voices", action="store_true",
                   help="the sound effects only (SFX, INFO): for a player who wants no voices")
    p.set_defaults(run=cmd_pack)
    p = sub.add_parser("show")
    p.add_argument("matches")
    p.add_argument("--npc", type=int, required=True)
    p.set_defaults(run=cmd_show)
    args = ap.parse_args()
    return args.run(args)


if __name__ == "__main__":
    sys.exit(main())
