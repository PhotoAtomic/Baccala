#!/usr/bin/env python3
"""A pure-Python chess engine speaking UCI.

Board representation: 64 squares indexed 0=a1 .. 63=h8.
Empty = -1.  White pieces 0..5 = P N B R Q K, black 6..11.
Type = code % 6, colour = code // 6.
"""

import sys
import time
import random
import select

sys.setrecursionlimit(20000)

# ---------------------------------------------------------------------------
# Precomputed geometry
# ---------------------------------------------------------------------------
DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1),
        (1, 1), (1, -1), (-1, 1), (-1, -1))

KNIGHT_ATTACKS = []
KING_ATTACKS = []
RAYS = []
for _sq in range(64):
    _r, _f = divmod(_sq, 8)
    _kn = []
    for _dr, _df in ((1, 2), (1, -2), (-1, 2), (-1, -2),
                     (2, 1), (2, -1), (-2, 1), (-2, -1)):
        _rr, _ff = _r + _dr, _f + _df
        if 0 <= _rr < 8 and 0 <= _ff < 8:
            _kn.append(_rr * 8 + _ff)
    KNIGHT_ATTACKS.append(_kn)
    _kg = []
    for _dr, _df in DIRS:
        _rr, _ff = _r + _dr, _f + _df
        if 0 <= _rr < 8 and 0 <= _ff < 8:
            _kg.append(_rr * 8 + _ff)
    KING_ATTACKS.append(_kg)
    _rays = []
    for _dr, _df in DIRS:
        _rr, _ff = _r + _dr, _f + _df
        _ray = []
        while 0 <= _rr < 8 and 0 <= _ff < 8:
            _ray.append(_rr * 8 + _ff)
            _rr += _dr
            _ff += _df
        _rays.append(_ray)
    RAYS.append(_rays)

DIAG_DIRS = (4, 5, 6, 7)
ROOK_DIRS = (0, 1, 2, 3)
ALL_DIRS = (0, 1, 2, 3, 4, 5, 6, 7)

PAWN_ATTACKS = []
for _sq in range(64):
    _r, _f = divmod(_sq, 8)
    _wa = []
    if _f > 0 and _r < 7:
        _wa.append(_sq + 7)
    if _f < 7 and _r < 7:
        _wa.append(_sq + 9)
    PAWN_ATTACKS.append(_wa)
    _ba = []
    if _f > 0 and _r > 0:
        _ba.append(_sq - 9)
    if _f < 7 and _r > 0:
        _ba.append(_sq - 7)
    PAWN_ATTACKS.append(_ba)

# ---------------------------------------------------------------------------
# Evaluation tables (simplified evaluation function by Tomasz Michniewski,
# values listed a8..h1)
# ---------------------------------------------------------------------------
PAWN_T = [
    0, 0, 0, 0, 0, 0, 0, 0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
    5, 5, 10, 25, 25, 10, 5, 5,
    0, 0, 0, 20, 20, 0, 0, 0,
    5, -5, -10, 0, 0, -10, -5, 5,
    5, 10, 10, -20, -20, 10, 10, 5,
    0, 0, 0, 0, 0, 0, 0, 0,
]
KNIGHT_T = [
    -50, -40, -30, -30, -30, -30, -40, -50,
    -40, -20, 0, 0, 0, 0, -20, -40,
    -30, 0, 10, 15, 15, 10, 0, -30,
    -30, 5, 15, 20, 20, 15, 5, -30,
    -30, 0, 15, 20, 20, 15, 0, -30,
    -30, 5, 10, 15, 15, 10, 5, -30,
    -40, -20, 0, 5, 5, 0, -20, -40,
    -50, -40, -30, -30, -30, -30, -40, -50,
]
BISHOP_T = [
    -20, -10, -10, -10, -10, -10, -10, -20,
    -10, 0, 0, 0, 0, 0, 0, -10,
    -10, 0, 5, 10, 10, 5, 0, -10,
    -10, 5, 5, 10, 10, 5, 5, -10,
    -10, 0, 10, 10, 10, 10, 0, -10,
    -10, 10, 10, 10, 10, 10, 10, -10,
    -10, 5, 0, 0, 0, 0, 5, -10,
    -20, -10, -10, -10, -10, -10, -10, -20,
]
ROOK_T = [
    0, 0, 0, 0, 0, 0, 0, 0,
    5, 10, 10, 10, 10, 10, 10, 5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    0, 0, 0, 5, 5, 0, 0, 0,
]
QUEEN_T = [
    -20, -10, -10, -5, -5, -10, -10, -20,
    -10, 0, 0, 0, 0, 0, 0, -10,
    -10, 0, 5, 5, 5, 5, 0, -10,
    -5, 0, 5, 5, 5, 5, 0, -5,
    0, 0, 5, 5, 5, 5, 0, -5,
    -10, 5, 5, 5, 5, 5, 0, -10,
    -10, 0, 5, 0, 0, 0, 0, -10,
    -20, -10, -10, -5, -5, -10, -10, -20,
]
KING_MG_T = [
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -20, -30, -30, -40, -40, -30, -30, -20,
    -10, -20, -20, -20, -20, -20, -20, -10,
    20, 20, 0, 0, 0, 0, 20, 20,
    20, 30, 10, 0, 0, 10, 30, 20,
]
KING_EG_T = [
    -50, -40, -30, -20, -20, -30, -40, -50,
    -30, -20, -10, 0, 0, -10, -20, -30,
    -30, -10, 20, 30, 30, 20, -10, -30,
    -30, -10, 30, 40, 40, 30, -10, -30,
    -30, -10, 30, 40, 40, 30, -10, -30,
    -30, -10, 20, 30, 30, 20, -10, -30,
    -30, -30, 0, 0, 0, 0, -30, -30,
    -50, -30, -30, -30, -30, -30, -30, -50,
]

MAT = (100, 320, 330, 500, 900, 0)
PHASE = (0, 1, 1, 2, 4, 0)
PROMO_VAL = {1: 320, 2: 330, 3: 500, 4: 900}
PROMO_CHAR = {1: 'n', 2: 'b', 3: 'r', 4: 'q'}

CHAR2CODE = {
    'P': 0, 'N': 1, 'B': 2, 'R': 3, 'Q': 4, 'K': 5,
    'p': 6, 'n': 7, 'b': 8, 'r': 9, 'q': 10, 'k': 11,
}
CODE2CHAR = {1: 'P', 2: 'N', 3: 'B', 4: 'R', 5: 'Q', 6: 'K'}


def _idx_white(sq):
    return (7 - (sq >> 3)) * 8 + (sq & 7)


def _build_pst(raw):
    return [raw[_idx_white(sq)] for sq in range(64)]


# White tables indexed by white-perspective table index; black tables are the
# raw tables indexed directly by square index (a1..h8 ordering identity).
PST_W = [_build_pst(raw) for raw in (PAWN_T, KNIGHT_T, BISHOP_T, ROOK_T, QUEEN_T, KING_MG_T)]
PST_B = [[raw[sq] for sq in range(64)] for raw in (PAWN_T, KNIGHT_T, BISHOP_T, ROOK_T, QUEEN_T, KING_MG_T)]

# Black king tables: eg table raw a8-first for white, black uses raw[sq].
KING_W_MG = PST_W[5]
KING_W_EG = [_build_pst(KING_EG_T)[sq] for sq in range(64)]
KING_B_MG = PST_B[5]
KING_B_EG = KING_EG_T


def contrib(code, sq, phase):
    t = code % 6
    if code < 0:
        return 0
    if code < 6:
        if t == 5:
            return KING_W_EG[sq] if phase < 12 else KING_W_MG[sq]
        return MAT[t] + PST_W[t][sq]
    if t == 5:
        return -(KING_B_EG[sq] if phase < 12 else KING_B_MG[sq])
    return -(MAT[t] + PST_B[t][sq])


def pawn_penalty(counts):
    pen = 0
    for f in range(8):
        n = counts[f]
        if n > 1:
            pen += 12 * (n - 1)
        if n == 1:
            l = counts[f - 1] if f > 0 else 0
            r = counts[f + 1] if f < 7 else 0
            if l == 0 and r == 0:
                pen += 15
    return pen


def bishop_pair(bc):
    return (35 if bc[0] >= 2 else 0) + (35 if bc[1] >= 2 else 0)


# ---------------------------------------------------------------------------
# Random hash keys
# ---------------------------------------------------------------------------
_rng = random.Random(20240501)
HASH_PIECE = [[_rng.getrandbits(64) for _ in range(64)] for _ in range(12)]
HASH_CASTLE = [_rng.getrandbits(64) for _ in range(16)]
HASH_EP = [_rng.getrandbits(64) for _ in range(64)]
HASH_SIDE = _rng.getrandbits(64)

INF = 10 ** 9
MATE = 100000
TimeUp = type('TimeUp', (Exception,), {})


# ---------------------------------------------------------------------------
# Position
# ---------------------------------------------------------------------------
class Position:
    __slots__ = ('board', 'stm', 'castling', 'ep', 'halfmove', 'fullmove',
                 'king_sq', 'hash', 'eval', 'phase', 'stack', 'game_hashes', 'seen',
                 'pw', 'pb', 'bc', 'npc')

    def __init__(self):
        self.board = [-1] * 64
        self.stm = 0
        self.castling = 0
        self.ep = -1
        self.halfmove = 0
        self.fullmove = 1
        self.king_sq = [-1, -1]
        self.hash = 0
        self.eval = 0
        self.phase = 0
        self.stack = []
        self.game_hashes = []
        self.seen = []
        self.pw = [0] * 8
        self.pb = [0] * 8
        self.bc = [0, 0]
        self.npc = [[0] * 6 for _ in range(2)]


def set_position(pos, fen):
    parts = fen.split()
    board = [-1] * 64
    placement = parts[0]
    r = 7
    f = 0
    for ch in placement:
        if ch == '/':
            r -= 1
            f = 0
        elif ch.isdigit():
            f += int(ch)
        else:
            board[r * 8 + f] = CHAR2CODE[ch]
            f += 1
    stm = 0 if parts[1] == 'w' else 1
    cast = 0
    for ch in parts[2]:
        if ch == 'K':
            cast |= 1
        elif ch == 'Q':
            cast |= 2
        elif ch == 'k':
            cast |= 4
        elif ch == 'q':
            cast |= 8
    ep = -1
    if len(parts) > 3 and parts[3] != '-':
        ep = (int(parts[3][1]) - 1) * 8 + (ord(parts[3][0]) - 97)
    half = int(parts[4]) if len(parts) > 4 else 0
    full = int(parts[5]) if len(parts) > 5 else 1
    pos.board = board
    pos.stm = stm
    pos.castling = cast
    pos.ep = ep
    pos.halfmove = half
    pos.fullmove = full
    pos.king_sq = [board.index(5), board.index(11)]
    h = HASH_SIDE
    phase = 0
    pw = [0] * 8
    pb = [0] * 8
    bc = [0, 0]
    npc = [[0] * 6 for _ in range(2)]
    for sq, p in enumerate(board):
        if p >= 0:
            h ^= HASH_PIECE[p][sq]
            t = p % 6
            phase += PHASE[t]
            if t == 0:
                (pw if p < 6 else pb)[sq & 7] += 1
            else:
                npc[0 if p < 6 else 1][t] += 1
            if t == 2:
                bc[0 if p < 6 else 1] += 1
    ev = 0
    for sq, p in enumerate(board):
        if p >= 0:
            ev += contrib(p, sq, phase)
    pos.hash = h ^ HASH_CASTLE[cast]
    if ep != -1:
        pos.hash ^= HASH_EP[ep]
    pos.eval = ev + pawn_penalty(pw) + pawn_penalty(pb) + bishop_pair(bc)
    pos.phase = phase
    pos.pw = pw
    pos.pb = pb
    pos.bc = bc
    pos.npc = npc
    pos.stack = []
    pos.game_hashes = [pos.hash]
    pos.seen = [pos.hash]
    return pos


def make_move(pos, m):
    frm, to, promo = m
    b = pos.board
    p = b[frm]
    t = p % 6
    us = p // 6
    old_ep = pos.ep
    old_cast = pos.castling
    old_half = pos.halfmove
    old_full = pos.fullmove
    old_kw, old_kb = pos.king_sq
    old_eval = pos.eval
    old_phase = pos.phase
    old_hash = pos.hash

    cap = -1
    capsq = -1
    castle = False
    rfrom = rto = -1
    np = p

    if t == 0 and to == old_ep and (frm & 7) != (to & 7):
        capsq = to - 8 if us == 0 else to + 8
        cap = b[capsq]
        b[capsq] = -1

    if t == 5 and abs(to - frm) == 2:
        castle = True
        if to > frm:
            rfrom = frm + 3
            rto = frm + 1
        else:
            rfrom = frm - 4
            rto = frm - 1
        rook = b[rfrom]
        b[rto] = rook
        b[rfrom] = -1

    cap2 = b[to]
    if cap < 0 and cap2 >= 0:
        cap = cap2
        capsq = to

    b[frm] = -1
    if promo:
        np = (6 if us else 0) + promo
        b[to] = np
    else:
        b[to] = p

    if t == 5:
        pos.king_sq[us] = to

    nc = old_cast
    if t == 5:
        nc &= ~(3 if us == 0 else 12)
    elif frm == 0:
        nc &= ~2
    elif frm == 7:
        nc &= ~1
    elif frm == 56:
        nc &= ~8
    elif frm == 63:
        nc &= ~4
    if capsq == 0:
        nc &= ~2
    elif capsq == 7:
        nc &= ~1
    elif capsq == 56:
        nc &= ~8
    elif capsq == 63:
        nc &= ~4
    pos.castling = nc

    if t == 0 and abs(to - frm) == 16:
        new_ep = (frm + to) // 2
    else:
        new_ep = -1
    pos.ep = new_ep

    if t == 0 or cap >= 0:
        pos.halfmove = 0
    else:
        pos.halfmove = old_half + 1
    if us == 1:
        pos.fullmove = old_full + 1
    pos.stm = 1 - us

    # old positional terms before the move (only needed when they may change)
    pawn_changed = (t == 0) or (cap >= 0 and cap % 6 == 0)
    bishop_changed = (cap >= 0 and cap % 6 == 2) or (promo == 2)
    if pawn_changed:
        old_pp = pawn_penalty(pos.pw) + pawn_penalty(pos.pb)
    if bishop_changed:
        old_bp = bishop_pair(pos.bc)

    # update pawn-file counts
    if t == 0:
        cnt = pos.pw if us == 0 else pos.pb
        cnt[frm & 7] -= 1
        if not promo:
            cnt[to & 7] += 1
    if cap >= 0 and cap % 6 == 0:
        cnt2 = pos.pw if (cap // 6) == 0 else pos.pb
        cnt2[capsq & 7] -= 1

    # bishop count updates
    if cap >= 0 and cap % 6 == 2:
        pos.bc[cap // 6] -= 1
    if promo and promo == 2:
        pos.bc[us] += 1
    if cap >= 0 and cap % 6 != 0:
        pos.npc[cap // 6][cap % 6] -= 1
    if promo:
        pos.npc[us][promo] += 1

    # phase after the move
    nphase = old_phase
    if cap >= 0:
        nphase -= PHASE[cap % 6]
    if promo:
        nphase += PHASE[promo]

    # incremental evaluation
    delta = -contrib(p, frm, old_phase)
    if cap >= 0:
        if capsq != to:
            delta -= contrib(cap, capsq, old_phase)
        else:
            delta -= contrib(cap, to, old_phase)
    if promo:
        delta += contrib(np, to, nphase)
    else:
        delta += contrib(p, to, nphase)
    if castle:
        rp = 3 if us == 0 else 9
        delta += contrib(rp, rto, nphase) - contrib(rp, rfrom, old_phase)
    if pawn_changed:
        new_pp = pawn_penalty(pos.pw) + pawn_penalty(pos.pb)
        delta += new_pp - old_pp
    if bishop_changed:
        new_bp = bishop_pair(pos.bc)
        delta += new_bp - old_bp
    if nphase != old_phase:
        for ki in (0, 1):
            kc = 5 if ki == 0 else 11
            if kc != p:
                delta += (contrib(kc, pos.king_sq[ki], nphase)
                          - contrib(kc, pos.king_sq[ki], old_phase))
    pos.eval += delta
    pos.phase = nphase

    # incremental hash
    h = old_hash
    h ^= HASH_PIECE[p][frm]
    h ^= HASH_PIECE[np][to]
    if cap >= 0:
        h ^= HASH_PIECE[cap][capsq]
    if castle:
        rp = 3 if us == 0 else 9
        h ^= HASH_PIECE[rp][rfrom] ^ HASH_PIECE[rp][rto]
    if nc != old_cast:
        h ^= HASH_CASTLE[old_cast] ^ HASH_CASTLE[nc]
    if old_ep != -1:
        h ^= HASH_EP[old_ep]
    if new_ep != -1:
        h ^= HASH_EP[new_ep]
    h ^= HASH_SIDE
    pos.hash = h

    pos.stack.append((frm, to, promo, p, cap, capsq, rfrom, rto, castle,
                      old_cast, old_ep, old_half, old_full, old_kw, old_kb,
                      old_eval, old_phase, old_hash, us))
    return pos.stack[-1]


def unmake_move(pos):
    (frm, to, promo, p, cap, capsq, rfrom, rto, castle, old_cast, old_ep,
     old_half, old_full, old_kw, old_kb, old_eval, old_phase, old_hash,
     us) = pos.stack.pop()
    b = pos.board

    if cap >= 0:
        if capsq == to:
            b[to] = cap
        else:
            b[capsq] = cap
            b[to] = -1
    elif promo:
        b[to] = -1

    if castle:
        b[to] = -1
        b[rto] = -1
        b[rfrom] = 3 if p < 6 else 9

    b[frm] = p

    if cap < 0 and not castle and not promo:
        b[to] = -1

    # restore pawn-file counts
    t = p % 6
    if t == 0:
        cnt = pos.pw if (p // 6) == 0 else pos.pb
        if promo:
            cnt[frm & 7] += 1
        else:
            cnt[to & 7] -= 1
            cnt[frm & 7] += 1
    if cap >= 0 and cap % 6 == 0:
        cnt2 = pos.pw if (cap // 6) == 0 else pos.pb
        cnt2[capsq & 7] += 1

    # restore bishop counts
    if cap >= 0 and cap % 6 == 2:
        pos.bc[cap // 6] += 1
    if promo and promo == 2:
        pos.bc[us] -= 1
    if cap >= 0 and cap % 6 != 0:
        pos.npc[cap // 6][cap % 6] += 1
    if promo:
        pos.npc[us][promo] -= 1

    pos.stm = us
    pos.castling = old_cast
    pos.ep = old_ep
    pos.halfmove = old_half
    pos.fullmove = old_full
    pos.eval = old_eval
    pos.phase = old_phase
    pos.hash = old_hash
    pos.king_sq = [old_kw, old_kb]


# ---------------------------------------------------------------------------
# Attack detection
# ---------------------------------------------------------------------------
def is_attacked(board, sq, by):
    """True if square sq is attacked by colour `by` (0 white, 1 black)."""
    f = sq & 7
    if by == 0:
        if f > 0:
            s = sq - 9
            if s >= 0 and board[s] == 0:
                return True
        if f < 7:
            s = sq - 7
            if s >= 0 and board[s] == 0:
                return True
        kn = 1
        kg = 5
        diag_ok = (2, 4)
        orth_ok = (3, 4)
    else:
        if f > 0:
            s = sq + 7
            if s < 64 and board[s] == 6:
                return True
        if f < 7:
            s = sq + 9
            if s < 64 and board[s] == 6:
                return True
        kn = 7
        kg = 11
        diag_ok = (8, 10)
        orth_ok = (9, 10)

    for s in KNIGHT_ATTACKS[sq]:
        if board[s] == kn:
            return True
    for s in KING_ATTACKS[sq]:
        if board[s] == kg:
            return True

    for d in (0, 1, 2, 3):
        for s in RAYS[sq][d]:
            p = board[s]
            if p >= 0:
                if p in orth_ok:
                    return True
                break
    for d in (4, 5, 6, 7):
        for s in RAYS[sq][d]:
            p = board[s]
            if p >= 0:
                if p in diag_ok:
                    return True
                break
    return False


# ---------------------------------------------------------------------------
# Move generation
# ---------------------------------------------------------------------------
def gen_moves(pos, caps=False):
    b = pos.board
    us = pos.stm
    them = us ^ 1
    ep = pos.ep
    moves = []
    append = moves.append

    if us == 0:
        for sq, p in enumerate(b):
            if p < 0 or p // 6 != 0:
                continue
            t = p % 6
            if t == 0:
                r = sq >> 3
                if not caps:
                    if r < 7:
                        one = sq + 8
                        if b[one] < 0:
                            if r == 6:
                                for pt in (4, 3, 2, 1):
                                    append((sq, one, pt))
                            else:
                                append((sq, one, 0))
                                if r == 1 and b[sq + 16] < 0:
                                    append((sq, sq + 16, 0))
                else:
                    if r == 6:
                        one = sq + 8
                        if b[one] < 0:
                            for pt in (4, 3, 2, 1):
                                append((sq, one, pt))
                if r < 7:
                    for df in (-1, 1):
                        nf = (sq & 7) + df
                        if 0 <= nf < 8:
                            to = (r + 1) * 8 + nf
                            tp = b[to]
                            if tp >= 0:
                                if tp // 6 == 1:
                                    if r == 6:
                                        for pt in (4, 3, 2, 1):
                                            append((sq, to, pt))
                                    else:
                                        append((sq, to, 0))
                            elif to == ep and tp < 0:
                                csq = to - 8
                                if b[csq] == 6:
                                    append((sq, to, 0))
            else:
                if t == 1:
                    for to in KNIGHT_ATTACKS[sq]:
                        tp = b[to]
                        if tp < 0 or tp // 6 == 1:
                            if not caps or tp >= 0:
                                append((sq, to, 0))
                elif t == 5:
                    for to in KING_ATTACKS[sq]:
                        tp = b[to]
                        if tp < 0 or tp // 6 == 1:
                            if not caps or tp >= 0:
                                append((sq, to, 0))
                else:
                    if t == 2:
                        dirs = DIAG_DIRS
                    elif t == 3:
                        dirs = ROOK_DIRS
                    else:
                        dirs = ALL_DIRS
                    for d in dirs:
                        for to in RAYS[sq][d]:
                            tp = b[to]
                            if tp < 0:
                                if not caps:
                                    append((sq, to, 0))
                            else:
                                if tp // 6 == 1:
                                    append((sq, to, 0))
                                break
    else:
        for sq, p in enumerate(b):
            if p < 0 or p // 6 != 1:
                continue
            t = p % 6
            if t == 0:
                r = sq >> 3
                if not caps:
                    if r > 0:
                        one = sq - 8
                        if b[one] < 0:
                            if r == 1:
                                for pt in (4, 3, 2, 1):
                                    append((sq, one, pt))
                            else:
                                append((sq, one, 0))
                                if r == 6 and b[sq - 16] < 0:
                                    append((sq, sq - 16, 0))
                else:
                    if r == 1:
                        one = sq - 8
                        if b[one] < 0:
                            for pt in (4, 3, 2, 1):
                                append((sq, one, pt))
                if r > 0:
                    for df in (-1, 1):
                        nf = (sq & 7) + df
                        if 0 <= nf < 8:
                            to = (r - 1) * 8 + nf
                            tp = b[to]
                            if tp >= 0:
                                if tp // 6 == 0:
                                    if r == 1:
                                        for pt in (4, 3, 2, 1):
                                            append((sq, to, pt))
                                    else:
                                        append((sq, to, 0))
                            elif to == ep and tp < 0:
                                csq = to + 8
                                if b[csq] == 0:
                                    append((sq, to, 0))
            elif t == 1:
                for to in KNIGHT_ATTACKS[sq]:
                    tp = b[to]
                    if tp < 0 or tp // 6 == them:
                        if not caps or tp >= 0:
                            append((sq, to, 0))
            elif t == 5:
                for to in KING_ATTACKS[sq]:
                    tp = b[to]
                    if tp < 0 or tp // 6 == them:
                        if not caps or tp >= 0:
                            append((sq, to, 0))
            else:
                if t == 2:
                    dirs = DIAG_DIRS
                elif t == 3:
                    dirs = ROOK_DIRS
                else:
                    dirs = ALL_DIRS
                for d in dirs:
                    for to in RAYS[sq][d]:
                        tp = b[to]
                        if tp < 0:
                            if not caps:
                                append((sq, to, 0))
                        else:
                            if tp // 6 == them:
                                append((sq, to, 0))
                            break

    # castling
    if us == 0:
        if (pos.castling & 1) and b[5] < 0 and b[6] < 0 and b[4] == 5 and b[7] == 3:
            if (not is_attacked(b, 4, 1) and not is_attacked(b, 5, 1)
                    and not is_attacked(b, 6, 1)):
                append((4, 6, 0))
        if (pos.castling & 2) and b[1] < 0 and b[2] < 0 and b[3] < 0 and b[4] == 5 and b[0] == 3:
            if (not is_attacked(b, 4, 1) and not is_attacked(b, 3, 1)
                    and not is_attacked(b, 2, 1)):
                append((4, 2, 0))
    else:
        if (pos.castling & 4) and b[61] < 0 and b[62] < 0 and b[60] == 11 and b[63] == 9:
            if (not is_attacked(b, 60, 0) and not is_attacked(b, 61, 0)
                    and not is_attacked(b, 62, 0)):
                append((60, 62, 0))
        if (pos.castling & 8) and b[59] < 0 and b[58] < 0 and b[57] < 0 and b[60] == 11 and b[56] == 9:
            if (not is_attacked(b, 60, 0) and not is_attacked(b, 59, 0)
                    and not is_attacked(b, 58, 0)):
                append((60, 58, 0))

    return moves


def perft(pos, depth):
    if depth == 0:
        return 1
    total = 0
    us = pos.stm
    them = us ^ 1
    for m in gen_moves(pos):
        make_move(pos, m)
        if not is_attacked(pos.board, pos.king_sq[us], them):
            total += perft(pos, depth - 1)
        unmake_move(pos)
    return total


# ---------------------------------------------------------------------------
# Search state
# ---------------------------------------------------------------------------
tt = {}
nodes = 0
deadline = float('inf')
stop_flag = False
killers = [[None, None] for _ in range(128)]
history = [0] * 4096
INFV = INF
last_depth = 0
quit_flag = False
pending_lines = []


def poll_stdin():
    global stop_flag, quit_flag
    try:
        while select.select([sys.stdin], [], [], 0)[0]:
            line = sys.stdin.readline()
            if not line:
                return
            line = line.rstrip('\n')
            toks = line.split()
            if toks and toks[0] == 'stop':
                stop_flag = True
            elif toks and toks[0] == 'quit':
                quit_flag = True
            else:
                pending_lines.append(line)
    except Exception:
        pass


def qsearch(pos, alpha, beta, ply):
    global nodes
    nodes += 1
    if (nodes & 511) == 0:
        if stop_flag or quit_flag or time.monotonic() > deadline:
            raise TimeUp
        poll_stdin()
    if ply >= 30:
        return pos.eval if pos.stm == 0 else -pos.eval
    us = pos.stm
    them = us ^ 1
    if pos.halfmove >= 100:
        return 0
    in_check = is_attacked(pos.board, pos.king_sq[us], them)
    if not in_check:
        stand = pos.eval if us == 0 else -pos.eval
        if stand >= beta:
            return stand
        if stand > alpha:
            alpha = stand
        moves = gen_moves(pos, True)
    else:
        moves = gen_moves(pos, False)
    if not moves:
        if in_check:
            return -MATE + ply
        return alpha
    k = killers[ply] if ply < len(killers) else None
    scored = order_moves(pos, moves, None, k, ply)
    a = alpha
    legal = 0
    for _sc, m in scored:
        make_move(pos, m)
        if is_attacked(pos.board, pos.king_sq[us], them):
            unmake_move(pos)
            continue
        legal += 1
        try:
            score = -qsearch(pos, -beta, -a, ply + 1)
        finally:
            unmake_move(pos)
        if score >= beta:
            return beta
        if score > a:
            a = score
    return a


def order_moves(pos, moves, tt_move, killer, ply):
    b = pos.board
    ep = pos.ep
    hist = history
    scored = []
    for m in moves:
        frm, to, promo = m
        if m == tt_move:
            scored.append((1 << 30, m))
            continue
        p = b[frm]
        tp = p % 6
        if promo:
            sc = 900000 + PROMO_VAL[promo]
        else:
            victim = b[to]
            if victim < 0 and p == 0 and to == ep and (frm & 7) != (to & 7):
                victim = 6 if p == 0 else 0
            if victim >= 0:
                sc = 800000 + MAT[victim % 6] * 16 - MAT[tp]
            elif killer is not None and m == killer[0]:
                sc = 700000
            elif killer is not None and m == killer[1]:
                sc = 650000
            else:
                sc = hist[(frm << 6) | to]
        scored.append((sc, m))
    scored.sort(key=lambda x: x[0], reverse=True)
    return scored


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------
def negamax(pos, depth, alpha, beta, ply):
    global nodes
    nodes += 1
    if (nodes & 511) == 0:
        if stop_flag or quit_flag or time.monotonic() > deadline:
            raise TimeUp
        poll_stdin()
    if pos.halfmove >= 100:
        return 0
    if depth <= 0:
        return qsearch(pos, alpha, beta, ply)
    us = pos.stm
    them = us ^ 1
    in_check = is_attacked(pos.board, pos.king_sq[us], them)
    if in_check and depth < 12 and ply < 40:
        depth += 1
    h = pos.hash
    if h in pos.seen:
        return 0
    e = tt.get(h)
    if e is not None:
        ed, esc, efl, emv = e
        if ed >= depth:
            if efl == 0:
                return esc
            if efl == 1 and esc >= beta:
                return esc
            if efl == 2 and esc <= alpha:
                return esc
    if depth >= 3 and not in_check and pos.halfmove < 100:
        npc = pos.npc[us]
        if npc[1] or npc[2] or npc[3] or npc[4] or npc[5]:
            old = make_null(pos)
            try:
                score = -negamax(pos, depth - 3, -beta, -beta + 1, ply + 1)
            finally:
                unmake_null(pos, old)
            if score >= beta:
                return beta
    a0 = alpha
    b0 = beta
    moves = gen_moves(pos)
    tt_move = e[3] if e is not None else None
    k = killers[ply] if ply < len(killers) else None
    scored = order_moves(pos, moves, tt_move, k, ply)
    best = -INFV
    bmove = None
    legal = 0
    for i, (_sc, m) in enumerate(scored):
        victim = pos.board[m[1]]
        promo = m[2]
        is_quiet = victim < 0 and promo == 0
        make_move(pos, m)
        if is_attacked(pos.board, pos.king_sq[us], them):
            unmake_move(pos)
            continue
        legal += 1
        pos.seen.append(h)
        try:
            if is_quiet and depth >= 3 and i >= 3 and not in_check:
                r = 1 if depth < 6 else 2
                score = -negamax(pos, depth - 1 - r, -alpha - 1, -alpha, ply + 1)
                if score > alpha:
                    score = -negamax(pos, depth - 1, -beta, -alpha, ply + 1)
            else:
                score = -negamax(pos, depth - 1, -beta, -alpha, ply + 1)
        finally:
            pos.seen.pop()
            unmake_move(pos)
        if score > best:
            best = score
            bmove = m
        if score > alpha:
            alpha = score
        if alpha >= beta:
            if victim >= 0:
                history[(m[0] << 6) | m[1]] += depth * depth
            if ply < len(killers):
                killers[ply][1] = killers[ply][0]
                killers[ply][0] = m
            break
    if legal == 0:
        return -MATE + ply if in_check else 0
    if best <= a0:
        flag = 2
    elif best >= b0:
        flag = 1
    else:
        flag = 0
    tt[h] = (depth, best, flag, bmove)
    if len(tt) > 400000:
        tt.clear()
    return best


def make_null(pos):
    old = (pos.stm, pos.ep, pos.hash)
    pos.stm ^= 1
    pos.hash ^= HASH_SIDE
    if pos.ep != -1:
        pos.hash ^= HASH_EP[pos.ep]
    pos.ep = -1
    return old


def unmake_null(pos, old):
    pos.stm, pos.ep, pos.hash = old


def negamax_root(pos, depth):
    us = pos.stm
    moves = gen_moves(pos)
    if not moves:
        return -MATE, None
    prev = root_best[0]
    tt_move = None
    e = tt.get(pos.hash)
    if e is not None:
        tt_move = e[3]
    moves = order_moves(pos, moves, tt_move, None, 0)
    if prev is not None and prev in moves:
        moves.remove(prev)
        moves.insert(0, prev)
    alpha = -INFV
    beta = INFV
    best = -INFV
    bmove = None
    legal = 0
    for _sc, m in moves:
        if stop_flag or quit_flag or time.monotonic() > deadline:
            raise TimeUp
        make_move(pos, m)
        if is_attacked(pos.board, pos.king_sq[us], us ^ 1):
            unmake_move(pos)
            continue
        legal += 1
        try:
            score = -negamax(pos, depth - 1, -beta, -alpha, 1)
        finally:
            unmake_move(pos)
        if score > best:
            best = score
            bmove = m
        if score > alpha:
            alpha = score
        if alpha >= beta:
            break
    if legal == 0:
        return -MATE, None
    tt[pos.hash] = (depth, best, 0, bmove)
    return best, bmove


root_best = [None]


def find_best_move(pos, limit, max_depth=None):
    global deadline, stop_flag, nodes, root_best, last_depth
    nodes = 0
    deadline = time.monotonic() + max(0.001, limit)
    stop_flag = False
    root_best[0] = None
    last_depth = 0
    pos.seen = list(pos.game_hashes[:-1])
    best_move = None
    maxd = max_depth if max_depth is not None else 64
    for d in range(1, maxd + 1):
        if stop_flag or quit_flag:
            break
        if time.monotonic() >= deadline:
            break
        try:
            score, move = negamax_root(pos, d)
        except TimeUp:
            break
        if move is None:
            break
        best_move = move
        root_best[0] = move
        last_depth = d
        if stop_flag or quit_flag or time.monotonic() >= deadline:
            break
    if best_move is None:
        us = pos.stm
        for m in gen_moves(pos):
            make_move(pos, m)
            legal = not is_attacked(pos.board, pos.king_sq[us], us ^ 1)
            unmake_move(pos)
            if legal:
                best_move = m
                break
    return best_move


# ---------------------------------------------------------------------------
# UCI
# ---------------------------------------------------------------------------
START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def parse_position(tokens):
    global pos
    if len(tokens) < 2:
        return
    if tokens[1] == 'startpos':
        fen = START_FEN
        tail = tokens[2:]
        if tail and tail[0] == 'moves':
            moves = tail[1:]
        else:
            moves = []
    elif tokens[1] == 'fen':
        try:
            mi = tokens.index('moves')
        except ValueError:
            mi = len(tokens)
        fen = ' '.join(tokens[2:mi])
        moves = tokens[mi + 1:] if mi < len(tokens) else []
    else:
        return
    if fen == '-':
        return
    p = Position()
    set_position(p, fen)
    pos = p
    # apply moves
    for mv in moves:
        try:
            frm = (ord(mv[0]) - 97) + (int(mv[1]) - 1) * 8
            to = (ord(mv[2]) - 97) + (int(mv[3]) - 1) * 8
            promo = 0
            if len(mv) > 4:
                c = mv[4].lower()
                promo = {'n': 1, 'b': 2, 'r': 3, 'q': 4}[c]
            found = None
            for m in gen_moves(pos):
                if m[0] == frm and m[1] == to and m[2] == promo:
                    found = m
                    break
            if found is None:
                # maybe promotion specified without piece; try queen
                if promo == 0 and mv[0] == mv[2]:
                    pass
                break
            make_move(pos, found)
            pos.game_hashes.append(pos.hash)
        except Exception:
            break


def square_name(sq):
    return chr(97 + (sq & 7)) + str((sq >> 3) + 1)


def move_to_uci(m):
    frm, to, promo = m
    s = square_name(frm) + square_name(to)
    if promo:
        s += PROMO_CHAR[promo]
    return s


def do_go(tok):
    global deadline, stop_flag, nodes
    movetime = None
    depth = None
    wtime = btime = winc = binc = movestogo = None
    infinite = False
    i = 1
    while i < len(tok):
        a = tok[i]
        if a == 'movetime':
            movetime = int(tok[i + 1]); i += 2
        elif a == 'depth':
            depth = int(tok[i + 1]); i += 2
        elif a == 'wtime':
            wtime = int(tok[i + 1]); i += 2
        elif a == 'btime':
            btime = int(tok[i + 1]); i += 2
        elif a == 'winc':
            winc = int(tok[i + 1]); i += 2
        elif a == 'binc':
            binc = int(tok[i + 1]); i += 2
        elif a == 'movestogo':
            movestogo = int(tok[i + 1]); i += 2
        elif a == 'infinite':
            infinite = True; i += 1
        else:
            i += 1

    us = pos.stm
    if movetime is not None:
        limit = max(0.005, movetime / 1000.0 - 0.015)
    elif infinite:
        limit = 1e9
    elif depth is not None:
        limit = 60.0
    else:
        if wtime is None:
            wtime = 1000
        if btime is None:
            btime = 1000
        if winc is None:
            winc = 0
        if binc is None:
            binc = 0
        if movestogo is None:
            movestogo = 40
        rem = (wtime if us == 0 else btime) / 1000.0
        inc = (winc if us == 0 else binc) / 1000.0
        if movestogo <= 0:
            movestogo = 1
        b = (rem + 2.0 * inc) / (movestogo + 1) * 4.0
        b = min(b, rem - 0.1)
        limit = max(0.005, b)
    deadline = time.monotonic() + limit
    stop_flag = False
    nodes = 0

    mv = find_best_move(pos, limit, depth)
    if quit_flag:
        return
    if mv is None:
        print("bestmove 0000")
        sys.stdout.flush()
        return
    try:
        make_move(pos, mv)
        pos.game_hashes.append(pos.hash)
        pos.seen = list(pos.game_hashes)
    except Exception:
        pass
    print("bestmove " + move_to_uci(mv))
    sys.stdout.flush()


def handle(toks):
    global stop_flag, quit_flag, tt, killers, history
    if not toks:
        return
    cmd = toks[0]
    if cmd == 'uci':
        print("id name PyChess")
        print("uciok")
    elif cmd == 'isready':
        print("readyok")
        sys.stdout.flush()
    elif cmd == 'ucinewgame':
        tt = {}
        killers = [[None, None] for _ in range(128)]
        history = [0] * 4096
        pos = Position()
        root_best[0] = None
    elif cmd == 'position':
        parse_position(toks)
    elif cmd == 'go':
        do_go(toks)
    elif cmd == 'stop':
        stop_flag = True
    elif cmd == 'quit':
        quit_flag = True
    elif cmd in ('setoption', 'debug', 'register', 'ponderhit', 'ponder'):
        pass


def main():
    global pos, tt, killers, history, quit_flag, pending_lines
    pos = Position()
    tt = {}
    killers = [[None, None] for _ in range(128)]
    history = [0] * 4096
    while True:
        if quit_flag:
            break
        line = sys.stdin.readline()
        if not line:
            break
        toks = line.split()
        if not toks:
            continue
        handle(toks)
        sys.stdout.flush()
        if quit_flag:
            break
        for pl in pending_lines:
            handle(pl.split())
        pending_lines = []
        if quit_flag:
            break


if __name__ == '__main__':
    main()