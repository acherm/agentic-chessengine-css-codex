from __future__ import annotations

import math
import random
import shlex
from dataclasses import dataclass
from typing import Iterable

import chess
import chess.engine


@dataclass(frozen=True)
class EngineSpec:
    name: str
    cmd: str
    rating: float | None = None


@dataclass(frozen=True)
class MatchStats:
    games: int
    wins: int
    draws: int
    losses: int

    @property
    def score(self) -> float:
        return self.wins + 0.5 * self.draws

    @property
    def score_rate(self) -> float:
        return self.score / self.games if self.games else 0.0

    @property
    def elo_diff(self) -> float:
        return elo_from_score(self.score_rate)


def play_match(
    engine_a: EngineSpec,
    engine_b: EngineSpec,
    *,
    games: int,
    time_ms: int,
    max_plies: int,
    seed: int,
    openings: list[str] | None = None,
) -> MatchStats:
    rng = random.Random(seed)

    cmd_a = shlex.split(engine_a.cmd)
    cmd_b = shlex.split(engine_b.cmd)

    wins = 0
    draws = 0
    losses = 0

    with chess.engine.SimpleEngine.popen_uci(cmd_a) as a_proc, chess.engine.SimpleEngine.popen_uci(cmd_b) as b_proc:
        limit = chess.engine.Limit(time=time_ms / 1000.0)

        for game_idx in range(games):
            if openings:
                board = chess.Board(rng.choice(openings))
            else:
                board = chess.Board()

            if game_idx % 2 == 0:
                white_engine = a_proc
                black_engine = b_proc
                a_is_white = True
            else:
                white_engine = b_proc
                black_engine = a_proc
                a_is_white = False

            plies = 0
            while plies < max_plies and not board.is_game_over(claim_draw=True):
                engine = white_engine if board.turn == chess.WHITE else black_engine
                result = engine.play(board, limit)
                board.push(result.move)
                plies += 1

            outcome = board.outcome(claim_draw=True)

            if outcome is None:
                draws += 1
                continue

            result = outcome.result()
            if result == "1/2-1/2":
                draws += 1
            elif result == "1-0":
                if a_is_white:
                    wins += 1
                else:
                    losses += 1
            elif result == "0-1":
                if a_is_white:
                    losses += 1
                else:
                    wins += 1

    return MatchStats(games=games, wins=wins, draws=draws, losses=losses)


def elo_from_score(score_rate: float) -> float:
    eps = 1e-6
    p = min(max(score_rate, eps), 1.0 - eps)
    return -400.0 * math.log10((1.0 / p) - 1.0)


def elo_confidence_interval(score_rate: float, games: int, z: float = 1.96) -> tuple[float, float]:
    if games <= 1:
        return (float("nan"), float("nan"))

    eps = 1e-6
    p = min(max(score_rate, eps), 1.0 - eps)
    se = math.sqrt(p * (1.0 - p) / games)
    low = max(eps, p - z * se)
    high = min(1.0 - eps, p + z * se)
    return elo_from_score(low), elo_from_score(high)
