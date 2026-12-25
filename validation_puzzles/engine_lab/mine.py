"""Find critical choices in local PGNs and check them with two UCI engines."""

import argparse
import concurrent.futures
import contextlib
import hashlib
import json
from pathlib import Path
import random
import re
import chess.engine
import chess.pgn


def candidates(paths):
    rows = []
    for path in paths:
        with path.open() as f:
            while game := chess.pgn.read_game(f):
                assert not game.errors
                if game.headers.get("Termination") == "time forfeit":
                    continue
                b = game.board()
                moves = list(game.mainline())
                scores = []
                for node in moves:
                    m = re.search(r"([+-]?\d+\.\d+)/", node.comment)
                    scores.append(round(float(m[1]) * 100) if m else None)
                options = []
                for i, node in enumerate(moves):
                    if i == 16:
                        opening = b.board_fen()
                    if (
                        19 <= i < len(scores) - 1
                        and scores[i - 1] is not None
                        and scores[i + 1] is not None
                    ):
                        swing = scores[i + 1] - scores[i - 1]
                        if (
                            swing >= 55
                            and -280 <= scores[i - 1] <= 160
                            and b.halfmove_clock < 60
                            and not b.is_repetition(2)
                            and b.legal_moves.count() >= 4
                        ):
                            options.append(
                                (
                                    min(swing, 450),
                                    dict(
                                        opening=opening,
                                        source=path.parent.name,
                                        round=game.headers["Round"],
                                        white=game.headers["White"],
                                        black=game.headers["Black"],
                                        ply=i,
                                        fen=b.fen(),
                                        played=node.move.uci(),
                                        swing=swing,
                                    ),
                                )
                            )
                    b.push(node.move)
                if options:
                    rows.extend(o[1] for o in sorted(options, key=lambda x: -x[0])[:3])
    random.Random(3912).shuffle(rows)
    seen = set()
    for row in rows:
        key = chess.Board(row["fen"]).board_fen()
        if key in seen:
            continue
        seen.add(key)
        digest = hashlib.sha256(row["opening"].encode()).digest()
        row["split"] = "test" if digest[0] < 80 else "dev"
        yield row


def assess(engine, b, nodes):
    # Node-limited searches can finish in a partial aspiration retry.
    # Keep only complete, unbounded MultiPV pairs from the same iteration.
    lines = {}
    with engine.analysis(
        b, chess.engine.Limit(nodes=nodes), multipv=2, game=object()
    ) as stream:
        for i in stream:
            if (
                i.get("pv")
                and "score" in i
                and not i.get("lowerbound")
                and not i.get("upperbound")
            ):
                lines.setdefault(i["depth"], {})[i["multipv"]] = i
    depth = max((d for d, v in lines.items() if 1 in v and 2 in v), default=0)
    if not depth:
        return None
    infos = [lines[depth][1], lines[depth][2]]
    scores = [i["score"].pov(b.turn) for i in infos]
    if any(s.is_mate() for s in scores):
        return None
    first, second = [s.score() for s in scores]
    if first - second < (35 if nodes < 20000 else 75) or not -120 <= first <= 350:
        return None
    return dict(
        pv=[m.uci() for m in infos[0]["pv"][:8]],
        runner=infos[1]["pv"][0].uci(),
        scores=[first, second],
        depth=[i["depth"] for i in infos],
    )


def mine(index, rows, args):
    with (
        contextlib.ExitStack() as stack,
        (args.out / f"part{index}.jsonl").open("w") as out,
    ):
        engines = []
        for path in [args.obsidian, args.stockfish]:
            e = stack.enter_context(
                chess.engine.SimpleEngine.popen_uci(str(path.resolve()), timeout=60)
            )
            stack.callback(e.quit)
            e.configure({"Threads": 1, "Hash": 32})
            engines.append(e)
            if index == 0:
                print(e.id, flush=True)
        for n, r in enumerate(rows):
            if n % 25 == 0:
                print(index, n, len(rows), flush=True)
            b = chess.Board(r["fen"])
            probe = assess(engines[1], b, 12000)
            if not probe or probe["pv"][0] == r["played"]:
                continue
            sf = assess(engines[1], b, 120000)
            if not sf or sf["pv"][0] != probe["pv"][0]:
                continue

            def single(board, nodes):
                with engines[0].analysis(
                    board, chess.engine.Limit(nodes=nodes), game=object()
                ) as stream:
                    info = None
                    for i in stream:
                        if (
                            i.get("pv")
                            and "score" in i
                            and not i.get("lowerbound")
                            and not i.get("upperbound")
                        ):
                            info = i
                if not info:
                    return None
                return dict(
                    pv=[m.uci() for m in info["pv"][:8]],
                    score=info["score"].pov(b.turn).score(),
                    depth=info["depth"],
                )

            obs = single(b, 100000)
            if not obs or obs["pv"][0] != sf["pv"][0] or obs["score"] is None:
                continue
            checks = {}
            for u in dict.fromkeys([sf["pv"][0], sf["runner"], r["played"]]):
                child = b.copy()
                child.push_uci(u)
                v = single(child, 40000)
                if v is None or v["score"] is None:
                    break
                checks[u] = v["score"]
            else:
                if (
                    checks[sf["pv"][0]] - max(checks[sf["runner"]], checks[r["played"]])
                    >= 50
                ):
                    obs["children"] = checks
            if "children" not in obs:
                continue
            record = dict(**r, stockfish=sf, obsidian=obs)
            if getattr(args, "confirm", False):
                deep = assess(engines[1], b, 400000)
                if not deep or deep["pv"][0] != sf["pv"][0]:
                    continue
                record["confirmation"] = deep
            print(json.dumps(record), file=out, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--obsidian", type=Path, required=True)
    p.add_argument("--stockfish", type=Path, required=True)
    p.add_argument("--out", type=Path, default=Path("build/puzzle-lab"))
    p.add_argument("paths", type=Path, nargs="+")
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    data = list(candidates(args.paths))
    print(len(data), "candidates", flush=True)
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(mine, i, data[i::3], args) for i in range(3)]
        for job in jobs:
            job.result()
