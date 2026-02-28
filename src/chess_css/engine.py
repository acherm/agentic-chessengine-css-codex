from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import chess

from .css_style import CompiledStyle


CENTER_SQUARES = {chess.D4, chess.E4, chess.D5, chess.E5}
NEAR_CENTER_SQUARES = {
    chess.C3,
    chess.C4,
    chess.C5,
    chess.C6,
    chess.D3,
    chess.D4,
    chess.D5,
    chess.D6,
    chess.E3,
    chess.E4,
    chess.E5,
    chess.E6,
    chess.F3,
    chess.F4,
    chess.F5,
    chess.F6,
}
WHITE_MINOR_START = {chess.B1, chess.G1, chess.C1, chess.F1}
BLACK_MINOR_START = {chess.B8, chess.G8, chess.C8, chess.F8}
FILE_NAMES = "abcdefgh"


@dataclass
class Evaluator:
    style: CompiledStyle

    def evaluate(self, board: chess.Board) -> float:
        tuning = self.style.tuning

        if board.is_checkmate():
            return -tuning.mate_score if board.turn == chess.WHITE else tuning.mate_score

        if board.is_stalemate() or board.is_insufficient_material() or board.can_claim_draw():
            return tuning.draw_score

        score = 0.0

        for square, piece in board.piece_map().items():
            features = self._piece_features(board, square, piece)
            piece_score = self.style.score_piece(features)
            if piece.color == chess.WHITE:
                score += piece_score
            else:
                score -= piece_score

        white_mobility = self._mobility(board, chess.WHITE)
        black_mobility = self._mobility(board, chess.BLACK)
        score += tuning.mobility_weight * (white_mobility - black_mobility)

        if board.is_check():
            if board.turn == chess.WHITE:
                score -= tuning.check_bonus
            else:
                score += tuning.check_bonus

        score += tuning.tempo_bonus if board.turn == chess.WHITE else -tuning.tempo_bonus
        return score

    def _mobility(self, board: chess.Board, color: chess.Color) -> int:
        if board.turn == color:
            return board.legal_moves.count()
        copy_board = board.copy(stack=False)
        copy_board.turn = color
        return copy_board.legal_moves.count()

    def _piece_features(
        self,
        board: chess.Board,
        square: chess.Square,
        piece: chess.Piece,
    ) -> dict[str, str]:
        square_name = chess.square_name(square)
        file_idx = chess.square_file(square)
        rank_idx = chess.square_rank(square)

        features: dict[str, str] = {
            "piece": piece.symbol().upper(),
            "color": "white" if piece.color == chess.WHITE else "black",
            "file": FILE_NAMES[file_idx],
            "rank": str(rank_idx + 1),
            "square": square_name,
            "center": _bool_to_str(square in CENTER_SQUARES),
            "near-center": _bool_to_str(square in NEAR_CENTER_SQUARES),
            "edge": _bool_to_str(file_idx in {0, 7} or rank_idx in {0, 7}),
            "advanced": _bool_to_str(self._is_advanced(square, piece.color, piece.piece_type)),
            "developed": _bool_to_str(self._is_developed(square, piece)),
            "doubled": _bool_to_str(self._is_doubled_pawn(board, square, piece)),
            "isolated": _bool_to_str(self._is_isolated_pawn(board, square, piece)),
            "passed": _bool_to_str(self._is_passed_pawn(board, square, piece)),
            "king-ring": _bool_to_str(self._in_king_ring(board, square, piece.color)),
        }

        return features

    @staticmethod
    def _is_advanced(square: chess.Square, color: chess.Color, piece_type: chess.PieceType) -> bool:
        rank = chess.square_rank(square)
        if piece_type == chess.PAWN:
            return rank >= 4 if color == chess.WHITE else rank <= 3
        return rank >= 3 if color == chess.WHITE else rank <= 4

    @staticmethod
    def _is_developed(square: chess.Square, piece: chess.Piece) -> bool:
        if piece.piece_type not in {chess.KNIGHT, chess.BISHOP}:
            return True
        if piece.color == chess.WHITE:
            return square not in WHITE_MINOR_START
        return square not in BLACK_MINOR_START

    @staticmethod
    def _is_doubled_pawn(board: chess.Board, square: chess.Square, piece: chess.Piece) -> bool:
        if piece.piece_type != chess.PAWN:
            return False
        file_idx = chess.square_file(square)
        pawns = board.pieces(chess.PAWN, piece.color)
        return sum(1 for s in pawns if chess.square_file(s) == file_idx) > 1

    @staticmethod
    def _is_isolated_pawn(board: chess.Board, square: chess.Square, piece: chess.Piece) -> bool:
        if piece.piece_type != chess.PAWN:
            return False
        file_idx = chess.square_file(square)
        pawns = board.pieces(chess.PAWN, piece.color)
        neighbor_files = {file_idx - 1, file_idx + 1}
        return not any(chess.square_file(s) in neighbor_files for s in pawns)

    @staticmethod
    def _is_passed_pawn(board: chess.Board, square: chess.Square, piece: chess.Piece) -> bool:
        if piece.piece_type != chess.PAWN:
            return False

        file_idx = chess.square_file(square)
        rank_idx = chess.square_rank(square)
        opposing_pawns = board.pieces(chess.PAWN, not piece.color)

        for enemy_square in opposing_pawns:
            enemy_file = chess.square_file(enemy_square)
            if enemy_file not in {file_idx - 1, file_idx, file_idx + 1}:
                continue
            enemy_rank = chess.square_rank(enemy_square)
            if piece.color == chess.WHITE and enemy_rank > rank_idx:
                return False
            if piece.color == chess.BLACK and enemy_rank < rank_idx:
                return False
        return True

    @staticmethod
    def _in_king_ring(board: chess.Board, square: chess.Square, color: chess.Color) -> bool:
        enemy_king = board.king(not color)
        if enemy_king is None:
            return False
        king_file = chess.square_file(enemy_king)
        king_rank = chess.square_rank(enemy_king)
        sq_file = chess.square_file(square)
        sq_rank = chess.square_rank(square)
        return abs(king_file - sq_file) <= 1 and abs(king_rank - sq_rank) <= 1


def _bool_to_str(value: bool) -> str:
    return "true" if value else "false"
