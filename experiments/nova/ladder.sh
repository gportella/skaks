#!/bin/sh
# Run from the Nova lab directory with the local frozen binaries.
set -eu
lab="$PWD/source/experiments/nova"
out=$(realpath "$1")
name=$2
engines="$HOME/Library/Application Support/org.encroissant.ponder/engines"
nova="${NOVA_BINARY:-$PWD/skaks-nova-optimized}"
book="$out/book.pgn"
export SKAKS_UCI_LOG=/dev/null
set --
case "$name" in
 Nova2) ref="$PWD/m2/extend"; set -- "args=--uci --no-polyglot" "option.Fast Root Search=true";;
 PreNova) ref="$PWD/../rank/checksnear"; set -- "args=--uci --no-polyglot" "option.Fast Root Search=true";;
 PreNEON) ref="$PWD/../nnue-sprt/pre-neon"; set -- "args=--uci --no-polyglot";;
 Obsidian) ref="$engines/obsidian/obsidian-arm";;
 Reckless) ref="$PWD/../reckless-comparison/reckless";;
 Onyx) ref="$engines/onyx/onyx"; set -- option.OwnBook=false;;
 Sable) ref="$engines/sable/sable-engine"; set -- "option.Move Overhead=10";;
 SF3190) ref=$(command -v stockfish); set -- option.UCI_LimitStrength=true option.UCI_Elo=3190;;
 *) exit 2;;
esac
mkdir "$out/$name"
cd "$out/$name"
shasum -a 256 "$ref" "$nova" "$book" >inputs.sha256
if [ "$name" = Onyx ]; then
 shasum -a 256 "$engines/onyx/onyx-arm" "$engines/onyx/onyx.nnue" >> inputs.sha256
fi
fastchess -engine name=Nova cmd="$nova" "args=--uci --no-polyglot" "option.Fast Root Search=true" \
  -engine name="$name" cmd="$ref" "$@" \
  -each tc=5+0.05 option.Threads=1 option.Hash=128 timemargin=100 \
  -srand 273119 -openings file="$book" format=pgn order=sequential plies=16 \
  -repeat -rounds "${ROUNDS:-606}" -concurrency 1 -maxmoves 200 -pgnout file=games.pgn nodes=true seldepth=true \
  -config outname=match.config -sprt elo0=-15 elo1=15 alpha=0.05 beta=0.05 model=logistic >match.log 2>&1
shasum -a 256 -c inputs.sha256
"${PYTHON:-python3}" "$lab/verify_match.py" . "$book" "$name" >verified.txt
"${PYTHON:-python3}" "$lab/audit_match.py" games.pgn >>verified.txt
cat verified.txt
