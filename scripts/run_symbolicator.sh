#!/usr/bin/env bash
# Symbolicate every minidump in out/ with real symbolicator (symbolicli, offline),
# once with the PDB/EXE available and once without any debug files.
# Usage: scripts/run_symbolicator.sh <path-to-symbolicator-target/release>
set -euo pipefail
SYM=${1:?path to symbolicator target/release}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
RAW=$ROOT/results/raw
mkdir -p "$RAW" "$ROOT/symbols" "$ROOT/empty"
WORK=$(mktemp -d)   # run outside the repo so no .symboliclirc is picked up

for b in noinline inline; do
  rm -rf "$ROOT/symbols/$b"
  "$SYM/symsorter" -q -o "$ROOT/symbols/$b" "$ROOT/out/$b/crash.exe" "$ROOT/out/$b/crash.pdb"
  for c in struct lambda; do
    for mode in with-pdb no-pdb; do
      if [ $mode = with-pdb ]; then s="$ROOT/symbols/$b"; else s="$ROOT/empty"; fi
      (cd "$WORK" && "$SYM/symbolicli" --offline --format json --log-level error \
          --symbols "$s" "$ROOT/out/$b/crash-$c.dmp") > "$RAW/symbolicator-$b-$c-$mode.json"
    done
  done
done

# Short table: the first frames of the crashing thread
for f in "$RAW"/symbolicator-*.json; do
  echo "== $(basename "$f" .json)"
  jq -r '.stacktraces[] | select(.is_requesting) | .frames[:4][]
         | "  \(.status)\t\(.function // "-")\tline \(.lineno // "-")"' "$f"
done
