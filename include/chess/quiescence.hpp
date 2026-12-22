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
};

namespace search_detail {

// The recursive search passes a side-to-move window and receives that score.
[[nodiscard]] std::optional<int> quiescence_negamax(
    Board& board, int alpha, int beta, SideToMove stm,
    const EvaluatorFn& evaluator, NnueAdapter* nnue_adapter,
    std::uint64_t& nodes, const QuiescenceBudget& budget,
    TranspositionTable* tt, int ply, int* max_ply);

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
