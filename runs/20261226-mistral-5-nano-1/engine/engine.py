#!/usr/bin/env python3
"""Baccala: a self contained bitboard chess engine speaking UCI.

Standard library only.  Move encoding (single integer):
    bits 0-5   from square
    bits 6-11  to square
    bits 12-15 promotion piece (0 none, 1 N, 2 B, 3 R, 4 Q)
    bits 16-17 flag (0 normal, 1 double pawn push, 2 en passant, 3 castle)
"""
import sys
import os
import time
import select
import random

WP, WN, WB, WR, WQ, WK = range(6)
BP, BN, BB, BR, BQ, BK = range(6, 12)
PTYPE = (0, 1, 2, 3, 4, 5, 0, 1, 2, 3, 4, 5)
PCOLOR = (0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 1)
VALUE = (100, 320, 330, 500, 900, 0)
STARTPOS = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

KNIGHT_ATT = [0] * 64
KING_ATT = [0] * 64
PA = [[0] * 64 for _ in range(2)]
RAYS = [[() for _ in range(8)] for _ in range(64)]
_kn = ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2))
_kg = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))
for _s in range(64):
    _x, _y = _s & 7, _s >> 3
    _b = 0
    for _dx, _dy in _kn:
        _xx, _yy = _x + _dx, _y + _dy
        if 0 <= _xx < 8 and 0 <= _yy < 8:
            _b |= 1 << (_yy * 8 + _xx)
    KNIGHT_ATT[_s] = _b
    _b = 0
    for _dx, _dy in _kg:
        _xx, _yy = _x + _dx, _y + _dy
        if 0 <= _xx < 8 and 0 <= _yy < 8:
            _b |= 1 << (_yy * 8 + _xx)
    KING_ATT[_s] = _b
    for _c, _dy in ((0, 1), (1, -1)):
        _b = 0
        for _dx in (-1, 1):
            _xx, _yy = _x + _dx, _y + _dy
            if 0 <= _xx < 8 and 0 <= _yy < 8:
                _b |= 1 << (_yy * 8 + _xx)
        PA[_c][_s] = _b
    for _d, (_dx, _dy) in enumerate(_kg):
        _ray = []
        _xx, _yy = _x + _dx, _y + _dy
        while 0 <= _xx < 8 and 0 <= _yy < 8:
            _ray.append(_yy * 8 + _xx)
            _xx += _dx
            _yy += _dy
        RAYS[_s][_d] = tuple(_ray)
ROOK_DIRS = (0, 2, 4, 6)
BISHOP_DIRS = (1, 3, 5, 7)
ALL_DIRS = (0, 1, 2, 3, 4, 5, 6, 7)

_P_PAWN = (
    (0, 0, 0, 0, 0, 0, 0, 0),
    (5, 10, 10, -20, -20, 10, 10, 5),
    (5, -5, -10, 0, 0, -10, -5, 5),
    (0, 0, 0, 20, 20, 0, 0, 0),
    (5, 5, 10, 25, 25, 10, 5, 5),
    (10, 10, 20, 30, 30, 20, 10, 10),
    (50, 50, 50, 50, 50, 50, 50, 50),
    (0, 0, 0, 0, 0, 0, 0, 0),
)
_P_KNIGHT = (
    (-50, -40, -30, -30, -30, -30, -40, -50),
    (-40, -20, 0, 5, 5, 0, -20, -40),
    (-30, 5, 10, 15, 15, 10, 5, -30),
    (-30, 0, 15, 20, 20, 15, 0, -30),
    (-30, 5, 15, 20, 20, 15, 5, -30),
    (-30, 0, 10, 15, 15, 10, 0, -30),
    (-40, -20, 0, 0, 0, 0, -20, -40),
    (-50, -40, -30, -30, -30, -30, -40, -50),
)
_P_BISHOP = (
    (-20, -10, -10, -10, -10, -10, -10, -20),
    (-10, 5, 0, 0, 0, 0, 5, -10),
    (-10, 10, 10, 10, 10, 10, 10, -10),
    (-10, 0, 10, 10, 10, 10, 0, -10),
    (-10, 5, 5, 10, 10, 5, 5, -10),
    (-10, 0, 5, 10, 10, 5, 0, -10),
    (-10, 0, 0, 0, 0, 0, 0, -10),
    (-20, -10, -10, -10, -10, -10, -10, -20),
)
_P_ROOK = (
    (0, 0, 0, 5, 5, 0, 0, 0),
    (-5, 0, 0, 0, 0, 0, 0, -5),
    (-5, 0, 0, 0, 0, 0, 0, -5),
    (-5, 0, 0, 0, 0, 0, 0, -5),
    (-5, 0, 0, 0, 0, 0, 0, -5),
    (-5, 0, 0, 0, 0, 0, 0, -5),
    (5, 10, 10, 10, 10, 10, 10, 5),
    (0, 0, 0, 0, 0, 0, 0, 0),
)
_P_QUEEN = (
    (-20, -10, -10, -5, -5, -10, -10, -20),
    (-10, 0, 5, 0, 0, 0, 0, -10),
    (-10, 5, 5, 5, 5, 5, 0, -10),
    (0, 0, 5, 5, 5, 5, 0, -5),
    (-5, 0, 5, 5, 5, 5, 0, -5),
    (-10, 0, 5, 5, 5, 5, 0, -10),
    (-10, 0, 0, 0, 0, 0, 0, -10),
    (-20, -10, -10, -5, -5, -10, -10, -20),
)
_P_KING = (
    (20, 30, 10, 0, 0, 10, 30, 20),
    (20, 20, 0, 0, 0, 0, 20, 20),
    (-10, -20, -20, -20, -20, -20, -20, -10),
    (-20, -30, -30, -40, -40, -30, -30, -20),
    (-30, -40, -40, -50, -50, -40, -40, -30),
    (-30, -40, -40, -50, -50, -40, -40, -30),
    (-30, -40, -40, -50, -50, -40, -40, -30),
    (-30, -40, -40, -50, -50, -40, -40, -30),
)
_P_KING_END = (
    (-50, -30, -30, -30, -30, -30, -30, -50),
    (-30, -30, 0, 0, 0, 0, -30, -30),
    (-30, -10, 20, 30, 30, 20, -10, -30),
    (-30, -10, 30, 40, 40, 30, -10, -30),
    (-30, -10, 30, 40, 40, 30, -10, -30),
    (-30, -10, 20, 30, 30, 20, -10, -30),
    (-30, -20, -10, 0, 0, -10, -20, -30),
    (-50, -40, -30, -20, -20, -30, -40, -50),
)
_PST = (_P_PAWN, _P_KNIGHT, _P_BISHOP, _P_ROOK, _P_QUEEN, _P_KING)
EVAL = [[0] * 64 for _ in range(12)]
for _p in range(12):
    _c = _p // 6
    _t = _p % 6
    for _s in range(64):
        if _c == 0:
            EVAL[_p][_s] = VALUE[_t] + _PST[_t][_s >> 3][_s & 7]
        else:
            EVAL[_p][_s] = -(VALUE[_t] + _PST[_t][(_s ^ 56) >> 3][(_s ^ 56) & 7])

_rng = random.Random(0xBACCA1A)
Z_P = [[_rng.getrandbits(64) for _ in range(64)] for _ in range(12)]
Z_SIDE = _rng.getrandbits(64)
Z_CASTLE = [_rng.getrandbits(64) for _ in range(16)]
Z_EP = [_rng.getrandbits(64) for _ in range(64)]
CLEAR_CASTLE = [15] * 64
CLEAR_CASTLE[4] &= ~3
CLEAR_CASTLE[7] &= ~1
CLEAR_CASTLE[0] &= ~2
CLEAR_CASTLE[60] &= ~12
CLEAR_CASTLE[63] &= ~4
CLEAR_CASTLE[56] &= ~8

# Position state (globals on purpose: make/unmake must be cheap).
board = [-1] * 64
bb = [0] * 12
occ = [0, 0]
occupied = 0
side = 0
king_sq = [4, 60]
castling = 0
ep = -1
halfmove = 0
h = 0
eval_white = 0
hash_stack = [0]
rep_counts = {}

# History of position hashes from the actual game (not search).
# Used for threefold repetition detection.
game_history = []
# Set of hashes that already appear >= 2 times in game_history.
# If the search reaches one of these, it's a threefold repetition.
threefold_hashes = set()

eval_stack = []

# Search state.
tt = {}
killers = [[0, 0] for _ in range(256)]
history = [[0] * 64 for _ in range(64)]
nodes = 0
deadline = None
stop_requested = False
quit_requested = False
infinite_search = False
MATE = 100000
INF = 1000000
MATE_THRESH = 90000


class SearchTimeout(Exception):
    pass


class StopSearch(Exception):
    pass


# ---------------------------------------------------------------------------
# Input layer: os.read based so that no command is ever swallowed by Python's
# stdio read-ahead while a search is polling for "stop".
# ---------------------------------------------------------------------------
_inbuf = b''
_lines = []
_defer = []
_eof = False


def _pump():
    """Read one chunk from fd 0 (may block).  Returns False on EOF."""
    global _inbuf, _eof
    if _eof:
        return False
    try:
        data = os.read(0, 65536)
    except OSError:
        _eof = True
        return False
    if not data:
        _eof = True
        return False
    _inbuf += data
    while b'\n' in _inbuf:
        line, _inbuf = _inbuf.split(b'\n', 1)
        _lines.append(line.decode('utf-8', 'replace').strip())
    return True


def _poll_stop():
    global stop_requested, quit_requested
    while True:
        try:
            r, _, _ = select.select([0], [], [], 0)
        except Exception:
            return
        if not r:
            return
        if not _pump():
            return
        while _lines:
            line = _lines.pop(0)
            if line == 'stop':
                stop_requested = True
            elif line == 'quit':
                stop_requested = True
                quit_requested = True
            elif line:
                _defer.append(line)


def tick():
    global nodes
    nodes += 1
    if (nodes & 255) == 0:
        if deadline is not None and time.monotonic() >= deadline:
            raise SearchTimeout()
    if (nodes & 1023) == 0:
        if stop_requested:
            raise StopSearch()
        _poll_stop()
        if stop_requested:
            raise StopSearch()


# ---------------------------------------------------------------------------
# Position setup and helpers
# ---------------------------------------------------------------------------
def _compute_hash():
    global h
    x = 0
    for p in range(12):
        b = bb[p]
        while b:
            l = b & -b
            x ^= Z_P[p][l.bit_length() - 1]
            b ^= l
    if side:
        x ^= Z_SIDE
    x ^= Z_CASTLE[castling]
    if ep >= 0:
        x ^= Z_EP[ep]
    h = x


def _compute_eval():
    global eval_white
    x = 0
    for p in range(12):
        b = bb[p]
        tab = EVAL[p]
        while b:
            l = b & -b
            x += tab[l.bit_length() - 1]
            b ^= l
    eval_white = x


def set_fen(fen):
    global side, castling, ep, halfmove, occupied
    global hash_stack, rep_counts
    parts = fen.split()
    placement = parts[0]
    board[:] = [-1] * 64
    bb[:] = [0] * 12
    ranks = placement.split('/')
    for r in range(8):
        row = ranks[r]
        file_no = 0
        y = 7 - r
        for ch in row:
            if ch.isdigit():
                file_no += int(ch)
            else:
                p = "pnbrqk".find(ch.lower()) + 6 * (0 if ch.isupper() else 1)
                s = y * 8 + file_no
                board[s] = p
                bb[p] |= 1 << s
                file_no += 1
    side = 0 if parts[1] == 'w' else 1
    occ[0] = occ[1] = 0
    for p in range(12):
        if PCOLOR[p] == 0:
            occ[0] |= bb[p]
        else:
            occ[1] |= bb[p]
    occupied = occ[0] | occ[1]
    king_sq[0] = 4
    king_sq[1] = 60
    for p in (WK, BK):
        b = bb[p]
        if b:
            king_sq[p // 6] = (b & -b).bit_length() - 1
    c = parts[2] if len(parts) > 2 else '-'
    castling = 0
    if c != '-':
        if 'K' in c:
            castling |= 1
        if 'Q' in c:
            castling |= 2
        if 'k' in c:
            castling |= 4
        if 'q' in c:
            castling |= 8
    ep = -1
    if len(parts) > 3 and parts[3] != '-':
        ep = (int(parts[3][1]) - 1) * 8 + ord(parts[3][0]) - 97
    halfmove = int(parts[4]) if len(parts) > 4 else 0
    _compute_hash()
    _compute_eval()
    hash_stack = [h]
    rep_counts = {h: 1}
    eval_stack.clear()
    global game_history, threefold_hashes
    game_history = [h]
    threefold_hashes = set()


# Precompute for each square the full ray bitboards (all squares in each direction).
RAY_BB = [[0] * 8 for _ in range(64)]
for _s in range(64):
    for _d in range(8):
        _b = 0
        for _t in RAYS[_s][_d]:
            _b |= 1 << _t
        RAY_BB[_s][_d] = _b
# Combined rook-ray and bishop-ray masks per square.
ROOK_RAY = [0] * 64
BISHOP_RAY = [0] * 64
for _s in range(64):
    for _d in ROOK_DIRS:
        ROOK_RAY[_s] |= RAY_BB[_s][_d]
    for _d in BISHOP_DIRS:
        BISHOP_RAY[_s] |= RAY_BB[_s][_d]
# For each square, the first occupied square in each direction (computed on the fly).

def attacked(sq, by):
    """True if square sq is attacked by side ``by``."""
    if bb[6 * by] & PA[1 - by][sq]:
        return True
    if bb[6 * by + 1] & KNIGHT_ATT[sq]:
        return True
    if bb[6 * by + 5] & KING_ATT[sq]:
        return True
    all_occ = occupied
    # Rook/queen lines: walk each of the 4 orthogonal directions.
    for d in ROOK_DIRS:
        for t in RAYS[sq][d]:
            bit = 1 << t
            if all_occ & bit:
                p = board[t]
                if p >= 0 and PCOLOR[p] == by and (PTYPE[p] == 3 or PTYPE[p] == 4):
                    return True
                break
    for d in BISHOP_DIRS:
        for t in RAYS[sq][d]:
            bit = 1 << t
            if all_occ & bit:
                p = board[t]
                if p >= 0 and PCOLOR[p] == by and (PTYPE[p] == 2 or PTYPE[p] == 4):
                    return True
                break
    return False


# ---------------------------------------------------------------------------
# Move generation
# ---------------------------------------------------------------------------
def _add_promotions(fr, to, out):
    for pr in (4, 3, 2, 1):
        out.append(fr | (to << 6) | (pr << 12))


def _slider(fr, dirs, out, own, enemy):
    rays = RAYS[fr]
    ap = out.append
    for d in dirs:
        for t in rays[d]:
            bit = 1 << t
            if own & bit:
                break
            ap(fr | (t << 6))
            if enemy & bit:
                break


def generate_pseudo():
    out = []
    us = side
    them = us ^ 1
    own = occ[us]
    enemy = occ[them]
    base = 6 * us
    all_occ = occupied
    # Pawns.
    b = bb[base]
    direction = 8 if us == 0 else -8
    start_rank = 1 if us == 0 else 6
    promo_rank = 7 if us == 0 else 0
    ep_local = ep
    while b:
        l = b & -b
        fr = l.bit_length() - 1
        b ^= l
        to = fr + direction
        if 0 <= to < 64 and not (all_occ & (1 << to)):
            if (to >> 3) == promo_rank:
                _add_promotions(fr, to, out)
            else:
                out.append(fr | (to << 6))
                if (fr >> 3) == start_rank:
                    to2 = fr + 2 * direction
                    if not (all_occ & (1 << to2)):
                        out.append(fr | (to2 << 6) | (1 << 16))
        caps = PA[us][fr] & enemy
        while caps:
            lc = caps & -caps
            to = lc.bit_length() - 1
            caps ^= lc
            if (to >> 3) == promo_rank:
                _add_promotions(fr, to, out)
            else:
                out.append(fr | (to << 6))
        if ep_local >= 0 and ((PA[us][fr] >> ep_local) & 1):
            out.append(fr | (ep_local << 6) | (2 << 16))
    # Knights.
    b = bb[base + 1]
    while b:
        l = b & -b
        fr = l.bit_length() - 1
        b ^= l
        ts = KNIGHT_ATT[fr] & ~own
        while ts:
            lt = ts & -ts
            to = lt.bit_length() - 1
            ts ^= lt
            out.append(fr | (to << 6))
    # Bishops.
    b = bb[base + 2]
    while b:
        l = b & -b
        fr = l.bit_length() - 1
        b ^= l
        _slider(fr, BISHOP_DIRS, out, own, enemy)
    # Rooks.
    b = bb[base + 3]
    while b:
        l = b & -b
        fr = l.bit_length() - 1
        b ^= l
        _slider(fr, ROOK_DIRS, out, own, enemy)
    # Queens.
    b = bb[base + 4]
    while b:
        l = b & -b
        fr = l.bit_length() - 1
        b ^= l
        _slider(fr, ALL_DIRS, out, own, enemy)
    # King and castling.
    b = bb[base + 5]
    while b:
        l = b & -b
        fr = l.bit_length() - 1
        b ^= l
        ts = KING_ATT[fr] & ~own
        while ts:
            lt = ts & -ts
            to = lt.bit_length() - 1
            ts ^= lt
            out.append(fr | (to << 6))
        if us == 0 and fr == 4:
            if castling & 1 and board[7] == WR and not (all_occ & 96):
                if not attacked(4, 1) and not attacked(5, 1) and not attacked(6, 1):
                    out.append(fr | (6 << 6) | (3 << 16))
            if castling & 2 and board[0] == WR and not (all_occ & 14):
                if not attacked(4, 1) and not attacked(3, 1) and not attacked(2, 1):
                    out.append(fr | (2 << 6) | (3 << 16))
        elif us == 1 and fr == 60:
            if castling & 4 and board[63] == BR and not (all_occ & (96 << 56)):
                if not attacked(60, 0) and not attacked(61, 0) and not attacked(62, 0):
                    out.append(fr | (62 << 6) | (3 << 16))
            if castling & 8 and board[56] == BR and not (all_occ & (14 << 56)):
                if not attacked(60, 0) and not attacked(59, 0) and not attacked(58, 0):
                    out.append(fr | (58 << 6) | (3 << 16))
    return out



# Cache of pseudo-legal move lists keyed by Zobrist hash.  Positions repeat
# across the tree (transpositions), so this saves a lot of generation work.
gen_cache = {}

def generate_pseudo_cached():
    key = h
    result = gen_cache.get(key)
    if result is not None:
        return result
    result = generate_pseudo()
    if len(gen_cache) > 300000:
        gen_cache.clear()
    gen_cache[key] = result
    return result

# ---------------------------------------------------------------------------
# Make / unmake
# ---------------------------------------------------------------------------
def make_move(m):
    global side, castling, ep, halfmove, occupied, h, eval_white
    fr = m & 63
    to = (m >> 6) & 63
    promo = (m >> 12) & 15
    flag = (m >> 16) & 3
    us = side
    them = us ^ 1
    p = board[fr]
    pt = PTYPE[p]
    cap_sq = to
    cap = board[to]
    if flag == 2:
        cap_sq = to - 8 if us == 0 else to + 8
        cap = board[cap_sq]
    if cap >= 0 and PTYPE[cap] == 5:
        raise ValueError('king capture attempted: %s' % m)
    old_castle = castling
    old_ep = ep
    old_half = halfmove
    eval_stack.append(eval_white)
    # --- incremental evaluation ---
    if cap >= 0:
        eval_white -= EVAL[cap][cap_sq]
    if promo:
        new_p = promo + 6 * us
        eval_white += EVAL[new_p][to] - EVAL[p][fr]
    else:
        new_p = p
        eval_white += EVAL[p][to] - EVAL[p][fr]
    # --- incremental hash ---
    x = h
    if old_ep >= 0:
        x ^= Z_EP[old_ep]
    if promo:
        x ^= Z_P[p][fr] ^ Z_P[new_p][to]
    else:
        x ^= Z_P[p][fr] ^ Z_P[p][to]
    if cap >= 0:
        x ^= Z_P[cap][cap_sq]
    new_castle = old_castle & CLEAR_CASTLE[fr] & CLEAR_CASTLE[to]
    if pt == 5:
        new_castle &= ~3 if us == 0 else ~12
    if flag == 3:
        if to > fr:
            rf, rt = fr + 3, fr + 1
        else:
            rf, rt = fr - 4, fr - 1
        rook = board[rf]
        x ^= Z_P[rook][rf] ^ Z_P[rook][rt]
        eval_white += EVAL[rook][rt] - EVAL[rook][rf]
    new_ep = -1
    if flag == 1:
        new_ep = (fr + to) // 2
        x ^= Z_EP[new_ep]
    x ^= Z_CASTLE[old_castle] ^ Z_CASTLE[new_castle]
    x ^= Z_SIDE
    h = x
    # --- board and bitboards ---
    if flag == 3:
        board[fr] = -1
        board[to] = p
        board[rf] = -1
        board[rt] = rook
        bb[p] ^= (1 << fr) | (1 << to)
        bb[rook] ^= (1 << rf) | (1 << rt)
        occ[us] ^= (1 << fr) | (1 << to) | (1 << rf) | (1 << rt)
        king_sq[us] = to
    else:
        board[fr] = -1
        if cap >= 0:
            board[cap_sq] = -1
            bb[cap] ^= 1 << cap_sq
            occ[them] ^= 1 << cap_sq
        board[to] = new_p
        if promo:
            bb[p] ^= 1 << fr
            bb[new_p] ^= 1 << to
        else:
            bb[p] ^= (1 << fr) | (1 << to)
        occ[us] ^= (1 << fr) | (1 << to)
        if pt == 5:
            king_sq[us] = to
    occupied = occ[0] | occ[1]
    castling = new_castle
    ep = new_ep
    halfmove = 0 if (pt == 0 or cap >= 0) else old_half + 1
    side = them
    hash_stack.append(h)
    return ((cap + 1) | (cap_sq << 4) | (old_castle << 10) |
            ((old_ep + 1) << 14) | (old_half << 22) | (us << 30))


def unmake_move(m, undo):
    global side, castling, ep, halfmove, occupied, h, eval_white
    fr = m & 63
    to = (m >> 6) & 63
    promo = (m >> 12) & 15
    flag = (m >> 16) & 3
    us = side ^ 1
    them = us ^ 1
    hash_stack.pop()
    h = hash_stack[-1]
    eval_white = eval_stack.pop()
    cap = (undo & 15) - 1
    cap_sq = (undo >> 4) & 63
    castling = (undo >> 10) & 15
    ep = ((undo >> 14) & 127) - 1
    halfmove = (undo >> 22) & 255
    if flag == 3:
        p = board[to]
        if to > fr:
            rf, rt = fr + 3, fr + 1
        else:
            rf, rt = fr - 4, fr - 1
        rook = board[rt]
        board[fr] = p
        board[to] = -1
        board[rf] = rook
        board[rt] = -1
        bb[p] ^= (1 << fr) | (1 << to)
        bb[rook] ^= (1 << rf) | (1 << rt)
        occ[us] ^= (1 << fr) | (1 << to) | (1 << rf) | (1 << rt)
        king_sq[us] = fr
    else:
        if promo:
            new_p = board[to]
            pawn = 6 * us
            board[to] = -1
            board[fr] = pawn
            bb[new_p] ^= 1 << to
            bb[pawn] ^= 1 << fr
        else:
            p = board[to]
            board[to] = -1
            board[fr] = p
            bb[p] ^= (1 << fr) | (1 << to)
        if cap >= 0:
            board[cap_sq] = cap
            bb[cap] ^= 1 << cap_sq
            occ[them] ^= 1 << cap_sq
        occ[us] ^= (1 << fr) | (1 << to)
        if board[fr] >= 0 and PTYPE[board[fr]] == 5:
            king_sq[us] = fr
    occupied = occ[0] | occ[1]
    side = (undo >> 30) & 1


def legal_moves():
    us = side
    result = []
    for m in generate_pseudo():
        u = make_move(m)
        try:
            if not attacked(king_sq[us], us ^ 1):
                result.append(m)
        finally:
            unmake_move(m, u)
    return result


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------
def _eval_for_side():
    x = eval_white
    # Endgame detection: switch to endgame king table when few pieces remain.
    non_pawn = (bb[WN] | bb[BN] | bb[WB] | bb[BB] | bb[WR] | bb[BR] |
                bb[WQ] | bb[BQ])
    if non_pawn.bit_count() <= 2:
        wk = king_sq[0]
        bk = king_sq[1] ^ 56
        x += _P_KING_END[wk >> 3][wk & 7] - _P_KING[wk >> 3][wk & 7]
        x -= _P_KING_END[bk >> 3][bk & 7] - _P_KING[bk >> 3][bk & 7]
    # Simple mate-in-endgame detection: K+Q vs K or K+R vs K.
    # If one side has only a king and the other has a queen or rook,
    # the side with the extra piece is winning (add a large bonus).
    w_material = (bb[WQ] | bb[WR]).bit_count()
    b_material = (bb[BQ] | bb[BR]).bit_count()
    w_minor = (bb[WB] | bb[WN]).bit_count()
    b_minor = (bb[BB] | bb[BN]).bit_count()
    if w_material >= 1 and b_material == 0 and b_minor == 0 and (bb[BP] == 0):
        # Black has only king, White has Q or R -> White wins (unless Black has pawns)
        x += 5000
    elif b_material >= 1 and w_material == 0 and w_minor == 0 and (bb[WP] == 0):
        x -= 5000
    return x if side == 0 else -x


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------
def _move_score(m, tt_move, ply):
    if m == tt_move:
        return 2000000
    fr = m & 63
    to = (m >> 6) & 63
    promo = (m >> 12) & 15
    flag = (m >> 16) & 3
    if flag == 2:
        cap = BP if side == 0 else WP
    else:
        cap = board[to]
    if promo:
        return 1000000 + (10 * VALUE[PTYPE[cap]] if cap >= 0 else 0) + VALUE[promo]
    if cap >= 0:
        return 500000 + 10 * VALUE[PTYPE[cap]] - VALUE[PTYPE[board[fr]]]
    if ply < 256:
        if m == killers[ply][0]:
            return 400000
        if m == killers[ply][1]:
            return 300000
    return history[fr][to]


def order_moves(moves, tt_move, ply):
    # Inline scoring to avoid lambda call overhead.
    us = side
    b = board
    if ply < 256:
        k0 = killers[ply][0]
        k1 = killers[ply][1]
    else:
        k0 = k1 = 0
    hist = history
    scored = []
    for m in moves:
        if m == tt_move:
            scored.append((2000000, m))
            continue
        fr = m & 63
        to = (m >> 6) & 63
        promo = (m >> 12) & 15
        flag = (m >> 16) & 3
        if flag == 2:
            cap = BP if us == 0 else WP
        else:
            cap = b[to]
        if promo:
            s = 1000000 + (10 * VALUE[PTYPE[cap]] if cap >= 0 else 0) + VALUE[promo]
        elif cap >= 0:
            s = 500000 + 10 * VALUE[PTYPE[cap]] - VALUE[PTYPE[b[fr]]]
        elif m == k0:
            s = 400000
        elif m == k1:
            s = 300000
        else:
            s = hist[fr][to]
        scored.append((s, m))
    scored.sort(reverse=True)
    moves[:] = [m for _, m in scored]
    return moves


def _tt_lookup(depth, alpha, beta, ply):
    e = tt.get(h)
    if e is None:
        return None, 0
    ed, es, flag, em = e
    if es > MATE_THRESH:
        es -= ply
    elif es < -MATE_THRESH:
        es += ply
    if ed >= depth:
        if flag == 0:
            return es, em
        if flag == 1 and es >= beta:
            return es, em
        if flag == 2 and es <= alpha:
            return es, em
    return None, em


def _tt_store(depth, score, flag, best, ply):
    if score > MATE_THRESH:
        score += ply
    elif score < -MATE_THRESH:
        score -= ply
    old = tt.get(h)
    if old is None or depth >= old[0] or flag == 0:
        tt[h] = (depth, score, flag, best)
        if len(tt) > 400000:
            tt.clear()


def _quiet_cutoff(m, ply, depth):
    if ply < 256 and ((m >> 16) & 3) == 0 and not ((m >> 12) & 15):
        if killers[ply][0] != m:
            killers[ply][1] = killers[ply][0]
            killers[ply][0] = m
        fr = m & 63
        to = (m >> 6) & 63
        history[fr][to] += depth * depth


def qsearch(alpha, beta, ply, qdepth=0):
    tick()
    if halfmove >= 100 or h in threefold_hashes:
        return 0
    in_check = attacked(king_sq[side], side ^ 1)
    stand = 0
    if not in_check:
        stand = _eval_for_side()
        if stand >= beta:
            return stand
        if stand > alpha:
            alpha = stand
        if qdepth >= 8:
            return alpha
        moves = []
        for m in generate_pseudo_cached():
            if ((m >> 12) & 15) or ((m >> 16) & 3) == 2 or board[(m >> 6) & 63] >= 0:
                moves.append(m)
        if not moves:
            return alpha
    else:
        if qdepth >= 12:
            return alpha
        moves = generate_pseudo_cached()
        if not moves:
            return -MATE + ply
    order_moves(moves, 0, ply)
    best = -INF
    legal = False
    for m in moves:
        flag = (m >> 16) & 3
        cap = board[(m >> 6) & 63]
        if flag == 2:
            cap = BP if side == 0 else WP
        promo = (m >> 12) & 15
        if not in_check and not promo and cap >= 0:
            # Delta pruning with a generous margin.
            if stand + VALUE[PTYPE[cap]] + 300 < alpha:
                continue
        us = side
        u = make_move(m)
        score = -INF
        searched = False
        try:
            if attacked(king_sq[us], us ^ 1):
                continue
            legal = True
            searched = True
            score = -qsearch(-beta, -alpha, ply + 1, qdepth + 1)
        finally:
            unmake_move(m, u)
        if not searched:
            continue
        if score > best:
            best = score
        if score > alpha:
            alpha = score
        if alpha >= beta:
            if not promo and flag == 0 and cap < 0:
                _quiet_cutoff(m, ply, 1)
            break
    if not legal:
        return -MATE + ply if in_check else alpha
    return best if best > -INF else alpha



def make_null_move():
    """Make a null move (pass the turn)."""
    global side, ep, h, halfmove
    old_ep = ep
    old_half = halfmove
    eval_stack.append(eval_white)
    x = h
    if old_ep >= 0:
        x ^= Z_EP[old_ep]
    x ^= Z_SIDE
    h = x
    ep = -1
    side ^= 1
    halfmove = old_half + 1
    hash_stack.append(h)
    return (old_ep + 1) | (old_half << 8)

def unmake_null_move(undo):
    global side, ep, h, halfmove, eval_white
    hash_stack.pop()
    h = hash_stack[-1]
    eval_white = eval_stack.pop()
    ep = ((undo & 255) - 1)
    halfmove = (undo >> 8) & 255
    side ^= 1

def negamax(alpha, beta, depth, ply):
    tick()
    if halfmove >= 100 or h in threefold_hashes:
        return 0
    # Mate distance pruning
    if alpha < -MATE + ply:
        alpha = -MATE + ply
        if alpha >= beta:
            return alpha
    if beta > MATE - ply:
        beta = MATE - ply
        if alpha >= beta:
            return beta
    if depth <= 0:
        return qsearch(alpha, beta, ply)
    cached, tt_move = _tt_lookup(depth, alpha, beta, ply)
    if cached is not None:
        return cached
    in_check = attacked(king_sq[side], side ^ 1)
    if in_check and depth <= 3:
        depth += 1
    # Null move pruning: if we can "pass" and still fail high, the position
    # is likely good for us anyway.
    if (not in_check and depth >= 3 and ply > 0 and
            (bb[6 * side] | bb[6 * side + 1] | bb[6 * side + 2] |
             bb[6 * side + 3] | bb[6 * side + 4]) and
            _eval_for_side() >= beta - 50):
        u = make_null_move()
        try:
            score = -negamax(-beta, -beta + 1, depth - 3, ply + 1)
        finally:
            unmake_null_move(u)
        if score >= beta:
            return score
    moves = generate_pseudo_cached()
    if not moves:
        return -MATE + ply if in_check else 0
    order_moves(moves, tt_move, ply)
    best = -INF
    best_move = 0
    legal = False
    original_alpha = alpha
    first = True
    for i, m in enumerate(moves):
        flag = (m >> 16) & 3
        promo = (m >> 12) & 15
        capture = flag == 2 or board[(m >> 6) & 63] >= 0
        quiet = not capture and not promo
        us = side
        u = make_move(m)
        score = -INF
        searched = False
        try:
            if attacked(king_sq[us], us ^ 1):
                continue
            legal = True
            searched = True
            if first:
                score = -negamax(-beta, -alpha, depth - 1, ply + 1)
                first = False
            else:
                d = depth - 1
                if depth >= 3 and i >= 4 and quiet and not in_check:
                    d -= 1
                score = -negamax(-alpha - 1, -alpha, d, ply + 1)
                if score > alpha:
                    if d != depth - 1:
                        score = -negamax(-alpha - 1, -alpha, depth - 1, ply + 1)
                    if score > alpha and beta > alpha + 1:
                        score = -negamax(-beta, -alpha, depth - 1, ply + 1)
        finally:
            unmake_move(m, u)
        if not searched:
            continue
        if score > best:
            best = score
            best_move = m
        if score > alpha:
            alpha = score
        if alpha >= beta:
            if quiet:
                _quiet_cutoff(m, ply, depth)
            break
    if not legal:
        return -MATE + ply if in_check else 0
    flag = 0
    if best <= original_alpha:
        flag = 2
    elif best >= beta:
        flag = 1
    _tt_store(depth, best, flag, best_move, ply)
    return best


def root_search(depth, moves, previous_best):
    ordered = moves[:]
    order_moves(ordered, previous_best, 0)
    alpha = -INF
    best_score = -INF
    best_move = ordered[0] if ordered else 0
    first = True
    us = side
    for m in ordered:
        u = make_move(m)
        score = -INF
        searched = False
        try:
            if attacked(king_sq[us], us ^ 1):
                continue
            searched = True
            if first:
                score = -negamax(-INF, -alpha, depth - 1, 1)
                first = False
            else:
                score = -negamax(-alpha - 1, -alpha, depth - 1, 1)
                if score > alpha:
                    score = -negamax(-INF, -alpha, depth - 1, 1)
        finally:
            unmake_move(m, u)
        if not searched:
            continue
        if score > best_score:
            best_score = score
            best_move = m
        if score > alpha:
            alpha = score
    return best_score, best_move


def _fallback_move(moves):
    if not moves:
        return 0
    scored = []
    for m in moves:
        to = (m >> 6) & 63
        cap = board[to]
        promo = (m >> 12) & 15
        s = (1000000 if promo else 0) + (10 * VALUE[PTYPE[cap]] if cap >= 0 else 0)
        scored.append((s, m))
    scored.sort(reverse=True)
    return scored[0][1]


def _fmt_move(m):
    if not m:
        return "0000"
    fr = m & 63
    to = (m >> 6) & 63
    promo = (m >> 12) & 15
    s = chr(97 + (fr & 7)) + str((fr >> 3) + 1) + chr(97 + (to & 7)) + str((to >> 3) + 1)
    if promo:
        s += "nbrq"[promo - 1]
    return s


def do_go(args):
    global deadline, stop_requested, quit_requested, infinite_search, nodes
    stop_requested = False
    quit_requested = False
    infinite_search = False
    nodes = 0
    now = time.monotonic()
    movetime = None
    depth_limit = 64
    depth_given = False
    wtime = btime = winc = binc = None
    movestogo = None
    i = 0
    while i < len(args):
        a = args[i]
        if a == 'movetime' and i + 1 < len(args):
            movetime = int(args[i + 1])
            i += 2
            continue
        if a == 'depth' and i + 1 < len(args):
            depth_limit = max(1, int(args[i + 1]))
            depth_given = True
            i += 2
            continue
        if a == 'infinite':
            infinite_search = True
            i += 1
            continue
        if a in ('wtime', 'btime', 'winc', 'binc', 'movestogo') and i + 1 < len(args):
            val = int(args[i + 1])
            if a == 'wtime':
                wtime = val
            elif a == 'btime':
                btime = val
            elif a == 'winc':
                winc = val
            elif a == 'binc':
                binc = val
            else:
                movestogo = val
            i += 2
            continue
        i += 1
    if infinite_search:
        deadline = None
    elif movetime is not None:
        deadline = now + max(0.002, movetime / 1000.0 * 0.90)
    elif depth_given and wtime is None and btime is None:
        deadline = now + 100.0
    else:
        remaining = wtime if side == 0 else btime
        inc = winc if side == 0 else binc
        if remaining is None:
            remaining = 10000
        if inc is None:
            inc = 0
        if movestogo and movestogo > 0:
            limit = remaining / movestogo * 0.9 + inc * 0.5
        else:
            limit = remaining * 0.22 + inc * 0.5
        # Never spend more than the clock holds minus a safety reserve.
        limit = min(limit, remaining - 300)
        limit = max(limit, 3)
        deadline = now + limit / 1000.0
    moves = legal_moves()
    if not moves:
        print("bestmove 0000", flush=True)
        return
    best = _fallback_move(moves)
    try:
        for d in range(1, depth_limit + 1):
            score, b = root_search(d, moves, best)
            best = b
            if score >= MATE - 100 or score <= -MATE + 100:
                break
    except (SearchTimeout, StopSearch):
        pass
    print("bestmove " + _fmt_move(best), flush=True)


def apply_uci_move(text):
    if len(text) < 4:
        return False
    fr = (int(text[1]) - 1) * 8 + ord(text[0]) - 97
    to = (int(text[3]) - 1) * 8 + ord(text[2]) - 97
    pr = 0
    if len(text) >= 5:
        pr = "nbrq".find(text[4].lower()) + 1
    for m in generate_pseudo():
        if (m & 63) == fr and ((m >> 6) & 63) == to and ((m >> 12) & 15) == pr:
            make_move(m)
            game_history.append(h)
            if h in game_history[:-1]:
                threefold_hashes.add(h)
            return True
    return False


def perft(depth):
    if depth == 0:
        return 1
    total = 0
    us = side
    for m in generate_pseudo():
        u = make_move(m)
        try:
            if not attacked(king_sq[us], us ^ 1):
                total += perft(depth - 1)
        finally:
            unmake_move(m, u)
    return total


# ---------------------------------------------------------------------------
# UCI main loop
# ---------------------------------------------------------------------------
def handle_line(line):
    global tt, killers, history
    parts = line.split()
    if not parts:
        return
    cmd = parts[0]
    if cmd == 'uci':
        print("id name Baccala", flush=True)
        print("id author Baccala", flush=True)
        print("uciok", flush=True)
    elif cmd == 'isready':
        print("readyok", flush=True)
    elif cmd == 'ucinewgame':
        tt.clear()
        killers = [[0, 0] for _ in range(256)]
        history = [[0] * 64 for _ in range(64)]
    elif cmd == 'setoption':
        pass
    elif cmd == 'position':
        if len(parts) > 1 and parts[1] == 'startpos':
            fen = STARTPOS
            idx = 2
        else:
            idx = 2
            fp = []
            while idx < len(parts) and parts[idx] != 'moves':
                fp.append(parts[idx])
                idx += 1
            fen = ' '.join(fp)
        moves_text = parts[idx + 1:] if idx < len(parts) and parts[idx] == 'moves' else []
        set_fen(fen)
        for text in moves_text:
            apply_uci_move(text)
    elif cmd == 'go':
        do_go(parts[1:])
    elif cmd == 'stop':
        global stop_requested
        stop_requested = True
    elif cmd == 'perft' and len(parts) > 1:
        print(perft(int(parts[1])), flush=True)
    elif cmd == 'quit':
        return False
    return True


def main():
    while True:
        while _defer:
            if not handle_line(_defer.pop(0)):
                return
        if not _lines:
            if not _pump():
                return
        line = _lines.pop(0)
        if not line:
            continue
        if not handle_line(line):
            return


if __name__ == '__main__':
    main()
