#!/usr/bin/env python3
"""Two things the old source does that fcc compiles into something else.

    check_game_source.py [SRC_DIR ...]       (default: src/game)

1. A function that runs off its end, or says "return;", while a caller
   uses its result. The MS-DOS and ST compilers left the last call's result
   in the register, and the source relies on it (AddObj did); fcc returns 0.
2. A function that takes a struct by value and is not declared in a header.
   A caller that has seen no prototype passes the struct's address; the
   function looks for the struct itself (docs/TOOLCHAIN.md).

3. A call, with no prototype in sight, that passes a constant of the
   wrong size: an integer where the function takes a pointer or a long (2
   bytes pushed, 4 expected, and every argument after it out of place),
   or a string where it takes an int. The game has none; this is here so
   that it stays so.

4. toupper or tolower of something with a side effect. In FGX's ctype.h
   they are macros that read their argument two or three times:
   "tolower(*p++)" walks more than one character. (This one is looked for
   in src/engine and src/platform as well: it was there that it bit.)
5. "(int)" of a pointer. Where pointers were ints the cast did nothing;
   here it drops the bank, and the pointer made from it again points
   into bank 0.

6. A call two of whose arguments can each draw a random number (call
   OSI_rand, or a function that may). fcc works a call's arguments out
   last to first, the ST's compiler first to last: the numbers would
   go to the wrong arguments. Three such calls were rewritten; this
   follows the call graph to see that there is no fourth.

The first two were found the hard way, by a test that made a moon gate,
the last two by a man who asked the Avatar's name. This reads
the source as text, with OBJ_C and GR_C taken as not defined (the build's
default), and knows C only as far as it needs to: function definitions at
the top level, "return", and whether a call stands as a statement of its
own. Exit status 1 if it finds either.
"""
import glob
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYWORDS = {"if", "while", "for", "switch", "return", "sizeof", "else", "do"}
TYPE_WORDS = {"int", "void", "unsigned", "char", "long", "static", "extern", "far", "short"}
# Macros of the game that are statements without a semicolon after them
# (mouse.h), and macros that take a statement as their argument
# (src/engine/viewcache.h): a call after or inside one stands by itself.
STATEMENT_MACROS = {"HideMouse", "ShowMouse", "ServeMouse"}
STATEMENT_ARG_MACROS = {"VIEW_OWN"}


def strip(src):
    """Comments and the insides of strings blanked, positions kept."""
    out, i, n = [], 0, len(src)
    while i < n:
        c = src[i]
        if src.startswith("/*", i):
            j = src.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append(re.sub(r"[^\n]", " ", src[i:j]))
            i = j
        elif c in "\"'":
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == "\\" else 1
            out.append(c + " " * (j - i - 1) + c)
            i = j + 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def preprocess(s):
    """Lines the default build does not compile blanked (#ifdef OBJ_C or
    GR_C), and every preprocessor line with them."""
    out, stack, more = [], [], False
    for ln in s.split("\n"):
        t = ln.strip()
        if more:                        # the rest of a #define that ends in a backslash
            more = t.endswith("\\")
            out.append("")
            continue
        more = t.startswith("#") and t.endswith("\\")
        m = re.match(r"#\s*(ifdef|ifndef|if|else|endif)\b\s*(\w*)", t)
        if m:
            kind, name = m.groups()
            if kind in ("ifdef", "ifndef", "if"):
                stack.append(kind == "ifndef" if name in ("OBJ_C", "GR_C") and kind != "if" else None)
            elif kind == "else":
                if stack and stack[-1] is not None:
                    stack[-1] = not stack[-1]
            elif stack:
                stack.pop()
            out.append("")
        elif t.startswith("#"):
            out.append("")
        else:
            out.append(ln if all(v is not False for v in stack) else "")
    return "\n".join(out)


def functions(s):
    """(name, parameters and K&R declarations, type words, start of the
    header, start of the body, end of the body) for each definition."""
    depth = last = 0
    n = len(s)
    for i, c in enumerate(s):
        if c == "{":
            if depth == 0:
                head = s[last:i]
                m = re.search(r"(\w+)\s*\(([^()]*)\)\s*((?:[^;{}()=]*;\s*)*)$", head)
                if m and m.group(1) not in KEYWORDS and "=" not in head[m.start():]:
                    j, d = i + 1, 1
                    while d and j < n:
                        d += (s[j] == "{") - (s[j] == "}")
                        j += 1
                    yield m.group(1), m.group(2) + ";" + m.group(3), head[:m.start()], last + m.start(), i + 1, j - 1
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                last = i + 1            # (not at a ";": K&R parameters have them)


def used(s, at):
    """Is the result of the call whose name starts at `at` used?"""
    k = at - 1
    while k >= 0 and s[k] in " \t\n":
        k -= 1
    prev = s[k] if k >= 0 else ";"
    if prev in ";{}":
        return False
    word = re.search(r"(\w+)\s*$", s[:k + 1])
    word = word.group(1) if word else ""
    if word in ("else", "do") or word in TYPE_WORDS or word in STATEMENT_MACROS:
        return False
    if prev == "(" and re.search(r"(\w+)\s*\($", s[:k + 1]) and \
            re.search(r"(\w+)\s*\($", s[:k + 1]).group(1) in STATEMENT_ARG_MACROS:
        return False
    if prev == ")":                     # "if(...) f();" and the like
        d, j = 0, k
        while j >= 0:
            d += (s[j] == ")") - (s[j] == "(")
            if d == 0:
                break
            j -= 1
        before = re.search(r"(\w+)\s*$", s[:j])
        if before and before.group(1) in ("if", "while", "for", "switch"):
            return False
    if prev == ":":                     # a label or a case; not "a ? b : f()"
        start = max(s.rfind(c, 0, k) for c in ";{}") + 1
        if "?" not in s[start:k]:
            return False
    return True


def size_class(decl):
    """p(ointer), l(ong), s(truct) or i(nt), for a parameter's declaration."""
    d = " ".join(decl.split())
    return ("p" if "*" in d or "[" in d else "s" if re.search(r"\b(struct|union)\b", d)
            else "l" if re.search(r"\blong\b", d) else "i")


def parameters(text):
    """([size class], declared in the parentheses?) from a definition's
    "int a, char *b;" or K&R "a, b; char *b;"."""
    head, _, rest = text.partition(";")
    items = [" ".join(x.split()) for x in head.split(",")] if head.strip() else []
    if not items or items == ["void"]:
        return [], True
    if not all(re.fullmatch(r"\w+", x) for x in items):
        return [size_class(x) for x in items], True
    types = {}
    for decl in rest.split(";"):
        m = re.match(r"((?:\w+\s+)+?)(.*)$", " ".join(decl.split()))
        for v in (m.group(2).split(",") if m else []):
            name = re.search(r"(\w+)\s*(\[.*\])?$", v.strip())
            if name:
                types[name.group(1)] = size_class(m.group(1) + " " + v)
    return [types.get(x, "i") for x in items], False


def arguments(s, at):
    """The arguments of the call whose "(" is at `at`, as text."""
    depth, cur, out = 0, "", []
    for c in s[at:]:
        if c == "(":
            depth += 1
            if depth == 1:
                continue
        elif c == ")":
            depth -= 1
            if depth == 0:
                return out + [cur.strip()] if cur.strip() or out else []
        if c == "," and depth == 1:
            out.append(cur.strip())
            cur = ""
        else:
            cur += c
    return out


def constant_class(arg):
    """The size class of an argument that is a constant, or None."""
    if re.fullmatch(r"-?(0x[0-9a-fA-F]+|\d+)|'.*'", arg):
        return "i"
    if re.fullmatch(r"-?(0x[0-9a-fA-F]+|\d+)[uU]?[lL]", arg):
        return "l"
    return "p" if arg.startswith('"') else None


def main():
    dirs = sys.argv[1:] or [os.path.join(ROOT, "src", "game")]
    texts, headers = {}, ""
    for d in dirs:
        for f in sorted(glob.glob(os.path.join(d, "*.c"))):
            texts[f] = preprocess(strip(open(f, encoding="latin1").read()))
        for f in sorted(glob.glob(os.path.join(d, "*.h"))):
            headers += strip(open(f, encoding="latin1").read())
    found = 0
    # 4. toupper and tolower of something with a side effect
    more = dict(texts)
    if not sys.argv[1:]:
        for d in ("src/engine", "src/platform/iigs", "src/platform/gsos"):
            for f in sorted(glob.glob(os.path.join(ROOT, d, "*.c"))):
                more[f] = strip(open(f, encoding="latin1").read())
    for f, t in more.items():
        for m in re.finditer(r"\b(toupper|tolower)\s*\(", t):
            arg = ",".join(arguments(t, m.end() - 1))
            if "++" in arg or "--" in arg or re.search(r"\w\s*\(", arg) or re.search(r"[^=!<>]=[^=]", arg):
                print(f"{os.path.relpath(f, ROOT)}:{t.count(chr(10), 0, m.start()) + 1}: "
                      f"{m.group(1)}({arg}): the macro reads its argument more than once")
                found += 1
    # 5. (int) of a pointer
    pointers = set(re.findall(r"\b(?:char|int|unsigned|long|void|struct\s+\w+)\s*(?:far\s*)?\*+\s*(\w+)\s*[\[;=,)]",
                              headers + "".join(texts.values())))
    for f, t in texts.items():
        for m in re.finditer(r"\(\s*(?:unsigned\s+)?int\s*\)\s*(\w+)", t):
            if m.group(1) in pointers and not re.match(r"\s*\(", t[m.end():]):
                print(f"{os.path.relpath(f, ROOT)}:{t.count(chr(10), 0, m.start()) + 1}: "
                      f"(int){m.group(1)}: a pointer's bank does not fit an int")
                found += 1
    defs = {}
    for f, s in texts.items():
        for name, params, kind, at, body, end in functions(s):
            defs[name] = (f, s, params, kind, at, body, end)
    # 6. two arguments that can each draw a random number
    calls = {name: set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", s[body:end]))
             for name, (f, s, params, kind, at, body, end) in defs.items()}
    draws, grew = {"OSI_rand"}, True
    while grew:
        grew = False
        for name, called in calls.items():
            if name not in draws and called & draws:
                draws.add(name)
                grew = True
    for f, t in texts.items():
        for m in re.finditer(r"\b(\w+)\s*\(", t):
            if m.group(1) in KEYWORDS:
                continue
            args = arguments(t, m.end() - 1)
            if sum(1 for a in args if set(re.findall(r"\b([A-Za-z_]\w*)\s*\(", a)) & draws) >= 2:
                print(f"{os.path.relpath(f, ROOT)}:{t.count(chr(10), 0, m.start()) + 1}: "
                      f"{m.group(1)}(...): two arguments can each draw a random number, and fcc "
                      "works them out last to first")
                found += 1
    for name, (f, s, params, kind, at, body, end) in sorted(defs.items()):
        where = f"{os.path.relpath(f, ROOT)}:{s.count(chr(10), 0, body) + 1}"
        # 2. a struct by value
        for p in re.split(r"[,;]", params):
            p = " ".join(p.split())
            if re.fullmatch(r"(struct|union) \w+ \w+", p) and not re.search(
                    r"\b" + name + r"\s*\([^;{}]*\b(struct|union)\b[^;{}]*\)\s*;", headers):
                print(f"{where}: {name} takes \"{p}\" by value and no header declares it: "
                      "callers elsewhere pass the struct's address")
                found += 1
        # 3. a constant of the wrong size, where no prototype is in sight
        classes, declared = parameters(params)
        proto = r"\b" + name + r"\s*\(\s*[^;{}()]*\b(int|char|long|unsigned|struct|void)\b[^;{}]*\)\s*;"
        if any(c != "i" for c in classes) and not re.search(proto, headers):
            for g, t in texts.items():
                for m in re.finditer(r"\b" + re.escape(name) + r"\s*\(", t):
                    if (g == f and (at <= m.start() <= body or (declared and m.start() > at))) \
                            or re.search(proto, t[:m.start()]):
                        continue
                    for want, arg in zip(classes, arguments(t, m.end() - 1)):
                        have = constant_class(arg)
                        if have and (have == "p") != (want == "p") or (have == "i" and want == "l"):
                            print(f"{os.path.relpath(g, ROOT)}:{t.count(chr(10), 0, m.start()) + 1}: "
                                  f"{name}(... {arg} ...) with no prototype in sight: the function "
                                  f"takes a {dict(p='pointer', l='long', i='int', s='struct')[want]} there")
                            found += 1
        # 1. a result that is used and not always returned
        if re.search(r"\bvoid\b", kind) and "*" not in kind:
            continue
        text = s[body:end]
        values = len(re.findall(r"\breturn\b\s*[^;\s]", text))
        bare = len(re.findall(r"\breturn\s*;", text))
        falls = not re.search(r"\breturn\b[^;{}]*;\s*$", text.rstrip())
        if values and not bare and not falls:
            continue
        uses = []
        for g, t in texts.items():
            for m in re.finditer(r"\b" + re.escape(name) + r"\s*\(", t):
                if g == f and at <= m.start() <= body:
                    continue
                if used(t, m.start()):
                    uses.append(f"{os.path.basename(g)}:{t.count(chr(10), 0, m.start()) + 1}")
        if uses:
            how = "has no \"return\" with a value" if not values else \
                "says \"return;\"" if bare else "can run off its end"
            print(f"{where}: {name} {how}, and its result is used at " + " ".join(uses[:6])
                  + (" ..." if len(uses) > 6 else ""))
            found += 1
    print(f"check_game_source: {len(defs)} functions, {found} to look at: " + ("FAIL" if found else "PASS"))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
