#!/usr/bin/env bash
# Symbolicate events whose frames only carry the mangled MSVC name (no PDB available).
# This is the path where symbolicator falls back to demangling the name it was given.
set -euo pipefail
SYM=${1:?path to symbolicator target/release}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
WORK=$(mktemp -d)
mkdir -p "$ROOT/empty" "$ROOT/results/raw"
for f in "$ROOT"/events/*.json; do
  n=$(basename "$f" .json)
  (cd "$WORK" && "$SYM/symbolicli" --offline --format json --log-level error \
      --symbols "$ROOT/empty" "$f") > "$ROOT/results/raw/symbolicator-$n.json"
  echo "== $n"
  echo "  sent:     $(jq -r '.exception.values[0].stacktrace.frames[0].function' "$f")"
  jq -r '.stacktraces[0].frames[0] | "  status:   \(.status)\n  function: \(.function)\n  symbol:   \(.symbol)"' \
     "$ROOT/results/raw/symbolicator-$n.json"
done
