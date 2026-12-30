#!/usr/bin/env python3
"""UCI chess engine. Standard library only."""
import sys
import time
import random
import select

# ---------------- board / piece constants ----------------
# 0x88 mailbox: sq = (rank << 4) | file, rank 0 = white's first rank.
PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING = 1, 2, 3, 4, 5, 6
WHITE, BLACK = 0, 1

KNIGHT_OFF = (33, 31, 18, 14, -33, -31, -18, -14)
KING_OFF = (16, -16, 1, -1, 17, 15, -15, -17)
BISHOP_DIRS = (17, 15, -15, -17)
ROOK_DIRS = (16, -16, 1, -1)
QUEEN_DIRS = (17, 15, -15, -17, 16, -16, 1, -1)

# move encoding: frm | to<<7 | cap<<14 | promo<<18 | flag<<21
# flags: 0 normal, 1 double push, 2 ep capture, 3 castle K, 4 castle Q
M_FRM = 127
M_CAP = 15
M_PROMO = 7
M_FLAG = 7


def mkmove(f, t, cap=0, promo=0, flag=0):
    return f | (t << 7) | (cap << 14) | (promo << 18) | (flag << 21)


# ---------------- zobrist ----------------
_rng = random.Random(0xC0FFEE)
PK = [[_rng.getrandbits(63) for _ in range(128)] for _ in range(16)]
SK = _rng.getrandbits(63)
CK = [_rng.getrandbits(63) for _ in range(16)]
EPK = [0] + [_rng.getrandbits(63) for _ in range(120)]

# ---------------- piece-square tables (white view, index0 = a1) --------
_PST_PAWN = [
    0, 0, 0, 0, 0, 0, 0, 0,
    5, 10, 10, -20, -20, 10, 10, 5,
    5, -5, -10, 0, 0, -10, -5, 5,
    0, 0, 0, 20, 20, 0, 0, 0,
    5, 5, 10, 25, 25, 10, 5, 5,
    10, 10, 20, 30, 30, 20, 10, 10,
    50, 50, 50, 50, 50, 50, 50, 50,
    0, 0, 0, 0, 0, 0, 0, 0,
]
_PST_KNIGHT = [
    -50, -40, -30, -30, -30, -30, -40, -50,
    -40, -20, 0, 0, 0, 0, -20, -40,
    -30, 0, 10, 15, 15, 10, 0, -30,
    -30, 5, 15, 20, 20, 15, 5, -30,
    -30, 0, 15, 20, 20, 15, 0, -30,
    -30, 5, 10, 15, 15, 10, 5, -30,
    -40, -20, 0, 5, 5, 0, -20, -40,
    -50, -40, -30, -30, -30, -30, -40, -50,
]
_PST_BISHOP = [
    -20, -10, -10, -10, -10, -10, -10, -20,
    -10, 0, 0, 0, 0, 0, 0, -10,
    -10, 0, 5, 10, 10, 5, 0, -10,
    -10, 5, 5, 10, 10, 5, 5, -10,
    -10, 0, 10, 10, 10, 10, 0, -10,
    -10, 10, 10, 10, 10, 10, 10, -10,
    -10, 5, 0, 0, 0, 0, 5, -10,
    -20, -10, -10, -10, -10, -10, -10, -20,
]
_PST_ROOK = [
    0, 0, 0, 0, 0, 0, 0, 0,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    5, 10, 10, 10, 10, 10, 10, 5,
    0, 0, 0, 0, 0, 0, 0, 0,
]
_PST_QUEEN = [
    -20, -10, -10, -5, -5, -10, -10, -20,
    -10, 0, 0, 0, 0, 0, 0, -10,
    -10, 0, 5, 5, 5, 5, 0, -10,
    -5, 0, 5, 5, 5, 5, 0, -5,
    0, 0, 5, 5, 5, 5, 0, -5,
    -10, 5, 5, 5, 5, 5, 0, -10,
    -10, 0, 5, 0, 0, 0, 0, -10,
    -20, -10, -10, -5, -5, -10, -10, -20,
]
_PST_KING_MID = [
    20, 30, 10, 0, 0, 10, 30, 20,
    20, 20, 0, 0, 0, 0, 20, 20,
    -10, -20, -20, -20, -20, -20, -20, -10,
    -20, -30, -30, -40, -40, -30, -30, -20,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
]
_PST_KING_END = [
    -50, -40, -30, -20, -20, -30, -40, -50,
    -30, -20, -10, 0, 0, -10, -20, -30,
    -30, -10, 20, 30, 30, 20, -10, -30,
    -30, -10, 30, 40, 40, 30, -10, -30,
    -30, -10, 30, 40, 40, 30, -10, -30,
    -30, -10, 20, 30, 30, 20, -10, -30,
    -30, -30, 0, 0, 0, 0, -30, -30,
    -50, -30, -30, -30, -30, -30, -30, -50,
]


def _flat(rows):
    t = [0] * 128
    for r in range(8):
        for f in range(8):
            t[(r << 4) | f] = rows[r * 8 + f]
    return t


PST = [None, _flat(_PST_PAWN), _flat(_PST_KNIGHT), _flat(_PST_BISHOP),
       _flat(_PST_ROOK), _flat(_PST_QUEEN), _flat(_PST_KING_MID)]
PST_KING_END = _flat(_PST_KING_END)

MIRROR = [0] * 128
for _s in range(128):
    if not (_s & 0x88):
        MIRROR[_s] = ((7 - (_s >> 4)) << 4) | (_s & 15)

VAL = [0, 100, 320, 330, 500, 900, 0]

# rights lost when a move touches a given square (as from or to)
SMASK = [0] * 128
SMASK[4] = 3      # white king e1
SMASK[7] = 1      # white rook h1
SMASK[0] = 2      # white rook a1
SMASK[116] = 12   # black king e8
SMASK[119] = 4    # black rook h8
SMASK[112] = 8    # black rook a8

# ---------------- global state ----------------
board = [0] * 128
side = WHITE
castling = 0
ep_square = -1
halfmove = 0
fullmove = 1
wk = 4
bk = 116
hash_key = 0
path_hashes = []
undo_stack = []


def compute_hash():
    h = 0
    for s in range(128):
        p = board[s]
        if p:
            h ^= PK[p][s]
    if side == BLACK:
        h ^= SK
    h ^= CK[castling]
    if ep_square >= 0:
        h ^= EPK[ep_square]
    return h


def set_startpos():
    global board, side, castling, ep_square, halfmove, fullmove, wk, bk, hash_key
    board = [0] * 128
    back = [ROOK, KNIGHT, BISHOP, QUEEN, KING, BISHOP, KNIGHT, ROOK]
    for f in range(8):
        board[f] = back[f]
        board[16 + f] = PAWN
        board[112 + f] = back[f] | (BLACK << 3)
        board[96 + f] = PAWN | (BLACK << 3)
    side = WHITE
    castling = 15
    ep_square = -1
    halfmove = 0
    fullmove = 1
    wk = 4
    bk = 116
    hash_key = compute_hash()
    path_hashes.clear()


def parse_fen(fen):
    global board, side, castling, ep_square, halfmove, fullmove, wk, bk, hash_key
    parts = fen.split()
    board = [0] * 128
    rank = 7
    file = 0
    for ch in parts[0]:
        if ch == '/':
            rank -= 1
            file = 0
        elif ch.isdigit():
            file += int(ch)
        else:
            t = 'PNBRQK'.index(ch.upper()) + 1
            color = WHITE if ch.isupper() else BLACK
            board[(rank << 4) | file] = t | (color << 3)
            file += 1
    side = WHITE if parts[1] == 'w' else BLACK
    castling = 0
    if len(parts) > 2:
        for ch in parts[2]:
            if ch == 'K':
                castling |= 1
            elif ch == 'Q':
                castling |= 2
            elif ch == 'k':
                castling |= 4
            elif ch == 'q':
                castling |= 8
    ep_square = -1
    if len(parts) > 3 and parts[3] != '-':
        f = ord(parts[3][0]) - ord('a')
        r = int(parts[3][1]) - 1
        ep_square = (r << 4) | f
    halfmove = int(parts[4]) if len(parts) > 4 else 0
    fullmove = int(parts[5]) if len(parts) > 5 else 1
    wk = bk = -1
    for s in range(128):
        p = board[s]
        if p & 7 == KING:
            if p >> 3 == WHITE:
                wk = s
            else:
                bk = s
    hash_key = compute_hash()
    path_hashes.clear()


# ---------------- attack detection ----------------
def is_attacked(sq, by):
    if sq & 0x88:
        return False
    wp = PAWN  # white pawn id = 1
    bp = PAWN | 8  # black pawn id = 9
    if by == WHITE:
        t = sq - 15
        if not (t & 0x88) and board[t] == wp:
            return True
        t = sq - 17
        if not (t & 0x88) and board[t] == wp:
            return True
    else:
        t = sq + 15
        if not (t & 0x88) and board[t] == bp:
            return True
        t = sq + 17
        if not (t & 0x88) and board[t] == bp:
            return True
    for off in KNIGHT_OFF:
        t = sq + off
        if not (t & 0x88) and board[t] == (KNIGHT | (by << 3)):
            return True
    for off in KING_OFF:
        t = sq + off
        if not (t & 0x88) and board[t] == (KING | (by << 3)):
            return True
    for d in BISHOP_DIRS:
        t = sq + d
        while not (t & 0x88):
            p = board[t]
            if p:
                if (p >> 3) == by and (p & 7 == BISHOP or p & 7 == QUEEN):
                    return True
                break
            t += d
    for d in ROOK_DIRS:
        t = sq + d
        while not (t & 0x88):
            p = board[t]
            if p:
                if (p >> 3) == by and (p & 7 == ROOK or p & 7 == QUEEN):
                    return True
                break
            t += d
    return False


def king_attacked(c):
    return is_attacked(wk if c == WHITE else bk, c ^ 1)


# ---------------- move generation ----------------
def gen_moves(capture_only=False):
    moves = []
    ap = moves.append
    us = side
    them = side ^ 1
    for sq in range(128):
        if sq & 0x88:
            continue
        p = board[sq]
        if not p or (p >> 3) != us:
            continue
        pt = p & 7
        if pt == PAWN:
            r = sq >> 4
            if us == WHITE:
                fwd = sq + 16
                if not board[fwd]:
                    if not capture_only:
                        if r == 6:
                            ap(mkmove(sq, fwd, 0, QUEEN))
                            ap(mkmove(sq, fwd, 0, ROOK))
                            ap(mkmove(sq, fwd, 0, BISHOP))
                            ap(mkmove(sq, fwd, 0, KNIGHT))
                        else:
                            ap(mkmove(sq, fwd))
                            if r == 1 and not board[sq + 32]:
                                ap(mkmove(sq, sq + 32, 0, 0, 1))
                for d in (15, 17):
                    t = sq + d
                    if not (t & 0x88):
                        tp = board[t]
                        if tp and (tp >> 3) == them:
                            if r == 6:
                                ap(mkmove(sq, t, tp, QUEEN))
                                ap(mkmove(sq, t, tp, ROOK))
                                ap(mkmove(sq, t, tp, BISHOP))
                                ap(mkmove(sq, t, tp, KNIGHT))
                            else:
                                ap(mkmove(sq, t, tp))
                        elif t == ep_square:
                            ap(mkmove(sq, t, 9, 0, 2))
            else:
                fwd = sq - 16
                if not board[fwd]:
                    if not capture_only:
                        if r == 1:
                            ap(mkmove(sq, fwd, 0, QUEEN))
                            ap(mkmove(sq, fwd, 0, ROOK))
                            ap(mkmove(sq, fwd, 0, BISHOP))
                            ap(mkmove(sq, fwd, 0, KNIGHT))
                        else:
                            ap(mkmove(sq, fwd))
                            if r == 6 and not board[sq - 32]:
                                ap(mkmove(sq, sq - 32, 0, 0, 1))
                for d in (-15, -17):
                    t = sq + d
                    if not (t & 0x88):
                        tp = board[t]
                        if tp and (tp >> 3) == them:
                            if r == 1:
                                ap(mkmove(sq, t, tp, QUEEN))
                                ap(mkmove(sq, t, tp, ROOK))
                                ap(mkmove(sq, t, tp, BISHOP))
                                ap(mkmove(sq, t, tp, KNIGHT))
                            else:
                                ap(mkmove(sq, t, tp))
                        elif t == ep_square:
                            ap(mkmove(sq, t, 1, 0, 2))
        elif pt == KNIGHT:
            for off in KNIGHT_OFF:
                t = sq + off
                if not (t & 0x88):
                    tp = board[t]
                    if not tp:
                        if not capture_only:
                            ap(mkmove(sq, t))
                    elif (tp >> 3) == them:
                        ap(mkmove(sq, t, tp))
        elif pt == KING:
            for off in KING_OFF:
                t = sq + off
                if not (t & 0x88):
                    tp = board[t]
                    if not tp:
                        if not capture_only:
                            ap(mkmove(sq, t))
                    elif (tp >> 3) == them:
                        ap(mkmove(sq, t, tp))
            if not capture_only:
                if us == WHITE:
                    if (castling & 1) and not board[5] and not board[6] \
                            and not is_attacked(4, 1) and not is_attacked(5, 1) and not is_attacked(6, 1):
                        ap(mkmove(4, 6, 0, 0, 3))
                    if (castling & 2) and not board[1] and not board[2] and not board[3] \
                            and not is_attacked(4, 1) and not is_attacked(3, 1) and not is_attacked(2, 1):
                        ap(mkmove(4, 2, 0, 0, 4))
                else:
                    if (castling & 4) and not board[117] and not board[118] \
                            and not is_attacked(116, 0) and not is_attacked(117, 0) and not is_attacked(118, 0):
                        ap(mkmove(116, 118, 0, 0, 3))
                    if (castling & 8) and not board[113] and not board[114] and not board[115] \
                            and not is_attacked(116, 0) and not is_attacked(115, 0) and not is_attacked(114, 0):
                        ap(mkmove(116, 114, 0, 0, 4))
        else:
            if pt == BISHOP:
                dirs = BISHOP_DIRS
            elif pt == ROOK:
                dirs = ROOK_DIRS
            else:
                dirs = QUEEN_DIRS
            for d in dirs:
                t = sq + d
                while not (t & 0x88):
                    tp = board[t]
                    if not tp:
                        if not capture_only:
                            ap(mkmove(sq, t))
                    else:
                        if (tp >> 3) == them:
                            ap(mkmove(sq, t, tp))
                        break
                    t += d
    return moves


# ---------------- make / unmake ----------------
def make_move(m):
    global side, castling, ep_square, halfmove, fullmove, wk, bk, hash_key
    frm = m & M_FRM
    to = (m >> 7) & M_FRM
    cap = (m >> 14) & M_CAP
    promo = (m >> 18) & M_PROMO
    flag = (m >> 21) & M_FLAG
    piece = board[frm]
    pc = piece >> 3
    pt = piece & 7

    h = hash_key
    h ^= PK[piece][frm]
    if flag == 2:
        cap_sq = to - 16 if pc == WHITE else to + 16
        cap_piece = board[cap_sq]
        h ^= PK[cap_piece][cap_sq]
    else:
        cap_sq = -1
        cap_piece = board[to]
        if cap_piece:
            h ^= PK[cap_piece][to]

    undo_stack.append((piece, cap_piece, cap_sq, flag, castling, ep_square,
                        halfmove, hash_key, fullmove))

    board[frm] = 0
    board[to] = (promo | (pc << 3)) if promo else piece
    if flag == 2:
        board[cap_sq] = 0
    elif flag == 3:
        board[to - 1] = board[to + 1]
        board[to + 1] = 0
    elif flag == 4:
        board[to + 1] = board[to - 2]
        board[to - 2] = 0

    if pt == KING:
        if pc == WHITE:
            wk = to
        else:
            bk = to

    new_castle = castling & ~SMASK[frm] & ~SMASK[to]
    if new_castle != castling:
        h ^= CK[castling]
        castling = new_castle
        h ^= CK[castling]

    old_ep = ep_square
    if flag == 1:
        ep_square = frm + 16 if pc == WHITE else frm - 16
    else:
        ep_square = -1
    if old_ep >= 0:
        h ^= EPK[old_ep]
    if ep_square >= 0:
        h ^= EPK[ep_square]

    h ^= PK[board[to]][to]
    if flag == 3:
        h ^= PK[ROOK | (pc << 3)][to + 1]
        h ^= PK[ROOK | (pc << 3)][to - 1]
    elif flag == 4:
        h ^= PK[ROOK | (pc << 3)][to - 2]
        h ^= PK[ROOK | (pc << 3)][to + 1]

    side ^= 1
    h ^= SK
    if pt == PAWN or cap_piece:
        halfmove = 0
    else:
        halfmove += 1
    if pc == BLACK:
        fullmove += 1

    hash_key = h
    path_hashes.append(h)


def unmake_move(m):
    global side, castling, ep_square, halfmove, fullmove, wk, bk, hash_key
    frm = m & M_FRM
    to = (m >> 7) & M_FRM
    flag = (m >> 21) & M_FLAG
    (piece, cap_piece, cap_sq, flag2, old_castle, old_ep, old_half, old_hash, old_full) = undo_stack.pop()
    side ^= 1
    pc = piece >> 3
    pt = piece & 7
    if pt == KING:
        if pc == WHITE:
            wk = frm
        else:
            bk = frm
    board[frm] = piece
    board[to] = 0 if flag == 2 else cap_piece
    if flag == 2:
        board[cap_sq] = cap_piece
    elif flag == 3:
        board[to + 1] = board[to - 1]
        board[to - 1] = 0
    elif flag == 4:
        board[to - 2] = board[to + 1]
        board[to + 1] = 0
    castling = old_castle
    ep_square = old_ep
    halfmove = old_half
    fullmove = old_full
    hash_key = old_hash
    path_hashes.pop()


# ---------------- evaluation ----------------
def evaluate():
    score = 0
    phase = 0
    wb = bb = 0
    pfw = [0] * 8
    pfb = [0] * 8
    w_pawns = []
    b_pawns = []
    for sq in range(128):
        if sq & 0x88:
            continue
        p = board[sq]
        if not p:
            continue
        pt = p & 7
        c = p >> 3
        if pt == PAWN:
            if c == WHITE:
                pfw[sq & 15] += 1
                w_pawns.append(sq)
            else:
                pfb[sq & 15] += 1
                b_pawns.append(sq)
            continue
        if pt == KING:
            continue
        v = VAL[pt]
        phase += v
        if c == WHITE:
            score += v + PST[pt][sq]
            if pt == BISHOP:
                wb += 1
        else:
            score -= v + PST[pt][MIRROR[sq]]
            if pt == BISHOP:
                bb += 1
    endgame = phase < 1500
    ktab = PST_KING_END if endgame else PST[6]
    score += ktab[wk]
    score -= ktab[MIRROR[bk]]
    if wb >= 2:
        score += 30
    if bb >= 2:
        score -= 30
    for f in range(8):
        n = pfw[f]
        if n > 1:
            score -= 12 * (n - 1)
        n = pfb[f]
        if n > 1:
            score += 12 * (n - 1)
    passed_tbl = [0, 0, 8, 16, 32, 55, 90, 0]
    for sq in w_pawns:
        f = sq & 15
        r = sq >> 4
        if not (f > 0 and pfw[f - 1]) and not (f < 7 and pfw[f + 1]):
            score -= 12
        passed = True
        for bsq in b_pawns:
            bf = bsq & 15
            if f - 1 <= bf <= f + 1 and (bsq >> 4) > r:
                passed = False
                break
        if passed:
            score += passed_tbl[r]
    for sq in b_pawns:
        f = sq & 15
        r = sq >> 4
        if not (f > 0 and pfb[f - 1]) and not (f < 7 and pfb[f + 1]):
            score += 12
        passed = True
        for wsq in w_pawns:
            wf = wsq & 15
            if f - 1 <= wf <= f + 1 and (wsq >> 4) < r:
                passed = False
                break
        if passed:
            score -= passed_tbl[r]
    score += 10 if side == WHITE else -10
    return score if side == WHITE else -score


# ---------------- search ----------------
TT_SIZE = 1 << 20
TT = [None] * TT_SIZE
TT_MASK = TT_SIZE - 1
EXACT, LOWER, UPPER = 0, 1, 2

MATE = 100000
INF = 1000000

nodes = 0
stop_flag = False
deadline = 0.0
infinite_mode = False

killers = [[0, 0] for _ in range(128)]
history = [[0] * 128 for _ in range(16)]


def check_time():
    global stop_flag
    if time.perf_counter() > deadline:
        stop_flag = True
    if infinite_mode:
        try:
            r, _, _ = select.select([sys.stdin], [], [], 0)
            if r:
                line = sys.stdin.readline()
                if line:
                    tok = line.split()
                    if tok and tok[0] in ('stop', 'quit'):
                        stop_flag = True
        except Exception:
            pass


def quiescence(alpha, beta):
    global nodes
    nodes += 1
    if (nodes & 511) == 0:
        check_time()
        if stop_flag:
            return 0
    stand = evaluate()
    if stand >= beta:
        return beta
    if stand > alpha:
        alpha = stand
    caps = gen_moves(capture_only=True)
    scored = []
    for m in caps:
        cap = (m >> 14) & M_CAP
        promo = (m >> 18) & M_PROMO
        if promo:
            gain = VAL[promo]
        else:
            gain = VAL[cap & 7]
        if stand + gain + 150 < alpha:
            continue
        att = VAL[board[m & M_FRM] & 7]
        scored.append((gain * 16 - att, m))
    scored.sort(reverse=True)
    for _sc, m in scored:
        make_move(m)
        if king_attacked(side ^ 1):
            unmake_move(m)
            continue
        s = -quiescence(-beta, -alpha)
        unmake_move(m)
        if stop_flag:
            return 0
        if s >= beta:
            return beta
        if s > alpha:
            alpha = s
    return alpha


def order_score(m, ply, tt_move):
    if m == tt_move:
        return 10000000
    cap = (m >> 14) & M_CAP
    promo = (m >> 18) & M_PROMO
    frm = m & M_FRM
    to = (m >> 7) & M_FRM
    if cap or promo:
        victim = VAL[cap & 7] if cap else VAL[promo]
        return 1000000 + victim * 16 - VAL[board[frm] & 7]
    if m == killers[ply][0]:
        return 900000
    if m == killers[ply][1]:
        return 890000
    return history[board[frm] & 7][to]


def alphabeta(depth, alpha, beta, ply, can_null=True):
    global nodes, stop_flag, side, ep_square, hash_key
    nodes += 1
    if (nodes & 511) == 0:
        check_time()
        if stop_flag:
            return 0
    if halfmove >= 100:
        return 0
    h = hash_key
    # repetition within current fifty-move era
    lim = len(path_hashes) - min(halfmove + 1, len(path_hashes))
    cnt = 0
    for i in range(lim, len(path_hashes)):
        if path_hashes[i] == h:
            cnt += 1
            if cnt >= 3:
                return 0
    in_check = king_attacked(side)
    if in_check:
        depth += 1
    if depth <= 0:
        return quiescence(alpha, beta)

    alpha0 = alpha
    beta0 = beta
    idx = hash_key & TT_MASK
    ent = TT[idx]
    tt_move = 0
    if ent is not None and ent[0] == hash_key:
        tt_move = ent[4]
        d, flag, val = ent[1], ent[2], ent[3]
        if d >= depth:
            if flag == EXACT:
                return val
            if flag == LOWER and val >= beta:
                return val
            if flag == UPPER and val <= alpha:
                return val

    # null move
    if can_null and not in_check and depth >= 3:
        old_side = side
        old_ep = ep_square
        old_hash = hash_key
        side ^= 1
        ep_square = -1
        hash_key ^= SK
        if old_ep >= 0:
            hash_key ^= EPK[old_ep]
        path_hashes.append(hash_key)
        R = 2 + (depth > 6)
        s = -alphabeta(depth - 1 - R, -beta, -beta + 1, ply + 1, False)
        path_hashes.pop()
        side = old_side
        ep_square = old_ep
        hash_key = old_hash
        if stop_flag:
            return 0
        if s >= beta:
            return s

    moves = gen_moves()
    if not moves:
        if in_check:
            return -MATE + ply
        return 0
    moves.sort(key=lambda m: order_score(m, ply, tt_move), reverse=True)

    best_score = -INF
    best_move = 0
    tried = 0
    for m in moves:
        make_move(m)
        if king_attacked(side ^ 1):
            unmake_move(m)
            continue
        tried += 1
        r = 0
        if tried > 3 and depth >= 3 and not in_check \
                and not ((m >> 14) & M_CAP) and not ((m >> 18) & M_PROMO):
            r = 1
        s = -alphabeta(depth - 1 - r, -beta, -alpha, ply + 1)
        unmake_move(m)
        if stop_flag:
            return 0
        if s > best_score:
            best_score = s
            best_move = m
        if s > alpha:
            alpha = s
        if alpha >= beta:
            if not ((m >> 14) & M_CAP) and not ((m >> 18) & M_PROMO):
                killers[ply][1] = killers[ply][0]
                killers[ply][0] = m
                history[board[m & M_FRM] & 7][(m >> 7) & M_FRM] += depth * depth
            break
    if not stop_flag:
        flag = EXACT
        if best_score <= alpha0:
            flag = UPPER
        elif best_score >= beta0:
            flag = LOWER
        TT[idx] = (hash_key, depth, flag, best_score, best_move)
    return best_score


def search_root(depth):
    global best_root_move, best_root_score
    moves = gen_moves()
    if not moves:
        return 0, -MATE
    moves.sort(key=lambda m: order_score(m, 0, TT[hash_key & TT_MASK][4] if TT[hash_key & TT_MASK] else 0), reverse=True)
    alpha = -INF
    beta = INF
    best_move = 0
    best_score = -INF
    for m in moves:
        make_move(m)
        if king_attacked(side ^ 1):
            unmake_move(m)
            continue
        s = -alphabeta(depth - 1, -beta, -alpha, 1)
        unmake_move(m)
        if stop_flag:
            return best_move, best_score
        if s > best_score:
            best_score = s
            best_move = m
        if s > alpha:
            alpha = s
    best_root_move = best_move
    best_root_score = best_score
    return best_move, best_score


best_root_move = 0
best_root_score = -INF


def think(max_time, infinite=False, max_depth=60):
    global stop_flag, deadline, infinite_mode, nodes
    stop_flag = False
    infinite_mode = infinite
    nodes = 0
    start = time.perf_counter()
    deadline = start + max_time if not infinite else start + 100000
    last_move = 0
    last_score = -INF
    completed = 0
    for depth in range(1, max_depth + 1):
        # order previous best first
        mv, sc = search_root(depth)
        if stop_flag:
            break
        if mv:
            last_move = mv
            last_score = sc
            completed = depth
        # early stop if mate found
        if abs(last_score) > MATE - 100:
            break
        if time.perf_counter() > deadline:
            break
    if last_move == 0:
        # fallback: any legal move
        for m in gen_moves():
            make_move(m)
            if not king_attacked(side ^ 1):
                unmake_move(m)
                last_move = m
                break
            unmake_move(m)
    return last_move


# ---------------- UCI ----------------
SQRT = {c: i for i, c in enumerate('abcdefgh')}


def uci_square(s):
    f = SQRT[s[0]]
    r = int(s[1]) - 1
    return (r << 4) | f


def move_to_uci(m):
    frm = m & M_FRM
    to = (m >> 7) & M_FRM
    promo = (m >> 18) & M_PROMO
    s = chr(97 + (frm & 15)) + str((frm >> 4) + 1) + chr(97 + (to & 15)) + str((to >> 4) + 1)
    if promo:
        s += 'nbrq'[[None, None, KNIGHT, BISHOP, ROOK, QUEEN][promo] - 2]
    return s


def parse_uci_move(s):
    frm = uci_square(s[:2])
    to = uci_square(s[2:4])
    promo = 0
    if len(s) > 4:
        promo = {'n': KNIGHT, 'b': BISHOP, 'r': ROOK, 'q': QUEEN}[s[4].lower()]
    for m in gen_moves():
        if (m & M_FRM) == frm and ((m >> 7) & M_FRM) == to and ((m >> 18) & M_PROMO) == promo:
            return m
    # allow matching without promotion char (pick queen if ambiguous)
    for m in gen_moves():
        if (m & M_FRM) == frm and ((m >> 7) & M_FRM) == to:
            if ((m >> 18) & M_PROMO) == 0 or promo == 0:
                return m
    return 0


def main():
    # reading FEN with spaces needs special handling
    data = sys.stdin
    while True:
        line = data.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        tokens = line.split()
        cmd = tokens[0]
        if cmd == 'uci':
            sys.stdout.write('id name PyQwen\n')
            sys.stdout.write('id author Qwen Code\n')
            sys.stdout.write('uciok\n')
            sys.stdout.flush()
        elif cmd == 'isready':
            sys.stdout.write('readyok\n')
            sys.stdout.flush()
        elif cmd == 'ucinewgame':
            set_startpos()
            for i in range(128):
                killers[i][0] = killers[i][1] = 0
            for i in range(16):
                for j in range(128):
                    history[i][j] = 0
        elif cmd == 'position':
            if len(tokens) > 1 and tokens[1] == 'fen':
                fen = ' '.join(tokens[2:8])
                parse_fen(fen)
                idx = 8
            else:
                set_startpos()
                idx = 2
            if idx < len(tokens) and tokens[idx] == 'moves':
                for ms in tokens[idx + 1:]:
                    m = parse_uci_move(ms)
                    if m:
                        make_move(m)
                    else:
                        break
        elif cmd == 'go':
            wtime = btime = winc = binc = 0
            movetime = 0
            depth = 0
            infinite = False
            movestogo = 0
            i = 1
            while i < len(tokens):
                t = tokens[i]
                if t == 'wtime':
                    wtime = int(tokens[i + 1]); i += 2
                elif t == 'btime':
                    btime = int(tokens[i + 1]); i += 2
                elif t == 'winc':
                    winc = int(tokens[i + 1]); i += 2
                elif t == 'binc':
                    binc = int(tokens[i + 1]); i += 2
                elif t == 'movetime':
                    movetime = int(tokens[i + 1]); i += 2
                elif t == 'depth':
                    depth = int(tokens[i + 1]); i += 2
                elif t == 'movestogo':
                    movestogo = int(tokens[i + 1]); i += 2
                elif t == 'infinite':
                    infinite = True; i += 1
                else:
                    i += 1
            if infinite:
                mv = think(100000, infinite=True)
            elif movetime:
                mt = max(0.01, movetime / 1000.0 - 0.02)
                mv = think(mt)
            elif depth:
                mv = think(60.0, max_depth=depth)
            else:
                my_ms = wtime if side == WHITE else btime
                inc_ms = winc if side == WHITE else binc
                my = my_ms / 1000.0
                inc = inc_ms / 1000.0
                if my <= 0.0:
                    mt = 0.02
                elif my < 0.3:
                    mt = my * 0.5
                else:
                    mtg = movestogo if 0 < movestogo <= 100 else 30
                    mt = (my / mtg) * 0.85 + inc * 0.65
                    mt = min(mt, my * 0.5)
                    mt = max(mt, 0.03)
                mt = min(mt, max(0.015, my - 0.1))
                mv = think(mt)
            sys.stdout.write('bestmove ' + move_to_uci(mv) + '\n')
            sys.stdout.flush()
        elif cmd == 'stop':
            pass
        elif cmd == 'quit':
            break


if __name__ == '__main__':
    sys.setrecursionlimit(10000)
    main()