#!/bin/sh
set -eu
cd build/cuts
export SKAKS_UCI_LOG=/dev/null
trial=$1
base=$2
case "$3" in
 screen) book=drive/game-book.pgn; seed=731915; pairs=60; set --; phase=screen ;;
 confirm) book=budget/confirm.pgn; seed=732015; pairs=300; set -- -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic; phase=confirm ;;
 *) exit 2 ;;
esac
dir=$trial-$base-$phase
mkdir "$dir"
cd "$dir"
fastchess -engine name=Skaks cmd="$PWD/../$trial" 'args=--uci --no-polyglot' \
 -engine name=Base cmd="$PWD/../$base" 'args=--uci --no-polyglot' \
 -each nodes=12000 tc=300+5 option.Threads=1 option.Hash=32 timemargin=100 \
 -srand "$seed" -openings "file=$PWD/../../$book" format=pgn order=random plies=16 \
 "$@" -repeat -rounds "$pairs" -concurrency 6 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
