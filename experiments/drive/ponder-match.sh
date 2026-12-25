#!/bin/sh
set -eu
cd build/drive
mkdir ponder-match
cd ponder-match
export SKAKS_UCI_LOG=/dev/null
fastchess -engine name=Skaks cmd="$PWD/../../ponder/skaks-release/src/skaks" 'args=--uci --no-polyglot' \
 -engine name=Original cmd="$PWD/../../ponder/skaks-before-seldepth-20261225" 'args=--uci --no-polyglot' \
 -each tc=1+0.01 timemargin=100 option.Threads=1 option.Hash=32 \
 -openings "file=$PWD/../game-book.pgn" format=pgn order=random plies=16 start=151 \
 -repeat -srand 389313 -rounds 50 -concurrency 4 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true -config outname=match.json >match.log 2>&1
tail -10 match.log
