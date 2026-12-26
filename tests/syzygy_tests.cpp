#include "chess/board.hpp"
#include "chess/defaults.hpp"
#include "chess/syzygy.hpp"
#include "chess/search.hpp"

#include <cstdlib>

#include <gtest/gtest.h>

namespace chess::tests {

/**
 * @brief Probing should be unavailable if Syzygy is not initialized.
 */
TEST(SyzygyTests, ProbeWdlUnavailableWhenDisabled) {
  syzygy::free();
  syzygy::init("");

  Board board = initial_board(kStartFEN);
  const auto result = syzygy::probe_wdl(board);
  EXPECT_FALSE(result.available);
}

/**
 * @brief Empty path initialization should disable Syzygy probing.
 */
TEST(SyzygyTests, InitEmptyPathDisables) {
  syzygy::free();
  const bool ok = syzygy::init("");
  EXPECT_FALSE(ok);
  EXPECT_FALSE(syzygy::available());
  EXPECT_TRUE(syzygy::path().empty());
  syzygy::free();
}

// Set SKAKS_TEST_SYZYGY to a directory with KQvK.rtbw and KQvK.rtbz.
class QueenTablebase : public ::testing::Test {
protected:
  void SetUp() override {
    const char* path = std::getenv("SKAKS_TEST_SYZYGY");
    if (!path || !*path) {
      GTEST_SKIP() << "KQvK fixtures unavailable";
    }
    ASSERT_TRUE(syzygy::init(path));
  }

  void TearDown() override { syzygy::free(); }

  SearchResult search(Board& board, MoveHistory* history = nullptr) {
    SearchParameters params{};
    params.depth = 2;
    return search_position(board, board.side_to_move, params,
                           [](const Board&, NnueAdapter*) { return 0; }, history);
  }
};

TEST_F(QueenTablebase, OnyxEndingPromotesImmediatelyWithNonzeroClock) {
  auto board = initial_board("8/8/3K4/8/8/5k2/7p/8 b - - 1 120");
  if (!syzygy::probe_root_dtz(board).available) {
    GTEST_SKIP() << "KPvK and promotion tables unavailable";
  }
  const auto result = search(board);
  ASSERT_TRUE(result.from_syzygy);
  EXPECT_EQ(result.best_move.from, 15);
  EXPECT_EQ(result.best_move.to, 7);
  EXPECT_EQ(result.best_move.promo_pc, OccupancyType::bQ);
  EXPECT_EQ(result.nodes, 0u);
}

TEST_F(QueenTablebase, Rule50LimitsWinsAndWdlFallback) {
  auto board = initial_board("7k/8/8/8/8/8/2Q5/K7 w - - 0 50");
  EXPECT_GT(syzygy::probe_root_wdl(board).score, 0);
  board.fifty_move_counter = 7;
  EXPECT_FALSE(syzygy::probe_wdl(board).available);
  EXPECT_FALSE(syzygy::probe_root_wdl(board).available);
  EXPECT_GT(syzygy::probe_root_dtz(board).score, 0);
  board.fifty_move_counter = 99;
  const auto draw = search(board);
  EXPECT_TRUE(draw.from_syzygy);
  EXPECT_EQ(draw.score, 0);
  board.fifty_move_counter = 100;
  EXPECT_FALSE(syzygy::probe_root_dtz(board).available);
}

TEST_F(QueenTablebase, MateOnLastPlyForEitherColor) {
  for (auto fen : {"7k/8/5KQ1/8/8/8/8/8 w - - 99 50",
                   "8/8/8/8/8/5kq1/8/7K b - - 99 50"}) {
    auto board = initial_board(fen);
    const auto result = search(board);
    ASSERT_TRUE(result.from_syzygy);
    const bool white = board.side_to_move == SideToMove::White;
    EXPECT_GT(white ? result.score : -result.score, 0);
    ASSERT_EQ(result.principal_variation.size(), 1u);
    EXPECT_EQ(result.principal_variation.front().to, white ? 54 : 14);
  }
}

TEST_F(QueenTablebase, RepetitionTakesPriority) {
  auto board = initial_board("7k/8/8/8/8/8/2Q5/K7 w - - 8 50");
  MoveHistory history{};
  history.ply_count = 9;
  history.key_history[0] = history.key_history[4] = board.position_key;
  EXPECT_EQ(search(board, &history).outcome,
            SearchResult::Outcome::DrawByRepetition);
}

TEST_F(QueenTablebase, CapturingRookLeavesBlackLosing) {
  auto board = initial_board("7k/8/8/8/8/8/r1Q5/K7 w - - 0 50");
  const auto result = search(board);
  EXPECT_GT(result.score, 0);
  EXPECT_EQ(result.best_move.to, 8);
}

} // namespace chess::tests
