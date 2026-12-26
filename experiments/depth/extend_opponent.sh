#!/bin/sh
# Continue the original 32 pairs in a new directory, preserving old results.
set -eu
export SKAKS_UCI_LOG=/dev/null
unset SKAKS_ROOT_LMR SKAKS_QUIET_SCOUT
case "$1" in sable|onyx) ;; *) exit 2;; esac
cd build/campaign
src="$1"
dest="$src-long"
shasum -a 256 -c "$src/inputs.sha256"
grep -q '"rounds": 32,' "$src/match.json"
mkdir "$dest"
cp "$src/games.pgn" "$src/inputs.sha256" "$dest/"
sed -e 's/"rounds": 32,/"rounds": 64,/' -e 's/"concurrency": 2,/"concurrency": 4,/' "$src/match.json" >"$dest/start.json"
cd "$dest"
fastchess -config file=start.json stats=true outname=match.json >match.log 2>&1
tail -10 match.log
