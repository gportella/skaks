#!/bin/sh
set -eu
cd build/cuts
export SKAKS_UCI_LOG=/dev/null
case "${1:-clock}" in
 clock) dir=clock; set -- tc=1+0.01 ;;
 12000|60000) dir="replay-$1"; set -- "nodes=$1" tc=300+5 ;;
 *) exit 2 ;;
esac
mkdir "$dir"
cd "$dir"
fastchess -engine name=Skaks cmd="$PWD/../quiet" 'args=--uci --no-polyglot' \
 -engine name=Base cmd="$PWD/../control" 'args=--uci --no-polyglot' \
 -each "$@" option.Threads=1 option.Hash=32 timemargin=100 \
 -srand 158447 -openings "file=$PWD/../clock.pgn" format=pgn order=random plies=16 \
 -repeat -rounds 100 -concurrency 6 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
