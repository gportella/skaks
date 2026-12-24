"""Regression cases for independent child searches in the decision audit."""

import chess

from scripts.replay_decisions import child_depth


def test_replay_matches_root_check_extension():
    board = chess.Board(
        "r1bq1rk1/pp3ppp/2n2n2/2bN2B1/8/P4N2/1P2PPPP/1Q1RKB1R b K - 0 12"
    )
    board.push_uci("d8a5")
    assert child_depth(board, 10) == 10
    assert child_depth(board, 1) == 0
    board.pop()
    board.push_uci("c6d4")
    assert child_depth(board, 10) == 9
