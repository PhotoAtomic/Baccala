#!/usr/bin/env python3
"""A pure-Python UCI chess engine (standard library only)."""
import sys, time, queue, threading

sys.setrecursionlimit(20000)

MASK64 = (1 << 64) - 1
INF = 10 ** 9
MATE = 10 ** 7
MATE_THRESH = MATE - 1000
VAL = [100, 320, 330, 500, 900, 0]
PROMO_CHAR = [None, 'n', 'b', 'r', 'q']
PASSED_BONUS = [0, 5, 10, 20, 35, 60, 100, 0]
CASTLE_NONE = -1

# ---------------------------------------------------------------------------
# Zobrist keys
# ---------------------------------------------------------------------------
def _splitmix64(x):
    x = (x + 0x9E3779B97F4A7C15) & MASK64
    z = x
    z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
    z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
    return x, (z ^ (z >> 31)) & MASK64

_zstate = 0x243F6A8885A308D3
ZC = [[0] * 64 for _ in range(12)]
for _ci in range(12):
    for _sq in range(64):
        _zstate, ZC[_ci][_sq] = _splitmix64(_zstate)
_zstate, Z_SIDE = _splitmix64(_zstate)
zCastle = [0] * 16
for _i in range(16):
    _zstate, zCastle[_i] = _splitmix64(_zstate)
zEp = [0] * 8
for _i in range(8):
    _zstate, zEp[_i] = _splitmix64(_zstate)
_zstate, zEpNone = _splitmix64(_zstate)

# ---------------------------------------------------------------------------
# Attack tables
# ---------------------------------------------------------------------------
KNIGHT_ATT = [0] * 64
KING_ATT = [0] * 64
for _sq in range(64):
    _r, _f = divmod(_sq, 8)
    _b = 0
    for _dr, _df in ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)):
        _rr, _ff = _r + _dr, _f + _df
        if 0 <= _rr < 8 and 0 <= _ff < 8:
            _b |= 1 << (_rr * 8 + _ff)
    KNIGHT_ATT[_sq] = _b
    _b = 0
    for _dr in (-1, 0, 1):
        for _df in (-1, 0, 1):
            if _dr or _df:
                _rr, _ff = _r + _dr, _f + _df
                if 0 <= _rr < 8 and 0 <= _ff < 8:
                    _b |= 1 << (_rr * 8 + _ff)
    KING_ATT[_sq] = _b

PAWN_ATT_W = [0] * 64
PAWN_ATT_B = [0] * 64
for _sq in range(64):
    _r, _f = divmod(_sq, 8)
    for _df in (-1, 1):
        _ff = _f + _df
        if 0 <= _ff < 8:
            if _r + 1 < 8:
                PAWN_ATT_W[_sq] |= 1 << ((_r + 1) * 8 + _ff)
            if _r - 1 >= 0:
                PAWN_ATT_B[_sq] |= 1 << ((_r - 1) * 8 + _ff)

RAY_DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1), (-1, -1), (-1, 1), (1, -1), (1, 1))
RAY = [[0] * 8 for _ in range(64)]
ASC = [False] * 8
for _sq in range(64):
    _r, _f = divmod(_sq, 8)
    for _d, (_dr, _dc) in enumerate(RAY_DIRS):
        _bb = 0
        _rr, _ff = _r + _dr, _f + _dc
        while 0 <= _rr < 8 and 0 <= _ff < 8:
            _bb |= 1 << (_rr * 8 + _ff)
            _rr += _dr
            _ff += _dc
        RAY[_sq][_d] = _bb
        ASC[_d] = (_dr * 8 + _dc) > 0
BISHOP_DIRS = (4, 5, 6, 7)
ROOK_DIRS = (0, 1, 2, 3)
FILE_MASKS = [((1 << 8) - 1) << f for f in range(8)]


def lsb(bb):
    return (bb & -bb).bit_length() - 1


def mirror(sq):
    return sq ^ 56


def slide_attacks(sq, occ, dirs):
    att = 0
    for d in dirs:
        ray = RAY[sq][d]
        bl = ray & occ
        if bl:
            if ASC[d]:
                b = (bl & -bl).bit_length() - 1
                att |= ray & ((1 << (b + 1)) - 1)
            else:
                b = bl.bit_length() - 1
                att |= ray & ~((1 << b) - 1)
        else:
            att |= ray
    return att


# ---------------------------------------------------------------------------
# Piece-square tables (index 0 = a1, 63 = h8)
# ---------------------------------------------------------------------------
PAWN_MG = [
    0, 0, 0, 0, 0, 0, 0, 0,
    5, 10, 10, -20, -20, 10, 10, 5,
    5, -5, -10, 0, 0, -10, -5, 5,
    0, 0, 0, 20, 20, 0, 0, 0,
    5, 5, 10, 25, 25, 10, 5, 5,
    10, 10, 20, 30, 30, 20, 10, 10,
    50, 50, 50, 50, 50, 50, 50, 50,
    0, 0, 0, 0, 0, 0, 0, 0,
]
KNIGHT_MG = [
    -50, -40, -30, -30, -30, -30, -40, -50,
    -40, -20, 0, 5, 5, 0, -20, -40,
    -30, 5, 10, 15, 15, 10, 5, -30,
    -30, 0, 15, 20, 20, 15, 0, -30,
    -30, 5, 15, 20, 20, 15, 5, -30,
    -30, 0, 10, 15, 15, 10, 0, -30,
    -40, -20, 0, 0, 0, 0, -20, -40,
    -50, -40, -30, -30, -30, -30, -40, -50,
]
BISHOP_MG = [
    -20, -10, -10, -10, -10, -10, -10, -20,
    -10, 5, 0, 0, 0, 0, 5, -10,
    -10, 10, 10, 10, 10, 10, 10, -10,
    -10, 0, 10, 10, 10, 10, 0, -10,
    -10, 5, 5, 10, 10, 5, 5, -10,
    -10, 0, 5, 10, 10, 5, 0, -10,
    -10, 0, 0, 0, 0, 0, 0, -10,
    -20, -10, -10, -10, -10, -10, -10, -20,
]
ROOK_MG = [
    0, 0, 0, 5, 5, 0, 0, 0,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    5, 10, 10, 10, 10, 10, 10, 5,
    0, 0, 0, 0, 0, 0, 0, 0,
]
QUEEN_MG = [
    -20, -10, -10, -5, -5, -10, -10, -20,
    -10, 0, 5, 0, 0, 0, 0, -10,
    -10, 5, 5, 5, 5, 5, 0, -10,
    0, 0, 5, 5, 5, 5, 0, -5,
    -5, 0, 5, 5, 5, 5, 0, -5,
    -10, 0, 5, 5, 5, 5, 0, -10,
    -10, 0, 0, 0, 0, 0, 0, -10,
    -20, -10, -10, -5, -5, -10, -10, -20,
]
KING_MG = [
    20, 30, 10, 0, 0, 10, 30, 20,
    20, 20, 0, 0, 0, 0, 20, 20,
    -10, -20, -20, -20, -20, -20, -20, -10,
    -20, -30, -30, -40, -40, -30, -30, -20,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
]
KING_EG = [
    -50, -30, -30, -30, -30, -30, -30, -50,
    -30, -30, 0, 0, 0, 0, -30, -30,
    -30, -10, 20, 30, 30, 20, -10, -30,
    -30, -10, 30, 40, 40, 30, -10, -30,
    -30, -10, 30, 40, 40, 30, -10, -30,
    -30, -10, 20, 30, 30, 20, -10, -30,
    -30, -20, -10, 0, 0, -10, -20, -30,
    -50, -40, -30, -20, -20, -30, -40, -50,
]
TABLE_MG = [None, KNIGHT_MG, BISHOP_MG, ROOK_MG, QUEEN_MG]


# ---------------------------------------------------------------------------
# Position
# ---------------------------------------------------------------------------
class Position:
    __slots__ = ('bb', 'side', 'castle', 'ep', 'halfmove', 'fullmove',
                 'hash', 'occ', 'game_hist', 'game_counts')

    def __init__(self):
        self.reset_start()

    def reset_start(self):
        self.bb = [0] * 12
        for f in range(8):
            self.bb[0] |= 1 << (8 + f)
            self.bb[6] |= 1 << (48 + f)
        back = [3, 1, 2, 4, 5, 2, 1, 3]
        for f, pt in enumerate(back):
            self.bb[pt] |= 1 << f
            self.bb[6 + pt] |= 1 << (56 + f)
        self.side = 0
        self.castle = 15
        self.ep = -1
        self.halfmove = 0
        self.fullmove = 1
        self.hash = self.compute_hash()
        self.occ = 0
        for b in self.bb:
            self.occ |= b
        self.game_hist = [self.hash]
        self.game_counts = {self.hash: 1}

    def compute_hash(self):
        h = 0
        for c in (0, 1):
            base = c * 6
            for pt in range(6):
                bb = self.bb[base + pt]
                z = ZC[base + pt]
                while bb:
                    sq = lsb(bb)
                    h ^= z[sq]
                    bb &= bb - 1
        if self.side:
            h ^= Z_SIDE
        h ^= zCastle[self.castle]
        if self.ep != -1:
            h ^= zEp[self.ep & 7]
        return h

    def set_fen(self, fen):
        self.bb = [0] * 12
        parts = fen.strip().split()
        side = 0 if len(parts) < 2 or parts[1] == 'w' else 1
        castle = 0
        if len(parts) > 2:
            for ch in parts[2]:
                if ch == 'K': castle |= 1
                elif ch == 'Q': castle |= 2
                elif ch == 'k': castle |= 4
                elif ch == 'q': castle |= 8
        ep = -1
        if len(parts) > 3 and parts[3] != '-':
            ep = (int(parts[3][1]) - 1) * 8 + (ord(parts[3][0]) - ord('a'))
        halfmove = int(parts[4]) if len(parts) > 4 else 0
        fullmove = int(parts[5]) if len(parts) > 5 else 1
        rank = 7
        file = 0
        for ch in parts[0]:
            if ch == '/':
                rank -= 1
                file = 0
            elif ch.isdigit():
                file += int(ch)
            else:
                pt = {'p': 0, 'n': 1, 'b': 2, 'r': 3, 'q': 4, 'k': 5}[ch.lower()]
                color = 0 if ch.isupper() else 1
                self.bb[color * 6 + pt] |= 1 << (rank * 8 + file)
                file += 1
        self.side = side
        self.castle = castle
        self.ep = ep
        self.halfmove = halfmove
        self.fullmove = fullmove
        self.hash = self.compute_hash()
        self.occ = 0
        for b in self.bb:
            self.occ |= b
        self.game_hist = [self.hash]
        self.game_counts = {self.hash: 1}

    def attacked(self, sq, by):
        BB = self.bb
        if by == 0:
            if PAWN_ATT_B[sq] & BB[0]:
                return True
            rq = BB[3] | BB[4]
            bq = BB[2] | BB[4]
        else:
            if PAWN_ATT_W[sq] & BB[6]:
                return True
            rq = BB[9] | BB[10]
            bq = BB[8] | BB[10]
        if KNIGHT_ATT[sq] & BB[by * 6 + 1]:
            return True
        if KING_ATT[sq] & BB[by * 6 + 5]:
            return True
        occ = self.occ
        for d in BISHOP_DIRS:
            ray = RAY[sq][d]
            bl = ray & occ
            if bl:
                if ASC[d]:
                    b = (bl & -bl).bit_length() - 1
                else:
                    b = bl.bit_length() - 1
                if bq & (1 << b):
                    return True
        for d in ROOK_DIRS:
            ray = RAY[sq][d]
            bl = ray & occ
            if bl:
                if ASC[d]:
                    b = (bl & -bl).bit_length() - 1
                else:
                    b = bl.bit_length() - 1
                if rq & (1 << b):
                    return True
        return False

    def gen_pseudo_moves(self):
        moves = []
        us = self.side
        them = 1 - us
        occ = self.occ
        own = 0
        base = us * 6
        for t in range(6):
            own |= self.bb[base + t]
        enemy = 0
        bbase = them * 6
        for t in range(6):
            enemy |= self.bb[bbase + t]
        pawns = self.bb[base]
        if us == 0:
            p = pawns
            while p:
                sq = lsb(p)
                p &= p - 1
                r = sq >> 3
                one = sq + 8
                if not (occ & (1 << one)):
                    if r == 6:
                        for pr in (4, 3, 2, 1):
                            moves.append(sq | (one << 6) | (pr << 12))
                    else:
                        moves.append(sq | (one << 6))
                        if r == 1 and not (occ & (1 << (one + 8))):
                            moves.append(sq | ((one + 8) << 6))
                att = PAWN_ATT_W[sq] & enemy
                while att:
                    to = lsb(att)
                    att &= att - 1
                    if (to >> 3) == 7:
                        for pr in (4, 3, 2, 1):
                            moves.append(sq | (to << 6) | (pr << 12))
                    else:
                        moves.append(sq | (to << 6))
                if self.ep != -1 and ((PAWN_ATT_W[sq] >> self.ep) & 1):
                    moves.append(sq | (self.ep << 6))
        else:
            p = pawns
            while p:
                sq = lsb(p)
                p &= p - 1
                r = sq >> 3
                one = sq - 8
                if not (occ & (1 << one)):
                    if r == 1:
                        for pr in (4, 3, 2, 1):
                            moves.append(sq | (one << 6) | (pr << 12))
                    else:
                        moves.append(sq | (one << 6))
                        if r == 6 and not (occ & (1 << (one - 8))):
                            moves.append(sq | ((one - 8) << 6))
                att = PAWN_ATT_B[sq] & enemy
                while att:
                    to = lsb(att)
                    att &= att - 1
                    if (to >> 3) == 0:
                        for pr in (4, 3, 2, 1):
                            moves.append(sq | (to << 6) | (pr << 12))
                    else:
                        moves.append(sq | (to << 6))
                if self.ep != -1 and ((PAWN_ATT_B[sq] >> self.ep) & 1):
                    moves.append(sq | (self.ep << 6))
        b = self.bb[base + 1]
        while b:
            sq = lsb(b)
            b &= b - 1
            att = KNIGHT_ATT[sq] & ~own
            while att:
                to = lsb(att)
                att &= att - 1
                moves.append(sq | (to << 6))
        for pt, dirs in ((2, BISHOP_DIRS), (3, ROOK_DIRS), (4, (0, 1, 2, 3, 4, 5, 6, 7))):
            b = self.bb[base + pt]
            while b:
                sq = lsb(b)
                b &= b - 1
                att = slide_attacks(sq, occ, dirs) & ~own
                while att:
                    to = lsb(att)
                    att &= att - 1
                    moves.append(sq | (to << 6))
        b = self.bb[base + 5]
        while b:
            sq = lsb(b)
            b &= b - 1
            att = KING_ATT[sq] & ~own
            while att:
                to = lsb(att)
                att &= att - 1
                moves.append(sq | (to << 6))
            if us == 0:
                if self.castle & 1 and not (occ & ((1 << 5) | (1 << 6))) and (self.bb[3] & (1 << 7)):
                    if not self.attacked(4, 1) and not self.attacked(5, 1):
                        moves.append(4 | (6 << 6))
                if self.castle & 2 and not (occ & ((1 << 1) | (1 << 2) | (1 << 3))) and (self.bb[3] & 1):
                    if not self.attacked(4, 1) and not self.attacked(3, 1):
                        moves.append(4 | (2 << 6))
            else:
                if self.castle & 4 and not (occ & ((1 << 61) | (1 << 62))) and (self.bb[9] & (1 << 63)):
                    if not self.attacked(60, 0) and not self.attacked(61, 0):
                        moves.append(60 | (62 << 6))
                if self.castle & 8 and not (occ & ((1 << 57) | (1 << 58) | (1 << 59))) and (self.bb[9] & (1 << 56)):
                    if not self.attacked(60, 0) and not self.attacked(59, 0):
                        moves.append(60 | (58 << 6))
        return moves

    def legal_moves(self):
        us = self.side
        out = []
        for m in self.gen_pseudo_moves():
            undo = self.make(m)
            ksq = lsb(self.bb[us * 6 + 5])
            if not self.attacked(ksq, 1 - us):
                out.append(m)
            self.unmake(undo)
        return out

    def make(self, m):
        us = self.side
        them = 1 - us
        base = us * 6
        from_ = m & 63
        to = (m >> 6) & 63
        promo = (m >> 12) & 7
        bb = self.bb
        pt = 0
        for t in range(6):
            if (bb[base + t] >> from_) & 1:
                pt = t
                break
        old_b = self.bb[:]
        old_side = self.side
        old_castle = self.castle
        old_ep = self.ep
        old_hm = self.halfmove
        old_fm = self.fullmove
        old_hash = self.hash
        old_occ = self.occ
        # capture detection before mutating
        is_ep = (pt == 0 and self.ep == to and ((from_ & 7) != (to & 7)))
        cap_sq = -1
        captured = -1
        if is_ep:
            cap_sq = to - 8 if us == 0 else to + 8
            captured = 0
        else:
            et = them * 6
            if ((bb[et] >> to) & 1 or (bb[et + 1] >> to) & 1 or (bb[et + 2] >> to) & 1 or
                    (bb[et + 3] >> to) & 1 or (bb[et + 4] >> to) & 1 or (bb[et + 5] >> to) & 1):
                for t in range(6):
                    if (bb[et + t] >> to) & 1:
                        captured = t
                        break
                cap_sq = to
        h = old_hash
        bb[base + pt] ^= 1 << from_
        h ^= ZC[base + pt][from_]
        if is_ep:
            bb[base] |= 1 << to
            bb[them * 6] ^= 1 << cap_sq
            h ^= ZC[base][to]
            h ^= ZC[them * 6][cap_sq]
        else:
            if promo:
                bb[base + promo] |= 1 << to
                h ^= ZC[base + promo][to]
            else:
                bb[base + pt] |= 1 << to
                h ^= ZC[base + pt][to]
            if captured >= 0:
                bb[them * 6 + captured] ^= 1 << to
                h ^= ZC[them * 6 + captured][to]
        castle_move = (pt == 5 and abs(to - from_) == 2)
        if castle_move:
            if us == 0:
                rf, rt = (7, 5) if to == 6 else (0, 3)
            else:
                rf, rt = (63, 61) if to == 62 else (56, 59)
            bb[base + 3] ^= (1 << rf) | (1 << rt)
            h ^= ZC[base + 3][rf] ^ ZC[base + 3][rt]
        new_castle = old_castle
        if pt == 5:
            new_castle &= ~(3 if us == 0 else 12)
        corner = {7: 1, 0: 2, 63: 4, 56: 8}
        if from_ in corner:
            new_castle &= ~corner[from_]
        if to in corner:
            new_castle &= ~corner[to]
        if pt == 0 and abs(to - from_) == 16:
            new_ep = (from_ + to) // 2
        else:
            new_ep = -1
        new_hm = 0 if (pt == 0 or is_ep or captured >= 0) else old_hm + 1
        new_fm = old_fm + (1 if us == 1 else 0)
        if new_castle != old_castle:
            h ^= zCastle[old_castle] ^ zCastle[new_castle]
        if new_ep != old_ep:
            if old_ep != -1:
                h ^= zEp[old_ep & 7]
            if new_ep != -1:
                h ^= zEp[new_ep & 7]
        h ^= Z_SIDE
        if castle_move:
            self.occ = (old_occ & ~(1 << from_) & ~(1 << rf)) | (1 << to) | (1 << rt)
        elif is_ep:
            self.occ = (old_occ & ~(1 << from_) & ~(1 << cap_sq)) | (1 << to)
        else:
            self.occ = (old_occ & ~(1 << from_)) | (1 << to)
        cnt = self.game_counts.get(h, 0)
        self.game_counts[h] = cnt + 1
        self.game_hist.append(h)
        self.bb = bb
        self.side = them
        self.castle = new_castle
        self.ep = new_ep
        self.halfmove = new_hm
        self.fullmove = new_fm
        self.hash = h
        return (old_b, old_side, old_castle, old_ep, old_hm, old_fm, old_hash, old_occ)

    def unmake(self, undo):
        old_b, old_side, old_castle, old_ep, old_hm, old_fm, old_hash, old_occ = undo
        h_child = self.game_hist.pop()
        c = self.game_counts[h_child]
        if c <= 1:
            del self.game_counts[h_child]
        else:
            self.game_counts[h_child] = c - 1
        self.bb[:] = old_b
        self.side = old_side
        self.castle = old_castle
        self.ep = old_ep
        self.halfmove = old_hm
        self.fullmove = old_fm
        self.hash = old_hash
        self.occ = old_occ

    def apply_uci(self, tok):
        sq = lambda s: (int(s[1]) - 1) * 8 + (ord(s[0]) - ord('a'))
        promo = 0
        if len(tok) > 4:
            promo = {'n': 1, 'b': 2, 'r': 3, 'q': 4}[tok[4].lower()]
        m = sq(tok[0] + tok[1]) | (sq(tok[2] + tok[3]) << 6) | (promo << 12)
        self.make(m)

    def move_to_uci(self, m):
        from_ = m & 63
        to = (m >> 6) & 63
        promo = (m >> 12) & 7
        s = chr(ord('a') + (from_ & 7)) + str(from_ // 8 + 1)
        s += chr(ord('a') + (to & 7)) + str(to // 8 + 1)
        if promo:
            s += PROMO_CHAR[promo]
        return s


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------
def evaluate(pos):
    BB = pos.bb
    score = 0
    for c in (0, 1):
        base = c * 6
        sign = 1 if c == 0 else -1
        for pt in (1, 2, 3, 4):
            bb = BB[base + pt]
            if not bb:
                continue
            score += sign * VAL[pt] * bb.bit_count()
            table = TABLE_MG[pt]
            while bb:
                sq = lsb(bb)
                bb &= bb - 1
                score += sign * table[sq]
        if BB[base + 2].bit_count() >= 2:
            score += 35 * sign
    for c in (0, 1):
        base = c * 6
        pawns = BB[base]
        if not pawns:
            continue
        score += (100 if c == 0 else -100) * pawns.bit_count()
        table = PAWN_MG
        while pawns:
            sq = lsb(pawns)
            pawns &= pawns - 1
            v = table[sq] if c == 0 else table[sq ^ 56]
            score += v if c == 0 else -v
    nonpawn = 0
    for c in (0, 1):
        for pt in (1, 2, 3, 4):
            nonpawn += BB[c * 6 + pt].bit_count() * VAL[pt]
    use_eg = nonpawn <= 2600
    table_k = KING_EG if use_eg else KING_MG
    for c in (0, 1):
        base = c * 6
        bb = BB[base + 5]
        while bb:
            sq = lsb(bb)
            bb &= bb - 1
            v = table_k[sq] if c == 0 else table_k[sq ^ 56]
            score += v if c == 0 else -v
    for c in (0, 1):
        base = c * 6
        pawns = BB[base]
        if not pawns:
            continue
        enemy_pawns = BB[(1 - c) * 6]
        file_own = [0] * 8
        p = pawns
        while p:
            sq = lsb(p)
            p &= p - 1
            file_own[sq & 7] += 1
        for f in range(8):
            n = file_own[f]
            if n > 1:
                score += (n - 1) * 12 if c == 1 else -(n - 1) * 12
            if n:
                adj = 0
                if f > 0:
                    adj += file_own[f - 1]
                if f < 7:
                    adj += file_own[f + 1]
                if adj == 0:
                    score += -15 * n if c == 0 else 15 * n
        enemy_by_file = [0] * 8
        q = enemy_pawns
        while q:
            s = lsb(q)
            q &= q - 1
            enemy_by_file[s & 7] |= 1 << (s >> 3)
        p = pawns
        while p:
            s = lsb(p)
            p &= p - 1
            f = s & 7
            r = s >> 3
            passed = True
            for nf in (f - 1, f, f + 1):
                if 0 <= nf < 8:
                    if c == 0:
                        if enemy_by_file[nf] >> (r + 1):
                            passed = False
                            break
                    else:
                        if enemy_by_file[nf] & ((1 << r) - 1):
                            passed = False
                            break
            if passed:
                score += PASSED_BONUS[r] if c == 0 else -PASSED_BONUS[7 - r]
        b = BB[base + 3]
        while b:
            sq = lsb(b)
            b &= b - 1
            f = sq & 7
            if (pawns & FILE_MASKS[f]) == 0:
                if (enemy_pawns & FILE_MASKS[f]) == 0:
                    score += 20 if c == 0 else -20
                else:
                    score += 10 if c == 0 else -10
    score += 10 if pos.side == 0 else -10
    return score if pos.side == 0 else -score


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------
class TimeUp(Exception):
    pass


class Searcher:
    def __init__(self, pos, stop_event, quit_event=None):
        self.pos = pos
        self.stop_event = stop_event
        self.quit_event = quit_event or threading.Event()
        self.tt = {}
        self.killers = [[0, 0] for _ in range(256)]
        self.history = [[0] * 64 for _ in range(64)]
        self.nodes = 0
        self.deadline = float('inf')

    def check_time(self):
        if self.stop_event.is_set() or self.quit_event.is_set():
            raise TimeUp
        if time.monotonic() >= self.deadline:
            raise TimeUp

    def do_null(self):
        pos = self.pos
        undo = (pos.hash, pos.side, pos.ep, pos.halfmove)
        h = pos.hash
        if pos.ep != -1:
            h ^= zEp[pos.ep & 7]
        h ^= zEpNone
        h ^= Z_SIDE
        pos.hash = h
        pos.side ^= 1
        pos.ep = -1
        pos.halfmove = 0
        return undo

    def undo_null(self, undo):
        self.pos.hash, self.pos.side, self.pos.ep, self.pos.halfmove = undo

    def order_moves(self, moves, tt_move, ply):
        pos = self.pos
        us = pos.side
        base = us * 6
        killers = self.killers[ply]
        k0 = killers[0]
        k1 = killers[1]
        hist = self.history
        bb = pos.bb
        et = (1 - us) * 6
        scored = []
        for m in moves:
            if m == tt_move:
                s = 1 << 30
            else:
                to = (m >> 6) & 63
                promo = (m >> 12) & 7
                if promo:
                    s = (1 << 29) + promo * 100000
                elif (pos.occ & (1 << to)):
                    victim = 0
                    for t in range(6):
                        if (bb[et + t] >> to) & 1:
                            victim = t
                            break
                    attacker = 0
                    from_ = m & 63
                    for t in range(6):
                        if (bb[base + t] >> from_) & 1:
                            attacker = t
                            break
                    s = (1 << 24) + VAL[victim] * 16 - VAL[attacker]
                elif to == k0:
                    s = (1 << 23)
                elif to == k1:
                    s = (1 << 23) - 1
                else:
                    s = hist[(m & 63)][to]
            scored.append(s)
        order = sorted(range(len(moves)), key=lambda i: -scored[i])
        return [moves[i] for i in order]

    def negamax(self, depth, alpha, beta, ply):
        self.nodes += 1
        if not (self.nodes & 1023):
            self.check_time()
        pos = self.pos
        key = pos.hash
        entry = self.tt.get(key)
        tt_move = 0
        if entry is not None:
            ed, es, ef, em = entry
            tt_move = em
            if ed >= depth:
                if es >= MATE_THRESH:
                    s = es - ply
                elif es <= -MATE_THRESH:
                    s = es + ply
                else:
                    s = es
                if ef == 0:
                    return s
                if ef == 1 and s >= beta:
                    return s
                if ef == 2 and s <= alpha:
                    return s
        in_check = pos.attacked(lsb(pos.bb[pos.side * 6 + 5]), 1 - pos.side)
        if pos.halfmove >= 100:
            return 0
        if pos.game_counts.get(pos.hash, 0) >= 3:
            return 0
        if in_check and depth >= 1 and ply < 40:
            depth += 1
        if depth <= 0:
            return self.quiesce(alpha, beta, ply)
        if (not in_check and depth >= 3 and beta - alpha >= 200 and
                (pos.bb[pos.side * 6 + 1] | pos.bb[pos.side * 6 + 2] |
                 pos.bb[pos.side * 6 + 3] | pos.bb[pos.side * 6 + 4])):
            undo = self.do_null()
            score = -self.negamax(depth - 3, -beta, -beta + 1, ply + 1)
            self.undo_null(undo)
            if score >= beta:
                return beta
        moves = pos.gen_pseudo_moves()
        moves = self.order_moves(moves, tt_move, ply)
        best = -INF
        best_move = 0
        orig_alpha = alpha
        mover = pos.side
        for m in moves:
            undo = pos.make(m)
            ksq = lsb(pos.bb[mover * 6 + 5])
            if pos.attacked(ksq, 1 - mover):
                pos.unmake(undo)
                continue
            score = -self.negamax(depth - 1, -beta, -alpha, ply + 1)
            pos.unmake(undo)
            if score > best:
                best = score
                best_move = m
            if score > alpha:
                alpha = score
            if alpha >= beta:
                from_ = m & 63
                to = (m >> 6) & 63
                promo = (m >> 12) & 7
                if promo == 0:
                    if m == self.killers[ply][0] or m == self.killers[ply][1]:
                        old0 = self.killers[ply][0]
                        self.killers[ply][0] = m
                        self.killers[ply][1] = old0
                    else:
                        self.history[from_][to] += depth * depth
                        if self.history[from_][to] > 100000000:
                            self.history[from_][to] = 100000000
                break
        if best == -INF:
            return -MATE + ply if in_check else 0
        score = best
        if score >= MATE_THRESH:
            score += ply
        elif score <= -MATE_THRESH:
            score -= ply
        flag = 0
        if best <= orig_alpha:
            flag = 2
        elif best >= beta:
            flag = 1
        self.tt[key] = (depth, score, flag, best_move)
        return best

    def quiesce(self, alpha, beta, ply):
        self.nodes += 1
        if not (self.nodes & 1023):
            self.check_time()
        pos = self.pos
        in_check = pos.attacked(lsb(pos.bb[pos.side * 6 + 5]), 1 - pos.side)
        if not in_check:
            stand = evaluate(pos)
            if stand >= beta:
                return stand
            if stand > alpha:
                alpha = stand
            moves = []
            for m in pos.gen_pseudo_moves():
                to = (m >> 6) & 63
                promo = (m >> 12) & 7
                if promo or (pos.occ & (1 << to)):
                    moves.append(m)
            moves = self.order_moves(moves, 0, ply)
            if not moves:
                return alpha
            best = -INF
            a = alpha
            for m in moves:
                to = (m >> 6) & 63
                promo = (m >> 12) & 7
                victim = 0
                if (pos.occ & (1 << to)):
                    et = (1 - pos.side) * 6
                    for t in range(6):
                        if (pos.bb[et + t] >> to) & 1:
                            victim = t
                            break
                if not promo and stand + VAL[victim] + 200 < alpha:
                    continue
                undo = pos.make(m)
                ksq = lsb(pos.bb[(1 - pos.side) * 6 + 5])
                if pos.attacked(ksq, pos.side):
                    pos.unmake(undo)
                    continue
                score = -self.quiesce(-beta, -a, ply + 1)
                pos.unmake(undo)
                if score > best:
                    best = score
                if score > a:
                    a = score
                if a >= beta:
                    break
            return best if best != -INF else alpha
        else:
            moves = pos.gen_pseudo_moves()
            moves = self.order_moves(moves, 0, ply)
            best = -INF
            a = alpha
            found = False
            for m in moves:
                undo = pos.make(m)
                ksq = lsb(pos.bb[(1 - pos.side) * 6 + 5])
                if pos.attacked(ksq, pos.side):
                    pos.unmake(undo)
                    continue
                found = True
                score = -self.quiesce(-beta, -a, ply + 1)
                pos.unmake(undo)
                if score > best:
                    best = score
                if score > a:
                    a = score
                if a >= beta:
                    break
            if not found:
                return -MATE + ply
            return best

    def search_best(self, time_limit_ms, depth_limit):
        pos = self.pos
        self.deadline = time.monotonic() + time_limit_ms / 1000.0
        self.max_depth = max(depth_limit, 1)
        if not pos.legal_moves():
            return None
        completed = None
        for depth in range(1, self.max_depth + 1):
            try:
                move, score = self.root_search(depth)
            except TimeUp:
                break
            completed = move
            if self.stop_event.is_set():
                break
            if time.monotonic() >= self.deadline:
                break
            if abs(score) > MATE_THRESH:
                break
        if completed is None:
            moves = pos.legal_moves()
            if not moves:
                return None
            best = moves[0]
            bestsc = -INF
            for m in moves:
                to = (m >> 6) & 63
                promo = (m >> 12) & 7
                sc = 1000000 if promo else (100000 + VAL[0] if (pos.occ & (1 << to)) else 0)
                if sc > bestsc:
                    bestsc = sc
                    best = m
            completed = best
        return completed

    def root_search(self, depth):
        pos = self.pos
        moves = pos.legal_moves()
        entry = self.tt.get(pos.hash)
        tt_move = entry[3] if entry else 0
        moves = self.order_moves(moves, tt_move, 0)
        alpha = -INF
        beta = INF
        best = moves[0]
        best_score = -INF
        for m in moves:
            undo = pos.make(m)
            score = -self.negamax(depth - 1, -beta, -alpha, 1)
            pos.unmake(undo)
            if score > best_score:
                best_score = score
                best = m
            if score > alpha:
                alpha = score
            self.check_time()
            if alpha >= beta:
                break
        return best, best_score


# ---------------------------------------------------------------------------
# UCI driver
# ---------------------------------------------------------------------------
def parse_go(tokens):
    params = {}
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if t in ('wtime', 'btime', 'winc', 'binc', 'movestogo', 'depth', 'nodes', 'movetime'):
            if i + 1 < len(tokens):
                try:
                    params[t] = int(tokens[i + 1])
                except ValueError:
                    pass
                i += 2
                continue
        elif t == 'infinite':
            params['infinite'] = True
        i += 1
    return params


def time_limit_for(pos, params):
    if params.get('infinite'):
        return None
    reserve = 120
    if 'movetime' in params:
        return max(10, params['movetime'] - reserve)
    side = pos.side
    my_time = params.get('wtime' if side == 0 else 'btime', 0)
    inc = params.get('winc' if side == 0 else 'binc', 0)
    mt = params.get('movestogo', 0)
    if my_time <= 0:
        return 5000 if 'depth' in params else 500
    if mt <= 0:
        mt = max(1, int(my_time / 1500) + 1)
    t = (my_time + inc * max(0, mt - 1)) / mt * 0.88
    t = min(t, my_time - reserve)
    t = max(10, t)
    return int(t)


def main():
    out = sys.stdout
    print("id name PyChess 1.0", flush=True)
    print("uciok", flush=True)
    stop_event = threading.Event()
    quit_event = threading.Event()
    q = queue.Queue()
    last_go = [0]

    def reader():
        seq = 0
        for raw in sys.stdin:
            seq += 1
            line = raw.strip()
            if line == "go" or line.startswith("go "):
                last_go[0] = seq
                stop_event.clear()
                quit_event.clear()
                q.put(line)
            elif line == "stop":
                if seq > last_go[0]:
                    stop_event.set()
            elif line == "quit":
                q.put("__QUIT__")
                if seq > last_go[0]:
                    quit_event.set()
            else:
                q.put(line)
        q.put("__EOF__")

    threading.Thread(target=reader, daemon=True).start()
    pos = Position()
    while True:
        try:
            line = q.get(timeout=0.05)
        except queue.Empty:
            continue
        if line == "__QUIT__" or line == "__EOF__":
            break
        cmd = line.split()
        if not cmd:
            continue
        kw = cmd[0]
        if kw == "uci":
            print("id name PyChess 1.0", flush=True)
            print("uciok", flush=True)
        elif kw == "isready":
            print("readyok", flush=True)
        elif kw == "ucinewgame":
            pos.reset_start()
        elif kw == "position":
            if len(cmd) >= 2 and cmd[1] == "startpos":
                pos.reset_start()
                idx = 2
            elif len(cmd) >= 2 and cmd[1] == "fen":
                fen = " ".join(cmd[2:8])
                pos.set_fen(fen)
                idx = 8
            else:
                idx = 2
            if idx < len(cmd) and cmd[idx] == "moves":
                for tok in cmd[idx + 1:]:
                    pos.apply_uci(tok)
        elif kw == "go":
            params = parse_go(cmd[1:])
            depth_limit = params.get('depth', 64)
            tl = time_limit_for(pos, params)
            if tl is None:
                searcher = Searcher(pos, stop_event, quit_event)
                mv = searcher.search_best(10 ** 9, 64)
            else:
                tl = max(10, int(tl))
                searcher = Searcher(pos, stop_event, quit_event)
                mv = searcher.search_best(tl, depth_limit)
            if mv is None:
                out.write("bestmove 0000\n")
            else:
                out.write("bestmove " + pos.move_to_uci(mv) + "\n")
            out.flush()
        elif kw == "stop":
            stop_event.set()
        elif kw == "quit":
            break


if __name__ == "__main__":
    main()
