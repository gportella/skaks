#pragma once

#include "chess/types.hpp"

namespace chess::search_detail {

bool should_retry_pvs(SideToMove stm, int child_score, int narrow_alpha,
                      int narrow_beta);

inline int singular_threshold(SideToMove stm, int tt_score, int depth,
                              int margin_per_depth) {
  const int margin = depth * margin_per_depth;
  return stm == SideToMove::White ? tt_score - margin : tt_score + margin;
}

} // namespace chess::search_detail
