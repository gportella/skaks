#!/bin/sh
# Compare with the first-move safeguard active on BOTH sides.
set -eu
cd build/decisions
export SKAKS_UCI_LOG=/dev/null
name=$1
opponent=$2
mkdir "$name-$opponent"
cd "$name-$opponent"
base="$PWD/../../decisions/previous"
case "$name" in
  even) set -- -engine name=Skaks cmd="$base" 'args=--uci --no-polyglot' option.see_capture_threshold=0 ;;
  *) set -- -engine name=Skaks cmd="$PWD/../$name" 'args=--uci --no-polyglot' ;;
esac
case "$opponent" in
  sable) set -- "$@" -engine name=Sable cmd="$PWD/../../sable-comparison/stable/target/release/sable-engine" 'option.Move Overhead=5' -srand 871254 -openings "file=$PWD/../../ttstudy/fresh.pgn" format=pgn order=random plies=16 -each nodes=60000 tc=300+5 ;;
  *) set -- "$@" -engine name=Base cmd="$base" 'args=--uci --no-polyglot' -srand 974213 -openings "file=$PWD/../../drive/game-book.pgn" format=pgn order=random plies=16 -each nodes="$opponent" tc=300+5 ;;
esac
fastchess "$@" option.Threads=1 option.Hash=32 timemargin=100 -repeat -rounds 50 -concurrency 4 -maxmoves 200 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -9 match.log
