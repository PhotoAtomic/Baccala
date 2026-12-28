#!/usr/bin/env python3
"""A small, self contained UCI chess engine.

The board is a 64 element list (a1 = 0).  Moves are integers: from square in
bits 0..5, to square in bits 6..11, and absolute promotion piece in bits 12+.
"""
import sys
import time
import select
import random

# ---------------------------------------------------------------------------
# Board constants and tables

WHITE = 1
BLACK = -1
MATE = 100000
MATE_THRESH = 90000
INF = 1000000

# piece numbers: pawn, knight, bishop, rook, queen, king (sign gives colour)
VALUE = (0, 100, 320, 330, 500, 900, 0)


def _make_rays():
    knight = [()] * 64
    king = [()] * 64
    rook = [()] * 64
    bishop = [()] * 64
    pawn = [[()] for _ in range(2)]  # index 0 = white, 1 = black
    pawn = [[None] * 64 for _ in range(2)]
    for sq in range(64):
        f, r = sq & 7, sq >> 3
        ks = []
        for df, dr in ((1, 2), (2, 1), (2, -1), (1, -2),
                       (-1, -2), (-2, -1), (-2, 1), (-1, 2)):
            ff, rr = f + df, r + dr
            if 0 <= ff < 8 and 0 <= rr < 8:
                ks.append(rr * 8 + ff)
        knight[sq] = tuple(ks)
        ks = []
        for df in (-1, 0, 1):
            for dr in (-1, 0, 1):
                if df == 0 and dr == 0:
                    continue
                ff, rr = f + df, r + dr
                if 0 <= ff < 8 and 0 <= rr < 8:
                    ks.append(rr * 8 + ff)
        king[sq] = tuple(ks)
        rrays = []
        brows = []
        for df, dr in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ray = []
            ff, rr = f + df, r + dr
            while 0 <= ff < 8 and 0 <= rr < 8:
                ray.append(rr * 8 + ff)
                ff += df
                rr += dr
            rrays.append(tuple(ray))
        for df, dr in ((1, 1), (1, -1), (-1, 1), (-1, -1)):
            ray = []
            ff, rr = f + df, r + dr
            while 0 <= ff < 8 and 0 <= rr < 8:
                ray.append(rr * 8 + ff)
                ff += df
                rr += dr
            brows.append(tuple(ray))
        rook[sq] = tuple(rrays)
        bishop[sq] = tuple(brows)
        for colour in (0, 1):
            dr = 1 if colour == 0 else -1
            aa = []
            for df in (-1, 1):
                ff, rr = f + df, r + dr
                if 0 <= ff < 8 and 0 <= rr < 8:
                    aa.append(rr * 8 + ff)
            pawn[colour][sq] = tuple(aa)
    return (tuple(knight), tuple(king), tuple(rook), tuple(bishop),
            tuple(tuple(x) for x in pawn))


KNIGHT, KING, ROOK_RAYS, BISHOP_RAYS, PAWN_ATTACKS = _make_rays()
# Attackers of a square, rather than squares attacked from it.
PAWN_ATTACKERS = {
    WHITE: PAWN_ATTACKS[1],
    BLACK: PAWN_ATTACKS[0],
}

# Clearing a castling right when a king or rook moves from/is captured on a
# home square.  Bits: White K,Q and Black K,Q.
CLEAR = [15] * 64
CLEAR[4] = 15 ^ 3
CLEAR[60] = 15 ^ 12
CLEAR[0] = 15 ^ 2
CLEAR[7] = 15 ^ 1
CLEAR[56] = 15 ^ 8
CLEAR[63] = 15 ^ 4

# Deterministic Zobrist keys (no third party modules are needed).
_rng = random.Random(0xBACCA1A)
PIECE_Z = [[_rng.getrandbits(64) for _ in range(64)] for _ in range(13)]
RIGHT_Z = [_rng.getrandbits(64) for _ in range(16)]
EP_Z = [_rng.getrandbits(64) for _ in range(64)]
SIDE_Z = _rng.getrandbits(64)

# Piece-square tables.  They are deliberately modest; search does most of the
# work.  Values are from White's point of view and are mirrored for Black.
PAWN_PST = [0] * 64
KNIGHT_PST = [0] * 64
BISHOP_PST = [0] * 64
ROOK_PST = [0] * 64
QUEEN_PST = [0] * 64
KING_MG_PST = [0] * 64
KING_EG_PST = [0] * 64
for _sq in range(64):
    _f, _r = _sq & 7, _sq >> 3
    _df = abs(_f - 3.5)
    _dr = abs(_r - 3.5)
    _centre = 7.0 - _df - _dr
    PAWN_PST[_sq] = int((_r - 1) * 8 + (4 if _f in (3, 4) else 0))
    KNIGHT_PST[_sq] = int(_centre * 18 - 35)
    BISHOP_PST[_sq] = int(_centre * 10 - 15)
    ROOK_PST[_sq] = int((_r == 6) * 12 + (3 if _f in (3, 4) else 0))
    QUEEN_PST[_sq] = int(_centre * 5)
    KING_MG_PST[_sq] = int(-_df * 12 - _dr * 12 + (20 if _r <= 1 and _f in (1, 2, 5, 6) else 0))
    KING_EG_PST[_sq] = int(_centre * 8)

# Indexed by piece + 6 (black pieces occupy 0..5, white pieces 7..12).
EVAL_MG = [[0] * 64 for _ in range(13)]
EVAL_EG = [[0] * 64 for _ in range(13)]
for _p in range(-6, 7):
    if _p == 0:
        continue
    _ap = abs(_p)
    if _ap == 1:
        _mg, _eg = PAWN_PST, PAWN_PST
    elif _ap == 2:
        _mg, _eg = KNIGHT_PST, KNIGHT_PST
    elif _ap == 3:
        _mg, _eg = BISHOP_PST, BISHOP_PST
    elif _ap == 4:
        _mg, _eg = ROOK_PST, ROOK_PST
    elif _ap == 5:
        _mg, _eg = QUEEN_PST, QUEEN_PST
    else:
        _mg, _eg = KING_MG_PST, KING_EG_PST
    for _sq in range(64):
        if _p > 0:
            EVAL_MG[_p + 6][_sq] = VALUE[_ap] + _mg[_sq]
            EVAL_EG[_p + 6][_sq] = VALUE[_ap] + _eg[_sq]
        else:
            EVAL_MG[_p + 6][_sq] = -(VALUE[_ap] + _mg[_sq ^ 56])
            EVAL_EG[_p + 6][_sq] = -(VALUE[_ap] + _eg[_sq ^ 56])


# ---------------------------------------------------------------------------
# Position

class State:
    __slots__ = ('b', 't', 'r', 'ep', 'h', 'wk', 'bk', 'z')

    def __init__(self, fen):
        self.b = [0] * 64
        self.t = WHITE
        self.r = 0
        self.ep = -1
        self.h = 0
        self.wk = -1
        self.bk = -1
        self.z = 0
        self._set_fen(fen)

    def _set_fen(self, fen):
        parts = fen.split()
        rows = parts[0].split('/')
        for row in range(8):
            f = 0
            for ch in rows[7 - row]:
                if ch.isdigit():
                    f += int(ch)
                else:
                    colour = WHITE if ch.isupper() else BLACK
                    ap = 'pnbrqk'.find(ch.lower()) + 1
                    p = colour * ap
                    sq = row * 8 + f
                    self.b[sq] = p
                    if ap == 6:
                        if colour == WHITE:
                            self.wk = sq
                        else:
                            self.bk = sq
                    f += 1
        self.t = WHITE if parts[1] == 'w' else BLACK
        self.r = 0
        if 'K' in parts[2]:
            self.r |= 1
        if 'Q' in parts[2]:
            self.r |= 2
        if 'k' in parts[2]:
            self.r |= 4
        if 'q' in parts[2]:
            self.r |= 8
        self.ep = -1 if parts[3] == '-' else (int(parts[3][1]) - 1) * 8 + ord(parts[3][0]) - 97
        self.h = int(parts[4]) if len(parts) > 4 else 0
        self.z = 0
        for sq, p in enumerate(self.b):
            if p:
                self.z ^= PIECE_Z[p + 6][sq]
        self.z ^= RIGHT_Z[self.r]
        self.z ^= ep_component(self.b, self.ep, self.t)
        if self.t == BLACK:
            self.z ^= SIDE_Z


START_FEN = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'


def ep_component(b, ep, side):
    """Zobrist component for an en-passant target, if a pawn could use it."""
    if ep < 0:
        return 0
    for a in PAWN_ATTACKERS[side][ep]:
        if b[a] == side:
            return EP_Z[ep]
    return 0


def attacked(b, sq, by):
    """Is sq attacked by side by?"""
    for a in PAWN_ATTACKERS[by][sq]:
        if b[a] == by:
            return True
    for a in KNIGHT[sq]:
        if b[a] == by * 2:
            return True
    for a in KING[sq]:
        if b[a] == by * 6:
            return True
    for ray in ROOK_RAYS[sq]:
        for a in ray:
            q = b[a]
            if q:
                if q == by * 4 or q == by * 5:
                    return True
                break
    for ray in BISHOP_RAYS[sq]:
        for a in ray:
            q = b[a]
            if q:
                if q == by * 3 or q == by * 5:
                    return True
                break
    return False


def king_square(s, side):
    return s.wk if side == WHITE else s.bk


def make_move(s, m):
    """Make a move, returning all information needed by unmake_move."""
    b = s.b
    fr = m & 63
    to = (m >> 6) & 63
    promo = m >> 12
    p = b[fr]
    cap = b[to]
    cap_sq = to
    old_r, old_ep, old_h = s.r, s.ep, s.h
    old_wk, old_bk, old_z = s.wk, s.bk, s.z

    # Remove the old ep key before changing the board.
    z = old_z ^ ep_component(b, old_ep, s.t)

    is_ep = abs(p) == 1 and fr % 8 != to % 8 and cap == 0
    if is_ep:
        cap_sq = to - 8 if p > 0 else to + 8
        cap = b[cap_sq]
        z ^= PIECE_Z[cap + 6][cap_sq]
    if cap and not is_ep:
        z ^= PIECE_Z[cap + 6][cap_sq]
    z ^= PIECE_Z[p + 6][fr]

    castle = abs(p) == 6 and abs(to - fr) == 2
    if castle:
        if to > fr:
            rook_fr, rook_to = fr + 3, to - 1
        else:
            rook_fr, rook_to = fr - 4, to + 1
        rook = 4 if p > 0 else -4
        z ^= PIECE_Z[rook + 6][rook_fr] ^ PIECE_Z[rook + 6][rook_to]

    new_p = (promo if p > 0 else -promo) if promo else p
    z ^= PIECE_Z[new_p + 6][to]
    b[fr] = 0
    if is_ep:
        b[cap_sq] = 0
    b[to] = new_p
    if castle:
        b[rook_fr] = 0
        b[rook_to] = rook

    if abs(p) == 6:
        if p > 0:
            s.wk = to
        else:
            s.bk = to

    new_r = old_r & CLEAR[fr] & CLEAR[to]
    if abs(p) == 6:
        new_r &= ~(3 if p > 0 else 12)
    s.r = new_r
    z ^= RIGHT_Z[old_r] ^ RIGHT_Z[new_r]

    if abs(p) == 1 and abs(to - fr) == 16:
        s.ep = (fr + to) // 2
    else:
        s.ep = -1
    s.t = -s.t
    z ^= SIDE_Z
    z ^= ep_component(b, s.ep, s.t)
    s.h = 0 if abs(p) == 1 or cap else old_h + 1
    s.z = z
    return (p, cap, cap_sq, old_r, old_ep, old_h, old_wk, old_bk, old_z)


def unmake_move(s, m, u):
    p, cap, cap_sq, old_r, old_ep, old_h, old_wk, old_bk, old_z = u
    b = s.b
    fr = m & 63
    to = (m >> 6) & 63
    promo = m >> 12
    # p in the undo record is the original piece, including for promotions.
    b[fr] = p
    b[to] = 0
    if cap:
        b[cap_sq] = cap
    if abs(p) == 6 and abs(to - fr) == 2:
        if to > fr:
            rook_fr, rook_to = fr + 3, to - 1
        else:
            rook_fr, rook_to = fr - 4, to + 1
        b[rook_to] = 0
        b[rook_fr] = 4 if p > 0 else -4
    s.t = -s.t
    s.r, s.ep, s.h = old_r, old_ep, old_h
    s.wk, s.bk, s.z = old_wk, old_bk, old_z


def make_null(s):
    old_ep, old_h, old_z, old_t = s.ep, s.h, s.z, s.t
    z = old_z ^ ep_component(s.b, old_ep, s.t)
    s.ep = -1
    s.t = -s.t
    z ^= SIDE_Z
    s.h = old_h + 1
    s.z = z
    return old_ep, old_h, old_z, old_t


def unmake_null(s, u):
    old_ep, old_h, old_z, old_t = u
    s.ep, s.h, s.z, s.t = old_ep, old_h, old_z, old_t


# ---------------------------------------------------------------------------
# Move generation.  These are pseudo-legal moves; search verifies king safety
# after making each one.  This also handles en-passant discovered checks.

def pseudo_moves(s, captures_only=False):
    b = s.b
    side = s.t
    moves = []
    for fr in range(64):
        p = b[fr]
        if not p or (p > 0) != (side > 0):
            continue
        ap = abs(p)
        if ap == 1:
            if side == WHITE:
                one = fr + 8
                if one < 64 and b[one] == 0:
                    if one >> 3 == 7:
                        for pr in (5, 4, 3, 2):
                            moves.append(fr | (one << 6) | (pr << 12))
                    else:
                        if not captures_only:
                            moves.append(fr | (one << 6))
                            two = fr + 16
                            if fr >> 3 == 1 and b[two] == 0:
                                moves.append(fr | (two << 6))
                for to in PAWN_ATTACKS[0][fr]:
                    q = b[to]
                    if (q and (q > 0) != (side > 0)) or (to == s.ep and q == 0):
                        if to >> 3 == 7:
                            for pr in (5, 4, 3, 2):
                                moves.append(fr | (to << 6) | (pr << 12))
                        else:
                            moves.append(fr | (to << 6))
            else:
                one = fr - 8
                if one >= 0 and b[one] == 0:
                    if one >> 3 == 0:
                        for pr in (5, 4, 3, 2):
                            moves.append(fr | (one << 6) | (pr << 12))
                    else:
                        if not captures_only:
                            moves.append(fr | (one << 6))
                            two = fr - 16
                            if fr >> 3 == 6 and b[two] == 0:
                                moves.append(fr | (two << 6))
                for to in PAWN_ATTACKS[1][fr]:
                    q = b[to]
                    if (q and (q > 0) != (side > 0)) or (to == s.ep and q == 0):
                        if to >> 3 == 0:
                            for pr in (5, 4, 3, 2):
                                moves.append(fr | (to << 6) | (pr << 12))
                        else:
                            moves.append(fr | (to << 6))
        elif ap == 2:
            for to in KNIGHT[fr]:
                q = b[to]
                if q:
                    if (q > 0) != (side > 0):
                        moves.append(fr | (to << 6))
                elif not captures_only:
                    moves.append(fr | (to << 6))
        elif ap == 3 or ap == 4 or ap == 5:
            rays = BISHOP_RAYS[fr] if ap == 3 else ROOK_RAYS[fr] if ap == 4 else BISHOP_RAYS[fr] + ROOK_RAYS[fr]
            for ray in rays:
                for to in ray:
                    q = b[to]
                    if q:
                        if (q > 0) != (side > 0):
                            moves.append(fr | (to << 6))
                        break
                    if not captures_only:
                        moves.append(fr | (to << 6))
        else:  # king
            for to in KING[fr]:
                q = b[to]
                if q:
                    if (q > 0) != (side > 0):
                        moves.append(fr | (to << 6))
                elif not captures_only:
                    moves.append(fr | (to << 6))
            if not captures_only:
                if side == WHITE and fr == 4:
                    if s.r & 1 and b[7] == 4 and b[5] == 0 and b[6] == 0 and not attacked(b, 4, BLACK) and not attacked(b, 5, BLACK):
                        moves.append(4 | (6 << 6))
                    if s.r & 2 and b[0] == 4 and b[3] == 0 and b[2] == 0 and b[1] == 0 and not attacked(b, 4, BLACK) and not attacked(b, 3, BLACK):
                        moves.append(4 | (2 << 6))
                elif side == BLACK and fr == 60:
                    if s.r & 4 and b[63] == -4 and b[61] == 0 and b[62] == 0 and not attacked(b, 60, WHITE) and not attacked(b, 61, WHITE):
                        moves.append(60 | (62 << 6))
                    if s.r & 8 and b[56] == -4 and b[59] == 0 and b[58] == 0 and b[57] == 0 and not attacked(b, 60, WHITE) and not attacked(b, 59, WHITE):
                        moves.append(60 | (58 << 6))
    return moves


def move_uci(m):
    fr = m & 63
    to = (m >> 6) & 63
    promo = m >> 12
    text = chr(97 + (fr & 7)) + str((fr >> 3) + 1) + chr(97 + (to & 7)) + str((to >> 3) + 1)
    if promo:
        text += 'nbrq'[promo - 2] if promo in (2, 3, 4, 5) else 'q'
    return text


def uci_move(text):
    if len(text) < 4:
        return 0
    fr = (ord(text[1]) - 49) * 8 + ord(text[0]) - 97
    to = (ord(text[3]) - 49) * 8 + ord(text[2]) - 97
    promo = 0
    if len(text) > 4:
        promo = 'nbrq'.find(text[4].lower()) + 2
    return fr | (to << 6) | (promo << 12)


# ---------------------------------------------------------------------------
# Evaluation

# Positional tables are generated in internal coordinates (a1 = 0).  For a
# black piece the vertically mirrored square is used.  Material is kept
# separate from these tables, which makes their symmetry easy to check.
POS_PST = [[0] * 64 for _ in range(7)]
for _sq in range(64):
    _f, _r = _sq & 7, _sq >> 3
    _center = 7.0 - abs(_f - 3.5) - abs(_r - 3.5)
    POS_PST[1][_sq] = int((_r - 1) * 12 + (10 if _f in (3, 4) else 0))
    POS_PST[2][_sq] = int(_center * 8 - 15)
    POS_PST[3][_sq] = int(_center * 7 - 10)
    POS_PST[4][_sq] = int((12 if _r == 6 else 0) + (3 if _f in (3, 4) else 0))
    POS_PST[5][_sq] = int(_center * 5)
    POS_PST[6][_sq] = int(-_center * 12 + (20 if _r <= 1 and _f in (1, 2, 5, 6) else 0))
POS_EG_KING = [int((7.0 - abs((_sq & 7) - 3.5) - abs((_sq >> 3) - 3.5)) * 8) for _sq in range(64)]


def evaluate(s):
    """Return a centipawn score for the side to move."""
    b = s.b
    material = 0
    positional = 0
    end_king = 0
    phase = 0
    wp = [0] * 8
    bp = [0] * 8
    wb = bb = 0
    development = 0
    for sq in range(64):
        p = b[sq]
        if not p:
            continue
        ap = p if p > 0 else -p
        sign = 1 if p > 0 else -1
        material += sign * VALUE[ap]
        pst_sq = sq if p > 0 else sq ^ 56
        positional += sign * POS_PST[ap][pst_sq]
        if ap == 1:
            if p > 0:
                wp[sq & 7] += 1
            else:
                bp[sq & 7] += 1
        elif ap in (2, 3):
            home_rank = 0 if p > 0 else 7
            if (sq >> 3) != home_rank:
                development += 6 * sign
        elif ap <= 5:
            phase += VALUE[ap]
        if ap == 6:
            end_king += sign * POS_EG_KING[pst_sq]
        elif ap == 3:
            if p > 0:
                wb += 1
            else:
                bb += 1
    # There are at most 4920 centipawns of non-pawn material on the board.
    # At full material use the middlegame tables; interpolate only as pieces
    # are actually exchanged.
    if phase >= 2960:
        king_positional = positional
    else:
        king_positional = (positional * phase + end_king * (2960 - phase)) // 2960
    score = material + king_positional + development + 4
    # Doubled and isolated pawns.
    for pawns, sign in ((wp, -1), (bp, 1)):
        penalty = 0
        for f in range(8):
            n = pawns[f]
            if n > 1:
                penalty += 12 * (n - 1)
            if n and (f == 0 or pawns[f - 1] == 0) and (f == 7 or pawns[f + 1] == 0):
                penalty += 10
        score += sign * penalty
    if wb >= 2:
        score += 25
    if bb >= 2:
        score -= 25
    return score if s.t == WHITE else -score


# ---------------------------------------------------------------------------
# Search

TT = {}
KILLERS = [[0, 0] for _ in range(128)]
HISTORY = [[0] * 64 for _ in range(64)]
NODES = 0
DEADLINE = None
INFINITE = False
STOP_REQUESTED = False
COUNTS = {}
EXACT, LOWER, UPPER = 0, 1, 2


class SearchTimeout(Exception):
    pass


def tick():
    global NODES
    NODES += 1
    if NODES & 255 == 0:
        _poll_input()
        if STOP_REQUESTED or (DEADLINE is not None and time.monotonic() >= DEADLINE):
            raise SearchTimeout()


def push_position(s):
    COUNTS[s.z] = COUNTS.get(s.z, 0) + 1


def pop_position(s):
    # s still denotes the child position here; unmake_move is called afterwards.
    z = s.z
    n = COUNTS.get(z, 1) - 1
    if n:
        COUNTS[z] = n
    else:
        COUNTS.pop(z, None)


def is_draw(s):
    return s.h >= 100 or COUNTS.get(s.z, 0) >= 3


def tt_adjust(score, old_ply, ply):
    # Mate scores are not stored in the table, so this is only a safeguard for
    # old entries and keeps the adjustment explicit.
    if score > MATE_THRESH:
        return score + old_ply - ply
    if score < -MATE_THRESH:
        return score - old_ply + ply
    return score


def tt_probe(s, depth, ply, alpha, beta):
    e = TT.get(s.z)
    if e is None:
        return alpha, beta, 0, 0
    d, score, flag, best, old_ply = e
    score = tt_adjust(score, old_ply, ply)
    ttmove = best
    if d < depth:
        return alpha, beta, ttmove, 0
    if flag == EXACT:
        return alpha, beta, ttmove, score
    if flag == LOWER:
        if score >= beta:
            return alpha, beta, ttmove, score
        if score > alpha:
            alpha = score
    elif flag == UPPER:
        if score <= alpha:
            return alpha, beta, ttmove, score
        if score < beta:
            beta = score
    if alpha >= beta:
        return alpha, beta, ttmove, score
    return alpha, beta, ttmove, 0


def tt_store(s, depth, score, flag, best, ply):
    # Avoid mate-score normalization issues altogether.  Non-mate entries are
    # by far the most useful ones for move ordering and cutoffs.
    if abs(score) > MATE_THRESH:
        return
    if len(TT) > 300000:
        TT.clear()
    TT[s.z] = (depth, score, flag, best, ply)


CENTER_BONUS = [[0] * 64 for _ in range(64)]
for _fr in range(64):
    for _to in range(64):
        CENTER_BONUS[_fr][_to] = int((14 - (abs((_fr & 7) - 3.5) + abs((_to & 7) - 3.5))) * 2)


def order_moves(s, moves, ttmove, ply):
    if not moves:
        return []
    b = s.b
    side = s.t
    k0, k1 = KILLERS[ply]
    hist = HISTORY
    val = VALUE
    scored = []
    for m in moves:
        fr = m & 63
        to = (m >> 6) & 63
        promo = m >> 12
        p = b[fr]
        cap = b[to]
        if cap == 0 and to == s.ep and (p == 1 or p == -1) and (fr & 7) != (to & 7):
            cap = -side
        if cap:
            ap = cap if cap > 0 else -cap
            pp = p if p > 0 else -p
            score = 1000000 + val[ap] * 16 - val[pp]
        else:
            score = 0
        if promo:
            score += 800000 + val[promo] * 4
        if m == ttmove:
            score += 2000000
        elif m == k0:
            score += 100000
        elif m == k1:
            score += 90000
        else:
            score = hist[fr][to] + CENTER_BONUS[fr][to]
            if p in (2, -2, 3, -3) and (fr >> 3) in (0, 7):
                score += 8
        scored.append((score, m))
    scored.sort(reverse=True)
    return [m for _, m in scored]


def qsearch(s, alpha, beta, ply, qdepth):
    tick()
    if is_draw(s):
        return 0
    side = s.t
    in_check = attacked(s.b, king_square(s, side), -side)
    best = -INF
    if not in_check:
        best = evaluate(s)
        if best >= beta:
            return best
        if qdepth <= 0:
            return best
        if best > alpha:
            alpha = best
    moves = pseudo_moves(s, not in_check)
    moves = order_moves(s, moves, 0, ply)
    legal = 0
    for m in moves:
        u = make_move(s, m)
        mover = -s.t
        if attacked(s.b, king_square(s, mover), s.t):
            unmake_move(s, m, u)
            continue
        legal += 1
        push_position(s)
        if is_draw(s):
            score = 0
        else:
            score = -qsearch(s, -beta, -alpha, ply + 1, qdepth - 1)
        pop_position(s)
        unmake_move(s, m, u)
        if score > best:
            best = score
        if score > alpha:
            alpha = score
        if alpha >= beta:
            return score
    if legal == 0 and in_check:
        return -MATE + ply
    return best


def negamax(s, depth, alpha, beta, ply):
    tick()
    if is_draw(s):
        return 0
    side = s.t
    in_check = attacked(s.b, king_square(s, side), -side)
    if depth <= 0:
        return qsearch(s, alpha, beta, ply, 6 if in_check else 4)
    alpha0, beta0 = alpha, beta
    rep_ok = COUNTS.get(s.z, 0) <= 1
    ttmove = 0
    if rep_ok:
        alpha, beta, ttmove, result = tt_probe(s, depth, ply, alpha, beta)
        if result or (ttmove and TT.get(s.z) and TT[s.z][0] >= depth and TT[s.z][2] == EXACT and TT[s.z][1] == 0):
            return result
    if depth >= 3 and not in_check and ply < 80:
        has_piece = any(p in (2, 3, 4, 5, -2, -3, -4, -5) and ((p > 0) == (side > 0)) for p in s.b)
        # Avoid zugzwang-prone king/pawn endgames.
        nonpawn_material = sum(VALUE[abs(p)] for p in s.b if p and 2 <= abs(p) <= 5)
        if has_piece and nonpawn_material >= 1000:
            nu = make_null(s)
            score = -negamax(s, depth - 3, -beta, -beta + 1, ply + 1)
            unmake_null(s, nu)
            if score >= beta:
                return beta
    moves = pseudo_moves(s, False)
    moves = order_moves(s, moves, ttmove, ply)
    legal = 0
    best = 0
    best_score = -INF
    for index, m in enumerate(moves):
        captured = s.b[(m >> 6) & 63]
        u = make_move(s, m)
        mover = -s.t
        if attacked(s.b, king_square(s, mover), s.t):
            unmake_move(s, m, u)
            continue
        legal += 1
        push_position(s)
        if is_draw(s):
            score = 0
        elif legal == 1:
            score = -negamax(s, depth - 1, -beta, -alpha, ply + 1)
        else:
            reduction = 0
            if (depth >= 4 and legal >= 5 and not in_check and not captured
                    and not (m >> 12) and ply < 60):
                reduction = 1 if depth >= 6 and legal >= 12 else 0
            if reduction:
                score = -negamax(s, depth - 1 - reduction, -alpha - 1, -alpha, ply + 1)
                if score > alpha:
                    score = -negamax(s, depth - 1, -beta, -alpha, ply + 1)
            else:
                score = -negamax(s, depth - 1, -alpha - 1, -alpha, ply + 1)
                if alpha < score < beta:
                    score = -negamax(s, depth - 1, -beta, -alpha, ply + 1)
        pop_position(s)
        unmake_move(s, m, u)
        if score > best_score:
            best_score = score
            best = m
        if score > alpha:
            alpha = score
        if alpha >= beta:
            if not captured and not (m >> 12):
                KILLERS[ply][1] = KILLERS[ply][0]
                KILLERS[ply][0] = m
                HISTORY[m & 63][(m >> 6) & 63] += depth * depth
            return score
    if legal == 0:
        return -MATE + ply if in_check else 0
    flag = EXACT
    if best_score <= alpha0:
        flag = UPPER
    elif best_score >= beta0:
        flag = LOWER
    if rep_ok:
        tt_store(s, depth, best_score, flag, best, ply)
    return best_score


def root_search(s, depth, previous_best):
    moves = pseudo_moves(s, False)
    moves = order_moves(s, moves, previous_best, 0)
    alpha = -INF
    beta = INF
    best = previous_best
    best_score = -INF
    legal = 0
    for index, m in enumerate(moves):
        tick()
        u = make_move(s, m)
        mover = -s.t
        if attacked(s.b, king_square(s, mover), s.t):
            unmake_move(s, m, u)
            continue
        legal += 1
        push_position(s)
        if is_draw(s):
            score = 0
        elif legal == 1:
            score = -negamax(s, depth - 1, -beta, -alpha, 1)
        else:
            score = -negamax(s, depth - 1, -alpha - 1, -alpha, 1)
            if alpha < score < beta:
                score = -negamax(s, depth - 1, -beta, -alpha, 1)
        pop_position(s)
        unmake_move(s, m, u)
        if score > best_score:
            best_score = score
            best = m
        if score > alpha:
            alpha = score
    if legal == 0:
        return 0, 0
    return best_score, best


def legal_root_moves(s):
    result = []
    for m in pseudo_moves(s, False):
        u = make_move(s, m)
        mover = -s.t
        if not attacked(s.b, king_square(s, mover), s.t):
            result.append(m)
        unmake_move(s, m, u)
    return result


# ---------------------------------------------------------------------------
# UCI and clock management


def reset_counts(s):
    global COUNTS
    COUNTS = {s.z: 1}


def do_go(s, args):
    global DEADLINE, INFINITE, STOP_REQUESTED, NODES
    saved_b = s.b.copy()
    saved_state = (s.t, s.r, s.ep, s.h, s.wk, s.bk, s.z)
    saved_counts = COUNTS.copy()
    NODES = 0
    STOP_REQUESTED = False
    INFINITE = False
    max_depth = 64
    now = time.monotonic()
    movetime = None
    wtime = btime = winc = binc = 0
    movestogo = 0
    i = 0
    while i < len(args):
        a = args[i]
        if a == 'movetime' and i + 1 < len(args):
            movetime = int(args[i + 1]) / 1000.0
            i += 2
        elif a == 'depth' and i + 1 < len(args):
            max_depth = int(args[i + 1])
            i += 2
        elif a == 'infinite':
            INFINITE = True
            i += 1
        elif a in ('wtime', 'btime', 'winc', 'binc', 'movestogo') and i + 1 < len(args):
            value = int(args[i + 1])
            if a == 'wtime': wtime = value
            elif a == 'btime': btime = value
            elif a == 'winc': winc = value
            elif a == 'binc': binc = value
            else: movestogo = value
            i += 2
        else:
            i += 1
    if movetime is not None:
        DEADLINE = now + max(0.001, movetime * 0.92)
        INFINITE = False
    elif INFINITE or max_depth != 64:
        DEADLINE = None
    else:
        remaining = wtime if s.t == WHITE else btime
        inc = winc if s.t == WHITE else binc
        if remaining > 0:
            if movestogo > 0:
                allowance = remaining / max(1, movestogo) * 0.85 + inc * 0.5
            else:
                allowance = remaining * 0.08 + inc * 0.50
            allowance = min(allowance, max(0.001, remaining - 0.04))
            DEADLINE = now + allowance / 1000.0
        else:
            DEADLINE = now + 1.0
    if is_draw(s):
        return 0
    legal = legal_root_moves(s)
    if not legal:
        return 0
    if len(legal) == 1:
        return legal[0]
    best = legal[0]
    for d in range(1, max_depth + 1):
        try:
            if STOP_REQUESTED:
                raise SearchTimeout()
            score, bm = root_search(s, d, best)
            if bm:
                best = bm
            if DEADLINE is not None and time.monotonic() >= DEADLINE:
                break
        except SearchTimeout:
            s.b = saved_b
            s.t, s.r, s.ep, s.h, s.wk, s.bk, s.z = saved_state
            COUNTS.clear()
            COUNTS.update(saved_counts)
            break
    return best


def position_command(s, args):
    global COUNTS
    if not args:
        return s
    if args[0] == 'startpos':
        ns = State(START_FEN)
        i = 1
    elif args[0] == 'fen':
        fen_parts = []
        i = 1
        while i < len(args) and args[i] != 'moves':
            fen_parts.append(args[i])
            i += 1
        ns = State(' '.join(fen_parts))
    else:
        return s
    keys = [ns.z]
    if i < len(args) and args[i] == 'moves':
        i += 1
        for text in args[i:]:
            make_move(ns, uci_move(text))
            keys.append(ns.z)
    COUNTS = {}
    for z in keys:
        COUNTS[z] = COUNTS.get(z, 0) + 1
    return ns


# A non-buffering input layer.  os.read + select prevents sys.stdin read-ahead
# from hiding a piped `stop` command from the search loop.
import os
import select as _select

_INPUT_DATA = b''
_INPUT_LINES = []
_INPUT_EOF = False


def _read_input(block=False):
    global _INPUT_DATA, _INPUT_EOF
    while True:
        if _INPUT_LINES:
            return _INPUT_LINES.pop(0)
        if _INPUT_EOF:
            return ''
        try:
            ready, _, _ = _select.select([0], [], [], None if block else 0)
        except (OSError, ValueError):
            _INPUT_EOF = True
            return ''
        if not ready:
            return None
        try:
            data = os.read(0, 65536)
        except (OSError, BlockingIOError):
            return None
        if not data:
            _INPUT_EOF = True
            return ''
        _INPUT_DATA += data
        while b'\n' in _INPUT_DATA:
            line, _INPUT_DATA = _INPUT_DATA.split(b'\n', 1)
            _INPUT_LINES.append(line.decode('utf-8', 'replace').strip())


def _poll_input():
    global STOP_REQUESTED
    while True:
        line = _read_input(False)
        if line is None:
            return
        if line == '':
            if INFINITE:
                STOP_REQUESTED = True
            return
        if not line:
            continue
        a = line.split()
        if a and a[0] in ('stop', 'quit'):
            STOP_REQUESTED = True
            if a[0] == 'quit':
                _INPUT_LINES.insert(0, line)
            return
        _INPUT_LINES.insert(0, line)
        return


def main():
    global COUNTS, DEADLINE, INFINITE, STOP_REQUESTED
    s = State(START_FEN)
    reset_counts(s)
    out = sys.stdout
    while True:
        line = _read_input(True)
        if line == '':
            return
        if line is None or not line:
            continue
        a = line.split()
        cmd = a[0]
        if cmd == 'uci':
            out.write('id name Baccala\nid author Baccala\nuciok\n')
            out.flush()
        elif cmd == 'isready':
            out.write('readyok\n')
            out.flush()
        elif cmd == 'ucinewgame':
            TT.clear()
            s = State(START_FEN)
            reset_counts(s)
        elif cmd == 'position':
            s = position_command(s, a[1:])
        elif cmd == 'go':
            bm = do_go(s, a[1:])
            out.write('bestmove ' + (move_uci(bm) if bm else '0000') + '\n')
            out.flush()
            STOP_REQUESTED = False
            INFINITE = False
            if _INPUT_LINES and _INPUT_LINES[0].split() and _INPUT_LINES[0].split()[0] == 'quit':
                return
        elif cmd == 'quit':
            return
        elif cmd == 'stop':
            pass


if __name__ == '__main__':
    main()
