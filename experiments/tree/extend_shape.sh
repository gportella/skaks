#!/bin/sh
set -eu
unset TREE_BETA TREE_KEEP TREE_NO_CHECK TREE_REDUCE TREE_COMBINED TREE_WINDOW TREE_HORIZON TREE_SHALLOW
unset SKAKS_ROOT_LMR SKAKS_QUIET_SCOUT SKAKS_SEARCH_STATS SKAKS_SEARCH_STATS_PRINT
export SKAKS_UCI_LOG=/dev/null
cd build/tree
case "$1" in REDUCE|HORIZON) ;; *) exit 2;; esac
src=shape-$1
dest=extended-$1
shasum -a 256 -c "$src/inputs.sha256"
grep -q '"rounds": 64,' "$src/match.json"
mkdir "$dest"
cp "$src/games.pgn" "$src/inputs.sha256" "$dest/"
sed 's/"rounds": 64,/"rounds": 256,/' "$src/match.json" >"$dest/start.json"
cd "$dest"
fastchess -config file=start.json stats=true outname=match.json >match.log 2>&1
tail -10 match.log
