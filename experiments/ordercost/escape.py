"""Prioritize escaping a cheaper piece that just moved."""

from pathlib import Path
from experiments.depth import build_trials as trials

trials.work = Path("build/ordercost").resolve()
trials.work.mkdir(exist_ok=True)
helper = """
struct RecentAttack {
  Bitboard squares = 0;
  int attacker = 6;
  RecentAttack(const Board& board, const Move* parent) {
    if (!parent || parent->moving_pc == OccupancyType::empty ||
        parent->promo_pc != OccupancyType::empty) return;
    attacker = (int(parent->moving_pc) - 1) % 6;
    auto sq = parent->to;
    const auto occupied = board.occupancy[to_index(PieceColor::Both)];
    const auto pawn = bit_mask(sq);
    switch (attacker) {
      case 0:
        squares = parent->moving_pc == OccupancyType::wP
          ? ((pawn & NOT_FILE_A) << 7) | ((pawn & NOT_FILE_H) << 9)
          : ((pawn & NOT_FILE_A) >> 9) | ((pawn & NOT_FILE_H) >> 7);
        break;
      case 1: squares = KNIGHT_ATTACKS[sq]; break;
      case 2: squares = bishop_attacks_magic(sq, occupied); break;
      case 3: squares = rook_attacks_magic(sq, occupied); break;
    }
  }
  int bonus(uint32_t m) const {
    if (!(squares & bit_mask(move_from(m))) || (squares & bit_mask(move_to(m)))) return 0;
    int victim = (int(move_piece(m)) - 1) % 6;
    return victim < 5 && victim > attacker && !(victim == 2 && attacker == 1) ? 4096 : 0;
  }
};
"""
changes = [
    ("int quiet_score(", helper + "\nint quiet_score("),
    (
        "  ordered_count_ = prefix;",
        "  ordered_count_ = prefix;\n  const RecentAttack attack(board_, parent);",
    ),
    ("continuation, parent);", "continuation, parent) + attack.bonus(moves[i]);"),
    (
        "move_count_(move_count) {",
        "move_count_(move_count) {\n  const RecentAttack attack(board, parent_move);",
    ),
    (
        "                          continuation_heuristic, parent_move);",
        "                          continuation_heuristic, parent_move) + attack.bonus(m);",
    ),
]
trials.variant("escape", "src/moves.cpp", changes)
trials.variant(
    "light",
    "src/moves.cpp",
    [(old, new.replace("? 4096 :", "? 32 :")) for old, new in changes],
)
