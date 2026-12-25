#!/bin/sh
set -eu
cd build/decisions
export SKAKS_UCI_LOG=/dev/null
mkdir first-clock
cd first-clock
fastchess -engine name=Skaks cmd="$PWD/../../budget/first" 'args=--uci --no-polyglot' \
 -engine name=Base cmd="$PWD/../control" 'args=--uci --no-polyglot' \
 -each tc=1+0.01 option.Threads=1 option.Hash=32 timemargin=100 \
 -srand 158447 -openings "file=$PWD/../clock.pgn" format=pgn order=random plies=16 \
 -repeat -rounds 50 -concurrency 4 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
