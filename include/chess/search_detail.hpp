#pragma once

#include "chess/types.hpp"

namespace chess::search_detail {

// Experimental slopes, in engine score units per additional ply.
// Preserve the tuned shallow rules and cap the deep SEE allowance.
inline constexpr int reverse_margin(int base, int depth, bool scale) {
  return base + (scale && depth > 3 ? 40 * (depth - 3) : 0);
}

inline constexpr int capture_floor(int depth, bool scale) {
  return scale && depth > 4 ? -25 * (depth >= 8 ? 4 : depth - 4) : 0;
}

bool should_retry_pvs(SideToMove stm, int child_score, int narrow_alpha,
                      int narrow_beta);

inline int singular_threshold(SideToMove stm, int tt_score, int depth,
                              int margin_per_depth) {
  const int margin = depth * margin_per_depth;
  return stm == SideToMove::White ? tt_score - margin : tt_score + margin;
}

} // namespace chess::search_detail
