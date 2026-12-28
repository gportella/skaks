"""Write disjoint, 16-ply opening sets for the third Nova milestone."""

import argparse
from pathlib import Path

import chess.pgn


def unique_games(path, seen):
    """Deduplicate transpositions including castling rights and legal en passant."""
    with path.open() as stream:
        while game := chess.pgn.read_game(stream):
            moves = list(game.mainline_moves())[:16]
            if game.errors or len(moves) != 16:
                continue
            if game.board() != chess.Board():
                raise ValueError(f"{path} contains a nonstandard start")
            line = chess.pgn.Game()
            end = line.add_line(moves)
            position = end.board().epd()
            if position not in seen:
                seen.add(position)
                yield line


def save(path, games, count):
    if len(games) != count:
        raise ValueError(f"{path} needs {count} openings, got {len(games)}")
    with path.open("x") as stream:
        for game in games:
            print(game, file=stream, end="\n\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rank", type=Path)
    parser.add_argument("tree", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.mkdir()
    seen = set()
    for _ in unique_games(args.rank / "fresh.pgn", seen):
        pass
    external = list(unique_games(args.rank / "external.pgn", seen))
    fresh = list(unique_games(args.tree / "fresh.pgn", seen))
    # Previous Nova experiments already used the first 48 external openings.
    save(args.output / "set48.pgn", external[48:88], 40)
    save(args.output / "set88.pgn", external[88:128], 40)
    save(args.output / "fresh.pgn", fresh[:80], 80)
    save(args.output / "challenge.pgn", fresh[80:120], 40)
    save(args.output / "external.pgn", fresh[120:152], 32)


if __name__ == "__main__":
    main()
