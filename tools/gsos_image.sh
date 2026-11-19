#!/bin/bash
# gsos_image.sh SYSTEM6 PROGRAM IMAGE
#
# A copy of a System 6 volume (SYSTEM6, untouched) as IMAGE, with PROGRAM
# (an OMF load file, tools/fcc/fcc_omf.py) as its startup program
# /VOL/SYSTEM/Start (type $B3 S16), so GS/OS boots straight into it, no
# Finder (docs/GSOS_PLAN.md). When the volume is short of space, files in
# GSOS_TRIM (paths under the volume; by default a launcher and the two
# largest shareware games on the System 6 volume this was written for)
# are deleted from the copy, in order, until it fits.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
CADIUS="$here/cadius_strict.sh"

sys6="$1"; prog="$2"; image="$3"
stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT

cp "$sys6" "$image"
vol="$("$CADIUS" CATALOG "$image" | awk '/^\/[^ ]+\/$/ && !v {v = $0} END {print v}' | tr -d /)"
[ -n "$vol" ] || { echo "gsos_image: no volume name in $sys6" >&2; exit 1; }
free() { "$CADIUS" CATALOG "$image" | awk '/Free :/ {print $6}'; }
need=$(( ($(wc -c < "$prog") + 511) / 512 + 32 ))
"$CADIUS" DELETEFILE "$image" "/$vol/SYSTEM/Start" --quiet >/dev/null
for f in ${GSOS_TRIM:-SYSTEM/Instant.Access SHAREWARE.GAMES/TURKEY.SHOOT/Turkey.Shoot \
          SHAREWARE.GAMES/KEN.FRANKLIN/PLUNDER/Plunder}; do
    [ "$(free)" -ge "$need" ] && break
    "$CADIUS" DELETEFILE "$image" "/$vol/$f" --quiet >/dev/null || true
done
[ "$(free)" -ge "$need" ] || { echo "gsos_image: no room for $prog on $sys6" >&2; exit 1; }
cp "$prog" "$stage/Start#B30000"
"$CADIUS" ADDFILE "$image" "/$vol/SYSTEM/" "$stage/Start#B30000" --quiet >/dev/null
"$CADIUS" CATALOG "$image" | grep -E "^    Start |Free :"
