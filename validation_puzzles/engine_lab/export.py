"""Write the reviewed positions as EPD, annotated study PGN and evidence."""

import argparse
import json
from pathlib import Path
import chess.pgn
from collections import Counter

dest = Path(__file__).resolve().parent
parser = argparse.ArgumentParser()
parser.add_argument(
    "--expanded",
    action="store_true",
    help="Include the original puzzles and verified expansion batches",
)
args = parser.parse_args()
if args.expanded:
    src = dest.parents[1] / "build/puzzle-scale"
    paths = sorted(src.glob("done*.jsonl"))
    assert paths
    rows = [
        json.loads(line)
        for part in ("dev", "test")
        for line in (dest / f"{part}.jsonl").read_text().splitlines()
    ]
    dest = dest / "expanded"
    dest.mkdir(exist_ok=True)
else:
    src = dest.parents[1] / "build/puzzle-lab"
    paths = [src / f"verified{part}.jsonl" for part in range(3)]
    rows = []
rows.extend(
    json.loads(line) for path in paths for line in path.read_text().splitlines()
)
if not args.expanded:
    rows.sort(key=lambda r: r["fen"])
seen = set()
groups = {}
for r in rows:
    b = chess.Board(r["fen"])
    assert b.is_valid() and b.board_fen() not in seen
    seen.add(b.board_fen())
    assert groups.setdefault(r["opening"], r["split"]) == r["split"]
    sf, obs = r["stockfish"], r["obsidian"]
    best = sf["pv"][0]
    assert best == obs["pv"][0] and best not in (sf["runner"], r["played"])
    assert sf["depth"][0] == sf["depth"][1] and sf["scores"][0] - sf["scores"][1] >= 75
    for alt in (sf["runner"], r["played"]):
        assert obs["children"][best] - obs["children"][alt] >= 50
    deep = r["confirmation"]
    assert deep["pv"][0] == best and deep["scores"][0] - deep["scores"][1] >= 75
    assert deep["depth"][0] == deep["depth"][1]
    for line in (sf["pv"], obs["pv"], deep["pv"]):
        pos = b.copy()
        for u in line:
            pos.push_uci(u)
    move = b.parse_uci(best)
    r["kind"] = (
        "check"
        if b.gives_check(move)
        else "capture"
        if b.is_capture(move)
        else "promotion"
        if move.promotion
        else "quiet"
    )
for split in ("dev", "test"):
    selected = [r for r in rows if r["split"] == split]
    assert selected
    print(split, len(selected), Counter(r["kind"] for r in selected))
    with (
        (dest / f"{split}.epd").open("w") as epd,
        (dest / f"{split}.pgn").open("w") as pgn,
        (dest / f"{split}-questions.pgn").open("w") as questions,
        (dest / f"{split}.jsonl").open("w") as evidence,
    ):
        for i, r in enumerate(selected, 1):
            ident = f"SK-{split.upper()}-{i:03}"
            assert r.get("id", ident) == ident
            b = chess.Board(r["fen"])
            sf, obs = r["stockfish"], r["obsidian"]
            best = sf["pv"][0]
            print(
                b.epd(
                    bm=[b.parse_uci(best)],
                    id=ident,
                    hmvc=b.halfmove_clock,
                    fmvn=b.fullmove_number,
                ),
                file=epd,
            )
            print(json.dumps({**r, "id": ident}), file=evidence)
            g = chess.pgn.Game()
            g.setup(b)
            g.headers.update(
                Event=f"Skaks {ident}",
                Round=str(i),
                White=r["white"],
                Black=r["black"],
                Site=r["source"],
            )
            g.comment = f"{'White' if b.turn else 'Black'} to move. Find the best move."
            print(g, file=questions, end="\n\n")
            node = g
            for u in r["confirmation"]["pv"]:
                node = node.add_variation(chess.Move.from_uci(u))
            g.variation(
                0
            ).comment = f"Stockfish 19 and Obsidian agree. At 120,000 nodes Stockfish scores the move {sf['scores'][0]:+d} cp for the solver. The continuation is illustrative."
            for u in dict.fromkeys([sf["runner"], r["played"]]):
                a = g.add_variation(b.parse_uci(u))
                a.comment = (
                    ("Played in the game. " if u == r["played"] else "")
                    + (
                        f"Stockfish's second choice at 120,000 nodes, scoring {sf['scores'][1]:+d} cp. "
                        if u == sf["runner"]
                        else ""
                    )
                    + f"Obsidian scores this {obs['children'][best] - obs['children'][u]} cp below the solution."
                )
            print(g, file=pgn, end="\n\n")
    with (dest / f"{split}.pgn").open() as games:
        for row, line in zip(
            selected, (dest / f"{split}.epd").read_text().splitlines(), strict=True
        ):
            game = chess.pgn.read_game(games)
            pos = chess.Board()
            ops = pos.set_epd(line)
            assert not game.errors and pos == game.board() == chess.Board(row["fen"])
            assert ops["bm"] == [game.variation(0).move]
        assert chess.pgn.read_game(games) is None
