#pragma once

#include "chess/types.hpp"

#include <atomic>
#include <chrono>
#include <cstdint>

namespace chess {

struct SearchLimits;

class TimeManager {
public:
  TimeManager();

  void configure(SideToMove stm, const SearchLimits& limits);
  void start(const std::atomic<std::chrono::steady_clock::rep>* ponder_start = nullptr);
  void set_complexity_hint(double hint);

  // Called only between completed iterations. Scores use the root side's POV.
  [[nodiscard]] bool should_start_next(std::uint64_t elapsed,
                                       std::uint64_t iteration_ms,
                                       int stable_depths, int score_change,
                                       double best_move_share) const;

  [[nodiscard]] bool enabled() const {
    return enabled_;
  }

  [[nodiscard]] std::uint64_t soft_limit_ms() const {
    return soft_limit_ms_;
  }

  [[nodiscard]] std::uint64_t hard_limit_ms() const {
    return hard_limit_ms_;
  }

  [[nodiscard]] std::uint64_t elapsed_ms() const;

  [[nodiscard]] bool soft_limit_reached() const;

  [[nodiscard]] bool hard_limit_reached() const;

private:
  std::chrono::steady_clock::time_point start_point_{};
  const std::atomic<std::chrono::steady_clock::rep>* ponder_start_ = nullptr;
  bool running_ = false;
  bool enabled_ = false;
  std::uint64_t soft_limit_ms_ = 0;
  std::uint64_t hard_limit_ms_ = 0;
  bool fixed_time_ = false;
  bool complexity_scale_applied_ = false;
};

} // namespace chess
