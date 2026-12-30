// SPDX-License-Identifier: GPL-3.0-or-later
#include "chess/board.hpp"
#include "chess/engine.hpp"
#include "chess/moves.hpp"
#include "chess/nnue_sf.hpp"

#include <algorithm>
#include <gtest/gtest.h>
#include <random>

namespace chess {
namespace {

void ensure_nnue_init() {
  static bool initialized = false;
  if (!initialized) {
    Engine engine;
    engine.init_nnue();
    initialized = true;
  }
}

void verify_incremental_matches_refresh(const Board& board,
                                        const NnueAdapter& adapter) {
  EXPECT_EQ(adapter.in_check(board, board.side_to_move),
            is_check(board, board.side_to_move));
  const int refresh_eval = evaluate_nnue_stockfish(board);
  const int incremental_eval = evaluate_nnue_stockfish_incremental(adapter);
  EXPECT_EQ(incremental_eval, refresh_eval) << "FEN: " << board_to_fen(board);
}

void run_random_walk(Board& board, NnueAdapter& adapter, int depth,
                     std::mt19937& rng) {
  if (depth == 0) {
    return;
  }

  verify_incremental_matches_refresh(board, adapter);

  uint16_t move_count = 0;
  auto moves = generate_legal_moves(board, board.side_to_move, move_count);
  if (move_count == 0) {
    return;
  }

  std::uniform_int_distribution<int> dist(0, static_cast<int>(move_count) - 1);
  const int branches = std::min<int>(move_count, 3);

  for (int i = 0; i < branches; ++i) {
    Move move = decode_move(moves[static_cast<std::size_t>(dist(rng))]);
    Undo undo = make_move(board, move);
    adapter.push_move(move);

    run_random_walk(board, adapter, depth - 1, rng);

    adapter.pop_move();
    undo_move(board, undo);
  }

  verify_incremental_matches_refresh(board, adapter);
}

} // namespace

TEST(NnueAdapterTest, IncrementalMatchesRefreshStartPos) {
  ensure_nnue_init();

  Board board = initial_board("");
  NnueAdapter adapter(board);

  std::mt19937 rng(12345);
  run_random_walk(board, adapter, 4, rng);
}

TEST(NnueAdapterTest, IncrementalMatchesRefreshSpecialMoves) {
  ensure_nnue_init();

  Board board =
      initial_board("r3k2r/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/R3K2R w KQkq f6 0 3");
  NnueAdapter adapter(board);

  std::mt19937 rng(54321);
  run_random_walk(board, adapter, 4, rng);
}

TEST(NnueAdapterTest, ReplayWithoutAdvancingRootBoard) {
  ensure_nnue_init();
  // Replay advances only the adapter. Siblings must not reuse the root's
  // cache key or halfmove clock, even after an undo.
  for (const char* fen : {
           "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 47 30",
           "r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 47 30",
           "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2",
           "1r6/P6k/8/8/8/8/7K/8 w - - 23 30",
           "8/7k/8/8/8/8/p6K/1R6 b - - 23 30"}) {
    Board root = initial_board(fen);
    Board reference = root;
    NnueAdapter replay(root);
    verify_incremental_matches_refresh(root, replay);
    uint16_t count = 0;
    const auto moves = generate_legal_moves(reference, reference.side_to_move, count);
    ASSERT_GT(count, 0);
    for (unsigned i = 0; i < count; ++i) {
      const Move move = decode_move(moves[i]);
      const Undo undo = make_move(reference, move);
      replay.push_move(move);
      if (!is_check(reference, reference.side_to_move)) {
        EXPECT_EQ(evaluate_nnue_stockfish_incremental(replay),
                  evaluate_nnue_stockfish(reference)) << board_to_fen(reference);
      }
      replay.pop_move();
      undo_move(reference, undo);
      verify_incremental_matches_refresh(root, replay);
    }
  }
}

TEST(NnueAdapterTest, IncrementalMatchesRefreshAcrossNullMove) {
  ensure_nnue_init();
  Board board = initial_board("r3k2r/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/R3K2R w KQkq f6 0 3");
  NnueAdapter adapter(board);
  verify_incremental_matches_refresh(board, adapter);

  const UndoNull undo = make_null_move(board);
  adapter.push_null();
  verify_incremental_matches_refresh(board, adapter);

  std::mt19937 rng(54322);
  run_random_walk(board, adapter, 3, rng);

  adapter.pop_null();
  undo_null_move(board, undo);
  verify_incremental_matches_refresh(board, adapter);
}

TEST(NnueAdapterTest, CapturePromotionAndRecaptureMatchFresh) {
  ensure_nnue_init();
  for (auto promo : {OccupancyType::wQ, OccupancyType::wR,
                     OccupancyType::wB, OccupancyType::wN}) {
    Board board = initial_board(
        "3r3r/2bP1k1p/p1P3p1/5q2/3Qp3/8/PP1K1P1P/3RR3 b - - 6 28");
    NnueAdapter adapter(board);
    verify_incremental_matches_refresh(board, adapter);
    // ...Rhe8 dxe8 (promotion) Kxe8. Keep intermediate accumulators lazy.
    for (int from : {63, 51, 53}) {
      uint16_t count = 0;
      const auto moves = generate_legal_moves(board, board.side_to_move, count);
      bool found = false;
      for (uint16_t i = 0; i < count; ++i) {
        const auto m = decode_move(moves[i]);
        if (m.from == from && m.to == 60 &&
            (from != 51 || m.promo_pc == promo)) {
          (void)make_move(board, m);
          adapter.push_move(m);
          found = true;
          break;
        }
      }
      ASSERT_TRUE(found);
    }
    verify_incremental_matches_refresh(board, adapter);
  }
}

TEST(NnueAdapterTest, CollidingSlotsDoNotReuseAnotherPositionsScore) {
  ensure_nnue_init();
  // Both Stockfish 18 evaluation keys index slot 172891 (low 18 bits).
  const auto a = initial_board(
      "8/2k2r2/6nR/1p1p4/nPpP2P1/2P2P2/2bB2K1/4R3 b - - 0 52");
  const auto b = initial_board(
      "2k5/3b4/3p4/1p1Pp3/1P2P1p1/6P1/3K4/5B2 b - - 0 87");
  ASSERT_NE(evaluate_nnue_stockfish(a), evaluate_nnue_stockfish(b));
  NnueAdapter adapter;
  for (const Board* board : {&a, &b, &a}) {
    adapter.reset(*board);
    verify_incremental_matches_refresh(*board, adapter);
    verify_incremental_matches_refresh(*board, adapter);
  }
}

TEST(NnueAdapterTest, RepeatedPositionUsesExactRule50Clock) {
  ensure_nnue_init();
  const auto early = initial_board(
      "q5k1/1Rp2rb1/r1np1npp/3Npp2/2P5/1Q1P2P1/P2NPP1P/2B2RK1 w - - 5 17");
  const auto late = initial_board(
      "q5k1/1Rp2rb1/r1np1npp/3Npp2/2P5/1Q1P2P1/P2NPP1P/2B2RK1 w - - 60 45");
  ASSERT_EQ(early.position_key, late.position_key);
  ASSERT_NE(evaluate_nnue_stockfish(early), evaluate_nnue_stockfish(late));
  NnueAdapter adapter;
  for (const Board* board : {&early, &late, &early}) {
    adapter.reset(*board);
    verify_incremental_matches_refresh(*board, adapter);
    verify_incremental_matches_refresh(*board, adapter);
  }
}

TEST(NnueAdapterTest, CachedBlendTracksEveryHalfmoveForBothSides) {
  ensure_nnue_init();
  NnueAdapter adapter;
  for (const char* fen : {
           "q5k1/1Rp2rb1/r1np1npp/3Npp2/2P5/1Q1P2P1/P2NPP1P/2B2RK1 w - - 0 17",
           "2b2rk1/p2npp1p/1q1p2p1/2p5/3nPP2/R1NP1NPP/1rP2RB1/Q5K1 b - - 0 17"}) {
    auto board = initial_board(fen);
    for (int clock = 0; clock <= 100; ++clock) {
      board.fifty_move_counter = static_cast<decltype(board.fifty_move_counter)>(clock);
      adapter.reset(board);
      verify_incremental_matches_refresh(board, adapter);
    }
  }
}

TEST(NnueAdapterTest, Stockfish18CentipawnsAreWhiteRelative) {
  ensure_nnue_init();
  // Stockfish 18 eval with the bundled networks gives +0.50 for White.
  const auto board = initial_board(
      "q5k1/1Rp2rb1/r1np1npp/3Npp2/2P5/1Q1P2P1/P2NPP1P/2B2RK1 w - - 5 17");
  const auto mirrored = initial_board(
      "2b2rk1/p2npp1p/1q1p2p1/2p5/3nPP2/R1NP1NPP/1rP2RB1/Q5K1 b - - 5 17");
  EXPECT_EQ(evaluate_nnue_stockfish(board), 50);
  EXPECT_EQ(evaluate_nnue_stockfish(mirrored), -50);
  verify_incremental_matches_refresh(board, NnueAdapter(board));
  verify_incremental_matches_refresh(mirrored, NnueAdapter(mirrored));
}

} // namespace chess
