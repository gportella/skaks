#!/bin/sh
# Run from the repository root, one tournament at a time.
set -eu
cd build/drive
export SKAKS_UCI_LOG=/dev/null
unset SKAKS_DRIVE_FILE
label=$1
candidate="$PWD/../chase/drive"
if [ "$label" = combined ]; then
  candidate="$PWD/../chase/combined"
  set -- control "$2"
elif [ "$label" = current ]; then
  candidate="$PWD/../release/src/skaks"
  set -- control "$2"
elif [ "$label" = release ]; then
  candidate="$PWD/../skaks"
  set -- control "$2"
fi
export SKAKS_DRIVE=$(python3 -c 'import json,sys; print(*json.load(open("plans.json"))[sys.argv[1]])' "$1")
test -n "$SKAKS_DRIVE"
mkdir "$label-$2"
cd "$label-$2"
book="$PWD/../../ttstudy/fresh.pgn"
if [ "$2" = confirm ]; then
  book="$PWD/../holdout.pgn"
  set -- -engine name=coordinator cmd="$PWD/../../release/src/skaks" 'args=--uci --no-polyglot' -srand 684352 -rounds 320 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic -each tc=0.5+0.005
elif [ "$2" = nodes ]; then
  set -- -engine name=Sable cmd="$PWD/../../sable-comparison/stable/target/release/sable-engine" 'option.Move Overhead=5' -srand 871254 -rounds 50 -each nodes=12000 tc=300+5
elif [ "$2" = sable ]; then
  set -- -engine name=Sable cmd="$PWD/../../sable-comparison/stable/target/release/sable-engine" 'option.Move Overhead=5' -srand 871254 -rounds 50 -each tc=1+0.01
else
  set -- -engine name=release cmd="$PWD/../../skaks" 'args=--uci --no-polyglot' -srand 310874 -rounds 80 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic -each tc=0.5+0.005
fi
fastchess -engine name=Skaks cmd="$candidate" 'args=--uci --no-polyglot' \
 "$@" option.Threads=1 option.Hash=32 timemargin=100 \
 -openings "file=$book" format=pgn order=random plies=16 \
 -repeat -concurrency 4 -maxmoves 200 -pgnout file=games.pgn nodes=true \
 -config outname=match.json >match.log 2>&1
tail -11 match.log
