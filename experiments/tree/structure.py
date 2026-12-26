"""Inject entry-window and depth-accounting counters into the audit build."""

fields = """main wide iir_count iir_plies lmr_plies extended ext_plies horizon at_depth
pv cut all_nodes wide_nonpv narrow_pv iid_calls iid_nodes check_ext repeated_check
iteration""".split()
fields += [f"ply{i}" for i in range(17)]
changes = [
    (
        """    const bool use_pvs = ctx.allow_pvs && ctx.is_pv && !is_first_move &&
                         (ctx.ply_from_root > 0 || late_root) &&
                         mate_safe_window && ctx.beta - ctx.alpha > 1;""",
        """    const bool interior_scout = scratch.scout_wide && ctx.ply_from_root > 0 &&
                                ctx.alpha > -MATE_BOUND && ctx.alpha < MATE_BOUND;
    const bool use_pvs = ctx.allow_pvs && !is_first_move && ctx.beta - ctx.alpha > 1 &&
                         (interior_scout || (ctx.is_pv && mate_safe_window &&
                                              (ctx.ply_from_root > 0 || late_root)));""",
    ),
    (
        "struct SearchScratch {",
        """struct SearchScratch {
  bool in_iid = false;
  bool no_check_ext = std::getenv("TREE_NO_CHECK") != nullptr;
  bool reduce_missing = std::getenv("TREE_REDUCE") != nullptr;
  bool combined = std::getenv("TREE_COMBINED") != nullptr;
  bool scout_wide = std::getenv("TREE_WINDOW") != nullptr;
  bool previous_check[MAX_PLY + 1]{};""",
    ),
    (
        "        result = negamax(\n            board, current_depth",
        """        scratch.iteration = static_cast<unsigned>(current_depth);
        result = negamax(
            board, current_depth""",
    ),
    (
        "  ++nodes;",
        """  ++nodes;
  if (depth > 0) {
    ++scratch.main;
    scratch.wide += beta - alpha > 1;
    scratch.pv += is_pv;
    scratch.cut += !is_pv && is_cut_node;
    scratch.all_nodes += !is_pv && !is_cut_node;
    scratch.wide_nonpv += !is_pv && beta - alpha > 1;
    scratch.narrow_pv += is_pv && beta - alpha == 1;
  } else {
    ++scratch.horizon;
    scratch.at_depth += static_cast<unsigned>(ply_from_root) >= scratch.iteration;
    switch (std::min(16, ply_from_root)) {
"""
        + "".join(f"      case {i}: ++scratch.ply{i}; break;\n" for i in range(17))
        + """    }
  }""",
    ),
    (
        "    child_depth += CHECK_EXTENSION;",
        """    if (!scratch.no_check_ext && !scratch.combined) {
      child_depth += CHECK_EXTENSION;
      ++scratch.check_ext;
      if (ctx.ply_from_root && scratch.previous_check[ctx.ply_from_root - 1])
        ++scratch.repeated_check;
    }""",
    ),
    (
        "  const int history_score = scratch.ordering.history_score(move);\n\n  int reduction",
        """  scratch.previous_check[ctx.ply_from_root] = in_check_after_move;
  scratch.extended += child_depth > ctx.depth - 1;
  scratch.ext_plies += static_cast<unsigned>(std::max(0, child_depth - ctx.depth + 1));
  const int history_score = scratch.ordering.history_score(move);

  int reduction""",
    ),
    (
        "    const int reduced_depth = std::max(0, search_depth - reduction);",
        """    const int reduced_depth = std::max(0, search_depth - reduction);
    scratch.lmr_plies += static_cast<unsigned>(search_depth - reduced_depth);""",
    ),
    (
        "  SearchResult iid =",
        """  ++scratch.iid_calls;
  const bool outer_iid = !scratch.in_iid;
  scratch.in_iid = true;
  const auto iid_before = nodes - scratch.duplicate_nodes;
  SearchResult iid =""",
    ),
    (
        "  if (iid.aborted",
        """  if (outer_iid) {
    scratch.in_iid = false;
    scratch.iid_nodes += nodes - scratch.duplicate_nodes - iid_before;
  }
  if (iid.aborted""",
    ),
    (
        "  if (!restricted_search && !has_cached_move && is_pv) {",
        """  const bool reduce = (scratch.reduce_missing || scratch.combined) &&
      tt && !restricted_search && !has_cached_move && depth >= 4 && ply_from_root > 0 &&
      alpha > -MATE_BOUND && beta < MATE_BOUND &&
      !scratch.nnue_adapter->in_check(board, stm);
  if (!reduce && !restricted_search && !has_cached_move && is_pv) {""",
    ),
    (
        "  if (!restricted_search && !has_cached_move && is_pv && depth >= 2) {\n    depth -= 1;",
        """  if (reduce) {
    depth -= 2;
    scratch.iir_plies += 2;
    ++scratch.iir_count;
  } else if (!restricted_search && !has_cached_move && is_pv && depth >= 2) {
    depth -= 1;
    ++scratch.iir_plies;
    ++scratch.iir_count;""",
    ),
]
