#!/usr/bin/env python3
"""Write the case-index enum for a probe's cases header.

    case_ids.py tests/res/res_cases.h -o build/gen/res_ids.h

Gives `enum { ID_<name>, ..., ID_COUNT };` in CASE order, the order
the checker reads results in. Generated rather than built with
`#define CASE(name, expect) ID_##name,` because fcc has no ##.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cases import read_cases  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cases")
    ap.add_argument("-o", "--output", required=True)
    args = ap.parse_args()
    names = [n for n, _ in read_cases(args.cases)]
    os.makedirs(os.path.dirname(os.path.abspath(args.output)), exist_ok=True)
    with open(args.output, "w") as f:
        f.write(f"/* Generated from {args.cases} by tests/common/case_ids.py. */\n")
        f.write("enum {\n" + "".join(f"    ID_{n},\n" for n in names) + "    ID_COUNT\n};\n")


if __name__ == "__main__":
    main()
