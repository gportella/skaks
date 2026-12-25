#!/bin/sh
set -eu
cd build/learning
export SKAKS_UCI_LOG=/dev/null
case "$1" in
keys) option=SKAKS_PIECE_KEYS ;;
alpha) option=SKAKS_ALPHA_REWARDS ;;
keep) option=SKAKS_KEEP_ORDERING ;;
signed) option=SKAKS_CUTOFF_HISTORY ;;
*) exit 2 ;;
esac
case "${2:-screen}" in
screen) dir=$1; book=drive/game-book.pgn; pairs=60; seed=823173 ;;
confirm) dir=$1-confirm; book=budget/confirm.pgn; pairs=200; seed=823174 ;;
*) exit 2 ;;
esac
mkdir "$dir"
cd "$dir"
printf '#!/bin/sh\nexport %s=1\nexec "%s/../trial" "$@"\n' "$option" "$PWD" >candidate
chmod +x candidate
fastchess -engine name=Skaks cmd="$PWD/candidate" 'args=--uci --no-polyglot' \
 -engine name=Base cmd="$PWD/../trial" 'args=--uci --no-polyglot' \
 -each tc=0.5+0.005 option.Threads=1 option.Hash=32 timemargin=100 \
 -srand "$seed" -openings "file=$PWD/../../$book" format=pgn order=random plies=16 \
 -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic -repeat -rounds "$pairs" -concurrency 6 -maxmoves 200 \
 -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
tail -10 match.log
