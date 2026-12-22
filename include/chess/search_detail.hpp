#pragma once

namespace chess::search_detail {

// Experimental slopes, in engine score units per additional ply.
// Preserve the tuned shallow rules and cap the deep SEE allowance.
inline constexpr int reverse_margin(int base, int depth, bool scale) {
  return base + (scale && depth > 3 ? 40 * (depth - 3) : 0);
}

inline constexpr int capture_floor(int depth, bool scale) {
  return scale && depth > 4 ? -25 * (depth >= 8 ? 4 : depth - 4) : 0;
}

inline constexpr bool should_retry_pvs(int score, int scout_beta) {
  return score >= scout_beta;
}

inline constexpr int singular_threshold(int tt_score, int depth,
                                        int margin_per_depth) {
  return tt_score - depth * margin_per_depth;
}

} // namespace chess::search_detail
