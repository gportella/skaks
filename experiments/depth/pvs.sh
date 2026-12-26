#!/bin/sh
set -eu
export SKAKS_UCI_LOG=/dev/null
unset SKAKS_QUIET_SCOUT SKAKS_ROOT_LMR
trial="$PWD/build/depth/pvs"
base="$PWD/build/release/src/skaks"
book="$PWD/build/budget/confirm.pgn"
mkdir build/depth/pvs-match
cd build/depth/pvs-match
shasum -a 256 "$trial" "$base" "$book" >inputs.sha256
fastchess -engine name=Skaks cmd="$trial" 'args=--uci --no-polyglot' \
 -engine name=Base cmd="$base" 'args=--uci --no-polyglot' \
 -each tc=0.5+0.005 option.Threads=1 option.Hash=128 'option.Fast Root Search=true' timemargin=100 \
 -srand 528321 -openings "file=$book" format=pgn order=random plies=16 \
 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic -repeat -rounds 128 -concurrency 4 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
