#!/usr/bin/env python3
"""Baccalà floor anchor: a UCI engine that plays a uniformly random legal move (seeded per game, reproducible)."""
import random, sys
sys.path.insert(0, "/opt/baccala/private/pylib")
import chess

board, rng = chess.Board(), random.Random(0)
for line in sys.stdin:
    parts = line.split()
    if not parts:
        continue
    cmd = parts[0]
    if cmd == "uci":
        print("id name Baccala-Random\nid author Baccala\nuciok", flush=True)
    elif cmd == "isready":
        print("readyok", flush=True)
    elif cmd == "ucinewgame":
        board = chess.Board()
    elif cmd == "position":
        i = 2 if parts[1] == "startpos" else parts.index("moves") if "moves" in parts else len(parts)
        board = chess.Board() if parts[1] == "startpos" else chess.Board(" ".join(parts[2:i]))
        if "moves" in parts:
            for m in parts[parts.index("moves") + 1:]:
                board.push_uci(m)
        rng.seed(board.fen())
    elif cmd == "go":
        moves = sorted(m.uci() for m in board.legal_moves)
        print(f"info depth 1 score cp 0\nbestmove {rng.choice(moves) if moves else '0000'}", flush=True)
    elif cmd == "quit":
        break
