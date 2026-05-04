# Strict Pure CSS Chess Engine v2

This folder contains a **strict CSS-only chess engine emulation**.

## Properties

- Only HTML + CSS.
- No JavaScript.
- No Python.
- No external runtime.

## What changed in v2

- Expanded from a short opening demo to a larger finite search tree.
- 63 explicit position states (`S0`..`S6`).
- 6-ply horizon (book/emulated scan depth).
- 18 terminal lines across Sicilian, Indian, Reti, and English structures.
- CSS status panel shows a pseudo-search summary: horizon, node bucket, and top candidate lines.

## Run

Open [/Users/mathieuacher/SANDBOX/chess-css-codex/strict-css/index.html](/Users/mathieuacher/SANDBOX/chess-css-codex/strict-css/index.html) in a browser.

Pseudo-legal move generation lab (occupancy + safety):

- [/Users/mathieuacher/SANDBOX/chess-css-codex/strict-css/pseudo-legal.html](/Users/mathieuacher/SANDBOX/chess-css-codex/strict-css/pseudo-legal.html)
- [/Users/mathieuacher/SANDBOX/chess-css-codex/strict-css/stateful-game.html](/Users/mathieuacher/SANDBOX/chess-css-codex/strict-css/stateful-game.html)

## How to use

1. Start at `S0`.
2. Pick a white move from the visible choices.
3. Apply the engine reply.
4. Continue until a terminal node.
5. Restart and explore other branches.

## Pseudo-Legal / Play Lab Notes

- Real piece-per-square board state with chess glyphs (default: full start position).
- Quick-play-first UI (default: `Play` mode, `White to move`, origin `e2`).
- `832` square-state controls (`64 squares × 13 piece states`) and board brush editing.
- Supports move generation for all standard piece types (white and black).
- Occupancy-dependent pseudo-legal generation:
  slider blockers stop rays, captures require enemy occupancy, pawn push/capture constraints are enforced.
- Normal play workflow:
  choose side to move, click highlighted origin square, click highlighted legal destination.
- Roulette mode pulses legal destinations with phase offsets for timing-based random pick.
- Board editing and debug counters are available in the `Advanced Board Editing` section.

### Random Play Loop (CSS-only)

1. Keep `Play` mode (default) and choose side to move.
2. Click one highlighted origin square.
3. Turn on `Roulette Pick` (optional).
4. Click one highlighted legal destination.
5. If no legal targets remain highlighted, click another valid origin square.
6. Use `Advanced Board Editing` only when you need to edit the position.

## Hard boundary

A destination click updates the selected origin (single-control update). Full two-square state commit (origin->empty and destination->piece in one atomic step) is not generally possible in strict CSS without pre-enumerating board states.

## Stateful Playable Game (Strict CSS Runtime)

- `stateful-game.html` is a strict HTML/CSS runtime with committed position states.
- Each move click updates board + status + next move list.
- You play White, the engine reply (Black) is precomputed per edge using the CSS-authored evaluator offline.
- Current build contains a finite graph (`S0..S479`) with branching limits for practical file size.
- This is the closest strict-CSS mode to a real game in this repo: stateful and legal on generated edges, but still finite (not unbounded runtime search).
