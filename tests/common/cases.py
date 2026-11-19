"""Shared by the probe checkers: a probe's CASE(name, expect) header, and
the symbol map tools/fcc/fcc_omf.py writes ("0xBBOOOO name" lines)."""
import re


def read_cases(path):
    """[(name, expected value or None for INFO)] in run order."""
    cases = []
    pat = re.compile(r"^CASE\((\w+),\s*(.+?)\)\s*(?:/\*.*)?$")
    with open(path) as f:
        for line in f:
            m = pat.match(line.strip())
            if m:
                name, expr = m.groups()
                cases.append((name, None if expr == "INFO" else eval(expr, {})))
    return cases


def read_map(path):
    syms = {}
    with open(path) as f:
        for line in f:
            m = re.match(r"^0x([0-9a-fA-F]+)\s+(\S+)$", line.strip())
            if m:
                syms[m.group(2)] = int(m.group(1), 16)
    return syms
