#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from chess_css.match import EngineSpec, elo_confidence_interval, play_match


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Estimate candidate rating by repeatedly choosing opponents near current estimate"
    )
    parser.add_argument("--candidate-name", default="Candidate")
    parser.add_argument("--candidate-cmd", required=True)
    parser.add_argument("--opponents", type=Path, default=ROOT / "config" / "opponents.json")
    parser.add_argument("--initial-rating", type=float, default=1200.0)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--games-per-round", type=int, default=12)
    parser.add_argument("--time-ms", type=int, default=100)
    parser.add_argument("--max-plies", type=int, default=300)
    parser.add_argument("--seed", type=int, default=7)
    return parser


def load_opponents(path: Path) -> list[EngineSpec]:
    data = json.loads(path.read_text(encoding="utf-8"))
    engines: list[EngineSpec] = []
    for item in data:
        cmd = item["cmd"].replace("{python}", sys.executable)
        engines.append(EngineSpec(name=item["name"], cmd=cmd, rating=float(item["rating"])))
    return engines


def choose_nearest_opponent(opponents: list[EngineSpec], target_rating: float) -> EngineSpec:
    return min(opponents, key=lambda opp: abs((opp.rating or 0.0) - target_rating))


def main() -> None:
    args = build_parser().parse_args()
    opponents = load_opponents(args.opponents)

    candidate = EngineSpec(name=args.candidate_name, cmd=args.candidate_cmd)
    estimate = args.initial_rating

    print(f"Initial rating estimate: {estimate:.1f}")

    for round_idx in range(1, args.rounds + 1):
        opponent = choose_nearest_opponent(opponents, estimate)

        stats = play_match(
            candidate,
            opponent,
            games=args.games_per_round,
            time_ms=args.time_ms,
            max_plies=args.max_plies,
            seed=args.seed + round_idx,
        )

        low, high = elo_confidence_interval(stats.score_rate, stats.games)
        diff = stats.elo_diff
        updated_estimate = (opponent.rating or estimate) + diff

        if math.isinf(updated_estimate) or math.isnan(updated_estimate):
            updated_estimate = estimate

        print(
            f"Round {round_idx}: vs {opponent.name} (rating {opponent.rating:.0f}) -> "
            f"{stats.wins}W/{stats.draws}D/{stats.losses}L, Elo diff {diff:+.1f}, "
            f"CI [{low:+.1f}, {high:+.1f}]"
        )
        print(f"Updated estimate: {updated_estimate:.1f}")

        estimate = updated_estimate

    print(f"Final rating estimate: {estimate:.1f}")


if __name__ == "__main__":
    main()
