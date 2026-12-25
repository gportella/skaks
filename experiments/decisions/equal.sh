#!/bin/sh
set -eu
cd build/decisions
export SKAKS_UCI_LOG=/dev/null
mkdir equal-12000
cd equal-12000
fastchess -engine name=Skaks cmd="$PWD/../../decisions/control" 'args=--uci --no-polyglot' option.see_capture_threshold=0 \
 -engine name=Base cmd="$PWD/../../decisions/control" 'args=--uci --no-polyglot' \
 -each nodes=12000 tc=300+5 option.Threads=1 option.Hash=32 timemargin=100 \
 -srand 974213 -openings "file=$PWD/../../drive/game-book.pgn" format=pgn order=random plies=16 \
 -repeat -rounds 50 -concurrency 4 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -9 match.log
