#pragma once

#include "chess/score.hpp"
#include "chess/search_params.hpp"

#include <algorithm>

namespace chess::search_detail {

// One window per root line. Scores here are White-relative. A retry normally
// widens just the failed side, preserving the bound already established.
class AspirationWindow {
public:
  AspirationWindow(const SearchParams& params, int width, int previous,
                   bool has_previous, bool stable_retry)
      : initial_(params.aspiration_window_initial), maximum_(params.aspiration_window_max),
        width_(width), stable_(stable_retry) {
    if (!has_previous) return;
    if (is_mate_score(previous)) {
      width_ = initial_;
      return;
    }
    const int low = previous - width_;
    const int high = previous + width_;
    if (low >= high) return;
    alpha_ = std::clamp(low, -MATE_BOUND, MATE_BOUND);
    beta_ = std::clamp(high, -MATE_BOUND, MATE_BOUND);
    if (alpha_ >= beta_) {
      alpha_ = low;
      beta_ = high;
    }
  }

  int alpha() const { return alpha_; }
  int beta() const { return beta_; }
  bool retrying() const { return attempts_ > 0; }

  bool retry(int score) {
    const bool low = score <= alpha_;
    if (!low && score < beta_) return false;
    ++attempts_;
    if (full_) return false;
    if (attempts_ >= max_attempts || is_mate_score(score)) {
      alpha_ = -INF;
      beta_ = INF;
      width_ = initial_;
      full_ = true;
      return true;
    }
    // A non-mate failure already at the bound ends this line.
    if (low ? alpha_ <= -MATE_BOUND : beta_ >= MATE_BOUND) return false;
    width_ = wider();
    if (low || !stable_) alpha_ = std::max(score - width_, -MATE_BOUND);
    if (!low || !stable_) beta_ = std::min(score + width_, MATE_BOUND);
    return true;
  }

  int next_width(int depth) const {
    if (retrying()) return wider();
    return depth > 2 && width_ > initial_ ? std::max(initial_, width_ / 2) : width_;
  }

  static int limit_width(int width, int stable_depths) {
    return std::min(width, stable_depths >= 2 ? 18 : 40);
  }

private:
  static constexpr int max_attempts = 24;
  int wider() const { return std::min(width_ * 2, maximum_); }

  const int initial_;
  const int maximum_;
  int width_;
  bool stable_;
  int alpha_ = -INF;
  int beta_ = INF;
  int attempts_ = 0;
  bool full_ = false;
};

} // namespace chess::search_detail
