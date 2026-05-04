from __future__ import annotations

from pathlib import Path

import chess

from chess_css.css_style import compile_style
from chess_css.search import Searcher


def test_style_compiles() -> None:
    style = compile_style(Path("styles/club.css"))
    assert style.rules
    assert style.tuning.search_depth >= 1


def test_search_picks_legal_move() -> None:
    style = compile_style(Path("styles/club.css"))
    searcher = Searcher(style)
    board = chess.Board()
    result = searcher.pick_move(board, depth=1, movetime_ms=20)
    assert result.best_move in board.legal_moves


def test_search_finds_forced_mate_in_one() -> None:
    style = compile_style(Path("styles/expert.css"))
    searcher = Searcher(style)
    board = chess.Board("8/7Q/8/k1K5/8/8/8/8 w - - 0 1")
    result = searcher.pick_move(board, depth=2, movetime_ms=100)
    assert result.best_move.uci() == "h7a7"
