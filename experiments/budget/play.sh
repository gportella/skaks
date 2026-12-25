#!/bin/sh
set -eu
cd build/budget
export SKAKS_UCI_LOG=/dev/null
test -n "$1"
candidate=$1
opponent=$2
budget=$3
name="$candidate-$opponent-$budget"
mkdir "$name"
cd "$name"
if [ "$opponent" = sable ]; then
  set -- -engine name=Sable cmd="$PWD/../../sable-comparison/stable/target/release/sable-engine" 'option.Move Overhead=5' -srand 871254 -openings "file=$PWD/../../ttstudy/fresh.pgn" format=pgn order=random plies=16
else
  set -- -engine name=Base cmd="$PWD/../base" 'args=--uci --no-polyglot' -srand 974213 -openings "file=$PWD/../../drive/game-book.pgn" format=pgn order=random plies=16
fi
if [ "$budget" = clock ]; then
  set -- "$@" -each tc=1+0.01
else
  set -- "$@" -each nodes="$budget" tc=300+5
fi
fastchess -engine name=Skaks cmd="$PWD/../$candidate" 'args=--uci --no-polyglot' "$@" option.Threads=1 option.Hash=32 timemargin=100 -repeat -rounds 50 -concurrency 4 -maxmoves 200 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -9 match.log
