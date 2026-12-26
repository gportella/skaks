#!/bin/sh
# Run paired external comparisons on the same book for control and candidate.
set -eu
export SKAKS_UCI_LOG=/dev/null
unset SKAKS_ROOT_LMR SKAKS_QUIET_SCOUT SKAKS_SEARCH_STATS SKAKS_SEARCH_STATS_PRINT
home="$HOME/Library/Application Support/org.encroissant.ponder/engines"
book="$PWD/build/drive/game-book.pgn"
dir="$PWD/build/replies/$1-$2"
case "$2" in
 base) exe="$PWD/build/release/src/skaks";;
 light) exe="$PWD/build/ordercost/light";;
 *) exe="$PWD/build/replies/$2";;
esac
case "$1" in
 sable) rival="$home/sable/sable-engine"; set -- name=Sable "cmd=$rival" 'option.Move Overhead=100';;
 onyx) rival="$home/onyx/onyx"; set -- name=Onyx "cmd=$rival" option.OwnBook=false;;
 *) exit 2;;
esac
mkdir "$dir"
cd "$dir"
shasum -a 256 "$exe" "$rival" "$book" >inputs.sha256
fastchess -engine name=Skaks "cmd=$exe" 'args=--uci --no-polyglot' 'option.Fast Root Search=true' \
 -engine "$@" -each tc=1+0.02 option.Threads=1 option.Hash=128 timemargin=100 \
 -srand 942115 -openings "file=$book" format=pgn order=random plies=16 \
 -repeat -rounds 32 -concurrency 4 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
