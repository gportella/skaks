// SPDX-License-Identifier: GPL-3.0-or-later
#include "chess/engine.hpp"

#include "chess/eval_mode.hpp"
#include "chess/moves.hpp"
#include "chess/nnue_sf.hpp"
#include "chess/scoring_rules.hpp"
#include "chess/search_stats.hpp"
#include "chess/time_manager.hpp"
#include "probe.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstddef>
#include <cstdlib>
#include <stdexcept>

namespace chess {

Engine::Engine() : history_{} {
  clear_history();
  tt_.resize_mb(DEFAULT_HASH_MB);
}

SearchResult Engine::search(Board& board, const SearchParameters& params) {
  auto session = create_session(board);
  return session.run(params);
}

void Engine::init_nnue() {
  const char* big_env = std::getenv("SKAKS_NNUE_BIG");
  const char* small_env = std::getenv("SKAKS_NNUE_SMALL");
  const char* big = (big_env && *big_env) ? big_env : "";
  const char* small =
      (small_env && *small_env) ? small_env : "";
  Stockfish::Probe::init(big, small);
}

void Engine::set_evaluation_mode(EvaluationMode mode) {
  evaluation_mode_ = mode;
}

int Engine::evaluate(const Board& board, EvaluationMode mode,
                     NnueAdapter* adapter) const {
  if (mode == EvaluationMode::Stockfish) {
    if (adapter) {
      return evaluate_nnue_stockfish_incremental(*adapter);
    }
    return evaluate_nnue_stockfish(board);
  }
  return evaluate_board(board);
}

void Engine::set_thread_count(int count) {
  count = std::max(count, 1);
  if (thread_count_ != count) {
    workers_.reset();
    thread_count_ = count;
  }
}

Engine::SearchSession Engine::create_session(Board& board) {
  return SearchSession(*this, board);
}

Engine::SearchSession::SearchSession(Engine& engine, Board& board)
    : engine_(&engine), board_(&board) {}

/**
 * @brief Runs a complete search session for the current position.
 *
 * Orchestrates history initialization, evaluator binding, time management,
 * and worker dispatch. Tracks elapsed time and restores game history.
 *
 * Used by:
 * - Engine::search() entry point (CLI/UCI/self-play flows)
 * - Python bindings (via Engine::search)
 * - perf runner (create_session + run)
 *
 * @param params Search parameters and limits to use for this session.
 * @return The search result including best move, nodes searched, and elapsed
 * time.
 */
SearchResult Engine::SearchSession::run(const SearchParameters& params) {
  auto& engine = *engine_;
  auto& board = *board_;
  auto& history = engine.history_;
  auto& tt = engine.tt_;

  if (history.ply_count == 0) {
    engine.reset_history(board);
  } else {
    const auto idx = static_cast<std::size_t>(history.ply_count - 1);
    history.key_history[idx] = board.position_key;
  }

  EvaluatorFn evaluator = [eng_ptr = &engine](const Board& state,
                                              NnueAdapter* adapter) {
    if (search_stats_enabled()) {
      const auto start = std::chrono::steady_clock::now();
      const int score =
          eng_ptr->evaluate(state, eng_ptr->evaluation_mode(), adapter);
      const auto end = std::chrono::steady_clock::now();
      const std::uint64_t elapsed = static_cast<std::uint64_t>(
          std::chrono::duration_cast<std::chrono::nanoseconds>(end - start)
              .count());
      auto& stats = search_stats();
      stats.eval_calls.fetch_add(1, std::memory_order_relaxed);
      stats.eval_time_ns.fetch_add(elapsed, std::memory_order_relaxed);
      return score;
    }
    return eng_ptr->evaluate(state, eng_ptr->evaluation_mode(), adapter);
  };

  const int base_ply = history.ply_count;
  const int repetition_start = history.repetition_start;

  TimeManager time_manager;
  SearchParameters work_params = params;
  if (work_params.limits.use_time) {
    time_manager.configure(board.side_to_move, work_params.limits);
    time_manager.start(work_params.ponder_start);
    if (time_manager.enabled()) {
      work_params.time_manager = &time_manager;
    }
  }

  const auto start = std::chrono::steady_clock::now();
  // The coordinator already supplies a legal move on interruption. A missing
  // move can be a terminal position or an exhausted root exclusion list;
  // searching it again would discard the worker result and repeat the work.
  const int helpers = std::max(engine.thread_count() - 1, 0);
  auto result = engine.workers_.run(board, board.side_to_move, work_params,
                                    evaluator, &history, &tt, repetition_start,
                                    helpers);

  const auto end = std::chrono::steady_clock::now();
  const auto elapsed =
      std::chrono::duration_cast<std::chrono::milliseconds>(end - start).count();
  result.elapsed_ms = static_cast<std::uint64_t>(elapsed);
  history.ply_count = base_ply;
  history.repetition_start = repetition_start;
  return result;
}

void Engine::clear_history() {
  workers_.clear_correction_history();
  history_.key_history.fill(0);
  history_.repetition_counts.fill(0);
  history_.ply_count = 0;
  history_.repetition_start = 0;
}

void Engine::clear_transposition_table() {
  tt_.clear();
}

void Engine::resize_transposition_table_mb(std::size_t megabytes) {
  tt_.resize_mb(megabytes);
}

void Engine::reset_history(const Board& board) {
  history_.key_history.fill(0);
  history_.repetition_counts.fill(0);
  history_.key_history[0] = board.position_key;
  history_.ply_count = 1;
  history_.repetition_start = 0;
}

void Engine::record_position(std::uint64_t key, bool irreversible) {
  // Absolute ply also indexes the search stack and encodes mate distances.
  // Leave a quarter of the buffer for search. Keep more than the entire
  // 75-move window, even if the last irreversible move predates it.
  constexpr int reserve = MAX_PLY / 4;
  static_assert(reserve > 150);
  if (history_.ply_count >= MAX_PLY - reserve) {
    const int drop = history_.ply_count - reserve;
    auto& keys = history_.key_history;
    std::copy_n(keys.begin() + drop, reserve, keys.begin());
    history_.ply_count = reserve;
    history_.repetition_start = std::max(0, history_.repetition_start - drop);
  }
  history_.key_history[static_cast<std::size_t>(history_.ply_count++)] = key;
  if (irreversible) {
    history_.repetition_start = std::max(history_.ply_count - 1, 0);
  }
}

} // namespace chess
