#pragma once

#include "chess/board.hpp"
#include "chess/defaults.hpp"
#include "chess/evaluator.hpp"
#include "chess/moves.hpp"
#include "chess/nnue_sf.hpp"
#include "chess/transposition_table.hpp"
#include "chess/types.hpp"

#include <optional>

namespace chess {

struct QuiescenceBudget {
  std::uint64_t node_limit = 0;
  bool (*stop_requested)(void* context, std::uint64_t nodes) = nullptr;
  void* context = nullptr;
  TTScorePolicy tt_policy = TTScorePolicy::Tighten;
  // Borrow the caller's probe for qply zero only. A negative depth denotes
  // a miss. Standalone callers leave this null and probe normally.
  const TranspositionEntry* entry_tt = nullptr;
};

namespace search_detail {

// The window and result are side-to-move relative. An optional raw evaluator
// result is White-relative and valid only for the entry position.
[[nodiscard]] std::optional<int> quiescence_negamax(
    Board& board, int alpha, int beta, SideToMove stm,
    const EvaluatorFn& evaluator, NnueAdapter* nnue_adapter,
    std::uint64_t& nodes, const QuiescenceBudget& budget,
    TranspositionTable* tt, int ply, int* max_ply,
    std::optional<int> raw_eval = std::nullopt);

} // namespace search_detail

[[nodiscard]] std::optional<int> quiescence(
    Board& board, int alpha, int beta, SideToMove stm,
    const EvaluatorFn& evaluator, NnueAdapter* nnue_adapter,
    std::uint64_t& nodes, const QuiescenceBudget& budget,
    TranspositionTable* tt = nullptr, int ply = 0, int* max_ply = nullptr);


int quiescence(Board& board, int alpha, int beta, SideToMove stm,
               const EvaluatorFn& evaluator, NnueAdapter* nnue_adapter,
               std::uint64_t& nodes, TranspositionTable* tt = nullptr,
               int ply = 0, int* max_ply = nullptr);
}
