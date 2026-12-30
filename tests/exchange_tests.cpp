#include "chess/attack_masks.hpp"
#include "chess/board.hpp"
#include "chess/exchange.hpp"
#include "chess/moves.hpp"
#include "chess/types.hpp"
#include "chess/types_io.hpp"

#include <gtest/gtest.h>
#include <string_view>

namespace {

chess::Board parse_board(std::string_view fen) {
  return chess::initial_board(fen);
}

} // namespace

TEST(ExchangeFindSmallestAttacker, PrefersLeastValuableAttacker) {
  const auto board = parse_board("4k3/8/4p3/3P4/5n2/8/4K3/8 b - - 0 1");
  const int target_sq = chess::to_index(chess::Square::D5);

  const auto attacker =
      chess::find_smallest_attacker(board, target_sq, chess::SideToMove::Black);

  ASSERT_TRUE(attacker.has_value());
  EXPECT_EQ(attacker->piece, chess::Piece::bP);
  EXPECT_EQ(attacker->square, chess::to_index(chess::Square::E6));
}

TEST(ExchangeFindSmallestAttacker, ReturnsNulloptWhenNoAttacker) {
  const auto board = parse_board("4k3/8/8/3P4/8/8/4K3/8 b - - 0 1");
  const int target_sq = chess::to_index(chess::Square::D5);

  const auto attacker =
      chess::find_smallest_attacker(board, target_sq, chess::SideToMove::Black);

  EXPECT_FALSE(attacker.has_value());
}

TEST(ExchangeFindSmallestAttacker, FindsKnightAttacker) {
  const auto board = parse_board("4k3/8/8/3P4/5n2/8/4K3/8 b - - 0 1");
  const int target_sq = chess::to_index(chess::Square::D5);

  const auto attacker =
      chess::find_smallest_attacker(board, target_sq, chess::SideToMove::Black);

  ASSERT_TRUE(attacker.has_value());
  EXPECT_EQ(attacker->piece, chess::Piece::bN);
  EXPECT_EQ(attacker->square, chess::to_index(chess::Square::F4));
}

TEST(StaticExchangeEval, ReturnsPositiveGainForSimpleCapture) {
  auto board = parse_board("4k3/8/4p3/3P4/8/8/4K3/8 w - - 0 1");
  const chess::Move capture{
      static_cast<std::uint16_t>(chess::to_index(chess::Square::D5)),
      static_cast<std::uint16_t>(chess::to_index(chess::Square::E6)),
      chess::OccupancyType::wP,
      chess::OccupancyType::bP,
      chess::OccupancyType::empty,
      0};

  const int value = chess::static_exchange_eval(board, capture);

  EXPECT_GT(value, 0);
}

TEST(StaticExchangeEval, ReturnsNegativeWhenCaptureIsLosing) {
  auto board = parse_board("4k3/1p6/p7/1B6/8/8/4K3/8 w - - 0 1");
  const chess::Move capture{
      static_cast<std::uint16_t>(chess::to_index(chess::Square::B5)),
      static_cast<std::uint16_t>(chess::to_index(chess::Square::A6)),
      chess::OccupancyType::wB,
      chess::OccupancyType::bP,
      chess::OccupancyType::empty,
      0};

  const int value = chess::static_exchange_eval(board, capture);

  EXPECT_LT(value, 0);
}

TEST(StaticExchangeEval, AccountsForEnPassantAndTheOpenedFile) {
  const chess::Move ep{
      static_cast<std::uint16_t>(chess::to_index(chess::Square::E5)),
      static_cast<std::uint16_t>(chess::to_index(chess::Square::D6)),
      chess::OccupancyType::wP, chess::OccupancyType::bP,
      chess::OccupancyType::empty, chess::kFlagEnPassant};
  const auto free_pawn = parse_board("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1");
  const auto defended = parse_board("4k3/8/8/3pP3/3r4/8/8/4K3 w - d6 0 1");
  EXPECT_GT(chess::static_exchange_eval(free_pawn, ep), 0);
  EXPECT_EQ(chess::static_exchange_eval(defended, ep), 0);
}

TEST(StaticExchangeEval, SkipsPinnedPawnAndTriesOtherDefenders) {
  const chess::Move capture{
      static_cast<std::uint16_t>(chess::to_index(chess::Square::C4)),
      static_cast<std::uint16_t>(chess::to_index(chess::Square::D5)),
      chess::OccupancyType::wB, chess::OccupancyType::bP,
      chess::OccupancyType::empty, 0};

  // After Bxd5 the e6 pawn cannot leave the e-file, but Nxd5 is legal.
  const auto pinned = parse_board("4k3/8/4p3/3p4/2B5/8/8/4R1K1 w - - 0 1");
  const auto knight = parse_board("4k3/8/4pn2/3p4/2B5/8/8/4R1K1 w - - 0 1");
  EXPECT_EQ(chess::static_exchange_eval(pinned, capture), 100);
  EXPECT_EQ(chess::static_exchange_eval(knight, capture), -230);
}

TEST(StaticExchangeEval, QueenRecaptureUncoversTheCorrectSlider) {
  const chess::Move capture{
      static_cast<std::uint16_t>(chess::to_index(chess::Square::C4)),
      static_cast<std::uint16_t>(chess::to_index(chess::Square::D5)),
      chess::OccupancyType::wQ, chess::OccupancyType::bP,
      chess::OccupancyType::empty, 0};

  // Qxd5 Qxd5 Rxd5 wins the pawn unless the queen uncovered another
  // defender of d5. Exercise both directions of the queen's departure.
  const auto bare = parse_board("7k/8/3q4/3p4/2Q5/8/8/K2R4 w - - 0 1");
  const auto file = parse_board("3r3k/8/3q4/3p4/2Q5/8/8/K2R4 w - - 0 1");
  const auto diagonal = parse_board("6bk/8/4q3/3p4/2Q5/8/8/K2R4 w - - 0 1");
  EXPECT_EQ(chess::static_exchange_eval(bare, capture), 100);
  EXPECT_EQ(chess::static_exchange_eval(file, capture), -400);
  EXPECT_EQ(chess::static_exchange_eval(diagonal, capture), -400);
}

TEST(StaticExchangeEval, AllowsRecaptureAlongPinRay) {
  const chess::Move capture{
      static_cast<std::uint16_t>(chess::to_index(chess::Square::D4)),
      static_cast<std::uint16_t>(chess::to_index(chess::Square::E5)),
      chess::OccupancyType::wQ, chess::OccupancyType::bP,
      chess::OccupancyType::empty, 0};

  // After Qxe5 the e6 rook can play Rxe5 while shielding its king.
  const auto board = parse_board("4k3/8/4r3/4p3/3Q4/8/8/4R1K1 w - - 0 1");
  EXPECT_LT(chess::static_exchange_eval(board, capture), 0);
}

TEST(StaticExchangeEval, RejectsAKingRecaptureOntoADefendedSquare) {
  const chess::Move capture{
      static_cast<std::uint16_t>(chess::to_index(chess::Square::A7)),
      static_cast<std::uint16_t>(chess::to_index(chess::Square::E7)),
      chess::OccupancyType::wQ, chess::OccupancyType::bB,
      chess::OccupancyType::empty, 0};

  const auto defended =
      parse_board("R4r2/Q3bp2/2p1k2p/1pB1p1p1/1P2Pn2/2Pq3P/5PP1/6K1 w - - 6 32");
  const auto undefended =
      parse_board("R4r2/Q3bp2/2p1k2p/1p2p1p1/1P2Pn2/2Pq3P/5PP1/6K1 w - - 6 32");
  EXPECT_EQ(chess::static_exchange_eval(defended, capture), 330);
  EXPECT_EQ(chess::static_exchange_eval(undefended, capture), -570);
}

TEST(StaticExchangeEval, ValuesThePromotedPieceDuringAnExchange) {
  const chess::Move promotion{
      static_cast<std::uint16_t>(chess::to_index(chess::Square::E7)),
      static_cast<std::uint16_t>(chess::to_index(chess::Square::F8)),
      chess::OccupancyType::wP, chess::OccupancyType::bR,
      chess::OccupancyType::wQ, 0};

  const auto free_rook =
      parse_board("k4r2/4P3/8/8/8/8/8/K7 w - - 0 1");
  const auto recapture_by_king =
      parse_board("5rk1/4P3/8/8/8/8/8/K7 w - - 0 1");
  EXPECT_EQ(chess::static_exchange_eval(free_rook, promotion), 1300);
  EXPECT_EQ(chess::static_exchange_eval(recapture_by_king, promotion), 400);
}

TEST(ExchangeFindSmallestAttacker, FindsBishopAttacker) {
  const auto board = parse_board("b3k3/8/8/3P4/8/8/4K3/8 b - - 0 1");
  const int target_sq = chess::to_index(chess::Square::D5);

  const auto attacker =
      chess::find_smallest_attacker(board, target_sq, chess::SideToMove::Black);

  ASSERT_TRUE(attacker.has_value());
  EXPECT_EQ(attacker->piece, chess::Piece::bB);
  EXPECT_EQ(attacker->square, chess::to_index(chess::Square::A8));
}

TEST(ExchangeFindSmallestAttacker, FindsRookAttacker) {
  const auto board = parse_board("3rk3/8/8/3P4/8/8/4K3/8 b - - 0 1");
  const int target_sq = chess::to_index(chess::Square::D5);

  const auto attacker =
      chess::find_smallest_attacker(board, target_sq, chess::SideToMove::Black);

  ASSERT_TRUE(attacker.has_value());
  EXPECT_EQ(attacker->piece, chess::Piece::bR);
  EXPECT_EQ(attacker->square, chess::to_index(chess::Square::D8));
}

TEST(ExchangeFindSmallestAttacker, FindsQueenAttacker) {
  const auto board = parse_board("3qk3/8/8/3P4/8/8/4K3/8 b - - 0 1");
  const int target_sq = chess::to_index(chess::Square::D5);

  const auto attacker =
      chess::find_smallest_attacker(board, target_sq, chess::SideToMove::Black);

  ASSERT_TRUE(attacker.has_value());
  EXPECT_EQ(attacker->piece, chess::Piece::bQ);
  EXPECT_EQ(attacker->square, chess::to_index(chess::Square::D8));
}

TEST(ExchangeFindSmallestAttacker, FindsKingAttacker) {
  const auto board = parse_board("8/8/4k3/3P4/8/8/4K3/8 b - - 0 1");
  const int target_sq = chess::to_index(chess::Square::D5);

  const auto attacker =
      chess::find_smallest_attacker(board, target_sq, chess::SideToMove::Black);

  ASSERT_TRUE(attacker.has_value());
  EXPECT_EQ(attacker->piece, chess::Piece::bK);
  EXPECT_EQ(attacker->square, chess::to_index(chess::Square::E6));
}
