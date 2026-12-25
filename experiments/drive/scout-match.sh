#!/bin/sh
# One-thread, paired root scout comparison against tuned Skaks.
set -eu
binary=scout
case "${1:-}" in
  1|2|3|4|5) mode=$1 ;;
  history64) mode=$1; binary=history ;;
  quiet[12489]|quiet15) mode=$1; binary=quiet ;;
  *) exit 2 ;;
esac
export SKAKS_UCI_LOG=/dev/null
unset SKAKS_DRIVE_FILE
cd build/drive
mkdir "scout-$mode-match"
cd "scout-$mode-match"
for variant in 0 "$mode"; do
  scout=$variant
  quiet=0
  if [ "$binary" = quiet ]; then
    scout=0
    quiet=${variant#quiet}
  fi
  divisor=8000
  if [ "$variant" = history64 ]; then
    scout=0
    divisor=64
  fi
  cat >"engine-$variant" <<RUN
#!/bin/sh
export SKAKS_DRIVE='71 28 71 3 136 $scout 1'
export SKAKS_LMR_DIVISOR=$divisor
export SKAKS_QUIET_MODE=$quiet
exec "$PWD/../../chase/$binary" --uci --no-polyglot --threads 1
RUN
  chmod +x "engine-$variant"
done
fastchess -engine name=Skaks cmd="$PWD/engine-$mode" -engine name=Tuned cmd="$PWD/engine-0" \
  -each nodes=12000 tc=300+5 option.Threads=1 option.Hash=32 \
  -openings "file=$PWD/../holdout.pgn" format=pgn order=random plies=16 \
  -repeat -srand 321822 -rounds 50 -concurrency 4 -maxmoves 200 \
  -pgnout file=games.pgn nodes=true -config outname=match.json >match.log 2>&1
tail -10 match.log
