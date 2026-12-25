#!/bin/sh
set -eu
cd build/decisions
export SKAKS_UCI_LOG=/dev/null
case "$1" in
  previous|cutquiet) name="$1" ;;
  *) exit 2 ;;
esac
mkdir "$name-fresh"
cd "$name-fresh"
fastchess -engine name=Skaks cmd="$PWD/../$name" 'args=--uci --no-polyglot' \
 -engine name=Sable cmd="$PWD/../../sable-comparison/stable/target/release/sable-engine" 'option.Move Overhead=5' \
 -each nodes=60000 tc=300+5 option.Threads=1 option.Hash=32 timemargin=100 \
 -openings "file=$PWD/../fresh.pgn" format=pgn order=sequential plies=16 \
 -repeat -rounds 50 -concurrency 3 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
