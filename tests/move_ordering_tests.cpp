#include "chess/board.hpp"
#include "chess/defaults.hpp"
#include "chess/exchange.hpp"
#include "chess/move_ordering.hpp"
#include "chess/moves.hpp"

#include <gtest/gtest.h>

namespace {

chess::Move make_quiet_move(chess::Square from, chess::Square to,
                            chess::OccupancyType piece) {
  chess::Move move{};
  move.from = static_cast<uint16_t>(from);
  move.to = static_cast<uint16_t>(to);
  move.moving_pc = piece;
  move.captured_pc = chess::OccupancyType::empty;
  move.promo_pc = chess::OccupancyType::empty;
  move.flags = chess::kFlagQuiet;
  return move;
}

} // namespace

TEST(MoveOrderingHistory, DecaysAfterThreshold) {
  chess::HistoryTable history;
  const auto move = make_quiet_move(chess::Square::E2, chess::Square::E4,
                                    chess::OccupancyType::wP);

  history.update(move, 750, true);
  const int before_decay = history.score(move);
  ASSERT_GT(before_decay, chess::kHistoryDecayTrigger);

  history.maybe_decay();
  const int after_decay = history.score(move);
  EXPECT_EQ(after_decay, before_decay / chess::kHistoryDecayFactor);
}

TEST(MoveOrderingCounter, StoresQuietRepliesOnly) {
  chess::CounterMoveTable table;
  const auto prev = make_quiet_move(chess::Square::G1, chess::Square::F3,
                                    chess::OccupancyType::wN);
  const auto reply = make_quiet_move(chess::Square::B8, chess::Square::C6,
                                     chess::OccupancyType::bN);

  table.store(prev, reply);
  const uint32_t encoded_reply = table.lookup(prev);
  EXPECT_EQ(encoded_reply,
            chess::encode_move(reply.from, reply.to, reply.moving_pc,
                               reply.captured_pc, reply.promo_pc,
                               reply.flags));

  chess::Move capture = reply;
  capture.captured_pc = chess::OccupancyType::wP;
  capture.flags = 0;
  table.store(prev, capture);
  EXPECT_EQ(table.lookup(prev), encoded_reply);
}

TEST(MoveOrderingSort, BoostsCounterMovePriority) {
  auto board = chess::initial_board(chess::kStartFEN);
  std::array<uint32_t, chess::kMaxMovementCount> moves{};
  moves[0] = chess::encode_move(static_cast<int>(chess::Square::G1),
                                static_cast<int>(chess::Square::F3),
                                chess::OccupancyType::wN,
                                chess::OccupancyType::empty,
                                chess::OccupancyType::empty,
                                chess::kFlagQuiet);
  moves[1] = chess::encode_move(static_cast<int>(chess::Square::B1),
                                static_cast<int>(chess::Square::C3),
                                chess::OccupancyType::wN,
                                chess::OccupancyType::empty,
                                chess::OccupancyType::empty,
                                chess::kFlagQuiet);

  uint16_t move_count = 2;
  chess::sort_moves(board, moves, move_count, 0);
  EXPECT_EQ(moves[0], chess::encode_move(static_cast<int>(chess::Square::G1),
                                         static_cast<int>(chess::Square::F3),
                                         chess::OccupancyType::wN,
                                         chess::OccupancyType::empty,
                                         chess::OccupancyType::empty,
                                         chess::kFlagQuiet));

  moves[0] = chess::encode_move(static_cast<int>(chess::Square::G1),
                                static_cast<int>(chess::Square::F3),
                                chess::OccupancyType::wN,
                                chess::OccupancyType::empty,
                                chess::OccupancyType::empty,
                                chess::kFlagQuiet);
  moves[1] = chess::encode_move(static_cast<int>(chess::Square::B1),
                                static_cast<int>(chess::Square::C3),
                                chess::OccupancyType::wN,
                                chess::OccupancyType::empty,
                                chess::OccupancyType::empty,
                                chess::kFlagQuiet);
  const uint32_t counter = moves[1];
  chess::sort_moves(board, moves, move_count, 0, nullptr, nullptr, 0, counter);
  EXPECT_EQ(moves[0], counter);
}

TEST(RankedMoves, PreservesEagerOrderWhenHistoryChangesAfterFirstMove) {
  auto board = chess::initial_board(chess::kStartFEN);
  uint16_t count = 0;
  const auto moves =
      chess::generate_legal_moves(board, board.side_to_move, count);
  ASSERT_GT(count, 3);

  chess::HistoryTable::Matrix history{};
  const auto preferred_move = moves[count - 2U];
  history[chess::move_from(preferred_move)][chess::move_to(preferred_move)] = 500;
  const auto tt_move = moves[count - 1U];
  auto eager = moves;
  chess::sort_moves(board, eager, count, tt_move, nullptr, &history);
  chess::RankedMoves ranked(board, moves, count, tt_move, nullptr, &history);
  EXPECT_EQ(ranked[0], tt_move);

  history[chess::move_from(moves[0])][chess::move_to(moves[0])] = 1000;
  EXPECT_EQ(ranked[1], preferred_move);
  for (uint16_t i = 2; i < count; ++i) {
    EXPECT_EQ(ranked[i], moves[i - 2U]);
    EXPECT_EQ(ranked[i], eager[i]);
  }
  EXPECT_EQ(ranked[0], tt_move);
}

TEST(RankedMoves, SeeMatchesForRankedAndTranspositionCaptures) {
  const auto board =
      chess::initial_board("6k1/1p6/p7/1B1p4/4P3/8/8/4K3 w - - 0 1");
  uint16_t count = 0;
  const auto moves = chess::generate_all_moves(
      board, board.side_to_move, count, chess::MoveGenType::CapturesOnly);
  ASSERT_EQ(count, 2);

  chess::RankedMoves ranked(board, moves, count, moves[1]);
  EXPECT_EQ(ranked[0], moves[1]);
  EXPECT_EQ(ranked[1], moves[0]);
  for (uint16_t i = 0; i < count; ++i) {
    const auto move = chess::decode_move(ranked[i]);
    EXPECT_EQ(ranked.capture_see(board, i),
              chess::static_exchange_eval(board, move));
  }
}

TEST(MoveOrderingHistory, CutoffRewardsWinnerAndPenalizesSearchedQuiets) {
  using namespace chess;
  MoveOrderingTables tables;
  const auto parent = make_quiet_move(Square::E2, Square::E4, OccupancyType::wP);
  const auto winner = make_quiet_move(Square::E7, Square::E5, OccupancyType::bP);
  const auto failed = make_quiet_move(Square::B8, Square::C6, OccupancyType::bN);
  const std::array failures{encode_move(failed.from, failed.to, failed.moving_pc,
                                      failed.captured_pc, failed.promo_pc, failed.flags)};
  tables.record_cutoff(&parent, winner, 4, failures);
  EXPECT_EQ(tables.history_score(winner), 600);
  EXPECT_EQ(tables.history_score(failed), -600);
  EXPECT_EQ(tables.continuation_score(parent, winner), 600);
  EXPECT_EQ(tables.continuation_score(parent, failed), -600);
  EXPECT_EQ(tables.counter_move(parent), encode_move(
      winner.from, winner.to, winner.moving_pc, winner.captured_pc,
      winner.promo_pc, winner.flags));
  for (int i = 0; i < 1000; ++i) {
    tables.record_cutoff(nullptr, winner, 16, failures);
  }
  EXPECT_LE(tables.history_score(winner), 16384);
  EXPECT_GE(tables.history_score(failed), -16384);
  EXPECT_EQ(tables.continuation_score(parent, winner), 600);
  tables.reset();
  auto capture = winner;
  capture.captured_pc = OccupancyType::wP;
  tables.record_cutoff(&parent, capture, 4, failures);
  EXPECT_EQ(tables.history_score(winner), 0);
  EXPECT_EQ(tables.history_score(failed), -600);
  EXPECT_EQ(tables.counter_move(parent), 0u);
}

TEST(MoveOrderingHistory, NewRootAgesBothSignsButKeepsCounterUntilReset) {
  using namespace chess;
  MoveOrderingTables tables;
  const auto parent = make_quiet_move(Square::E2, Square::E4, OccupancyType::wP);
  const auto winner = make_quiet_move(Square::E7, Square::E5, OccupancyType::bP);
  const auto failed = make_quiet_move(Square::B8, Square::C6, OccupancyType::bN);
  const std::array failures{encode_move(failed.from, failed.to, failed.moving_pc,
                                      failed.captured_pc, failed.promo_pc, failed.flags)};
  tables.record_cutoff(&parent, winner, 5, failures);
  tables.age();
  EXPECT_EQ(tables.history_score(winner), 375);
  EXPECT_EQ(tables.history_score(failed), -375);
  EXPECT_EQ(tables.continuation_score(parent, winner), 375);
  EXPECT_EQ(tables.continuation_score(parent, failed), -375);
  EXPECT_NE(tables.counter_move(parent), 0u);
  tables.reset();
  EXPECT_EQ(tables.counter_move(parent), 0u);
  EXPECT_EQ(tables.history_score(winner), 0);
  EXPECT_EQ(tables.continuation_score(parent, failed), 0);
}
