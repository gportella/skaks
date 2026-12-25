#!/bin/sh
set -eu
export SKAKS_UCI_LOG=/dev/null
candidate=learning/root
control=learning/split
clock=0.5+0.005
case "${1:-root-match}" in
root-match) dir=root-match; seed=823175; book=drive/game-book.pgn; rounds=60 ;;
root-confirm) dir=root-confirm; seed=823176; book=budget/confirm.pgn; rounds=120 ;;
integrated) dir=integrated; seed=823177; book=profile/fresh.pgn; rounds=16
    clock=1+0.01; candidate=release/src/skaks; control=profile/split-reference ;;
*) exit 2 ;;
esac
mkdir "build/profile/$dir"
cd "build/profile/$dir"
fastchess -engine name=Skaks cmd="$PWD/../../$candidate" 'args=--uci --no-polyglot' \
 -engine name=Base cmd="$PWD/../../$control" 'args=--uci --no-polyglot' \
 -each "tc=$clock" option.Threads=8 option.Hash=128 timemargin=100 \
 -srand "$seed" -openings "file=$PWD/../../$book" format=pgn order=random plies=16 \
 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic -repeat -rounds "$rounds" -concurrency 1 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
