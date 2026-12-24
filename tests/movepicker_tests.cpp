#include "chess/board.hpp"
#include "chess/defaults.hpp"
#include "chess/exchange.hpp"
#include "chess/move_ordering.hpp"
#include "chess/move_picker.hpp"
#include "chess/moves.hpp"
#include "chess/transposition_table.hpp"
#include "chess/types_io.hpp"

#include <gtest/gtest.h>

TEST(MovePickerTests, InitializesFromBoard) {
  auto board = chess::initial_board(chess::kStartFEN);
  using namespace chess;

  TranspositionTable tt;
  TranspositionEntry tt_entry;
  Move sample_move =
      Move{to_index(Square::E2), to_index(Square::E4), OccupancyType::wP,
           OccupancyType::empty, OccupancyType::empty, kFlagDoublePush};
  tt.store(board.position_key, 5, 10, TranspositionFlag::Exact, sample_move, 0);

  auto result = tt.probe(board.position_key, tt_entry);
  if (result) {
    EXPECT_EQ(tt_entry.best_move.from, sample_move.from);
    EXPECT_EQ(tt_entry.best_move.to, sample_move.to);
    EXPECT_EQ(tt_entry.best_move.moving_pc, sample_move.moving_pc);
  } else {
    FAIL() << "Transposition table entry not found";
  }

  chess::MovePicker picker(board, chess::SideToMove::White, &tt_entry.best_move,
                           nullptr, nullptr, 0, 0, nullptr, nullptr, false);

  chess::Move next_move = picker.nextMove();
  EXPECT_EQ(next_move.from, sample_move.from);
  EXPECT_EQ(next_move.to, sample_move.to);
  EXPECT_EQ(next_move.moving_pc, sample_move.moving_pc);
}

TEST(MovePickerTests, OrdersRemainingMovesOnceAfterLegalTTMove) {
  using namespace chess;
  const auto board = initial_board("4k3/8/8/3p1p2/4P3/8/8/4K3 w - - 0 1");
  MoveList expected;
  const auto count = generate_legal_moves(board, board.side_to_move, expected);
  ASSERT_GT(count, 2);
  const auto code = expected[count - 1];
  const auto tt = decode_move(code);
  sort_moves(board, expected, count, code);
  MovePicker picker(board, board.side_to_move, &tt, nullptr, nullptr, 0, 0,
                    nullptr, nullptr, false);
  ASSERT_EQ(picker.size(), count);
  for (uint16_t i = 0; i < count; ++i) {
    EXPECT_EQ(picker[i], expected[i]);
  }
}

TEST(MovePickerTests, IgnoresStaleAndExcludedTTMoves) {
  using namespace chess;
  const auto board = initial_board(kStartFEN);
  MoveList moves;
  const auto count = generate_legal_moves(board, board.side_to_move, moves);
  ASSERT_GT(count, 0);
  auto tt = decode_move(moves[0]);
  MovePicker picker(board, board.side_to_move, &tt, nullptr, nullptr, 0, 0,
                    nullptr, nullptr, false);
  picker.exclude([&](uint32_t code) { return code == moves[0]; });
  EXPECT_EQ(picker.tt_code(), 0u);
  EXPECT_EQ(picker.size(), count - 1);
  for (uint16_t i = 0; i < picker.size(); ++i) {
    EXPECT_NE(picker[i], moves[0]);
  }

  tt.to = tt.from;
  MovePicker stale(board, board.side_to_move, &tt, nullptr, nullptr, 0, 0,
                   nullptr, nullptr, false);
  EXPECT_EQ(stale.tt_code(), 0u);
  EXPECT_EQ(stale.size(), count);
}

TEST(MovePickerTests, ValidatesTTAgainstLegalMovesIncludingPinsAndSpecialMoves) {
  using namespace chess;
  for (const auto fen : {
           "r3k2r/1P6/8/8/8/8/6p1/R3K2R w KQkq - 0 1",
           "r3k2r/1P6/8/8/8/8/6p1/R3K2R b KQkq - 0 1",
           "k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
           "4k3/8/8/3pP3/4K3/8/8/8 w - d6 0 1",
           "5k2/8/8/8/8/8/4R3/K3r3 w - - 0 1",
           "k3r3/8/8/8/1b6/8/8/4K3 w - - 0 1"}) {
    SCOPED_TRACE(fen);
    const auto board = initial_board(fen);
    const auto stm = board.side_to_move;
    MoveList legal;
    const auto count = generate_legal_moves(board, stm, legal);
    uint16_t n = 0;
    const auto pseudo = generate_all_moves(board, stm, n);
    for (uint16_t i = 0; i < n; ++i) {
      auto tt = decode_move(pseudo[i]);
      const auto end = legal.begin() + count;
      const bool valid = std::find(legal.begin(), end, pseudo[i]) != end;
      MovePicker picker(board, stm, &tt, nullptr, nullptr, 0, 0, nullptr,
                        nullptr, is_check(board, stm));
      EXPECT_EQ(picker.tt_code(), valid ? pseudo[i] : 0u);
      if (valid) {
        EXPECT_EQ(picker[0], pseudo[i]);
      }
      EXPECT_EQ(picker.size(), count);
    }
  }
}

TEST(MovePickerTests, RejectsBlockedDoublePushAndMismatchedCapture) {
  using namespace chess;
  const auto b = initial_board("4k3/8/8/8/8/4N3/4P3/4K3 w - - 0 1");
  for (auto move : {Move{12, 28, OccupancyType::wP, OccupancyType::empty,
                          OccupancyType::empty, kFlagDoublePush},
                    Move{20, 35, OccupancyType::wN, OccupancyType::bQ,
                          OccupancyType::empty, 0}}) {
    MovePicker picker(b, b.side_to_move, &move, nullptr, nullptr, 0, 0,
                      nullptr, nullptr, false);
    EXPECT_EQ(picker.tt_code(), 0u);
  }
}

TEST(MovePickerTests, StagesYieldEveryLegalMoveExactlyOnce) {
  using namespace chess;
  for (const auto fen : {
           "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
           "r3k2r/1P6/8/8/8/8/6p1/R3K2R w KQkq - 0 1",
           "k3r3/8/8/3pP3/8/8/8/4K3 w - d6 0 1",
           "4k3/8/8/3p1p2/4P3/8/8/4K3 w - - 0 1",
           "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
           "k3r3/8/8/8/1b6/8/8/4K3 w - - 0 1"}) {
    SCOPED_TRACE(fen);
    const auto board = initial_board(fen);
    const auto stm = board.side_to_move;
    MoveList expected, actual;
    const auto count = generate_legal_moves(board, stm, expected);
    MovePicker picker(board, stm, nullptr, nullptr, nullptr, 0, 0, nullptr,
                      nullptr, is_check(board, stm));
    for (uint16_t i = 0; i < count; ++i) {
      ASSERT_TRUE(picker.has_move(i));
      actual[i] = picker[i];
    }
    EXPECT_FALSE(picker.has_move(count));
    std::sort(expected.begin(), expected.begin() + count);
    std::sort(actual.begin(), actual.begin() + count);
    EXPECT_TRUE(std::equal(expected.begin(), expected.begin() + count,
                           actual.begin()));
  }
}

TEST(MovePickerTests, LoneCaptureKeepsItsScoreWhenQuietsAreAdded) {
  using namespace chess;
  for (const auto fen : {
           "6k1/8/8/3p4/4P3/8/8/4K3 w - - 0 1",   // Free pawn
           "6k1/8/2p5/3p4/4P3/8/8/4K3 w - - 0 1", // Equal trade
           "6k1/8/2p5/3p4/4Q3/8/8/4K3 w - - 0 1"  // Losing trade
       }) {
    SCOPED_TRACE(fen);
    const auto board = initial_board(fen);
    MovePicker picker(board, board.side_to_move, nullptr, nullptr, nullptr,
                      0, 0, nullptr, nullptr, false);
    MoveList moves;
    const auto count = generate_legal_moves(board, board.side_to_move, moves);
    sort_moves(board, moves, count, 0);
    int captures = 0;
    for (uint16_t i = 0; i < count; ++i) {
      const auto code = picker[i];
      if (!move_captured(code)) {
        continue;
      }
      ++captures;
      EXPECT_EQ(code, moves[i]);
      const auto see = static_exchange_eval(board, decode_move(code));
      EXPECT_EQ(i == 0, see >= 0);
      EXPECT_EQ(picker.capture_see(i), see);
      EXPECT_EQ(picker.size(), count);
      EXPECT_EQ(picker[i], code);
      EXPECT_EQ(picker.capture_see(i), see);
    }
    EXPECT_EQ(captures, 1);
  }
}
