#!/bin/sh
# Fixed-node paired SPRT. The wide fallback clock keeps host load out of adjudication.
set -eu
cd build/drive
mkdir combined-games
cd combined-games
export SKAKS_UCI_LOG=/dev/null
fastchess -engine name=Skaks cmd="$PWD/../../chase/combined" 'args=--uci --no-polyglot' \
 -engine name=Installed cmd="$PWD/../installed-base" 'args=--uci --no-polyglot' \
 -each nodes=12000 tc=300+5 option.Threads=1 option.Hash=32 \
 -openings "file=$PWD/../game-book.pgn" format=pgn order=random plies=16 \
 -repeat -srand 889345 -rounds 320 -concurrency 4 -maxmoves 200 \
 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic \
 -pgnout file=games.pgn nodes=true -config outname=match.json >match.log 2>&1
tail -10 match.log
