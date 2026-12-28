#include "chess/search_stats.hpp"

#include <ostream>

namespace chess {

void report_search_stats(std::ostream& out) {
  const auto& stats = search_stats();
  const auto q_nodes = stats.quiescence_nodes.load(std::memory_order_relaxed);
  const auto q_stand_pat =
      stats.quiescence_stand_pat_cutoffs.load(std::memory_order_relaxed);
  const auto q_zero_gain =
      stats.quiescence_zero_gain_skips.load(std::memory_order_relaxed);
  const auto q_delta =
      stats.quiescence_delta_prunes.load(std::memory_order_relaxed);
  const auto null_cutoffs =
      stats.null_move_cutoffs.load(std::memory_order_relaxed);
  const auto lmp_prunes = stats.lmp_prunes.load(std::memory_order_relaxed);
  const auto pvs_researches =
      stats.pvs_researches.load(std::memory_order_relaxed);
  const auto eval_calls = stats.eval_calls.load(std::memory_order_relaxed);
  const auto eval_time_ns = stats.eval_time_ns.load(std::memory_order_relaxed);
  const auto movegen_calls =
      stats.movegen_calls.load(std::memory_order_relaxed);
  const auto movegen_time_ns =
      stats.movegen_time_ns.load(std::memory_order_relaxed);
  const auto tt_probes = stats.tt_probes.load(std::memory_order_relaxed);
  const auto tt_hits = stats.tt_hits.load(std::memory_order_relaxed);
  const auto tt_cutoffs = stats.tt_cutoffs.load(std::memory_order_relaxed);
  const auto tt_probe_time_ns =
      stats.tt_probe_time_ns.load(std::memory_order_relaxed);
  const double eval_ms = static_cast<double>(eval_time_ns) / 1e6;
  const double movegen_ms = static_cast<double>(movegen_time_ns) / 1e6;
  const double tt_probe_ms = static_cast<double>(tt_probe_time_ns) / 1e6;
  const double avg_eval_us = eval_calls > 0
                                 ? static_cast<double>(eval_time_ns) / 1e3 /
                                       static_cast<double>(eval_calls)
                                 : 0.0;
  const double avg_movegen_us =
      movegen_calls > 0 ? static_cast<double>(movegen_time_ns) / 1e3 /
                              static_cast<double>(movegen_calls)
                        : 0.0;
  const double tt_hit_rate = tt_probes > 0
                                 ? (100.0 * static_cast<double>(tt_hits) /
                                    static_cast<double>(tt_probes))
                                 : 0.0;
  const auto null_attempts =
      stats.null_move_attempts.load(std::memory_order_relaxed);
  out << "[search-stats] q_nodes=" << q_nodes
            << " move_cutoffs=" << stats.move_cutoffs.load(std::memory_order_relaxed)
            << " first_cutoffs=" << stats.first_cutoffs.load(std::memory_order_relaxed)
            << " tt_moves_searched=" << stats.tt_moves_searched.load(std::memory_order_relaxed)
            << " tt_move_cutoffs=" << stats.tt_move_cutoffs.load(std::memory_order_relaxed)
            << " rfp_cutoffs=" << stats.rfp_cutoffs.load(std::memory_order_relaxed)
            << " rfp_changed=" << stats.rfp_changed.load(std::memory_order_relaxed)
            << " see_changed=" << stats.see_changed.load(std::memory_order_relaxed)
            << " root_probe_nodes=" << stats.root_probe_nodes.load(std::memory_order_relaxed)
            << " root_winner_nodes=" << stats.root_winner_nodes.load(std::memory_order_relaxed)
            << " lmr_verify_nodes=" << stats.lmr_verify_nodes.load(std::memory_order_relaxed)
            << " q_stand_pat_cutoffs=" << q_stand_pat
            << " q_zero_gain_skips=" << q_zero_gain
            << " q_delta_prunes=" << q_delta
            << " null_attempts=" << null_attempts
            << " null_cutoffs=" << null_cutoffs << " lmp_prunes=" << lmp_prunes
            << " lmr_cut_probes="
            << stats.cut_node_lmr.probes.load(std::memory_order_relaxed)
            << " lmr_cut_researches="
            << stats.cut_node_lmr.researches.load(std::memory_order_relaxed)
            << " lmr_other_probes="
            << stats.other_lmr.probes.load(std::memory_order_relaxed)
            << " lmr_other_researches="
            << stats.other_lmr.researches.load(std::memory_order_relaxed)
            << " pvs_researches=" << pvs_researches
            << " eval_calls=" << eval_calls
            << " eval_ms=" << static_cast<std::uint64_t>(eval_ms)
            << " avg_eval_us=" << avg_eval_us
            << " movegen_calls=" << movegen_calls
            << " movegen_ms=" << static_cast<std::uint64_t>(movegen_ms)
            << " avg_movegen_us=" << avg_movegen_us
            << " tt_probes=" << tt_probes << " tt_hits=" << tt_hits
            << " tt_hit_rate=" << tt_hit_rate << " tt_cutoffs=" << tt_cutoffs
            << " tt_probe_ms=" << static_cast<std::uint64_t>(tt_probe_ms)
            << '\n';
  const double total_bucket_ms = eval_ms + movegen_ms + tt_probe_ms;
  if (total_bucket_ms > 0.0) {
    const double eval_pct = 100.0 * eval_ms / total_bucket_ms;
    const double movegen_pct = 100.0 * movegen_ms / total_bucket_ms;
    const double tt_pct = 100.0 * tt_probe_ms / total_bucket_ms;
    out << "[search-prof] eval_pct=" << eval_pct
              << " movegen_pct=" << movegen_pct << " tt_probe_pct=" << tt_pct
              << " total_bucket_ms="
              << static_cast<std::uint64_t>(total_bucket_ms) << '\n';
  }
}

} // namespace chess
