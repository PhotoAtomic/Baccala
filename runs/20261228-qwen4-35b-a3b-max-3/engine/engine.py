#!/usr/bin/env python3
"""Baccala - a chess engine in pure Python 3 (UCI protocol)."""

import sys
import time
import random
import threading
import queue

# =====================================================================
#  Constants
# =====================================================================
ALL = (1 << 64) - 1

WHITE, BLACK = 0, 1
PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING = 1, 2, 3, 4, 5, 6

# piece codes: type | (color << 3)
WP, WN, WB, WR, WQ, WK = 1, 2, 3, 4, 5, 6
BP, BN, BB, BR, BQ, BK = 9, 10, 11, 12, 13, 14

NOEP = 64
MATE = 30000
BIG = 32001

FILE_A = 0x0101010101010101
FILE_H = 0x8080808080808080
NOT_A = ALL ^ FILE_A
NOT_H = ALL ^ FILE_H
RANK_1 = 0x00000000000000FF
RANK_2 = 0x000000000000FF00
RANK_7 = 0x00FF000000000000
RANK_8 = 0xFF00000000000000

C_WK, C_WQ, C_BK, C_BQ = 1, 2, 4, 8

VAL_MG = [0, 100, 320, 330, 500, 900, 0]
VAL_EG = [0, 110, 300, 320, 520, 930, 0]
PHASEU = [0, 0, 1, 1, 2, 4, 0]

STARTFEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

# =====================================================================
#  Precomputed tables
# =====================================================================
# direction order: 0=N 1=S 2=E 3=W 4=NE 5=SW 6=NW 7=SE  (opposites are d^1)
_DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, -1), (1, -1), (-1, 1))

RAYS = [[0] * 8 for _ in range(64)]
THRU = [[[0] * 64 for _ in range(8)] for _ in range(64)]
REST = [[0] * 64 for _ in range(64)]      # REST[k][p]: squares beyond p on ray k->p
LINEMASK = [0] * 4096                     # LINEMASK[k*64+p]: full line through k,p

for _s in range(64):
    _r0, _f0 = _s >> 3, _s & 7
    for _d, (_dr, _df) in enumerate(_DIRS):
        _r, _f = _r0, _f0
        _ray = 0
        _thru = THRU[_s][_d]
        while True:
            _r += _dr
            _f += _df
            if not (0 <= _r < 8 and 0 <= _f < 8):
                break
            _t = _r * 8 + _f
            _ray |= 1 << _t
            _thru[_t] = _ray
        RAYS[_s][_d] = _ray

for _s in range(64):
    for _d in range(8):
        _ray = RAYS[_s][_d]
        _line = _ray | RAYS[_s][_d ^ 1] | (1 << _s)
        _t = _ray
        while _t:
            _b = _t & -_t
            _p = _b.bit_length() - 1
            _t ^= _b
            REST[_s][_p] = _ray ^ THRU[_s][_d][_p]
            LINEMASK[_s * 64 + _p] = _line | _b

KNIGHT_ATT = [0] * 64
KING_ATT = [0] * 64
PAWN_ATT = [[0] * 64, [0] * 64]
for _s in range(64):
    _r, _f = _s >> 3, _s & 7
    _m = 0
    for _dr, _df in ((1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1)):
        _rr, _ff = _r + _dr, _f + _df
        if 0 <= _rr < 8 and 0 <= _ff < 8:
            _m |= 1 << (_rr * 8 + _ff)
    KNIGHT_ATT[_s] = _m
    _m = 0
    for _dr in (-1, 0, 1):
        for _df in (-1, 0, 1):
            if _dr == 0 and _df == 0:
                continue
            _rr, _ff = _r + _dr, _f + _df
            if 0 <= _rr < 8 and 0 <= _ff < 8:
                _m |= 1 << (_rr * 8 + _ff)
    KING_ATT[_s] = _m
    _m = 0
    if _s >= 7 and _f <= 6:
        _m |= 1 << (_s - 7)
    if _s >= 9 and _f >= 1:
        _m |= 1 << (_s - 9)
    PAWN_ATT[0][_s] = _m
    _m = 0
    if _s <= 56 and _f >= 1:
        _m |= 1 << (_s + 7)
    if _s <= 54 and _f <= 6:
        _m |= 1 << (_s + 9)
    PAWN_ATT[1][_s] = _m

FILEM = [0] * 64
ADJF = [0] * 64
for _s in range(64):
    _f = _s & 7
    FILEM[_s] = FILE_A << _f
    _m = 0
    if _f > 0:
        _m |= FILE_A << (_f - 1)
    if _f < 7:
        _m |= FILE_A << (_f + 1)
    ADJF[_s] = _m

KDIST = [0] * 4096
for _a in range(64):
    _ra, _fa = _a >> 3, _a & 7
    for _b in range(64):
        _d = max(abs(_ra - (_b >> 3)), abs(_fa - (_b & 7)))
        KDIST[_a * 64 + _b] = _d

CASKEEP = [0xF] * 65
CASKEEP[0] = 0xF & ~C_WQ
CASKEEP[7] = 0xF & ~C_WK
CASKEEP[4] = 0xF & ~(C_WK | C_WQ)
CASKEEP[56] = 0xF & ~C_BQ
CASKEEP[63] = 0xF & ~C_BK
CASKEEP[60] = 0xF & ~(C_BK | C_BQ)

# PASSM[side][sq]: squares occupied by an enemy pawn that deny "passed" status
PASSM = [[0] * 64, [0] * 64]
for _s in range(64):
    _r, _f = _s >> 3, _s & 7
    _m = 0
    for _rr in range(_r + 1, 8):
        for _ff in range(max(0, _f - 1), min(7, _f + 1) + 1):
            _m |= 1 << (_rr * 8 + _ff)
    PASSM[0][_s] = _m
    _m = 0
    for _rr in range(0, _r):
        for _ff in range(max(0, _f - 1), min(7, _f + 1) + 1):
            _m |= 1 << (_rr * 8 + _ff)
    PASSM[1][_s] = _m

_PST_SRC = {
    1: [0, 0, 0, 0, 0, 0, 0, 0,
        50, 50, 50, 50, 50, 50, 50, 50,
        10, 10, 20, 30, 30, 20, 10, 10,
        5, 5, 10, 25, 25, 10, 5, 5,
        0, 0, 0, 20, 20, 0, 0, 0,
        5, -5, -10, 0, 0, -10, -5, 5,
        5, 10, 10, -20, -20, 10, 10, 5,
        0, 0, 0, 0, 0, 0, 0, 0],
    2: [-50, -40, -30, -30, -30, -30, -40, -50,
        -40, -20, 0, 0, 0, 0, -20, -40,
        -30, 0, 10, 15, 15, 10, 0, -30,
        -30, 5, 15, 20, 20, 15, 5, -30,
        -30, 0, 15, 20, 20, 15, 0, -30,
        -30, 5, 10, 15, 15, 10, 5, -30,
        -40, -20, 0, 0, 0, 0, -20, -40,
        -50, -40, -30, -30, -30, -30, -40, -50],
    3: [-20, -10, -10, -10, -10, -10, -10, -20,
        -10, 0, 0, 0, 0, 0, 0, -10,
        -10, 0, 5, 10, 10, 5, 0, -10,
        -10, 5, 5, 10, 10, 5, 5, -10,
        -10, 0, 10, 10, 10, 10, 0, -10,
        -10, 10, 10, 10, 10, 10, 10, -10,
        -10, 5, 0, 0, 0, 0, 5, -10,
        -20, -10, -10, -10, -10, -10, -10, -20],
    4: [0, 0, 0, 0, 0, 0, 0, 0,
        5, 10, 10, 10, 10, 10, 10, 5,
        -5, 0, 0, 0, 0, 0, 0, -5,
        -5, 0, 0, 0, 0, 0, 0, -5,
        -5, 0, 0, 0, 0, 0, 0, -5,
        -5, 0, 0, 0, 0, 0, 0, -5,
        -5, 0, 0, 0, 0, 0, 0, -5,
        0, 0, 0, 0, 0, 0, 0, 0],
    5: [-20, -10, -10, -5, -5, -10, -10, -20,
        -10, 0, 0, 0, 0, 0, 0, -10,
        -10, 0, 5, 5, 5, 5, 0, -10,
        -5, 0, 5, 5, 5, 5, 0, -5,
        0, 0, 5, 5, 5, 5, 0, 0,
        -10, 5, 5, 5, 5, 5, 0, -10,
        -10, 0, 5, 0, 0, 0, 0, -10,
        -20, -10, -10, -5, -5, -10, -10, -20],
    6: [-30, -40, -40, -50, -50, -40, -40, -30,
        -30, -40, -40, -50, -50, -40, -40, -30,
        -30, -40, -40, -50, -50, -40, -40, -30,
        -30, -40, -40, -50, -50, -40, -40, -30,
        -20, -30, -30, -40, -40, -30, -30, -20,
        -10, -20, -20, -20, -20, -20, -20, -10,
        20, 20, 0, 0, 0, 0, 20, 20,
        20, 30, 10, 0, 0, 10, 30, 20],
}
_PST_EG_KING = [-50, -40, -30, -20, -20, -30, -40, -50,
                -30, -20, -10, 0, 0, -10, -20, -30,
                -30, -10, 20, 30, 30, 20, -10, -30,
                -30, -10, 30, 40, 40, 30, -10, -30,
                -30, -10, 30, 40, 40, 30, -10, -30,
                -30, -10, 20, 30, 30, 20, -10, -30,
                -30, -30, 0, 0, 0, 0, -30, -30,
                -50, -30, -30, -30, -30, -30, -30, -50]
_PST_EG_PAWN = [0, 0, 0, 0, 0, 0, 0, 0,
                80, 80, 80, 80, 80, 80, 80, 80,
                50, 50, 50, 50, 50, 50, 50, 50,
                20, 20, 20, 30, 30, 20, 20, 20,
                5, 5, 10, 25, 25, 10, 5, 5,
                5, -5, -10, 0, 0, -10, -5, 5,
                5, 10, 10, -20, -20, 10, 10, 5,
                0, 0, 0, 0, 0, 0, 0, 0]

PASS_EG = [0, 10, 20, 35, 60, 100, 150, 0]
PASS_MG = [0, 5, 10, 18, 28, 45, 60, 0]
KNIGHT_MOB = [-40, -26, -14, -6, 0, 5, 9, 13, 16]


def _flip(rows):
    out = [0] * 64
    for i in range(64):
        out[i] = rows[(7 - (i >> 3)) * 8 + (i & 7)]
    return out


PST_MG = [[0] * 64 for _ in range(15)]
PST_EG = [[0] * 64 for _ in range(15)]
for _t in range(1, 7):
    _mg = _flip(_PST_SRC[_t])
    if _t == KING:
        _eg = _flip(_PST_EG_KING)
    elif _t == PAWN:
        _eg = _flip(_PST_EG_PAWN)
    else:
        _eg = _mg
    for _c in (0, 1):
        _code = _t | (_c << 3)
        if _c == 0:
            PST_MG[_code] = [_mg[s] + VAL_MG[_t] for s in range(64)]
            PST_EG[_code] = [_eg[s] + VAL_EG[_t] for s in range(64)]
        else:
            PST_MG[_code] = [-(_mg[s ^ 56] + VAL_MG[_t]) for s in range(64)]
            PST_EG[_code] = [-(_eg[s ^ 56] + VAL_EG[_t]) for s in range(64)]

_rng = random.Random(20261228)
ZP = [[_rng.getrandbits(64) for _ in range(64)] for _ in range(15)]
ZS = _rng.getrandbits(64)
ZC = [_rng.getrandbits(64) for _ in range(16)]
ZE = [_rng.getrandbits(64) for _ in range(65)]
ZE[64] = 0

TT_BITS = 20
TT_SIZE = 1 << TT_BITS
TT_MASK = TT_SIZE - 1
TT_KEY = [0] * TT_SIZE
TT_VAL = [0] * TT_SIZE

MV_MASK = 0x1FFFFF
TT_EXACT, TT_ALPHA, TT_BETA = 1, 2, 3

HIST = [[0] * 4096, [0] * 4096]
KK = [[0, 0] for _ in range(128)]
REP = {}

# =====================================================================
#  Slider attacks
# =====================================================================


def rook_att(sq, occ):
    R = RAYS[sq]
    T = THRU[sq]
    a = 0
    r = R[0]
    m = occ & r
    a |= T[0][(m & -m).bit_length() - 1] if m else r
    r = R[1]
    m = occ & r
    a |= T[1][m.bit_length() - 1] if m else r
    r = R[2]
    m = occ & r
    a |= T[2][(m & -m).bit_length() - 1] if m else r
    r = R[3]
    m = occ & r
    a |= T[3][m.bit_length() - 1] if m else r
    return a


def bishop_att(sq, occ):
    R = RAYS[sq]
    T = THRU[sq]
    a = 0
    r = R[4]
    m = occ & r
    a |= T[4][(m & -m).bit_length() - 1] if m else r
    r = R[5]
    m = occ & r
    a |= T[5][m.bit_length() - 1] if m else r
    r = R[6]
    m = occ & r
    a |= T[6][(m & -m).bit_length() - 1] if m else r
    r = R[7]
    m = occ & r
    a |= T[7][m.bit_length() - 1] if m else r
    return a


def is_attacked(pos, sq, by):
    bb = pos.bb
    if PAWN_ATT[by][sq] & bb[PAWN | (by << 3)]:
        return True
    if KNIGHT_ATT[sq] & bb[KNIGHT | (by << 3)]:
        return True
    if KING_ATT[sq] & bb[KING | (by << 3)]:
        return True
    occ = pos.occ
    R = RAYS[sq]
    T = THRU[sq]
    a = 0
    for d in (0, 1, 2, 3):
        r = R[d]
        m = occ & r
        if m:
            a |= T[d][(m & -m).bit_length() - 1] if d in (0, 2) else T[d][m.bit_length() - 1]
        else:
            a |= r
    if a & (bb[ROOK | (by << 3)] | bb[QUEEN | (by << 3)]):
        return True
    a = 0
    for d in (4, 5, 6, 7):
        r = R[d]
        m = occ & r
        if m:
            a |= T[d][(m & -m).bit_length() - 1] if d in (4, 6) else T[d][m.bit_length() - 1]
        else:
            a |= r
    if a & (bb[BISHOP | (by << 3)] | bb[QUEEN | (by << 3)]):
        return True
    return False


# =====================================================================
#  Position
# =====================================================================
class Pos:
    __slots__ = ('bb', 'occ', 'occw', 'occb', 'mail', 'side', 'cas', 'ep',
                 'half', 'full', 'kings', 'check', 'key', 'hist', 'ra', 'ba',
                 'pmg', 'peg', 'pph')

    def __init__(self):
        self.bb = [0] * 15
        self.mail = [0] * 64
        self.occ = 0
        self.occw = 0
        self.occb = 0
        self.side = WHITE
        self.cas = 0
        self.ep = NOEP
        self.half = 0
        self.full = 1
        self.kings = [0, 0]
        self.check = False
        self.key = 0
        self.ra = 0
        self.ba = 0
        self.hist = []

    def set_fen(self, fen):
        self.bb = [0] * 15
        self.mail = [0] * 64
        self.occ = 0
        self.occw = 0
        self.occb = 0
        self.hist = []
        parts = fen.split()
        rank = 7
        for row in parts[0].split('/'):
            f = 0
            for ch in row:
                if ch.isdigit():
                    f += int(ch)
                else:
                    t = 'pnbrqk'.index(ch.lower()) + 1
                    self._add(t | (0 if ch.isupper() else 8), rank * 8 + f)
                    f += 1
            rank -= 1
        self.side = WHITE if (len(parts) < 2 or parts[1] == 'w') else BLACK
        cas = 0
        if len(parts) > 2:
            cs = parts[2]
            if 'K' in cs:
                cas |= C_WK
            if 'Q' in cs:
                cas |= C_WQ
            if 'k' in cs:
                cas |= C_BK
            if 'q' in cs:
                cas |= C_BQ
        self.cas = cas
        self.ep = NOEP
        if len(parts) > 3 and parts[3] != '-':
            self.ep = (ord(parts[3][1]) - 49) * 8 + (ord(parts[3][0]) - 97)
        self.half = int(parts[4]) if len(parts) > 4 else 0
        self.full = int(parts[5]) if len(parts) > 5 else 1
        self.key = 0
        for code in range(1, 15):
            b = self.bb[code]
            while b:
                x = b & -b
                self.key ^= ZP[code][x.bit_length() - 1]
                b ^= x
        if self.side == BLACK:
            self.key ^= ZS
        self.key ^= ZC[self.cas]
        if self.ep != NOEP:
            self.key ^= ZE[self.ep]
        pmg = 0
        peg = 0
        pph = 0
        for code in range(1, 15):
            b = self.bb[code]
            while b:
                x = b & -b
                s = x.bit_length() - 1
                pmg += PST_MG[code][s]
                peg += PST_EG[code][s]
                pph += PHASEU[code & 7]
                b ^= x
        self.pmg = pmg
        self.peg = peg
        self.pph = pph
        self._king_info()

    def _add(self, code, sq):
        b = 1 << sq
        self.bb[code] |= b
        self.mail[sq] = code
        self.occ |= b
        if code & 8:
            self.occb |= b
        else:
            self.occw |= b
        if (code & 7) == KING:
            self.kings[code >> 3] = sq

    def _king_info(self):
        side = self.side
        occ = self.occ
        ks = self.kings[side]
        self.ra = rook_att(ks, occ)
        self.ba = bishop_att(ks, occ)
        atk = side ^ 1
        bb = self.bb
        self.check = bool((self.ra & (bb[ROOK | (atk << 3)] | bb[QUEEN | (atk << 3)])) |
                          (self.ba & (bb[BISHOP | (atk << 3)] | bb[QUEEN | (atk << 3)])) |
                          (PAWN_ATT[atk][ks] & bb[PAWN | (atk << 3)]) |
                          (KNIGHT_ATT[ks] & bb[KNIGHT | (atk << 3)]) |
                          (KING_ATT[ks] & bb[KING | (atk << 3)]))


# =====================================================================
#  Make / unmake
# =====================================================================
def make(pos, m):
    frm = m & 63
    to = (m >> 6) & 63
    promo = (m >> 12) & 15
    capcode = (m >> 16) & 15
    side = pos.side
    code = pos.mail[frm]
    key = pos.key
    bfrm = 1 << frm
    bto = 1 << to

    cap_sq = -1
    if (m >> 20) & 1:
        capcode = BP if side == WHITE else WP
        cap_sq = to - 8 if side == WHITE else to + 8
    elif capcode:
        cap_sq = to

    pos.hist.append((m, key, pos.cas, pos.ep, pos.half, pos.check,
                     capcode, cap_sq, code, pos.ra, pos.ba))

    key ^= ZP[code][frm]
    if cap_sq >= 0:
        key ^= ZP[capcode][cap_sq]
    newcode = promo if promo else code
    key ^= ZP[newcode][to]
    key ^= ZS
    cas = pos.cas
    key ^= ZC[cas]
    ep = pos.ep
    if (code & 7) == PAWN and ((to - frm == 16) or (frm - to == 16)):
        nep = (frm + to) >> 1
    else:
        nep = NOEP
    key ^= ZE[ep] ^ ZE[nep]
    ncas = cas & CASKEEP[frm]
    if cap_sq >= 0:
        ncas &= CASKEEP[cap_sq]
    key ^= ZC[ncas]

    bb = pos.bb
    bb[code] ^= bfrm
    if promo:
        bb[newcode] |= bto
    else:
        bb[code] |= bto
    if cap_sq >= 0:
        bb[capcode] ^= 1 << cap_sq
    pos.mail[to] = newcode
    pos.mail[frm] = 0
    pos.occ ^= bfrm
    if cap_sq >= 0 and cap_sq != to:
        pos.occ ^= 1 << cap_sq
    pos.occ |= bto
    if side == WHITE:
        pos.occw ^= bfrm
        pos.occw |= bto
        if cap_sq >= 0:
            pos.occb ^= 1 << cap_sq
    else:
        pos.occb ^= bfrm
        pos.occb |= bto
        if cap_sq >= 0:
            pos.occw ^= 1 << cap_sq

    if (code & 7) == KING:
        pos.kings[side] = to
        if to - frm == 2 or frm - to == 2:
            if to > frm:
                rf = frm + 3
                rt = frm + 1
            else:
                rf = frm - 4
                rt = frm - 1
            rc = ROOK | (side << 3)
            rb = (1 << rf) | (1 << rt)
            bb[rc] ^= rb
            pos.occ ^= rb
            if side == WHITE:
                pos.occw ^= rb
            else:
                pos.occb ^= rb
            pos.mail[rt] = rc
            pos.mail[rf] = 0

    pmg = pos.pmg + PST_MG[newcode][to] - PST_MG[code][frm]
    peg = pos.peg + PST_EG[newcode][to] - PST_EG[code][frm]
    pph = pos.pph + PHASEU[newcode & 7] - PHASEU[code & 7]
    if cap_sq >= 0:
        pmg -= PST_MG[capcode][cap_sq]
        peg -= PST_EG[capcode][cap_sq]
        pph -= PHASEU[capcode & 7]
    if (code & 7) == KING and (to - frm == 2 or frm - to == 2):
        rc = ROOK | (side << 3)
        if to > frm:
            pmg += PST_MG[rc][frm + 1] - PST_MG[rc][frm + 3]
            peg += PST_EG[rc][frm + 1] - PST_EG[rc][frm + 3]
        else:
            pmg += PST_MG[rc][frm - 1] - PST_MG[rc][frm - 4]
            peg += PST_EG[rc][frm - 1] - PST_EG[rc][frm - 4]
    pos.pmg = pmg
    pos.peg = peg
    pos.pph = pph

    pos.key = key
    pos.cas = ncas
    pos.ep = nep
    if (code & 7) == PAWN or cap_sq >= 0:
        pos.half = 0
    else:
        pos.half += 1
    pos.side = side ^ 1
    # king info for the new side to move
    occ = pos.occ
    ks = pos.kings[pos.side]
    pos.ra = rook_att(ks, occ)
    pos.ba = bishop_att(ks, occ)
    atk = side
    pos.check = bool((pos.ra & (bb[ROOK | (atk << 3)] | bb[QUEEN | (atk << 3)])) |
                     (pos.ba & (bb[BISHOP | (atk << 3)] | bb[QUEEN | (atk << 3)])) |
                     (PAWN_ATT[atk][ks] & bb[PAWN | (atk << 3)]) |
                     (KNIGHT_ATT[ks] & bb[KNIGHT | (atk << 3)]) |
                     (KING_ATT[ks] & bb[KING | (atk << 3)]))


def unmake(pos):
    (m, key, cas, ep, half, check, capcode, cap_sq, code, ra, ba) = pos.hist.pop()
    frm = m & 63
    to = (m >> 6) & 63
    promo = (m >> 12) & 15
    side = pos.side ^ 1
    newcode = promo if promo else code
    bb = pos.bb
    bfrm = 1 << frm
    bto = 1 << to

    bb[newcode] ^= bto
    bb[code] |= bfrm
    if cap_sq >= 0:
        bb[capcode] |= 1 << cap_sq
    pos.mail[to] = 0
    pos.mail[frm] = code
    if cap_sq >= 0:
        pos.mail[cap_sq] = capcode
    pos.occ ^= bfrm | bto
    if cap_sq >= 0:
        pos.occ |= 1 << cap_sq
    if side == WHITE:
        pos.occw ^= bfrm | bto
        if cap_sq >= 0:
            pos.occb |= 1 << cap_sq
    else:
        pos.occb ^= bfrm | bto
        if cap_sq >= 0:
            pos.occw |= 1 << cap_sq

    if (code & 7) == KING:
        pos.kings[side] = frm
        if to - frm == 2 or frm - to == 2:
            if to > frm:
                rf = frm + 3
                rt = frm + 1
            else:
                rf = frm - 4
                rt = frm - 1
            rc = ROOK | (side << 3)
            rb = (1 << rf) | (1 << rt)
            bb[rc] ^= rb
            pos.occ ^= rb
            if side == WHITE:
                pos.occw ^= rb
            else:
                pos.occb ^= rb
            pos.mail[rf] = rc
            pos.mail[rt] = 0

    pmg = pos.pmg - PST_MG[newcode][to] + PST_MG[code][frm]
    peg = pos.peg - PST_EG[newcode][to] + PST_EG[code][frm]
    pph = pos.pph - PHASEU[newcode & 7] + PHASEU[code & 7]
    if cap_sq >= 0:
        pmg += PST_MG[capcode][cap_sq]
        peg += PST_EG[capcode][cap_sq]
        pph += PHASEU[capcode & 7]
    if (code & 7) == KING and (to - frm == 2 or frm - to == 2):
        rc = ROOK | (side << 3)
        if to > frm:
            pmg -= PST_MG[rc][frm + 1] - PST_MG[rc][frm + 3]
            peg -= PST_EG[rc][frm + 1] - PST_EG[rc][frm + 3]
        else:
            pmg -= PST_MG[rc][frm - 1] - PST_MG[rc][frm - 4]
            peg -= PST_EG[rc][frm - 1] - PST_EG[rc][frm - 4]
    pos.pmg = pmg
    pos.peg = peg
    pos.pph = pph

    pos.key = key
    pos.cas = cas
    pos.ep = ep
    pos.half = half
    pos.check = check
    pos.side = side
    pos.ra = ra
    pos.ba = ba


# =====================================================================
#  Move generation
# =====================================================================
def _pins(pos, own):
    """bitboard of own pieces pinned to the king"""
    ra = pos.ra
    ba = pos.ba
    cand = (ra | ba) & own
    if not cand:
        return 0
    bb = pos.bb
    side = pos.side
    erq = bb[ROOK | ((side ^ 1) << 3)] | bb[QUEEN | ((side ^ 1) << 3)]
    ebq = bb[BISHOP | ((side ^ 1) << 3)] | bb[QUEEN | ((side ^ 1) << 3)]
    occ = pos.occ
    rest = REST[pos.kings[side]]
    pins = 0
    while cand:
        b = cand & -cand
        p = b.bit_length() - 1
        cand ^= b
        t = occ & rest[p]
        if t:
            f = (t & -t) if p > pos.kings[side] else (1 << (t.bit_length() - 1))
            if b & ra:
                if f & erq:
                    pins |= b
            elif f & ebq:
                pins |= b
    return pins


def gen_moves(pos):
    """legal moves for the side to move"""
    side = pos.side
    occ = pos.occ
    own = pos.occw if side == WHITE else pos.occb
    enemy = pos.occb if side == WHITE else pos.occw
    free = ALL ^ occ
    bb = pos.bb
    mail = pos.mail
    moves = []
    ap = moves.append
    in_check = pos.check
    pins = _pins(pos, own)
    has_ep = False

    # ---- pawns ----
    p = bb[PAWN | (side << 3)]
    if p:
        if side == WHITE:
            promo_rank = RANK_8
            epawn = BP
            pq, prr, pb, pn = WQ, WR, WB, WN
            dbl = RANK_2
            push = (p << 8) & free
            dp = ((p & dbl) << 8) & free
            dp = (dp << 8) & free
            c1 = ((p & NOT_A) << 7) & enemy
            c2 = ((p & NOT_H) << 9) & enemy
            off1, off2 = -7, -9
        else:
            promo_rank = RANK_1
            epawn = WP
            pq, prr, pb, pn = BQ, BR, BB, BN
            dbl = RANK_7
            push = (p >> 8) & free
            dp = ((p & dbl) >> 8) & free
            dp = (dp >> 8) & free
            c1 = ((p & NOT_A) >> 9) & enemy
            c2 = ((p & NOT_H) >> 7) & enemy
            off1, off2 = 9, 7
        np_ = push & ~promo_rank
        pr_ = push & promo_rank
        while np_:
            b = np_ & -np_
            t = b.bit_length() - 1
            np_ ^= b
            ap((t << 6) | (t - 8 if side == WHITE else t + 8))
        while pr_:
            b = pr_ & -pr_
            t = b.bit_length() - 1
            pr_ ^= b
            base = (t - 8 if side == WHITE else t + 8) | (t << 6)
            ap(base | (pq << 12))
            ap(base | (prr << 12))
            ap(base | (pb << 12))
            ap(base | (pn << 12))
        while dp:
            b = dp & -dp
            t = b.bit_length() - 1
            dp ^= b
            ap((t << 6) | (t - 16 if side == WHITE else t + 16))
        for cg, off in ((c1, off1), (c2, off2)):
            ncg = cg & ~promo_rank
            pcg = cg & promo_rank
            while ncg:
                b = ncg & -ncg
                t = b.bit_length() - 1
                ncg ^= b
                ap((t << 6) | (t + off) | (mail[t] << 16))
            while pcg:
                b = pcg & -pcg
                t = b.bit_length() - 1
                pcg ^= b
                base = (t + off) | (t << 6) | (mail[t] << 16)
                ap(base | (pq << 12))
                ap(base | (prr << 12))
                ap(base | (pb << 12))
                ap(base | (pn << 12))
        ep = pos.ep
        if ep != NOEP:
            epf = ep & 7
            if side == WHITE:
                if epf >= 1:
                    f = ep - 9
                    if (p >> f) & 1:
                        ap(f | (ep << 6) | (epawn << 16) | (1 << 20))
                        has_ep = True
                if epf <= 6:
                    f = ep - 7
                    if (p >> f) & 1:
                        ap(f | (ep << 6) | (epawn << 16) | (1 << 20))
                        has_ep = True
            else:
                if epf >= 1:
                    f = ep + 7
                    if (p >> f) & 1:
                        ap(f | (ep << 6) | (epawn << 16) | (1 << 20))
                        has_ep = True
                if epf <= 6:
                    f = ep + 9
                    if (p >> f) & 1:
                        ap(f | (ep << 6) | (epawn << 16) | (1 << 20))
                        has_ep = True

    # ---- knights ----
    n = bb[KNIGHT | (side << 3)]
    while n:
        b = n & -n
        s = b.bit_length() - 1
        n ^= b
        att = KNIGHT_ATT[s] & (enemy | free)
        caps = att & enemy
        qui = att & free
        while caps:
            c = caps & -caps
            t = c.bit_length() - 1
            caps ^= c
            ap(s | (t << 6) | (mail[t] << 16))
        while qui:
            c = qui & -qui
            t = c.bit_length() - 1
            qui ^= c
            ap(s | (t << 6))

    # ---- sliders ----
    for ptype in (BISHOP, ROOK, QUEEN):
        t = bb[ptype | (side << 3)]
        while t:
            b = t & -t
            s = b.bit_length() - 1
            t ^= b
            if ptype == ROOK:
                att = rook_att(s, occ)
            elif ptype == BISHOP:
                att = bishop_att(s, occ)
            else:
                att = rook_att(s, occ) | bishop_att(s, occ)
            att &= enemy | free
            caps = att & enemy
            qui = att & free
            while caps:
                c = caps & -caps
                d = c.bit_length() - 1
                caps ^= c
                ap(s | (d << 6) | (mail[d] << 16))
            while qui:
                c = qui & -qui
                d = c.bit_length() - 1
                qui ^= c
                ap(s | (d << 6))

    # ---- king ----
    ks = pos.kings[side]
    foe = side ^ 1
    att = KING_ATT[ks] & (enemy | free)
    caps = att & enemy
    qui = att & free
    while caps:
        c = caps & -caps
        d = c.bit_length() - 1
        caps ^= c
        if not is_attacked(pos, d, foe):
            ap(ks | (d << 6) | (mail[d] << 16))
    while qui:
        c = qui & -qui
        d = c.bit_length() - 1
        qui ^= c
        if not is_attacked(pos, d, foe):
            ap(ks | (d << 6))

    # ---- castling ----
    if not in_check:
        if side == WHITE:
            if (pos.cas & C_WK) and mail[4] == WK and mail[7] == WR \
                    and not (occ & 0x60) \
                    and not is_attacked(pos, 5, BLACK) and not is_attacked(pos, 6, BLACK):
                ap(4 | (6 << 6))
            if (pos.cas & C_WQ) and mail[4] == WK and mail[0] == WR \
                    and not (occ & 0x0E) \
                    and not is_attacked(pos, 3, BLACK) and not is_attacked(pos, 2, BLACK):
                ap(4 | (2 << 6))
        else:
            if (pos.cas & C_BK) and mail[60] == BK and mail[63] == BR \
                    and not (occ & 0x6000000000000000) \
                    and not is_attacked(pos, 61, WHITE) and not is_attacked(pos, 62, WHITE):
                ap(60 | (62 << 6))
            if (pos.cas & C_BQ) and mail[60] == BK and mail[56] == BR \
                    and not (occ & 0x0E00000000000000) \
                    and not is_attacked(pos, 59, WHITE) and not is_attacked(pos, 58, WHITE):
                ap(60 | (58 << 6))

    # ---- legality ----
    if in_check:
        out = []
        for m in moves:
            make(pos, m)
            if not is_attacked(pos, pos.kings[side], foe):
                out.append(m)
            unmake(pos)
        return out
    if pins:
        out = []
        kbase = ks * 64
        for m in moves:
            frm = m & 63
            to = (m >> 6) & 63
            if not (pins & (1 << frm)):
                out.append(m)
            elif (m >> 20) & 1:
                make(pos, m)
                ok = not is_attacked(pos, pos.kings[side], side ^ 1)
                unmake(pos)
                if ok:
                    out.append(m)
            elif (LINEMASK[kbase + frm] >> to) & 1:
                out.append(m)
        return out
    # en passant can uncover the king in rare cases: verify those
    if not has_ep:
        return moves
    out = []
    for m in moves:
        if (m >> 20) & 1:
            make(pos, m)
            ok = not is_attacked(pos, pos.kings[side], side ^ 1)
            unmake(pos)
            if ok:
                out.append(m)
        else:
            out.append(m)
    return out


def gen_captures(pos):
    """legal captures and promotions for the side to move"""
    side = pos.side
    occ = pos.occ
    own = pos.occw if side == WHITE else pos.occb
    enemy = pos.occb if side == WHITE else pos.occw
    free = ALL ^ occ
    bb = pos.bb
    mail = pos.mail
    moves = []
    ap = moves.append
    pins = _pins(pos, own)
    has_ep = False

    p = bb[PAWN | (side << 3)]
    if p:
        if side == WHITE:
            promo_rank = RANK_8
            epawn = BP
            pq, pn = WQ, WN
            push = (p << 8) & free
            pr_ = push & RANK_8
            c1 = ((p & NOT_A) << 7) & enemy
            c2 = ((p & NOT_H) << 9) & enemy
            off1, off2 = -7, -9
        else:
            promo_rank = RANK_1
            epawn = WP
            pq, pn = BQ, BN
            push = (p >> 8) & free
            pr_ = push & RANK_1
            c1 = ((p & NOT_A) >> 9) & enemy
            c2 = ((p & NOT_H) >> 7) & enemy
            off1, off2 = 9, 7
        frmoff = -8 if side == WHITE else 8
        for cg, off in ((c1, off1), (c2, off2)):
            ncg = cg & ~promo_rank
            pcg = cg & promo_rank
            while ncg:
                b = ncg & -ncg
                t = b.bit_length() - 1
                ncg ^= b
                ap((t << 6) | (t + off) | (mail[t] << 16))
            while pcg:
                b = pcg & -pcg
                t = b.bit_length() - 1
                pcg ^= b
                base = (t + off) | (t << 6) | (mail[t] << 16)
                ap(base | (pq << 12))
                ap(base | (pn << 12))
        while pr_:
            b = pr_ & -pr_
            t = b.bit_length() - 1
            pr_ ^= b
            base = (t + frmoff) | (t << 6)
            ap(base | (pq << 12))
            ap(base | (pn << 12))
        ep = pos.ep
        if ep != NOEP:
            epf = ep & 7
            if side == WHITE:
                if epf >= 1:
                    f = ep - 9
                    if (p >> f) & 1:
                        ap(f | (ep << 6) | (epawn << 16) | (1 << 20))
                        has_ep = True
                if epf <= 6:
                    f = ep - 7
                    if (p >> f) & 1:
                        ap(f | (ep << 6) | (epawn << 16) | (1 << 20))
                        has_ep = True
            else:
                if epf >= 1:
                    f = ep + 7
                    if (p >> f) & 1:
                        ap(f | (ep << 6) | (epawn << 16) | (1 << 20))
                        has_ep = True
                if epf <= 6:
                    f = ep + 9
                    if (p >> f) & 1:
                        ap(f | (ep << 6) | (epawn << 16) | (1 << 20))
                        has_ep = True

    for ptype in (KNIGHT, BISHOP, ROOK, QUEEN):
        t = bb[ptype | (side << 3)]
        while t:
            b = t & -t
            s = b.bit_length() - 1
            t ^= b
            if ptype == KNIGHT:
                att = KNIGHT_ATT[s] & enemy
            elif ptype == ROOK:
                att = rook_att(s, occ) & enemy
            elif ptype == BISHOP:
                att = bishop_att(s, occ) & enemy
            else:
                att = (rook_att(s, occ) | bishop_att(s, occ)) & enemy
            while att:
                c = att & -att
                d = c.bit_length() - 1
                att ^= c
                ap(s | (d << 6) | (mail[d] << 16))

    ks = pos.kings[side]
    foe = side ^ 1
    att = KING_ATT[ks] & enemy
    while att:
        c = att & -att
        d = c.bit_length() - 1
        att ^= c
        if not is_attacked(pos, d, foe):
            ap(ks | (d << 6) | (mail[d] << 16))

    if pos.check:
        out = []
        for m in moves:
            make(pos, m)
            if not is_attacked(pos, pos.kings[side], foe):
                out.append(m)
            unmake(pos)
        return out
    if pins:
        out = []
        kbase = ks * 64
        for m in moves:
            frm = m & 63
            to = (m >> 6) & 63
            if not (pins & (1 << frm)):
                out.append(m)
            elif (m >> 20) & 1:
                make(pos, m)
                ok = not is_attacked(pos, pos.kings[side], side ^ 1)
                unmake(pos)
                if ok:
                    out.append(m)
            elif (LINEMASK[kbase + frm] >> to) & 1:
                out.append(m)
        return out
    if not has_ep:
        return moves
    out = []
    for m in moves:
        if (m >> 20) & 1:
            make(pos, m)
            ok = not is_attacked(pos, pos.kings[side], side ^ 1)
            unmake(pos)
            if ok:
                out.append(m)
        else:
            out.append(m)
    return out


# =====================================================================
#  Evaluation
# =====================================================================
def evaluate(pos):
    bb = pos.bb
    mg = pos.pmg
    eg = pos.peg
    phase = pos.pph

    if phase > 24:
        phase = 24

    wp = bb[WP]
    bp = bb[BP]
    wkc = pos.kings[1] * 64
    bkc = pos.kings[0] * 64
    if wp:
        t = wp
        while t:
            b = t & -t
            s = b.bit_length() - 1
            t ^= b
            if not (wp & ADJF[s]):
                mg -= 13
                eg -= 17
            if (wp & FILEM[s]) != b:
                mg -= 9
                eg -= 16
            if not (bp & PASSM[0][s]):
                r = s >> 3
                kd = KDIST[wkc + s]
                eg += PASS_EG[r] + (12 - kd) * 3
                mg += PASS_MG[r]
    if bp:
        t = bp
        while t:
            b = t & -t
            s = b.bit_length() - 1
            t ^= b
            if not (bp & ADJF[s]):
                mg += 13
                eg += 17
            if (bp & FILEM[s]) != b:
                mg += 9
                eg += 16
            if not (wp & PASSM[1][s]):
                r = 7 - (s >> 3)
                kd = KDIST[bkc + s]
                eg -= PASS_EG[r] + (12 - kd) * 3
                mg -= PASS_MG[r]

    # knight mobility
    ow = pos.occw
    ob = pos.occb
    t = bb[WN]
    while t:
        b = t & -t
        s = b.bit_length() - 1
        t ^= b
        c = (KNIGHT_ATT[s] & (ALL ^ ow)).bit_count()
        mg += KNIGHT_MOB[c]
        eg += KNIGHT_MOB[c]
    t = bb[BN]
    while t:
        b = t & -t
        s = b.bit_length() - 1
        t ^= b
        c = (KNIGHT_ATT[s] & (ALL ^ ob)).bit_count()
        mg -= KNIGHT_MOB[c]
        eg -= KNIGHT_MOB[c]

    # bishop pair
    t = bb[WB]
    if t & (t - 1):
        mg += 32
        eg += 48
    t = bb[BB]
    if t & (t - 1):
        mg -= 32
        eg -= 48

    # rooks on open / semi-open files
    t = bb[WR]
    while t:
        b = t & -t
        s = b.bit_length() - 1
        t ^= b
        fm = FILE_A << (s & 7)
        if not (wp | bp) & fm:
            mg += 20
            eg += 12
        elif not wp & fm:
            mg += 9
            eg += 6
        if s >> 3 == 6:
            mg += 12
            eg += 18
    t = bb[BR]
    while t:
        b = t & -t
        s = b.bit_length() - 1
        t ^= b
        fm = FILE_A << (s & 7)
        if not (wp | bp) & fm:
            mg -= 20
            eg -= 12
        elif not bp & fm:
            mg -= 9
            eg -= 6
        if s >> 3 == 1:
            mg -= 12
            eg -= 18

    # king safety: pawn shield
    wq = 1 if bb[WQ] else 0
    bq = 1 if bb[BQ] else 0
    for side in (WHITE, BLACK):
        ksq = pos.kings[side]
        r = ksq >> 3
        f = ksq & 7
        pawns = bb[WP] if side == WHITE else bb[BP]
        miss = 0
        for df in (-1, 0, 1):
            ff = f + df
            if 0 <= ff < 8:
                rr = r + 1 if side == WHITE else r - 1
                if 0 <= rr < 8 and not (pawns & (1 << (rr * 8 + ff))):
                    miss += 1
        if miss:
            if side == WHITE:
                w = 13 + 9 * bq
                mg -= miss * w
                eg -= miss * 5
            else:
                w = 13 + 9 * wq
                mg += miss * w
                eg += miss * 5

    if phase >= 24:
        sc = mg
    elif phase <= 0:
        sc = eg
    else:
        sc = (mg * phase + eg * (24 - phase)) // 24
    return sc if pos.side == WHITE else -sc


# =====================================================================
#  Search
# =====================================================================
_nodes = 0
_stop_time = 0.0
_abort = False
_stop_flag = False
_quit_flag = False
_STOP = [0, 0]


def _tick():
    global _abort
    if _abort:
        return
    if _STOP[0] != _STOP[1] or _quit_flag or time.monotonic() > _stop_time:
        _abort = True


def quiesce(pos, alpha, beta, ply):
    global _nodes
    _nodes += 1
    if _abort:
        return alpha
    if not (_nodes & 1023):
        _tick()
        if _abort:
            return alpha
    stand = evaluate(pos)
    if stand >= beta:
        return beta
    if stand > alpha:
        alpha = stand
    moves = gen_captures(pos)
    if not moves:
        return alpha
    scored = []
    mail = pos.mail
    ap = scored.append
    for m in moves:
        cap = (m >> 16) & 15
        ap((((VAL_MG[cap & 7] << 4) - VAL_MG[mail[m & 63] & 7]) << 21) | m)
    scored.sort(reverse=True)
    best = alpha
    for v in scored:
        m = v & MV_MASK
        cap = (m >> 16) & 15
        if cap and stand + VAL_MG[cap & 7] + 180 < alpha:
            continue
        make(pos, m)
        s = -quiesce(pos, -beta, -alpha, ply + 1)
        unmake(pos)
        if s >= beta:
            return beta
        if s > best:
            best = s
    return best


def search(pos, depth, alpha, beta, ply):
    global _nodes
    _nodes += 1
    if _abort:
        return alpha
    if not (_nodes & 1023):
        _tick()
        if _abort:
            return alpha

    if pos.half >= 100:
        return 0

    key = pos.key
    idx = key & TT_MASK
    tt_move = 0
    if TT_KEY[idx] == key:
        v = TT_VAL[idx]
        tt_move = v & MV_MASK
        td = (v >> 39) & 127
        tf = (v >> 37) & 3
        ts = ((v >> 21) & 0xFFFF) - 32768
        if td >= depth:
            if tf == TT_EXACT:
                return ts
            if tf == TT_ALPHA:
                if ts <= alpha:
                    return ts
            elif tf == TT_BETA:
                if ts >= beta:
                    return ts

    if depth <= 0:
        return quiesce(pos, alpha, beta, ply)

    in_check = pos.check
    moves = gen_moves(pos)
    n = len(moves)
    if n == 0:
        return -MATE + ply if in_check else 0

    # null move
    if (not in_check) and depth >= 3 and ply > 0:
        side = pos.side
        bbp = pos.bb
        if bbp[WN | (side << 3)] or bbp[WB | (side << 3)] or \
           bbp[WR | (side << 3)] or bbp[WQ | (side << 3)]:
            ra_o = pos.ra
            ba_o = pos.ba
            chk_o = pos.check
            ep_o = pos.ep
            pos.side = side ^ 1
            pos.key ^= ZS
            pos.ep = NOEP
            ks = pos.kings[pos.side]
            occ = pos.occ
            pos.ra = rook_att(ks, occ)
            pos.ba = bishop_att(ks, occ)
            atk = side
            pos.check = bool((pos.ra & (bbp[ROOK | (atk << 3)] | bbp[QUEEN | (atk << 3)])) |
                             (pos.ba & (bbp[BISHOP | (atk << 3)] | bbp[QUEEN | (atk << 3)])) |
                             (PAWN_ATT[atk][ks] & bbp[PAWN | (atk << 3)]) |
                             (KNIGHT_ATT[ks] & bbp[KNIGHT | (atk << 3)]) |
                             (KING_ATT[ks] & bbp[KING | (atk << 3)]))
            red = 2 + (depth >> 3)
            s = -search(pos, depth - 1 - red, -beta, -beta + 1, ply + 1)
            pos.side = side
            pos.key ^= ZS
            pos.ep = ep_o
            pos.ra = ra_o
            pos.ba = ba_o
            pos.check = chk_o
            if s >= beta:
                return beta

    scored = []
    k0 = KK[ply][0]
    k1 = KK[ply][1]
    hist = HIST[pos.side]
    mail = pos.mail
    ap = scored.append
    for m in moves:
        cap = (m >> 16) & 15
        if m == tt_move:
            sc = 3000000
        elif cap:
            sc = 2000000 + (VAL_MG[cap & 7] << 4) - VAL_MG[mail[m & 63] & 7]
        elif m == k0:
            sc = 1900000
        elif m == k1:
            sc = 1800000
        else:
            sc = hist[((m & 63) << 6) | ((m >> 6) & 63)]
        ap((sc << 21) | m)
    scored.sort(reverse=True)

    alpha0 = alpha
    best = -BIG
    best_move = 0
    quiet_tried = 0
    futility = False
    if depth <= 2 and not in_check:
        futility = True
        fmg = pos.pmg
        feg = pos.peg
        fph = pos.pph
        if fph >= 24:
            fv = fmg
        elif fph <= 0:
            fv = feg
        else:
            fv = (fmg * fph + feg * (24 - fph)) // 24
        if pos.side == BLACK:
            fv = -fv
        fmargin = fv + 140 + 120 * depth
    for v in scored:
        m = v & MV_MASK
        cap = (m >> 16) & 15
        sc = v >> 21
        if futility and sc < 1900000 and fmargin < alpha:
            continue
        make(pos, m)
        d0 = depth - 1
        if cap or in_check or sc >= 1900000 or depth < 3:
            s = -search(pos, d0, -alpha - 1, -alpha, ply + 1)
            if s > alpha:
                s = -search(pos, d0, -beta, -alpha, ply + 1)
        else:
            quiet_tried += 1
            red = 0
            if quiet_tried > 3:
                red = 1
            if quiet_tried > 6 and depth > 4:
                red = 2
            d2 = d0 - red
            if d2 < 1:
                d2 = 1
            s = -search(pos, d2, -alpha - 1, -alpha, ply + 1)
            if s > alpha:
                s = -search(pos, d0, -alpha - 1, -alpha, ply + 1)
                if s > alpha:
                    s = -search(pos, d0, -beta, -alpha, ply + 1)
        unmake(pos)
        if s > best:
            best = s
            best_move = m
        if s > alpha:
            alpha = s
            if s >= beta:
                if not cap:
                    KK[ply][1] = KK[ply][0]
                    KK[ply][0] = m
                    hist[((m & 63) << 6) | ((m >> 6) & 63)] += depth * depth
                break

    if not _abort:
        if best <= alpha0:
            flag = TT_ALPHA
        elif best >= beta:
            flag = TT_BETA
        else:
            flag = TT_EXACT
        sv = best
        if sv > MATE - 2000:
            sv = MATE - 2000
        elif sv < -MATE + 2000:
            sv = -MATE + 2000
        ov = TT_VAL[idx]
        if TT_KEY[idx] != key or depth >= ((ov >> 39) & 127):
            TT_KEY[idx] = key
            TT_VAL[idx] = (best_move & MV_MASK) | ((sv + 32768) << 21) | (flag << 37) | (depth << 39)
    return best


# =====================================================================
#  Root / iterative deepening
# =====================================================================
def root_search(pos, depth, alpha, beta, root_moves):
    best = -BIG
    best_move = root_moves[0]
    scores = {}
    rep = REP
    for i, m in enumerate(root_moves):
        make(pos, m)
        if i == 0:
            s = -search(pos, depth - 1, -beta, -alpha, 1)
        else:
            s = -search(pos, depth - 1, -alpha - 1, -alpha, 1)
            if s > alpha and s < beta:
                s = -search(pos, depth - 1, -beta, -alpha, 1)
        if rep and rep.get(pos.key, 0) >= 2:
            s = 0
        unmake(pos)
        if _abort:
            break
        scores[m] = s
        if s > best:
            best = s
            best_move = m
        if s > alpha:
            alpha = s
    return best, best_move, scores


def think(pos, budget, maxdepth=60):
    global _abort, _stop_time
    _abort = False
    _stop_time = time.monotonic() + budget
    root_moves = gen_moves(pos)
    if not root_moves:
        return 0, 0
    if len(root_moves) == 1:
        return root_moves[0], 0
    best_move = root_moves[0]
    best_score = 0
    prev = {}
    depth = 0
    while depth < maxdepth:
        depth += 1
        if prev:
            scored = [(prev.get(m, -99999), m) for m in root_moves]
            scored.sort(reverse=True)
            ordered = [m for _, m in scored]
        else:
            ordered = root_moves
        alpha = -BIG
        beta = BIG
        use_asp = depth >= 4 and -20000 < best_score < 20000
        if use_asp:
            w = 40 + 12 * depth
            alpha = best_score - w
            beta = best_score + w
        try:
            sc, mv, scores = root_search(pos, depth, alpha, beta, ordered)
            if use_asp and (sc >= beta or sc <= alpha):
                sc, mv, scores = root_search(pos, depth, -BIG, BIG, ordered)
        except Exception:
            break
        if _abort:
            break
        prev = scores
        best_move = mv
        best_score = sc
        if sc >= MATE - 200 or sc <= -MATE + 200:
            break
        if time.monotonic() > _stop_time:
            break
    return best_move, best_score


# =====================================================================
#  UCI
# =====================================================================
_sq = {}
for _i in range(64):
    _sq[chr(ord('a') + (_i & 7)) + str((_i >> 3) + 1)] = _i


def parse_move(pos, text):
    if len(text) < 4:
        return 0
    frm = _sq.get(text[0:2])
    to = _sq.get(text[2:4])
    if frm is None or to is None:
        return 0
    promo = 0
    if len(text) >= 5:
        promo = {'p': WP, 'n': WN, 'b': WB, 'r': WR, 'q': WQ, 'k': WK}.get(text[4], 0)
        if promo and pos.side == BLACK:
            promo += 8
    for m in gen_moves(pos):
        if (m & 63) == frm and ((m >> 6) & 63) == to:
            if promo == 0 or ((m >> 12) & 15) == promo:
                return m
    if promo == 0 and (pos.mail[frm] & 7) == KING and (frm == 4 or frm == 60):
        for cand in (6, 2, 62, 58):
            for m in gen_moves(pos):
                if (m & 63) == frm and ((m >> 6) & 63) == cand:
                    return m
    return 0


def move_to_uci(m):
    frm = m & 63
    to = (m >> 6) & 63
    promo = (m >> 12) & 15
    s = chr(ord('a') + (frm & 7)) + str((frm >> 3) + 1)
    s += chr(ord('a') + (to & 7)) + str((to >> 3) + 1)
    if promo:
        s += 'pnbrqk'[(promo & 7) - 1]
    return s


def out(line):
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


_cmdq = queue.Queue()


def _reader():
    while True:
        line = sys.stdin.readline()
        if not line:
            _cmdq.put(None)
            return
        t = line.strip()
        if not t:
            continue
        if t.startswith('stop'):
            _STOP[0] += 1
        elif t.startswith('quit'):
            globals()['_quit_flag'] = True
        elif t.startswith('go'):
            _STOP[1] = _STOP[0]
        _cmdq.put(t)


def _perft(pos, depth):
    moves = gen_moves(pos)
    if depth <= 1:
        return len(moves)
    total = 0
    for m in moves:
        make(pos, m)
        total += _perft(pos, depth - 1)
        unmake(pos)
    return total


def main():
    global _stop_flag, _quit_flag
    sys.setswitchinterval(0.002)
    threading.Thread(target=_reader, daemon=True).start()
    pos = Pos()
    pos.set_fen(STARTFEN)
    REP.clear()
    REP[pos.key] = 1
    movelist = []
    start_fen = STARTFEN
    while True:
        line = _cmdq.get()
        if line is None:
            break
        parts = line.split()
        cmd = parts[0]
        if cmd == 'quit':
            break
        elif cmd == 'uci':
            out('id name Baccala')
            out('id author baccala')
            out('uciok')
        elif cmd == 'isready':
            out('readyok')
        elif cmd == 'ucinewgame':
            TT_KEY[:] = [0] * TT_SIZE
            TT_VAL[:] = [0] * TT_SIZE
            HIST[:] = [[0] * 4096, [0] * 4096]
            for i in range(128):
                KK[i][0] = 0
                KK[i][1] = 0
            pos.set_fen(STARTFEN)
            REP.clear()
            REP[pos.key] = 1
            movelist = []
            start_fen = STARTFEN
            out('readyok')
        elif cmd == 'position':
            try:
                i = 1
                if len(parts) > 1 and parts[1] == 'startpos':
                    pos.set_fen(STARTFEN)
                    start_fen = STARTFEN
                    i = 2
                elif len(parts) > 1 and parts[1] == 'fen':
                    fen = ' '.join(parts[2:8])
                    pos.set_fen(fen)
                    start_fen = fen
                    i = 8
                else:
                    i = 1
                while i < len(parts):
                    if parts[i] == 'moves':
                        i += 1
                        break
                    i += 1
                REP.clear()
                REP[pos.key] = 1
                movelist = []
                while i < len(parts):
                    m = parse_move(pos, parts[i])
                    i += 1
                    if m:
                        make(pos, m)
                        movelist.append(parts[i - 1])
                        REP[pos.key] = REP.get(pos.key, 0) + 1
            except Exception:
                pass
        elif cmd == 'go':
            _quit_flag = False
            wtime = btime = winc = binc = 0
            movestogo = movetime = depth_lim = 0
            infinite = False
            i = 1
            while i < len(parts):
                a = parts[i]
                if a == 'wtime' and i + 1 < len(parts):
                    wtime = int(parts[i + 1]); i += 2
                elif a == 'btime' and i + 1 < len(parts):
                    btime = int(parts[i + 1]); i += 2
                elif a == 'winc' and i + 1 < len(parts):
                    winc = int(parts[i + 1]); i += 2
                elif a == 'binc' and i + 1 < len(parts):
                    binc = int(parts[i + 1]); i += 2
                elif a == 'movestogo' and i + 1 < len(parts):
                    movestogo = int(parts[i + 1]); i += 2
                elif a == 'movetime' and i + 1 < len(parts):
                    movetime = int(parts[i + 1]); i += 2
                elif a == 'depth' and i + 1 < len(parts):
                    depth_lim = int(parts[i + 1]); i += 2
                elif a == 'infinite':
                    infinite = True; i += 1
                else:
                    i += 1
            maxdepth = 60
            if infinite:
                budget = 100000.0
            elif movetime:
                budget = movetime / 1000.0
            elif depth_lim:
                budget = 100000.0
                maxdepth = depth_lim
            else:
                tm = (wtime if pos.side == WHITE else btime) / 1000.0
                inc = (winc if pos.side == WHITE else binc) / 1000.0
                if tm <= 0.0 and inc <= 0.0:
                    tm = 1.0
                n = movestogo if movestogo > 0 else 25
                budget = tm / n * 0.8 + inc * 0.7
                cap = tm * 0.45
                if cap > tm - 0.25:
                    cap = tm - 0.25
                if budget > cap:
                    budget = cap
                if budget < 0.03:
                    budget = 0.03
            mv = 0
            try:
                mv, sc = think(pos, budget, maxdepth)
            except Exception:
                mv = 0
            if mv == 0:
                # safety net: rebuild the position and pick any legal move
                try:
                    pos.set_fen(start_fen)
                    REP.clear()
                    REP[pos.key] = 1
                    for u in movelist:
                        mm = parse_move(pos, u)
                        if mm:
                            make(pos, mm)
                            REP[pos.key] = REP.get(pos.key, 0) + 1
                    lm = gen_moves(pos)
                    mv = lm[0] if lm else 0
                    if lm:
                        try:
                            mv2, sc2 = think(pos, min(budget, 1.0), 4)
                            if mv2:
                                mv = mv2
                        except Exception:
                            pass
                except Exception:
                    mv = 0
            if mv:
                movelist.append(move_to_uci(mv))
                REP[pos.key] = REP.get(pos.key, 0) + 1
                out('bestmove ' + move_to_uci(mv))
            else:
                out('bestmove 0000')
        elif cmd == 'perft':
            d = int(parts[1]) if len(parts) > 1 else 1
            out('perft %d' % _perft(pos, d))
        elif cmd == 'eval':
            out('eval %d' % evaluate(pos))
        elif cmd == 'stop':
            pass


if __name__ == '__main__':
    main()