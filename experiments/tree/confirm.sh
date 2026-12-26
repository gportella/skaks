#!/bin/sh
set -eu
unset MACOSX_DEPLOYMENT_TARGET SDKROOT CFLAGS CXXFLAGS LDFLAGS CPPFLAGS
unset SKAKS_ROOT_LMR SKAKS_QUIET_SCOUT SKAKS_SEARCH_STATS SKAKS_SEARCH_STATS_PRINT
export SKAKS_UCI_LOG=/dev/null
"${PYTHON:-python3}" -B -m experiments.tree.confirm
cd build/tree
for n in reference reduced; do
  "./$n-tests" >"$n-tests.log" 2>&1
done
mkdir confirmation
cd confirmation
shasum -a 256 ../reference ../reduced ../fresh.pgn >inputs.sha256
fastchess -engine name=Skaks cmd="$PWD/../reduced" 'args=--uci --no-polyglot' \
 -engine name=Base cmd="$PWD/../reference" 'args=--uci --no-polyglot' \
 -each tc=0.75+0.01 option.Threads=1 option.Hash=128 'option.Fast Root Search=true' timemargin=100 \
 -srand 847351 -openings "file=$PWD/../fresh.pgn" format=pgn order=random plies=16 \
 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic -repeat -rounds 256 -concurrency 6 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
