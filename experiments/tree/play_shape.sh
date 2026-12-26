#!/bin/sh
set -eu
unset TREE_BETA TREE_KEEP TREE_NO_CHECK TREE_REDUCE TREE_COMBINED TREE_WINDOW
unset SKAKS_ROOT_LMR SKAKS_QUIET_SCOUT SKAKS_SEARCH_STATS SKAKS_SEARCH_STATS_PRINT
export SKAKS_UCI_LOG=/dev/null
unset TREE_HORIZON TREE_SHALLOW
case "$1" in
 NO_CHECK|REDUCE|COMBINED|WINDOW) exe="$PWD/build/tree/audit";;
 HORIZON|SHALLOW) exe="$PWD/build/tree/floor";;
 *) exit 2;;
esac
book="$PWD/build/drive/game-book.pgn"
dir="build/tree/shape-$1"
mkdir "$dir"
cd "$dir"
shasum -a 256 "$exe" "$book" >inputs.sha256
printf '#!/bin/sh\nexport TREE_%s=1\nexec "%s" "$@"\n' "$1" "$exe" >candidate
chmod +x candidate
fastchess -engine name=Skaks cmd="$PWD/candidate" 'args=--uci --no-polyglot' \
 -engine name=Base cmd="$exe" 'args=--uci --no-polyglot' \
 -each tc=0.5+0.005 option.Threads=1 option.Hash=128 'option.Fast Root Search=true' timemargin=100 \
 -srand 729354 -openings "file=$book" format=pgn order=random plies=16 \
 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic -repeat -rounds 64 -concurrency 4 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
