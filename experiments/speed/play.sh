#!/bin/sh
set -eu
cd build/speed
export SKAKS_UCI_LOG=/dev/null SKAKS_QUICK=0 SKAKS_NARROW=0
case "$1" in
 quick) export SKAKS_QUICK=1 ;;
 both) export SKAKS_QUICK=1 SKAKS_NARROW=1 ;;
 narrow) export SKAKS_NARROW=1 ;;
 *) exit 2 ;;
esac
mkdir "$1-$2"
cd "$1-$2"
fastchess -engine name=Skaks cmd="$PWD/../early" 'args=--uci --no-polyglot' \
 -engine name=Base cmd="$PWD/../base" 'args=--uci --no-polyglot' \
 -each nodes="$2" tc=300+5 option.Threads=1 option.Hash=32 timemargin=100 \
 -srand 974213 -openings "file=$PWD/../../drive/game-book.pgn" format=pgn order=random plies=16 \
 -repeat -rounds 50 -concurrency 4 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -9 match.log
