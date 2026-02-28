from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass

import chess

from .css_style import CompiledStyle
from .engine import Evaluator


INF = 10**12


class SearchTimeout(RuntimeError):
    pass


@dataclass(frozen=True)
class SearchResult:
    best_move: chess.Move
    score_cp: int
    depth: int
    nodes: int
    elapsed_ms: int


class Searcher:
    def __init__(self, style: CompiledStyle) -> None:
        self.style = style
        self.evaluator = Evaluator(style)
        self._rng = random.Random(style.tuning.random_seed)
        self._deadline = math.inf
        self._nodes = 0

    def set_seed(self, seed: int) -> None:
        self._rng.seed(seed)

    def pick_move(
        self,
        board: chess.Board,
        *,
        depth: int | None = None,
        movetime_ms: int | None = None,
    ) -> SearchResult:
        legal_moves = list(board.legal_moves)
        if not legal_moves:
            raise ValueError("No legal moves available")

        target_depth = depth or self.style.tuning.search_depth
        start = time.monotonic()
        self._deadline = start + (movetime_ms / 1000.0) if movetime_ms else math.inf

        fallback_move = legal_moves[0]
        best_move = fallback_move
        best_score = -INF
        completed_depth = 0

        self._nodes = 0

        for current_depth in range(1, target_depth + 1):
            try:
                current_move, current_score = self._search_root(board, current_depth)
                best_move = current_move
                best_score = current_score
                completed_depth = current_depth
            except SearchTimeout:
                break

        elapsed_ms = int((time.monotonic() - start) * 1000)

        move, score = self._apply_noise_and_blunder(board, best_move, best_score, completed_depth)

        return SearchResult(
            best_move=move,
            score_cp=int(score),
            depth=max(1, completed_depth),
            nodes=self._nodes,
            elapsed_ms=elapsed_ms,
        )

    def _search_root(self, board: chess.Board, depth: int) -> tuple[chess.Move, float]:
        alpha = -INF
        beta = INF
        color = 1 if board.turn == chess.WHITE else -1

        moves = sorted(board.legal_moves, key=lambda m: self._move_order_key(board, m), reverse=True)
        best_move = moves[0]
        best_score = -INF

        for move in moves:
            self._check_time()
            board.push(move)
            score = -self._negamax(board, depth - 1, -beta, -alpha, -color)
            board.pop()

            if score > best_score:
                best_score = score
                best_move = move

            alpha = max(alpha, score)
            if alpha >= beta:
                break

        return best_move, best_score

    def _negamax(self, board: chess.Board, depth: int, alpha: float, beta: float, color: int) -> float:
        self._check_time()
        self._nodes += 1

        if depth == 0 or board.is_game_over(claim_draw=True):
            return color * self.evaluator.evaluate(board)

        best = -INF
        moves = sorted(board.legal_moves, key=lambda m: self._move_order_key(board, m), reverse=True)

        for move in moves:
            board.push(move)
            score = -self._negamax(board, depth - 1, -beta, -alpha, -color)
            board.pop()

            if score > best:
                best = score

            alpha = max(alpha, score)
            if alpha >= beta:
                break

        return best

    def _move_order_key(self, board: chess.Board, move: chess.Move) -> float:
        score = 0.0

        if board.is_capture(move):
            captured = board.piece_at(move.to_square)
            attacker = board.piece_at(move.from_square)
            if captured and attacker:
                score += 1000 + 10 * _piece_value(captured.piece_type) - _piece_value(attacker.piece_type)
            else:
                score += 1000

        if move.promotion:
            score += 800 + _piece_value(move.promotion)

        if board.gives_check(move):
            score += 150

        return score

    def _apply_noise_and_blunder(
        self,
        board: chess.Board,
        best_move: chess.Move,
        best_score: float,
        depth: int,
    ) -> tuple[chess.Move, float]:
        moves = list(board.legal_moves)
        if len(moves) <= 1:
            return best_move, best_score

        if self.style.tuning.eval_noise_cp <= 0.0 and self.style.tuning.blunder_probability <= 0.0:
            return best_move, best_score

        color = 1 if board.turn == chess.WHITE else -1
        scored_moves: list[tuple[float, chess.Move]] = []

        for move in moves:
            board.push(move)
            try:
                score = -self._negamax(board, max(0, depth - 1), -INF, INF, -color)
            except SearchTimeout:
                board.pop()
                return best_move, best_score
            board.pop()
            if self.style.tuning.eval_noise_cp > 0.0:
                score += self._rng.uniform(-self.style.tuning.eval_noise_cp, self.style.tuning.eval_noise_cp)
            scored_moves.append((score, move))

        scored_moves.sort(key=lambda item: item[0], reverse=True)

        if self._rng.random() < self.style.tuning.blunder_probability:
            pool = scored_moves[1 : min(5, len(scored_moves))]
            if pool:
                picked = self._rng.choice(pool)
                return picked[1], picked[0]

        return scored_moves[0][1], scored_moves[0][0]

    def _check_time(self) -> None:
        if time.monotonic() > self._deadline:
            raise SearchTimeout


def _piece_value(piece_type: chess.PieceType) -> int:
    if piece_type == chess.PAWN:
        return 100
    if piece_type == chess.KNIGHT:
        return 320
    if piece_type == chess.BISHOP:
        return 330
    if piece_type == chess.ROOK:
        return 500
    if piece_type == chess.QUEEN:
        return 900
    return 0
