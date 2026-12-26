"""One-thread counters and optional per-worker ordering retention."""

from experiments.depth import build_trials as trials
from experiments.tree import structure

trials.work = trials.root / "build/tree"
trials.work.mkdir(exist_ok=True)
fields = "main_probes main_hits main_cuts pvs_probes retry_nodes duplicate_nodes beta_retries root_lmr_count root_retry capture_lmr capture_retry quiet_lmr quiet_retry".split()
fields += structure.fields
dump = "".join(f' << " {n}=" << scratch.{n}' for n in fields)
trials.variant(
    "audit",
    "src/search.cpp",
    structure.changes
    + [
        (
            "struct SearchScratch {",
            "struct SearchScratch {\n  bool verifying = false;\n"
            + "".join(f"  std::uint64_t {n} = 0;\n" for n in fields),
        ),
        (
            "\n    const auto qs_raw = search_quiescence(board, alpha, beta, stm, evaluator,",
            "\n    ++scratch.duplicate_nodes;\n    const auto qs_raw = search_quiescence(board, alpha, beta, stm, evaluator,",
        ),
        (
            "      stats.tt_probes.fetch_add",
            """      if (depth > 0) {
        ++scratch.main_probes;
        scratch.main_hits += tt_hit;
      }
      stats.tt_probes.fetch_add""",
        ),
        (
            "        search_stats().tt_cutoffs.fetch_add",
            """        scratch.main_cuts += depth > 0;
        search_stats().tt_cutoffs.fetch_add""",
        ),
        (
            "  auto run_search = [&]",
            "  bool wide_retry = false;\n  auto run_search = [&]",
        ),
        (
            "    const auto before = nodes;\n    SearchResult res",
            """    const auto before = nodes;
    const bool outer = !scratch.verifying &&
        (wide_retry || (reduction > 0 && depth_to_use == search_depth));
    if (outer) scratch.verifying = true;
    const auto duplicate_before = scratch.duplicate_nodes;
    SearchResult res""",
        ),
        (
            "    // Inclusive cost:",
            """    if (outer) {
      scratch.verifying = false;
      scratch.retry_nodes += nodes - before - (scratch.duplicate_nodes - duplicate_before);
    }
    // Inclusive cost:""",
        ),
        (
            "      lmr.probes.fetch_add",
            """      if (ctx.ply_from_root == 0) {
        ++scratch.root_lmr_count;
        scratch.root_retry += need_full_search;
      } else if (is_capture) {
        ++scratch.capture_lmr;
        scratch.capture_retry += need_full_search;
      } else {
        ++scratch.quiet_lmr;
        scratch.quiet_retry += need_full_search;
      }
      lmr.probes.fetch_add""",
        ),
        ("    if (use_pvs) {", "    if (use_pvs) {\n      ++scratch.pvs_probes;"),
        (
            "      if (need_retry) {",
            """      if (need_retry && !(child.score >= ctx.beta && !is_mate_score(child.score) &&
                          std::getenv("TREE_BETA"))) {
        wide_retry = true;
        scratch.beta_retries += child.score >= ctx.beta;""",
        ),
        (
            'std::cerr << "[search-stats] q_nodes=" << q_nodes',
            'std::cerr << "[search-stats] q_nodes=" << q_nodes' + dump,
        ),
        (
            "struct LazySmpThread {",
            "struct LazySmpThread {\n  MoveOrderingTables saved;",
        ),
        (
            "    scratch.corr = scratch.thread->corr.get();",
            """    scratch.corr = scratch.thread->corr.get();
    if (std::getenv("TREE_KEEP")) scratch.ordering = scratch.thread->saved;""",
        ),
        (
            "  final_result.nodes = nodes;",
            """  if (scratch.thread && std::getenv("TREE_KEEP"))
    scratch.thread->saved = scratch.ordering;
  final_result.nodes = nodes;""",
        ),
        (
            "      *thread.corr = EvalCorrectionHistory{};",
            """      *thread.corr = EvalCorrectionHistory{};
      thread.saved.reset();""",
        ),
    ],
)
