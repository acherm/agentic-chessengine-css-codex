from __future__ import annotations

import argparse
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path

import chess

from .css_style import compile_style
from .search import SearchResult, Searcher


ENGINE_NAME = "ChessCSS"
ENGINE_AUTHOR = "Codex"


@dataclass
class GoSettings:
    depth: int | None = None
    movetime_ms: int | None = None
    wtime_ms: int | None = None
    btime_ms: int | None = None
    winc_ms: int = 0
    binc_ms: int = 0
    movestogo: int | None = None


class UciEngine:
    def __init__(self, style_path: Path, forced_depth: int | None = None) -> None:
        self.board = chess.Board()
        self.style_path = style_path
        self.style = compile_style(style_path)
        self.searcher = Searcher(self.style)
        self.forced_depth = forced_depth

    def reload_style(self, style_path: str) -> None:
        path = Path(style_path).expanduser().resolve()
        self.style_path = path
        self.style = compile_style(path)
        self.searcher = Searcher(self.style)

    def handle_command(self, line: str) -> bool:
        line = line.strip()
        if not line:
            return True

        if line == "uci":
            self._send(f"id name {ENGINE_NAME}")
            self._send(f"id author {ENGINE_AUTHOR}")
            self._send(f"option name Depth type spin default {self.style.tuning.search_depth} min 1 max 8")
            self._send(f"option name Style type string default {self.style_path}")
            self._send(
                f"option name BlunderProbability type spin default {int(self.style.tuning.blunder_probability * 100)} min 0 max 100"
            )
            self._send(f"option name EvalNoise type spin default {int(self.style.tuning.eval_noise_cp)} min 0 max 500")
            self._send("uciok")
            return True

        if line == "isready":
            self._send("readyok")
            return True

        if line == "ucinewgame":
            self.board = chess.Board()
            return True

        if line.startswith("setoption"):
            self._handle_setoption(line)
            return True

        if line.startswith("position"):
            self._handle_position(line)
            return True

        if line.startswith("go"):
            settings = self._parse_go(line)
            result = self._search(settings)
            self._send(
                f"info depth {result.depth} score cp {result.score_cp} nodes {result.nodes} time {result.elapsed_ms} pv {result.best_move.uci()}"
            )
            self._send(f"bestmove {result.best_move.uci()}")
            return True

        if line in {"stop", "ponderhit"}:
            return True

        if line == "quit":
            return False

        return True

    def _handle_setoption(self, line: str) -> None:
        # UCI shape: setoption name <name> [value <value>]
        tokens = shlex.split(line)
        if "name" not in tokens:
            return
        try:
            name_index = tokens.index("name") + 1
            if "value" in tokens:
                value_index = tokens.index("value")
                name = " ".join(tokens[name_index:value_index])
                value = " ".join(tokens[value_index + 1 :])
            else:
                name = " ".join(tokens[name_index:])
                value = ""
        except ValueError:
            return

        normalized = name.strip().lower()

        if normalized == "depth" and value:
            try:
                self.forced_depth = max(1, int(value))
            except ValueError:
                pass
            return

        if normalized == "style" and value:
            try:
                self.reload_style(value)
            except Exception:
                pass
            return

        if normalized == "blunderprobability" and value:
            try:
                percent = max(0.0, min(100.0, float(value)))
                self.searcher.style = self.searcher.style.__class__(
                    path=self.searcher.style.path,
                    variables=self.searcher.style.variables,
                    rules=self.searcher.style.rules,
                    tuning=self.searcher.style.tuning.__class__(
                        search_depth=self.searcher.style.tuning.search_depth,
                        blunder_probability=percent / 100.0,
                        eval_noise_cp=self.searcher.style.tuning.eval_noise_cp,
                        mobility_weight=self.searcher.style.tuning.mobility_weight,
                        tempo_bonus=self.searcher.style.tuning.tempo_bonus,
                        check_bonus=self.searcher.style.tuning.check_bonus,
                        mate_score=self.searcher.style.tuning.mate_score,
                        draw_score=self.searcher.style.tuning.draw_score,
                        random_seed=self.searcher.style.tuning.random_seed,
                    ),
                )
            except ValueError:
                pass
            return

        if normalized == "evalnoise" and value:
            try:
                noise = max(0.0, float(value))
                self.searcher.style = self.searcher.style.__class__(
                    path=self.searcher.style.path,
                    variables=self.searcher.style.variables,
                    rules=self.searcher.style.rules,
                    tuning=self.searcher.style.tuning.__class__(
                        search_depth=self.searcher.style.tuning.search_depth,
                        blunder_probability=self.searcher.style.tuning.blunder_probability,
                        eval_noise_cp=noise,
                        mobility_weight=self.searcher.style.tuning.mobility_weight,
                        tempo_bonus=self.searcher.style.tuning.tempo_bonus,
                        check_bonus=self.searcher.style.tuning.check_bonus,
                        mate_score=self.searcher.style.tuning.mate_score,
                        draw_score=self.searcher.style.tuning.draw_score,
                        random_seed=self.searcher.style.tuning.random_seed,
                    ),
                )
            except ValueError:
                pass

    def _handle_position(self, line: str) -> None:
        tokens = line.split()
        if len(tokens) < 2:
            return

        idx = 1
        if tokens[idx] == "startpos":
            self.board = chess.Board()
            idx += 1
        elif tokens[idx] == "fen":
            fen_tokens: list[str] = []
            idx += 1
            while idx < len(tokens) and tokens[idx] != "moves":
                fen_tokens.append(tokens[idx])
                idx += 1
            fen = " ".join(fen_tokens)
            self.board = chess.Board(fen)
        else:
            return

        if idx < len(tokens) and tokens[idx] == "moves":
            idx += 1
            while idx < len(tokens):
                move = chess.Move.from_uci(tokens[idx])
                if move in self.board.legal_moves:
                    self.board.push(move)
                idx += 1

    def _parse_go(self, line: str) -> GoSettings:
        tokens = line.split()
        settings = GoSettings()
        i = 1

        while i < len(tokens):
            token = tokens[i]
            if token == "depth" and i + 1 < len(tokens):
                settings.depth = int(tokens[i + 1])
                i += 2
                continue
            if token == "movetime" and i + 1 < len(tokens):
                settings.movetime_ms = int(tokens[i + 1])
                i += 2
                continue
            if token == "wtime" and i + 1 < len(tokens):
                settings.wtime_ms = int(tokens[i + 1])
                i += 2
                continue
            if token == "btime" and i + 1 < len(tokens):
                settings.btime_ms = int(tokens[i + 1])
                i += 2
                continue
            if token == "winc" and i + 1 < len(tokens):
                settings.winc_ms = int(tokens[i + 1])
                i += 2
                continue
            if token == "binc" and i + 1 < len(tokens):
                settings.binc_ms = int(tokens[i + 1])
                i += 2
                continue
            if token == "movestogo" and i + 1 < len(tokens):
                settings.movestogo = int(tokens[i + 1])
                i += 2
                continue
            i += 1

        return settings

    def _search(self, settings: GoSettings) -> SearchResult:
        depth = settings.depth or self.forced_depth or self.style.tuning.search_depth
        movetime_ms = settings.movetime_ms

        if movetime_ms is None and (settings.wtime_ms is not None or settings.btime_ms is not None):
            remaining = settings.wtime_ms if self.board.turn == chess.WHITE else settings.btime_ms
            increment = settings.winc_ms if self.board.turn == chess.WHITE else settings.binc_ms
            moves_left = settings.movestogo or 30
            if remaining is not None:
                movetime_ms = max(10, int(remaining / max(1, moves_left) + 0.8 * increment))

        return self.searcher.pick_move(self.board, depth=depth, movetime_ms=movetime_ms)

    @staticmethod
    def _send(message: str) -> None:
        print(message, flush=True)


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run ChessCSS as a UCI engine")
    parser.add_argument("--style", default="styles/club.css", help="Path to CSS style file")
    parser.add_argument("--depth", type=int, default=None, help="Override search depth")
    return parser


def main() -> None:
    parser = build_arg_parser()
    args = parser.parse_args()

    engine = UciEngine(style_path=Path(args.style), forced_depth=args.depth)

    for line in sys.stdin:
        keep_running = engine.handle_command(line)
        if not keep_running:
            break


if __name__ == "__main__":
    main()
