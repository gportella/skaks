"""Measure non-overlapping sibling work preceding beta cutoffs, one worker."""

from pathlib import Path
from experiments.depth import build_trials as trials

trials.work = Path("build/ordercost").resolve()
trials.work.mkdir(exist_ok=True)
loop = "\n  for (uint16_t i = 0; picker.has_move(i); ++i) {"
stop = """    if (cutoff_now) {
      break;
    }"""
report = "\n  if (!helper && search_stats_enabled()) {\n    const auto& stats = search_stats();"
trials.variant(
    "meter",
    "src/search.cpp",
    [
        (
            "namespace chess {",
            """namespace chess {
namespace {
struct CostMeter {
  uint64_t covered{};
  uint64_t counts[48]{};
  uint64_t cost[48]{};
};
thread_local CostMeter meter;
}""",
        ),
        (
            loop,
            """
  const auto start_nodes = nodes;
  const auto start_covered = meter.covered;
"""
            + loop,
        ),
        (
            "    const auto nodes_before_move = nodes;",
            """    const auto prior_covered = meter.covered;
    const auto nodes_before_move = nodes;""",
        ),
        (
            stop,
            """    if (cutoff_now) {
      if (is_pv || restricted_search) break;
      const int index = (((depth <= 2 ? 0 : depth <= 5 ? 1 : 2) * 2 +
                          (tt_code != 0)) * 2 + quiet_like) * 4 +
                          std::min(move_number - 1, 3);
      // Attribute nested misses to the innermost cutoff only.
      const auto extra = (nodes_before_move - start_nodes) -
                         (prior_covered - start_covered);
      meter.counts[index]++;
      meter.cost[index] += extra;
      meter.covered += extra;
      break;
    }""",
        ),
        (
            "      apply_result(move, forced.child, forced.score, 0);",
            """      if (apply_result(move, forced.child, forced.score, 0) && !is_pv && !restricted_search) {
        const bool quiet = move.captured_pc == OccupancyType::empty && move.promo_pc == OccupancyType::empty;
        meter.counts[(((depth <= 2 ? 0 : depth <= 5 ? 1 : 2) * 2 + (tt_code != 0)) * 2 + quiet) * 4]++;
      }""",
        ),
        (
            report,
            report
            + """
    std::cerr << "[search-stats]";
    for (int i = 0; i < 48; ++i)
      std::cerr << " count" << i << "=" << meter.counts[i]
                << " cost" << i << "=" << meter.cost[i];
    std::cerr << std::endl;
    meter = {};""",
        ),
    ],
)
