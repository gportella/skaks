#!/bin/sh
# Apple Clang. Use a new directory so prior profiles cannot contaminate the run.
set -eu
src=$(cd "$(dirname "$0")/../.." && pwd)
mkdir "$1"
out=$(cd "$1" && pwd)
fens=$(realpath "$2")
shift 2
lab="$src/experiments/nova"
jobs=${CMAKE_BUILD_PARALLEL_LEVEL:-6}
# Opt in for a local build only. Both passes must target the same CPU.
cpu_flags=
if [ "${SKAKS_NATIVE:-0}" = 1 ]; then
  case "$(uname -m)" in
    arm64|aarch64) cpu_flags=-mcpu=native ;;
    *) cpu_flags=-march=native ;;
  esac
fi
build() {
  name=$1
  flags=$2
  shift 2
  cmake -G Ninja -S "$src" -B "$out/$name" -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_BUILD_TYPE=Release \
    -DCHESS_BUILD_PYTHON=OFF -DCHESS_ENABLE_IPO=ON -DCHESS_ENABLE_NNUE_NEON=ON \
    "-DCMAKE_CXX_FLAGS=$cpu_flags $flags" "$@"
  cmake --build "$out/$name" --target skaks -j "$jobs"
}
build train -fprofile-instr-generate -DCHESS_BUILD_TESTS=OFF "$@"
LLVM_PROFILE_FILE="$out/train-%p.profraw" "${PYTHON:-python3}" "$lab/screen.py" \
  "$fens" "$out/training.json" "$out/train/src/skaks"
xcrun llvm-profdata merge -output="$out/search.profdata" "$out"/train-*.profraw
build optimized "-Wno-error=profile-instr-unprofiled -fprofile-instr-use=$out/search.profdata" -DCHESS_BUILD_TESTS=ON "$@"
cmake --build "$out/optimized" --target chess_engine_tests -j "$jobs"
