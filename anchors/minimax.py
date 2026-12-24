#!/usr/bin/env python3
"""Baccalà weak anchors: fixed-depth alpha-beta on material only (python-chess), random among equal moves.

Usage: minimax.py DEPTH [NOISE]     DEPTH 1 = greedy capture player; NOISE = probability (0-1) of a random legal move instead. The search depth is fixed and the time is ignored,
so the strength does not depend on the speed of the machine (games at the official time control never run out of time).
"""
import random, sys
sys.path.insert(0, "/opt/baccala/private/pylib")
import chess

DEPTH = int(sys.argv[1]) if len(sys.argv) > 1 else 1
NOISE = float(sys.argv[2]) if len(sys.argv) > 2 else 0.0
VALUE = {chess.PAWN: 100, chess.KNIGHT: 300, chess.BISHOP: 310, chess.ROOK: 500, chess.QUEEN: 900, chess.KING: 0}
MATE = 100000


def material(board):
    s = 0
    for piece, v in VALUE.items():
        s += v * (len(board.pieces(piece, chess.WHITE)) - len(board.pieces(piece, chess.BLACK)))
    return s if board.turn == chess.WHITE else -s


def negamax(board, depth, alpha, beta, ply):
    if board.is_checkmate():
        return -MATE + ply
    if board.is_stalemate() or board.is_insufficient_material() or board.can_claim_fifty_moves() or board.is_repetition(3):
        return 0
    if depth == 0:
        return material(board)
    best = -MATE
    moves = sorted(board.legal_moves, key=lambda m: not board.is_capture(m))
    for m in moves:
        board.push(m)
        v = -negamax(board, depth - 1, -beta, -alpha, ply + 1)
        board.pop()
        if v > best:
            best = v
        alpha = max(alpha, v)
        if alpha >= beta:
            break
    return best


def choose(board, rng):
    if NOISE and rng.random() < NOISE:
        return rng.choice(sorted(m.uci() for m in board.legal_moves)), 0
    scored = []
    for m in sorted(board.legal_moves, key=lambda m: m.uci()):
        board.push(m)
        scored.append((-negamax(board, DEPTH - 1, -MATE - 1, MATE + 1, 1), m.uci()))
        board.pop()
    top = max(s for s, _ in scored)
    return rng.choice([u for s, u in scored if s == top]), top


board, rng = chess.Board(), random.Random(0)
for line in sys.stdin:
    parts = line.split()
    if not parts:
        continue
    cmd = parts[0]
    if cmd == "uci":
        print(f"id name Baccala-Minimax-{DEPTH}\nid author Baccala\nuciok", flush=True)
    elif cmd == "isready":
        print("readyok", flush=True)
    elif cmd == "ucinewgame":
        board = chess.Board()
    elif cmd == "position":
        end = parts.index("moves") if "moves" in parts else len(parts)
        board = chess.Board() if parts[1] == "startpos" else chess.Board(" ".join(parts[2:end]))
        for m in parts[end + 1:]:
            board.push_uci(m)
        rng.seed(board.fen())
    elif cmd == "go":
        move, sc = choose(board, rng) if any(board.legal_moves) else ("0000", 0)
        print(f"info depth {DEPTH} score cp {sc}\nbestmove {move}", flush=True)
    elif cmd == "quit":
        break
