"""Measure reliability of internal transposition table moves on fresh openings."""

import json
import os
import sys
import time

import chess.engine
import chess.pgn
import numpy as np
from run import split, work as lab

work = lab.parent / "ttstudy"


def search(mode, rows, depth, label):
    path = work.parent if mode == "release" else work
    if mode == "tactical":
        path = work / "match"
    env = dict(os.environ, TT_STUDY=mode, SKAKS_UCI_LOG=os.devnull)
    cmd = [str(path / "skaks"), "--uci", "--no-polyglot"]
    results = []
    with chess.engine.SimpleEngine.popen_uci(cmd, env=env, cwd=work) as engine:
        engine.configure({"Threads": 1, "Hash": 16})
        for moves in rows:
            board = chess.Board()
            for move in moves:
                board.push_uci(move)
            start = time.monotonic()
            info = engine.analyse(board, chess.engine.Limit(depth=depth), game=object())
            elapsed = time.monotonic() - start
            move = info["pv"][0]
            assert move in board.legal_moves and info["depth"] == depth
            results.append([move.uci(), info["nodes"], round(elapsed * 1000, 3)])
        engine.quit()
    (work / f"{label}_{mode}.json").write_text(json.dumps(results))
    print(label, mode, "nodes", sum(row[1] for row in results), flush=True)
    if mode == "audit":
        (work / "audit.txt").replace(work / f"{label}_audit.txt")
    return results


def profile(label):
    counts = np.zeros((128, 3), dtype=int)
    k, outcomes = np.loadtxt(work / f"{label}_audit.txt", dtype=int).T
    np.add.at(counts, (k, outcomes), 1)
    for i, flag in enumerate(["none", "exact", "lower", "upper"]):
        n = counts[i * 32 : (i + 1) * 32].sum(0)
        print(flag, "no cutoff, TT cutoff, other cutoff", *n, flush=True)
    print("upper tactical below beta", *counts[[98, 99, 102, 103]].sum(0), flush=True)
    return counts


def fit(rows):
    search("audit", rows, 7, "train")
    counts = profile("train")
    # Only demote groups with enough evidence for another move winning
    # the majority of cutoffs. The margin avoids ties in sparse groups.
    keys = [
        k
        for k, (_, first, other) in enumerate(counts)
        if first + other >= 64 and other > first + (first + other) ** 0.5
    ]
    print("demote", keys, flush=True)
    (work / "demote.txt").write_text("".join(f"{k}\n" for k in keys))


def test(rows, modes, label, depth):
    base = search("release", rows, depth, label)
    control = search("audit", rows, depth, label)
    assert [r[:2] for r in control] == [r[:2] for r in base]
    profile(label)
    ref = search("release", rows, depth + 2, label + "_teacher")
    ref = np.array([r[0] for r in ref])
    base_nodes = np.array([r[1] for r in base])
    base_moves = np.array([r[0] for r in base])
    print("reference matches", (base_moves == ref).sum(), flush=True)
    idx = np.random.default_rng(42).integers(0, len(rows), (5000, len(rows)))
    for mode in modes:
        result = search(mode, rows, depth, label)
        moves = np.array([r[0] for r in result])
        nodes = np.array([r[1] for r in result])
        change = nodes[idx].sum(1) / base_nodes[idx].sum(1) - 1
        print(
            mode,
            "delta %",
            round(100 * (nodes.sum() / base_nodes.sum() - 1), 2),
            "interval",
            np.round(100 * np.quantile(change, [0.025, 0.975]), 2),
            "changed",
            (moves != base_moves).sum(),
            "matches",
            (moves == ref).sum(),
            flush=True,
        )


def book(rows, source):
    seen = set()
    for moves in rows:
        board = chess.Board()
        for move in moves:
            board.push_uci(move)
        seen.add(board.board_fen())
    with open(source) as stream, (work / "fresh.pgn").open("w") as out:
        n = 0
        while n < 512:
            game = chess.pgn.read_game(stream)
            if game is None:
                raise ValueError("Too few fresh openings")
            board = game.board()
            for move in list(game.mainline_moves())[:16]:
                board.push(move)
            if board.ply() != 16 or board.board_fen() in seen or board.is_game_over():
                continue
            seen.add(board.board_fen())
            print(game, file=out, end="\n\n")
            n += 1


def judge(rows, binary):
    # Evaluate each child independently from the original player's perspective.
    with chess.engine.SimpleEngine.popen_uci(binary) as engine:
        engine.configure({"Threads": 1, "Hash": 32})
        print(engine.id["name"])
        for label, group in [("screen", rows[368:464]), ("confirm", rows[464:])]:

            def read(mode):
                return json.loads((work / f"{label}_{mode}.json").read_text())

            results = []
            for i, (moves, a, b) in enumerate(
                zip(group, read("release"), read("tactical"), strict=True)
            ):
                if a[0] == b[0]:
                    continue
                board = chess.Board()
                for move in moves:
                    board.push_uci(move)
                scores = []
                for move in (a[0], b[0]):
                    child = board.copy()
                    child.push_uci(move)
                    info = engine.analyse(
                        child, chess.engine.Limit(nodes=150000), game=object()
                    )
                    scores.append(
                        info["score"].pov(board.turn).score(mate_score=100000)
                    )
                results.append([i, a[0], b[0], *scores])
            (work / f"{label}_judge.json").write_text(json.dumps(results))
            diff = np.array([b - a for _, _, _, a, b in results])
            print(
                label,
                len(diff),
                "better/equal/worse",
                sum(diff > 0),
                sum(diff == 0),
                sum(diff < 0),
                "mean cp",
                diff.mean(),
                "median cp",
                np.median(diff),
                "range",
                diff.min(),
                diff.max(),
            )
        engine.quit()


if __name__ == "__main__":
    if sys.argv[1] == "screen":
        split(sys.argv[2], 560, work)
    rows = json.loads((work / "positions.json").read_text())
    if sys.argv[1] == "screen":
        fit(rows[:240])
        test(
            rows[368:464],
            ["upper", "cold", "shallow", "behind", "learned"],
            "screen",
            7,
        )
    elif sys.argv[1] == "book":
        book(rows, sys.argv[2])
    elif sys.argv[1] == "judge":
        judge(rows, sys.argv[2])
    elif sys.argv[1] == "verify":
        for label, group, depth in [
            ("screen", rows[368:464], 7),
            ("confirm", rows[464:], 8),
        ]:
            observed = search("tactical", group, depth, label)
            expected = json.loads((work / f"{label}_learned.json").read_text())
            assert [r[:2] for r in observed] == [r[:2] for r in expected]
    else:
        test(rows[464:], sys.argv[1:], "confirm", 8)
