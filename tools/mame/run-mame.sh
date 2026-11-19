#!/usr/bin/env bash
# Run the game in Ample's MAME (apple2gs, ROM 03) with the claudebridge Lua
# bridge, for playing and for interactive debugging with tools/mame/mame-lua.
# Adapted from the Monkey Island port's.
#
#   tools/mame/run-mame.sh [extra mame args]
#
# Two disks on a CFFA 2.0 card (System 6 does not start on MAME's Apple II
# SCSI Card): drive 1 a System 6 volume, drive 2 the game's volume
# (/ULTIMA6: the program Ultima6 and its DATA folder). Both are copies under
# build/play, so playing never touches a build output; a copy is replaced
# when its source has been rebuilt since. BUILD names the build tree the
# sources come from (default build; make GR=c run passes build/gr-c).
#
#   default        drive 1 is BUILD/sys.po: GS/OS boots straight into the
#                  game (no Finder).
#   FINDER=1       drive 1 is the System 6 volume itself (GSOS_DISK, default
#                  ../ddiigs/assets/system6.hdv), copied once so the Finder's
#                  state persists. In the Finder: open ULTIMA6, then Ultima6.
#
# The bridge uses fixed /tmp paths, so run one bridged MAME at a time.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../.." && pwd)"
PLAYDIR="$REPO/build/play"
BUILD="${BUILD:-build}"
case "$BUILD" in /*) ;; *) BUILD="$REPO/$BUILD" ;; esac

refresh() {                             # refresh BUILT PLAY: copy when rebuilt
    local built="$1" play="$2" made
    [ -f "$built" ] || { echo "run-mame: no $built (run make)" >&2; exit 1; }
    made="$built $(stat -f %m "$built" 2>/dev/null || stat -c %Y "$built")"
    if [ ! -f "$play" ] || [ "$(cat "$play.src" 2>/dev/null)" != "$made" ]; then
        mkdir -p "$(dirname "$play")"
        cp "$built" "$play"
        echo "$made" > "$play.src"
        echo "run-mame: $play refreshed from $built"
    fi
}

refresh "$BUILD/ultima6.po" "$PLAYDIR/ultima6.po"
if [ "${FINDER:-0}" = 1 ]; then
    SYS="$PLAYDIR/system6.po"
    if [ ! -f "$SYS" ]; then
        mkdir -p "$PLAYDIR"
        cp "${GSOS_DISK:-$REPO/../ddiigs/assets/system6.hdv}" "$SYS"
    fi
else
    SYS="$PLAYDIR/sys.po"
    refresh "$BUILD/sys.po" "$SYS"
fi

if [ "$(cat /tmp/mame_bridge_done 2>/dev/null)" = "ready" ]; then
    echo "run-mame: /tmp/mame_bridge_done says another bridged MAME is running" >&2
fi
# Ample's app bundle: $AMPLE_APP, else the usual install locations.
MAME=""
for app in "${AMPLE_APP:-}" /Applications/Ample.app "/Applications/Apple IIGS/Ample.app" \
           "$HOME/Applications/Ample.app"; do
    if [ -n "$app" ] && [ -x "$app/Contents/MacOS/mame64" ]; then
        MAME="$app/Contents/MacOS/mame64"
        break
    fi
done
if [ -z "$MAME" ]; then
    echo "run-mame: Ample.app not found; set AMPLE_APP to its path" >&2
    exit 1
fi
if [ ! -f "$HOME/Library/Application Support/Ample/plugins/claudebridge/init.lua" ]; then
    echo "run-mame: claudebridge plugin missing; run tools/mame/install-plugin.sh" >&2
fi
cd "$HOME/Library/Application Support/Ample"
exec "$MAME" apple2gs \
    -skip_gameinfo -nosamples -window -nounevenstretch -video bgfx \
    -ramsize 8M \
    -sl7 cffa2 -hard1 "$SYS" -hard2 "$PLAYDIR/ultima6.po" \
    -plugin claudebridge \
    "$@"
