#!/usr/bin/env python3
"""Baccala - a chess engine in pure Python (UCI protocol)."""

import sys
import os
import time
import select
import random

# ---------------------------------------------------------------- constants
WHITE, BLACK = 0, 1
PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING = 1, 2, 3, 4, 5, 6
VAL = (0, 100, 320, 330, 500, 900, 0)
PHASE_V = (0, 0, 1, 1, 2, 4, 0)

INF = 1000000
MATE = 30000
MATE_LIMIT = 29000

MVMASK = (1 << 23) - 1

KNIGHT_OFF = (33, 31, -33, -31, 18, 14, -14, -18)
KING_OFF = (1, -1, 16, -16, 17, -17, 15, -15)
ROOK_DIR = (1, -1, 16, -16)
BISHOP_DIR = (17, -15, 15, -17)
ALL_DIR = ROOK_DIR + BISHOP_DIR


def _bit(sq):
    return 1 << ((sq & 7) + 8 * (sq >> 4))


def _build():
    SQBIT = [0] * 128
    for sq in range(128):
        if not (sq & 0x88):
            SQBIT[sq] = _bit(sq)

    KNIGHT_ATT = [0] * 128
    KING_ATT = [0] * 128
    for sq in range(128):
        if sq & 0x88:
            continue
        m = 0
        for d in KNIGHT_OFF:
            t = sq + d
            if not (t & 0x88):
                m |= _bit(t)
        KNIGHT_ATT[sq] = m
        m = 0
        for d in KING_OFF:
            t = sq + d
            if not (t & 0x88):
                m |= _bit(t)
        KING_ATT[sq] = m

    PAWN_ATT = ([0] * 128, [0] * 128)
    for sq in range(128):
        if sq & 0x88:
            continue
        f = sq & 7
        m = 0
        if f and not ((sq - 17) & 0x88):
            m |= _bit(sq - 17)
        if f < 7 and not ((sq - 15) & 0x88):
            m |= _bit(sq - 15)
        PAWN_ATT[0][sq] = m
        m = 0
        if f and not ((sq + 15) & 0x88):
            m |= _bit(sq + 15)
        if f < 7 and not ((sq + 17) & 0x88):
            m |= _bit(sq + 17)
        PAWN_ATT[1][sq] = m

    RAYS8 = [()] * 128
    for sq in range(128):
        if sq & 0x88:
            continue
        rays = []
        for d in ALL_DIR:
            ray = []
            s = sq + d
            while not (s & 0x88):
                ray.append(s)
                s += d
            rays.append(tuple(ray))
        RAYS8[sq] = tuple(rays)

    PASSM_W = [0] * 128
    PASSM_B = [0] * 128
    for sq in range(128):
        if sq & 0x88:
            continue
        f = sq & 7
        r = sq >> 4
        m = 0
        for df in (-1, 0, 1):
            ff = f + df
            if 0 <= ff <= 7:
                for rr in range(r + 1, 8):
                    m |= _bit(ff + 16 * rr)
        PASSM_W[sq] = m
        m = 0
        for df in (-1, 0, 1):
            ff = f + df
            if 0 <= ff <= 7:
                for rr in range(0, r):
                    m |= _bit(ff + 16 * rr)
        PASSM_B[sq] = m

    RATT = [0] * 16
    BATT = [0] * 16
    for c in (0, 1):
        RATT[ROOK | (c << 3)] = c + 1
        RATT[QUEEN | (c << 3)] = c + 1
        BATT[BISHOP | (c << 3)] = c + 1
        BATT[QUEEN | (c << 3)] = c + 1

    return SQBIT, KNIGHT_ATT, KING_ATT, PAWN_ATT, RAYS8, RATT, BATT, PASSM_W, PASSM_B


SQBIT, KNIGHT_ATT, KING_ATT, PAWN_ATT, RAYS8, RATT, BATT, PASSM_W, PASSM_B = _build()
PASSB = (0, 0, 4, 8, 16, 32, 56, 0)

# ---------------------------------------------------------------- piece square tables
_PAWN_PST = [
    [0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0],
    [5, 5, 5, 5, 5, 5, 5, 5],
    [5, 10, 10, 15, 15, 10, 10, 5],
    [0, 15, 20, 25, 25, 20, 15, 0],
    [0, 20, 30, 40, 40, 30, 20, 0],
    [0, 35, 50, 65, 65, 50, 35, 0],
    [0, 0, 0, 0, 0, 0, 0, 0],
]
_KNIGHT_PST = [
    [-50, -40, -30, -30, -30, -30, -40, -50],
    [-40, -20, 0, 0, 0, 0, -20, -40],
    [-30, 0, 10, 15, 15, 10, 0, -30],
    [-30, 0, 15, 20, 20, 15, 0, -30],
    [-30, 0, 15, 20, 20, 15, 0, -30],
    [-30, 0, 10, 15, 15, 10, 0, -30],
    [-40, -20, 0, 0, 0, 0, -20, -40],
    [-50, -40, -30, -30, -30, -30, -40, -50],
]
_BISHOP_PST = [
    [-20, -10, -10, -10, -10, -10, -10, -20],
    [-10, 0, 0, 0, 0, 0, 0, -10],
    [-10, 0, 5, 10, 10, 5, 0, -10],
    [-10, 5, 5, 10, 10, 5, 5, -10],
    [-10, 10, 10, 10, 10, 10, 10, -10],
    [-10, 5, 5, 10, 10, 5, 5, -10],
    [-10, 0, 5, 0, 0, 5, 0, -10],
    [-20, -10, -10, -10, -10, -10, -10, -20],
]
_ROOK_PST = [
    [0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0],
    [5, 10, 10, 10, 10, 10, 10, 5],
    [0, 0, 0, 0, 0, 0, 0, 0],
]
_QUEEN_PST = [
    [-20, -10, -10, -5, -5, -10, -10, -20],
    [-10, 0, 0, 0, 0, 0, 0, -10],
    [-10, 0, 5, 5, 5, 5, 0, -10],
    [-5, 0, 5, 5, 5, 5, 0, -5],
    [0, 0, 5, 5, 5, 5, 0, 0],
    [-10, 5, 5, 5, 5, 5, 5, -10],
    [-10, 0, 5, 0, 0, 0, 0, -10],
    [-20, -10, -10, -5, -5, -10, -10, -20],
]
_KING_MG = [
    [20, 30, 10, 0, 0, 10, 30, 20],
    [25, 35, 15, 5, 5, 15, 35, 25],
    [10, 20, 0, 0, 0, 0, 20, 10],
    [-5, -10, 0, 0, 0, 0, -10, -5],
    [-10, -20, 0, 0, 0, 0, -20, -10],
    [-20, -30, 0, 0, 0, 0, -30, -20],
    [-40, -50, -20, -20, -20, -20, -50, -40],
    [-60, -70, -40, -40, -40, -40, -70, -60],
]
_KING_EG = [
    [-50, -40, -30, -20, -20, -30, -40, -50],
    [-30, -20, -10, 0, 0, -10, -20, -30],
    [-30, -10, 20, 30, 30, 20, -10, -30],
    [-30, -10, 30, 40, 40, 30, -10, -30],
    [-30, -10, 30, 40, 40, 30, -10, -30],
    [-30, -10, 20, 30, 30, 20, -10, -30],
    [-30, -30, 0, 0, 0, 0, -30, -30],
    [-50, -30, -30, -30, -30, -30, -30, -50],
]
_PST = (_PAWN_PST, _KNIGHT_PST, _BISHOP_PST, _ROOK_PST, _QUEEN_PST, _KING_MG, _KING_EG)


def _mk_pst(rows):
    t = [0] * 128
    for r in range(8):
        row = rows[r]
        for f in range(8):
            t[f + 16 * r] = row[f]
    return t


def _build_eval():
    pst_mg = [None] + [_mk_pst(_PST[t - 1]) for t in range(1, 7)]
    pst_kg = _mk_pst(_PST[6])
    EVM = [[0] * 128 for _ in range(16)]
    EVE = [[0] * 128 for _ in range(16)]
    for t in range(1, 7):
        pmg = pst_mg[t]
        pag = pst_kg if t == KING else pmg
        for sq in range(128):
            if sq & 0x88:
                continue
            w = VAL[t] + pmg[sq]
            EVM[t][sq] = w
            EVM[t | 8][sq] = -(VAL[t] + pmg[sq ^ 0x70])
            g = VAL[t] + pag[sq]
            EVE[t][sq] = g
            EVE[t | 8][sq] = -(VAL[t] + pag[sq ^ 0x70])
    return EVM, EVE


EVM, EVE = _build_eval()

# ---------------------------------------------------------------- zobrist
_rng = random.Random(987654321)
ZP = [[0] * 128 for _ in range(16)]
for _p in list(range(1, 7)) + list(range(9, 15)):
    for _sq in range(128):
        if not (_sq & 0x88):
            ZP[_p][_sq] = _rng.getrandbits(63)
ZSIDE = _rng.getrandbits(63)
ZC = [_rng.getrandbits(63) for _ in range(16)]
ZEp = [_rng.getrandbits(63) for _ in range(128)]

FILES = "abcdefgh"
SQNAME = [""] * 128
for _sq in range(128):
    if not (_sq & 0x88):
        SQNAME[_sq] = FILES[_sq & 7] + str((_sq >> 4) + 1)

PROMO_CHAR = {0: "", 2: "n", 3: "b", 4: "r", 5: "q"}
CHAR_PROMO = {"n": KNIGHT, "b": BISHOP, "r": ROOK, "q": QUEEN, "": 0}

CASTLE_MASK = [0] * 128
CASTLE_MASK[0] = 2
CASTLE_MASK[7] = 1
CASTLE_MASK[112] = 8
CASTLE_MASK[119] = 4

# (right, kingfrom, kingto, rookfrom, rookto, mid)
CASTLE_INFO = {
    0: ((1, 4, 6, 7, 5, 5), (2, 4, 2, 0, 3, 3)),
    1: ((4, 116, 118, 119, 117, 117), (8, 116, 114, 112, 115, 115)),
}

CASTLE_EMPTY = {
    0: ((5, 6), (1, 2, 3)),
    1: ((117, 118), (113, 114, 115)),
}

ZERO128 = bytearray(128)
STARTFEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


class Engine:
    __slots__ = (
        "board", "pl", "bb", "occ", "occ_all", "kingsq", "castle", "ep",
        "side", "key", "phase", "pfiles", "hist", "killers", "pins", "tt",
        "nodes", "deadline", "stop", "ply", "ttmove_hint", "rep", "last_depth", "reader",
        "pawnlist", "nb", "age",
    )

    def __init__(self):
        self.board = bytearray(128)
        self.pl = ([], [])
        self.bb = [0] * 16
        self.kingsq = [0, 0]
        self.castle = 0
        self.ep = 0
        self.side = 0
        self.key = 0
        self.phase = 0
        self.pfiles = [[0] * 8, [0] * 8]
        self.hist = [0] * 16384
        self.killers = [[0, 0] for _ in range(128)]
        self.pins = bytearray(128)
        self.tt = {}
        self.nodes = 0
        self.deadline = 0.0
        self.stop = False
        self.ply = 0
        self.ttmove_hint = 0
        self.rep = {}
        self.last_depth = 0
        self.reader = None
        self.pawnlist = ([], [])
        self.nb = [0, 0]
        self.age = 0

    # ------------------------------------------------------------ setup
    def set_fen(self, fen):
        parts = fen.split()
        board = self.board
        for i in range(128):
            board[i] = 0
        self.pl = ([], [])
        self.bb = [0] * 16
        self.kingsq = [0, 0]
        self.pfiles = [[0] * 8, [0] * 8]
        self.pawnlist = ([], [])
        self.nb = [0, 0]
        self.castle = 0
        self.ep = 0
        self.side = 0
        self.phase = 0

        pos = parts[0]
        row = 0
        col = 0
        for ch in pos:
            if ch == "/":
                row += 1
                col = 0
            elif ch.isdigit():
                col += int(ch)
            else:
                sq = col + 16 * (7 - row)
                col += 1
                if sq & 0x88 or row > 7:
                    continue
                lc = ch.lower()
                if lc == "p":
                    t = PAWN
                elif lc == "n":
                    t = KNIGHT
                elif lc == "b":
                    t = BISHOP
                elif lc == "r":
                    t = ROOK
                elif lc == "q":
                    t = QUEEN
                else:
                    t = KING
                c = 0 if ch.isupper() else 1
                self._add(sq, t, c)

        self.side = 1 if len(parts) > 1 and parts[1] == "b" else 0
        if len(parts) > 2 and parts[2] != "-":
            cs = parts[2]
            if "K" in cs:
                self.castle |= 1
            if "Q" in cs:
                self.castle |= 2
            if "k" in cs:
                self.castle |= 4
            if "q" in cs:
                self.castle |= 8
        if len(parts) > 3 and parts[3] != "-":
            s = parts[3]
            self.ep = (ord(s[0]) - 97) + 16 * (int(s[1]) - 1)
        self._recompute_key()
        self._recompute_phase()
        self.rep.clear()
        self.rep[self.key] = 1

    def _add(self, sq, t, c):
        p = t | (c << 3)
        self.board[sq] = p
        self.pl[c].append(sq)
        bit = SQBIT[sq]
        self.bb[p] |= bit
        if t == KING:
            self.kingsq[c] = sq
        elif t == PAWN:
            self.pfiles[c][sq & 7] += 1
            self.pawnlist[c].append(sq)
        elif t == BISHOP:
            self.nb[c] += 1
        self.phase += PHASE_V[t]

    def _recompute_key(self):
        k = 0
        board = self.board
        for sq in range(128):
            if sq & 0x88:
                continue
            p = board[sq]
            if p:
                k ^= ZP[p][sq]
        if self.side:
            k ^= ZSIDE
        k ^= ZC[self.castle]
        k ^= ZEp[self.ep]
        self.key = k

    def _recompute_phase(self):
        ph = 0
        board = self.board
        for sq in range(128):
            if sq & 0x88:
                continue
            p = board[sq]
            if p:
                ph += PHASE_V[p & 7]
        self.phase = ph

    # ------------------------------------------------------------ helpers
    def attacked(self, sq, by):
        bb = self.bb
        ob = by << 3
        if PAWN_ATT[by][sq] & bb[PAWN | ob]:
            return True
        if KNIGHT_ATT[sq] & bb[KNIGHT | ob]:
            return True
        if KING_ATT[sq] & bb[KING | ob]:
            return True
        b = self.board
        byc = by + 1
        rays = RAYS8[sq]
        for k in range(4):
            for s in rays[k]:
                p = b[s]
                if p:
                    if RATT[p] == byc:
                        return True
                    break
        for k in range(4, 8):
            for s in rays[k]:
                p = b[s]
                if p:
                    if BATT[p] == byc:
                        return True
                    break
        return False

    def king_scan(self):
        """Fill self.pins; return True if side to move is in check."""
        pins = self.pins
        pins[:] = ZERO128
        b = self.board
        side = self.side
        opp = side ^ 1
        ks = self.kingsq[side]
        ob = opp << 3
        in_check = False
        if PAWN_ATT[opp][ks] & self.bb[PAWN | ob]:
            in_check = True
        if KNIGHT_ATT[ks] & self.bb[KNIGHT | ob]:
            in_check = True
        if KING_ATT[ks] & self.bb[KING | ob]:
            in_check = True
        rays = RAYS8[ks]
        for k in range(8):
            ray = rays[k]
            first = 0
            diag = k >= 4
            for s in ray:
                p = b[s]
                if p:
                    if (p >> 3) == side:
                        if first:
                            break
                        first = s
                    else:
                        t = p & 7
                        if t == QUEEN or (t == BISHOP and diag) or (t == ROOK and not diag):
                            if first:
                                pins[first] = 1
                            else:
                                in_check = True
                        break
        return in_check

    # ------------------------------------------------------------ make / unmake
    def make(self, mv):
        b = self.board
        frm = mv & 127
        to = (mv >> 7) & 127
        pt = (mv >> 14) & 7
        ct = (mv >> 17) & 7
        pr = mv >> 20
        side = self.side
        opp = side ^ 1
        piece = pt | (side << 3)

        cap = 0
        cap_sq = 0
        castling = False
        if ct:
            cap = ct | (opp << 3)
            if pt == PAWN and self.ep and to == self.ep:
                cap_sq = to - 16 if side == 0 else to + 16
            else:
                cap_sq = to

        newpiece = (pr | (side << 3)) if pr else piece
        old_key = self.key
        key = old_key ^ ZSIDE ^ ZP[piece][frm] ^ ZP[newpiece][to]
        if pt == KING and (to - frm == 2 or frm - to == 2):
            if to == frm + 2:
                rf, rt = (7, 5) if side == 0 else (119, 117)
            else:
                rf, rt = (0, 3) if side == 0 else (112, 115)
            rp = ROOK | (side << 3)
            key ^= ZP[rp][rf] ^ ZP[rp][rt]
        if ct:
            key ^= ZP[cap][cap_sq]
        castle = self.castle
        ncastle = castle & ~(CASTLE_MASK[frm] | CASTLE_MASK[to])
        if pt == KING:
            ncastle &= 0xC if side == 0 else 0x3
        if ncastle != castle:
            key ^= ZC[castle] ^ ZC[ncastle]
        old_ep = self.ep
        nep = 0
        if pt == PAWN:
            d = to - frm
            if d == 32:
                nep = frm + 16
            elif d == -32:
                nep = frm - 16
        if nep != old_ep:
            key ^= ZEp[old_ep] ^ ZEp[nep]

        b[frm] = 0
        b[to] = newpiece
        if ct and cap_sq != to:
            b[cap_sq] = 0
        bitf = SQBIT[frm]
        bitt = SQBIT[to]
        self.bb[piece] ^= bitf
        self.bb[newpiece] ^= bitt
        if ct:
            bitc = SQBIT[cap_sq]
            self.bb[cap] ^= bitc
        if pt == KING:
            self.kingsq[side] = to
            if to - frm == 2 or frm - to == 2:
                if to == frm + 2:
                    rf, rt = (7, 5) if side == 0 else (119, 117)
                else:
                    rf, rt = (0, 3) if side == 0 else (112, 115)
                rp = ROOK | (side << 3)
                b[rf] = 0
                b[rt] = rp
                self.bb[rp] ^= SQBIT[rf] ^ SQBIT[rt]
                castling = True

        if pt == PAWN:
            pf = self.pfiles
            pf[side][frm & 7] -= 1
            plw = self.pawnlist[side]
            plw.remove(frm)
            if not pr:
                pf[side][to & 7] += 1
                plw.append(to)
        if pr:
            self.phase += PHASE_V[pr]
            if pr == BISHOP:
                self.nb[side] += 1
        if ct:
            if ct == PAWN:
                self.pfiles[opp][cap_sq & 7] -= 1
                self.pawnlist[opp].remove(cap_sq)
            elif ct == BISHOP:
                self.nb[opp] -= 1
            self.phase -= PHASE_V[ct]

        l = self.pl[side]
        l[l.index(frm)] = to
        if castling:
            l[l.index(rf)] = rt
        if ct:
            opl = self.pl[opp]
            del opl[opl.index(cap_sq)]

        self.side = opp
        self.key = key
        self.ep = nep
        self.castle = ncastle
        rep = self.rep
        rep[key] = rep.get(key, 0) + 1
        return (cap, cap_sq, castle, old_ep, old_key)

    def unmake(self, mv, undo):
        frm = mv & 127
        to = (mv >> 7) & 127
        pt = (mv >> 14) & 7
        ct = (mv >> 17) & 7
        pr = mv >> 20
        cap = undo[0]
        cap_sq = undo[1]
        opp = self.side
        side = opp ^ 1
        piece = pt | (side << 3)

        l = self.pl[side]
        l[l.index(to)] = frm
        if pt == KING:
            self.kingsq[side] = frm
            if to - frm == 2 or frm - to == 2:
                if to == frm + 2:
                    rf, rt = (7, 5) if side == 0 else (119, 117)
                else:
                    rf, rt = (0, 3) if side == 0 else (112, 115)
                rp = ROOK | (side << 3)
                self.board[rt] = 0
                self.board[rf] = rp
                self.bb[rp] ^= SQBIT[rf] ^ SQBIT[rt]
                l[l.index(rt)] = rf

        if cap:
            self.pl[opp].append(cap_sq)
            bitc = SQBIT[cap_sq]
            self.bb[cap] ^= bitc

        newpiece = (pr | (side << 3)) if pr else piece
        self.board[to] = 0
        self.board[frm] = piece
        if cap:
            self.board[cap_sq] = cap
        bitf = SQBIT[frm]
        bitt = SQBIT[to]
        self.bb[newpiece] ^= bitt
        self.bb[piece] ^= bitf

        if pt == PAWN:
            pf = self.pfiles
            pf[side][frm & 7] += 1
            plw = self.pawnlist[side]
            plw.append(frm)
            if not pr:
                pf[side][to & 7] -= 1
                plw.remove(to)
        if pr:
            self.phase -= PHASE_V[pr]
            if pr == BISHOP:
                self.nb[side] -= 1
        if ct:
            if ct == PAWN:
                self.pfiles[opp][cap_sq & 7] += 1
                self.pawnlist[opp].append(cap_sq)
            elif ct == BISHOP:
                self.nb[opp] += 1
            self.phase += PHASE_V[ct]

        self.side = side
        ck = self.key
        self.key = undo[4]
        self.ep = undo[3]
        self.castle = undo[2]
        rep = self.rep
        c = rep.get(ck, 0) - 1
        if c > 0:
            rep[ck] = c
        else:
            rep.pop(ck, None)

    # ------------------------------------------------------------ move generation
    def generate(self, mode, in_check):
        """mode 0 = all, 1 = captures/promos only, 2 = evasions.
        Returns list of (prio << 24) | mv (pseudo-legal)."""
        b = self.board
        side = self.side
        opp = side ^ 1
        ob = opp << 3
        moves = []
        ap = moves.append
        pl = self.pl[side]
        ep = self.ep
        hist = self.hist
        kl = self.killers[self.ply]
        kl1 = kl[0]
        kl2 = kl[1]
        hint = self.ttmove_hint
        caps_only = (mode == 1)
        promo_rank = 7 if side == 0 else 0
        up = 16 if side == 0 else -16
        dstart = 1 if side == 0 else 6

        # ---- pawns ----
        for sq in pl:
            p = b[sq]
            if (p & 7) != PAWN:
                continue
            if not caps_only:
                one = sq + up
                if not (one & 0x88) and not b[one]:
                    to = one
                    if (to >> 4) == promo_rank:
                        base = sq | (to << 7) | (PAWN << 14)
                        for prt in (QUEEN, ROOK, BISHOP, KNIGHT):
                            ap(((1148576 + VAL[prt]) << 24) | (base | (prt << 20)))
                    else:
                        mv = sq | (to << 7) | (PAWN << 14)
                        h = hist[sq | (to << 7)]
                        if mv == hint:
                            pr_ = 8000000
                        elif mv == kl1:
                            pr_ = 500000
                        elif mv == kl2:
                            pr_ = 499000
                        elif h < 499000:
                            pr_ = h
                        else:
                            pr_ = 499000
                        ap((pr_ << 24) | mv)
                        if (sq >> 4) == dstart:
                            two = one + up
                            if not b[two]:
                                mv = sq | (two << 7) | (PAWN << 14)
                                h = hist[sq | (two << 7)]
                                if mv == hint:
                                    pr_ = 8000000
                                elif mv == kl1:
                                    pr_ = 500000
                                elif mv == kl2:
                                    pr_ = 499000
                                elif h < 499000:
                                    pr_ = h
                                else:
                                    pr_ = 499000
                                ap((pr_ << 24) | mv)
            for d in (up - 1, up + 1):
                to = sq + d
                if to & 0x88:
                    continue
                q = b[to]
                if q and (q & 8) == ob:
                    ct = q & 7
                    if (to >> 4) == promo_rank:
                        base = sq | (to << 7) | (PAWN << 14) | (ct << 17)
                        for prt in (QUEEN, ROOK, BISHOP, KNIGHT):
                            ap(((1148576 + VAL[prt]) << 24) | (base | (prt << 20)))
                    else:
                        ap(((1048576 + VAL[ct] * 8 - VAL[PAWN]) << 24) |
                           (sq | (to << 7) | (PAWN << 14) | (ct << 17)))
                elif ep and to == ep:
                    ap(((1048576 + VAL[PAWN] * 8 - VAL[PAWN]) << 24) |
                       (sq | (to << 7) | (PAWN << 14) | (PAWN << 17)))

        # ---- pieces ----
        for sq in pl:
            p = b[sq]
            t = p & 7
            if t == PAWN:
                continue
            if t == KNIGHT or t == KING:
                offs = KNIGHT_OFF if t == KNIGHT else KING_OFF
                for d in offs:
                    to = sq + d
                    if to & 0x88:
                        continue
                    q = b[to]
                    if q:
                        if (q & 8) == ob:
                            ct = q & 7
                            ap(((1048576 + VAL[ct] * 8 - VAL[t]) << 24) |
                               (sq | (to << 7) | (t << 14) | (ct << 17)))
                    elif not caps_only:
                        mv = sq | (to << 7) | (t << 14)
                        h = hist[sq | (to << 7)]
                        if mv == hint:
                            pr_ = 8000000
                        elif mv == kl1:
                            pr_ = 500000
                        elif mv == kl2:
                            pr_ = 499000
                        elif h < 499000:
                            pr_ = h
                        else:
                            pr_ = 499000
                        ap((pr_ << 24) | mv)
            else:
                if t == BISHOP:
                    dirs = BISHOP_DIR
                elif t == ROOK:
                    dirs = ROOK_DIR
                else:
                    dirs = ALL_DIR
                for d in dirs:
                    to = sq + d
                    while not (to & 0x88):
                        q = b[to]
                        if q:
                            if (q & 8) == ob:
                                ct = q & 7
                                ap(((1048576 + VAL[ct] * 8 - VAL[t]) << 24) |
                                   (sq | (to << 7) | (t << 14) | (ct << 17)))
                            break
                        if not caps_only:
                            mv = sq | (to << 7) | (t << 14)
                            h = hist[sq | (to << 7)]
                            if mv == hint:
                                pr_ = 8000000
                            elif mv == kl1:
                                pr_ = 500000
                            elif mv == kl2:
                                pr_ = 499000
                            elif h < 499000:
                                pr_ = h
                            else:
                                pr_ = 499000
                            ap((pr_ << 24) | mv)
                        to += d

        # ---- castling ----
        if not in_check and mode == 0:
            ci = CASTLE_INFO[side]
            empt = CASTLE_EMPTY[side]
            for idx in (0, 1):
                right, kf, kt, rf, rt, mid = ci[idx]
                if self.castle & right and b[kf] == (KING | (side << 3)) and b[rf] == (ROOK | (side << 3)):
                    ok = True
                    for s in empt[idx]:
                        if b[s]:
                            ok = False
                            break
                    if ok:
                        if self.attacked(mid, opp) or self.attacked(kt, opp):
                            ok = False
                    if ok:
                        ap((500000 << 24) | (kf | (kt << 7) | (KING << 14)))
        return moves

    def filter_legal(self, moves, in_check):
        """Remove illegal moves in place; returns new length."""
        if not in_check:
            pins = self.pins
            side = self.side
            opp = side ^ 1
            ep = self.ep
            w = 0
            for i in range(len(moves)):
                e = moves[i]
                mv = e & MVMASK
                pt = (mv >> 14) & 7
                if pins[mv & 127] or pt == KING or (pt == PAWN and ((mv >> 7) & 127) == ep):
                    undo = self.make(mv)
                    bad = self.attacked(self.kingsq[side], opp)
                    self.unmake(mv, undo)
                    if bad:
                        continue
                moves[w] = e
                w += 1
            del moves[w:]
            return w
        side = self.side
        opp = side ^ 1
        w = 0
        for i in range(len(moves)):
            e = moves[i]
            mv = e & MVMASK
            undo = self.make(mv)
            bad = self.attacked(self.kingsq[side], opp)
            self.unmake(mv, undo)
            if bad:
                continue
            moves[w] = e
            w += 1
        del moves[w:]
        return w

    def legal_moves(self):
        in_check = self.king_scan()
        scored = self.generate(0, in_check)
        self.filter_legal(scored, in_check)
        scored.sort(reverse=True)
        return [e & MVMASK for e in scored]

    # ------------------------------------------------------------ eval
    def evaluate(self):
        b = self.board
        tab = EVE if self.phase <= 8 else EVM
        s = 0
        for sq in self.pl[0]:
            s += tab[b[sq]][sq]
        for sq in self.pl[1]:
            s += tab[b[sq]][sq]
        pf0 = self.pfiles[0]
        pf1 = self.pfiles[1]
        bp = self.bb[PAWN | 8]
        wp = self.bb[PAWN]
        for sq in self.pawnlist[0]:
            if not (PASSM_W[sq] & bp):
                s += PASSB[sq >> 4]
        for sq in self.pawnlist[1]:
            if not (PASSM_B[sq] & wp):
                s -= PASSB[7 - (sq >> 4)]
        nb = self.nb
        if nb[0] >= 2:
            s += 32
        elif nb[1] >= 2:
            s -= 32
        for f in range(8):
            n = pf0[f]
            if n:
                if n > 1:
                    s -= 14 * (n - 1)
                else:
                    if not (pf0[f - 1] if f else 0) and not (pf0[f + 1] if f < 7 else 0):
                        s -= 16
            n = pf1[f]
            if n:
                if n > 1:
                    s += 14 * (n - 1)
                else:
                    if not (pf1[f - 1] if f else 0) and not (pf1[f + 1] if f < 7 else 0):
                        s += 16
        return s if self.side == 0 else -s

    # ------------------------------------------------------------ search
    def quiesce(self, alpha, beta, qd=0):
        self.nodes += 1
        if not (self.nodes & 1023):
            if time.perf_counter() >= self.deadline:
                self.stop = True
            rd = self.reader
            if rd is not None:
                rd.poll()
                if rd.stop_cmd:
                    self.stop = True
        if self.stop:
            return alpha
        in_check = self.king_scan()
        if not in_check:
            stand = self.evaluate()
            if stand >= beta:
                return beta
            if stand > alpha:
                alpha = stand
            if qd > 40:
                return alpha
            moves = self.generate(1, False)
            self.filter_legal(moves, False)
            if not moves:
                return alpha
        else:
            if qd > 40:
                return self.evaluate()
            moves = self.generate(2, True)
            self.filter_legal(moves, True)
            if not moves:
                return -MATE
        moves.sort(reverse=True)
        best = -INF
        for e in moves:
            mv = e & MVMASK
            if not in_check:
                ct = (mv >> 17) & 7
                if ct and not (mv >> 20) and stand + VAL[ct] + 128 < alpha:
                    continue
            undo = self.make(mv)
            score = -self.quiesce(-beta, -alpha, qd + 1)
            self.unmake(mv, undo)
            if self.stop:
                return alpha
            if score > best:
                best = score
            if score >= beta:
                return beta
            if score > alpha:
                alpha = score
        return best if best > -INF else alpha

    def search(self, depth, alpha, beta):
        self.nodes += 1
        if not (self.nodes & 1023):
            if time.perf_counter() >= self.deadline:
                self.stop = True
            rd = self.reader
            if rd is not None:
                rd.poll()
                if rd.stop_cmd:
                    self.stop = True
        if self.stop:
            return alpha
        if depth <= 0:
            return self.quiesce(alpha, beta)
        in_check = self.king_scan()
        if in_check:
            depth += 1
        key = self.key
        if self.rep.get(key, 0) > 1:
            return 0
        e = self.tt.get(key)
        ttmove = 0
        if e is not None:
            ttmove = e >> 24
            d = e & 31
            fl = (e >> 5) & 3
            val = ((e >> 7) & 131071) - 65536
            if d >= depth and val < MATE_LIMIT and val > -MATE_LIMIT:
                if fl == 1 or (fl == 2 and val >= beta) or (fl == 3 and val <= alpha):
                    return val
        self.ttmove_hint = ttmove
        self.ply += 1
        ply = self.ply
        if not in_check and depth >= 3 and self.phase > 0 and beta < MATE_LIMIT:
            old_ep = self.ep
            self.side ^= 1
            self.ep = 0
            self.key ^= ZSIDE ^ ZEp[old_ep] ^ ZEp[0]
            R = 3 + (depth >> 2)
            score = -self.search(depth - 1 - R, -beta, -beta + 1)
            self.key ^= ZSIDE ^ ZEp[old_ep] ^ ZEp[0]
            self.side ^= 1
            self.ep = old_ep
            if self.stop:
                self.ply -= 1
                return alpha
            if score >= beta:
                self.ply -= 1
                return beta
        moves = self.generate(0, in_check)
        self.filter_legal(moves, in_check)
        n = len(moves)
        if n == 0:
            self.ply -= 1
            return -MATE + ply if in_check else 0
        if n > 1:
            moves.sort(reverse=True)
        alpha0 = alpha
        best_score = -INF
        best_move = 0
        first = True
        hist = self.hist
        killers = self.killers[ply]
        k1 = killers[0]
        for e in moves:
            mv = e & MVMASK
            quiet = not (((mv >> 17) & 7) or (mv >> 20))
            undo = self.make(mv)
            if first:
                score = -self.search(depth - 1, -beta, -alpha)
                first = False
            elif quiet and depth >= 3 and not in_check and n > 3:
                red = 2 if (n > 6 and depth >= 4) else 1
                score = -self.search(depth - 1 - red, -alpha - 1, -alpha)
                if alpha < score < beta:
                    score = -self.search(depth - 1, -beta, -alpha)
            else:
                score = -self.search(depth - 1, -alpha - 1, -alpha)
                if alpha < score < beta:
                    score = -self.search(depth - 1, -beta, -alpha)
            self.unmake(mv, undo)
            if self.stop:
                self.ply -= 1
                return alpha
            if score > best_score:
                best_score = score
            if score >= beta:
                if quiet:
                    hist[mv & 16383] += depth * depth
                    if mv != k1:
                        killers[0] = mv
                        killers[1] = k1
                self.store(key, depth, 2, score, mv)
                self.ply -= 1
                return score
            if score > alpha:
                alpha = score
                best_move = mv
        self.store(key, depth, 1 if best_score > alpha0 else 3, best_score, best_move)
        self.ply -= 1
        return best_score

    def store(self, key, depth, flag, val, mv):
        tt = self.tt
        v = val
        if v > 65000:
            v = 65000
        elif v < -65000:
            v = -65000
        tt[key] = depth | (flag << 5) | ((v + 65536) << 7) | (mv << 24)

    # ------------------------------------------------------------ root
    def think(self, max_depth):
        self.nodes = 0
        self.stop = False
        self.ply = 0
        self.age += 1
        if not (self.age & 7):
            self.hist = [x >> 1 for x in self.hist]
        in_check = self.king_scan()
        tte = self.tt.get(self.key)
        self.ttmove_hint = (tte >> 24) if tte is not None else 0
        root = self.generate(0, in_check)
        self.filter_legal(root, in_check)
        root.sort(reverse=True)
        if not root:
            return None
        best = root[0] & MVMASK
        best_score = -INF
        depth = 0
        while depth < max_depth:
            depth += 1
            if len(self.tt) > 1000000:
                self.tt.clear()
            cur_best = 0
            cur_score = -INF
            new_root = []
            first = True
            for e in root:
                mv = e & MVMASK
                undo = self.make(mv)
                if first:
                    score = -self.search(depth - 1, -INF, INF)
                    first = False
                else:
                    score = -self.search(depth - 1, -INF, -cur_score)
                    if score > cur_score:
                        score = -self.search(depth - 1, -INF, INF)
                self.unmake(mv, undo)
                if self.stop:
                    break
                new_root.append((score, e))
                if score > cur_score:
                    cur_score = score
                    cur_best = mv
            if self.stop:
                break
            self.last_depth = depth
            best = cur_best
            best_score = cur_score
            new_root.sort(reverse=True)
            root = [e for _s, e in new_root]
            if best_score >= MATE_LIMIT or best_score <= -MATE_LIMIT:
                break
        return best


# ---------------------------------------------------------------- UCI
class Reader:
    def __init__(self):
        self.buf = b""
        self.scanpos = 0
        self.eof = False
        self.stop_cmd = False
        self.quit_cmd = False
        self.watch_quit = False

    def readline(self):
        while True:
            i = self.buf.find(b"\n")
            if i >= 0:
                line = self.buf[:i]
                self.buf = self.buf[i + 1:]
                self.scanpos = 0
                return line.decode("ascii", "ignore").strip()
            chunk = os.read(0, 65536)
            if not chunk:
                self.eof = True
                if self.buf:
                    line = self.buf
                    self.buf = b""
                    return line.decode("ascii", "ignore").strip()
                return None
            self.buf += chunk

    def scan(self):
        """Look for stop/quit lines already buffered, without consuming them."""
        if self.stop_cmd:
            return
        buf = self.buf
        n = len(buf)
        pos = self.scanpos
        wq = self.watch_quit
        while pos < n:
            i = buf.find(b"\n", pos)
            if i < 0:
                break
            line = buf[pos:i]
            if line.startswith(b"stop"):
                self.stop_cmd = True
                return
            if wq and line.startswith(b"quit"):
                self.stop_cmd = True
                self.quit_cmd = True
                return
            pos = i + 1
        self.scanpos = pos

    def poll(self):
        try:
            r, _, _ = select.select([0], [], [], 0)
        except OSError:
            return
        if r:
            chunk = os.read(0, 65536)
            if not chunk:
                self.eof = True
            else:
                self.buf += chunk
        self.scan()


def snapshot(eng):
    return (bytes(eng.board), [list(eng.pl[0]), list(eng.pl[1])], eng.key, eng.side,
            eng.castle, eng.ep, eng.phase, eng.kingsq[0], eng.kingsq[1],
            [list(eng.pfiles[0]), list(eng.pfiles[1])],
            [list(eng.pawnlist[0]), list(eng.pawnlist[1])],
            eng.nb[0], eng.nb[1], dict(eng.rep), eng.ply)


def restore(eng, snap):
    (board, pl, key, side, castle, ep, phase, k0, k1, pf, pw, n0, n1, rep, ply) = snap
    eng.board[:] = board
    eng.pl[0][:] = pl[0]
    eng.pl[1][:] = pl[1]
    eng.key = key
    eng.side = side
    eng.castle = castle
    eng.ep = ep
    eng.phase = phase
    eng.kingsq[0] = k0
    eng.kingsq[1] = k1
    eng.pfiles[0][:] = pf[0]
    eng.pfiles[1][:] = pf[1]
    eng.pawnlist[0][:] = pw[0]
    eng.pawnlist[1][:] = pw[1]
    eng.nb[0] = n0
    eng.nb[1] = n1
    eng.rep.clear()
    eng.rep.update(rep)
    eng.ply = ply
    bb = [0] * 16
    for sq in range(128):
        if not (sq & 0x88) and board[sq]:
            bb[board[sq]] |= SQBIT[sq]
    eng.bb = bb


def out(s):
    sys.stdout.write(s + "\n")
    sys.stdout.flush()


def apply_uci_move(eng, m):
    if len(m) < 4:
        return False
    frm = (ord(m[0]) - 97) + 16 * (int(m[1]) - 1)
    to = (ord(m[2]) - 97) + 16 * (int(m[3]) - 1)
    pr = CHAR_PROMO.get(m[4] if len(m) > 4 else "", 0)
    for lm in eng.legal_moves():
        if (lm & 127) == frm and ((lm >> 7) & 127) == to and ((lm >> 20) == pr or pr == 0):
            eng.make(lm)
            return True
    return False


def main():
    sys.setrecursionlimit(30000)
    eng = Engine()
    rd = Reader()
    eng.reader = rd
    eng.set_fen(STARTFEN)
    while True:
        line = rd.readline()
        if line is None:
            break
        if not line:
            continue
        toks = line.split()
        cmd = toks[0]
        if cmd == "uci":
            out("id name Baccala")
            out("id author qwen")
            out("uciok")
        elif cmd == "isready":
            out("readyok")
        elif cmd == "ucinewgame":
            eng.tt.clear()
            eng.hist = [0] * 16384
            eng.killers = [[0, 0] for _ in range(128)]
            eng.rep.clear()
        elif cmd == "position":
            i = 1
            moves = []
            if i < len(toks) and toks[i] == "startpos":
                i += 1
                eng.set_fen(STARTFEN)
            elif i < len(toks) and toks[i] == "fen":
                i += 1
                fp = []
                while i < len(toks) and toks[i] != "moves":
                    fp.append(toks[i])
                    i += 1
                eng.set_fen(" ".join(fp))
            elif i < len(toks) and "/" in toks[i]:
                fp = []
                while i < len(toks) and toks[i] != "moves":
                    fp.append(toks[i])
                    i += 1
                eng.set_fen(" ".join(fp))
            if i < len(toks) and toks[i] == "moves":
                i += 1
                moves = toks[i:]
            for m in moves:
                if not apply_uci_move(eng, m):
                    sys.stderr.write("bad move: %s\n" % m)
        elif cmd == "go":
            wtime = btime = winc = binc = movestogo = movetime = depth = None
            infinite = False
            i = 1
            while i < len(toks):
                a = toks[i]
                if a == "wtime" and i + 1 < len(toks):
                    wtime = int(toks[i + 1]); i += 2
                elif a == "btime" and i +1 < len(toks):
                    btime = int(toks[i + 1]); i += 2
                elif a == "winc" and i + 1 < len(toks):
                    winc = int(toks[i + 1]); i += 2
                elif a == "binc" and i + 1 < len(toks):
                    binc = int(toks[i + 1]); i += 2
                elif a == "movestogo" and i + 1 < len(toks):
                    movestogo = int(toks[i + 1]); i += 2
                elif a == "movetime" and i + 1 < len(toks):
                    movetime = int(toks[i + 1]); i += 2
                elif a == "depth" and i + 1 < len(toks):
                    depth = int(toks[i + 1]); i += 2
                elif a == "infinite":
                    infinite = True; i += 1
                else:
                    i += 1
            now = time.perf_counter()
            max_depth = 60
            if movetime is not None:
                budget = movetime / 1000.0 * 0.96
            elif infinite:
                budget = 3600.0
            elif wtime is not None or btime is not None:
                if eng.side == 0:
                    t = (wtime if wtime is not None else 0) / 1000.0
                    inc = (winc if winc is not None else 0) / 1000.0
                else:
                    t = (btime if btime is not None else 0) / 1000.0
                    inc = (binc if binc is not None else 0) / 1000.0
                if t <= 0:
                    budget = 0.05
                else:
                    if movestogo and 0 < movestogo <= 500:
                        share = t / movestogo
                        factor = 1.15
                    else:
                        share = t / 20.0
                        factor = 1.3
                    budget = share * factor
                    cap = t * 0.30
                    if budget > cap:
                        budget = cap
                    keep = inc * 3.0 + 0.25
                    lim = t - keep
                    if lim < t * 0.5:
                        lim = t * 0.5
                    if budget > lim:
                        budget = lim
                    if budget > t * 0.9:
                        budget = t * 0.9
                    if budget < 0.002:
                        budget = min(0.002, t * 0.9)
            elif depth is not None:
                budget = 900.0
            else:
                budget = 2.0
            if depth is not None and depth < max_depth:
                max_depth = depth
            rd.watch_quit = infinite
            rd.scan()
            if rd.stop_cmd and not infinite:
                budget = min(budget, 0.05)
            eng.deadline = now + budget
            eng.stop = False
            mv = None
            snap = snapshot(eng)
            try:
                mv = eng.think(max_depth)
            except Exception:
                import traceback
                traceback.print_exc(file=sys.stderr)
                restore(eng, snap)
                try:
                    lm = eng.legal_moves()
                    mv = lm[0] if lm else None
                except Exception:
                    mv = None
            if mv is None:
                out("bestmove (none)")
            else:
                s = SQNAME[mv & 127] + SQNAME[(mv >> 7) & 127]
                pr = mv >> 20
                if pr:
                    s += PROMO_CHAR[pr]
                out("bestmove " + s)
            if rd.quit_cmd:
                return 0
            rd.stop_cmd = False
        elif cmd == "stop":
            eng.stop = True
        elif cmd == "quit":
            break
    return 0


if __name__ == "__main__":
    sys.exit(main())