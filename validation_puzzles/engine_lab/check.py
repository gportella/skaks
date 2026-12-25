"""Cross-check exported puzzles and splits. Does not run Skaks."""

from pathlib import Path
from collections import Counter
import csv
import chess.pgn
import json

base = Path(__file__).resolve().parent
folder = base / "expanded"
layouts = set()
groups = {}
with (base.parent / "puzzles.csv").open() as f:
    for row in csv.DictReader(f):
        board = chess.Board(row["FEN"])
        board.push_uci(row["Moves"].split()[0])
        layouts.add(board.board_fen())
for split in ["dev", "test"]:
    data = list(map(json.loads, (folder / f"{split}.jsonl").read_text().splitlines()))
    old = list(map(json.loads, (base / f"{split}.jsonl").read_text().splitlines()))
    assert data[: len(old)] == old
    epds = (folder / f"{split}.epd").read_text().splitlines()
    with (
        (folder / f"{split}.pgn").open() as answers,
        (folder / f"{split}-questions.pgn").open() as questions,
    ):
        for record, line in zip(data, epds, strict=True):
            board = chess.Board()
            ops = board.set_epd(line)
            assert board.is_valid() and board == chess.Board(record["fen"])
            assert ops["id"] == record["id"] and board.board_fen() not in layouts
            layouts.add(board.board_fen())
            assert (
                record["split"] == groups.setdefault(record["opening"], split) == split
            )
            game = chess.pgn.read_game(answers)
            question = chess.pgn.read_game(questions)
            assert game.board() == board == question.board() and not question.variations
            assert not game.errors and not question.errors
            assert ops["id"] in game.headers["Event"] == question.headers["Event"]
            assert ops["bm"] == [game.variation(0).move]
            best = ops["bm"][0].uci()
            assert best != record["played"]
            for engine in ("stockfish", "obsidian", "confirmation"):
                assert record[engine]["pv"][0] == best
                if engine != "obsidian":
                    a, b = record[engine]["scores"]
                    assert a - b >= 75
            scores = record["obsidian"]["children"]
            for alt in (record["played"], record["stockfish"]["runner"]):
                assert scores[best] - scores[alt] >= 50
        assert (
            chess.pgn.read_game(answers) is None
            and chess.pgn.read_game(questions) is None
        )
    print(split, len(data), Counter(x["kind"] for x in data))
print("Opening groups", len(groups))
