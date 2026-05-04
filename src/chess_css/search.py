from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass

import chess

from .css_style import CompiledStyle
from .engine import Evaluator


INF = 10**12
TT_EXACT = "exact"
TT_LOWER = "lower"
TT_UPPER = "upper"


class SearchTimeout(RuntimeError):
    pass


@dataclass(frozen=True)
class SearchResult:
    best_move: chess.Move
    score_cp: int
    depth: int
    nodes: int
    elapsed_ms: int
    pv: tuple[chess.Move, ...]


@dataclass(frozen=True)
class TTEntry:
    depth: int
    score: float
    flag: str
    best_move: chess.Move | None


class Searcher:
    def __init__(self, style: CompiledStyle) -> None:
        self.style = style
        self.evaluator = Evaluator(style)
        self._rng = random.Random(style.tuning.random_seed)
        self._deadline = math.inf
        self._nodes = 0

        self._tt: dict[tuple[object, ...], TTEntry] = {}
        self._killers: dict[int, tuple[chess.Move | None, chess.Move | None]] = {}
        self._history: dict[tuple[int, int], int] = {}
        self._max_tt_entries = 200_000

    def set_seed(self, seed: int) -> None:
        self._rng.seed(seed)

    def set_hash_size_mb(self, megabytes: int) -> None:
        # A Python TT entry is roughly O(100 bytes), so this is only a soft cap.
        self._max_tt_entries = max(10_000, int((megabytes * 1024 * 1024) / 100))
        if len(self._tt) > self._max_tt_entries:
            self._tt.clear()

    def clear_tables(self) -> None:
        self._tt.clear()
        self._killers.clear()
        self._history.clear()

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

        self._nodes = 0
        self._killers.clear()
        self._history.clear()

        target_depth = max(1, depth or self.style.tuning.search_depth)
        start = time.monotonic()
        self._deadline = start + (movetime_ms / 1000.0) if movetime_ms else math.inf

        fallback_move = legal_moves[0]
        best_move = fallback_move
        best_score = self._evaluate_for_side(board)
        best_pv: tuple[chess.Move, ...] = (fallback_move,)
        completed_depth = 0

        for current_depth in range(1, target_depth + 1):
            try:
                score, move = self._search_root(board, current_depth)
            except SearchTimeout:
                break

            completed_depth = current_depth
            best_move = move
            best_score = score
            best_pv = self._extract_pv(board, current_depth)

        elapsed_ms = int((time.monotonic() - start) * 1000)

        move, score = self._apply_noise_and_blunder(board, best_move, best_score, max(1, completed_depth))

        if not best_pv or best_pv[0] != best_move:
            best_pv = (best_move,)

        return SearchResult(
            best_move=move,
            score_cp=int(score),
            depth=max(1, completed_depth),
            nodes=self._nodes,
            elapsed_ms=elapsed_ms,
            pv=best_pv,
        )

    def _search_root(self, board: chess.Board, depth: int) -> tuple[float, chess.Move]:
        alpha = -INF
        beta = INF

        key = self._position_key(board)
        tt_move = self._tt.get(key).best_move if key in self._tt else None
        moves = self._ordered_moves(board, ply=0, tt_move=tt_move)

        best_move = moves[0]
        best_score = -INF
        alpha_orig = alpha

        for move in moves:
            self._check_time()
            is_capture = board.is_capture(move)

            board.push(move)
            score = -self._negamax(board, depth - 1, -beta, -alpha, ply=1)
            board.pop()

            if score > best_score:
                best_score = score
                best_move = move

            if score > alpha:
                alpha = score

            if alpha >= beta:
                if not is_capture:
                    self._store_killer(move, 0)
                    self._update_history(move, depth)
                break

        self._store_tt(
            key,
            TTEntry(
                depth=depth,
                score=best_score,
                flag=_bound_flag(best_score, alpha_orig, beta),
                best_move=best_move,
            ),
        )

        return best_score, best_move

    def _negamax(self, board: chess.Board, depth: int, alpha: float, beta: float, ply: int) -> float:
        self._nodes += 1
        if (self._nodes & 2047) == 0:
            self._check_time()

        if board.is_game_over(claim_draw=True):
            return self._terminal_score(board, ply)

        alpha_orig = alpha
        key = self._position_key(board)
        entry = self._tt.get(key)

        if entry is not None and entry.depth >= depth:
            if entry.flag == TT_EXACT:
                return entry.score
            if entry.flag == TT_LOWER:
                alpha = max(alpha, entry.score)
            elif entry.flag == TT_UPPER:
                beta = min(beta, entry.score)
            if alpha >= beta:
                return entry.score

        if depth <= 0:
            return self._quiescence(board, alpha, beta, ply)

        tt_move = entry.best_move if entry else None
        best_score = -INF
        best_move: chess.Move | None = None

        for move in self._ordered_moves(board, ply=ply, tt_move=tt_move):
            is_capture = board.is_capture(move)
            board.push(move)
            score = -self._negamax(board, depth - 1, -beta, -alpha, ply + 1)
            board.pop()

            if score > best_score:
                best_score = score
                best_move = move

            if score > alpha:
                alpha = score

            if alpha >= beta:
                if not is_capture:
                    self._store_killer(move, ply)
                    self._update_history(move, depth)
                break

        self._store_tt(
            key,
            TTEntry(
                depth=depth,
                score=best_score,
                flag=_bound_flag(best_score, alpha_orig, beta),
                best_move=best_move,
            ),
        )

        return best_score

    def _quiescence(self, board: chess.Board, alpha: float, beta: float, ply: int) -> float:
        self._nodes += 1
        if (self._nodes & 1023) == 0:
            self._check_time()

        if board.is_game_over(claim_draw=True):
            return self._terminal_score(board, ply)

        stand_pat = self._evaluate_for_side(board)
        if stand_pat >= beta:
            return stand_pat
        if stand_pat > alpha:
            alpha = stand_pat

        if board.is_check():
            noisy_moves = list(board.legal_moves)
        else:
            noisy_moves = list(board.generate_legal_captures())
            for move in board.legal_moves:
                if move.promotion and move not in noisy_moves:
                    noisy_moves.append(move)

        if not noisy_moves:
            return stand_pat

        noisy_moves.sort(key=lambda m: self._move_order_key(board, m, ply=ply, tt_move=None), reverse=True)

        for move in noisy_moves:
            board.push(move)
            score = -self._quiescence(board, -beta, -alpha, ply + 1)
            board.pop()

            if score >= beta:
                return score
            if score > alpha:
                alpha = score

        return alpha

    def _ordered_moves(
        self,
        board: chess.Board,
        *,
        ply: int,
        tt_move: chess.Move | None,
    ) -> list[chess.Move]:
        moves = list(board.legal_moves)
        moves.sort(key=lambda move: self._move_order_key(board, move, ply=ply, tt_move=tt_move), reverse=True)
        return moves

    def _move_order_key(
        self,
        board: chess.Board,
        move: chess.Move,
        *,
        ply: int,
        tt_move: chess.Move | None,
    ) -> int:
        score = 0

        if tt_move is not None and move == tt_move:
            score += 5_000_000

        is_capture = board.is_capture(move)
        if is_capture:
            captured_value = _captured_piece_value(board, move)
            attacker = board.piece_at(move.from_square)
            attacker_value = _piece_value(attacker.piece_type) if attacker else 100
            score += 1_000_000 + 16 * captured_value - attacker_value
        else:
            killer_1, killer_2 = self._killers.get(ply, (None, None))
            if killer_1 is not None and move == killer_1:
                score += 900_000
            elif killer_2 is not None and move == killer_2:
                score += 899_000
            score += self._history.get((move.from_square, move.to_square), 0)

        if move.promotion:
            score += 800_000 + _piece_value(move.promotion)

        if board.gives_check(move):
            score += 30_000

        return score

    def _store_killer(self, move: chess.Move, ply: int) -> None:
        first, second = self._killers.get(ply, (None, None))
        if move == first:
            return
        self._killers[ply] = (move, first)

    def _update_history(self, move: chess.Move, depth: int) -> None:
        key = (move.from_square, move.to_square)
        bonus = depth * depth
        self._history[key] = min(2_000_000, self._history.get(key, 0) + bonus)

    def _extract_pv(self, board: chess.Board, depth: int) -> tuple[chess.Move, ...]:
        line: list[chess.Move] = []
        seen: set[tuple[object, ...]] = set()

        for _ in range(max(0, depth)):
            key = self._position_key(board)
            if key in seen:
                break
            seen.add(key)

            entry = self._tt.get(key)
            if entry is None or entry.best_move is None:
                break

            move = entry.best_move
            if move not in board.legal_moves:
                break

            line.append(move)
            board.push(move)

        for _ in range(len(line)):
            board.pop()

        return tuple(line)

    def _terminal_score(self, board: chess.Board, ply: int) -> float:
        if board.is_checkmate():
            return -self.style.tuning.mate_score + ply
        return self.style.tuning.draw_score

    def _evaluate_for_side(self, board: chess.Board) -> float:
        score = self.evaluator.evaluate(board)
        return score if board.turn == chess.WHITE else -score

    def _position_key(self, board: chess.Board) -> tuple[object, ...]:
        return board._transposition_key()

    def _store_tt(self, key: tuple[object, ...], entry: TTEntry) -> None:
        if len(self._tt) >= self._max_tt_entries:
            self._tt.clear()
        self._tt[key] = entry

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

        scored_moves: list[tuple[float, chess.Move]] = []

        for move in moves:
            board.push(move)
            try:
                score = -self._negamax(board, max(0, depth - 1), -INF, INF, 1)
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


def _captured_piece_value(board: chess.Board, move: chess.Move) -> int:
    captured_piece = board.piece_at(move.to_square)
    if captured_piece is not None:
        return _piece_value(captured_piece.piece_type)
    if board.is_en_passant(move):
        return _piece_value(chess.PAWN)
    return 0


def _bound_flag(score: float, alpha_orig: float, beta: float) -> str:
    if score <= alpha_orig:
        return TT_UPPER
    if score >= beta:
        return TT_LOWER
    return TT_EXACT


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
