#include "chess/search.hpp"
#include "chess/time_manager.hpp"
#include "chess/types.hpp"

#include <gtest/gtest.h>

namespace chess::detail {
std::uint32_t estimate_moves_to_go(std::uint64_t total_ms,
                                   std::uint64_t increment_ms);
}

namespace {

TEST(TimeManagerTests, MovesToGoRegimesAdjustWithTimeControl) {
  using chess::detail::estimate_moves_to_go;

  EXPECT_EQ(estimate_moves_to_go(3'600'000, 0), 45u);   // Classical
  EXPECT_EQ(estimate_moves_to_go(600'000, 0), 30u);     // Rapid
  EXPECT_EQ(estimate_moves_to_go(180'000, 5'000), 20u); // Blitz (3+5)
  EXPECT_EQ(estimate_moves_to_go(60'000, 0), 30u);
  EXPECT_EQ(estimate_moves_to_go(5'000, 0), 40u);
  EXPECT_EQ(estimate_moves_to_go(5'000, 10), 20u);
}

TEST(TimeManagerTests, SuddenDeathPreservesTimeForTheEnding) {
  chess::TimeManager manager;
  chess::SearchLimits limits{};
  limits.use_time = true;
  limits.black_time_ms = 954; // Skaks's clock at move 70 against Onyx.
  manager.configure(chess::SideToMove::Black, limits);
  const auto saved = manager.hard_limit_ms();
  EXPECT_GT(saved, 0u);
  EXPECT_LE(saved, 30u);
  limits.moves_to_go = 20;
  manager.configure(chess::SideToMove::Black, limits);
  EXPECT_GT(manager.hard_limit_ms(), saved);
}

TEST(TimeManagerTests, BulletUsesTwentyMovesUnlessClockSpecifiesOtherwise) {
  chess::TimeManager manager;
  chess::SearchLimits limits{};
  limits.use_time = true;
  limits.white_time_ms = 500;
  limits.white_increment_ms = 5;
  manager.configure(chess::SideToMove::White, limits);
  const auto soft = manager.soft_limit_ms();
  const auto hard = manager.hard_limit_ms();

  limits.moves_to_go = 20;
  manager.configure(chess::SideToMove::White, limits);
  EXPECT_EQ(manager.soft_limit_ms(), soft);
  EXPECT_EQ(manager.hard_limit_ms(), hard);

  limits.moves_to_go = 12;
  manager.configure(chess::SideToMove::White, limits);
  EXPECT_GT(manager.soft_limit_ms(), soft);
  EXPECT_GT(manager.hard_limit_ms(), hard);
}

TEST(TimeManagerTests, PerMoveBudget) {
  chess::TimeManager manager;
  chess::SearchLimits limits{};
  limits.use_time = true;
  limits.per_move = true;
  limits.move_time_ms = 5000;

  manager.configure(chess::SideToMove::White, limits);
  manager.start();

  EXPECT_TRUE(manager.enabled());
  EXPECT_EQ(manager.hard_limit_ms(), 4950u);
  EXPECT_EQ(manager.soft_limit_ms(), 4450u);
}

TEST(TimeManagerTests, NearbyShortMoveLimitsDoNotCollapseTheBudget) {
  chess::TimeManager manager;
  chess::SearchLimits limits{};
  limits.use_time = true;
  limits.per_move = true;
  limits.move_time_ms = 50;
  manager.configure(chess::SideToMove::White, limits);
  const auto hard_at_50 = manager.hard_limit_ms();

  limits.move_time_ms = 51;
  manager.configure(chess::SideToMove::White, limits);
  EXPECT_GE(manager.hard_limit_ms(), hard_at_50);
  EXPECT_LE(manager.soft_limit_ms(), manager.hard_limit_ms());

  manager.set_complexity_hint(1.5);
  EXPECT_LT(manager.hard_limit_ms(), limits.move_time_ms);
  EXPECT_LE(manager.soft_limit_ms(), manager.hard_limit_ms());
}

TEST(TimeManagerTests, ShortClockReservesTimeAndRetainsASoftBudget) {
  chess::TimeManager manager;
  chess::SearchLimits limits{};
  limits.use_time = true;
  limits.white_increment_ms = 100;
  limits.white_time_ms = 40;
  manager.configure(chess::SideToMove::White, limits);
  manager.set_complexity_hint(1.5);
  EXPECT_LT(manager.hard_limit_ms(), limits.white_time_ms);
  EXPECT_LE(manager.soft_limit_ms(), manager.hard_limit_ms());

  limits.white_time_ms = 500;
  manager.configure(chess::SideToMove::White, limits);
  EXPECT_GE(manager.soft_limit_ms(), 30u);
  EXPECT_LE(manager.soft_limit_ms(), manager.hard_limit_ms());
}

TEST(TimeManagerTests, FixedLimitsAreMonotoneAndIgnorePositionHints) {
  chess::TimeManager manager;
  chess::SearchLimits limits{};
  limits.use_time = limits.per_move = true;
  std::uint64_t previous = 0;
  for (std::uint64_t ms = 1; ms <= 1000; ++ms) {
    limits.move_time_ms = ms;
    manager.configure(chess::SideToMove::Black, limits);
    const auto hard = manager.hard_limit_ms();
    const auto soft = manager.soft_limit_ms();
    manager.set_complexity_hint(1.5);
    EXPECT_EQ(manager.hard_limit_ms(), hard);
    EXPECT_EQ(manager.soft_limit_ms(), soft);
    EXPECT_GE(hard, previous);
    EXPECT_LE(hard, ms);
    EXPECT_LE(soft, hard);
    EXPECT_FALSE(manager.should_start_next(soft, 0, 0, -100, 0.1));
    previous = hard;
  }
}

TEST(TimeManagerTests, GameClockAdaptsOnlyBetweenDepths) {
  chess::TimeManager manager;
  chess::SearchLimits limits{};
  limits.use_time = true;
  limits.black_time_ms = 60000;
  manager.configure(chess::SideToMove::Black, limits);
  const auto hard = manager.hard_limit_ms();
  manager.set_complexity_hint(1.5);
  const auto soft = manager.soft_limit_ms();
  EXPECT_EQ(hard, manager.hard_limit_ms());
  ASSERT_GT(hard, soft);
  // A change of move or a falling score can justify spending the reserve.
  EXPECT_FALSE(manager.should_start_next(soft, 10, 4, 0, 0.8));
  EXPECT_TRUE(manager.should_start_next(soft, 10, 0, 0, 0.8));
  EXPECT_TRUE(manager.should_start_next(soft, 10, 4, -80, 0.8));
  EXPECT_FALSE(manager.should_start_next(hard, 10, 0, -80, 0.1));
  // Stable moves dominating the root search can finish earlier.
  const auto spent = soft * 4 / 5;
  EXPECT_FALSE(manager.should_start_next(spent, 10, 4, 0, 0.8));
  EXPECT_TRUE(manager.should_start_next(spent, 10, 4, 0, 0.3));
  EXPECT_FALSE(manager.should_start_next(spent, hard - spent, 4, 0, 0.3));
}

TEST(TimeManagerTests, ClockBudgetIncludesIncrement) {
  chess::TimeManager manager;
  chess::SearchLimits limits{};
  limits.use_time = true;
  limits.per_move = false;
  limits.white_time_ms = 60000;
  limits.black_time_ms = 60000;
  limits.white_increment_ms = 1000;
  limits.black_increment_ms = 1000;
  limits.moves_to_go = 30;

  manager.configure(chess::SideToMove::White, limits);
  manager.start();

  EXPECT_TRUE(manager.enabled());
  EXPECT_GE(manager.soft_limit_ms(), 2000u);
  EXPECT_LT(manager.hard_limit_ms(), 60000u);
  EXPECT_GE(manager.hard_limit_ms(), manager.soft_limit_ms());
}

TEST(TimeManagerTests, DisabledWhenNoTimeProvided) {
  chess::TimeManager manager;
  chess::SearchLimits limits{};
  limits.use_time = true;
  limits.per_move = false;
  limits.white_time_ms = 0;
  limits.black_time_ms = 0;
  limits.white_increment_ms = 0;
  limits.black_increment_ms = 0;

  manager.configure(chess::SideToMove::Black, limits);
  manager.start();

  EXPECT_FALSE(manager.enabled());
  EXPECT_EQ(manager.soft_limit_ms(), 0u);
  EXPECT_EQ(manager.hard_limit_ms(), 0u);
}

} // namespace
