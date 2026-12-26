"""One change at a time on top of the two-ply missing-move candidate."""

import sys
from .build import build, reduced

budget = [
    ("struct SearchScratch {", "struct SearchScratch {\n  int iteration_depth = 0;"),
    (
        "        scratch.root_best_nodes = 0;\n        const auto probe_start",
        "        scratch.iteration_depth = current_depth;\n        scratch.root_best_nodes = 0;\n        const auto probe_start",
    ),
    (
        "    child_depth += CHECK_EXTENSION;",
        """    // Recover lost depth, but bound the extra plies spent on checking lines.
    const int allowance = ctx.is_pv || ctx.tt_move ? 2 : 1;
    if (ctx.tt_extension <= 0 &&
        ctx.ply_from_root + ctx.depth < scratch.iteration_depth + allowance) {
      child_depth += CHECK_EXTENSION;
    }""",
    ),
]
forcing = [
    (
        "    child_depth += CHECK_EXTENSION;",
        """    // Keep forcing checks and proven replies, skip speculative late checks.
    if (ctx.tt_extension <= 0 &&
        (ctx.is_pv || ctx.tt_move || move_number == 1 || is_capture || is_promo ||
         ctx.parent_in_check || is_killer || is_counter)) {
      child_depth += CHECK_EXTENSION;
    }""",
    ),
]
adaptive = [
    (
        "    reduction = std::clamp(tentative, 0, child_depth - 1);",
        """    // Only let unproven late quiets fall straight into quiescence.
    const bool allow_horizon = !ctx.is_pv && !ctx.tt_move && !ctx.is_improving &&
        history_score <= 0 && move_number >= 4 &&
        ctx.alpha > -MATE_BOUND && ctx.beta < MATE_BOUND;
    reduction = std::clamp(tentative, 0, allow_horizon ? child_depth : child_depth - 1);""",
    ),
]
trend = [
    (
        "    const int tentative = static_cast<int>(std::round(scaled));",
        """    // Spend more on quiet alternatives near alpha, less far below it.
    if (!ctx.is_pv && !ctx.tt_move && ctx.child_ancestors.parent &&
        ctx.alpha > -MATE_BOUND && ctx.beta < MATE_BOUND) {
      const int gap = ctx.alpha - *ctx.child_ancestors.parent;
      if (gap > 160 && history_score <= 0) scaled += 0.5;
      if (gap <= 40 && move_number <= 5 && !ctx.is_cut_node) scaled -= 0.5;
    }
    const int tentative = static_cast<int>(std::round(scaled));""",
    ),
]
protect = [
    (
        "  if (reduce_missing) {\n    depth -= 2;",
        """  if (reduce_missing) {
    depth -= is_pv || !is_cut_node ? 1 : 2;""",
    ),
]
changes = dict(
    budget=budget, forcing=forcing, adaptive=adaptive, trend=trend, protect=protect
)
for name in sys.argv[1:]:
    text = reduced
    for part in name.split("_"):
        for old, new in changes[part]:
            assert text.count(old) == 1, old
            text = text.replace(old, new)
    build(name, text)
