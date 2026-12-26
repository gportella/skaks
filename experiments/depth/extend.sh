#!/bin/sh
# Resume the exact same tournament with a higher pair cap in a separate directory.
set -eu
export SKAKS_UCI_LOG=/dev/null
unset SKAKS_ROOT_LMR SKAKS_QUIET_SCOUT
cd build/depth
src="sf$1"
dest="$src-long"
mkdir "$dest"
cp "$src/games.pgn" "$dest/"
sed 's/"rounds": 64,/"rounds": 192,/' "$src/match.json" >"$dest/start.json"
cd "$dest"
fastchess -config file=start.json stats=true outname=match.json >match.log 2>&1
tail -10 match.log
