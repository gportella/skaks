#include "chess/quiescence.hpp"

#include "chess/attack_masks.hpp"
#include "chess/moves.hpp"
#include "chess/piece_values.hpp"
#include "chess/ray_tables.hpp"
#include "chess/score.hpp"
#include "chess/search_detail.hpp"
#include "chess/search_params.hpp"
#include "chess/search_stats.hpp"

#include <algorithm>
#include <chrono>

namespace chess {

namespace {

inline int capture_gain(const Move& move) {
  int gain = 0;
  if (move.captured_pc != OccupancyType::empty) {
    gain += piece_material_magnitude(move.captured_pc);
  }
  if (move.promo_pc != OccupancyType::empty) {
    const int promo_gain = piece_material_magnitude(move.promo_pc) -
                           piece_material_magnitude(move.moving_pc);
    gain += std::max(promo_gain, 0);
  }
  return gain;
}

uint16_t collect_quiet_checks(Board& board, SideToMove stm,
                              std::array<uint32_t, kMaxMovementCount>& out,
                              uint16_t max_checks) {
  const auto count = generate_legal_moves(board, stm, out,
                                          MoveGenType::QuietMovesOnly);
  uint16_t kept = 0;
  for (uint16_t i = 0; i < count && kept < max_checks; ++i) {
    if (search_detail::gives_check(board, decode_move(out[i]))) {
      out[kept++] = out[i];
    }
  }
  return kept;
}

// Outside check a pawn off the king's rays cannot be pinned. One free
// push proves mobility without generating all quiet moves at every leaf.
bool has_move_outside_check(Board& board, SideToMove stm) {
  const bool white = stm == SideToMove::White;
  const auto king = board.king_positions[white ? 0 : 1];
  const auto pawn = white ? Piece::wP : Piece::bP;
  const auto mobile = board.pieces_bb[static_cast<std::size_t>(pawn)] &
                      ~queen_rays(static_cast<std::size_t>(king));
  const auto pushes = white ? mobile << 8 : mobile >> 8;
  const auto occupied = board.occupancy[static_cast<std::size_t>(PieceColor::Both)];
  if (pushes & ~occupied) {
    return true;
  }
  const auto knight = white ? Piece::wN : Piece::bN;
  auto knights = board.pieces_bb[static_cast<std::size_t>(knight)] &
                 ~queen_rays(to_index(king));
  while (knights) {
    if (KNIGHT_ATTACKS[to_index(poplsb(knights))] & ~board.occupancy[to_index(stm)]) {
      return true;
    }
  }
  return has_legal_moves(board, stm);
}

// Extend the search in noisy positions to avoid the horizon effect.
std::optional<int> quiescence_impl(
    Board& board, int alpha, int beta, SideToMove stm,
    const EvaluatorFn& evaluator, NnueAdapter* nnue_adapter,
    std::uint64_t& nodes, TranspositionTable* tt, int ply, int entry_ply,
    int* max_ply, const QuiescenceBudget& budget,
    std::optional<int> raw_eval = std::nullopt) {
  constexpr std::uint64_t kStopCheckMask = 63;
  if ((budget.node_limit > 0 && nodes >= budget.node_limit) ||
      ((nodes & kStopCheckMask) == 0 && budget.stop_requested &&
       budget.stop_requested(budget.context, nodes))) {
    return std::nullopt;
  }
  ++nodes;

  if (max_ply && ply > *max_ply) {
    *max_ply = ply;
  }

  if (search_stats_enabled()) {
    search_stats().quiescence_nodes.fetch_add(1, std::memory_order_relaxed);
  }

  if (ply > entry_ply) {
    if (const auto bound = search_detail::mate_distance_cutoff(alpha, beta, ply)) {
      return *bound;
    }
  }
  if (search_detail::drawn_position(board, stm)) {
    return 0;
  }
  const auto& sparams = search_params();

  // The tactical extension has its own ply budget. Keep the absolute ply
  // for mate scores, transposition table entries, and selective depth.
  const auto mate_score = [ply] { return normalize_mate_score(-MATE_VALUE, ply); };
  const auto static_score = [&] {
    return orient_score(stm, raw_eval ? *raw_eval : evaluator(board, nnue_adapter));
  };
  const int qply = ply - entry_ply;
  const int limit = std::max(0, sparams.quiescence_max_ply);
  const auto checked = [&] {
    return nnue_adapter ? nnue_adapter->in_check(board, stm) : is_check(board, stm);
  };
  if (qply >= limit) {
    if (!checked()) {
      return has_move_outside_check(board, stm) ? static_score() : 0;
    }
    // NNUE requires a position outside check. Search evasions only, with
    // a hard stop for repeated counterchecks. Preserve terminal mates.
    constexpr int kExtraEvasionPlies = 4;
    if (qply - limit >= kExtraEvasionPlies ||
        ply >= MAX_PLY - 1) {
      return has_legal_moves(board, stm) ? 0 : mate_score();
    }
    // This truncated evasion search must not replace a normal qsearch entry.
    tt = nullptr;
  }

  auto store_score = [&](int score, TranspositionFlag flag, const Move& move) {
    if (tt) {
      tt->store(search_detail::tt_key(board), 0, orient_score(stm, score),
                orient_tt_flag(stm, flag), move, ply);
    }
  };

  uint32_t tt_move_code = 0;

  // TT probe: tighten window or return cached cutoff/score
  const auto* prior = qply == 0 ? budget.entry_tt : nullptr;
  if (tt && (!prior || prior->depth >= 0)) {
    TranspositionEntry e;
    bool hit = false;
    if (prior) {
      e = *prior;
      hit = true;
    } else if (search_stats_enabled()) {
      const auto start = std::chrono::steady_clock::now();
      hit = tt->probe(search_detail::tt_key(board), e);
      const auto end = std::chrono::steady_clock::now();
      const std::uint64_t elapsed = static_cast<std::uint64_t>(
          std::chrono::duration_cast<std::chrono::nanoseconds>(end - start)
              .count());
      auto& stats = search_stats();
      stats.tt_probes.fetch_add(1, std::memory_order_relaxed);
      if (hit) {
        stats.tt_hits.fetch_add(1, std::memory_order_relaxed);
      }
      stats.tt_probe_time_ns.fetch_add(elapsed, std::memory_order_relaxed);
    } else {
      hit = tt->probe(search_detail::tt_key(board), e);
    }
    if (hit) {
      if (e.best_move.moving_pc != OccupancyType::empty) {
        tt_move_code = encode_move(
            e.best_move.from, e.best_move.to, e.best_move.moving_pc,
            e.best_move.captured_pc, e.best_move.promo_pc, e.best_move.flags);
      }

      const int tscore =
          orient_score(stm, TranspositionTable::decode_score(e.score, ply));
      if (apply_tt_score(budget.tt_policy, orient_tt_flag(stm, e.flag),
                         tscore, alpha, beta)) {
        if (search_stats_enabled()) {
          search_stats().tt_cutoffs.fetch_add(1, std::memory_order_relaxed);
        }
        return tscore;
      }
    }
  }

  // Track original bounds for final TT flag selection
  const int alpha_origin = alpha;
  const int beta_origin = beta;
  const bool in_check = qply >= limit || checked();
  if (!in_check && !has_move_outside_check(board, stm)) {
    store_score(0, TranspositionFlag::Exact, Move{});
    return 0;
  }
  // While in check, the score comes entirely from searching legal evasions.
  const int stand_pat = in_check ? 0 : static_score();

  if (!in_check) {
    if (stand_pat >= beta) {
      store_score(stand_pat, TranspositionFlag::LowerBound, Move{});
      if (search_stats_enabled()) {
        search_stats().quiescence_stand_pat_cutoffs.fetch_add(
            1, std::memory_order_relaxed);
      }
      return stand_pat;
    }
    alpha = std::max(alpha, stand_pat);
  }

  // Generate candidate moves (all if in check, otherwise noisy only)
  uint16_t move_count = 0;
  MoveList moves;
  if (in_check) {
    move_count = generate_legal_moves(board, stm, moves);
  } else {
    move_count = generate_noisy_moves_outside_check(board, stm, moves);
  }

  // Order captures/promotions for better cutoffs
  RankedMoves ranked_moves(board, moves, move_count, tt_move_code);

  // Hard cap noisy moves per node when not in check to avoid explosion
  if (!in_check && move_count > sparams.quiescence_max_noisy_moves) {
    move_count = static_cast<uint16_t>(sparams.quiescence_max_noisy_moves);
  }

  // An empty noisy move list can still have legal quiet checks.
  if (move_count == 0 && (in_check || sparams.quiescence_max_quiet_checks <= 0)) {
    const int score = in_check ? mate_score() : stand_pat;
    store_score(score, TranspositionFlag::Exact, Move{});
    return score;
  }

  Move best_move{};
  bool has_best = false;
  int best_score = in_check ? -INF : stand_pat;

  auto process_score = [&](const Move& current_move, int score) {
    if (score >= beta) {
      store_score(score, TranspositionFlag::LowerBound, current_move);
      return true;
    }
    if (score > best_score || (in_check && !has_best)) {
      best_score = score;
      best_move = current_move;
      has_best = true;
    }
    alpha = std::max(alpha, score);
    return false;
  };

  for (uint16_t i = 0; i < move_count; ++i) {
    Move move = decode_move(ranked_moves[i]);

    bool losing_exchange = false;
    // Losing the attacker immediately still breaks even when taking
    // an equal or more valuable piece (also true after promotion).
    if (!in_check && move.captured_pc != OccupancyType::empty &&
        piece_material_magnitude(move.moving_pc) >
            piece_material_magnitude(move.captured_pc)) {
      losing_exchange = ranked_moves.capture_see(board, i) < 0;
    }

    if (!in_check) {
      // A checking capture can force mate regardless of material gain.
      const int delta_gain = capture_gain(move);

      if (i >= sparams.quiescence_zero_gain_skip_index && delta_gain == 0) {
        if (search_stats_enabled()) {
          search_stats().quiescence_zero_gain_skips.fetch_add(
              1, std::memory_order_relaxed);
        }
        continue;
      }

      const bool non_promo_pawn_capture =
          (move.moving_pc == OccupancyType::wP ||
           move.moving_pc == OccupancyType::bP) &&
          move.promo_pc == OccupancyType::empty;
      if (non_promo_pawn_capture) {
        const int pawn_value = piece_material_magnitude(move.moving_pc);
        if (delta_gain + sparams.quiescence_delta_margin < pawn_value) {
          if (search_stats_enabled()) {
            search_stats().quiescence_delta_prunes.fetch_add(
                1, std::memory_order_relaxed);
          }
          continue;
        }
      }

      // SEE only examines exchanges on the target square. A sacrifice
      // with check can force mate on a different square.
      if ((losing_exchange ||
           stand_pat + delta_gain + sparams.quiescence_delta_margin <= alpha) &&
          !search_detail::gives_check(board, move)) {
        if (!losing_exchange && search_stats_enabled()) {
          search_stats().quiescence_delta_prunes.fetch_add(
              1, std::memory_order_relaxed);
        }
        continue;
      }
    }

    // Recurse on tactical move
    Undo undo = make_move(board, move);
    if (tt) {
      tt->prefetch(search_detail::tt_key(board));
    }
    if (nnue_adapter) {
      nnue_adapter->push_move(move);
    }

    const auto score = quiescence_impl(board, -beta, -alpha, flip_side(stm),
                                       evaluator, nnue_adapter, nodes, tt,
                                       ply + 1, entry_ply, max_ply, budget);
    undo_move(board, undo);
    if (nnue_adapter) {
      nnue_adapter->pop_move();
    }
    if (!score) {
      return std::nullopt;
    }
    if (process_score(move, -*score)) {
      return -*score;
    }
  }

  // Optional quiet-check extension after noisy moves
  if (!in_check && sparams.quiescence_max_quiet_checks > 0) {
    const int quiet_cap_raw = sparams.quiescence_max_quiet_checks;
    const uint16_t quiet_cap =
        static_cast<uint16_t>(std::min<int>(quiet_cap_raw, kMaxMovementCount));
    if (quiet_cap > 0) {
      std::array<uint32_t, kMaxMovementCount> quiet_checks{};
      // not worth keeping track of quiet moves from before, recompute for now
      const uint16_t quiet_count =
          collect_quiet_checks(board, stm, quiet_checks, quiet_cap);
      for (uint16_t i = 0; i < quiet_count; ++i) {
        Move move = decode_move(quiet_checks[i]);
        Undo undo = make_move(board, move);
        if (nnue_adapter) {
          nnue_adapter->push_move(move);
        }
        const auto score =
            quiescence_impl(board, -beta, -alpha, flip_side(stm), evaluator,
                            nnue_adapter, nodes, tt, ply + 1, entry_ply,
                            max_ply, budget);
        undo_move(board, undo);
        if (nnue_adapter) {
          nnue_adapter->pop_move();
        }
        if (!score) {
          return std::nullopt;
        }
        if (process_score(move, -*score)) {
          return -*score;
        }
      }
    }
  }

  // Final TT store with proper bound flag
  if (tt) {
    const int normalized_best = normalize_mate_score(best_score, ply);
    TranspositionFlag flag = TranspositionFlag::Exact;
    if (normalized_best <= alpha_origin) {
      flag = TranspositionFlag::UpperBound;
    } else if (normalized_best >= beta_origin) {
      flag = TranspositionFlag::LowerBound;
    }
    store_score(normalized_best, flag, best_move);
    return normalized_best;
  }

  return best_score;
}

} // namespace

std::optional<int> search_detail::quiescence_negamax(
    Board& board, int alpha, int beta, SideToMove stm,
    const EvaluatorFn& evaluator, NnueAdapter* nnue_adapter,
    std::uint64_t& nodes, const QuiescenceBudget& budget,
    TranspositionTable* tt, int ply, int* max_ply,
    std::optional<int> raw_eval) {
  return quiescence_impl(board, alpha, beta, stm, evaluator, nnue_adapter, nodes,
                         tt, ply, ply, max_ply, budget, raw_eval);
}

std::optional<int> quiescence(
    Board& board, int alpha, int beta, SideToMove stm,
    const EvaluatorFn& evaluator, NnueAdapter* nnue_adapter,
    std::uint64_t& nodes, const QuiescenceBudget& budget,
    TranspositionTable* tt, int ply, int* max_ply) {
  const auto [lower, upper] = orient_window(stm, alpha, beta);
  const auto score = search_detail::quiescence_negamax(
      board, lower, upper, stm, evaluator, nnue_adapter, nodes, budget, tt, ply,
      max_ply);
  if (!score) {
    return std::nullopt;
  }
  return orient_score(stm, *score);
}

int quiescence(Board& board, int alpha, int beta, SideToMove stm,
               const EvaluatorFn& evaluator, NnueAdapter* nnue_adapter,
               std::uint64_t& nodes, TranspositionTable* tt, int ply,
               int* max_ply) {
  return *quiescence(board, alpha, beta, stm, evaluator, nnue_adapter, nodes,
                     QuiescenceBudget{}, tt, ply, max_ply);
}

} // namespace chess
