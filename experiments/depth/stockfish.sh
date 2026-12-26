#!/bin/sh
set -eu
export SKAKS_UCI_LOG=/dev/null
unset SKAKS_QUIET_SCOUT SKAKS_ROOT_LMR
exe="$PWD/build/ponder/releases/fast-root/skaks"
sf=$(command -v stockfish)
book="$PWD/build/drive/game-book.pgn"
mkdir -p build/depth
for elo in 3000 2900; do
 dir="build/depth/sf$elo"
 mkdir "$dir"
 (
 cd "$dir"
 fastchess -engine name=Skaks cmd="$exe" 'args=--uci --no-polyglot' 'option.Fast Root Search=true' \
 -engine name=SF$elo cmd="$sf" option.UCI_LimitStrength=true option.UCI_Elo=$elo \
 -each tc=1+0.01 option.Threads=1 option.Hash=128 timemargin=100 \
 -srand 612931 -openings "file=$book" format=pgn order=random plies=16 \
 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic -repeat -rounds 64 -concurrency 4 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
 tail -10 match.log
 )
done
