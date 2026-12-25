#!/bin/sh
# Use one game at a time to give the side to move the full CPU.
set -eu
export SKAKS_UCI_LOG=/dev/null
base="$PWD/build/ponder/releases/0.23.0"
book="$PWD/build/profile/fresh.pgn"
old="$PWD/build/ponder/skaks-before-0.21.0"
recent="$base/skaks-0.22.0-backup"
sable="$PWD/build/sable-comparison/stable/target/release/sable-engine"
for path in "$base/skaks" "$old" "$recent" "$sable"; do test -x "$path"; done
test -s "$book"
for opponent in old recent sable; do
    case "$opponent" in
        old) binary="$old"; option='args=--uci --no-polyglot' ;;
        recent) binary="$recent"; option='args=--uci --no-polyglot' ;;
        sable) binary="$sable"; option='option.Move Overhead=5' ;;
    esac
    mkdir "$base/$opponent"
    (
        cd "$base/$opponent"
        shasum -a 256 "$base/skaks" "$binary" "$book" >inputs.sha256
        fastchess -engine name=Skaks cmd="$base/skaks" 'args=--uci --no-polyglot' \
          -engine name=Base cmd="$binary" "$option" \
          -each tc=0.5+0.005 option.Threads=8 option.Hash=128 timemargin=100 \
          -srand 823180 -openings "file=$book" format=pgn order=random plies=16 \
          -sprt elo0=0 elo1=20 alpha=0.05 beta=0.05 model=logistic \
          -repeat -rounds 64 -concurrency 1 -maxmoves 200 \
          -pgnout file=games.pgn nodes=true seldepth=true -config outname=match.json >match.log 2>&1
        tail -10 match.log
    )
done
