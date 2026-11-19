#!/bin/bash
# make_volume.sh IMAGE VOLNAME DATADIR [PROGRAM [EXTRADIR...]]
#
# Build the game's ProDOS volume: /VOLNAME/DATA/ with every NAME#TTAAAA file
# of DATADIR (staged by tools/u6/game_files.py; a subfolder there becomes a
# subfolder of DATA), the files of each EXTRADIR (converted assets) in DATA
# as well, and PROGRAM, when given, as /VOLNAME/Ultima6 (type $B3, S16).
#
# VOLSIZE (environment, default 8192KB) sets the volume size.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
CADIUS="$here/cadius_strict.sh"

image="$1"; vol="$2"; data="$3"; prog="${4:-}"
shift 3; [ $# -gt 0 ] && shift
stage="$(mktemp -d)"
trap 'rm -rf "$stage"' EXIT

add_dir() {                             # add_dir HOSTDIR /VOL/PATH
    local f
    for f in "$1"/*; do
        if [ -d "$f" ]; then
            "$CADIUS" CREATEFOLDER "$image" "$2/$(basename "$f")" --quiet >/dev/null
            add_dir "$f" "$2/$(basename "$f")"
        elif [[ "$f" == *"#"* ]]; then
            "$CADIUS" ADDFILE "$image" "$2/" "$f" --quiet >/dev/null
        fi
    done
}

rm -f "$image"
"$CADIUS" CREATEVOLUME "$image" "$vol" "${VOLSIZE:-8192KB}" --quiet >/dev/null
"$CADIUS" CREATEFOLDER "$image" "/$vol/DATA" --quiet >/dev/null
add_dir "$data" "/$vol/DATA"
for extra in "$@"; do
    add_dir "$extra" "/$vol/DATA"
done
if [ -n "$prog" ]; then
    cp "$prog" "$stage/Ultima6#B30000"
    "$CADIUS" ADDFILE "$image" "/$vol/" "$stage/Ultima6#B30000" --quiet >/dev/null
fi
"$CADIUS" CATALOG "$image" | grep -E "Free :|Ultima6" || true
