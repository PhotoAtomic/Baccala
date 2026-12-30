#!/usr/bin/env python3
"""engine.py -- a UCI chess engine written in pure Python (stdlib only).

Representation: 0x88 mailbox.  square = rank*16 + file  (rank 0 == rank "1").
Piece code = type | (color << 3)   with PAWN=1 .. KING=6, WHITE=0, BLACK=1.
Moves are tuples (frm, to, piece, captured, promo).
"""

import sys
import time
from operator import itemgetter
from random import Random

# --------------------------------------------------------------------------
# constants
# --------------------------------------------------------------------------
PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING = 1, 2, 3, 4, 5, 6
WHITE, BLACK = 0, 1
INF = 1 << 28
MATE = 1000000
MAXPLY = 64

VAL = [0, 100, 320, 330, 500, 900, 0, 0]

_EMPTY = []

FILES = "abcdefgh"
SQ = {}
for _f in range(8):
    for _r in range(8):
        SQ[FILES[_f] + str(_r + 1)] = _r * 16 + _f

CH2PC = {}
for _t, _ch in enumerate("PNBRQK", 1):
    CH2PC[_ch] = _t
    CH2PC[_ch.lower()] = _t | 8

ALL_DIRS = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))
KNIGHT_D = ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2))
KING_D = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))

# --------------------------------------------------------------------------
# tables
# --------------------------------------------------------------------------
RAY8 = [()] * 128
DIAG_RAYS = [()] * 128
ORTH_RAYS = [()] * 128
KNIGHT_ATK = [()] * 128
KING_ATK = [()] * 128
PAWN_ATKBY = [(), ()]
CASTLE_FROM = [15] * 128
CASTLE_TO = [15] * 128
CASTLE_INFO = [(), ()]
PROMOS = [(), ()]
ATKDIAG = [0] * 16
ATKORTH = [0] * 16
PST = [None] * 8
SQVAL = [[0] * 128 for _ in range(16)]
KDIFF = [[0] * 128 for _ in range(16)]
CAPSCORE = [[0] * 16 for _ in range(16)]

PST_ROWS = [
    None,
    [   # pawn, written rank8 .. rank1
        [0, 0, 0, 0, 0, 0, 0, 0],
        [50, 50, 50, 50, 50, 50, 50, 50],
        [10, 10, 20, 30, 30, 20, 10, 10],
        [5, 5, 10, 25, 25, 10, 5, 5],
        [0, 0, 0, 20, 20, 0, 0, 0],
        [5, -5, -10, 0, 0, -10, -5, 5],
        [5, 10, 10, -20, -20, 10, 10, 5],
        [0, 0, 0, 0, 0, 0, 0, 0],
    ],
    [   # knight
        [-50, -40, -30, -30, -30, -30, -40, -50],
        [-40, -20, 0, 0, 0, 0, -20, -40],
        [-30, 0, 10, 15, 15, 10, 0, -30],
        [-30, 5, 15, 20, 20, 15, 5, -30],
        [-30, 0, 15, 20, 20, 15, 0, -30],
        [-30, 5, 10, 15, 15, 10, 5, -30],
        [-40, -20, 0, 5, 5, 0, -20, -40],
        [-50, -40, -30, -30, -30, -30, -40, -50],
    ],
    [   # bishop
        [-20, -10, -10, -10, -10, -10, -10, -20],
        [-10, 0, 0, 0, 0, 0, 0, -10],
        [-10, 0, 5, 10, 10, 5, 0, -10],
        [-10, 5, 5, 10, 10, 5, 5, -10],
        [-10, 0, 10, 10, 10, 10, 0, -10],
        [-10, 10, 10, 10, 10, 10, 10, -10],
        [-10, 5, 0, 0, 0, 0, 5, -10],
        [-20, -10, -10, -10, -10, -10, -10, -20],
    ],
    [   # rook
        [0, 0, 0, 0, 0, 0, 0, 0],
        [5, 10, 10, 10, 10, 10, 10, 5],
        [-5, 0, 0, 0, 0, 0, 0, -5],
        [-5, 0, 0, 0, 0, 0, 0, -5],
        [-5, 0, 0, 0, 0, 0, 0, -5],
        [-5, 0, 0, 0, 0, 0, 0, -5],
        [-5, 0, 0, 0, 0, 0, 0, -5],
        [0, 0, 0, 5, 5, 0, 0, 0],
    ],
    [   # queen
        [-20, -10, -10, -5, -5, -10, -10, -20],
        [-10, 0, 0, 0, 0, 0, 0, -10],
        [-10, 0, 5, 5, 5, 5, 0, -10],
        [-5, 0, 5, 5, 5, 5, 0, -5],
        [0, 0, 5, 5, 5, 5, 0, -5],
        [-10, 5, 5, 5, 5, 5, 0, -10],
        [-10, 0, 5, 0, 0, 0, 0, -10],
        [-20, -10, -10, -5, -5, -10, -10, -20],
    ],
    [   # king, middlegame
        [-30, -40, -40, -50, -50, -40, -40, -30],
        [-30, -40, -40, -50, -50, -40, -40, -30],
        [-30, -40, -40, -50, -50, -40, -40, -30],
        [-30, -40, -40, -50, -50, -40, -40, -30],
        [-20, -30, -30, -40, -40, -30, -30, -20],
        [-10, -20, -20, -20, -20, -20, -20, -10],
        [20, 20, 0, 0, 0, 0, 20, 20],
        [20, 30, 10, 0, 0, 10, 30, 20],
    ],
]

KING_END_ROWS = [
    [-50, -40, -30, -20, -20, -30, -40, -50],
    [-30, -20, -10, 0, 0, -10, -20, -30],
    [-30, -10, 20, 30, 30, 20, -10, -30],
    [-30, -10, 30, 40, 40, 30, -10, -30],
    [-30, -10, 30, 40, 40, 30, -10, -30],
    [-30, -10, 20, 30, 30, 20, -10, -30],
    [-30, -30, 0, 0, 0, 0, -30, -30],
    [-50, -30, -30, -30, -30, -30, -30, -50],
]


def _build():
    global RAY8, DIAG_RAYS, ORTH_RAYS, KNIGHT_ATK, KING_ATK, PAWN_ATKBY
    global CASTLE_FROM, CASTLE_TO, CASTLE_INFO, PROMOS, SQVAL, PST, KDIFF
    global ATKDIAG, ATKORTH, CAPSCORE

    for sq in range(128):
        if sq & 0x88:
            continue
        r, f = sq >> 4, sq & 15
        rl = []
        for dr, df in ALL_DIRS:
            ray = []
            rr, ff = r + dr, f + df
            while 0 <= rr < 8 and 0 <= ff < 8:
                ray.append(rr * 16 + ff)
                rr += dr
                ff += df
            rl.append(tuple(ray))
        RAY8[sq] = tuple(rl)
        DIAG_RAYS[sq] = (rl[1], rl[3], rl[5], rl[7])
        ORTH_RAYS[sq] = (rl[0], rl[2], rl[4], rl[6])

        lst = []
        for dr, df in KNIGHT_D:
            rr, ff = r + dr, f + df
            if 0 <= rr < 8 and 0 <= ff < 8:
                lst.append(rr * 16 + ff)
        KNIGHT_ATK[sq] = tuple(lst)
        lst = []
        for dr, df in KING_D:
            rr, ff = r + dr, f + df
            if 0 <= rr < 8 and 0 <= ff < 8:
                lst.append(rr * 16 + ff)
        KING_ATK[sq] = tuple(lst)

    for by in (0, 1):
        tab = [()] * 128
        for sq in range(128):
            if sq & 0x88:
                continue
            res = []
            if by == WHITE:
                for p in (sq - 15, sq - 17):
                    if 0 <= p < 128 and not (p & 0x88) and (p >> 4) == (sq >> 4) - 1:
                        res.append(p)
            else:
                for p in (sq + 15, sq + 17):
                    if 0 <= p < 128 and not (p & 0x88) and (p >> 4) == (sq >> 4) + 1:
                        res.append(p)
            tab[sq] = tuple(res)
        PAWN_ATKBY[by] = tab

    # masks of castling rights that REMAIN when something moves from/to a square
    CASTLE_FROM[0] = 13     # a1  (loses white queenside)
    CASTLE_FROM[7] = 14     # h1  (loses white kingside)
    CASTLE_FROM[4] = 12     # e1  (loses both)
    CASTLE_FROM[112] = 7    # a8  (loses black queenside)
    CASTLE_FROM[119] = 11   # h8  (loses black kingside)
    CASTLE_FROM[116] = 3    # e8  (loses both)
    CASTLE_TO[0] = 13
    CASTLE_TO[7] = 14
    CASTLE_TO[112] = 7
    CASTLE_TO[119] = 11

    CASTLE_INFO[WHITE] = (
        (1, 4, 6, 7, 5, (5, 6), (4, 5, 6)),
        (2, 4, 2, 0, 3, (1, 2, 3), (4, 3, 2)),
    )
    CASTLE_INFO[BLACK] = (
        (4, 116, 118, 119, 117, (117, 118), (116, 117, 118)),
        (8, 116, 114, 112, 115, (113, 114, 115), (116, 115, 114)),
    )
    for c in (0, 1):
        PROMOS[c] = (QUEEN | (c << 3), ROOK | (c << 3),
                     BISHOP | (c << 3), KNIGHT | (c << 3))

    for t in range(1, 7):
        rows = PST_ROWS[t]
        tw = [0] * 128
        tb = [0] * 128
        for r in range(8):
            for f in range(8):
                tw[r * 16 + f] = rows[7 - r][f]
                tb[r * 16 + f] = rows[r][f]
        PST[t] = (tw, tb)
        for c in (0, 1):
            pc = t | (c << 3)
            sgn = 1 if c == WHITE else -1
            tab = tw if c == WHITE else tb
            row = SQVAL[pc]
            for sq in range(128):
                if not (sq & 0x88):
                    row[sq] = sgn * (VAL[t] + tab[sq])

    # difference between endgame and middlegame king evaluation
    for c in (0, 1):
        pc = KING | (c << 3)
        sgn = 1 if c == WHITE else -1
        rows = KING_END_ROWS
        tw = [0] * 128
        tb = [0] * 128
        for r in range(8):
            for f in range(8):
                tw[r * 16 + f] = rows[7 - r][f]
                tb[r * 16 + f] = rows[r][f]
        kd = KDIFF[pc]
        ks = SQVAL[pc]
        for sq in range(128):
            if not (sq & 0x88):
                tab = tw if c == WHITE else tb
                kd[sq] = sgn * tab[sq] - ks[sq]

    for pc in range(16):
        t = pc & 7
        ATKDIAG[pc] = 1 if t == BISHOP or t == QUEEN else 0
        ATKORTH[pc] = 1 if t == ROOK or t == QUEEN else 0

    for v in range(16):
        vt = v & 7
        if not v or vt == KING:
            continue
        row = CAPSCORE[v]
        for a in range(16):
            at = a & 7
            if a and at != KING:
                row[a] = 2000000 + VAL[vt] * 16 - VAL[at]


_build()

_rng = Random(0x5EED1234)
ZP = [[0] * 128 for _ in range(16)]
for _pc in range(1, 15):
    if _pc in (7, 8):
        continue
    _row = ZP[_pc]
    for _sq in range(128):
        if not (_sq & 0x88):
            _row[_sq] = _rng.getrandbits(63)
ZSIDE = _rng.getrandbits(63)
ZCASTLE = [_rng.getrandbits(63) for _ in range(16)]
ZEP = [_rng.getrandbits(63) for _ in range(128)]

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


# --------------------------------------------------------------------------
# position
# --------------------------------------------------------------------------
class Pos:
    __slots__ = ('board', 'pl', 'side', 'castling', 'ep', 'halfmove', 'fullmove',
                 'kingsq', 'score', 'nmat', 'nb', 'hash', 'path', 'ustack')

    def __init__(self):
        self.board = [0] * 128
        self.pl = [[], []]
        self.kingsq = [4, 116]
        self.path = []
        self.ustack = []

    def set_fen(self, fen):
        parts = fen.split()
        if not parts:
            parts = START_FEN.split()
        b = self.board
        for i in range(128):
            b[i] = 0
        pl = self.pl
        pl[0] = []
        pl[1] = []
        ks = self.kingsq
        ks[0] = 4
        ks[1] = 116
        rows = parts[0].split('/')
        for i, row in enumerate(rows):
            r = 7 - i
            f = 0
            for ch in row:
                if ch == '/':
                    continue
                if ch.isdigit():
                    f += int(ch)
                    continue
                pc = CH2PC.get(ch)
                if pc is None:
                    f += 1
                    continue
                sq = r * 16 + f
                b[sq] = pc
                pl[pc >> 3].append(sq)
                if (pc & 7) == KING:
                    ks[pc >> 3] = sq
                f += 1
        self.side = 1 if (len(parts) > 1 and parts[1] == 'b') else 0
        cs = parts[2] if len(parts) > 2 else '-'
        c = 0
        if 'K' in cs:
            c |= 1
        if 'Q' in cs:
            c |= 2
        if 'k' in cs:
            c |= 4
        if 'q' in cs:
            c |= 8
        self.castling = c
        ep = parts[3] if len(parts) > 3 else '-'
        self.ep = -1 if ep == '-' else SQ.get(ep, -1)
        hm = parts[4] if len(parts) > 4 else '0'
        self.halfmove = int(hm) if hm.isdigit() else 0
        fm = parts[5] if len(parts) > 5 else '1'
        self.fullmove = int(fm) if fm.isdigit() else 1
        self.refresh()

    def refresh(self):
        b = self.board
        sc = 0
        nm = [0, 0]
        nb = [0, 0]
        h = 0
        for c in (0, 1):
            for sq in self.pl[c]:
                pc = b[sq]
                sc += SQVAL[pc][sq]
                t = pc & 7
                if t != PAWN and t != KING:
                    nm[c] += VAL[t]
                if t == BISHOP:
                    nb[c] += 1
                h ^= ZP[pc][sq]
        self.score = sc
        self.nmat = nm
        self.nb = nb
        if self.side == BLACK:
            h ^= ZSIDE
        h ^= ZCASTLE[self.castling]
        h ^= ZEP[self.ep + 1]
        self.hash = h

    def fen(self):
        m = {1: 'P', 2: 'N', 3: 'B', 4: 'R', 5: 'Q', 6: 'K',
             9: 'p', 10: 'n', 11: 'b', 12: 'r', 13: 'q', 14: 'k'}
        out = []
        for r in range(7, -1, -1):
            s = ""
            e = 0
            for f in range(8):
                pc = self.board[r * 16 + f]
                if pc:
                    if e:
                        s += str(e)
                        e = 0
                    s += m[pc]
                else:
                    e += 1
            if e:
                s += str(e)
            out.append(s)
        cs = ""
        if self.castling & 1:
            cs += "K"
        if self.castling & 2:
            cs += "Q"
        if self.castling & 4:
            cs += "k"
        if self.castling & 8:
            cs += "q"
        ep = "-" if self.ep < 0 else FILES[self.ep & 15] + str((self.ep >> 4) + 1)
        return "%s %s %s %s %d %d" % ("/".join(out),
                                      "w" if self.side == WHITE else "b",
                                      cs or "-", ep, self.halfmove, self.fullmove)

    # -- attack detection ---------------------------------------------------
    def attacked(self, sq, by):
        b = self.board
        for t in PAWN_ATKBY[by][sq]:
            if b[t] == (PAWN | (by << 3)):
                return True
        kp = KNIGHT | (by << 3)
        for t in KNIGHT_ATK[sq]:
            if b[t] == kp:
                return True
        gp = KING | (by << 3)
        for t in KING_ATK[sq]:
            if b[t] == gp:
                return True
        for ray in DIAG_RAYS[sq]:
            for t in ray:
                pc = b[t]
                if pc:
                    if (pc >> 3) == by and ATKDIAG[pc]:
                        return True
                    break
        for ray in ORTH_RAYS[sq]:
            for t in ray:
                pc = b[t]
                if pc:
                    if (pc >> 3) == by and ATKORTH[pc]:
                        return True
                    break
        return False

    def scan(self):
        """Return (in_check, pins).  `pins` lists squares whose mover must be
        legality tested: the king and absolutely pinned pieces."""
        b = self.board
        us = self.side
        them = us ^ 1
        k = self.kingsq[us]
        for t in PAWN_ATKBY[them][k]:
            if b[t] == (PAWN | (them << 3)):
                return True, ()
        kp = KNIGHT | (them << 3)
        for t in KNIGHT_ATK[k]:
            if b[t] == kp:
                return True, ()
        pins = []
        ap = pins.append
        for ray in DIAG_RAYS[k]:
            s1 = -1
            for t in ray:
                pc = b[t]
                if pc:
                    if s1 < 0:
                        s1 = t
                        if (pc >> 3) == them:
                            if ATKDIAG[pc]:
                                return True, ()
                            break
                    elif (pc >> 3) == them and ATKDIAG[pc]:
                        ap(s1)
                        break
                    else:
                        break
        for ray in ORTH_RAYS[k]:
            s1 = -1
            for t in ray:
                pc = b[t]
                if pc:
                    if s1 < 0:
                        s1 = t
                        if (pc >> 3) == them:
                            if ATKORTH[pc]:
                                return True, ()
                            break
                    elif (pc >> 3) == them and ATKORTH[pc]:
                        ap(s1)
                        break
                    else:
                        break
        return False, tuple(pins)

    # -- move generation ----------------------------------------------------
    def gen_moves(self, caps_only=False):
        b = self.board
        us = self.side
        them = us ^ 1
        pc0 = us << 3
        tp = them << 3
        moves = []
        ap = moves.append
        fwd = 16 if us == WHITE else -16
        prank = 7 if us == WHITE else 0
        srank = 1 if us == WHITE else 6
        promos = PROMOS[us]
        ep = self.ep

        for sq in self.pl[us]:
            pc = b[sq]
            t = pc & 7
            if t == PAWN:
                to = sq + fwd
                if b[to] == 0:
                    if (to >> 4) == prank:
                        for pr in promos:
                            ap((sq, to, pc, 0, pr))
                    else:
                        ap((sq, to, pc, 0, 0))
                        if (sq >> 4) == srank:
                            to2 = to + fwd
                            if b[to2] == 0:
                                ap((sq, to2, pc, 0, 0))
                a = sq + fwd - 1
                if not (a & 0x88):
                    c = b[a]
                    if c and (c >> 3) == them:
                        if (a >> 4) == prank:
                            for pr in promos:
                                ap((sq, a, pc, c, pr))
                        else:
                            ap((sq, a, pc, c, 0))
                    elif ep >= 0 and a == ep:
                        ap((sq, a, pc, PAWN | tp, 0))
                a = sq + fwd + 1
                if not (a & 0x88):
                    c = b[a]
                    if c and (c >> 3) == them:
                        if (a >> 4) == prank:
                            for pr in promos:
                                ap((sq, a, pc, c, pr))
                        else:
                            ap((sq, a, pc, c, 0))
                    elif ep >= 0 and a == ep:
                        ap((sq, a, pc, PAWN | tp, 0))
            elif t == KNIGHT:
                for to in KNIGHT_ATK[sq]:
                    c = b[to]
                    if c:
                        if (c >> 3) == them:
                            ap((sq, to, pc, c, 0))
                    elif not caps_only:
                        ap((sq, to, pc, 0, 0))
            elif t == KING:
                if not caps_only:
                    for to in KING_ATK[sq]:
                        c = b[to]
                        if c:
                            if (c >> 3) == them:
                                ap((sq, to, pc, c, 0))
                        else:
                            ap((sq, to, pc, 0, 0))
            else:
                if t == BISHOP:
                    rsets = (DIAG_RAYS[sq],)
                elif t == ROOK:
                    rsets = (ORTH_RAYS[sq],)
                else:
                    rsets = (DIAG_RAYS[sq], ORTH_RAYS[sq])
                for rays in rsets:
                    for ray in rays:
                        for to in ray:
                            c = b[to]
                            if c:
                                if (c >> 3) == them:
                                    ap((sq, to, pc, c, 0))
                                break
                            elif not caps_only:
                                ap((sq, to, pc, 0, 0))

        if not caps_only:
            cr = self.castling
            for (bit, kf, kt, rf, rt, empt, safe) in CASTLE_INFO[us]:
                if not (cr & bit):
                    continue
                if b[kf] != (KING | pc0):
                    continue
                ok = True
                for s in empt:
                    if b[s]:
                        ok = False
                        break
                if ok:
                    for s in safe:
                        if self.attacked(s, them):
                            ok = False
                            break
                if ok:
                    ap((kf, kt, KING | pc0, 0, 0))
        return moves

    # -- make / unmake ------------------------------------------------------
    def do(self, m):
        f, t, p, cap, pr = m
        b = self.board
        us = p >> 3
        them = us ^ 1
        pl = self.pl
        h = self.hash
        sc = self.score
        oldc = self.castling
        olde = self.ep
        oldh = self.halfmove

        b[f] = 0
        sc -= SQVAL[p][f]
        h ^= ZP[p][f]
        if cap:
            if b[t]:
                b[t] = 0
                pl[them].remove(t)
                sc -= SQVAL[cap][t]
                h ^= ZP[cap][t]
            else:
                csq = t - 16 if us == WHITE else t + 16
                b[csq] = 0
                pl[them].remove(csq)
                sc -= SQVAL[cap][csq]
                h ^= ZP[cap][csq]
        npce = pr if pr else p
        b[t] = npce
        pl[us].remove(f)
        pl[us].append(t)
        sc += SQVAL[npce][t]
        h ^= ZP[npce][t]

        if (p & 7) == KING:
            self.kingsq[us] = t
            d = t - f
            if d == 2 or d == -2:
                if d == 2:
                    rf, rt = f + 3, f + 1
                else:
                    rf, rt = f - 4, f - 1
                rp = ROOK | (us << 3)
                b[rf] = 0
                b[rt] = rp
                pl[us].remove(rf)
                pl[us].append(rt)
                sc += SQVAL[rp][rt] - SQVAL[rp][rf]
                h ^= ZP[rp][rf] ^ ZP[rp][rt]

        nc = oldc & CASTLE_FROM[f]
        if cap:
            nc &= CASTLE_TO[t]
        if nc != oldc:
            h ^= ZCASTLE[oldc] ^ ZCASTLE[nc]
            self.castling = nc

        if (p & 7) == PAWN and (t - f == 32 or t - f == -32):
            ne = (f + t) >> 1
        else:
            ne = -1
        if ne != olde:
            h ^= ZEP[olde + 1] ^ ZEP[ne + 1]
            self.ep = ne

        if cap or (p & 7) == PAWN:
            self.halfmove = 0
        else:
            self.halfmove = oldh + 1

        nm = self.nmat
        if cap:
            ct = cap & 7
            if ct != PAWN and ct != KING:
                nm[them] -= VAL[ct]
            if ct == BISHOP:
                self.nb[them] -= 1
        if pr:
            nm[us] += VAL[pr & 7]
            if (pr & 7) == BISHOP:
                self.nb[us] += 1

        h ^= ZSIDE
        self.side = them
        self.score = sc
        self.hash = h
        self.ustack.append((oldc, olde, oldh))

    def unmake(self, m):
        f, t, p, cap, pr = m
        b = self.board
        us = p >> 3
        them = us ^ 1
        pl = self.pl
        h = self.hash
        sc = self.score
        oldc, olde, oldh = self.ustack.pop()

        if (p & 7) == KING:
            self.kingsq[us] = f
            d = t - f
            if d == 2 or d == -2:
                if d == 2:
                    rf, rt = f + 3, f + 1
                else:
                    rf, rt = f - 4, f - 1
                rp = ROOK | (us << 3)
                b[rf] = rp
                b[rt] = 0
                pl[us].remove(rt)
                pl[us].append(rf)
                sc -= SQVAL[rp][rt] - SQVAL[rp][rf]
                h ^= ZP[rp][rf] ^ ZP[rp][rt]

        b[t] = 0
        b[f] = p
        pl[us].remove(t)
        pl[us].append(f)
        sc += SQVAL[p][f]
        h ^= ZP[p][f]
        npce = pr if pr else p
        sc -= SQVAL[npce][t]
        h ^= ZP[npce][t]
        if cap:
            if (cap & 7) == PAWN and t == olde:
                csq = t - 16 if us == WHITE else t + 16
            else:
                csq = t
            b[csq] = cap
            pl[them].append(csq)
            sc += SQVAL[cap][csq]
            h ^= ZP[cap][csq]

        h ^= ZCASTLE[self.castling] ^ ZCASTLE[oldc]
        self.castling = oldc
        h ^= ZEP[self.ep + 1] ^ ZEP[olde + 1]
        self.ep = olde
        self.halfmove = oldh

        nm = self.nmat
        if cap:
            ct = cap & 7
            if ct != PAWN and ct != KING:
                nm[them] += VAL[ct]
            if ct == BISHOP:
                self.nb[them] += 1
        if pr:
            nm[us] -= VAL[pr & 7]
            if (pr & 7) == BISHOP:
                self.nb[us] -= 1

        h ^= ZSIDE
        self.side = us
        self.score = sc
        self.hash = h

    def do_null(self):
        self.ustack.append((self.castling, self.ep, self.halfmove))
        olde = self.ep
        self.hash ^= ZSIDE
        if olde != -1:
            self.hash ^= ZEP[olde + 1] ^ ZEP[0]
            self.ep = -1
        self.side ^= 1
        self.halfmove += 1

    def unmake_null(self):
        oldc, olde, oldh = self.ustack.pop()
        self.hash ^= ZSIDE
        if olde != -1:
            self.hash ^= ZEP[olde + 1] ^ ZEP[0]
        self.ep = olde
        self.side ^= 1
        self.halfmove = oldh

    # -- helpers ------------------------------------------------------------
    def legal_moves(self):
        chk, pins = self.scan()
        out = []
        b = self.board
        us = self.side
        them = us ^ 1
        ksq = self.kingsq[us]
        for m in self.gen_moves(False):
            f, t, p, cap, pr = m
            need = chk or (f == ksq) or (pins and f in pins) or (cap and b[t] == 0)
            self.do(m)
            bad = need and self.attacked(self.kingsq[us], them)
            self.unmake(m)
            if not bad:
                out.append(m)
        return out


# --------------------------------------------------------------------------
# engine / search
# --------------------------------------------------------------------------
class Engine:
    def __init__(self):
        self.p = Pos()
        self.p.set_fen(START_FEN)
        self.tt = {}
        self.nodes = 0
        self.stop = False
        self.deadline = 0.0
        self.killers = [[None, None] for _ in range(128)]
        self.hist = [[0] * 16384, [0] * 16384]
        self.prev_best = None

    def new_game(self):
        self.tt.clear()
        self.killers = [[None, None] for _ in range(128)]
        self.hist = [[0] * 16384, [0] * 16384]
        self.prev_best = None

    # -- ordering -----------------------------------------------------------
    def order(self, moves, ply, ttmove):
        n = len(moves)
        if n == 0:
            return _EMPTY
        if n == 1:
            return [(0, moves[0])]
        hist = self.hist[self.p.side]
        k = self.killers[ply]
        k1 = k[0]
        k2 = k[1]
        res = []
        ap = res.append
        for m in moves:
            f, t, p, cap, pr = m
            if ttmove is not None and m == ttmove:
                s = 4000000
            elif cap:
                s = CAPSCORE[cap][p]
                if pr:
                    s += 1000000
            elif pr:
                s = 1500000 + VAL[pr & 7]
            elif m == k1:
                s = 1000000
            elif m == k2:
                s = 900000
            else:
                s = hist[(f << 7) + t]
            ap((s, m))
        res.sort(key=itemgetter(0), reverse=True)
        return res

    def order_q(self, moves):
        n = len(moves)
        if n == 0:
            return _EMPTY
        if n == 1:
            return [(0, moves[0])]
        cs = CAPSCORE
        vv = VAL
        res = [((3000000 + vv[m[4] & 7]) if m[4] else
                (cs[m[3]][m[2]] if m[3] else 0), m) for m in moves]
        res.sort(key=itemgetter(0), reverse=True)
        return res

    # -- quiescence ---------------------------------------------------------
    def qsearch(self, alpha, beta, ply):
        self.nodes += 1
        if not (self.nodes & 255) and time.perf_counter() >= self.deadline:
            self.stop = True
            return 0
        p = self.p
        if ply >= 100:
            w = p.score
            return w if p.side == WHITE else -w
        us = p.side
        them = us ^ 1
        b = p.board
        chk, pins = p.scan()
        if chk:
            stand = -INF
            capsonly = False
        else:
            wsc = p.score
            nb = p.nb
            if nb[0] > 1:
                wsc += 32
            if nb[1] > 1:
                wsc -= 32
            nm = p.nmat
            tot = nm[0] + nm[1]
            if tot < 2600:
                ph = 2600 - tot
                if ph > 1300:
                    ph = 1300
                ks = p.kingsq
                wsc += ph * (KDIFF[6][ks[0]] + KDIFF[14][ks[1]]) // 1300
            stand = wsc if us == WHITE else -wsc
            capsonly = True
            if stand >= beta:
                return stand
            if stand > alpha:
                alpha = stand
        moves = p.gen_moves(not capsonly)
        res = self.order_q(moves)
        best = stand
        ksq = p.kingsq[us]
        for s, m in res:
            f, t, pc, cap, pr = m
            if capsonly:
                if not cap:
                    continue
                if not pr and stand + VAL[cap & 7] + 250 < alpha:
                    continue
            need = chk or (f == ksq) or (pins and f in pins) or (cap and b[t] == 0)
            p.do(m)
            if need and p.attacked(p.kingsq[us], them):
                p.unmake(m)
                continue
            sc = -self.qsearch(-beta, -alpha, ply + 1)
            p.unmake(m)
            if self.stop:
                return 0
            if sc > best:
                best = sc
                if sc >= beta:
                    return sc
                if sc > alpha:
                    alpha = sc
        if not capsonly and best == -INF:
            return -(MATE - ply)
        return best

    # -- main search --------------------------------------------------------
    def ab(self, depth, alpha, beta, ply):
        self.nodes += 1
        if not (self.nodes & 255) and time.perf_counter() >= self.deadline:
            self.stop = True
            return 0
        p = self.p
        us = p.side
        them = us ^ 1
        b = p.board
        alpha0 = alpha

        if p.halfmove >= 100:
            return 0

        h = p.hash
        ttmove = None
        e = self.tt.get(h)
        if e is not None:
            d, flag, val, mv = e
            ttmove = mv
            if d >= depth:
                if flag == 0:
                    return val
                if flag == 1:
                    if val >= beta:
                        return val
                elif val <= alpha:
                    return val

        chk, pins = p.scan()
        if chk and ply < 90:
            depth += 1
        if depth <= 0 or ply >= 100:
            return self.qsearch(alpha, beta, ply)

        es = p.score if us == WHITE else -p.score
        if (not chk) and beta < MATE - 1000 and alpha > -MATE + 1000:
            if depth <= 5 and es - 90 * depth >= beta:
                return es - 90 * depth

        if (not chk) and depth >= 3 and p.nmat[us] > 0 and beta < MATE - 1000 \
                and alpha > -MATE + 1000:
            red = 3 if depth >= 6 else 2
            p.do_null()
            v = -self.ab(depth - 1 - red, -beta, -beta + 1, ply + 1)
            p.unmake_null()
            if self.stop:
                return 0
            if v >= beta:
                return v

        moves = p.gen_moves(False)
        res = self.order(moves, ply, ttmove)
        best = -INF
        done = 0
        ksq = p.kingsq[us]
        kl = self.killers[ply]
        k1 = kl[0]
        k2 = kl[1]
        hist = self.hist[us]
        ttm = None
        fut = 130 + 70 * depth if depth <= 4 else 0
        for s, m in res:
            f, t, pc, cap, pr = m
            if fut and not cap and not pr and done and es + fut < alpha:
                continue
            need = chk or (f == ksq) or (pins and f in pins) or (cap and b[t] == 0)
            p.do(m)
            if need and p.attacked(p.kingsq[us], them):
                p.unmake(m)
                continue
            done += 1
            if done == 1:
                sc = -self.ab(depth - 1, -beta, -alpha, ply + 1)
            else:
                red = 0
                if (not chk) and depth >= 3 and done >= 4 and not cap and not pr \
                        and m != k1 and m != k2:
                    red = 1 if depth < 6 else 2
                if red:
                    sc = -self.ab(depth - 1 - red, -alpha - 1, -alpha, ply + 1)
                    if sc > alpha:
                        sc = -self.ab(depth - 1, -alpha - 1, -alpha, ply + 1)
                        if sc > alpha and sc < beta:
                            sc = -self.ab(depth - 1, -beta, -alpha, ply + 1)
                else:
                    sc = -self.ab(depth - 1, -alpha - 1, -alpha, ply + 1)
                    if sc > alpha and sc < beta:
                        sc = -self.ab(depth - 1, -beta, -alpha, ply + 1)
            p.unmake(m)
            if self.stop:
                break
            if sc > best:
                best = sc
                ttm = m
                if sc > alpha:
                    alpha = sc
                    if sc >= beta:
                        if not cap:
                            kk = self.killers[ply]
                            if kk[0] != m:
                                kk[1] = kk[0]
                                kk[0] = m
                            hist[(f << 7) + t] += depth * depth
                        break

        if done == 0:
            return -(MATE - ply) if chk else 0

        if not self.stop:
            if best >= beta:
                flag = 1
            elif best > alpha0:
                flag = 0
            else:
                flag = 2
            if e is None or depth >= e[0]:
                self.tt[h] = (depth, flag, best, ttm)
                if len(self.tt) > 1200000:
                    self.tt.clear()
        return best

    # -- root ---------------------------------------------------------------
    def root(self, depth):
        p = self.p
        moves = p.legal_moves()
        if not moves:
            return None, 0
        ttmove = None
        e = self.tt.get(p.hash)
        if e is not None:
            ttmove = e[3]
        res = self.order(moves, 0, ttmove)
        pb = self.prev_best
        if pb is not None:
            for i, (s, m) in enumerate(res):
                if m == pb:
                    if i:
                        res.insert(0, res.pop(i))
                    break
        alpha = -INF
        beta = INF
        best = None
        bestsc = -INF
        first = True
        for s, m in res:
            f, t, pc, cap, pr = m
            p.do(m)
            if first or alpha < -INF + 1000:
                sc = -self.ab(depth - 1, -beta, -alpha, 1)
                first = False
            else:
                sc = -self.ab(depth - 1, -alpha - 1, -alpha, 1)
                if sc > alpha:
                    sc = -self.ab(depth - 1, -beta, -alpha, 1)
            p.unmake(m)
            if self.stop:
                break
            if sc > bestsc:
                bestsc = sc
                best = m
                if sc > alpha:
                    alpha = sc
        return best, bestsc

    # -- iterative deepening ------------------------------------------------
    def think(self, limit, poll=False, maxdepth=60):
        self.stop = False
        self.deadline = time.perf_counter() + limit
        best = None
        bestsc = 0
        depth = 0
        import select
        while True:
            depth += 1
            if depth > maxdepth:
                break
            mv, sc = self.root(depth)
            if self.stop:
                break
            if mv is None:
                break
            best = mv
            bestsc = sc
            self.prev_best = mv
            if abs(sc) >= MATE - 200:
                break
            if poll:
                r, _, _ = select.select([sys.stdin], [], [], 0)
                if r:
                    return best, bestsc, depth
            if time.perf_counter() >= self.deadline:
                break
        if best is None:
            lm = self.p.legal_moves()
            if lm:
                best = lm[0]
        return best, bestsc, depth

    # -- UCI ----------------------------------------------------------------
    def parse_move(self, s):
        f = SQ.get(s[0:2], -1)
        t = SQ.get(s[2:4], -1)
        pr = 0
        if len(s) > 4:
            c = s[4].upper()
            pr = CH2PC.get(c, 0)
            if pr:
                pr = pr | (self.p.side << 3)
        return f, t, pr

    def apply_uci(self, s):
        f, t, pr = self.parse_move(s)
        if f < 0 or t < 0:
            return False
        p = self.p
        for m in p.legal_moves():
            if m[0] == f and m[1] == t and (m[4] == pr or (pr == 0 and m[4] == 0)):
                p.do(m)
                return True
        return False

    def move_to_uci(self, m):
        f, t, p, cap, pr = m
        s = FILES[f & 15] + str((f >> 4) + 1) + FILES[t & 15] + str((t >> 4) + 1)
        if pr:
            s += "pnbrqk"[(pr & 7) - 1]
        return s


# --------------------------------------------------------------------------
# main loop
# --------------------------------------------------------------------------
def main():
    eng = Engine()
    write = sys.stdout.write

    def send(s):
        write(s)
        write("\n")
        sys.stdout.flush()

    args = sys.argv[1:]
    if args and args[0] == 'bench':
        secs = float(args[1]) if len(args) > 1 else 2.0
        eng = Engine()
        t0 = time.perf_counter()
        best, sc, depth = eng.think(secs)
        dt = time.perf_counter() - t0
        sys.stdout.write("depth %d score %d nodes %d time %.2f nps %d move %s\n"
                         % (depth, sc, eng.nodes, dt, eng.nodes / dt if dt else 0,
                            eng.move_to_uci(best) if best else "none"))
        return
    if args and args[0] == 'verify':
        verify(int(args[1]) if len(args) > 1 else 1,
               int(args[2]) if len(args) > 2 else 30)
        return
    if args and args[0] == 'perft':
        d = int(args[1]) if len(args) > 1 else 5
        fen = args[2] if len(args) > 2 else START_FEN
        eng.p.set_fen(fen)
        t0 = time.perf_counter()
        n = perft(eng.p, d)
        dt = time.perf_counter() - t0
        sys.stdout.write("%d\n(%d nps)\n" % (n, n / dt if dt > 0 else 0))
        return

    while True:
        line = sys.stdin.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        tk = line.split()
        cmd = tk[0]
        try:
            if cmd == 'uci':
                send("id name BaccalaPython")
                send("id author qwen")
                send("uciok")
            elif cmd == 'isready':
                send("readyok")
            elif cmd == 'ucinewgame':
                eng.new_game()
                eng.p.set_fen(START_FEN)
            elif cmd == 'position':
                i = 1
                if i < len(tk) and tk[i] == 'startpos':
                    eng.p.set_fen(START_FEN)
                    i += 1
                elif i < len(tk) and tk[i] == 'fen':
                    fen = ' '.join(tk[i + 1:i + 7])
                    eng.p.set_fen(fen)
                    i += 7
                if i < len(tk) and tk[i] == 'moves':
                    for ms in tk[i + 1:]:
                        if not eng.apply_uci(ms):
                            break
            elif cmd == 'go':
                do_go(eng, tk[1:], send)
            elif cmd == 'setoption':
                pass
            elif cmd == 'ping':
                send("pong")
            elif cmd == 'stop':
                eng.stop = True
            elif cmd == 'quit':
                break
            else:
                pass
        except Exception:
            import traceback
            traceback.print_exc(file=sys.stderr)
            if cmd == 'go':
                try:
                    mv = None
                    lm = eng.p.legal_moves()
                    if lm:
                        mv = eng.move_to_uci(lm[0])
                    send("bestmove " + (mv if mv else "0000"))
                except Exception:
                    send("bestmove 0000")
    return


def perft(p, depth):
    if depth == 0:
        return 1
    nodes = 0
    for m in p.legal_moves():
        p.do(m)
        if depth == 1:
            nodes += 1
        else:
            nodes += perft(p, depth - 1)
        p.unmake(m)
    return nodes


def _full_check(p, tag):
    """verify incremental bookkeeping against a full recomputation"""
    b = p.board
    sc = 0
    nm = [0, 0]
    h = 0
    seen = [set(), set()]
    for c in (0, 1):
        for sq in p.pl[c]:
            if sq & 0x88:
                raise AssertionError("bad square in pl %s" % tag)
            pc = b[sq]
            if pc >> 3 != c:
                raise AssertionError("pl/board mismatch %s" % tag)
            if sq in seen[c]:
                raise AssertionError("dup in pl %s" % tag)
            seen[c].add(sq)
            sc += SQVAL[pc][sq]
            t = pc & 7
            if t != PAWN and t != KING:
                nm[c] += VAL[t]
            h ^= ZP[pc][sq]
    for c in (0, 1):
        for sq in range(128):
            if sq & 0x88:
                continue
            pc = b[sq]
            if pc and (pc >> 3) == c and sq not in seen[c]:
                raise AssertionError("missing piece in pl %s" % tag)
    if p.side == BLACK:
        h ^= ZSIDE
    h ^= ZCASTLE[p.castling]
    h ^= ZEP[p.ep + 1]
    if sc != p.score:
        raise AssertionError("score %d != %d %s" % (p.score, sc, tag))
    if h != p.hash:
        raise AssertionError("hash mismatch %s" % tag)
    if nm != p.nmat:
        raise AssertionError("nmat mismatch %s" % tag)
    # king squares
    for c in (0, 1):
        k = p.kingsq[c]
        if b[k] != (KING | (c << 3)):
            raise AssertionError("kingsq mismatch %s" % tag)
    # scan() vs attacked()
    chk, pins = p.scan()
    if chk != p.attacked(p.kingsq[p.side], p.side ^ 1):
        raise AssertionError("scan/attacked disagree %s" % tag)


def verify(seed=1, games=30, plies=160):
    rnd = Random(seed)
    eng = Engine()
    p = eng.p
    for g in range(games):
        p.set_fen(START_FEN)
        _full_check(p, "start")
        for i in range(plies):
            lm = p.legal_moves()
            if not lm:
                break
            m = lm[rnd.randrange(len(lm))]
            snap = (list(p.board), [sorted(x) for x in p.pl], p.side, p.castling,
                    p.ep, p.halfmove, p.score, p.hash, list(p.nmat),
                    p.kingsq[0], p.kingsq[1])
            p.do(m)
            _full_check(p, "after do g%d m%d" % (g, i))
            p.unmake(m)
            b2, pl2, s2, c2, e2, h2, sc2, hh2, n2, k1, k2 = snap
            if p.board != b2 or [sorted(x) for x in p.pl] != pl2 or p.side != s2 \
                    or p.castling != c2 \
                    or p.ep != e2 or p.halfmove != h2 or p.score != sc2 \
                    or p.hash != hh2 or p.nmat != n2 or p.kingsq[0] != k1 \
                    or p.kingsq[1] != k2:
                raise AssertionError("unmake not symmetric g%d m%d" % (g, i))
            _full_check(p, "after unmake g%d m%d" % (g, i))
            # fen round trip
            f = p.fen()
            p.set_fen(f)
            _full_check(p, "fen roundtrip g%d m%d" % (g, i))
        sys.stderr.write("game %d ok\n" % g)
    sys.stderr.write("VERIFY OK\n")


def do_go(eng, args, send):
    infinite = False
    movetime = None
    depth_lim = None
    wtime = btime = winc = binc = None
    mtg = 0
    i = 0
    while i < len(args):
        a = args[i]
        if a == 'infinite':
            infinite = True
        elif a == 'movetime':
            i += 1
            movetime = int(args[i])
        elif a == 'depth':
            i += 1
            depth_lim = int(args[i])
        elif a == 'wtime':
            i += 1
            wtime = int(args[i])
        elif a == 'btime':
            i += 1
            btime = int(args[i])
        elif a == 'winc':
            i += 1
            winc = int(args[i])
        elif a == 'binc':
            i += 1
            binc = int(args[i])
        elif a == 'movestogo':
            i += 1
            mtg = int(args[i])
        i += 1

    if infinite:
        best, sc, depth = eng.think(3600.0, poll=True)
    elif movetime is not None:
        best, sc, depth = eng.think(max(0.02, movetime / 1000.0))
    elif wtime is not None or btime is not None:
        lim = alloc_time(eng, wtime, btime, winc, binc, mtg)
        best, sc, depth = eng.think(lim)
    else:
        lim = 5.0 if depth_lim is None else 60.0
        best, sc, depth = eng.think(lim, maxdepth=depth_lim if depth_lim else 60)

    if best is None:
        lm = eng.p.legal_moves()
        best = lm[0] if lm else None
    send("bestmove " + (eng.move_to_uci(best) if best else "0000"))


def alloc_time(eng, wtime, btime, winc, binc, mtg):
    us = eng.p.side
    T = wtime if us == WHITE else btime
    inc = winc if us == WHITE else binc
    if T is None:
        T = btime if btime is not None else 60000
    if inc is None:
        inc = binc if binc is not None else 0
    t = T / 1000.0
    ii = inc / 1000.0
    if t <= 0:
        return 0.005
    if mtg and 0 < mtg <= 200:
        alloc = t / mtg * 1.1 + ii * 0.7
    else:
        alloc = t * 0.07 + ii * 0.7
    alloc = min(alloc, t * 0.45)
    alloc = max(alloc, min(0.02, t * 0.3))
    return alloc * 0.93


if __name__ == '__main__':
    main()