#!/bin/sh
set -eu
export SKAKS_UCI_LOG=/dev/null
unset SKAKS_QUIET_SCOUT SKAKS_ROOT_LMR
exe="$PWD/build/ponder/releases/0.23.0/skaks"
mkdir build/depth/both
cd build/depth/both
printf '#!/bin/sh\nexport SKAKS_QUIET_SCOUT=1 SKAKS_ROOT_LMR=1\nexec "%s" "$@"\n' "$exe" >candidate
chmod +x candidate
fastchess -engine name=Skaks cmd="$PWD/candidate" 'args=--uci --no-polyglot' \
 -engine name=Base cmd="$exe" 'args=--uci --no-polyglot' \
 -each tc=0.5+0.005 option.Threads=8 option.Hash=128 timemargin=100 \
 -srand 823321 -openings "file=$PWD/../../drive/game-book.pgn" format=pgn order=random plies=16 \
 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic -repeat -rounds 64 -concurrency 1 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
