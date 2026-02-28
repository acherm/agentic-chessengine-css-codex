# Strict Pure CSS Chess Engine

This folder contains a **strict CSS-only** chess engine demo.

## What it is

- A finite-state chess opening engine implemented with HTML radios + CSS selectors.
- No JavaScript.
- No Python.
- No external runtime.

## Run

Open `/Users/mathieuacher/SANDBOX/chess-css-codex/strict-css/index.html` in a browser.

## How to test

1. Start from `S0`.
2. Choose a white move.
3. Apply the CSS engine black reply.
4. Continue until terminal line.
5. Restart and repeat across branches.

## Hard limit of strict CSS

A full chess engine with legal move generation, deep search, and automated Elo estimation versus other engines is not possible in strict CSS alone.

Reason: CSS cannot run general algorithms, process loops, UCI protocol I/O, or batch tournaments.
