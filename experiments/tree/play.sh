#!/bin/sh
set -eu
unset TREE_BETA TREE_KEEP SKAKS_ROOT_LMR SKAKS_QUIET_SCOUT SKAKS_SEARCH_STATS SKAKS_SEARCH_STATS_PRINT
export SKAKS_UCI_LOG=/dev/null
exe="$PWD/build/tree/audit"
book="$PWD/build/drive/game-book.pgn"
mkdir build/tree/retry
cd build/tree/retry
shasum -a 256 "$exe" "$book" >inputs.sha256
printf '#!/bin/sh\nexport TREE_BETA=1\nexec "%s" "$@"\n' "$exe" >candidate
chmod +x candidate
fastchess -engine name=Skaks cmd="$PWD/candidate" 'args=--uci --no-polyglot' \
 -engine name=Base cmd="$exe" 'args=--uci --no-polyglot' \
 -each tc=0.5+0.005 option.Threads=1 option.Hash=128 'option.Fast Root Search=true' timemargin=100 \
 -srand 839621 -openings "file=$book" format=pgn order=random plies=16 \
 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic -repeat -rounds 128 -concurrency 5 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
