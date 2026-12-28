#pragma once

#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <iosfwd>

namespace chess {

void report_search_stats(std::ostream& out);

struct LmrStats {
  std::atomic<std::uint64_t> probes{0};
  std::atomic<std::uint64_t> researches{0};

  void reset() {
    probes.store(0, std::memory_order_relaxed);
    researches.store(0, std::memory_order_relaxed);
  }
};

struct SearchStats {
  std::atomic<std::uint64_t> move_cutoffs{0};
  std::atomic<std::uint64_t> first_cutoffs{0};
  std::atomic<std::uint64_t> tt_moves_searched{0};
  std::atomic<std::uint64_t> tt_move_cutoffs{0};
  std::atomic<std::uint64_t> rfp_cutoffs{0};
  std::atomic<std::uint64_t> rfp_changed{0};
  std::atomic<std::uint64_t> see_changed{0};
  std::atomic<std::uint64_t> root_probe_nodes{0};
  std::atomic<std::uint64_t> root_winner_nodes{0};
  std::atomic<std::uint64_t> lmr_verify_nodes{0};
  LmrStats cut_node_lmr;
  LmrStats other_lmr;
  std::atomic<std::uint64_t> quiescence_nodes{0};
  std::atomic<std::uint64_t> quiescence_stand_pat_cutoffs{0};
  std::atomic<std::uint64_t> quiescence_zero_gain_skips{0};
  std::atomic<std::uint64_t> quiescence_delta_prunes{0};
  std::atomic<std::uint64_t> null_move_attempts{0};
  std::atomic<std::uint64_t> null_move_cutoffs{0};
  std::atomic<std::uint64_t> lmp_prunes{0};
  std::atomic<std::uint64_t> pvs_researches{0};
  std::atomic<std::uint64_t> see_prunes{0};
  std::atomic<std::uint64_t> futility_prunes{0};
  std::atomic<std::uint64_t> eval_calls{0};
  std::atomic<std::uint64_t> eval_time_ns{0};
  std::atomic<std::uint64_t> movegen_calls{0};
  std::atomic<std::uint64_t> movegen_time_ns{0};
  std::atomic<std::uint64_t> tt_probes{0};
  std::atomic<std::uint64_t> tt_hits{0};
  std::atomic<std::uint64_t> tt_cutoffs{0};
  std::atomic<std::uint64_t> tt_probe_time_ns{0};
};

inline bool search_stats_enabled() {
  static const bool enabled = []() {
    const char* value = std::getenv("SKAKS_SEARCH_STATS");
    return value && *value && *value != '0';
  }();
  return enabled;
}

inline bool search_stats_print_enabled() {
  static const bool enabled = [] {
    const char* value = std::getenv("SKAKS_SEARCH_STATS_PRINT");
    return value && *value;
  }();
  return enabled;
}

inline SearchStats& search_stats() {
  static SearchStats stats{};
  return stats;
}

template <typename Emit> std::uint16_t timed_generation(Emit emit) {
  if (!search_stats_enabled() || !search_stats_print_enabled()) {
    return emit();
  }
  const auto start = std::chrono::steady_clock::now();
  const auto count = emit();
  const auto elapsed = std::chrono::steady_clock::now() - start;
  const auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(elapsed);
  search_stats().movegen_calls.fetch_add(1, std::memory_order_relaxed);
  search_stats().movegen_time_ns.fetch_add(
      static_cast<uint64_t>(ns.count()), std::memory_order_relaxed);
  return count;
}

inline void reset_search_stats() {
  auto& stats = search_stats();
  stats.move_cutoffs.store(0, std::memory_order_relaxed);
  stats.first_cutoffs.store(0, std::memory_order_relaxed);
  stats.tt_moves_searched.store(0, std::memory_order_relaxed);
  stats.tt_move_cutoffs.store(0, std::memory_order_relaxed);
  stats.rfp_cutoffs.store(0, std::memory_order_relaxed);
  stats.rfp_changed.store(0, std::memory_order_relaxed);
  stats.see_changed.store(0, std::memory_order_relaxed);
  stats.root_probe_nodes.store(0, std::memory_order_relaxed);
  stats.root_winner_nodes.store(0, std::memory_order_relaxed);
  stats.lmr_verify_nodes.store(0, std::memory_order_relaxed);
  stats.cut_node_lmr.reset();
  stats.other_lmr.reset();
  stats.quiescence_nodes.store(0, std::memory_order_relaxed);
  stats.quiescence_stand_pat_cutoffs.store(0, std::memory_order_relaxed);
  stats.quiescence_zero_gain_skips.store(0, std::memory_order_relaxed);
  stats.quiescence_delta_prunes.store(0, std::memory_order_relaxed);
  stats.null_move_attempts.store(0, std::memory_order_relaxed);
  stats.null_move_cutoffs.store(0, std::memory_order_relaxed);
  stats.lmp_prunes.store(0, std::memory_order_relaxed);
  stats.pvs_researches.store(0, std::memory_order_relaxed);
  stats.see_prunes.store(0, std::memory_order_relaxed);
  stats.futility_prunes.store(0, std::memory_order_relaxed);
  stats.eval_calls.store(0, std::memory_order_relaxed);
  stats.eval_time_ns.store(0, std::memory_order_relaxed);
  stats.movegen_calls.store(0, std::memory_order_relaxed);
  stats.movegen_time_ns.store(0, std::memory_order_relaxed);
  stats.tt_probes.store(0, std::memory_order_relaxed);
  stats.tt_hits.store(0, std::memory_order_relaxed);
  stats.tt_cutoffs.store(0, std::memory_order_relaxed);
  stats.tt_probe_time_ns.store(0, std::memory_order_relaxed);
}

} // namespace chess
