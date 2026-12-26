"""Test whether quiet scouts need at least one full ply before quiescence."""

from experiments.depth import build_trials as trials

trials.work = trials.root / "build/tree"
trials.variant(
    "floor",
    "src/search.cpp",
    [
        (
            "  bool quiet_scout = false;",
            """  bool quiet_scout = false;
  bool horizon = std::getenv("TREE_HORIZON") != nullptr;
  bool shallow = std::getenv("TREE_SHALLOW") != nullptr;""",
        ),
        (
            "  // LATER MOVE REDUCTION",
            """  const bool to_horizon = (scratch.horizon || scratch.shallow) &&
      !ctx.is_pv && !ctx.tt_move && ctx.alpha > -MATE_BOUND && ctx.beta < MATE_BOUND;
  // LATER MOVE REDUCTION""",
        ),
        (
            "!in_check_after_move && child_depth >= 2 && move_number > 1 &&",
            """!in_check_after_move && (child_depth >= 2 ||
      (child_depth == 1 && to_horizon && scratch.shallow)) && move_number > 1 &&""",
        ),
        (
            "std::clamp(tentative, 0, child_depth - 1);",
            "std::clamp(tentative, 0, to_horizon ? child_depth : child_depth - 1);",
        ),
    ],
)
