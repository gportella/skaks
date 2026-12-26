#!/bin/sh
# Exploratory continuation of the root screen with identical binaries.
set -eu
export SKAKS_UCI_LOG=/dev/null
unset SKAKS_ROOT_LMR SKAKS_QUIET_SCOUT
cd build/selectivity
shasum -a 256 -c root-match/inputs.sha256
grep -q '"rounds": 64,' root-match/match.json
mkdir root-long
cp root-match/games.pgn root-match/inputs.sha256 root-long/
sed 's/"rounds": 64,/"rounds": 256,/' root-match/match.json >root-long/start.json
cd root-long
fastchess -config file=start.json stats=true outname=match.json >match.log 2>&1
tail -10 match.log
