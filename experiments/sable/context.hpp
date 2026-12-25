#pragma once
#include "chess/board.hpp"
#include "chess/moves.hpp"
#include <array>
#include <bit>
#include <cstdint>

namespace chess::context_lab {
// Single-thread study only. Learn signed quiet-move preferences in compact
// hashed tables keyed by pawn structure and earlier piece destinations.
struct Frame {
  unsigned last{};
  std::array<unsigned, 4> keys{};
};
struct History {
  std::array<Frame, MAX_PLY> stack{};
  std::array<int16_t, 65536> weights{};

  static unsigned piece_to(const Move& m) {
    return 64u * static_cast<unsigned>(m.moving_pc) + m.to;
  }

  void enter(const Board& board, int ply, const Move* parent) {
    if (ply < 0 || ply >= MAX_PLY) return;
    const auto p = static_cast<unsigned>(ply);
    auto& frame = stack[p];
    frame.last = parent ? piece_to(*parent) : 0;
    const auto pawns = board.pieces_bb[static_cast<unsigned>(Piece::wP)] ^
        std::rotl(board.pieces_bb[static_cast<unsigned>(Piece::bP)], 23);
    frame.keys[0] = 1024u + static_cast<unsigned>((pawns * 0x9e3779b97f4a7c15ULL) >> 52);
    for (unsigned j = 1; j <= 3; ++j) {
      const auto offset = 2 * j - 1;
      frame.keys[j] = p >= offset ? stack[p - offset].last : 0;
    }
  }

  static unsigned index(unsigned key, unsigned move) {
    return ((key * 1024u + move) * 2654435761u) >> 16;
  }

  int score(int ply, const Move& move) const {
    if (ply < 0 || ply >= MAX_PLY) return 0;
    const auto& keys = stack[static_cast<unsigned>(ply)].keys;
    int result = 0;
    for (auto k : keys)
      if (k) result += weights[index(k, piece_to(move))];
    return result;
  }

  void learn(int ply, const Move& move, int bonus) {
    if (ply < 0 || ply >= MAX_PLY) return;
    for (auto k : stack[static_cast<unsigned>(ply)].keys) {
      if (!k) continue;
      auto& w = weights[index(k, piece_to(move))];
      w = static_cast<int16_t>(w + bonus - w * std::abs(bonus) / 2048);
    }
  }
};
inline thread_local History history;
} // namespace chess::context_lab
