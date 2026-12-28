#!/bin/sh
# Arguments: reference, challenger, 16-ply opening book, fresh output directory.
set -eu
ref=$(realpath "$1")
nova=$(realpath "$2")
book=$(realpath "$3")
mkdir "$4"
cd "$4"
shasum -a 256 "$ref" "$nova" "$book" >inputs.sha256
export SKAKS_UCI_LOG=/dev/null
fastchess -engine name=Nova cmd="$nova" "args=--uci --no-polyglot" \
    -engine name=Release cmd="$ref" "args=--uci --no-polyglot" \
    -each "tc=${TC:-1+0.01}" option.Threads=1 option.Hash=128 "option.Fast Root Search=true" timemargin=100 \
    -srand 439871 -openings file="$book" format=pgn order=sequential plies=16 \
    -repeat -rounds "${ROUNDS:-96}" -concurrency 6 -maxmoves 200 -pgnout file=games.pgn nodes=true seldepth=true \
    -config outname=match.config -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic >match.log 2>&1
shasum -a 256 -c inputs.sha256
