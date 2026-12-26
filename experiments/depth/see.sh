#!/bin/sh
set -eu
export SKAKS_UCI_LOG=/dev/null
unset SKAKS_QUIET_SCOUT SKAKS_ROOT_LMR SKAKS_SCALE_SEE
exe="$PWD/build/ponder/releases/fast-root/skaks"
book="$PWD/build/budget/confirm.pgn"
mkdir build/depth/see
cd build/depth/see
printf '#!/bin/sh\nexport SKAKS_SCALE_SEE=1\nexec "%s" "$@"\n' "$exe" >candidate
chmod +x candidate
fastchess -engine name=Skaks cmd="$PWD/candidate" 'args=--uci --no-polyglot' \
 -engine name=Base cmd="$exe" 'args=--uci --no-polyglot' \
 -each tc=0.5+0.005 option.Threads=1 option.Hash=128 'option.Fast Root Search=true' timemargin=100 \
 -srand 528321 -openings "file=$book" format=pgn order=random plies=16 \
 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic -repeat -rounds 64 -concurrency 4 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
