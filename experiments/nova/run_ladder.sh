#!/bin/sh
# Usage from build/nova: PYTHON=/path/to/python3 caffeinate -is sh source/experiments/nova/run_ladder.sh new-directory
set -eu
out=$1
lab=source/experiments/nova
export PYTHON="${PYTHON:-python3}"
mkdir "$out"
"$PYTHON" -B "$lab/ladder_book.py" .. "$out/book.pgn"
lane() {
  for name in "$@"; do
    sh "$lab/ladder.sh" "$out" "$name" >"$out/$name.out" 2>&1 || echo "$name failed" >>"$out/issues"
  done
}
lane Nova2 PreNEON &
p1=$!
lane Sable PreNova &
p2=$!
lane SF3190 Onyx &
p3=$!
"$PYTHON" "$lab/standings.py" "$out" --watch >"$out/standings.log" 2>&1 &
watcher=$!
wait "$p1" "$p2" "$p3"
wait "$watcher"
test ! -s "$out/issues"
