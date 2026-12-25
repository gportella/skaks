#!/bin/sh
# Usage: bash experiments/sable/match.sh 871254 50 threat retry both
set -eu
seed=$1
pairs=$2
shift 2
cd build/chase
export SKAKS_UCI_LOG=/dev/null
for variant in "$@"; do
  engine="$PWD/$variant"
  if [ "$variant" = release ]; then engine="$PWD/../skaks"; fi
  output="$variant-$seed"
  mkdir "$output"
  (
    cd "$output"
    fastchess \
      -engine name=Skaks cmd="$engine" 'args=--uci --no-polyglot' \
      -engine name=Sable cmd="$PWD/../../sable-comparison/stable/target/release/sable-engine" 'option.Move Overhead=5' \
      -each option.Threads=1 option.Hash=32 tc=1+0.01 timemargin=100 \
      -openings "file=$PWD/../../ttstudy/fresh.pgn" format=pgn order=random plies=16 \
      -srand "$seed" -rounds "$pairs" -repeat -concurrency 4 -maxmoves 200 \
      -pgnout file=games.pgn nodes=true -config outname=match.json >match.log 2>&1
    echo "$variant"
    tail -10 match.log
  )
done
