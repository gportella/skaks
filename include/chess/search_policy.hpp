#pragma once

// Nova's fixed search decisions. Depth is in plies, scores and margins in
// centipawns. Runtime settings for aspiration and quiescence live in SearchParams.
#include <algorithm>
#include <array>
#include <cmath>

namespace chess::search_policy {

inline constexpr int max_height = 128;
inline constexpr int forced_reply_depth = 4;
inline constexpr bool skip_helper_depth(int helper, int depth, int target) {
  return helper && depth >= 2 && depth < target &&
         (depth + helper) % (2 + helper % 4) == 0;
}

inline constexpr bool allow_singular(int height, int depth, int extra) {
  return depth >= 7 && extra < 1 && height < 2 * depth;
}
inline constexpr int null_min_depth = 4;
inline constexpr int null_clock_limit = 99;
inline constexpr int singular_tt_slack = 3;
inline constexpr int singular_margin_per_ply = 3;

inline constexpr int internal_reduction_depth(bool pv) { return pv ? 5 : 4; }

inline constexpr bool reverse_futility(int depth, int estimate, int beta,
                                       bool improving) {
  return depth <= 7 && estimate - 85 * depth + (improving ? 50 : 0) >= beta;
}

// A static cutoff only needs to clear beta. Discount its unsearched
// surplus so an ancestor does not treat the whole estimate as verified.
inline constexpr int reverse_futility_score(int estimate, int beta) {
  return beta + (estimate - beta) / 3;
}

inline constexpr int null_search_depth(int depth, int surplus) {
  return depth - 3 - depth / 3 - std::min(2, surplus / 180);
}

inline constexpr bool razor(int depth, int estimate, int alpha) {
  return depth <= 2 && estimate + 240 * depth < alpha;
}

namespace probcut {
inline constexpr int min_depth = 5;
inline constexpr int clock_limit = 90;
inline constexpr int mate_buffer = 200;
inline constexpr int tt_slack = 3;
inline constexpr int scan_limit = 4;
inline constexpr int max_probes = 2;
inline constexpr int reduction = 4;
inline constexpr int margin(bool improving) { return improving ? 125 : 165; }
} // namespace probcut

inline constexpr bool late_move(int depth, int number) {
  return depth >= 2 && number >= 3;
}

// Reduction of a late quiet, also used to estimate its depth before pruning.
inline int reduction(int depth, int number, int history, bool pv, bool improving) {
  static const auto logs = [] {
    std::array<double, 65> t{};
    for (std::size_t i = 1; i < t.size(); ++i)
      t[i] = std::log(static_cast<double>(i));
    return t;
  }();
  const auto log_value = [](int n) {
    return logs[static_cast<std::size_t>(std::min(n, 64))];
  };
  const double factor = log_value(depth) * log_value(number);
  const double amount = 0.8 + factor / 1.8 - (pv ? 0.8 : 0.0) -
                        (improving ? 0.35 : 0.0) - history / 8192.0;
  return std::clamp(static_cast<int>(std::round(amount)), 0, depth - 1);
}

// Cutoff reward and penalty for quiet moves. History tables saturate at 16384.
inline constexpr int history_bonus(int depth) {
  return std::min(1600, 150 * depth);
}

// A quiet move with more history than this is never pruned.
inline constexpr int quiet_history_exemption(int depth) {
  return 100 * depth * depth;
}

inline constexpr int move_pruning_depth = 6;
inline constexpr int quiet_limit(int depth, bool improving) {
  return (improving ? 5 : 3) + depth * depth / (improving ? 1 : 2);
}

inline bool quiet_futility(int depth, int tried, int history, bool improving,
                           int eval, int alpha) {
  const int effective = late_move(depth - 1, tried + 1) && history <= 0
      ? depth - reduction(depth - 1, tried + 1, history, false, improving)
      : depth;
  return effective <= 4 && eval + 105 * effective + 60 <= alpha;
}

inline constexpr int capture_pruning_depth = 4;
inline constexpr int capture_floor(int depth) { return -65 * depth; }

inline constexpr bool allow_check_extension(int height, int depth, int extra) {
  return extra < 2 && height < 2 * depth + 8;
}

} // namespace chess::search_policy
