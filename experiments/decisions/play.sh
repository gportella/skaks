#!/bin/sh
set -eu
cd build/decisions
export SKAKS_UCI_LOG=/dev/null SKAKS_ADAPTIVE=0 SKAKS_CARRY=0
case "$1" in
carry) export SKAKS_CARRY=1 ;;
adaptive) export SKAKS_ADAPTIVE=1 ;;
both) export SKAKS_ADAPTIVE=1 SKAKS_CARRY=1 ;;
*) exit 2 ;;
esac
name=$1-$2
mkdir "$name"
cd "$name"
if [ "$2" = sable ]; then
  set -- -engine name=Sable cmd="$PWD/../../sable-comparison/stable/target/release/sable-engine" 'option.Move Overhead=5' -srand 871254 -openings "file=$PWD/../../ttstudy/fresh.pgn" format=pgn order=random plies=16 -each nodes=60000
else
  set -- -engine name=Base cmd="$PWD/../../decisions/control" 'args=--uci --no-polyglot' -srand 974213 -openings "file=$PWD/../../drive/game-book.pgn" format=pgn order=random plies=16 -each nodes="$2"
fi
fastchess -engine name=Skaks cmd="$PWD/../trial" 'args=--uci --no-polyglot' "$@" tc=300+5 option.Threads=1 option.Hash=32 timemargin=100 -repeat -rounds 50 -concurrency 4 -maxmoves 200 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -9 match.log
