#!/bin/sh
set -eu
unset LAB_KEYS LAB_GRAVITY LAB_PROBCUT LAB_SHARED LAB_THRESHOLD SKAKS_ROOT_LMR SKAKS_QUIET_SCOUT SKAKS_SEARCH_STATS SKAKS_SEARCH_STATS_PRINT
export SKAKS_UCI_LOG=/dev/null
cd build/nnue_lab
case "$1" in
  keys) option=LAB_KEYS=1;;
  gravity) option=LAB_GRAVITY=1;;
  probcut) option=LAB_PROBCUT=1;;
  verify) option=SKAKS_UCI_LOG=/dev/null;;
  tiny) option=LAB_THRESHOLD=-1;;
  early) option=LAB_THRESHOLD=450;;
  tt) option=LAB_SHARED=1;;
  *) exit 2;;
esac
jobs=6
case "$1" in tiny|verify) jobs=4;; esac
book="$PWD/../stride/screen.pgn"
exe="$PWD/lab"
case "$1" in keys|gravity|probcut) exe="$PWD/search/lab";; esac
base=$exe
if [ "$1" = verify ]; then
    exe="$PWD/verify"
    base="$PWD/../release/src/skaks"
fi
mkdir "screen-$1-base"
cd "screen-$1-base"
shasum -a 256 "$exe" "$base" "$book" >inputs.sha256
fastchess -engine name=Skaks cmd=/usr/bin/env "args=$option $exe --uci --no-polyglot" \
 -engine name=Base cmd="$base" 'args=--uci --no-polyglot' \
 -each tc=0.5+0.005 option.Threads=1 option.Hash=128 'option.Fast Root Search=true' timemargin=100 \
 -srand 3745 -openings "file=$book" format=pgn order=random plies=16 \
 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic -repeat -rounds 64 -concurrency "$jobs" -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
