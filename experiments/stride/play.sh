#!/bin/sh
set -eu
unset SKAKS_ROOT_LMR SKAKS_QUIET_SCOUT SKAKS_SEARCH_STATS SKAKS_SEARCH_STATS_PRINT
export SKAKS_UCI_LOG=/dev/null
cd build/stride
case "$1" in
 eight) jobs=1; tc=0.6+0.006; threads=8; pairs=96;;
 screen) jobs=4; tc=0.5+0.005; threads=1; pairs=64;;
 confirm) jobs=5; tc=0.75+0.01; threads=1; pairs=192;;
 *) exit 2;;
esac
book="$PWD/$1.pgn"
exe="$PWD/$2"
base="$PWD/$3"
dir="$1-$2-$3"
test -x "$exe" && test -x "$base" || exit 1
mkdir "$dir"
cd "$dir"
shasum -a 256 "$exe" "$base" "$book" >inputs.sha256
fastchess -engine name=Skaks cmd="$exe" 'args=--uci --no-polyglot' \
 -engine name=Base cmd="$base" 'args=--uci --no-polyglot' \
 -each tc="$tc" option.Threads="$threads" option.Hash=128 'option.Fast Root Search=true' timemargin=100 \
 -srand 3745 -openings "file=$book" format=pgn order=random plies=16 \
 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic -repeat -rounds "$pairs" -concurrency "$jobs" -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
