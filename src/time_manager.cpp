#include "chess/time_manager.hpp"

#include "chess/search.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <limits>
#include <sstream>

namespace chess {
namespace {
constexpr std::uint64_t kMinTimeMs = 1;
constexpr std::uint64_t kSafetyMarginMs = 5;
constexpr std::uint64_t kStopOverheadMs = 50;
constexpr std::uint64_t kReserveBufferMs = 40;
constexpr std::uint32_t kIncrementProjectionMoves = 20;

struct TimeRegimeProfile {
  std::uint64_t min_effective_ms;
  std::uint32_t default_moves_to_go;
  double increment_blend;
  double aggressive_factor;
};

constexpr std::array<TimeRegimeProfile, 4> kTimeRegimeProfiles{{
    {1'800'000, 45, 0.60, 1.20}, // Classical: cautious increment usage
    {600'000, 30, 0.70, 1.30},   // Rapid: balanced behaviour
    {150'000, 20, 0.55, 1.15},   // Blitz: closer to increment spending
    {0, 20, 0.45, 1.05}          // Bullet: rely almost entirely on increment
}};

void trace_time_line(const std::string& line) {
  const char* trace_file = std::getenv("SKAKS_TIME_TRACE_FILE");
  if (trace_file && *trace_file) {
    std::ofstream out(trace_file, std::ios::app);
    out << line << '\n';
    return;
  }
  std::cerr << line << '\n';
}

const TimeRegimeProfile& select_time_regime(std::uint64_t total_ms,
                                            std::uint64_t increment_ms) {
  const std::uint64_t effective_ms =
      total_ms + increment_ms * kIncrementProjectionMoves;
  for (const auto& profile : kTimeRegimeProfiles) {
    if (effective_ms >= profile.min_effective_ms) {
      return profile;
    }
  }
  return kTimeRegimeProfiles.back();
}

std::uint64_t clamp_positive(std::uint64_t value) {
  return std::max<std::uint64_t>(value, kMinTimeMs);
}

std::uint64_t reserve_stop_overhead(std::uint64_t budget) {
  // Leave room for worker shutdown on short searches without a step at 50 ms.
  const auto shutdown = std::min<std::uint64_t>(12, budget / 4);
  const auto reserve = std::min(kStopOverheadMs, std::max(shutdown, budget / 10));
  return clamp_positive(budget - reserve);
}
} // namespace

namespace detail {
std::uint32_t estimate_moves_to_go(std::uint64_t total_ms,
                                   std::uint64_t increment_ms) {
  auto moves = select_time_regime(total_ms, increment_ms).default_moves_to_go;
  // Without an increment every remaining reply must come from this clock.
  // Spread the last minute over more moves, especially in the final seconds.
  if (increment_ms == 0 && total_ms <= 60'000) {
    moves = total_ms <= 5'000 ? 40 : 30;
  }
  return moves;
}
} // namespace detail

TimeManager::TimeManager() = default;

void TimeManager::configure(SideToMove stm, const SearchLimits& limits) {
  enabled_ = limits.use_time;
  running_ = false;
  ponder_start_ = nullptr;
  soft_limit_ms_ = 0;
  hard_limit_ms_ = 0;
  fixed_time_ = limits.per_move;
  complexity_scale_applied_ = false;

  const bool trace = std::getenv("SKAKS_TIME_TRACE") != nullptr;

  if (!enabled_) {
    if (trace) {
      trace_time_line("[time-trace] disabled");
    }
    return;
  }

  if (limits.per_move) {
    const std::uint64_t cap = clamp_positive(limits.move_time_ms);
    const std::uint64_t margin =
        std::min(cap / 4, std::max(cap / 10, kSafetyMarginMs));
    hard_limit_ms_ = reserve_stop_overhead(cap);
    soft_limit_ms_ = reserve_stop_overhead(cap - margin);
    if (trace) {
      std::ostringstream oss;
      oss << "[time-trace] per_move cap=" << cap << " soft=" << soft_limit_ms_
          << " hard=" << hard_limit_ms_;
      trace_time_line(oss.str());
    }
    return;
  }

  const std::uint64_t total =
      (stm == SideToMove::White) ? limits.white_time_ms : limits.black_time_ms;
  const std::uint64_t increment = (stm == SideToMove::White)
                                      ? limits.white_increment_ms
                                      : limits.black_increment_ms;

  if (total == 0 && increment == 0) {
    enabled_ = false;
    if (trace) {
      trace_time_line("[time-trace] disabled (no time/increment)");
    }
    return;
  }

  const auto& profile = select_time_regime(total, increment);
  const double increment_blend = profile.increment_blend;
  const double aggressive_factor = profile.aggressive_factor;

  std::uint32_t moves_to_go = limits.moves_to_go;
  if (moves_to_go == 0) {
    moves_to_go = detail::estimate_moves_to_go(total, increment);
  }

  double base_budget = 0.0;
  if (total > 0 && moves_to_go > 0) {
    base_budget = static_cast<double>(total) /
                  static_cast<double>(std::max<std::uint32_t>(1, moves_to_go));
  }
  base_budget += static_cast<double>(increment) * increment_blend;

  if (total <= 180'000) {
    const double min_floor = static_cast<double>(increment) * 1.3;
    const double max_cap = static_cast<double>(total) /
                           static_cast<double>(std::max<std::uint32_t>(1, 10u));
    const double clamped_min = (min_floor > max_cap) ? max_cap : min_floor;
    base_budget = std::clamp(base_budget, clamped_min, max_cap);
  }

  if (base_budget <= 0.0) {
    base_budget =
        static_cast<double>(std::max<std::uint64_t>(increment, kMinTimeMs));
  }

  const double aggressive_budget = base_budget * aggressive_factor;
  const std::uint64_t spend_cap =
      total == 0 ? std::numeric_limits<std::uint64_t>::max()
                 : total - std::min(kReserveBufferMs, total / 2);

  const std::uint64_t base_ms = clamp_positive(static_cast<std::uint64_t>(
      std::round(std::min(aggressive_budget, static_cast<double>(spend_cap)))));

  // Allow the current iteration to finish, even on clocks without increment.
  // Never borrow a future increment or scale the deadline with complexity.
  const auto extension = std::min(base_ms / 2, spend_cap - base_ms);
  soft_limit_ms_ = reserve_stop_overhead(base_ms);
  hard_limit_ms_ = reserve_stop_overhead(base_ms + extension);
  if (trace) {
    std::ostringstream oss;
    oss << "[time-trace] total=" << total << " inc=" << increment
        << " moves_to_go=" << moves_to_go << " soft=" << soft_limit_ms_
        << " hard=" << hard_limit_ms_;
    trace_time_line(oss.str());
  }
}

void TimeManager::set_complexity_hint(double hint) {
  if (!enabled_ || fixed_time_ || complexity_scale_applied_) {
    return;
  }
  const double factor = 1.0 + 0.1 * std::clamp(hint, 0.0, 1.5);
  soft_limit_ms_ = std::min(hard_limit_ms_, static_cast<std::uint64_t>(
      std::round(static_cast<double>(soft_limit_ms_) * factor)));
  complexity_scale_applied_ = true;
}

bool TimeManager::should_start_next(std::uint64_t elapsed,
                                    std::uint64_t iteration_ms,
                                    int stable_depths, int score_change,
                                    double best_move_share) const {
  if (!enabled_) {
    return true;
  }
  if (fixed_time_) {
    return elapsed < soft_limit_ms_;
  }
  if (elapsed >= hard_limit_ms_) {
    return false;
  }

  // A changing PV or a deteriorating score merits another attempt. Discount
  // stable moves only when the score has also settled.
  double factor = 1.0;
  if (stable_depths == 0 || score_change <= -50) {
    factor = 1.2;
  } else if (stable_depths >= 3 && std::abs(score_change) <= 20) {
    factor = best_move_share >= 0.70 ? 0.75 : 0.90;
  }
  const double target = static_cast<double>(soft_limit_ms_) * factor;
  const double spent = static_cast<double>(elapsed);
  // Iteration costs are noisy. Only forecast late in the budget, and
  // require room for at least one more iteration of comparable cost.
  return spent < target &&
         (spent < target * 0.6 || iteration_ms < hard_limit_ms_ - elapsed);
}

void TimeManager::start(
    const std::atomic<std::chrono::steady_clock::rep>* ponder_start) {
  ponder_start_ = ponder_start;
  if (!enabled_) {
    running_ = false;
    return;
  }
  start_point_ = std::chrono::steady_clock::now();
  running_ = true;
}

std::uint64_t TimeManager::elapsed_ms() const {
  if (!running_) {
    return 0;
  }
  auto start = start_point_;
  if (ponder_start_) {
    const auto ticks = ponder_start_->load(std::memory_order_relaxed);
    if (ticks == 0) {
      return 0;
    }
    start = std::chrono::steady_clock::time_point(
        std::chrono::steady_clock::duration(ticks));
  }
  const auto delta = std::chrono::duration_cast<std::chrono::milliseconds>(
      std::chrono::steady_clock::now() - start);
  return static_cast<std::uint64_t>(delta.count());
}

bool TimeManager::soft_limit_reached() const {
  if (!enabled_ || !running_) {
    return false;
  }
  return elapsed_ms() >= soft_limit_ms_;
}

bool TimeManager::hard_limit_reached() const {
  if (!enabled_ || !running_) {
    return false;
  }
  return elapsed_ms() >= hard_limit_ms_;
}

} // namespace chess
