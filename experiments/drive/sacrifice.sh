#!/bin/sh
# Run after saving the identical release immediately before the SEE change.
set -eu
cd build/drive
mkdir sacrifice-match
cd sacrifice-match
export SKAKS_UCI_LOG=/dev/null
fastchess -engine name=Skaks cmd="$PWD/../../release/src/skaks" 'args=--uci --no-polyglot' \
 -engine name=Before cmd="$PWD/../before-sacrifice" 'args=--uci --no-polyglot' \
 -each nodes=12000 tc=300+5 option.Threads=1 option.Hash=32 \
 -openings "file=$PWD/../holdout.pgn" format=pgn order=random plies=16 \
 -repeat -srand 621377 -rounds 50 -concurrency 2 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true -config outname=match.json >match.log 2>&1
tail -10 match.log
