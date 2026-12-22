# Stockfish 18 evaluator

This directory contains sources from the [Stockfish 18 release](https://github.com/official-stockfish/Stockfish/tree/sf_18), licensed under GPL-3.0. Skaks uses the upstream evaluation, position updates and incremental accumulators through `skaks_adapter.cpp`.

The vendored sources allow null moves without a Stockfish transposition table and embed the network paths supplied by CMake. CMake verifies the official networks' SHA-256 checksums. Place existing networks in `sf_nnue` or set the `nnue_dir` CMake option to use a different local directory. CMake downloads missing networks into the build directory.
