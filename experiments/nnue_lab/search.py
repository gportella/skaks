"""Generate independent correction, gravity and ProbCut experiments."""


def prepare(edit, header, adapter, root):
    edit(
        header,
        "  void push_move(const Move& move);",
        """  bool structure(const Board&, std::uint64_t&, std::uint64_t&) const;
  void push_move(const Move& move);""",
    )
    edit(
        adapter,
        "void NnueAdapter::push_move(const Move& move) {",
        """bool NnueAdapter::structure(const Board& board, std::uint64_t& pawn, std::uint64_t& pieces) const {
  const auto& impl = *impl_;
  if (!impl.eval || impl.board != &board || impl.moves.size() >= nnue::AccumulatorStack::MaxSize)
    return false;
  pawn = impl.position.pawn_key();
  const auto white = impl.position.non_pawn_key(sf::WHITE);
  const auto black = impl.position.non_pawn_key(sf::BLACK);
  pieces = (white & 0xFFFFFFFFULL) | (black << 32);
  return true;
}

void NnueAdapter::push_move(const Move& move) {""",
    )
    path = "src/search.cpp"
    src = (root / path).read_text()
    edit(
        path,
        "struct EvalCorrectionHistory {",
        """const bool split_keys = experiment_enabled("LAB_KEYS");
const bool gravity = experiment_enabled("LAB_GRAVITY");
const bool fast_probcut = experiment_enabled("LAB_PROBCUT");

struct EvalCorrectionHistory {
  std::array<std::array<int, 1 << 14>, 2> black_corr{};""",
    )
    edit(
        path,
        """      pkey = pawn_key(board);
      npkey = nonpawn_key(board);""",
        """      if (!split_keys || !scratch.nnue_adapter->structure(board, pkey, npkey)) {
        pkey = pawn_key(board);
        npkey = nonpawn_key(board);
        if (split_keys) npkey = (npkey & 0xFFFFFFFFULL) | (npkey << 32);
      }""",
    )
    edit(
        path,
        """  int corr = scratch.corr->pawn_corr[side][pidx] +
             scratch.corr->nonpawn_corr[side][nidx];""",
        """  int material = scratch.corr->nonpawn_corr[side][nidx];
  if (split_keys)
    material = (material + scratch.corr->black_corr[side][corr_index(npkey >> 32)]) / 2;
  int corr = scratch.corr->pawn_corr[side][pidx] + material;""",
    )
    body = src[
        src.index("  scratch.corr->pawn_corr[side][pidx] =") : src.index(
            "\n}\n\n// Each evaluation"
        )
    ]
    edit(
        path,
        body,
        """  auto adjust = [&](int& v) {
    const int decay = gravity ? v * std::abs(delta) / kCorrectionClamp : 0;
    v = std::clamp(v + delta - decay, -kCorrectionClamp, kCorrectionClamp);
  };
  adjust(scratch.corr->pawn_corr[side][pidx]);
  adjust(scratch.corr->nonpawn_corr[side][nidx]);
  if (split_keys) adjust(scratch.corr->black_corr[side][corr_index(npkey >> 32)]);
  if (parent_move && parent_move->moving_pc != OccupancyType::empty)
    adjust(scratch.corr->cont_corr[side][parent_move->to]);""",
    )
    edit(
        path,
        "      int captures_checked = 0;",
        """      const bool contradicted = tt_hit && cached_entry.depth >= probcut_depth &&
          orient_tt_flag(stm, cached_entry.flag) == TranspositionFlag::UpperBound &&
          tt_score < beta_pc;
      if (!fast_probcut || (!contradicted && beta_pc < MATE_BOUND && beta > -MATE_BOUND)) {
      int captures_checked = 0;""",
    )
    edit(
        path,
        """        SearchResult probcut = negamax(
            board, probcut_depth, -beta_pc, -beta, flip_side(stm), evaluator,""",
        """        if (fast_probcut) {
          const auto q = search_quiescence(board, -beta_pc, 1-beta_pc, flip_side(stm),
                                           evaluator, scratch, nodes, tt, ply+1, false);
          if (!q || -*q < beta_pc) {
            scratch.nnue_adapter->pop_move();
            undo_move(board, undo);
            if (!q) return make_aborted_result();
            return std::nullopt;
          }
        }
        SearchResult probcut = negamax(
            board, probcut_depth, -beta_pc, fast_probcut ? 1-beta_pc : -beta, flip_side(stm), evaluator,""",
    )
    edit(
        path,
        """          cutoff.score = probcut_score;""",
        """          if (fast_probcut && tt && !is_mate_score(probcut_score))
            tt->store(search_detail::tt_key(board), probcut_depth, orient_score(stm, probcut_score),
                      orient_tt_flag(stm, TranspositionFlag::LowerBound), move, ply);
          cutoff.score = probcut_score;""",
    )
    edit(
        path,
        """      for (const uint32_t code : picker.legal_moves()) {
        if (tt_code != 0 && code == tt_code)""",
        """      MoveList noisy;
      std::span<const uint32_t> candidates;
      if (fast_probcut) {
        const auto count = generate_noisy_moves_outside_check(board, stm, noisy);
        candidates = std::span<const uint32_t>(noisy.data(), count);
      } else {
        candidates = picker.legal_moves();
      }
      for (const uint32_t code : candidates) {
        if (fast_probcut && sparams.probcut_max_captures > 0 &&
            captures_checked >= sparams.probcut_max_captures) break;
        if (tt_code != 0 && code == tt_code)""",
    )
    edit(
        path,
        """        if (auto res = try_probcut(move)) {
          return *res;
        }
      }""",
        """        if (auto res = try_probcut(move)) {
          return *res;
        }
      }
      }""",
    )
