#!/bin/sh
set -eu
cd build/decisions
export SKAKS_UCI_LOG=/dev/null
mkdir cutquiet-confirm
cd cutquiet-confirm
fastchess -engine name=Skaks cmd="$PWD/../cutquiet" 'args=--uci --no-polyglot' \
 -engine name=Base cmd="$PWD/../../decisions/previous" 'args=--uci --no-polyglot' \
 -each nodes=12000 tc=300+5 option.Threads=1 option.Hash=32 timemargin=100 \
 -srand 761894 -openings "file=$PWD/../../budget/confirm.pgn" format=pgn order=random plies=16 \
 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic \
 -repeat -rounds 300 -concurrency 4 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -11 match.log
