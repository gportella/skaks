#include "chess/syzygy.hpp"

#include "chess/board_arithmetic.hpp"
#include "chess/defaults.hpp"
#include "chess/types.hpp"

#include <cstdlib>
#include <filesystem>
#include <string>
#include <tbprobe.h>

namespace chess::syzygy {

namespace {

bool g_initialized = false;
bool g_available = false;
int g_max_pieces = 0;
std::string g_path;

Bitboard piece_bb(const Board& board, Piece piece) {
  return board.pieces_bb[static_cast<std::size_t>(piece)];
}

int total_pieces(const Board& board) {
  const Bitboard occ =
      board.occupancy[static_cast<std::size_t>(PieceColor::Both)];
  return popcount_bitboard(occ);
}

bool can_probe(const Board& board) {
  if (!g_available) {
    return false;
  }
  if (board.castling_rights != CastlingRights::NoCastling) {
    return false;
  }
  return total_pieces(board) <= g_max_pieces;
}

OccupancyType promo_from_tb(int promo, SideToMove stm) {
  if (promo == TB_PROMOTES_QUEEN) {
    return (stm == SideToMove::White) ? OccupancyType::wQ : OccupancyType::bQ;
  }
  if (promo == TB_PROMOTES_ROOK) {
    return (stm == SideToMove::White) ? OccupancyType::wR : OccupancyType::bR;
  }
  if (promo == TB_PROMOTES_BISHOP) {
    return (stm == SideToMove::White) ? OccupancyType::wB : OccupancyType::bB;
  }
  if (promo == TB_PROMOTES_KNIGHT) {
    return (stm == SideToMove::White) ? OccupancyType::wN : OccupancyType::bN;
  }
  return OccupancyType::empty;
}

int wdl_to_score(unsigned wdl) {
  switch (wdl) {
  case TB_WIN:
    return MATE_SCORE - 1;
  case TB_LOSS:
    return -MATE_SCORE + 1;
  case TB_DRAW:
  case TB_BLESSED_LOSS:
  case TB_CURSED_WIN:
  default:
    return 0;
  }
}

} // namespace

bool init(std::string_view path) {
  g_initialized = true;
  g_available = false;
  g_max_pieces = 0;
  g_path.assign(path.begin(), path.end());

  if (g_path.empty()) {
    return false;
  }

  if (!tb_init(g_path.c_str())) {
    g_available = false;
    g_max_pieces = 0;
    return false;
  }

  g_max_pieces = static_cast<int>(TB_LARGEST);
  g_available = g_max_pieces > 0;
  return g_available;
}

void init_from_env() {
  const char* env = std::getenv("SKAKS_SYZYGY_PATH");
  if (!env || *env == '\0') {
    const char* home = std::getenv("HOME");
    if (!home || *home == '\0') {
      return;
    }
    std::filesystem::path base =
        std::filesystem::path(home) / ".local" / "share" / "skaks";
    std::filesystem::path wdl = base / "Syzygy345WDL";
    std::filesystem::path dtz = base / "Syzygy345DTZ";
    if (std::filesystem::exists(wdl) && std::filesystem::exists(dtz)) {
      const std::string combined = wdl.string() + ":" + dtz.string();
      init(combined);
    }
    return;
  }
  init(env);
}

void free() {
  if (!g_initialized) {
    return;
  }
  tb_free();
  g_initialized = false;
  g_available = false;
  g_max_pieces = 0;
}

bool available() {
  return g_available;
}

int max_pieces() {
  return g_max_pieces;
}

std::string_view path() {
  return g_path;
}

ProbeResult probe_wdl(const Board& board) {
  ProbeResult result{};
  result.available = board.fifty_move_counter == 0 && can_probe(board);
  if (!result.available) {
    return result;
  }

  const Bitboard white =
      board.occupancy[static_cast<std::size_t>(PieceColor::White)];
  const Bitboard black =
      board.occupancy[static_cast<std::size_t>(PieceColor::Black)];
  const Bitboard kings = piece_bb(board, Piece::wK) | piece_bb(board, Piece::bK);
  const Bitboard queens =
      piece_bb(board, Piece::wQ) | piece_bb(board, Piece::bQ);
  const Bitboard rooks = piece_bb(board, Piece::wR) | piece_bb(board, Piece::bR);
  const Bitboard bishops =
      piece_bb(board, Piece::wB) | piece_bb(board, Piece::bB);
  const Bitboard knights =
      piece_bb(board, Piece::wN) | piece_bb(board, Piece::bN);
  const Bitboard pawns = piece_bb(board, Piece::wP) | piece_bb(board, Piece::bP);
  const unsigned ep =
      (board.en_passant >= 0) ? static_cast<unsigned>(board.en_passant) : 0u;
  const bool turn = (board.side_to_move == SideToMove::White);

  const unsigned wdl =
      tb_probe_wdl(white, black, kings, queens, rooks, bishops, knights, pawns,
                   static_cast<unsigned>(board.fifty_move_counter), 0, ep, turn);
  if (wdl == TB_RESULT_FAILED) {
    result.available = false;
    return result;
  }

  result.wdl = static_cast<int>(wdl);
  result.score = wdl_to_score(wdl);
  return result;
}

namespace {

ProbeResult probe_root(const Board& board, bool dtz) {
  // WDL alone cannot tell whether there is time left to convert a win.
  const int clock = board.fifty_move_counter;
  if (clock < 0 || clock >= 100 || (!dtz && clock != 0)) {
    return {};
  }
  ProbeResult result{};
  result.available = can_probe(board);
  if (!result.available) {
    return result;
  }

  const Bitboard white =
      board.occupancy[static_cast<std::size_t>(PieceColor::White)];
  const Bitboard black =
      board.occupancy[static_cast<std::size_t>(PieceColor::Black)];
  const Bitboard kings = piece_bb(board, Piece::wK) | piece_bb(board, Piece::bK);
  const Bitboard queens =
      piece_bb(board, Piece::wQ) | piece_bb(board, Piece::bQ);
  const Bitboard rooks = piece_bb(board, Piece::wR) | piece_bb(board, Piece::bR);
  const Bitboard bishops =
      piece_bb(board, Piece::wB) | piece_bb(board, Piece::bB);
  const Bitboard knights =
      piece_bb(board, Piece::wN) | piece_bb(board, Piece::bN);
  const Bitboard pawns = piece_bb(board, Piece::wP) | piece_bb(board, Piece::bP);
  const unsigned ep =
      (board.en_passant >= 0) ? static_cast<unsigned>(board.en_passant) : 0u;
  const bool turn = (board.side_to_move == SideToMove::White);

  TbRootMoves moves{};
  // We play the first top-ranked move directly. Use Fathom's repetition
  // mode to favor progress instead of tying all guaranteed wins.
  const int ok = dtz
      ? tb_probe_root_dtz(white, black, kings, queens, rooks, bishops, knights,
                          pawns, static_cast<unsigned>(clock), 0, ep, turn,
                          /*hasRepeated=*/true, /*useRule50=*/true, &moves)
      : tb_probe_root_wdl(white, black, kings, queens, rooks, bishops, knights,
                          pawns, 0, 0, ep, turn, /*useRule50=*/true, &moves);
  if (!ok || moves.size == 0) {
    return {};
  }

  const TbRootMove* best = &moves.moves[0];
  for (unsigned i = 1; i < moves.size; ++i) {
    if (moves.moves[i].tbRank > best->tbRank) {
      best = &moves.moves[i];
    }
  }

  const int from = TB_MOVE_FROM(best->move);
  const int to = TB_MOVE_TO(best->move);
  const int promo = TB_MOVE_PROMOTES(best->move);

  const auto promotion = promo_from_tb(promo, board.side_to_move);
  MoveList legal;
  const auto count = generate_legal_moves(board, board.side_to_move, legal);
  for (unsigned i = 0; i < count; ++i) {
    const auto move = decode_move(legal[i]);
    if (move.from != from || move.to != to || move.promo_pc != promotion) {
      continue;
    }
    // Fathom's root_probe_dtz and root_probe_wdl use +/-900 as the
    // rule-50 boundary. tbScore is a display value, not a WDL code.
    const int rank = best->tbRank;
    if (rank >= 900) {
      result.wdl = TB_WIN;
    } else if (rank <= -900) {
      result.wdl = TB_LOSS;
    } else {
      result.wdl = rank > 0 ? TB_CURSED_WIN : rank < 0 ? TB_BLESSED_LOSS : TB_DRAW;
    }
    result.score = wdl_to_score(static_cast<unsigned>(result.wdl));
    result.best_move = move;
    return result;
  }
  return {};
}

} // namespace

ProbeResult probe_root_wdl(const Board& board) {
  return probe_root(board, false);
}

ProbeResult probe_root_dtz(const Board& board) {
  return probe_root(board, true);
}

} // namespace chess::syzygy
