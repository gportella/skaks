#!/bin/sh
set -eu
cd build/iir-review
export SKAKS_UCI_LOG=/dev/null
case "$1" in
  pv|pvcut|internal)
    trial=$1
    book=drive/game-book.pgn
    seed=974213
    rounds=50
    directory=$1-100
    set --
    ;;
  confirm)
    trial=pvcut
    book=budget/confirm.pgn
    seed=761894
    rounds=300
    directory=pvcut-confirm
    set -- -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic
    ;;
  *) exit 2 ;;
esac
mkdir "$directory"
cd "$directory"
fastchess -engine name=Skaks cmd="$PWD/../$trial" 'args=--uci --no-polyglot' \
 -engine name=Base cmd="$PWD/../../release/src/skaks" 'args=--uci --no-polyglot' \
 -each nodes=12000 tc=300+5 option.Threads=1 option.Hash=32 timemargin=100 \
 -srand "$seed" -openings "file=$PWD/../../$book" format=pgn order=random plies=16 \
 "$@" -repeat -rounds "$rounds" -concurrency 4 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -11 match.log
