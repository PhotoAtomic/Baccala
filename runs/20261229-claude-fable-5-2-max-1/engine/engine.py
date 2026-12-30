#!/usr/bin/env python3
# Single-file UCI chess engine, standard library only.
import sys, os, time, select, gc, math, random

gc.disable()
sys.setrecursionlimit(20000)

INF = 32767
MATE = 32000
MATE_B = 31000
MAXPLY = 96
START_FEN = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'
PIECE_CHARS = '.PNBRQK..pnbrqk'
SQN = [chr(97 + (s & 7)) + chr(49 + (s >> 3)) for s in range(64)]

# ---------------------------------------------------------------- eval tables
MGV = (0, 82, 337, 365, 477, 1025, 0)
EGV = (0, 94, 281, 297, 512, 936, 0)
MG_T = {
1: (0, 0, 0, 0, 0, 0, 0, 0,
    98, 134, 61, 95, 68, 126, 34, -11,
    -6, 7, 26, 31, 65, 56, 25, -20,
    -14, 13, 6, 21, 23, 12, 17, -23,
    -27, -2, -5, 12, 17, 6, 10, -25,
    -26, -4, -4, -10, 3, 3, 33, -12,
    -35, -1, -20, -23, -15, 24, 38, -22,
    0, 0, 0, 0, 0, 0, 0, 0),
2: (-167, -89, -34, -49, 61, -97, -15, -107,
    -73, -41, 72, 36, 23, 62, 7, -17,
    -47, 60, 37, 65, 84, 129, 73, 44,
    -9, 17, 19, 53, 37, 69, 18, 22,
    -13, 4, 16, 13, 28, 19, 21, -8,
    -23, -9, 12, 10, 19, 17, 25, -16,
    -29, -53, -12, -3, -1, 18, -14, -19,
    -105, -21, -58, -33, -17, -28, -19, -23),
3: (-29, 4, -82, -37, -25, -42, 7, -8,
    -26, 16, -18, -13, 30, 59, 18, -47,
    -16, 37, 43, 40, 35, 50, 37, -2,
    -4, 5, 19, 50, 37, 37, 7, -2,
    -6, 13, 13, 26, 34, 12, 10, 4,
    0, 15, 15, 15, 14, 27, 18, 10,
    4, 15, 16, 0, 7, 21, 33, 1,
    -33, -3, -14, -21, -13, -12, -39, -21),
4: (32, 42, 32, 51, 63, 9, 31, 43,
    27, 32, 58, 62, 80, 67, 26, 44,
    -5, 19, 26, 36, 17, 45, 61, 16,
    -24, -11, 7, 26, 24, 35, -8, -20,
    -36, -26, -12, -1, 9, -7, 6, -23,
    -45, -25, -16, -17, 3, 0, -5, -33,
    -44, -16, -20, -9, -1, 11, -6, -71,
    -19, -13, 1, 17, 16, 7, -37, -26),
5: (-28, 0, 29, 12, 59, 44, 43, 45,
    -24, -39, -5, 1, -16, 57, 28, 54,
    -13, -17, 7, 8, 29, 56, 47, 57,
    -27, -27, -16, -16, -1, 17, -2, 1,
    -9, -26, -9, -10, -2, -4, 3, -3,
    -14, 2, -11, -2, -5, 2, 14, 5,
    -35, -8, 11, 2, 8, 15, -3, 1,
    -1, -18, -9, 10, -15, -25, -31, -50),
6: (-65, 23, 16, -15, -56, -34, 2, 13,
    29, -1, -20, -7, -8, -4, -38, -29,
    -9, 24, 2, -16, -20, 6, 22, -22,
    -17, -20, -12, -27, -30, -25, -14, -36,
    -49, -1, -27, -39, -46, -44, -33, -51,
    -14, -14, -22, -46, -44, -30, -15, -27,
    1, 7, -8, -64, -43, -16, 9, 8,
    -15, 36, 12, -54, 8, -28, 24, 14),
}
EG_T = {
1: (0, 0, 0, 0, 0, 0, 0, 0,
    178, 173, 158, 134, 147, 132, 165, 187,
    94, 100, 85, 67, 56, 53, 82, 84,
    32, 24, 13, 5, -2, 4, 17, 17,
    13, 9, -3, -7, -7, -8, 3, -1,
    4, 7, -6, 1, 0, -5, -1, -8,
    13, 8, 8, 10, 13, 0, 2, -7,
    0, 0, 0, 0, 0, 0, 0, 0),
2: (-58, -38, -13, -28, -31, -27, -63, -99,
    -25, -8, -25, -2, -9, -25, -24, -52,
    -24, -20, 10, 9, -1, -9, -19, -41,
    -17, 3, 22, 22, 22, 11, 8, -18,
    -18, -6, 16, 25, 16, 17, 4, -18,
    -23, -3, -1, 15, 10, -3, -20, -22,
    -42, -20, -10, -5, -2, -20, -23, -44,
    -29, -51, -23, -15, -22, -18, -50, -64),
3: (-14, -21, -11, -8, -7, -9, -17, -24,
    -8, -4, 7, -12, -3, -13, -4, -14,
    2, -8, 0, -1, -2, 6, 0, 4,
    -3, 9, 12, 9, 14, 10, 3, 2,
    -6, 3, 13, 19, 7, 10, -3, -9,
    -12, -3, 8, 10, 13, 3, -7, -15,
    -14, -18, -7, -1, 4, -9, -15, -27,
    -23, -9, -23, -5, -9, -16, -5, -17),
4: (13, 10, 18, 15, 12, 12, 8, 5,
    11, 13, 13, 11, -3, 3, 8, 3,
    7, 7, 7, 5, 4, -3, -5, -3,
    4, 3, 13, 1, 2, 1, -1, 2,
    3, 5, 8, 4, -5, -6, -8, -11,
    -4, 0, -5, -1, -7, -12, -8, -16,
    -6, -6, 0, 2, -9, -9, -11, -3,
    -9, 2, 3, -1, -5, -13, 4, -20),
5: (-9, 22, 22, 27, 27, 19, 10, 20,
    -17, 20, 32, 41, 58, 25, 30, 0,
    -20, 6, 9, 49, 47, 35, 19, 9,
    3, 22, 24, 45, 57, 40, 57, 36,
    -18, 28, 19, 47, 31, 34, 39, 23,
    -16, -27, 15, 6, 9, 17, 10, 5,
    -22, -23, -30, -16, -16, -23, -36, -32,
    -33, -28, -22, -43, -5, -32, -20, -41),
6: (-74, -35, -18, -18, -11, 15, 4, -17,
    -12, 17, 14, 17, 17, 38, 23, 11,
    10, 17, 23, 15, 20, 45, 44, 13,
    -8, 22, 24, 27, 26, 33, 26, 3,
    -18, -4, 21, 24, 27, 23, 9, -11,
    -19, -3, 11, 21, 23, 16, 7, -9,
    -27, -11, 4, 13, 14, 4, -5, -17,
    -53, -34, -21, -11, -28, -14, -24, -43),
}
PST = [[0] * 64 for _ in range(16)]
for _pt in range(1, 7):
    for _sq in range(64):
        PST[_pt][_sq] = (MGV[_pt] + MG_T[_pt][_sq ^ 56]) * 65536 + EGV[_pt] + EG_T[_pt][_sq ^ 56]
        PST[_pt | 8][_sq] = -((MGV[_pt] + MG_T[_pt][_sq]) * 65536 + EGV[_pt] + EG_T[_pt][_sq])
PHASE = [0, 0, 1, 1, 2, 4, 0, 0, 0, 0, 1, 1, 2, 4, 0, 0]
SV = (0, 100, 320, 330, 500, 900, 20000, 0)

# ---------------------------------------------------------------- geometry tables
KNIGHT_SQ = []; KING_SQ = []; B_RAYS = []; R_RAYS = []
KN_MV = []; K_MV = []
LRAY = [[None] * 64 for _ in range(64)]
LKIND = [[0] * 64 for _ in range(64)]
BETW = [[()] * 64 for _ in range(64)]
BMASK = [[0] * 64 for _ in range(64)]
NATT = [[False] * 64 for _ in range(64)]
PAWN_ATT = [[None] * 64, [None] * 64]
ADJ = []
for _sq in range(64):
    _f = _sq & 7; _r = _sq >> 3
    _kn = []
    for _df, _dr in ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)):
        if 0 <= _f + _df < 8 and 0 <= _r + _dr < 8:
            _kn.append((_r + _dr) * 8 + _f + _df)
    KNIGHT_SQ.append(tuple(_kn))
    KN_MV.append(tuple((t, _sq | t << 6) for t in _kn))
    for _t in _kn:
        NATT[_sq][_t] = True
    _kg = []
    _rb = []; _rr = []
    for _df, _dr, _kd in ((1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 2), (1, -1, 2), (-1, 1, 2), (-1, -1, 2)):
        _ray = []
        _ff = _f + _df; _r2 = _r + _dr
        while 0 <= _ff < 8 and 0 <= _r2 < 8:
            _ray.append(_r2 * 8 + _ff)
            _ff += _df; _r2 += _dr
        if _ray:
            _kg.append(_ray[0])
            _tup = tuple(_ray)
            (_rr if _kd == 1 else _rb).append(_tup)
            for _i, _t in enumerate(_tup):
                LRAY[_sq][_t] = _tup
                LKIND[_sq][_t] = _kd
                BETW[_sq][_t] = _tup[:_i]
                BMASK[_sq][_t] = sum(1 << x for x in _tup[:_i])
    KING_SQ.append(tuple(_kg))
    K_MV.append(tuple((t, _sq | t << 6) for t in _kg))
    B_RAYS.append(tuple(_rb)); R_RAYS.append(tuple(_rr))
    PAWN_ATT[0][_sq] = tuple(x for x in ((_sq + 7) if _f > 0 and _r < 7 else -1, (_sq + 9) if _f < 7 and _r < 7 else -1) if x >= 0)
    PAWN_ATT[1][_sq] = tuple(x for x in ((_sq - 9) if _f > 0 and _r > 0 else -1, (_sq - 7) if _f < 7 and _r > 0 else -1) if x >= 0)
    ADJ.append(tuple(x for x in ((_sq - 1) if _f > 0 else -1, (_sq + 1) if _f < 7 else -1) if x >= 0))
PAWN_FROM = [PAWN_ATT[1], PAWN_ATT[0]]   # squares from which a pawn of side attacks sq
Q_RAYS = [B_RAYS[s] + R_RAYS[s] for s in range(64)]
SL_RAYS = [None, None, None, B_RAYS, R_RAYS, Q_RAYS, None]
SL_MV = [None] * 7
for _pt in (3, 4, 5):
    SL_MV[_pt] = [tuple(tuple((t, f | t << 6) for t in ray) for ray in SL_RAYS[_pt][f]) for f in range(64)]
SLT = (0, 0, 0, 2, 1, 3, 0, 0)
SLK = [[SLT[q & 7] if q and (q >> 3) == s else 0 for q in range(16)] for s in (0, 1)]
ENEMY = [[((q & 7) * 8) << 16 if (q & 7) and (q >> 3) != s else 0 for q in range(16)] for s in (0, 1)]
PROMO_KEY = 60 << 16
EP_KEY = 7 << 16
CMASK = [15] * 64
CMASK[4] = 12; CMASK[0] = 13; CMASK[7] = 14; CMASK[60] = 3; CMASK[56] = 7; CMASK[63] = 11
CASTLE_ROOK = {6: (7, 5), 2: (0, 3), 62: (63, 61), 58: (56, 59)}

_rnd = random.Random(20240229)
ZP = [[_rnd.getrandbits(64) for _ in range(64)] for _ in range(16)]
ZSIDE = _rnd.getrandbits(64)
ZC = [_rnd.getrandbits(64) for _ in range(16)]
ZEP = [_rnd.getrandbits(64) for _ in range(64)]

FMASK = [0x0101010101010101 << f for f in range(8)]
ADJF = [(FMASK[f - 1] if f > 0 else 0) | (FMASK[f + 1] if f < 7 else 0) for f in range(8)]
FRONT = [[0] * 64, [0] * 64]
PASSM = [[0] * 64, [0] * 64]
SUPP = [[0] * 64, [0] * 64]
SHIELD1 = [[0] * 64, [0] * 64]
SHIELD2 = [[0] * 64, [0] * 64]
DIST = [[max(abs((a & 7) - (b & 7)), abs((a >> 3) - (b >> 3))) for b in range(64)] for a in range(64)]
for _sq in range(64):
    _f = _sq & 7; _r = _sq >> 3
    for _s2 in range(64):
        _f2 = _s2 & 7; _r2 = _s2 >> 3
        if _f2 == _f:
            if _r2 > _r: FRONT[0][_sq] |= 1 << _s2
            if _r2 < _r: FRONT[1][_sq] |= 1 << _s2
        if abs(_f2 - _f) <= 1:
            if _r2 > _r: PASSM[0][_sq] |= 1 << _s2
            if _r2 < _r: PASSM[1][_sq] |= 1 << _s2
            if _r2 == _r + 1: SHIELD1[0][_sq] |= 1 << _s2
            if _r2 == _r + 2: SHIELD2[0][_sq] |= 1 << _s2
            if _r2 == _r - 1: SHIELD1[1][_sq] |= 1 << _s2
            if _r2 == _r - 2: SHIELD2[1][_sq] |= 1 << _s2
        if abs(_f2 - _f) == 1:
            if _r2 == _r or _r2 == _r - 1: SUPP[0][_sq] |= 1 << _s2
            if _r2 == _r or _r2 == _r + 1: SUPP[1][_sq] |= 1 << _s2
PASS_MG = (0, 0, 2, 8, 20, 40, 65, 0)
PASS_EG = (0, 6, 10, 25, 48, 85, 125, 0)
BPAIR = 25 * 65536 + 45
PT = {}
CNT = [0] * 16
pkey = 0

LMR = [[0] * 64 for _ in range(64)]
for _d in range(1, 64):
    for _n in range(1, 64):
        LMR[_d][_n] = int(0.8 + math.log(_d) * math.log(_n) / 2.4)

# ---------------------------------------------------------------- position state
board = [0] * 64
PCS = [set(), set()]
KSQ = [4, 60]
NPM = [0, 0]
UNDO = []
key = 0; score = 0; phase = 0; castle = 0; ep = -1; half = 0; side = 0
game_keys = []

TT = {}
TT_OLD = {}
TT_LIMIT = 600000
HIST = [[0] * 4096, [0] * 4096]
KILLERS = [[0, 0] for _ in range(MAXPLY + 8)]
EVS = [0] * (MAXPLY + 8)
seen = set()
nodes = 0
deadline = 0.0
max_nodes = 0
infinite = False
quit_flag = False
root_moves = []
root_best = 0
root_nodes = {}


class TimeUp(Exception):
    pass


def out(s):
    sys.stdout.write(s + '\n')
    sys.stdout.flush()


def set_fen(fen):
    global key, score, phase, castle, ep, half, side, pkey
    parts = fen.split()
    pk = 0
    for i in range(16):
        CNT[i] = 0
    for i in range(64):
        board[i] = 0
    PCS[0].clear(); PCS[1].clear()
    NPM[0] = NPM[1] = 0
    del UNDO[:]
    k = 0; s = 0; ph = 0
    for ri, row in enumerate(parts[0].split('/')):
        r = 7 - ri; fl = 0
        for ch in row:
            if ch.isdigit():
                fl += int(ch)
            else:
                p = PIECE_CHARS.index(ch)
                sq = r * 8 + fl
                board[sq] = p
                PCS[p >> 3].add(sq)
                k ^= ZP[p][sq]; s += PST[p][sq]; ph += PHASE[p]
                CNT[p] += 1
                if p & 7 == 6:
                    KSQ[p >> 3] = sq
                    pk ^= ZP[p][sq]
                elif p & 7 > 1:
                    NPM[p >> 3] += 1
                else:
                    pk ^= ZP[p][sq]
                fl += 1
    side = 1 if len(parts) > 1 and parts[1] == 'b' else 0
    if side:
        k ^= ZSIDE
    castle = 0
    cs = parts[2] if len(parts) > 2 else '-'
    if 'K' in cs and board[4] == 6 and board[7] == 4: castle |= 1
    if 'Q' in cs and board[4] == 6 and board[0] == 4: castle |= 2
    if 'k' in cs and board[60] == 14 and board[63] == 12: castle |= 4
    if 'q' in cs and board[60] == 14 and board[56] == 12: castle |= 8
    k ^= ZC[castle]
    ep = -1
    if len(parts) > 3 and parts[3] != '-' and len(parts[3]) == 2:
        e = (ord(parts[3][0]) - 97) + (ord(parts[3][1]) - 49) * 8
        if 0 <= e < 64 and not board[e]:
            for a in PAWN_FROM[side][e]:
                if board[a] == (1 | side << 3):
                    ep = e
                    k ^= ZEP[e]
                    break
    half = 0
    if len(parts) > 4:
        try:
            half = int(parts[4])
        except ValueError:
            half = 0
    key = k; score = s; phase = ph; pkey = pk
    del game_keys[:]
    game_keys.append(key)


def attacked(sq, by):
    b = board
    o = by << 3
    P = 1 | o
    for s in PAWN_FROM[by][sq]:
        if b[s] == P:
            return True
    N = 2 | o
    for s in KNIGHT_SQ[sq]:
        if b[s] == N:
            return True
    Q = 5 | o
    B = 3 | o
    for ray in B_RAYS[sq]:
        for s in ray:
            q = b[s]
            if q:
                if q == B or q == Q:
                    return True
                break
    R = 4 | o
    for ray in R_RAYS[sq]:
        for s in ray:
            q = b[s]
            if q:
                if q == R or q == Q:
                    return True
                break
    K = 6 | o
    for s in KING_SQ[sq]:
        if b[s] == K:
            return True
    return False


def check_mask(ksq, by):
    # bitmask of squares a non-king move may go to in order to answer the check
    b = board
    o = by << 3
    n = 0; mask = 0
    P = 1 | o
    for s in PAWN_FROM[by][ksq]:
        if b[s] == P:
            n += 1; mask |= 1 << s
    N = 2 | o
    for s in KNIGHT_SQ[ksq]:
        if b[s] == N:
            n += 1; mask |= 1 << s
    Q = 5 | o
    B = 3 | o
    bm = BMASK[ksq]
    for ray in B_RAYS[ksq]:
        for s in ray:
            q = b[s]
            if q:
                if q == B or q == Q:
                    n += 1; mask |= bm[s] | 1 << s
                break
    R = 4 | o
    for ray in R_RAYS[ksq]:
        for s in ray:
            q = b[s]
            if q:
                if q == R or q == Q:
                    n += 1; mask |= bm[s] | 1 << s
                break
    if n == 1:
        return mask
    return 0 if n else -1


def pdef(t, by):
    P = 1 | by << 3
    b = board
    for s in PAWN_FROM[by][t]:
        if b[s] == P:
            return True
    return False


def lva(t, stm):
    # square of the least valuable piece of stm attacking t, or -1
    b = board
    o = stm << 3
    P = 1 | o
    for s in PAWN_FROM[stm][t]:
        if b[s] == P:
            return s
    N = 2 | o
    for s in KNIGHT_SQ[t]:
        if b[s] == N:
            return s
    Q = 5 | o
    B = 3 | o
    qs = -1
    for ray in B_RAYS[t]:
        for s in ray:
            q = b[s]
            if q:
                if q == B:
                    return s
                if q == Q:
                    qs = s
                break
    R = 4 | o
    for ray in R_RAYS[t]:
        for s in ray:
            q = b[s]
            if q:
                if q == R:
                    return s
                if q == Q:
                    qs = s
                break
    if qs >= 0:
        return qs
    K = 6 | o
    for s in KING_SQ[t]:
        if b[s] == K:
            return s
    return -1


def see(f, t):
    # static exchange evaluation of the capture/move f->t for the side to move
    b = board
    stm = side ^ 1
    p = b[f]
    g = SV[b[t] & 7]
    cur = SV[p & 7]
    b[f] = 0
    a = lva(t, stm)
    if a < 0:
        b[f] = p
        return g
    gain = [g]
    rem = [f, p]
    while True:
        g = cur - g
        gain.append(g)
        q = b[a]
        cur = SV[q & 7]
        rem.append(a); rem.append(q)
        b[a] = 0
        stm ^= 1
        a = lva(t, stm)
        if a < 0:
            break
        if cur >= 20000:
            gain.pop()
            break
    i = len(rem) - 2
    while i >= 0:
        b[rem[i]] = rem[i + 1]
        i -= 2
    i = len(gain) - 1
    while i > 0:
        if -gain[i] < gain[i - 1]:
            gain[i - 1] = -gain[i]
        i -= 1
    return gain[0]


def gives_check(f, t, p):
    # exact for non-special moves (no promotion / en passant / castling), before the move is made
    us = side
    ek = KSQ[us ^ 1]
    b = board
    pt = p & 7
    if pt == 2:
        if NATT[ek][t]:
            return True
    elif pt == 1:
        if t in PAWN_FROM[us][ek]:
            return True
    elif pt != 6:
        if LKIND[ek][t] & SLT[pt]:
            for s in BETW[ek][t]:
                if b[s]:
                    break
            else:
                return True
    lr = LRAY[ek]
    ray = lr[f]
    if ray and lr[t] is not ray:
        for s in ray:
            q = b[s]
            if q and s != f:
                if SLK[us][q] & LKIND[ek][f]:
                    return True
                return False
    return False


def make(m):
    global key, score, phase, castle, ep, half, side, pkey
    b = board
    f = m & 63
    t = m >> 6 & 63
    p = b[f]
    cap = b[t]
    us = side
    UNDO.append((key, score, phase, castle, ep, half, cap, pkey))
    k = key ^ ZSIDE
    if ep >= 0:
        k ^= ZEP[ep]
        ep = -1
    zr = ZP[p]; pr = PST[p]
    k ^= zr[f] ^ zr[t]
    s = score + pr[t] - pr[f]
    own = PCS[us]
    own.remove(f); own.add(t)
    b[f] = 0; b[t] = p
    pt = p & 7
    if cap:
        k ^= ZP[cap][t]
        s -= PST[cap][t]
        phase -= PHASE[cap]
        PCS[us ^ 1].remove(t)
        CNT[cap] -= 1
        if cap & 7 > 1:
            NPM[us ^ 1] -= 1
        else:
            pkey ^= ZP[cap][t]
        half = 0
    elif pt == 1:
        half = 0
    else:
        half += 1
    if castle:
        nc = castle & CMASK[f] & CMASK[t]
        if nc != castle:
            k ^= ZC[castle] ^ ZC[nc]
            castle = nc
    if pt == 1:
        pkey ^= zr[f] ^ zr[t]
        d = t - f
        if d == 16 or d == -16:
            epn = 9 if us == 0 else 1
            for a in ADJ[t]:
                if b[a] == epn:
                    ep = (f + t) >> 1
                    k ^= ZEP[ep]
                    break
        elif m >= 4096:
            if m & 0x8000:
                c = t - 8 if us == 0 else t + 8
                cp = b[c]
                b[c] = 0
                k ^= ZP[cp][c]
                pkey ^= ZP[cp][c]
                CNT[cp] -= 1
                s -= PST[cp][c]
                PCS[us ^ 1].remove(c)
            else:
                np_ = (m >> 12) | (us << 3)
                b[t] = np_
                pkey ^= zr[t]
                CNT[p] -= 1; CNT[np_] += 1
                k ^= zr[t] ^ ZP[np_][t]
                s += PST[np_][t] - pr[t]
                phase += PHASE[np_]
                NPM[us] += 1
    elif pt == 6:
        KSQ[us] = t
        pkey ^= zr[f] ^ zr[t]
        if m >= 4096:
            rf, rt = CASTLE_ROOK[t]
            r = b[rf]
            b[rf] = 0; b[rt] = r
            zr = ZP[r]; k ^= zr[rf] ^ zr[rt]
            pr = PST[r]; s += pr[rt] - pr[rf]
            own.remove(rf); own.add(rt)
    key = k; score = s; side = us ^ 1


def unmake(m):
    global key, score, phase, castle, ep, half, side, pkey
    b = board
    us = side ^ 1
    side = us
    f = m & 63
    t = m >> 6 & 63
    p = b[t]
    key, score, phase, castle, ep, half, cap, pkey = UNDO.pop()
    own = PCS[us]
    own.remove(t); own.add(f)
    if m >= 4096:
        if m & 0x8000:
            if p & 7 == 1:
                c = t - 8 if us == 0 else t + 8
                b[c] = 9 if us == 0 else 1
                CNT[b[c]] += 1
                PCS[us ^ 1].add(c)
            else:
                rf, rt = CASTLE_ROOK[t]
                b[rf] = b[rt]; b[rt] = 0
                own.remove(rt); own.add(rf)
        else:
            CNT[p] -= 1
            p = 1 | (us << 3)
            CNT[p] += 1
            NPM[us] -= 1
    b[f] = p
    b[t] = cap
    if cap:
        CNT[cap] += 1
        PCS[us ^ 1].add(t)
        if cap & 7 > 1:
            NPM[us ^ 1] += 1
    if p & 7 == 6:
        KSQ[us] = f


def gen_all(in_check):
    b = board; us = side
    en = ENEMY[us]
    caps = []; quiets = []
    ca = caps.append; qa = quiets.append
    epsq = ep
    patt = PAWN_ATT[us]
    if us == 0:
        fwd = 8; prom_r = 6; start_r = 1
    else:
        fwd = -8; prom_r = 1; start_r = 6
    for f in PCS[us]:
        pt = b[f] & 7
        if pt == 1:
            t = f + fwd
            r = f >> 3
            if r == prom_r:
                if not b[t]:
                    m = f | t << 6
                    ca(PROMO_KEY + m + 0x5000); qa(m + 0x2000); qa(m + 0x4000); qa(m + 0x3000)
                for t in patt[f]:
                    q = b[t]
                    if en[q]:
                        m = f | t << 6
                        ca(PROMO_KEY + en[q] + m + 0x5000); qa(m + 0x2000); qa(m + 0x4000); qa(m + 0x3000)
            else:
                if not b[t]:
                    qa(f | t << 6)
                    if r == start_r and not b[t + fwd]:
                        qa(f | (t + fwd) << 6)
                for t in patt[f]:
                    q = b[t]
                    if q:
                        if en[q]:
                            ca(en[q] - 65536 + (f | t << 6))
                    elif t == epsq:
                        ca(EP_KEY + (f | t << 6 | 0x8000))
        elif pt == 2:
            for t, m in KN_MV[f]:
                q = b[t]
                if not q:
                    qa(m)
                elif en[q]:
                    ca(en[q] - 131072 + m)
        elif pt == 6:
            for t, m in K_MV[f]:
                q = b[t]
                if not q:
                    qa(m)
                elif en[q]:
                    ca(en[q] - 393216 + m)
        else:
            lva = pt << 16
            for ray in SL_MV[pt][f]:
                for t, m in ray:
                    q = b[t]
                    if q:
                        if en[q]:
                            ca(en[q] - lva + m)
                        break
                    qa(m)
    if castle and not in_check:
        if us == 0:
            if castle & 1 and not b[5] and not b[6] and not attacked(5, 1):
                qa(4 | 6 << 6 | 0x8000)
            if castle & 2 and not b[3] and not b[2] and not b[1] and not attacked(3, 1):
                qa(4 | 2 << 6 | 0x8000)
        else:
            if castle & 4 and not b[61] and not b[62] and not attacked(61, 0):
                qa(60 | 62 << 6 | 0x8000)
            if castle & 8 and not b[59] and not b[58] and not b[57] and not attacked(59, 0):
                qa(60 | 58 << 6 | 0x8000)
    return caps, quiets


def gen_caps():
    b = board; us = side
    en = ENEMY[us]
    caps = []
    ca = caps.append
    epsq = ep
    patt = PAWN_ATT[us]
    if us == 0:
        fwd = 8; prom_r = 6
    else:
        fwd = -8; prom_r = 1
    for f in PCS[us]:
        pt = b[f] & 7
        if pt == 1:
            if f >> 3 == prom_r:
                t = f + fwd
                if not b[t]:
                    ca(PROMO_KEY + (f | t << 6) + 0x5000)
                for t in patt[f]:
                    q = b[t]
                    if en[q]:
                        ca(PROMO_KEY + en[q] + (f | t << 6) + 0x5000)
            else:
                for t in patt[f]:
                    q = b[t]
                    if q:
                        if en[q]:
                            ca(en[q] - 65536 + (f | t << 6))
                    elif t == epsq:
                        ca(EP_KEY + (f | t << 6 | 0x8000))
        elif pt == 2:
            for t in KNIGHT_SQ[f]:
                q = b[t]
                if q and en[q]:
                    ca(en[q] - 131072 + (f | t << 6))
        elif pt == 6:
            for t in KING_SQ[f]:
                q = b[t]
                if q and en[q]:
                    ca(en[q] - 393216 + (f | t << 6))
        else:
            lva = pt << 16
            for ray in SL_RAYS[pt][f]:
                for t in ray:
                    q = b[t]
                    if q:
                        if en[q]:
                            ca(en[q] - lva + (f | t << 6))
                        break
    return caps


def legal_moves():
    us = side
    caps, quiets = gen_all(attacked(KSQ[us], us ^ 1))
    caps.sort(reverse=True)
    res = []
    for x in caps + quiets:
        m = x & 0xFFFF
        make(m)
        if not attacked(KSQ[us], us ^ 1):
            res.append(m)
        unmake(m)
    return res


def pawn_eval():
    b = board
    wk = KSQ[0]; bk = KSQ[1]
    wp = [s for s in PCS[0] if b[s] == 1]
    bp = [s for s in PCS[1] if b[s] == 9]
    wbb = 0
    for s in wp:
        wbb |= 1 << s
    bbb = 0
    for s in bp:
        bbb |= 1 << s
    mg = 0; eg = 0
    for s in wp:
        r = s >> 3
        fr = FRONT[0][s] & wbb
        if fr:
            mg -= 8; eg -= 18
        elif not PASSM[0][s] & bbb:
            mg += PASS_MG[r]; eg += PASS_EG[r]
            if r >= 3:
                eg += (DIST[bk][s + 8] * 4 - DIST[wk][s + 8] * 2) * (r - 2)
        if not ADJF[s & 7] & wbb:
            mg -= 10; eg -= 10
        elif SUPP[0][s] & wbb:
            mg += 8; eg += 6
    for s in bp:
        r = 7 - (s >> 3)
        fr = FRONT[1][s] & bbb
        if fr:
            mg += 8; eg += 18
        elif not PASSM[1][s] & wbb:
            mg -= PASS_MG[r]; eg -= PASS_EG[r]
            if r >= 3:
                eg -= (DIST[wk][s - 8] * 4 - DIST[bk][s - 8] * 2) * (r - 2)
        if not ADJF[s & 7] & bbb:
            mg += 10; eg += 10
        elif SUPP[1][s] & bbb:
            mg -= 8; eg -= 6
    # king shelter
    f = wk & 7
    if wk < 16:
        mg += 10 * (SHIELD1[0][wk] & wbb).bit_count() + 5 * (SHIELD2[0][wk] & wbb).bit_count()
    if not FMASK[f] & wbb:
        mg -= 14
    if not ADJF[f] & wbb:
        mg -= 8
    f = bk & 7
    if bk >= 48:
        mg -= 10 * (SHIELD1[1][bk] & bbb).bit_count() + 5 * (SHIELD2[1][bk] & bbb).bit_count()
    if not FMASK[f] & bbb:
        mg += 14
    if not ADJF[f] & bbb:
        mg += 8
    v = mg * 65536 + eg
    if len(PT) > 400000:
        PT.clear()
    PT[pkey] = v
    return v


def scale_eg(v):
    # drawish material configurations (leading side has no pawns)
    c = CNT
    if v > 0:
        if c[1]:
            return v
        if not c[4] and not c[5]:
            mi = c[2] + c[3]
            if mi <= 1 or (mi == 2 and c[2] == 2 and not c[9]):
                return v // 16
        if (c[2] + c[3]) * 3 + c[4] * 5 + c[5] * 9 - (c[10] + c[11]) * 3 - c[12] * 5 - c[13] * 9 < 4:
            return v // 4
        return v
    if c[9]:
        return v
    if not c[12] and not c[13]:
        mi = c[10] + c[11]
        if mi <= 1 or (mi == 2 and c[10] == 2 and not c[1]):
            return -(-v // 16)
    if (c[10] + c[11]) * 3 + c[12] * 5 + c[13] * 9 - (c[2] + c[3]) * 3 - c[4] * 5 - c[5] * 9 < 4:
        return -(-v // 4)
    return v


def evaluate():
    s = PT.get(pkey)
    if s is None:
        s = pawn_eval()
    s += score
    if CNT[3] > 1:
        s += BPAIR
    if CNT[11] > 1:
        s -= BPAIR
    eg = ((s + 32768) & 0xFFFF) - 32768
    mg = (s - eg) >> 16
    ph = phase
    if ph > 24:
        ph = 24
    v = (mg * ph + eg * (24 - ph)) // 24
    if ph < 7:
        v = scale_eg(v)
    return (v if side == 0 else -v) + 10


def mv_str(m):
    s = SQN[m & 63] + SQN[m >> 6 & 63]
    pr = m >> 12 & 7
    if pr:
        s += 'nbrq'[pr - 2]
    return s


# ---------------------------------------------------------------- input handling
_inbuf = b''
_pending = []
_eof = False


def _fill(block):
    global _inbuf, _eof
    if _eof:
        return
    if not block:
        try:
            r = select.select([0], [], [], 0)[0]
        except Exception:
            r = []
        if not r:
            return
    try:
        data = os.read(0, 65536)
    except Exception:
        data = b''
    if not data:
        _eof = True
        if _inbuf:
            _pending.append(_inbuf.decode(errors='ignore').strip())
            _inbuf = b''
        return
    _inbuf += data
    while True:
        i = _inbuf.find(b'\n')
        if i < 0:
            break
        _pending.append(_inbuf[:i].decode(errors='ignore').strip())
        _inbuf = _inbuf[i + 1:]


def next_line():
    while not _pending:
        if _eof:
            return None
        _fill(True)
    return _pending.pop(0)


def poll_stop():
    global quit_flag
    _fill(False)
    if _pending:
        keep = []
        stop = False
        for ln in _pending:
            if ln == 'stop':
                stop = True
            elif ln == 'quit':
                stop = True
                quit_flag = True
            elif ln == 'isready':
                out('readyok')
            else:
                keep.append(ln)
        _pending[:] = keep
        if stop:
            return True
    if _eof and infinite:
        return True
    return False


def check_time():
    global TT, TT_OLD
    if deadline and time.time() >= deadline:
        raise TimeUp
    if len(TT) > 1000000:
        TT_OLD = TT
        TT = {}
    if max_nodes and nodes >= max_nodes:
        raise TimeUp
    if poll_stop():
        raise TimeUp


# ---------------------------------------------------------------- search
def qsearch(alpha, beta, ply, in_check):
    global nodes
    nodes += 1
    if not nodes & 511:
        check_time()
    e = TT.get(key)
    if e is None:
        e = TT_OLD.get(key)
    if e is not None:
        ts = e[2]
        if ts > MATE_B:
            ts -= ply
        elif ts < -MATE_B:
            ts += ply
        tf = e[1]
        if tf == 0 or (tf == 1 and ts >= beta) or (tf == 2 and ts <= alpha):
            return ts
    us = side; them = us ^ 1
    b = board
    ksq = KSQ[us]
    if in_check:
        if ply >= MAXPLY:
            return evaluate()
        best = -MATE + ply
        ev = -INF
        caps, quiets = gen_all(True)
        caps.sort(reverse=True)
        mlist = caps + quiets
        evm = check_mask(ksq, them)
    else:
        s = PT.get(pkey)
        if s is None:
            s = pawn_eval()
        s += score
        if CNT[3] > 1:
            s += BPAIR
        if CNT[11] > 1:
            s -= BPAIR
        eg = ((s + 32768) & 0xFFFF) - 32768
        mg = (s - eg) >> 16
        ph = phase
        if ph > 24:
            ph = 24
        ev = (mg * ph + eg * (24 - ph)) // 24
        if ph < 7:
            ev = scale_eg(ev)
        ev = (ev if us == 0 else -ev) + 10
        if ev >= beta:
            return ev
        if ev > alpha:
            alpha = ev
        best = ev
        if ply >= MAXPLY:
            return ev
        mlist = gen_caps()
        mlist.sort(reverse=True)
        evm = 0
    pray = LRAY[ksq]; pkind = LKIND[ksq]; esl = SLK[them]
    for m in mlist:
        m &= 0xFFFF
        f = m & 63; t = m >> 6 & 63
        p = b[f]; pt = p & 7
        if in_check:
            if pt != 6 and m < 4096 and not evm >> t & 1:
                continue
            full = True
            gc = m < 4096 and gives_check(f, t, p)
        elif m < 4096:
            cv = SV[b[t] & 7]
            if ev + cv + 200 <= alpha:
                continue
            if SV[pt] > cv + 50 and (pdef(t, them) or see(f, t) < 0):
                continue
            full = pt == 6
            gc = gives_check(f, t, p)
        else:
            full = pt == 6 or pt == 1 and m & 0x8000
            gc = False
        make(m)
        if full:
            if attacked(KSQ[us], them):
                unmake(m)
                continue
        else:
            ray = pray[f]
            if ray:
                kd = pkind[f]
                for s in ray:
                    q = b[s]
                    if q:
                        if esl[q] & kd:
                            ray = None
                        break
                if ray is None:
                    unmake(m)
                    continue
        if m >= 4096:
            gc = attacked(KSQ[them], us)
        sc = -qsearch(-beta, -alpha, ply + 1, gc)
        unmake(m)
        if sc > best:
            best = sc
            if sc > alpha:
                alpha = sc
                if sc >= beta:
                    break
    return best


def search(depth, alpha, beta, ply, in_check, can_null):
    global nodes, key, ep, side
    if depth <= 0:
        return qsearch(alpha, beta, ply, in_check)
    nodes += 1
    if not nodes & 511:
        check_time()
    k = key
    if k in seen or half >= 100:
        return 0
    if ply >= MAXPLY:
        return evaluate()
    pv = beta - alpha > 1
    e = TT.get(k)
    if e is None:
        e = TT_OLD.get(k)
    ttm = 0
    tf = -1
    if e is not None:
        td, tf, ts, ttm = e
        if ts > MATE_B:
            ts -= ply
        elif ts < -MATE_B:
            ts += ply
        if td >= depth and not pv:
            if tf == 0 or (tf == 1 and ts >= beta) or (tf == 2 and ts <= alpha):
                return ts
    us = side; them = us ^ 1
    b = board
    if in_check:
        ev = -INF
        EVS[ply] = -INF
        impr = False
    else:
        s = PT.get(pkey)
        if s is None:
            s = pawn_eval()
        s += score
        if CNT[3] > 1:
            s += BPAIR
        if CNT[11] > 1:
            s -= BPAIR
        eg = ((s + 32768) & 0xFFFF) - 32768
        mg = (s - eg) >> 16
        ph = phase
        if ph > 24:
            ph = 24
        ev = (mg * ph + eg * (24 - ph)) // 24
        if ph < 7:
            ev = scale_eg(ev)
        ev = (ev if us == 0 else -ev) + 10
        EVS[ply] = ev
        impr = ply >= 2 and ev > EVS[ply - 2]
        if tf >= 0 and -MATE_B < ts < MATE_B and (tf == 0 or (tf == 1 and ts > ev) or (tf == 2 and ts < ev)):
            ev = ts
        if not pv and -MATE_B < beta < MATE_B:
            if depth <= 6 and ev - 80 * (depth - impr) >= beta:
                return ev
            if can_null and depth >= 3 and ev >= beta and NPM[us]:
                R = 3 + depth // 4 + (1 if ev - beta > 200 else 0)
                oe = ep
                key = k ^ ZSIDE
                if oe >= 0:
                    key ^= ZEP[oe]
                    ep = -1
                side = them
                sc = -search(depth - 1 - R, -beta, 1 - beta, ply + 1, False, False)
                key = k; ep = oe; side = us
                if sc >= beta:
                    return beta if sc > MATE_B else sc
            if depth <= 2 and ev + 200 * depth <= alpha:
                sc = qsearch(alpha, beta, ply, False)
                if sc <= alpha:
                    return sc
    if ttm:
        p = b[ttm & 63]
        if not p or p >> 3 != us:
            ttm = 0
        else:
            q = b[ttm >> 6 & 63]
            if q and (q >> 3 == us or q & 7 == 6):
                ttm = 0
    elif depth >= 4:
        depth -= 1
    seen.add(k)
    best = -INF; bm = 0; legal = 0; a0 = alpha
    ksq = KSQ[us]
    pray = LRAY[ksq]; pkind = LKIND[ksq]; esl = SLK[them]
    evm = check_mask(ksq, them) if in_check else 0
    tried = []
    hist = HIST[us]
    kl = KILLERS[ply]
    k1 = k2 = 0
    stage = 0
    cut = False
    prune = not pv and not in_check and depth <= 6
    fut = ev + 80 + 80 * depth
    lmp = 3 + depth * depth if impr else 2 + depth * depth // 2
    while True:
        if stage == 0:
            stage = 1
            if not ttm:
                continue
            mlist = (ttm,)
        elif stage == 1:
            stage = 2
            caps, quiets = gen_all(in_check)
            caps.sort(reverse=True)
            mlist = caps
            badcaps = []
        elif stage == 2:
            stage = 3
            k1 = kl[0]; k2 = kl[1]
            mlist = [x for x in (k1, k2) if x in quiets]
        elif stage == 3:
            stage = 4
            mlist = [(hist[m & 4095] << 16) + m for m in quiets]
            mlist.sort(reverse=True)
        elif stage == 4:
            stage = 5
            if prune and legal and depth <= 3:
                break
            mlist = badcaps
        else:
            break
        for m in mlist:
            m &= 0xFFFF
            if m == ttm and stage > 1:
                continue
            f = m & 63; t = m >> 6 & 63
            p = b[f]; pt = p & 7; cap = b[t]
            if in_check and pt != 6 and m < 4096 and not evm >> t & 1:
                continue
            if m < 4096:
                if stage == 2:
                    if SV[pt] > SV[cap & 7] + 50 and (pdef(t, them) or see(f, t) < 0):
                        badcaps.append(m)
                        continue
                elif stage == 4 and (m == k1 or m == k2):
                    continue
                gc = gives_check(f, t, p)
                quiet = not cap
                if prune and quiet and legal and not gc and best > -MATE_B:
                    if len(tried) >= lmp:
                        continue
                    if fut <= alpha:
                        continue
                full = in_check or pt == 6
            else:
                quiet = False
                gc = False
                full = in_check or pt == 6 or pt == 1 and m & 0x8000
            make(m)
            if full:
                if attacked(KSQ[us], them):
                    unmake(m)
                    continue
            else:
                ray = pray[f]
                if ray:
                    kd = pkind[f]
                    for s in ray:
                        q = b[s]
                        if q:
                            if esl[q] & kd:
                                ray = None
                            break
                    if ray is None:
                        unmake(m)
                        continue
            if m >= 4096:
                gc = attacked(KSQ[them], us)
            legal += 1
            nd = depth if gc else depth - 1
            if legal == 1:
                sc = -search(nd, -beta, -alpha, ply + 1, gc, True)
            else:
                r = 0
                if quiet and depth >= 3 and legal >= 4 and not gc:
                    r = LMR[depth if depth < 64 else 63][legal if legal < 64 else 63]
                    if pv:
                        r -= 1
                    elif not impr:
                        r += 1
                    if in_check:
                        r -= 1
                    if m == k1 or m == k2:
                        r -= 1
                    elif hist[m & 4095] < 0:
                        r += 1
                    if r > nd - 1:
                        r = nd - 1
                    if r < 0:
                        r = 0
                sc = -search(nd - r, -alpha - 1, -alpha, ply + 1, gc, True)
                if r and sc > alpha:
                    sc = -search(nd, -alpha - 1, -alpha, ply + 1, gc, True)
                if pv and alpha < sc < beta:
                    sc = -search(nd, -beta, -alpha, ply + 1, gc, True)
            unmake(m)
            if sc > best:
                best = sc
                if sc > alpha:
                    alpha = sc
                    bm = m
                    if sc >= beta:
                        if quiet:
                            if kl[0] != m:
                                kl[1] = kl[0]
                                kl[0] = m
                            bonus = depth * depth
                            if bonus > 400:
                                bonus = 400
                            i = m & 4095
                            hist[i] += bonus - hist[i] * bonus // 8192
                            for q in tried:
                                i = q & 4095
                                hist[i] -= bonus + hist[i] * bonus // 8192
                        cut = True
                        break
            if quiet:
                tried.append(m)
        if cut:
            break
    seen.discard(k)
    if not legal:
        return -MATE + ply if in_check else 0
    ts = best
    if best > MATE_B:
        ts = best + ply
    elif best < -MATE_B:
        ts = best - ply
    TT[k] = (depth, 1 if best >= beta else (0 if best > a0 else 2), ts, bm or ttm)
    return best


def root_search(depth, alpha, beta):
    global root_best
    best = -INF
    us = side
    a0 = alpha
    bm = 0
    for i, m in enumerate(root_moves):
        n0 = nodes
        quiet = m < 4096 and not board[m >> 6 & 63]
        make(m)
        gc = attacked(KSQ[us ^ 1], us)
        nd = depth if gc else depth - 1
        if i == 0:
            sc = -search(nd, -beta, -alpha, 1, gc, True)
        else:
            r = 0
            if quiet and not gc and i >= 3 and depth >= 3:
                r = LMR[depth if depth < 64 else 63][i if i < 64 else 63] - 1
                if r > nd - 1:
                    r = nd - 1
                if r < 0:
                    r = 0
            sc = -search(nd - r, -alpha - 1, -alpha, 1, gc, True)
            if r and sc > alpha:
                sc = -search(nd, -alpha - 1, -alpha, 1, gc, True)
            if sc > alpha:
                sc = -search(nd, -beta, -alpha, 1, gc, True)
        unmake(m)
        root_nodes[m] = root_nodes.get(m, 0) + nodes - n0
        if sc > best:
            best = sc
            if sc > alpha:
                alpha = sc
                bm = m
                root_best = m
                if sc >= beta:
                    break
    if bm:
        TT[key] = (depth, 1 if best >= beta else 0, best, bm)
    return best


def snapshot():
    return (board[:], set(PCS[0]), set(PCS[1]), KSQ[:], NPM[:], key, score, phase, castle, ep, half, side, len(UNDO), pkey, CNT[:])


def restore(sn):
    global key, score, phase, castle, ep, half, side, pkey
    pkey = sn[13]; CNT[:] = sn[14]
    board[:] = sn[0]
    PCS[0] = set(sn[1]); PCS[1] = set(sn[2])
    KSQ[:] = sn[3]; NPM[:] = sn[4]
    key, score, phase, castle, ep, half, side = sn[5:12]
    del UNDO[sn[12]:]


def pv_line(first, maxlen):
    line = []
    ks = set()
    m = first
    while m and len(line) < maxlen:
        if m not in legal_moves():
            break
        line.append(m)
        make(m)
        if key in ks:
            break
        ks.add(key)
        e = TT.get(key) or TT_OLD.get(key)
        m = e[3] if e else 0
    for m in reversed(line):
        unmake(m)
    return ' '.join(mv_str(x) for x in line)


def think(soft, hard, maxdepth, quiet_out=False):
    global nodes, deadline, seen, root_moves, root_best, root_nodes, TT, TT_OLD
    t0 = time.time()
    deadline = t0 + hard if hard else 0.0
    nodes = 0
    if len(TT) > TT_LIMIT and (not hard or hard > 0.8):
        TT_OLD = TT
        TT = {}
    for h in HIST:
        for i in range(4096):
            h[i] >>= 1
    for kl in KILLERS:
        kl[0] = kl[1] = 0
    root_moves = legal_moves()
    if not root_moves:
        return 0, 0
    best = root_best = root_moves[0]
    if len(root_moves) == 1 and soft:
        return best, 0
    seen = set(game_keys)
    sn = snapshot()
    prev = 0
    sc = 0
    try:
        for d in range(1, maxdepth + 1):
            root_nodes = {}
            delta = 30
            if d >= 4:
                alpha = max(-INF, prev - delta); beta = min(INF, prev + delta)
            else:
                alpha = -INF; beta = INF
            while True:
                sc = root_search(d, alpha, beta)
                if sc <= alpha:
                    beta = (alpha + beta) // 2
                    alpha = max(-INF, sc - delta)
                elif sc >= beta:
                    beta = min(INF, sc + delta)
                else:
                    break
                delta += delta
                if delta > 600:
                    alpha = -INF; beta = INF
            dropped = d > 4 and sc < prev - 30
            prev = sc
            changed = root_best != best
            best = root_best
            rest = [m for m in root_moves if m != best]
            rest.sort(key=lambda m: -root_nodes.get(m, 0))
            root_moves = [best] + rest
            el = time.time() - t0
            if not quiet_out:
                if sc > MATE_B:
                    ss = 'mate %d' % ((MATE - sc + 1) // 2)
                elif sc < -MATE_B:
                    ss = 'mate %d' % (-((MATE + sc + 1) // 2))
                else:
                    ss = 'cp %d' % sc
                out('info depth %d score %s nodes %d time %d nps %d pv %s' % (
                    d, ss, nodes, int(el * 1000), int(nodes / el) if el > 0 else 0, pv_line(best, d)))
            if soft:
                tot = sum(root_nodes.values())
                frac = root_nodes.get(best, 0) / tot if tot > 0 else 0.5
                scale = 1.55 - frac
                if scale < 0.6:
                    scale = 0.6
                elif scale > 1.3:
                    scale = 1.3
                if d < 6:
                    scale = 1.0
                if el > soft * scale * ((0.8 if changed else 0.5) + (0.35 if dropped else 0.0)):
                    break
                if abs(sc) > MATE_B and d >= 8:
                    break
    except TimeUp:
        restore(sn)
        best = root_best
    except Exception as ex:
        restore(sn)
        best = root_best
        sys.stderr.write('search error: %r\n' % (ex,))
    seen = set()
    return best, sc


# ---------------------------------------------------------------- uci
def parse_move(s):
    try:
        f = (ord(s[0]) - 97) + (ord(s[1]) - 49) * 8
        t = (ord(s[2]) - 97) + (ord(s[3]) - 49) * 8
    except IndexError:
        return 0
    pr = 'nbrq'.index(s[4]) + 2 if len(s) > 4 and s[4] in 'nbrq' else 0
    ft = f | t << 6
    caps, quiets = gen_all(False)
    for m in caps + quiets:
        if m & 4095 == ft and (m >> 12 & 7) == pr:
            return m & 0xFFFF
    return 0


last_pos = [None, [], 0]


def do_position(parts):
    i = 1
    while i < len(parts) and parts[i] != 'moves':
        i += 1
    head = parts[1:i]
    mvs = parts[i + 1:]
    old = last_pos[1]
    n = len(old)
    if last_pos[0] == head and n <= len(mvs) and mvs[:n] == old and last_pos[2] == key:
        mvs = mvs[n:]
    else:
        if head and head[0] == 'fen':
            set_fen(' '.join(head[1:]))
        else:
            set_fen(START_FEN)
        last_pos[0] = head
        last_pos[1] = old = []
    for s in mvs:
        m = parse_move(s)
        if not m:
            last_pos[0] = None
            break
        make(m)
        old.append(s)
        del UNDO[:]
        if half == 0:
            del game_keys[:]
        game_keys.append(key)
    last_pos[2] = key


def do_go(parts):
    global max_nodes, infinite
    vals = {}
    infinite = False
    i = 1
    while i < len(parts):
        tok = parts[i]
        if tok in ('wtime', 'btime', 'winc', 'binc', 'movestogo', 'movetime', 'depth', 'nodes') and i + 1 < len(parts):
            try:
                vals[tok] = int(parts[i + 1])
            except ValueError:
                pass
            i += 2
        else:
            if tok == 'infinite':
                infinite = True
            i += 1
    maxdepth = vals.get('depth', 90)
    if maxdepth < 1:
        maxdepth = 1
    max_nodes = vals.get('nodes', 0)
    soft = hard = 0
    mytime = vals.get('btime' if side else 'wtime')
    if 'movetime' in vals:
        mt = vals['movetime'] / 1000.0
        hard = max(mt - 0.05, mt * 0.5, 0.005)
        soft = hard * 3
    elif mytime is not None and not infinite:
        t = max(mytime, 0) / 1000.0
        inc = vals.get('binc' if side else 'winc', 0) / 1000.0
        mtg = vals.get('movestogo', 0)
        if mtg > 0:
            alloc = t / (mtg + 1.5) + inc * 0.8
        else:
            alloc = t / 21.0 + inc * 0.8
        alloc = min(alloc, t * 0.4)
        hard = max(alloc, min(alloc * 3.5, t * 0.3))
        hard = min(hard, t - 0.12)
        if hard < 0.01:
            hard = 0.01
        soft = max(alloc, 0.005)
    best, sc = think(soft, hard, maxdepth)
    if infinite and not quit_flag:
        # wait for stop before answering
        while True:
            if poll_stop() or _eof:
                break
            time.sleep(0.005)
    out('bestmove ' + (mv_str(best) if best else '0000'))


def perft(depth, in_check, dbg=False):
    if depth == 0:
        return 1
    us = side; them = us ^ 1; b = board
    caps, quiets = gen_all(in_check)
    ksq = KSQ[us]
    pray = LRAY[ksq]; pkind = LKIND[ksq]; esl = SLK[them]
    evm = check_mask(ksq, them) if in_check else 0
    n = 0
    for m in caps + quiets:
        m &= 0xFFFF
        f = m & 63; t = m >> 6 & 63
        p = b[f]; pt = p & 7
        if in_check and pt != 6 and m < 4096 and not evm >> t & 1:
            continue
        if m < 4096:
            gc = gives_check(f, t, p)
            full = in_check or pt == 6
        else:
            gc = False
            full = in_check or pt == 6 or pt == 1 and m & 0x8000
        make(m)
        if full:
            if attacked(KSQ[us], them):
                unmake(m)
                continue
        else:
            ray = pray[f]
            if ray:
                kd = pkind[f]
                for s in ray:
                    q = b[s]
                    if q:
                        if esl[q] & kd:
                            ray = None
                        break
                if ray is None:
                    unmake(m)
                    continue
        if m >= 4096:
            gc = attacked(KSQ[them], us)
        if dbg:
            assert bool(gc) == attacked(KSQ[them], us), (mv_str(m), gc)
            assert not attacked(KSQ[us], them), mv_str(m)
            verify()
        n += perft(depth - 1, bool(gc), dbg)
        unmake(m)
    return n


def verify():
    k = 0; s = 0; ph = 0; pk = 0; cnt = [0] * 16
    pcs = [set(), set()]; npm = [0, 0]
    for sq in range(64):
        p = board[sq]
        if p:
            cnt[p] += 1
            if p & 7 == 1 or p & 7 == 6:
                pk ^= ZP[p][sq]
            k ^= ZP[p][sq]; s += PST[p][sq]; ph += PHASE[p]
            pcs[p >> 3].add(sq)
            if p & 7 == 6:
                assert KSQ[p >> 3] == sq
            elif p & 7 > 1:
                npm[p >> 3] += 1
    if side:
        k ^= ZSIDE
    k ^= ZC[castle]
    if ep >= 0:
        k ^= ZEP[ep]
    assert k == key, 'key'
    assert pk == pkey, 'pkey'
    assert cnt == CNT, 'cnt'
    assert s == score, 'score'
    assert ph == phase, 'phase'
    assert pcs == PCS, 'pcs'
    assert npm == NPM, 'npm'


def main():
    set_fen(START_FEN)
    while True:
        line = next_line()
        if line is None:
            break
        parts = line.split()
        if not parts:
            continue
        try:
            if not command(parts):
                break
        except Exception as ex:
            sys.stderr.write('command error: %r\n' % (ex,))
            last_pos[0] = None
            if parts[0] == 'go':
                # never leave a go unanswered
                try:
                    lm = legal_moves()
                    out('bestmove ' + (mv_str(lm[0]) if lm else '0000'))
                except Exception:
                    out('bestmove 0000')


def command(parts):
    if True:
        cmd = parts[0]
        if cmd == 'uci':
            out('id name Baccala-Py')
            out('id author Claude')
            out('uciok')
        elif cmd == 'isready':
            out('readyok')
        elif cmd == 'ucinewgame':
            TT.clear(); TT_OLD.clear()
            for h in HIST:
                for i in range(4096):
                    h[i] = 0
            set_fen(START_FEN)
            last_pos[0] = None
        elif cmd == 'position':
            do_position(parts)
        elif cmd == 'go':
            do_go(parts)
            if quit_flag:
                return False
        elif cmd == 'quit':
            return False
        elif cmd == 'perft':
            d = int(parts[1]) if len(parts) > 1 else 1
            t0 = time.time()
            n = perft(d, attacked(KSQ[side], side ^ 1), len(parts) > 2)
            out('perft %d = %d (%.2fs)' % (d, n, time.time() - t0))
        elif cmd == 'eval':
            out('eval %d' % evaluate())
    return True


if __name__ == '__main__':
    main()
