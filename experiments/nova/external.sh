#!/bin/sh
# Usage: external.sh optimized-binary engine-folder 32-line-book new-directory
set -eu
nova=$(realpath "$1")
engines=$(realpath "$2")
book=$(realpath "$3")
mkdir "$4"
cd "$4"
export SKAKS_UCI_LOG=/dev/null
for name in Onyx Sable; do
  mkdir "$name"
  (
    cd "$name"
    if [ "$name" = Onyx ]; then
      ref="$engines/onyx/onyx"
      set -- option.OwnBook=false
      shasum -a 256 "$engines/onyx/onyx-arm" "$engines/onyx/onyx.nnue" > inputs.sha256
    else
      ref="$engines/sable/sable-engine"
      set --
      : > inputs.sha256
    fi
    shasum -a 256 "$ref" "$nova" "$book" >> inputs.sha256
    fastchess -engine name=Nova cmd="$nova" "args=--uci --no-polyglot" "option.Fast Root Search=true" \
      -engine name="$name" cmd="$ref" "$@" \
      -each tc=5+0.05 option.Threads=1 option.Hash=128 timemargin=100 \
      -srand 439871 -openings file="$book" format=pgn order=sequential plies=16 \
      -repeat -rounds 32 -concurrency 6 -maxmoves 200 -pgnout file=games.pgn nodes=true seldepth=true \
      -config outname=match.config -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic >match.log 2>&1
    shasum -a 256 -c inputs.sha256
    tail -8 match.log
  )
done
