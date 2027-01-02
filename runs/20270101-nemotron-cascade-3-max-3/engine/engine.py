"""A pure-Python bitboard chess engine with UCI support."""
import sys, os, time, select, random

sys.setrecursionlimit(10000)

# ----------------------------------------------------------------------------
# constants
# ----------------------------------------------------------------------------
WHITE = 0
BLACK = 1

PAWN = 0
KNIGHT = 1
BISHOP = 2
ROOK = 3
QUEEN = 4
KING = 5

MVAL = [100, 320, 330, 500, 900, 0, 100, 320, 330, 500, 900, 0]

RANK1 = 0x00000000000000FF
RANK2 = 0x000000000000FF00
RANK7 = 0x00FF000000000000
RANK8 = 0xFF00000000000000

FILE_A = 0x0101010101010101
FILE_H = 0x8080808080808080

POS = [1, -1, 1, -1, 1, -1, 1, -1]

KNIGHT_ATT = [0] * 64
KING_ATT = [0] * 64
RAYS = [[0] * 8 for _ in range(64)]

DIRS = [(0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)]
for sq in range(64):
    f = sq & 7
    r = sq >> 3
    for d in range(8):
        df, dr = DIRS[d]
        cf, cr = f + df, r + dr
        ray = 0
        while 0 <= cf < 8 and 0 <= cr < 8:
            ray |= 1 << (cr * 8 + cf)
            cf += df
            cr += dr
        RAYS[sq][d] = ray
    k = 0
    for df, dr in DIRS:
        cf, cr = f + df, r + dr
        if 0 <= cf < 8 and 0 <= cr < 8:
            k |= 1 << (cr * 8 + cf)
    KING_ATT[sq] = k
    k = 0
    for df, dr in ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)):
        cf, cr = f + df, r + dr
        if 0 <= cf < 8 and 0 <= cr < 8:
            k |= 1 << (cr * 8 + cf)
    KNIGHT_ATT[sq] = k

PAWN_ATT_W = [0] * 64
PAWN_ATT_B = [0] * 64
for sq in range(64):
    f = sq & 7
    r = sq >> 3
    m = 0
    if r >= 1:
        if f <= 6:
            m |= 1 << (sq - 7)
        if f >= 1:
            m |= 1 << (sq - 9)
    PAWN_ATT_W[sq] = m
    m = 0
    if r <= 6:
        if f >= 1:
            m |= 1 << (sq + 7)
        if f <= 6:
            m |= 1 << (sq + 9)
    PAWN_ATT_B[sq] = m


def bishop_attacks(sq, occ):
    ray = RAYS[sq]
    r = 0
    for d in (4, 5, 6, 7):
        x = ray[d] & occ
        if x:
            b = (x & -x).bit_length() - 1 if POS[d] > 0 else x.bit_length() - 1
            r |= ray[d] ^ RAYS[b][d]
        else:
            r |= ray[d]
    return r


def rook_attacks(sq, occ):
    ray = RAYS[sq]
    r = 0
    for d in (0, 1, 2, 3):
        x = ray[d] & occ
        if x:
            b = (x & -x).bit_length() - 1 if POS[d] > 0 else x.bit_length() - 1
            r |= ray[d] ^ RAYS[b][d]
        else:
            r |= ray[d]
    return r


# ----------------------------------------------------------------------------
# PSTs (rank 1 first)
# ----------------------------------------------------------------------------
PAWN_PST = [
    0, 0, 0, 0, 0, 0, 0, 0,
    5, 10, 10, -20, -20, 10, 10, 5,
    5, -5, -10, 0, 0, -10, -5, 5,
    0, 0, 0, 20, 20, 0, 0, 0,
    5, 5, 10, 25, 25, 10, 5, 5,
    10, 10, 20, 30, 30, 20, 10, 10,
    50, 50, 50, 50, 50, 50, 50, 50,
    0, 0, 0, 0, 0, 0, 0, 0,
]
KNIGHT_PST = [
    -50, -40, -30, -30, -30, -30, -40, -50,
    -40, -20, 0, 5, 5, 0, -20, -40,
    -30, 5, 10, 15, 10, 5, -30, -30,
    -30, 0, 15, 20, 20, 15, 0, -30,
    -30, 5, 15, 20, 20, 15, 5, -30,
    -30, 0, 15, 20, 20, 15, 0, -30,
    -40, -20, 0, 5, 5, 0, -20, -40,
    -50, -40, -30, -30, -30, -30, -40, -50,
]
BISHOP_PST = [
    -20, -10, -10, -10, -10, -10, -10, -20,
    -10, 5, 0, 0, 0, 0, 5, -10,
    -10, 0, 5, 10, 10, 5, 0, -10,
    -10, 5, 5, 10, 10, 5, 5, -10,
    -10, 0, 10, 10, 10, 10, 0, -10,
    -10, 10, 10, 10, 10, 10, 10, -10,
    -10, 5, 0, 0, 0, 0, 5, -10,
    -20, -10, -10, -10, -10, -10, -10, -20,
]
ROOK_PST = [
    0, 0, 0, 5, 5, 0, 0, 0,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    5, 10, 10, 10, 10, 10, 10, 5,
    0, 0, 0, 0, 0, 0, 0, 0,
]
QUEEN_PST = [
    -20, -10, -10, -5, -5, -10, -10, -20,
    -10, 0, 0, 0, 0, 0, 0, -10,
    -10, 0, 5, 5, 5, 5, 0, -10,
    -5, 0, 5, 5, 5, 5, 0, -5,
    0, 0, 5, 5, 5, 5, 0, -5,
    -10, 5, 5, 5, 5, 5, 0, -10,
    -10, 0, 5, 0, 0, 0, 0, -10,
    -20, -10, -10, -5, -5, -10, -10, -20,
]
KING_PST = [
    20, 30, 10, 0, 0, 10, 30, 20,
    20, 20, 0, 0, 0, 0, 20, 20,
    -10, -20, -20, -20, -20, -20, -20, -10,
    -20, -30, -30, -40, -40, -30, -30, -20,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
]
PST_SRC = [PAWN_PST, KNIGHT_PST, BISHOP_PST, ROOK_PST, QUEEN_PST, KING_PST]
PST2 = [[0] * 64 for _ in range(12)]
for c in range(6):
    base = PST_SRC[c]
    for sq in range(64):
        PST2[c][sq] = base[sq]
        PST2[c + 6][sq] = base[sq ^ 56]

MATE = 1000000
MATE_BOUND = 900000
INF = 10 ** 9
TEMPO = 8

# ----------------------------------------------------------------------------
# Zobrist
# ----------------------------------------------------------------------------
random.seed(20240517)
Z_PIECE = [[random.getrandbits(64) for _ in range(64)] for _ in range(12)]
Z_SIDE = random.getrandbits(64)
Z_CASTLE = [random.getrandbits(64) for _ in range(16)]
Z_EP = [random.getrandbits(64) for _ in range(64)]

# ----------------------------------------------------------------------------
# board state
# ----------------------------------------------------------------------------
bb = [0] * 12
piece_on = [-1] * 64
wocc = 0
bocc = 0
castle = 0
ep_square = -1
hm = 0
fullmove = 1
side = WHITE
hash_value = 0
king_sq = [4, 60]
score_w = 0
undo = []
tt = {}
history = [[[0] * 64 for _ in range(64)] for _ in range(2)]
killers = [[-1, -1] for _ in range(1024)]

rep_count = {}
position_hist = []

stop_search = False
deadline = None
search_start = 0.0
nodes = 0
in_search = False
quit_flag = False
cmd_buffer = b''
pending_cmds = []
best_move = None

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def bits(x):
    while x:
        lsb = x & -x
        yield lsb.bit_length() - 1
        x ^= lsb


def square_name(sq):
    return "abcdefgh"[sq & 7] + "12345678"[sq >> 3]


def move_name(m):
    promo = (m >> 12) & 7
    s = square_name(m & 63) + square_name((m >> 6) & 63)
    if promo:
        s += "nbrq"[promo - 1]
    return s


def attacked(sq, by_white):
    if by_white:
        if PAWN_ATT_W[sq] & bb[0]:
            return True
        if KNIGHT_ATT[sq] & bb[1]:
            return True
        if KING_ATT[sq] & bb[5]:
            return True
        b = bb[2] | bb[4]
        r = bb[3] | bb[4]
    else:
        if PAWN_ATT_B[sq] & bb[6]:
            return True
        if KNIGHT_ATT[sq] & bb[7]:
            return True
        if KING_ATT[sq] & bb[11]:
            return True
        b = bb[8] | bb[10]
        r = bb[9] | bb[10]
    occ = wocc | bocc
    if bishop_attacks(sq, occ) & b:
        return True
    if rook_attacks(sq, occ) & r:
        return True
    return False


# ----------------------------------------------------------------------------
# make / unmake
# ----------------------------------------------------------------------------
def make(move):
    global wocc, bocc, castle, ep_square, hm, fullmove, side, hash_value
    global king_sq, score_w
    frm = move & 63
    to = (move >> 6) & 63
    promo = (move >> 12) & 7
    ep_flag = (move >> 15) & 1
    p = piece_on[frm]
    old_hash = hash_value
    old_castle = castle
    old_ep = ep_square
    old_hm = hm
    old_full = fullmove

    if ep_flag:
        cap_sq = to - 8 if p == PAWN else to + 8
        captured = PAWN + 6 if p == PAWN else PAWN
    else:
        cap_sq = to
        captured = piece_on[to]
        if captured < 0:
            captured = -1

    delta = 0
    if captured >= 0:
        delta -= MVAL[captured] + PST2[captured][cap_sq]
        bb[captured] &= ~(1 << cap_sq)
        piece_on[cap_sq] = -1
        if captured < 6:
            wocc &= ~(1 << cap_sq)
        else:
            bocc &= ~(1 << cap_sq)
        hash_value ^= Z_PIECE[captured][cap_sq]

    delta -= MVAL[p] + PST2[p][frm]
    bb[p] &= ~(1 << frm)
    piece_on[frm] = -1
    if p < 6:
        wocc &= ~(1 << frm)
    else:
        bocc &= ~(1 << frm)
    hash_value ^= Z_PIECE[p][frm]

    if promo:
        np = p + promo
        delta += MVAL[np] + PST2[np][to]
        bb[np] |= 1 << to
        piece_on[to] = np
        if np < 6:
            wocc |= 1 << to
        else:
            bocc |= 1 << to
        hash_value ^= Z_PIECE[np][to]
    else:
        delta += MVAL[p] + PST2[p][to]
        bb[p] |= 1 << to
        piece_on[to] = p
        if p < 6:
            wocc |= 1 << to
        else:
            bocc |= 1 << to
        hash_value ^= Z_PIECE[p][to]

    rf = rt = rc = -1
    if abs(to - frm) == 2 and p == KING:
        if to == 6:
            rf, rt, rc = 7, 5, 3
        elif to == 2:
            rf, rt, rc = 0, 3, 3
    elif abs(to - frm) == 2 and p == KING + 6:
        if to == 62:
            rf, rt, rc = 63, 61, 9
        elif to == 58:
            rf, rt, rc = 56, 59, 9
    if rc >= 0:
        delta += MVAL[rc] + PST2[rc][rt] - MVAL[rc] - PST2[rc][rf]
        bb[rc] &= ~(1 << rf)
        bb[rc] |= 1 << rt
        piece_on[rf] = -1
        piece_on[rt] = rc
        if rc == 3:
            wocc &= ~(1 << rf)
            wocc |= 1 << rt
        else:
            bocc &= ~(1 << rf)
            bocc |= 1 << rt
        hash_value ^= Z_PIECE[rc][rf] ^ Z_PIECE[rc][rt]

    new_castle = castle
    if p == KING:
        new_castle &= ~3
    elif p == KING + 6:
        new_castle &= ~12
    elif p == ROOK:
        if frm == 7:
            new_castle &= ~1
        elif frm == 0:
            new_castle &= ~2
    elif p == ROOK + 6:
        if frm == 63:
            new_castle &= ~4
        elif frm == 56:
            new_castle &= ~8
    if captured == ROOK:
        if cap_sq == 7:
            new_castle &= ~1
        elif cap_sq == 0:
            new_castle &= ~2
    elif captured == ROOK + 6:
        if cap_sq == 63:
            new_castle &= ~4
        elif cap_sq == 56:
            new_castle &= ~8
    hash_value ^= Z_CASTLE[old_castle] ^ Z_CASTLE[new_castle]

    if (p == PAWN or p == PAWN + 6) and abs(to - frm) == 16:
        new_ep = (frm + to) >> 1
    else:
        new_ep = -1
    if old_ep >= 0:
        hash_value ^= Z_EP[old_ep]
    if new_ep >= 0:
        hash_value ^= Z_EP[new_ep]

    if captured >= 0 or (p == PAWN or p == PAWN + 6):
        new_hm = 0
    else:
        new_hm = old_hm + 1
    new_full = old_full + (1 if side == BLACK else 0)
    hash_value ^= Z_SIDE
    side ^= 1
    score_w += delta
    castle = new_castle
    ep_square = new_ep
    hm = new_hm
    fullmove = new_full
    if p == KING:
        king_sq[0] = to
    elif p == KING + 6:
        king_sq[1] = to

    h = hash_value
    rep_count[h] = rep_count.get(h, 0) + 1
    undo.append((captured, cap_sq, old_castle, old_ep, old_hm, old_full,
                 old_hash, p, delta, h))
    return h


def unmake(move):
    global wocc, bocc, castle, ep_square, hm, fullmove, side, hash_value
    global king_sq, score_w
    frm = move & 63
    to = (move >> 6) & 63
    promo = (move >> 12) & 7
    (captured, cap_sq, old_castle, old_ep, old_hm, old_full, old_hash,
     p, delta, new_hash) = undo.pop()

    if p == -1:
        rep_count[new_hash] = rep_count.get(new_hash, 0) - 1
        if rep_count[new_hash] <= 0:
            del rep_count[new_hash]
        hash_value = old_hash
        ep_square = old_ep
        side ^= 1
        return

    if promo:
        np = p + promo
        bb[np] &= ~(1 << to)
        piece_on[to] = -1
        if np < 6:
            wocc &= ~(1 << to)
        else:
            bocc &= ~(1 << to)
    else:
        bb[p] &= ~(1 << to)
        piece_on[to] = -1
        if p < 6:
            wocc &= ~(1 << to)
        else:
            bocc &= ~(1 << to)

    bb[p] |= 1 << frm
    piece_on[frm] = p
    if p < 6:
        wocc |= 1 << frm
    else:
        bocc |= 1 << frm

    if captured >= 0:
        bb[captured] |= 1 << cap_sq
        piece_on[cap_sq] = captured
        if captured < 6:
            wocc |= 1 << cap_sq
        else:
            bocc |= 1 << cap_sq

    if p == KING and abs(to - frm) == 2:
        if to == 6:
            rf, rt, rc = 7, 5, 3
        elif to == 2:
            rf, rt, rc = 0, 3, 3
        else:
            rc = -1
    elif p == KING + 6 and abs(to - frm) == 2:
        if to == 62:
            rf, rt, rc = 63, 61, 9
        elif to == 58:
            rf, rt, rc = 56, 59, 9
        else:
            rc = -1
    else:
        rc = -1
    if rc >= 0:
        bb[rc] &= ~(1 << rt)
        piece_on[rt] = -1
        if rc == 3:
            wocc &= ~(1 << rt)
        else:
            bocc &= ~(1 << rt)
        bb[rc] |= 1 << rf
        piece_on[rf] = rc
        if rc == 3:
            wocc |= 1 << rf
        else:
            bocc |= 1 << rf

    castle = old_castle
    ep_square = old_ep
    hm = old_hm
    fullmove = old_full
    hash_value = old_hash
    score_w -= delta
    side ^= 1
    if p == KING:
        king_sq[0] = frm
    elif p == KING + 6:
        king_sq[1] = frm
    rep_count[new_hash] = rep_count.get(new_hash, 0) - 1
    if rep_count[new_hash] <= 0:
        del rep_count[new_hash]


# ----------------------------------------------------------------------------
# move generation
# ----------------------------------------------------------------------------
def gen_pseudo():
    moves = []
    sd = side
    own = wocc if sd == WHITE else bocc
    enemy = bocc if sd == WHITE else wocc
    occ = wocc | bocc
    if sd == WHITE:
        pawns = bb[0]
        kn = bb[1]
        kng = bb[5]
        rk = bb[3]
        enemy_king = king_sq[1]
        b = (pawns << 8) & ~occ
        prom = b & RANK8
        b &= ~RANK8
        if prom:
            for to in bits(prom):
                frm = to - 8
                moves.append(frm | (to << 6) | (1 << 12))
                moves.append(frm | (to << 6) | (2 << 12))
                moves.append(frm | (to << 6) | (3 << 12))
                moves.append(frm | (to << 6) | (4 << 12))
        for to in bits(b):
            moves.append((to - 8) | (to << 6))
        mid_occ = ((pawns & RANK2) << 8) & occ
        dbl = ((pawns & RANK2) << 16) & ~occ & ~(mid_occ << 8)
        for to in bits(dbl):
            moves.append((to - 16) | (to << 6))
        capL = ((pawns & ~FILE_A) << 7) & enemy & ~(1 << enemy_king) & ~RANK8
        capR = ((pawns & ~FILE_H) << 9) & enemy & ~(1 << enemy_king) & ~RANK8
        for to in bits(capL):
            moves.append((to - 7) | (to << 6))
        for to in bits(capR):
            moves.append((to - 9) | (to << 6))
        pc = pawns & RANK7
        capL = ((pc & ~FILE_A) << 7) & enemy & ~(1 << enemy_king)
        capR = ((pc & ~FILE_H) << 9) & enemy & ~(1 << enemy_king)
        for to in bits(capL):
            frm = to - 7
            moves.append(frm | (to << 6) | (1 << 12))
            moves.append(frm | (to << 6) | (2 << 12))
            moves.append(frm | (to << 6) | (3 << 12))
            moves.append(frm | (to << 6) | (4 << 12))
        for to in bits(capR):
            frm = to - 9
            moves.append(frm | (to << 6) | (1 << 12))
            moves.append(frm | (to << 6) | (2 << 12))
            moves.append(frm | (to << 6) | (3 << 12))
            moves.append(frm | (to << 6) | (4 << 12))
        if ep_square >= 0:
            src = PAWN_ATT_W[ep_square] & pawns
            for frm in bits(src):
                moves.append(frm | (ep_square << 6) | (1 << 15))
    else:
        pawns = bb[6]
        kn = bb[7]
        kng = bb[11]
        rk = bb[9]
        enemy_king = king_sq[0]
        b = (pawns >> 8) & ~occ
        prom = b & RANK1
        b &= ~RANK1
        if prom:
            for to in bits(prom):
                frm = to + 8
                moves.append(frm | (to << 6) | (1 << 12))
                moves.append(frm | (to << 6) | (2 << 12))
                moves.append(frm | (to << 6) | (3 << 12))
                moves.append(frm | (to << 6) | (4 << 12))
        for to in bits(b):
            moves.append((to + 8) | (to << 6))
        mid_occ = ((pawns & RANK7) >> 8) & occ
        dbl = ((pawns & RANK7) >> 16) & ~occ & ~(mid_occ >> 8)
        for to in bits(dbl):
            moves.append((to + 16) | (to << 6))
        capL = ((pawns & ~FILE_A) >> 9) & enemy & ~(1 << enemy_king) & ~RANK1
        capR = ((pawns & ~FILE_H) >> 7) & enemy & ~(1 << enemy_king) & ~RANK1
        for to in bits(capL):
            moves.append((to + 9) | (to << 6))
        for to in bits(capR):
            moves.append((to + 7) | (to << 6))
        pc = pawns & RANK2
        capL = ((pc & ~FILE_A) >> 9) & enemy & ~(1 << enemy_king)
        capR = ((pc & ~FILE_H) >> 7) & enemy & ~(1 << enemy_king)
        for to in bits(capL):
            frm = to + 9
            moves.append(frm | (to << 6) | (1 << 12))
            moves.append(frm | (to << 6) | (2 << 12))
            moves.append(frm | (to << 6) | (3 << 12))
            moves.append(frm | (to << 6) | (4 << 12))
        for to in bits(capR):
            frm = to + 7
            moves.append(frm | (to << 6) | (1 << 12))
            moves.append(frm | (to << 6) | (2 << 12))
            moves.append(frm | (to << 6) | (3 << 12))
            moves.append(frm | (to << 6) | (4 << 12))
        if ep_square >= 0:
            src = PAWN_ATT_B[ep_square] & pawns
            for frm in bits(src):
                moves.append(frm | (ep_square << 6) | (1 << 15))
    while kn:
        lsb = kn & -kn
        frm = lsb.bit_length() - 1
        kn ^= lsb
        t = KNIGHT_ATT[frm] & ~own & ~(1 << enemy_king)
        while t:
            lsb2 = t & -t
            to = lsb2.bit_length() - 1
            t ^= lsb2
            moves.append((frm | (to << 6)))
    while kng:
        lsb = kng & -kng
        frm = lsb.bit_length() - 1
        kng ^= lsb
        t = KING_ATT[frm] & ~own & ~(1 << enemy_king)
        while t:
            lsb2 = t & -t
            to = lsb2.bit_length() - 1
            t ^= lsb2
            moves.append((frm | (to << 6)))
    if sd == WHITE:
        bishops = bb[2] | bb[4]
        rooks = bb[3] | bb[4]
    else:
        bishops = bb[8] | bb[10]
        rooks = bb[9] | bb[10]
    for frm in bits(bishops):
        t = bishop_attacks(frm, occ) & ~own & ~(1 << enemy_king)
        while t:
            lsb2 = t & -t
            to = lsb2.bit_length() - 1
            t ^= lsb2
            moves.append((frm | (to << 6)))
    for frm in bits(rooks):
        t = rook_attacks(frm, occ) & ~own & ~(1 << enemy_king)
        while t:
            lsb2 = t & -t
            to = lsb2.bit_length() - 1
            t ^= lsb2
            moves.append((frm | (to << 6)))
    if sd == WHITE:
        if (castle & 1) and not (occ & ((1 << 5) | (1 << 6))) and not (kng & 16):
            if not attacked(4, False) and not attacked(5, False):
                moves.append(4 | (6 << 6))
        if (castle & 2) and not (occ & ((1 << 1) | (1 << 2) | (1 << 3))) and not (kng & 16):
            if not attacked(4, False) and not attacked(3, False):
                moves.append(4 | (2 << 6))
    else:
        if (castle & 4) and not (occ & ((1 << 61) | (1 << 62))) and not (kng & (1 << 60)):
            if not attacked(60, True) and not attacked(61, True):
                moves.append(60 | (62 << 6))
        if (castle & 8) and not (occ & ((1 << 57) | (1 << 58) | (1 << 59))) and not (kng & (1 << 60)):
            if not attacked(60, True) and not attacked(59, True):
                moves.append(60 | (58 << 6))
    return moves


def gen_legal():
    out = []
    for m in gen_pseudo():
        make(m)
        mover = 1 - side
        if not attacked(king_sq[mover], mover == BLACK):
            out.append(m)
        unmake(m)
    return out


def gen_captures():
    moves = []
    sd = side
    enemy = bocc if sd == WHITE else wocc
    own = wocc if sd == WHITE else bocc
    if sd == WHITE:
        pawns = bb[0]
        kn = bb[1]
        kng = bb[5]
        enemy_king = king_sq[1]
        capL = ((pawns & ~FILE_A) << 7) & enemy & ~(1 << enemy_king) & ~RANK8
        capR = ((pawns & ~FILE_H) << 9) & enemy & ~(1 << enemy_king) & ~RANK8
        for to in bits(capL):
            moves.append((to - 7) | (to << 6))
        for to in bits(capR):
            moves.append((to - 9) | (to << 6))
        pc = pawns & RANK7
        capL = ((pc & ~FILE_A) << 7) & enemy & ~(1 << enemy_king)
        capR = ((pc & ~FILE_H) << 9) & enemy & ~(1 << enemy_king)
        for to in bits(capL):
            frm = to - 7
            moves.append(frm | (to << 6) | (1 << 12))
            moves.append(frm | (to << 6) | (2 << 12))
            moves.append(frm | (to << 6) | (3 << 12))
            moves.append(frm | (to << 6) | (4 << 12))
        for to in bits(capR):
            frm = to - 9
            moves.append(frm | (to << 6) | (1 << 12))
            moves.append(frm | (to << 6) | (2 << 12))
            moves.append(frm | (to << 6) | (3 << 12))
            moves.append(frm | (to << 6) | (4 << 12))
        if ep_square >= 0:
            src = PAWN_ATT_W[ep_square] & pawns
            for frm in bits(src):
                moves.append(frm | (ep_square << 6) | (1 << 15))
        while kn:
            lsb = kn & -kn
            frm = lsb.bit_length() - 1
            kn ^= lsb
            t = KNIGHT_ATT[frm] & enemy & ~(1 << enemy_king)
            while t:
                lsb2 = t & -t
                to = lsb2.bit_length() - 1
                t ^= lsb2
                moves.append((frm | (to << 6)))
        while kng:
            lsb = kng & -kng
            frm = lsb.bit_length() - 1
            kng ^= lsb
            t = KING_ATT[frm] & enemy & ~(1 << enemy_king)
            while t:
                lsb2 = t & -t
                to = lsb2.bit_length() - 1
                t ^= lsb2
                moves.append((frm | (to << 6)))
    else:
        pawns = bb[6]
        kn = bb[7]
        kng = bb[11]
        enemy_king = king_sq[0]
        capL = ((pawns & ~FILE_A) >> 9) & enemy & ~(1 << enemy_king) & ~RANK1
        capR = ((pawns & ~FILE_H) >> 7) & enemy & ~(1 << enemy_king) & ~RANK1
        for to in bits(capL):
            moves.append((to + 9) | (to << 6))
        for to in bits(capR):
            moves.append((to + 7) | (to << 6))
        pc = pawns & RANK2
        capL = ((pc & ~FILE_A) >> 9) & enemy & ~(1 << enemy_king)
        capR = ((pc & ~FILE_H) >> 7) & enemy & ~(1 << enemy_king)
        for to in bits(capL):
            frm = to + 9
            moves.append(frm | (to << 6) | (1 << 12))
            moves.append(frm | (to << 6) | (2 << 12))
            moves.append(frm | (to << 6) | (3 << 12))
            moves.append(frm | (to << 6) | (4 << 12))
        for to in bits(capR):
            frm = to + 7
            moves.append(frm | (to << 6) | (1 << 12))
            moves.append(frm | (to << 6) | (2 << 12))
            moves.append(frm | (to << 6) | (3 << 12))
            moves.append(frm | (to << 6) | (4 << 12))
        if ep_square >= 0:
            src = PAWN_ATT_B[ep_square] & pawns
            for frm in bits(src):
                moves.append(frm | (ep_square << 6) | (1 << 15))
        while kn:
            lsb = kn & -kn
            frm = lsb.bit_length() - 1
            kn ^= lsb
            t = KNIGHT_ATT[frm] & enemy & ~(1 << enemy_king)
            while t:
                lsb2 = t & -t
                to = lsb2.bit_length() - 1
                t ^= lsb2
                moves.append((frm | (to << 6)))
        while kng:
            lsb = kng & -kng
            frm = lsb.bit_length() - 1
            kng ^= lsb
            t = KING_ATT[frm] & enemy & ~(1 << enemy_king)
            while t:
                lsb2 = t & -t
                to = lsb2.bit_length() - 1
                t ^= lsb2
                moves.append((frm | (to << 6)))
    return moves


# ----------------------------------------------------------------------------
# evaluation
# ----------------------------------------------------------------------------
def eval_rel():
    s = score_w
    if bb[2].bit_count() >= 2:
        s += 30
    if bb[8].bit_count() >= 2:
        s -= 30
    if side == BLACK:
        s = -s
    return s + TEMPO


# ----------------------------------------------------------------------------
# search
# ----------------------------------------------------------------------------
class TimeUp(Exception):
    pass


class StopSearch(Exception):
    pass


def check_time():
    global stop_search
    if stop_search:
        raise StopSearch()
    if deadline is not None and time.monotonic() > deadline:
        raise TimeUp()
    if in_search and (nodes & 8191) == 0:
        read_available(0.0)
        if stop_search:
            raise StopSearch()


def order_moves(moves, ply, sd):
    e = tt.get(hash_value)
    tt_move = e[3] if e is not None else -1
    scored = []
    k0 = killers[ply][0]
    k1 = killers[ply][1]
    for m in moves:
        if m == tt_move:
            scored.append((10 ** 9, m))
            continue
        to = (m >> 6) & 63
        frm = m & 63
        promo = (m >> 12) & 7
        is_ep = (m >> 15) & 1
        cap = piece_on[to]
        if promo:
            s = 900000 + promo * 1000
        elif is_ep or cap >= 0:
            cv = 100 if is_ep else MVAL[cap]
            av = MVAL[piece_on[frm]]
            s = 800000 + cv * 16 - av
        elif m == k0:
            s = 700000
        elif m == k1:
            s = 690000
        else:
            s = history[sd][frm][to]
        scored.append((s, m))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [m for _, m in scored]


def order_root(moves):
    e = tt.get(hash_value)
    tt_move = e[3] if e is not None else -1
    scored = []
    for m in moves:
        if m == tt_move:
            scored.append((10 ** 9, m))
            continue
        to = (m >> 6) & 63
        cap = piece_on[to]
        if cap >= 0 or ((m >> 15) & 1):
            cv = 100 if ((m >> 15) & 1) else MVAL[cap]
            s = 800000 + cv * 16 - MVAL[piece_on[m & 63]]
        else:
            s = history[side][m & 63][to]
        scored.append((s, m))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [m for _, m in scored]


def negamax(depth, alpha, beta, ply):
    global nodes, hash_value, ep_square, side
    nodes += 1
    if (nodes & 2047) == 0:
        check_time()
    h = hash_value
    sd = side
    if hm >= 100 or rep_count.get(h, 0) >= 3:
        return 0
    in_chk = attacked(king_sq[sd], sd == BLACK)
    if in_chk and ply < 60:
        depth += 1
    if depth <= 0:
        return quiesce(alpha, beta, ply)
    e = tt.get(h)
    orig_alpha = alpha
    orig_beta = beta
    if e is not None:
        d, s, flag, mv = e
        if d >= depth:
            if s > MATE_BOUND:
                s -= ply
            elif s < -MATE_BOUND:
                s += ply
            if flag == 0:
                return s
            elif flag == 1:
                if s > alpha:
                    alpha = s
            else:
                if s < beta:
                    beta = s
            if alpha >= beta:
                return s
    if (not in_chk and depth >= 3 and beta < MATE_BOUND and ply > 0):
        has_nonpawn = ((bb[1] | bb[2] | bb[3] | bb[4]) if sd == WHITE
                       else (bb[7] | bb[8] | bb[9] | bb[10]))
        if has_nonpawn:
            old_ep = ep_square
            old_hash = hash_value
            hash_value ^= Z_SIDE
            if old_ep >= 0:
                hash_value ^= Z_EP[old_ep]
            ep_square = -1
            side ^= 1
            h = hash_value
            rep_count[h] = rep_count.get(h, 0) + 1
            undo.append((-1, -1, castle, old_ep, hm, fullmove, old_hash, -1, 0, h))
            try:
                score = -negamax(depth - 1, -beta, -beta + 1, ply + 1)
            finally:
                unmake(-1)
            if score >= beta:
                return score
    moves = gen_pseudo()
    moves = order_moves(moves, ply, sd)
    best = -INF
    best_move = -1
    legal = 0
    for m in moves:
        to = (m >> 6) & 63
        cap_before = ((m >> 15) & 1) or (piece_on[to] >= 0)
        make(m)
        try:
            mover = 1 - side
            if not attacked(king_sq[mover], mover == BLACK):
                legal += 1
                s = -negamax(depth - 1, -beta, -alpha, ply + 1)
                if s > best:
                    best = s
                    best_move = m
                if s > alpha:
                    alpha = s
                if alpha >= beta:
                    if not cap_before:
                        if killers[ply][0] != m:
                            killers[ply][1] = killers[ply][0]
                            killers[ply][0] = m
                        history[sd][m & 63][to] += depth * depth
                    break
        finally:
            unmake(m)
    if legal == 0:
        return -MATE + ply if in_chk else 0
    if best > MATE_BOUND:
        stored = best + ply
    elif best < -MATE_BOUND:
        stored = best - ply
    else:
        stored = best
    if best <= orig_alpha:
        flag = 2
    elif best >= orig_beta:
        flag = 1
    else:
        flag = 0
    tt[h] = (depth, stored, flag, best_move if best_move >= 0 else -1)
    return best


def quiesce(alpha, beta, ply):
    global nodes
    nodes += 1
    if (nodes & 2047) == 0:
        check_time()
    h = hash_value
    if hm >= 100 or rep_count.get(h, 0) >= 3:
        return 0
    if ply > 120:
        return eval_rel()
    sd = side
    in_chk = attacked(king_sq[sd], sd == BLACK)
    if not in_chk:
        stand = eval_rel()
        if stand >= beta:
            return beta
        if stand > alpha:
            alpha = stand
        moves = gen_captures()
        best = alpha
        for m in moves:
            to = (m >> 6) & 63
            is_ep = (m >> 15) & 1
            cap = piece_on[to]
            promo = (m >> 12) & 7
            if promo:
                cv = MVAL[piece_on[frm]] if False else 100
            cv = 100 if is_ep else (MVAL[cap] if cap >= 0 else 0)
            if not promo and cap < 0 and not is_ep:
                if stand + cv + 200 < alpha:
                    continue
            cap_before = is_ep or cap >= 0
            make(m)
            try:
                mover = 1 - side
                if not attacked(king_sq[mover], mover == BLACK):
                    s = -quiesce(-beta, -alpha, ply + 1)
                    if s > best:
                        best = s
                    if s > alpha:
                        alpha = s
                    if alpha >= beta:
                        return beta
            finally:
                unmake(m)
        return best
    else:
        moves = gen_legal()
        best = -INF
        for m in moves:
            make(m)
            try:
                s = -quiesce(-beta, -alpha, ply + 1)
                if s > best:
                    best = s
                if s > alpha:
                    alpha = s
                if alpha >= beta:
                    return beta
            finally:
                unmake(m)
        return best


def root_search(depth):
    moves = gen_legal()
    if not moves:
        return None, 0
    ordered = order_root(moves)
    alpha = -INF
    best_m = ordered[0]
    best_s = -INF
    for m in ordered:
        make(m)
        try:
            s = -negamax(depth - 1, -INF, -alpha, 1)
        finally:
            unmake(m)
        if s > best_s:
            best_s = s
            best_m = m
        if s > alpha:
            alpha = s
    return best_m, best_s


def search(max_depth=64):
    moves = gen_legal()
    if not moves:
        return None
    best = moves[0]
    for depth in range(1, max_depth + 1):
        try:
            bm, sc = root_search(depth)
        except Exception:
            break
        if bm is not None:
            best = bm
        if sc >= MATE_BOUND or sc <= -MATE_BOUND:
            break
        if deadline is not None and time.monotonic() > deadline:
            break
        if stop_search:
            break
    return best


# ----------------------------------------------------------------------------
# FEN / setup
# ----------------------------------------------------------------------------
def set_fen(fen):
    global wocc, bocc, castle, ep_square, hm, fullmove, side, hash_value
    global king_sq, score_w, undo, tt, history, killers, rep_count
    global bb, piece_on, side, score_w, hash_value, undo, position_hist
    parts = fen.strip().split()
    rows = parts[0].split('/')
    new_bb = [0] * 12
    new_piece_on = [-1] * 64
    new_wocc = 0
    new_bocc = 0
    new_score = 0
    new_side = WHITE if (len(parts) < 2 or parts[1] == 'w') else BLACK
    new_castle = 0
    if len(parts) > 2 and parts[2] != '-':
        c = parts[2]
        if 'K' in c:
            new_castle |= 1
        if 'Q' in c:
            new_castle |= 2
        if 'k' in c:
            new_castle |= 4
        if 'q' in c:
            new_castle |= 8
    new_ep = -1
    if len(parts) > 3 and parts[3] != '-':
        new_ep = (int(parts[3][1]) - 1) * 8 + (ord(parts[3][0]) - 97)
    new_hm = int(parts[4]) if len(parts) > 4 else 0
    new_full = int(parts[5]) if len(parts) > 5 else 1
    for ri in range(8):
        row = rows[ri]
        rank = 7 - ri
        fi = 0
        for ch in row:
            if ch.isdigit():
                fi += int(ch)
                continue
            sq = rank * 8 + fi
            if ch == 'P':
                code = 0
            elif ch == 'N':
                code = 1
            elif ch == 'B':
                code = 2
            elif ch == 'R':
                code = 3
            elif ch == 'Q':
                code = 4
            elif ch == 'K':
                code = 5
            elif ch == 'p':
                code = 6
            elif ch == 'n':
                code = 7
            elif ch == 'b':
                code = 8
            elif ch == 'r':
                code = 9
            elif ch == 'q':
                code = 10
            elif ch == 'k':
                code = 11
            else:
                fi += 1
                continue
            new_bb[code] |= 1 << sq
            new_piece_on[sq] = code
            if code < 6:
                new_wocc |= 1 << sq
                new_score += MVAL[code] + PST2[code][sq]
            else:
                new_bocc |= 1 << sq
                new_score -= MVAL[code] + PST2[code][sq]
            fi += 1
    wocc, bocc = new_wocc, new_bocc
    bb = new_bb
    piece_on = new_piece_on
    castle = new_castle
    ep_square = new_ep
    hm = new_hm
    fullmove = new_full
    side = new_side
    score_w = new_score
    king_sq[0] = (bb[5]).bit_length() - 1
    king_sq[1] = (bb[11]).bit_length() - 1
    undo = []
    tt = {}
    history = [[[0] * 64 for _ in range(64)] for _ in range(2)]
    killers = [[-1, -1] for _ in range(1024)]
    h = Z_SIDE if side == BLACK else 0
    if castle:
        h ^= Z_CASTLE[castle]
    if ep_square >= 0:
        h ^= Z_EP[ep_square]
    for code in range(12):
        x = bb[code]
        while x:
            lsb = x & -x
            sq = lsb.bit_length() - 1
            h ^= Z_PIECE[code][sq]
            x ^= lsb
    hash_value = h
    rep_count = {h: 1}
    position_hist = [h]


def parse_uci(u):
    if len(u) < 4:
        return None
    f = u[0]
    r = u[1]
    frm = (ord(r) - 49) * 8 + (ord(f) - 97)
    t = u[2]
    tr = u[3]
    to = (ord(tr) - 49) * 8 + (ord(t) - 97)
    promo = 0
    if len(u) >= 5 and u[4] in 'nbrq':
        promo = 'nbrq'.index(u[4]) + 1
    return frm, to, promo


def parse_position(line):
    global side, hash_value, position_hist, rep_count, nodes, stop_search, deadline
    toks = line.split()
    if len(toks) < 2:
        return
    if toks[1] == 'startpos':
        fen = START_FEN
        rest = toks[2:]
        if rest and rest[0] == 'moves':
            rest = rest[1:]
    else:
        try:
            fi = toks.index('fen')
        except ValueError:
            return
        j = fi + 1
        fen_fields = []
        while j < len(toks) and toks[j] != 'moves' and len(fen_fields) < 6:
            fen_fields.append(toks[j])
            j += 1
        fen = ' '.join(fen_fields)
        if j < len(toks) and toks[j] == 'moves':
            rest = toks[j + 1:]
        else:
            rest = []
    set_fen(fen)
    nodes = 0
    stop_search = False
    deadline = None
    for u in rest:
        u = u.strip()
        if not u:
            continue
        mm = parse_uci(u)
        legal = gen_legal()
        found = None
        if mm is not None:
            f, t, p = mm
            for m in legal:
                if (m & 63) == f and ((m >> 6) & 63) == t and ((m >> 12) & 7) == p:
                    found = m
                    break
        if found is None:
            break
        make(found)
    position_hist = [hash_value]
    return


# ----------------------------------------------------------------------------
# command handling
# ----------------------------------------------------------------------------
def read_available(timeout=None):
    global cmd_buffer, quit_flag, stop_search
    if not in_search:
        while pending_cmds:
            handle_line(pending_cmds.pop(0))
    while b'\n' in cmd_buffer:
        i = cmd_buffer.index(b'\n')
        line = cmd_buffer[:i].decode('utf-8', 'replace').strip()
        cmd_buffer = cmd_buffer[i + 1:]
        try:
            handle_line(line)
        except Exception:
            pass
    r, _, _ = select.select([0], [], [], timeout)
    if not r:
        return
    data = os.read(0, 65536)
    if not data:
        quit_flag = True
        stop_search = True
        return
    cmd_buffer += data


def handle_line(line):
    global stop_search, quit_flag, history, killers, nodes, position_hist, undo
    if in_search and line not in ('stop', 'quit', 'isready'):
        if line.startswith('go ') or line.startswith('position'):
            pending_cmds.append(line)
        return
    if line == 'uci':
        sys.stdout.write('id name Bacalla 1.0\n')
        sys.stdout.write('uciok\n')
        sys.stdout.flush()
    elif line == 'isready':
        sys.stdout.write('readyok\n')
        sys.stdout.flush()
    elif line == 'ucinewgame':
        tt.clear()
        history = [[[0] * 64 for _ in range(64)] for _ in range(2)]
        killers = [[-1, -1] for _ in range(1024)]
        rep_count.clear()
        nodes = 0
        position_hist = []
        undo = []
    elif line == 'stop':
        stop_search = True
    elif line == 'quit':
        quit_flag = True
        stop_search = True
    elif line.startswith('position'):
        try:
            parse_position(line)
        except Exception:
            pass
    elif line == 'go' or line.startswith('go '):
        try:
            do_go(line)
        except Exception:
            try:
                sys.stdout.write('bestmove 0000\n')
                sys.stdout.flush()
            except Exception:
                pass


def do_go(line):
    global stop_search, deadline, search_start, nodes, in_search
    in_search = True
    stop_search = False
    search_start = time.monotonic()
    deadline = None
    nodes = 0
    toks = line.split()
    args = {}
    infinite = False
    i = 1
    while i < len(toks):
        k = toks[i]
        if k in ('wtime', 'btime', 'winc', 'binc', 'movetime', 'depth', 'inc'):
            if i + 1 < len(toks):
                try:
                    args[k] = int(toks[i + 1])
                except ValueError:
                    pass
                i += 2
                continue
        elif k == 'infinite':
            infinite = True
        i += 1
    sd = side
    if infinite:
        limit = None
    elif 'movetime' in args:
        limit = max(0.05, args['movetime'] / 1000.0 - 0.03)
    elif 'depth' in args:
        rem = (args.get('wtime', 0) if sd == WHITE else args.get('btime', 0)) / 1000.0
        limit = min(60.0, max(0.2, rem * 0.8)) if rem > 0 else 60.0
    else:
        rem = (args.get('wtime', 0) if sd == WHITE else args.get('btime', 0)) / 1000.0
        if rem <= 0:
            limit = 1.0
        else:
            t = rem * 0.45
            t = max(0.05, min(t, 18.0))
            t = min(t, max(0.05, rem - 0.4))
            limit = t
    if limit is not None:
        deadline = time.monotonic() + limit
    max_depth = 10 ** 9 if infinite else args.get('depth', 64)
    best = None
    try:
        best = search(max_depth)
    except Exception:
        best = None
    finally:
        in_search = False
    if quit_flag:
        return
    legal = gen_legal()
    if not legal:
        sys.stdout.write('bestmove 0000\n')
        sys.stdout.flush()
        return
    if best is None or best < 0 or best not in legal:
        best = legal[0]
    sys.stdout.write('bestmove ' + move_name(best) + '\n')
    sys.stdout.flush()


def main():
    while not quit_flag:
        read_available(0.05)


if __name__ == '__main__':
    main()