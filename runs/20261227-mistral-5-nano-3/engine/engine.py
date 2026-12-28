#!/usr/bin/env python3
"""A small, self contained 0x88 chess engine with UCI interface."""

import os
import sys
import time
import random
import select

# ---------------------------------------------------------------------------
# Basic types and tables.  Squares are 0x88: a1=0, h1=7, a8=112, h8=119.
# Pieces are +1..+6 for White and -1..-6 for Black (P,N,B,R,Q,K).

P, N, B, R, Q, K = 1, 2, 3, 4, 5, 6
VALUE = (0, 100, 320, 330, 500, 900, 0)
START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
MATE = 30000
INF = 1000000

# The tables are written from White's point of view, rank 8 down to rank 1.
PST_P = (
     0,  0,  0,  0,  0,  0,  0,  0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
     5,  5, 10, 25, 25, 10,  5,  5,
     0,  0,  0, 20, 20,  0,  0,  0,
     5, -5,-10,  0,  0,-10, -5,  5,
     5, 10, 10,-20,-20, 10, 10,  5,
     0,  0,  0,  0,  0,  0,  0,  0)
PST_N = (
   -50,-40,-30,-30,-30,-30,-40,-50,
   -40,-20,  0,  0,  0,  0,-20,-40,
   -30,  0, 10, 15, 15, 10,  0,-30,
   -30,  5, 15, 20, 20, 15,  5,-30,
   -30,  0, 15, 20, 20, 15,  0,-30,
   -30,  5, 10, 15, 15, 10,  5,-30,
   -40,-20,  0,  5,  5,  0,-20,-40,
   -50,-40,-30,-30,-30,-30,-40,-50)
PST_B = (
   -20,-10,-10,-10,-10,-10,-10,-20,
   -10,  0,  0,  0,  0,  0,  0,-10,
   -10,  0,  5, 10, 10,  5,  0,-10,
   -10,  5,  5, 10, 10,  5,  5,-10,
   -10,  0, 10, 10, 10, 10,  0,-10,
   -10, 10, 10, 10, 10, 10, 10,-10,
   -10,  5,  0,  0,  0,  0,  5,-10,
   -20,-10,-10,-10,-10,-10,-10,-20)
PST_R = (
     0,  0,  0,  0,  0,  0,  0,  0,
     5, 10, 10, 10, 10, 10, 10,  5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
     0,  0,  0,  5,  5,  0,  0,  0)
PST_Q = (
   -20,-10,-10, -5, -5,-10,-10,-20,
   -10,  0,  0,  0,  0,  0,  0,-10,
   -10,  0,  5,  5,  5,  5,  0,-10,
    -5,  0,  5,  5,  5,  5,  0, -5,
     0,  0,  5,  5,  5,  5,  0, -5,
   -10,  5,  5,  5,  5,  5,  0,-10,
   -10,  0,  5,  0,  0,  0,  0,-10,
   -20,-10,-10, -5, -5,-10,-10,-20)
PST_K_MG = (
   -30,-40,-40,-50,-50,-40,-40,-30,
   -30,-40,-40,-50,-50,-40,-40,-30,
   -30,-40,-40,-50,-50,-40,-40,-30,
   -30,-40,-40,-50,-50,-40,-40,-30,
   -20,-30,-30,-40,-40,-30,-30,-20,
   -10,-20,-20,-20,-20,-20,-20,-10,
    20, 20,  0,  0,  0,  0, 20, 20,
    20, 30, 10,  0,  0, 10, 30, 20)
PST_K_EG = (
    -50,-40,-30,-20,-20,-30,-40,-50,
    -30,-20,-10,  0,  0,-10,-20,-30,
    -30,-10, 20, 30, 30, 20,-10,-30,
    -30,-10, 30, 40, 40, 30,-10,-30,
    -30,-10, 30, 40, 40, 30,-10,-30,
    -30,-10, 20, 30, 30, 20,-10,-30,
    -30,-30,  0,  0,  0,  0,-30,-30,
    -50,-30,-30,-30,-30,-30,-30,-50)
PST = (None, PST_P, PST_N, PST_B, PST_R, PST_Q, PST_K_MG)
PASS_VALUES = (0, 8, 16, 28, 45, 70, 110)

# Zobrist keys are fixed for reproducible play.
_rng = random.Random(0xBACCA)
ZP = [[_rng.getrandbits(64) for _ in range(128)] for _ in range(13)]
ZS = _rng.getrandbits(64)
ZC = [_rng.getrandbits(64) for _ in range(16)]
ZE = [_rng.getrandbits(64) for _ in range(8)]

# Castling-right clearing masks, indexed by the from/to square.
CCLEAR = [15] * 128
CCLEAR[4] &= ~3       # white king
CCLEAR[116] &= ~12    # black king
CCLEAR[0] &= ~2       # a1 rook
CCLEAR[7] &= ~1       # h1 rook
CCLEAR[112] &= ~8     # a8 rook
CCLEAR[119] &= ~4     # h8 rook

# Maps for piece-square tables.
PMAP_W = [0] * 128
PMAP_B = [0] * 128
for _s in range(128):
    if not (_s & 0x88):
        _r = _s >> 4
        _f = _s & 15
        PMAP_W[_s] = (7 - _r) * 8 + _f
        PMAP_B[_s] = _r * 8 + _f

# Masks used by the evaluation for passed pawns and king shelter.
PASS_MASK = [[0] * 128 for _ in range(2)]
SHIELD_MASK = [[0] * 128 for _ in range(2)]
for _s in range(128):
    if _s & 0x88:
        continue
    _r = _s >> 4
    _f = _s & 15
    for _df in (-1, 0, 1):
        _nf = _f + _df
        if _nf < 0 or _nf > 7:
            continue
        for _nr in range(_r + 1, 8):
            PASS_MASK[0][_s] |= 1 << (_nr * 16 + _nf)
        for _nr in range(0, _r):
            PASS_MASK[1][_s] |= 1 << (_nr * 16 + _nf)
        _nr = _r + 1
        if _nr < 8:
            SHIELD_MASK[0][_s] |= 1 << (_nr * 16 + _nf)
        _nr = _r - 1
        if _nr >= 0:
            SHIELD_MASK[1][_s] |= 1 << (_nr * 16 + _nf)

# ---------------------------------------------------------------------------
# Position state.

board = [0] * 128
side = 1                 # 1 White, -1 Black
wk = 4
bk = 116
ep = -1                  # en-passant target square
castle = 15              # K Q k q bits
halfmove = 0
hashkey = 0
rep = {}                 # position hash -> number of occurrences

# Search state.
tt = {}
killers = [[0, 0] for _ in range(128)]
history = [0] * 16384
nodes = 0
deadline = None
infinite_search = False
null_search = False
quit_requested = False
input_buffer = b""


class SearchTimeout(Exception):
    pass


class SearchStopped(Exception):
    pass


def square_name(s):
    return chr(97 + (s & 15)) + str((s >> 4) + 1)


def square_num(name):
    return (ord(name[0]) - 97) + (int(name[1]) - 1) * 16


def move_uci(m):
    if not m:
        return "0000"
    fr = m & 127
    to = (m >> 7) & 127
    pr = (m >> 14) & 7
    ans = square_name(fr) + square_name(to)
    if pr:
        ans += "nbrq"[pr - 1] if False else {2: "n", 3: "b", 4: "r", 5: "q"}[pr]
    return ans


def parse_move_uci(text):
    if len(text) < 4:
        return 0
    fr = square_num(text[:2])
    to = square_num(text[2:4])
    pr = 0
    if len(text) >= 5:
        pr = {"n": 2, "b": 3, "r": 4, "q": 5}.get(text[4].lower(), 0)
    return fr | (to << 7) | (pr << 14)


def hash_position():
    h = 0
    for s in range(128):
        if not (s & 0x88):
            p = board[s]
            if p:
                h ^= ZP[p + 6][s]
    if side == -1:
        h ^= ZS
    h ^= ZC[castle]
    if ep >= 0:
        h ^= ZE[ep & 15]
    return h


def setup_fen(fen):
    global board, side, wk, bk, ep, castle, halfmove, hashkey, rep
    parts = fen.split()
    board = [0] * 128
    wk = bk = -1
    rows = parts[0].split("/")
    chars = {"P": P, "N": N, "B": B, "R": R, "Q": Q, "K": K,
             "p": -P, "n": -N, "b": -B, "r": -R, "q": -Q, "k": -K}
    for row in range(8):
        f = 0
        r = 7 - row
        for ch in rows[row]:
            if ch.isdigit():
                f += int(ch)
            else:
                board[r * 16 + f] = chars[ch]
                if ch == "K":
                    wk = r * 16 + f
                elif ch == "k":
                    bk = r * 16 + f
                f += 1
    side = 1 if parts[1] == "w" else -1
    ep = -1 if parts[3] == "-" else square_num(parts[3])
    castle = 0
    if "K" in parts[2]:
        castle |= 1
    if "Q" in parts[2]:
        castle |= 2
    if "k" in parts[2]:
        castle |= 4
    if "q" in parts[2]:
        castle |= 8
    halfmove = int(parts[4]) if len(parts) > 4 else 0
    hashkey = hash_position()
    rep = {hashkey: 1}


# ---------------------------------------------------------------------------
# Attack detection and move generation.

def attacked(sq, by):
    """Is sq attacked by side by?"""
    # Pawns.
    if by == 1:
        sources = (sq - 15, sq - 17)
        wanted = P
    else:
        sources = (sq + 15, sq + 17)
        wanted = -P
    for s in sources:
        if not (s & 0x88) and board[s] == wanted:
            return True
    # Knights.
    wanted = N * by
    for d in (33, 31, 18, 14, -14, -18, -31, -33):
        s = sq + d
        if not (s & 0x88) and board[s] == wanted:
            return True
    # King.
    wanted = K * by
    for d in (1, -1, 15, 17, -15, -17, 16, -16):
        s = sq + d
        if not (s & 0x88) and board[s] == wanted:
            return True
    # Sliding pieces.
    for directions, types in (((15, 17, -15, -17), (B, Q)),
                              ((1, -1, 16, -16), (R, Q))):
        for d in directions:
            s = sq + d
            while not (s & 0x88):
                p = board[s]
                if p:
                    if p * by > 0 and abs(p) in types:
                        return True
                    break
                s += d
    return False


def king_square():
    return wk if side == 1 else bk


def add_pawn_move(lst, fr, to, promo_rank):
    if (to >> 4) == promo_rank:
        for pr in (Q, R, B, N):
            lst.append(fr | (to << 7) | (pr << 14))
    else:
        lst.append(fr | (to << 7))


def generate_pseudo():
    """Generate pseudo-legal moves for the side to move."""
    global ep
    out = []
    b = board
    sd = side
    # Pawns, knights, and king normal moves.
    for fr in range(128):
        if fr & 0x88:
            continue
        p = b[fr]
        if not p or p * sd <= 0:
            continue
        ap = abs(p)
        f = fr & 15
        r = fr >> 4
        if ap == P:
            d = 16 * sd
            promo_rank = 7 if sd == 1 else 0
            one = fr + d
            if not (one & 0x88) and b[one] == 0:
                add_pawn_move(out, fr, one, promo_rank)
                start_rank = 1 if sd == 1 else 6
                two = fr + 2 * d
                if r == start_rank and b[two] == 0:
                    out.append(fr | (two << 7))
            for df in (-1, 1):
                to = fr + d + df
                if to & 0x88:
                    continue
                target = b[to]
                if (target and target * sd < 0) or (to == ep and target == 0):
                    add_pawn_move(out, fr, to, promo_rank)
        elif ap == N:
            for d in (33, 31, 18, 14, -14, -18, -31, -33):
                to = fr + d
                if to & 0x88:
                    continue
                target = b[to]
                if not target or target * sd < 0:
                    out.append(fr | (to << 7))
        elif ap == K:
            for d in (1, -1, 15, 17, -15, -17, 16, -16):
                to = fr + d
                if to & 0x88:
                    continue
                target = b[to]
                if not target or target * sd < 0:
                    out.append(fr | (to << 7))
        else:
            if ap in (B, Q):
                dirs = (15, 17, -15, -17)
            else:
                dirs = ()
            if ap in (R, Q):
                dirs = dirs + (1, -1, 16, -16)
            for d in dirs:
                to = fr + d
                while not (to & 0x88):
                    target = b[to]
                    if not target:
                        out.append(fr | (to << 7))
                    else:
                        if target * sd < 0:
                            out.append(fr | (to << 7))
                        break
                    to += d
    # Castling.  The destination is checked again by the legality filter.
    if sd == 1 and fr >= 0:
        if b[4] == K:
            if (castle & 1 and b[7] == R and b[5] == 0 and b[6] == 0
                    and not attacked(4, -1) and not attacked(5, -1)):
                out.append(4 | (6 << 7))
            if (castle & 2 and b[0] == R and b[1] == 0 and b[2] == 0
                    and b[3] == 0 and not attacked(4, -1) and not attacked(3, -1)):
                out.append(4 | (2 << 7))
    else:
        if b[116] == -K:
            if (castle & 4 and b[119] == -R and b[117] == 0 and b[118] == 0
                    and not attacked(116, 1) and not attacked(117, 1)):
                out.append(116 | (118 << 7))
            if (castle & 8 and b[112] == -R and b[113] == 0 and b[114] == 0
                    and b[115] == 0 and not attacked(116, 1) and not attacked(115, 1)):
                out.append(116 | (114 << 7))
    return out


def make_move(m):
    """Make a pseudo-legal move and return an undo record."""
    global side, ep, castle, halfmove, hashkey, wk, bk, rep
    fr = m & 127
    to = (m >> 7) & 127
    pr = (m >> 14) & 7
    sd = side
    p = board[fr]
    cap = board[to]
    cap_sq = to
    # En-passant capture.
    if abs(p) == P and to == ep and cap == 0 and (fr & 15) != (to & 15):
        cap_sq = to - 16 * sd
        cap = board[cap_sq]
    # Castling rook movement.
    rf = rt = -1
    rook = 0
    if abs(p) == K and (fr >> 4) == (to >> 4) and abs((to & 15) - (fr & 15)) == 2:
        base = fr & 0x70
        if to > fr:
            rf, rt = base + 7, base + 5
        else:
            rf, rt = base + 0, base + 3
        rook = board[rf]
    old = (p, cap, cap_sq, ep, castle, halfmove, hashkey, wk, bk)
    # Update the board.
    board[fr] = 0
    if cap:
        board[cap_sq] = 0
    board[to] = pr * sd if pr else p
    if rf >= 0:
        board[rf] = 0
        board[rt] = rook
    # Update the hash incrementally.
    h = hashkey
    h ^= ZP[p + 6][fr]
    if cap:
        h ^= ZP[cap + 6][cap_sq]
    if pr:
        h ^= ZP[pr * sd + 6][to]
    else:
        h ^= ZP[p + 6][to]
    if rf >= 0:
        h ^= ZP[rook + 6][rf] ^ ZP[rook + 6][rt]
    h ^= ZS
    old_ep = ep
    new_ep = -1
    if abs(p) == P and abs(to - fr) == 32:
        new_ep = (to + fr) // 2
    if old_ep >= 0:
        h ^= ZE[old_ep & 15]
    if new_ep >= 0 and new_ep != old_ep:
        h ^= ZE[new_ep & 15]
    new_castle = castle & CCLEAR[fr] & CCLEAR[to]
    if p == K:
        new_castle &= ~3
    elif p == -K:
        new_castle &= ~12
    if new_castle != castle:
        h ^= ZC[castle] ^ ZC[new_castle]
    # Save the new state.
    ep = new_ep
    castle = new_castle
    halfmove = 0 if abs(p) == P or cap else halfmove + 1
    if p == K:
        wk = to
    elif p == -K:
        bk = to
    hashkey = h
    side = -sd
    rep[h] = rep.get(h, 0) + 1
    return old


def unmake_move(m, old):
    global side, ep, castle, halfmove, hashkey, wk, bk, rep
    fr = m & 127
    to = (m >> 7) & 127
    pr = (m >> 14) & 7
    p, cap, cap_sq, old_ep, old_castle, old_half, old_hash, old_wk, old_bk = old
    # Remove the repetition count for the position being left.
    n = rep.get(hashkey, 0) - 1
    if n <= 0:
        rep.pop(hashkey, None)
    else:
        rep[hashkey] = n
    sd = -side
    board[fr] = p
    board[to] = 0
    if cap:
        board[cap_sq] = cap
    if abs(p) == K and (fr >> 4) == (to >> 4) and abs((to & 15) - (fr & 15)) == 2:
        base = fr & 0x70
        if to > fr:
            rf, rt = base + 7, base + 5
        else:
            rf, rt = base + 0, base + 3
        board[rt] = 0
        board[rf] = rook = board[rf] if False else (R * sd)
    ep = old_ep
    castle = old_castle
    halfmove = old_half
    hashkey = old_hash
    wk = old_wk
    bk = old_bk
    side = sd


def legal_moves():
    result = []
    sd = side
    for m in generate_pseudo():
        old = make_move(m)
        ks = bk if side == 1 else wk
        if not attacked(ks, side):
            result.append(m)
        unmake_move(m, old)
    return result


# ---------------------------------------------------------------------------
# Evaluation.

def evaluate():
    """Static evaluation from the side-to-move point of view."""
    score = 0
    phase = 0
    pawns = [[0] * 8 for _ in range(2)]
    pm = [0, 0]
    pmb = [0, 0]
    bishops = [0, 0]
    rook_files = [[0] * 8 for _ in range(2)]
    # One pass over occupied squares.  The 64-bit masks use ordinary square
    # numbers while the board itself retains the faster 0x88 representation.
    for s in range(128):
        if s & 0x88:
            continue
        p = board[s]
        if not p:
            continue
        white = p > 0
        c = 0 if white else 1
        ap = abs(p)
        f = s & 15
        q = (s >> 4) * 8 + f
        if ap == P:
            pawns[c][f] += 1
            pm[c] |= 1 << s
            pmb[c] |= 1 << q
        elif ap == B:
            bishops[c] += 1
        elif ap == R:
            rook_files[c][f] += 1
        if ap != P and ap != K:
            phase += VALUE[ap]
        if ap != K:
            ix = PMAP_W[s] if white else PMAP_B[s]
            v = PST[ap][ix]
            score += (v + VALUE[ap]) if white else -(v + VALUE[ap])
    endgame = phase < 2200
    kp = PST_K_EG if endgame else PST_K_MG
    if wk >= 0:
        score += kp[PMAP_W[wk]]
    if bk >= 0:
        score -= kp[PMAP_B[bk]]
    if bishops[0] >= 2:
        score += 28
    if bishops[1] >= 2:
        score -= 28
    for c in (0, 1):
        sign = 1 if c == 0 else -1
        enemy = 1 - c
        for f in range(8):
            count = pawns[c][f]
            if count > 1:
                score -= sign * 13 * (count - 1)
            if count and (f == 0 or pawns[c][f - 1] == 0) and (f == 7 or pawns[c][f + 1] == 0):
                score -= sign * 11 * count
        # Iterate only over the set pawn bits for passed pawns.
        bits = pmb[c]
        while bits:
            low = bits & -bits
            q = low.bit_length() - 1
            bits ^= low
            s = (q >> 3) * 16 + (q & 7)
            if not (pm[enemy] & PASS_MASK[c][s]):
                advancement = (s >> 4) - 1 if c == 0 else 6 - (s >> 4)
                score += sign * PASS_VALUES[max(0, advancement)]
        for f in range(8):
            n = rook_files[c][f]
            if n:
                if pawns[0][f] == 0 and pawns[1][f] == 0:
                    score += sign * 12 * n
                elif pawns[c][f] == 0:
                    score += sign * 5 * n
    if wk >= 0:
        shield = (pm[0] & SHIELD_MASK[0][wk]).bit_count()
        score += 7 * shield - 3 * (3 - shield)
    if bk >= 0:
        shield = (pm[1] & SHIELD_MASK[1][bk]).bit_count()
        score -= 7 * shield - 3 * (3 - shield)
    return (score + 8) * side


# ---------------------------------------------------------------------------
# Search.

TT_LIMIT = 450000
EXACT, LOWER, UPPER = 0, 1, 2


def is_mate_score(s):
    return abs(s) > MATE - 1000


def tt_score(s, ply):
    if s > MATE - 1000:
        return s - ply
    if s < -MATE + 1000:
        return s + ply
    return s


def store_tt(h, depth, score, flag, move, ply):
    if is_mate_score(score):
        score = score + ply if score > 0 else score - ply
    if len(tt) >= TT_LIMIT:
        tt.clear()
    tt[h] = (depth, score, flag, move)


def move_score(m, tt_move, ply):
    if m == tt_move:
        return 10000000
    fr = m & 127
    to = (m >> 7) & 127
    pr = (m >> 14) & 7
    p = board[fr]
    cap = board[to]
    if pr:
        return 900000 + VALUE[pr] * 100
    if cap:
        return 500000 + VALUE[abs(cap)] * 20 - VALUE[abs(p)]
    # En-passant is a capture even though its target square is empty.
    if abs(p) == P and to == ep and (fr & 15) != (to & 15):
        return 500000 + VALUE[P] * 20
    k = killers[ply]
    if m == k[0]:
        return 400000
    if m == k[1]:
        return 300000
    return history[(fr << 7) | to]


def ordered(moves, tt_move, ply):
    # Python's sort is stable, and the list is small in normal positions.
    return sorted(moves, key=lambda m: move_score(m, tt_move, ply), reverse=True)


def tactical(m):
    if (m >> 14) & 7:
        return True
    fr = m & 127
    to = (m >> 7) & 127
    if board[to]:
        return True
    p = board[fr]
    return abs(p) == P and to == ep and (fr & 15) != (to & 15)


def poll_input():
    """Read stop/quit without blocking during an infinite search."""
    global input_buffer, quit_requested
    while True:
        if b"\n" in input_buffer:
            line, input_buffer = input_buffer.split(b"\n", 1)
            text = line.strip().decode("utf-8", "ignore")
            if text == "stop" or text == "quit":
                if text == "quit":
                    quit_requested = True
                raise SearchStopped()
            # Other commands are not expected while a search is running.
            continue
        try:
            ready, _, _ = select.select([0], [], [], 0)
        except (OSError, ValueError):
            return
        if not ready:
            return
        try:
            chunk = os.read(0, 4096)
        except OSError:
            return
        if not chunk:
            return
        input_buffer += chunk


def check_search():
    global nodes
    nodes += 1
    if (nodes & 255) == 0:
        if deadline is not None and time.monotonic() >= deadline:
            raise SearchTimeout()
        if infinite_search:
            poll_input()


def qsearch(alpha, beta, ply, qdepth=0, in_check=None):
    check_search()
    if halfmove >= 100 or rep.get(hashkey, 0) >= 3:
        return 0
    if in_check is None:
        in_check = attacked(king_square(), -side)
    if not in_check:
        if qdepth >= 7:
            return evaluate() if legal_moves() else 0
        best = evaluate()
        if best >= beta:
            return best
        if best > alpha:
            alpha = best
    else:
        if qdepth >= 12:
            # Even at the quiescence depth cap, detect an actual mate.
            if not legal_moves():
                return -MATE + ply
            return evaluate()
        best = -INF
    moves = generate_pseudo()
    moves = ordered(moves, 0, ply)
    legal = 0
    searched = 0
    for m in moves:
        if not in_check and not tactical(m):
            continue
        old = make_move(m)
        ks = bk if side == 1 else wk
        if attacked(ks, side):
            unmake_move(m, old)
            continue
        legal += 1
        searched += 1
        try:
            score = -qsearch(-beta, -alpha, ply + 1, qdepth + 1)
        finally:
            unmake_move(m, old)
        if score > best:
            best = score
        if score > alpha:
            alpha = score
        if alpha >= beta:
            return score
    if in_check:
        if legal == 0:
            return -MATE + ply
    elif legal == 0 and not legal_moves():
        return 0
    return best


def make_null_move():
    global side, ep, halfmove, hashkey, rep
    old = (side, ep, halfmove, hashkey)
    h = hashkey ^ ZS
    if ep >= 0:
        h ^= ZE[ep & 15]
    side = -side
    ep = -1
    halfmove += 1
    hashkey = h
    return old


def unmake_null_move(old):
    global side, ep, halfmove, hashkey, rep
    side, ep, halfmove, hashkey = old


def has_non_pawn_material():
    for s in range(128):
        if not (s & 0x88):
            p = board[s]
            if p and p * side > 0 and abs(p) != P and abs(p) != K:
                return True
    return False


def negamax(alpha, beta, depth, ply):
    global null_search
    check_search()
    if halfmove >= 100 or rep.get(hashkey, 0) >= 3:
        return 0
    in_check = attacked(king_square(), -side)
    if depth <= 0:
        return qsearch(alpha, beta, ply, 0, in_check)
    if in_check:
        depth += 1                 # check extension
    h = hashkey
    tt_move = 0
    entry = None if null_search else tt.get(h)
    if entry is not None:
        tt_move = entry[3]
        if entry[0] >= depth and not in_check:
            s = tt_score(entry[1], ply)
            if entry[2] == EXACT:
                return s
            if entry[2] == LOWER and s >= beta:
                return s
            if entry[2] == UPPER and s <= alpha:
                return s
    # Null-move pruning is restricted to non-check positions with enough
    # depth and non-pawn material.  Check for terminal positions explicitly.
    if (depth >= 3 and ply > 1 and not in_check and beta < MATE - 1000
            and has_non_pawn_material() and legal_moves()):
        old_null = make_null_move()
        old_null_search = null_search
        null_search = True
        try:
            null_score = -negamax(-beta, -beta + 1, depth - 3, ply + 1)
        finally:
            null_search = old_null_search
            unmake_null_move(old_null)
        if null_score >= beta:
            return beta
    original_alpha = alpha
    moves = ordered(generate_pseudo(), tt_move, ply)
    best = -INF
    best_move = 0
    legal = 0
    for m in moves:
        old = make_move(m)
        ks = bk if side == 1 else wk
        if attacked(ks, side):
            unmake_move(m, old)
            continue
        legal += 1
        try:
            if legal == 1:
                score = -negamax(-beta, -alpha, depth - 1, ply + 1)
            else:
                # Principal variation search with late-move reductions for
                # quiet moves tried late in the move list.
                reduction = 0
                if (depth >= 3 and legal > 4 and not in_check
                        and not ((m >> 14) & 7) and not board[(m >> 7) & 127]):
                    reduction = 1 if depth < 6 or legal < 12 else 2
                search_depth = depth - 1 - reduction
                score = -negamax(-alpha - 1, -alpha, search_depth, ply + 1)
                if score > alpha:
                    score = -negamax(-beta, -alpha, depth - 1, ply + 1)
        finally:
            unmake_move(m, old)
        if score > best:
            best = score
            best_move = m
        if score > alpha:
            alpha = score
        if alpha >= beta:
            if not ((m >> 14) & 7) and not board[(m >> 7) & 127]:
                k = killers[ply]
                if m != k[0]:
                    k[1] = k[0]
                    k[0] = m
                history[(m & 127) << 7 | ((m >> 7) & 127)] += depth * depth
            if not null_search:
                store_tt(h, depth, score, LOWER, m, ply)
            return score
    if legal == 0:
        return -MATE + ply if in_check else 0
    flag = EXACT if best > original_alpha else UPPER
    store_tt(h, depth, best, flag, best_move, ply)
    return best


def root_order(moves, previous):
    if not previous:
        return ordered(moves, 0, 0)
    return sorted(moves, key=lambda m: previous.get(m, -INF), reverse=True)


def search_root(max_depth, time_limit, is_infinite=False):
    global nodes, deadline, infinite_search
    nodes = 0
    deadline = time_limit
    infinite_search = is_infinite
    moves = legal_moves()
    if not moves:
        return 0
    # A safe fallback before the first completed iteration.
    best = ordered(moves, 0, 0)[0]
    if deadline is not None and time.monotonic() >= deadline:
        return best
    previous = {}
    start = time.monotonic()
    try:
        if is_infinite:
            poll_input()
        for depth in range(1, max_depth + 1):
            alpha = -INF
            beta = INF
            iter_best = best
            iter_score = -INF
            iter_scores = {}
            ordered_moves = root_order(moves, previous)
            for index, m in enumerate(ordered_moves):
                if deadline is not None and time.monotonic() >= deadline:
                    raise SearchTimeout()
                old = make_move(m)
                try:
                    if index == 0:
                        score = -negamax(-INF, INF, depth - 1, 1)
                    else:
                        score = -negamax(-alpha - 1, -alpha, depth - 1, 1)
                        if score > alpha:
                            score = -negamax(-INF, -alpha, depth - 1, 1)
                finally:
                    unmake_move(m, old)
                iter_scores[m] = score
                if score > iter_score:
                    iter_score = score
                    iter_best = m
                if score > alpha:
                    alpha = score
                if deadline is not None and (nodes & 255) == 0 and time.monotonic() >= deadline:
                    raise SearchTimeout()
            best = iter_best
            previous = iter_scores
            elapsed = max(1, int((time.monotonic() - start) * 1000))
            if is_mate_score(iter_score):
                mate = (MATE - abs(iter_score) + 1) // 2
                info_score = "mate " + (str(mate) if iter_score > 0 else str(-mate))
            else:
                info_score = "cp " + str(iter_score)
            sys.stdout.write("info depth %d score %s nodes %d time %d pv %s\n" %
                             (depth, info_score, nodes, elapsed, move_uci(best)))
            sys.stdout.flush()
            if is_mate_score(iter_score) and depth >= 2:
                # A forced mate found by the search need not be searched deeper.
                break
            if deadline is not None and time.monotonic() >= deadline:
                raise SearchTimeout()
    except (SearchTimeout, SearchStopped):
        pass
    finally:
        infinite_search = False
        deadline = None
    return best


# ---------------------------------------------------------------------------
# UCI input/output.

def read_command():
    global input_buffer
    while b"\n" not in input_buffer:
        try:
            chunk = os.read(0, 4096)
        except OSError:
            return None
        if not chunk:
            return None
        input_buffer += chunk
    line, input_buffer = input_buffer.split(b"\n", 1)
    return line.strip().decode("utf-8", "ignore")


def apply_position_command(tokens):
    if not tokens:
        return
    if tokens[0] == "startpos":
        setup_fen(START_FEN)
        rest = tokens[1:]
    elif tokens[0] == "fen":
        try:
            mi = tokens.index("moves")
        except ValueError:
            mi = len(tokens)
        setup_fen(" ".join(tokens[1:mi]))
        rest = tokens[mi + 1:] if mi < len(tokens) else []
    else:
        return
    if rest and rest[0] == "moves":
        rest = rest[1:]
    for text in rest:
        wanted = parse_move_uci(text)
        for m in legal_moves():
            if m == wanted:
                make_move(m)
                break


def do_go(tokens):
    global deadline, infinite_search, quit_requested
    opts = {}
    i = 0
    while i < len(tokens):
        key = tokens[i]
        if key in ("wtime", "btime", "winc", "binc", "movestogo", "movetime", "depth"):
            if i + 1 < len(tokens):
                try:
                    opts[key] = int(tokens[i + 1])
                except ValueError:
                    pass
                i += 2
            else:
                i += 1
        else:
            i += 1
    is_infinite = "infinite" in tokens
    max_depth = opts.get("depth", 100)
    time_limit = None
    if not is_infinite and "depth" not in opts:
        if "movetime" in opts:
            # Leave a little time for output and for the last move to unwind.
            ms = max(1, int(opts["movetime"] * 0.96) - 2)
            time_limit = time.monotonic() + ms / 1000.0
        elif "wtime" in opts or "btime" in opts:
            remaining = opts.get("wtime" if side == 1 else "btime", 10000)
            inc = opts.get("binc" if side == -1 else "winc", 0)
            mtg = opts.get("movestogo", 20)
            if mtg <= 0:
                mtg = 20
            allocation = remaining / mtg + inc * 0.8
            allocation = min(allocation, remaining * 0.55)
            allocation = max(1.0, allocation - 5.0)
            time_limit = time.monotonic() + allocation / 1000.0
    best = search_root(max_depth, time_limit, is_infinite)
    sys.stdout.write("bestmove " + move_uci(best) + "\n")
    sys.stdout.flush()


def main():
    global quit_requested
    while True:
        line = read_command()
        if line is None:
            break
        if not line:
            continue
        tokens = line.split()
        cmd = tokens[0]
        if cmd == "uci":
            sys.stdout.write("id name BaccalaPython\nid author Baccala\nuciok\n")
            sys.stdout.flush()
        elif cmd == "isready":
            sys.stdout.write("readyok\n")
            sys.stdout.flush()
        elif cmd == "ucinewgame":
            tt.clear()
            for k in killers:
                k[0] = k[1] = 0
            for i in range(len(history)):
                history[i] = 0
            setup_fen(START_FEN)
        elif cmd == "position":
            apply_position_command(tokens[1:])
        elif cmd == "go":
            do_go(tokens[1:])
            if quit_requested:
                break
        elif cmd == "quit":
            break
        elif cmd == "perft":
            # Useful for local verification; harmless in UCI play.
            try:
                depth = int(tokens[1])
            except (IndexError, ValueError):
                depth = 1
            def perft(d):
                if d == 0:
                    return 1
                total = 0
                for m in legal_moves():
                    old = make_move(m)
                    total += perft(d - 1)
                    unmake_move(m, old)
                return total
            sys.stdout.write("perft %d\n" % perft(depth))
            sys.stdout.flush()


if __name__ == "__main__":
    setup_fen(START_FEN)
    main()
