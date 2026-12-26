#!/bin/sh
# Run from repo root. Each test owns a fresh directory.
set -eu
export SKAKS_UCI_LOG=/dev/null
unset SKAKS_QUIET_SCOUT SKAKS_ROOT_LMR
home="$HOME/Library/Application Support/org.encroissant.ponder/engines"
exe="$PWD/build/ponder/skaks-release/src/skaks"
book="$PWD/build/drive/game-book.pgn"
dir="$PWD/build/campaign/$1"
tc=5+0.1
pairs=32
jobs=2
case "$1" in
 sable) rival="$home/sable/sable-engine"; set -- name=Sable "cmd=$rival" 'option.Move Overhead=100';;
 onyx) rival="$home/onyx/onyx"; set -- name=Onyx "cmd=$rival" option.OwnBook=false;;
 root|quietsee|adaptive)
  tc=0.5+0.005
  jobs=3
  pairs=64
  dir="$PWD/build/selectivity/$1-match"
  exe="$PWD/build/selectivity/$1"
  rival="$PWD/build/selectivity/control"
  set -- name=Base "cmd=$rival" 'args=--uci --no-polyglot' 'option.Fast Root Search=true';;
 fast|quiet)
  tc=0.5+0.005
  jobs=4
  if [ "$1" = fast ]; then
   rival="$exe"; pairs=256; fast=false
  else
   exe="$PWD/build/campaign/protect"; rival="$PWD/build/campaign/control"; pairs=128; fast=true
  fi
  set -- name=Base "cmd=$rival" 'args=--uci --no-polyglot' "option.Fast Root Search=$fast";;
 *) exit 2;;
esac
mkdir -p build/campaign
mkdir "$dir"
cd "$dir"
shasum -a 256 "$exe" "$rival" "$book" >inputs.sha256
fastchess -engine name=Skaks "cmd=$exe" 'args=--uci --no-polyglot' 'option.Fast Root Search=true' \
 -engine "$@" -each tc="$tc" option.Threads=1 option.Hash=128 timemargin=100 \
 -srand 942115 -openings "file=$book" format=pgn order=random plies=16 \
 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic -repeat -rounds "$pairs" -concurrency "$jobs" -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
