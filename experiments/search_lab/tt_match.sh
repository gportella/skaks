#!/bin/sh
# Run from the repository root with a distinct book of openings.
set -eu
book=$(realpath "$1")
cd build/ttstudy/match
export SKAKS_UCI_LOG=/dev/null
fastchess \
 -engine name=tactical cmd="$PWD/skaks" \
 -engine name=release cmd="$PWD/../../skaks" \
 -each 'args=--uci --no-polyglot' option.Threads=1 option.Hash=32 tc=0.5+0.005 timemargin=100 \
 -openings "file=$book" format=pgn order=random plies=16 \
 -srand 394705 -rounds 128 -repeat -concurrency 4 -maxmoves 200 \
 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic \
 -pgnout file=games.pgn nodes=true -config outname=match.json >match.log 2>&1
tail -12 match.log
