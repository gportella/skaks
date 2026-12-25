#!/bin/sh
set -eu
export SKAKS_UCI_LOG=/dev/null
base="$PWD/build/ponder/releases/0.23.0"
book="$PWD/build/profile/fresh.pgn"
sable="$PWD/build/sable-comparison/stable/target/release/sable-engine"
mkdir "$base/sable-single"
cd "$base/sable-single"
shasum -a 256 "$base/skaks" "$sable" "$book" >inputs.sha256
fastchess -engine name=Skaks cmd="$base/skaks" 'args=--uci --no-polyglot' \
    -engine name=Base cmd="$sable" 'option.Move Overhead=5' \
    -each tc=1+0.01 option.Threads=1 option.Hash=32 timemargin=100 \
    -srand 823180 -openings "file=$book" format=pgn order=random plies=16 \
    -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic \
    -repeat -rounds 64 -concurrency 4 -maxmoves 200 \
    -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
