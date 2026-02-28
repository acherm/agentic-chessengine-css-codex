#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from chess_css.match import EngineSpec, elo_confidence_interval, play_match


def read_openings(path: Path | None) -> list[str] | None:
    if path is None:
        return None
    fens = []
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        fens.append(stripped)
    return fens or None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run UCI engine matches and estimate Elo difference")
    parser.add_argument("--engine-a-name", default="Engine-A")
    parser.add_argument("--engine-a-cmd", required=True, help="Quoted command for engine A")
    parser.add_argument("--engine-b-name", default="Engine-B")
    parser.add_argument("--engine-b-cmd", required=True, help="Quoted command for engine B")
    parser.add_argument("--games", type=int, default=20)
    parser.add_argument("--time-ms", type=int, default=100)
    parser.add_argument("--max-plies", type=int, default=300)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--openings", type=Path, default=None, help="Optional file with one FEN per line")
    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    openings = read_openings(args.openings)

    stats = play_match(
        EngineSpec(name=args.engine_a_name, cmd=args.engine_a_cmd),
        EngineSpec(name=args.engine_b_name, cmd=args.engine_b_cmd),
        games=args.games,
        time_ms=args.time_ms,
        max_plies=args.max_plies,
        seed=args.seed,
        openings=openings,
    )

    low, high = elo_confidence_interval(stats.score_rate, stats.games)

    print(f"A vs B games: {stats.games}")
    print(f"A results: {stats.wins}W {stats.draws}D {stats.losses}L")
    print(f"A score: {stats.score:.1f}/{stats.games} ({stats.score_rate:.3f})")
    print(f"Estimated Elo(A-B): {stats.elo_diff:+.1f}")
    print(f"95% confidence interval: [{low:+.1f}, {high:+.1f}]")


if __name__ == "__main__":
    main()
