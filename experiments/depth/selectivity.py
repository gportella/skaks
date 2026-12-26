"""Isolated variants for matched Fast Root self-play, with no production switches."""
import build_trials as trials

trials.work = trials.root / "build/selectivity"
trials.work.mkdir(exist_ok=True)
source = "src/search.cpp"
trials.variant("control", source, [])
trials.variant("root", source, [
    ("    reduction = ctx.root_reduction;", """    // Keep promising challengers closer to full depth. Spend the saved
    // work on tactical verification by scouting earlier at stable roots.
    reduction = ctx.root_reduction;
    if (history_score >= 64) {
      --reduction;
    }"""),
    ("move_number > 3 && !scratch.retrying && quiet_like",
     "(move_number > 3 || (scratch.root_stability >= 2 && move_number > 1)) &&\n"
     "        !scratch.retrying && quiet_like"),
])
anchor = "    // futility pruning for quiet moves in non-PV nodes"
trials.variant("quietsee", source, [
    (anchor, """    // Reuse the legal exchange simulation with zero initial capture gain.
    // Avoid SEE for pieces that cannot lose more than the threshold.
    if (moves_tried >= 2 && quiet_like && !is_pv && !parent_in_check &&
        !restricted_search && depth >= 1 && depth <= 4 && move_code != tt_code &&
        move_code != counter_code && alpha > -MATE_BOUND && beta < MATE_BOUND &&
        piece_material_magnitude(move.moving_pc) > 65 * depth &&
        static_exchange_eval(board, move) < -65 * depth &&
        !search_detail::gives_check(board, move)) {
      trace_skip("quiet-see");
      continue;
    }
""" + anchor),
])
trials.variant("adaptive", source, [
    ("""      if (history_score > 10000) {
        limit += 2;
      }
      if (!is_killer && !is_counter && move_number > limit) {""",
     """      // Narrow the budget for unproven quiets in deteriorating positions.
      limit += is_improving ? 1 : -1;
      if (history_score >= 64) {
        limit += 2;
      }
      if (parent_move && scratch.ordering.continuation_score(*parent_move, move) >= 16) {
        ++limit;
      }
      if (!is_killer && !is_counter && move_number > limit &&
          !search_detail::gives_check(board, move)) {"""),
])
