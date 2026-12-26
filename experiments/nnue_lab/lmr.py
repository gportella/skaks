"""Trim verification by one ply for marginal, heavily reduced quiet moves."""

from experiments.depth import build_trials as trials

trials.work = trials.root / "build/nnue_lab"
trials.work.mkdir(exist_ok=True)
old = """      child = run_search(search_depth, ctx.alpha, ctx.beta, child_pv,"""
trials.variant(
    "verify",
    "src/search.cpp",
    [
        (
            old,
            """      // A marginal improvement by an unproven late reply gets an
      // intermediate verification. Always restore at least one ply.
      const bool intermediate =
          reduction >= 2 && search_depth >= 3 && !ctx.is_pv &&
          ctx.ply_from_root > 0 && ctx.is_cut_node && quiet_like &&
          !ctx.tt_move && mate_safe_window && !is_mate_score(child.score) &&
          history_score <= 0 && child.score > ctx.alpha &&
          child.score <= ctx.alpha + 48 &&
          (!ctx.parent_move ||
           scratch.ordering.continuation_score(*ctx.parent_move, move) <= 0);
      child = run_search(search_depth - int(intermediate), ctx.alpha, ctx.beta, child_pv,""",
        )
    ],
)
