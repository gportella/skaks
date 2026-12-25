#pragma once
#include "chess/moves.hpp"
#include <algorithm>
#include <array>

namespace chess::trial {
// Single-thread screen. Begin a fresh table with each root search.
using Captures = std::array<std::array<std::array<int, 7>, 64>, 13>;
inline thread_local Captures captures;
inline int& entry(const Move& m) {
  const auto victim = (static_cast<unsigned>(m.captured_pc) - 1) % 6 + 1;
  return captures[static_cast<unsigned>(m.moving_pc)][m.to][victim];
}
inline void record(const Move& m, int depth, bool cutoff) {
  int& value = entry(m);
  const int magnitude = std::min(depth * depth * 32, 1024);
  const int bonus = cutoff ? magnitude : -magnitude / 2;
  value += bonus - value * std::abs(bonus) / 4096;
}
} // namespace chess::trial
