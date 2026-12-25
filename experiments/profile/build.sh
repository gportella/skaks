#!/bin/sh
set -eu
unset CFLAGS CXXFLAGS LDFLAGS CPPFLAGS MACOSX_DEPLOYMENT_TARGET SDKROOT
export CC=/usr/bin/clang CXX=/usr/bin/clang++
work="$PWD/build/profile"
mkdir -p "$work"
configure() {
  cmake --fresh -S . -B "$work/$1" -G Ninja -DCMAKE_POLICY_VERSION_MINIMUM=3.5 -DCMAKE_BUILD_TYPE=Release \
    -DCHESS_ENABLE_IPO=ON -DCHESS_ENABLE_NNUE_NEON=ON -DCHESS_BUILD_PYTHON=OFF \
    -DCHESS_BUILD_TESTS=ON -DSKAKS_ENABLE_HCE=OFF \
    -DFETCHCONTENT_SOURCE_DIR_YAML-CPP="$PWD/build/release/_deps/yaml-cpp-src" \
    -DFETCHCONTENT_SOURCE_DIR_GOOGLETEST="$PWD/build/release/_deps/googletest-src" \
    -DCMAKE_CXX_FLAGS="$2"
  cmake --build "$work/$1" --target skaks -j 8
}
configure train -fprofile-generate
export SKAKS_UCI_LOG=/dev/null
LLVM_PROFILE_FILE="$work/search.profraw" "${PYTHON:-python3}" -B -m experiments.profile.run train
xcrun llvm-profdata merge -o "$work/search.profdata" "$work/search.profraw"
# Ninja tracks flag changes, but not changes to the profile file itself.
# A unique name keeps all ThinLTO objects on the same profile summary.
digest=$(shasum -a 256 "$work/search.profdata" | cut -d' ' -f1)
profile="$work/search-$digest.profdata"
cp "$work/search.profdata" "$profile"
configure use "-fprofile-use=$profile"
