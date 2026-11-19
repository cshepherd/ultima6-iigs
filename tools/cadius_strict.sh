#!/bin/bash
# Cadius wrapper that surfaces silent failures (notably "No enough
# space in the image") as real non-zero exit codes. Plain `cadius`
# happily prints "Error : ..." and exits 0, so `make` continues
# building a broken disk image. Without this, an over-full disk
# silently drops file(s) and downstream "Free : N" looks like a
# normal build with extra space.
#
# Usage: drop-in replacement for `cadius`:
#   cadius_strict.sh CATALOG image.po
#   cadius_strict.sh ADDFILE image.po /vol/dir/ src#TT0000 --quiet
#   ...etc.
#
# It also refuses to add a file that starts with a block of zeros. Cadius
# leaves all-zero blocks out of a file (a "sparse" file), the first one
# too, which ProDOS itself never does; and GS/OS then reads every left-out
# block of that file as the volume's block 0 (found with a picture that
# was black at the top: it came out as noise). Give such a file a header.
set -o pipefail
if [ "$1" = "ADDFILE" ] && [ -f "$4" ] && [ "$(wc -c < "$4")" -ge 512 ] \
   && [ "$(head -c 512 "$4" | LC_ALL=C tr -d '\0' | wc -c)" -eq 0 ]; then
  printf 'cadius_strict: %s starts with 512 zero bytes: GS/OS would misread its empty blocks\n' "$4" >&2
  exit 1
fi
output=$(cadius "$@" 2>&1)
rc=$?
printf '%s\n' "$output"
if printf '%s\n' "$output" | grep -qE '^[[:space:]]*Error[[:space:]]*:'; then
  printf 'cadius_strict: cadius reported an error for: cadius %s\n' "$*" >&2
  exit 1
fi
exit "$rc"
