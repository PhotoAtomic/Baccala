#!/usr/bin/env python3
"""Baccala chess engine: bitboard engine with UCI protocol, stdlib only."""
import sys, os, select, time, random

# ---------------- constants ----------------
MASK64 = (1 << 64) - 1
FILE_A = 0x0101010101010101
FILE_H = 0x8080808080808080
NOT_FILE_A = MASK64 ^ FILE_A
NOT_FILE_H = MASK64 ^ FILE_H
RANK2 = 0x000000000000FF00
RANK7 = 0x00FF000000000000

WP, WN, WB, WR, WQ, WK = 0, 1, 2, 3, 4, 5
BP, BN, BB, BR, BQ, BK = 6, 7, 8, 9, 10, 11
WHITE, BLACK = 0, 1

# direction indices: 0=N,1=NE,2=E,3=SE,4=S,5=SW,6=W,7=NW
DIR_POS = (1, 1, 1, 0, 0, 0, 0, 1)  # whether delta is positive
BISHOP_DIRS = (1, 3, 5, 7)
ROOK_DIRS = (0, 2, 4, 6)
ALL_DIRS = (0, 1, 2, 3, 4, 5, 6, 7)

PIECE_VALUE = (100, 320, 330, 500, 900, 0, 100, 320, 330, 500, 900, 0)
PIECE_FROM_CHAR = {'P': 0, 'N': 1, 'B': 2, 'R': 3, 'Q': 4, 'K': 5,
                   'p': 6, 'n': 7, 'b': 8, 'r': 9, 'q': 10, 'k': 11}

MATE = 100000
MATE_THRESH = MATE - 1000
INF = 10 ** 9
BP_BONUS = 25
DOUBLED = 10
ISOLATED = 12

MOVE_MASK = (1 << 25) - 1
# move bits: 0-5 from, 6-11 to, 12-15 piece, 16-19 captured (15=none),
#            20-22 promo (0=none,1=N,2=B,3=R,4=Q), 23-24 special
#            (0=normal, 1=en passant, 2=castle, 3=double push)


def enc(f, t, pc, cp=15, pr=0, sp=0):
    return f | (t << 6) | (pc << 12) | (cp << 16) | (pr << 20) | (sp << 23)


CASTLE_WK = enc(4, 6, WK, 15, 0, 2)
CASTLE_WQ = enc(4, 2, WK, 15, 0, 2)
CASTLE_BK = enc(60, 62, BK, 15, 0, 2)
CASTLE_BQ = enc(60, 58, BK, 15, 0, 2)


# ---------------- tables ----------------
def build_tables():
    global RAY, PREF, KNIGHT_ATT, KING_ATT, PA_FROM
    RAY = [0] * 512            # index s*8+d
    PREF = [0] * (512 * 64)    # index (s*8+d)*64 + blocker_square
    KNIGHT_ATT = [0] * 64
    KING_ATT = [0] * 64
    PA_FROM = [[0] * 64, [0] * 64]  # [color][sq] = squares from which a pawn of color attacks sq
    DIR_RC = ((1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1), (0, -1), (1, -1))
    for s in range(64):
        r, f = divmod(s, 8)
        for dr, df in ((2, 1), (2, -1), (1, 2), (1, -2), (-1, 2), (-1, -2), (-2, 1), (-2, -1)):
            nr, nf = r + dr, f + df
            if 0 <= nr < 8 and 0 <= nf < 8:
                KNIGHT_ATT[s] |= 1 << (nr * 8 + nf)
        for dr in (-1, 0, 1):
            for df in (-1, 0, 1):
                if dr == 0 and df == 0:
                    continue
                nr, nf = r + dr, f + df
                if 0 <= nr < 8 and 0 <= nf < 8:
                    KING_ATT[s] |= 1 << (nr * 8 + nf)
        if r > 0:
            if f > 0:
                PA_FROM[0][s] |= 1 << ((r - 1) * 8 + f - 1)
            if f < 7:
                PA_FROM[0][s] |= 1 << ((r - 1) * 8 + f + 1)
        if r < 7:
            if f > 0:
                PA_FROM[1][s] |= 1 << ((r + 1) * 8 + f - 1)
            if f < 7:
                PA_FROM[1][s] |= 1 << ((r + 1) * 8 + f + 1)
        for d in range(8):
            dr, df = DIR_RC[d]
            nr, nf = r + dr, f + df
            m = 0
            pm = 0
            base = (s * 8 + d) * 64
            while 0 <= nr < 8 and 0 <= nf < 8:
                t = nr * 8 + nf
                m |= 1 << t
                pm |= 1 << t
                PREF[base + t] = pm
                nr += dr
                nf += df
            RAY[s * 8 + d] = m


build_tables()

PAWN_TABLE = (
    0, 0, 0, 0, 0, 0, 0, 0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
    5, 5, 10, 25, 25, 10, 5, 5,
    0, 0, 0, 20, 20, 0, 0, 0,
    5, -5, -10, 0, 0, -10, -5, 5,
    5, 10, 10, -20, -20, 10, 10, 5,
    0, 0, 0, 0, 0, 0, 0, 0)
KNIGHT_TABLE = (
    -50, -40, -30, -30, -30, -30, -40, -50,
    -40, -20, 0, 0, 0, 0, -20, -40,
    -30, 0, 10, 15, 15, 10, 0, -30,
    -30, 5, 15, 20, 20, 15, 5, -30,
    -30, 0, 15, 20, 20, 15, 0, -30,
    -30, 5, 10, 15, 15, 10, 5, -30,
    -40, -20, 0, 5, 5, 0, -20, -40,
    -50, -40, -30, -30, -30, -30, -40, -50)
BISHOP_TABLE = (
    -20, -10, -10, -10, -10, -10, -10, -20,
    -10, 0, 0, 0, 0, 0, 0, -10,
    -10, 0, 5, 10, 10, 5, 0, -10,
    -10, 5, 5, 10, 10, 5, 5, -10,
    -10, 0, 10, 10, 10, 10, 0, -10,
    -10, 10, 10, 10, 10, 10, 10, -10,
    -10, 5, 0, 0, 0, 0, 5, -10,
    -20, -10, -10, -10, -10, -10, -10, -20)
ROOK_TABLE = (
    0, 0, 0, 0, 0, 0, 0, 0,
    5, 10, 10, 10, 10, 10, 10, 5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    0, 0, 0, 5, 5, 0, 0, 0)
QUEEN_TABLE = (
    -20, -10, -10, -5, -5, -10, -10, -20,
    -10, 0, 0, 0, 0, 0, 0, -10,
    -10, 0, 5, 5, 5, 5, 0, -10,
    -5, 0, 5, 5, 5, 5, 0, -5,
    0, 0, 5, 5, 5, 5, 0, -5,
    -10, 5, 5, 5, 5, 5, 0, -10,
    -10, 0, 5, 0, 0, 0, 0, -10,
    -20, -10, -10, -5, -5, -10, -10, -20)
KING_TABLE = (
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -20, -30, -30, -40, -40, -30, -30, -20,
    -10, -20, -20, -20, -20, -20, -20, -10,
    20, 20, 0, 0, 0, 0, 20, 20,
    20, 30, 10, 0, 0, 10, 30, 20)
TABLES = (PAWN_TABLE, KNIGHT_TABLE, BISHOP_TABLE, ROOK_TABLE, QUEEN_TABLE, KING_TABLE)


def build_pst():
    global PST
    PST = []
    for pc in range(12):
        arr = [0] * 64
        bpc = pc % 6
        sign = 1 if pc < 6 else -1
        tab = TABLES[bpc]
        for s in range(64):
            r, f = divmod(s, 8)
            idx = (7 - r) * 8 + f if pc < 6 else s
            arr[s] = sign * (PIECE_VALUE[bpc] + tab[idx])
        PST.append(arr)


build_pst()

_rng = random.Random(0x5EED)
ZOB = [[_rng.getrandbits(64) for _ in range(64)] for _ in range(12)]
ZOB_CASTLE = [_rng.getrandbits(64) for _ in range(16)]
ZOB_EP = [_rng.getrandbits(64) for _ in range(8)]
ZOB_SIDE = _rng.getrandbits(64)

# ---------------- board state ----------------
bb = [0] * 12          # bitboards per piece
sq = [-1] * 64         # mailbox: square -> piece or -1
side = WHITE
castling = 15          # bits: 1=K 2=Q 4=k 8=q
ep = -1                # en passant square or -1
halfmove = 0
hash = 0               # zobrist hash
eval_score = 0         # incremental eval, white perspective
nbishops = [0, 0]      # bishop counts per side (for bishop pair bonus)
pcnt = [[0] * 8, [0] * 8]    # pawn counts per side per file
pcontrib = [[0] * 8, [0] * 8]  # current pawn-structure contribution per side per file
stack = []             # undo info
hcount = {}            # hash -> occurrence count (for repetition)


def compute_hash():
    h = 0
    for pc in range(12):
        b = bb[pc]
        z = ZOB[pc]
        while b:
            lsb = b & -b
            h ^= z[lsb.bit_length() - 1]
            b ^= lsb
    h ^= ZOB_CASTLE[castling]
    if ep >= 0:
        h ^= ZOB_EP[ep & 7]
    if side == BLACK:
        h ^= ZOB_SIDE
    return h


def compute_eval_fresh():
    s = 0
    for pc in range(12):
        b = bb[pc]
        p = PST[pc]
        while b:
            lsb = b & -b
            s += p[lsb.bit_length() - 1]
            b ^= lsb
    if bb[WB].bit_count() >= 2:
        s += BP_BONUS
    if bb[BB].bit_count() >= 2:
        s -= BP_BONUS
    for side_i in range(2):
        base = 6 * side_i
        cnt = [0] * 8
        b = bb[base]
        while b:
            lsb = b & -b
            cnt[(lsb.bit_length() - 1) & 7] += 1
            b ^= lsb
        for k in range(8):
            c = cnt[k]
            if c == 0:
                continue
            v = 0
            if c >= 2:
                v -= (c - 1) * DOUBLED
            left = cnt[k - 1] if k > 0 else 0
            right = cnt[k + 1] if k < 7 else 0
            if left == 0 and right == 0:
                v -= c * ISOLATED
            s += v if side_i == 0 else -v
    return s


def update_pawn_file(side, k):
    """Recompute pawn-structure contribution of file k for side; adjust eval_score."""
    global eval_score
    if k < 0 or k > 7:
        return
    old = pcontrib[side][k]
    c = pcnt[side][k]
    if c == 0:
        new = 0
    else:
        new = 0
        if c >= 2:
            new -= (c - 1) * DOUBLED
        left = pcnt[side][k - 1] if k > 0 else 0
        right = pcnt[side][k + 1] if k < 7 else 0
        if left == 0 and right == 0:
            new -= c * ISOLATED
    if new != old:
        pcontrib[side][k] = new
        d = new - old
        eval_score += d if side == 0 else -d


def pawn_count_changed(side, k):
    for kk in (k - 1, k, k + 1):
        update_pawn_file(side, kk)


def setup_fen(fen):
    global bb, sq, side, castling, ep, halfmove, hash, stack, hcount, eval_score, nbishops
    parts = fen.split()
    placement = parts[0]
    side_s = parts[1] if len(parts) > 1 else 'w'
    castle_s = parts[2] if len(parts) > 2 else '-'
    ep_s = parts[3] if len(parts) > 3 else '-'
    half_s = parts[4] if len(parts) > 4 else '0'
    bb = [0] * 12
    sq = [-1] * 64
    ranks = placement.split('/')
    for i, rank_str in enumerate(ranks):
        r = 7 - i
        f = 0
        for ch in rank_str:
            if ch.isdigit():
                f += int(ch)
            else:
                pc = PIECE_FROM_CHAR[ch]
                s = r * 8 + f
                bb[pc] |= 1 << s
                sq[s] = pc
                f += 1
    side = WHITE if side_s == 'w' else BLACK
    castling = 0
    if 'K' in castle_s:
        castling |= 1
    if 'Q' in castle_s:
        castling |= 2
    if 'k' in castle_s:
        castling |= 4
    if 'q' in castle_s:
        castling |= 8
    ep = -1
    if ep_s != '-':
        ep = (int(ep_s[1]) - 1) * 8 + (ord(ep_s[0]) - 97)
    halfmove = int(half_s)
    stack = []
    hash = compute_hash()
    hcount = {hash: 1}
    nbishops = [bb[WB].bit_count(), bb[BB].bit_count()]
    for s in range(2):
        base = 6 * s
        pcnt[s] = [0] * 8
        b = bb[base]
        while b:
            lsb = b & -b
            pcnt[s][(lsb.bit_length() - 1) & 7] += 1
            b ^= lsb
        for k in range(8):
            c = pcnt[s][k]
            v = 0
            if c >= 2:
                v -= (c - 1) * DOUBLED
            left = pcnt[s][k - 1] if k > 0 else 0
            right = pcnt[s][k + 1] if k < 7 else 0
            if c and left == 0 and right == 0:
                v -= c * ISOLATED
            pcontrib[s][k] = v
    eval_score = compute_eval_fresh()


# ---------------- make / unmake ----------------
def make_move(mv):
    global side, castling, ep, halfmove, hash, eval_score, nbishops, pcnt, pcontrib
    f = mv & 63
    t = (mv >> 6) & 63
    pc = (mv >> 12) & 15
    cp = (mv >> 16) & 15
    pr = (mv >> 20) & 7
    sp = (mv >> 23) & 3
    stack.append((castling, ep, halfmove, hash, eval_score))
    h = hash ^ ZOB[pc][f]
    if pr:
        npc = pr + (6 if pc >= 6 else 0)
        h ^= ZOB[npc][t]
        bb[pc] &= ~(1 << f)
        bb[npc] |= 1 << t
        sq[f] = -1
        sq[t] = npc
        eval_score += PST[npc][t] - PST[pc][f]
    else:
        h ^= ZOB[pc][t]
        bb[pc] = (bb[pc] & ~(1 << f)) | (1 << t)
        sq[f] = -1
        sq[t] = pc
        eval_score += PST[pc][t] - PST[pc][f]
    if cp != 15:
        if sp == 1:
            cap_sq = t - 8 if pc < 6 else t + 8
            h ^= ZOB[cp][cap_sq]
            bb[cp] &= ~(1 << cap_sq)
            sq[cap_sq] = -1
            eval_score -= PST[cp][cap_sq]
        else:
            h ^= ZOB[cp][t]
            bb[cp] &= ~(1 << t)
            eval_score -= PST[cp][t]
    # pawn structure tracking
    if pc == WP or pc == BP:
        pside = 0 if pc < 6 else 1
        if pr or sp == 1:
            pcnt[pside][f & 7] -= 1
            pawn_count_changed(pside, f & 7)
            if sp == 1:
                pcnt[pside][t & 7] += 1
                pawn_count_changed(pside, t & 7)
        elif cp != 15 and (f & 7) != (t & 7):
            pcnt[pside][f & 7] -= 1
            pawn_count_changed(pside, f & 7)
            pcnt[pside][t & 7] += 1
            pawn_count_changed(pside, t & 7)
    if cp == WP or cp == BP:
        cside = 0 if cp < 6 else 1
        cap_sq = (t - 8 if pc < 6 else t + 8) if sp == 1 else t
        pcnt[cside][cap_sq & 7] -= 1
        pawn_count_changed(cside, cap_sq & 7)
    if cp == WB:
        if nbishops[0] == 2:
            eval_score -= BP_BONUS
        nbishops[0] -= 1
    elif cp == BB:
        if nbishops[1] == 2:
            eval_score += BP_BONUS
        nbishops[1] -= 1
    if pr == 2:
        if pc < 6:
            nbishops[0] += 1
            if nbishops[0] == 2:
                eval_score += BP_BONUS
        else:
            nbishops[1] += 1
            if nbishops[1] == 2:
                eval_score -= BP_BONUS
    if sp == 2:
        if t & 4:
            rf, rt = (7, 5) if pc < 6 else (63, 61)
        else:
            rf, rt = (0, 3) if pc < 6 else (56, 59)
        rp = 3 if pc < 6 else 9
        h ^= ZOB[rp][rf] ^ ZOB[rp][rt]
        bb[rp] = (bb[rp] & ~(1 << rf)) | (1 << rt)
        sq[rf] = -1
        sq[rt] = rp
        eval_score += PST[rp][rt] - PST[rp][rf]
    c = castling
    if pc == WK:
        c &= ~3
    elif pc == BK:
        c &= ~12
    elif pc == WR:
        if f == 0:
            c &= ~2
        elif f == 7:
            c &= ~1
    elif pc == BR:
        if f == 56:
            c &= ~8
        elif f == 63:
            c &= ~4
    if cp == WR:
        if t == 0:
            c &= ~2
        elif t == 7:
            c &= ~1
    elif cp == BR:
        if t == 56:
            c &= ~8
        elif t == 63:
            c &= ~4
    if c != castling:
        h ^= ZOB_CASTLE[castling] ^ ZOB_CASTLE[c]
        castling = c
    if ep >= 0:
        h ^= ZOB_EP[ep & 7]
    if sp == 3:
        ep = (f + t) >> 1
        h ^= ZOB_EP[ep & 7]
    else:
        ep = -1
    if pc == WP or pc == BP or cp != 15:
        halfmove = 0
    else:
        halfmove += 1
    side ^= 1
    h ^= ZOB_SIDE
    hash = h
    hcount[h] = hcount.get(h, 0) + 1


def unmake_move(mv):
    global side, castling, ep, halfmove, hash, eval_score, nbishops, pcnt, pcontrib
    f = mv & 63
    t = (mv >> 6) & 63
    pc = (mv >> 12) & 15
    cp = (mv >> 16) & 15
    pr = (mv >> 20) & 7
    sp = (mv >> 23) & 3
    cur = hash
    if pr:
        npc = pr + (6 if pc >= 6 else 0)
        bb[npc] &= ~(1 << t)
        bb[pc] |= 1 << f
        sq[t] = -1
        sq[f] = pc
    else:
        bb[pc] &= ~(1 << t)
        bb[pc] |= 1 << f
        sq[t] = -1
        sq[f] = pc
    if cp != 15:
        if sp == 1:
            cap_sq = t - 8 if pc < 6 else t + 8
            bb[cp] |= 1 << cap_sq
            sq[cap_sq] = cp
        else:
            bb[cp] |= 1 << t
            sq[t] = cp
    if sp == 2:
        if t & 4:
            rf, rt = (7, 5) if pc < 6 else (63, 61)
        else:
            rf, rt = (0, 3) if pc < 6 else (56, 59)
        rp = 3 if pc < 6 else 9
        bb[rp] &= ~(1 << rt)
        bb[rp] |= 1 << rf
        sq[rt] = -1
        sq[rf] = rp
    # reverse pawn structure tracking
    if pc == WP or pc == BP:
        pside = 0 if pc < 6 else 1
        if pr or sp == 1:
            pcnt[pside][f & 7] += 1
            pawn_count_changed(pside, f & 7)
            if sp == 1:
                pcnt[pside][t & 7] -= 1
                pawn_count_changed(pside, t & 7)
        elif cp != 15 and (f & 7) != (t & 7):
            pcnt[pside][f & 7] += 1
            pawn_count_changed(pside, f & 7)
            pcnt[pside][t & 7] -= 1
            pawn_count_changed(pside, t & 7)
    if cp == WP or cp == BP:
        cside = 0 if cp < 6 else 1
        cap_sq = (t - 8 if pc < 6 else t + 8) if sp == 1 else t
        pcnt[cside][cap_sq & 7] += 1
        pawn_count_changed(cside, cap_sq & 7)
    if cp == WB:
        nbishops[0] += 1
    elif cp == BB:
        nbishops[1] += 1
    if pr == 2:
        if pc < 6:
            nbishops[0] -= 1
        else:
            nbishops[1] -= 1
    side ^= 1
    castling, ep, halfmove, hash, eval_score = stack.pop()
    hcount[cur] -= 1


def make_null():
    global side, ep, halfmove, hash
    stack.append((castling, ep, halfmove, hash, eval_score))
    h = hash ^ ZOB_SIDE
    if ep >= 0:
        h ^= ZOB_EP[ep & 7]
        ep = -1
    halfmove += 1
    side ^= 1
    hash = h
    hcount[h] = hcount.get(h, 0) + 1


def unmake_null():
    global side, ep, halfmove, hash, eval_score
    cur = hash
    castling, ep, halfmove, hash, eval_score = stack.pop()
    side ^= 1
    hcount[cur] -= 1


# ---------------- attack tests ----------------
def attacked(s, occ, ob):
    """Is square s attacked by the side with piece base ob (0=white, 6=black)?"""
    b = bb
    bl = int.bit_length
    ocolor = 0 if ob == 0 else 1
    if PA_FROM[ocolor][s] & b[ob]:
        return True
    if KNIGHT_ATT[s] & b[ob + 1]:
        return True
    if KING_ATT[s] & b[ob + 5]:
        return True
    diag_sl = b[ob + 2] | b[ob + 4]
    orth_sl = b[ob + 3] | b[ob + 4]
    ray = RAY
    dpos = DIR_POS
    for d in BISHOP_DIRS:
        m = ray[(s << 3) | d] & occ
        if m:
            nb = bl(m & -m) - 1 if dpos[d] else bl(m) - 1
            if (diag_sl >> nb) & 1:
                return True
    for d in ROOK_DIRS:
        m = ray[(s << 3) | d] & occ
        if m:
            nb = bl(m & -m) - 1 if dpos[d] else bl(m) - 1
            if (orth_sl >> nb) & 1:
                return True
    return False


def king_attacked(base):
    b = bb
    bl = int.bit_length
    ksq_bit = b[base + 5]
    ksq = bl(ksq_bit & -ksq_bit) - 1
    ob = 6 - base
    occ = 0
    for i in range(12):
        occ |= b[i]
    return attacked(ksq, occ, ob)


# ---------------- move generation (legal moves) ----------------
def ep_legal(mv, base, ob):
    make_move(mv)
    try:
        b = bb
        bl = int.bit_length
        ksq_bit = b[base + 5]
        ksq = bl(ksq_bit & -ksq_bit) - 1
        occ = 0
        for i in range(12):
            occ |= b[i]
        return not attacked(ksq, occ, ob)
    finally:
        unmake_move(mv)


def gen_moves(captures_only=False, known_not_in_check=False):
    """Return (list of legal moves, in_check)."""
    sd = side
    base = 0 if sd == WHITE else 6
    ob = 6 - base
    b = bb
    sq_l = sq
    bl = int.bit_length
    our = b[base] | b[base + 1] | b[base + 2] | b[base + 3] | b[base + 4] | b[base + 5]
    their = b[ob] | b[ob + 1] | b[ob + 2] | b[ob + 3] | b[ob + 4] | b[ob + 5]
    occ = our | their
    ksq_bit = b[base + 5]
    ksq = bl(ksq_bit & -ksq_bit) - 1
    ray = RAY
    pref = PREF
    dpos = DIR_POS
    moves = []
    ap = moves.append
    ocolor = 0 if ob == 0 else 1
    b12 = base << 12
    cpnone = 15 << 16
    sp1 = 1 << 23
    sp3 = 3 << 23

    # ---- checkers + pin detection (single ray walk) ----
    diag_sl = b[ob + 2] | b[ob + 4]
    orth_sl = b[ob + 3] | b[ob + 4]
    pins = None
    slider_checkers = 0
    checkers = 0
    if not known_not_in_check:
        checkers = PA_FROM[ocolor][ksq] & b[ob]
        checkers |= KNIGHT_ATT[ksq] & b[ob + 1]
        checkers |= KING_ATT[ksq] & b[ob + 5]
    for d in range(8):
        m = ray[(ksq << 3) | d] & occ
        if not m:
            continue
        first = bl(m & -m) - 1 if dpos[d] else bl(m) - 1
        if (our >> first) & 1:
            # our piece is first on the ray: possible pin
            beyond = ray[(ksq << 3) | d] & ~pref[((ksq << 3) | d) * 64 + first]
            m2 = beyond & occ
            if m2:
                second = bl(m2 & -m2) - 1 if dpos[d] else bl(m2) - 1
                if (their >> second) & 1:
                    if d in BISHOP_DIRS:
                        ok = (diag_sl >> second) & 1
                    else:
                        ok = (orth_sl >> second) & 1
                    if ok:
                        if pins is None:
                            pins = {}
                        pins[first] = pref[((ksq << 3) | d) * 64 + second] & ~(1 << ksq)
        elif not known_not_in_check:
            # enemy piece is first on the ray: possible slider checker
            if d in BISHOP_DIRS:
                if (diag_sl >> first) & 1:
                    slider_checkers |= 1 << first
            else:
                if (orth_sl >> first) & 1:
                    slider_checkers |= 1 << first
    if known_not_in_check:
        in_check = False
        double_check = False
        allowed = MASK64
    else:
        checkers |= slider_checkers
        in_check = checkers != 0
        double_check = in_check and (checkers & (checkers - 1)) != 0

        # ---- allowed target mask when in single check ----
        if in_check and not double_check:
            checker = bl(checkers & -checkers) - 1
            if (slider_checkers >> checker) & 1:
                allowed = 0
                for d in range(8):
                    if (ray[(ksq << 3) | d] >> checker) & 1:
                        allowed = pref[((ksq << 3) | d) * 64 + checker] & ~(1 << ksq)
                        break
            else:
                allowed = checkers
        else:
            allowed = MASK64

    # ---- king moves ----
    occ_nk = occ & ~ksq_bit
    km = KING_ATT[ksq] & ~our
    k12 = (base + 5) << 12
    while km:
        lsb = km & -km
        t = bl(lsb) - 1
        km ^= lsb
        cp = sq_l[t]
        if cp < 0 and captures_only:
            continue
        if not attacked(t, occ_nk, ob):
            if cp < 0:
                cp = 15
            ap(ksq | (t << 6) | k12 | (cp << 16))

    # ---- castling ----
    if not captures_only and not in_check:
        cst = castling
        if sd == WHITE:
            if (cst & 1) and not ((occ >> 5) & 1) and not ((occ >> 6) & 1):
                if not attacked(5, occ_nk, ob) and not attacked(6, occ_nk, ob):
                    ap(CASTLE_WK)
            if (cst & 2) and not ((occ >> 1) & 1) and not ((occ >> 2) & 1) and not ((occ >> 3) & 1):
                if not attacked(3, occ_nk, ob) and not attacked(2, occ_nk, ob):
                    ap(CASTLE_WQ)
        else:
            if (cst & 4) and not ((occ >> 61) & 1) and not ((occ >> 62) & 1):
                if not attacked(61, occ_nk, ob) and not attacked(62, occ_nk, ob):
                    ap(CASTLE_BK)
            if (cst & 8) and not ((occ >> 57) & 1) and not ((occ >> 58) & 1) and not ((occ >> 59) & 1):
                if not attacked(59, occ_nk, ob) and not attacked(58, occ_nk, ob):
                    ap(CASTLE_BQ)

    if double_check:
        return moves, True

    # ---- pawns ----
    pawns = b[base]
    if sd == WHITE:
        singles = ((pawns << 8) & MASK64) & ~occ
        doubles = ((((pawns & RANK2) << 8) & MASK64 & ~occ) << 8) & MASK64 & ~occ
        caps = (((pawns & NOT_FILE_A) << 7) | ((pawns & NOT_FILE_H) << 9)) & their
        promo_rank = 48
    else:
        singles = (pawns >> 8) & ~occ
        doubles = ((((pawns & RANK7) >> 8) & ~occ) >> 8) & ~occ
        caps = (((pawns & NOT_FILE_H) >> 7) | ((pawns & NOT_FILE_A) >> 9)) & their
        promo_rank = 8
    m = singles
    while m:
        lsb = m & -m
        t = bl(lsb) - 1
        m ^= lsb
        if in_check and not ((allowed >> t) & 1):
            continue
        f = t - 8 if sd == WHITE else t + 8
        if pins is not None and f in pins and not ((pins[f] >> t) & 1):
            continue
        if (f & 56) == promo_rank:
            base_mv = f | (t << 6) | b12 | cpnone
            for pr in (1, 2, 3, 4):
                ap(base_mv | (pr << 20))
        elif not captures_only:
            ap(f | (t << 6) | b12 | cpnone)
    m = doubles
    while m:
        lsb = m & -m
        t = bl(lsb) - 1
        m ^= lsb
        if in_check and not ((allowed >> t) & 1):
            continue
        if captures_only:
            continue
        f = t - 16 if sd == WHITE else t + 16
        if pins is not None and f in pins and not ((pins[f] >> t) & 1):
            continue
        ap(f | (t << 6) | b12 | cpnone | sp3)
    m = caps
    while m:
        lsb = m & -m
        t = bl(lsb) - 1
        m ^= lsb
        if in_check and not ((allowed >> t) & 1):
            continue
        if sd == WHITE:
            srcs = []
            if (t & 7) < 7 and ((pawns >> (t - 7)) & 1):
                srcs.append(t - 7)
            if (t & 7) > 0 and ((pawns >> (t - 9)) & 1):
                srcs.append(t - 9)
        else:
            srcs = []
            if (t & 7) > 0 and ((pawns >> (t + 7)) & 1):
                srcs.append(t + 7)
            if (t & 7) < 7 and ((pawns >> (t + 9)) & 1):
                srcs.append(t + 9)
        cp = sq_l[t]
        cap16 = cp << 16
        for f in srcs:
            if pins is not None and f in pins and not ((pins[f] >> t) & 1):
                continue
            if (f & 56) == promo_rank:
                base_mv = f | (t << 6) | b12 | cap16
                for pr in (1, 2, 3, 4):
                    ap(base_mv | (pr << 20))
            else:
                ap(f | (t << 6) | b12 | cap16)
    # en passant (verified with make/test)
    ep_s = ep
    if ep_s >= 0:
        ep_cp = ob << 16
        if sd == WHITE:
            for f in (ep_s - 9, ep_s - 7):
                if f >= 0 and ((pawns >> f) & 1) and abs((f & 7) - (ep_s & 7)) == 1:
                    mv = f | (ep_s << 6) | b12 | ep_cp | sp1
                    if ep_legal(mv, base, ob):
                        ap(mv)
        else:
            for f in (ep_s + 7, ep_s + 9):
                if f <= 63 and ((pawns >> f) & 1) and abs((f & 7) - (ep_s & 7)) == 1:
                    mv = f | (ep_s << 6) | b12 | ep_cp | sp1
                    if ep_legal(mv, base, ob):
                        ap(mv)

    # ---- knights ----
    kn = b[base + 1]
    n12 = (base + 1) << 12
    while kn:
        lsb = kn & -kn
        s = bl(lsb) - 1
        kn ^= lsb
        att = KNIGHT_ATT[s] & ~our
        pinmask = pins.get(s) if pins else None
        m = att
        while m:
            l2 = m & -m
            t = bl(l2) - 1
            m ^= l2
            if pinmask is not None and not ((pinmask >> t) & 1):
                continue
            if in_check and not ((allowed >> t) & 1):
                continue
            cp = sq_l[t]
            if cp < 0:
                if captures_only:
                    continue
                cp = 15
            ap(s | (t << 6) | n12 | (cp << 16))

    # ---- sliders ----
    for off, dirs in ((2, BISHOP_DIRS), (3, ROOK_DIRS), (4, ALL_DIRS)):
        pcs = b[base + off]
        s12 = (base + off) << 12
        while pcs:
            lsb = pcs & -pcs
            s = bl(lsb) - 1
            pcs ^= lsb
            att = 0
            for d in dirs:
                mm = ray[(s << 3) | d] & occ
                if mm:
                    nb = bl(mm & -mm) - 1 if dpos[d] else bl(mm) - 1
                    att |= pref[((s << 3) | d) * 64 + nb]
                else:
                    att |= ray[(s << 3) | d]
            att &= ~our
            pinmask = pins.get(s) if pins else None
            m = att
            while m:
                l2 = m & -m
                t = bl(l2) - 1
                m ^= l2
                if pinmask is not None and not ((pinmask >> t) & 1):
                    continue
                if in_check and not ((allowed >> t) & 1):
                    continue
                cp = sq_l[t]
                if cp < 0:
                    if captures_only:
                        continue
                    cp = 15
                ap(s | (t << 6) | s12 | (cp << 16))

    return moves, in_check


# ---------------- draw detection ----------------
def insufficient():
    b = bb
    if b[WP] | b[BP] | b[WR] | b[BR] | b[WQ] | b[BQ]:
        return False
    wm = b[WN] | b[WB]
    bm = b[BN] | b[BB]
    if not wm and not bm:
        return True
    if wm and not bm:
        return (wm & (wm - 1)) == 0
    if bm and not wm:
        return (bm & (bm - 1)) == 0
    if (wm & (wm - 1)) == 0 and (bm & (bm - 1)) == 0:
        if (wm & b[WB]) and (bm & b[BB]):
            ws = (wm & -wm).bit_length() - 1
            bs = (bm & -bm).bit_length() - 1
            return ((ws >> 3) + (ws & 7)) % 2 == ((bs >> 3) + (bs & 7)) % 2
    return False


# ---------------- search ----------------
TT = {}
killers = [[0, 0] for _ in range(128)]
history = [0] * 4096
nodes = 0
deadline = 0.0
EXACT, LOWER, UPPER = 0, 1, 2


class SearchTimeout(Exception):
    pass


def order_moves(moves, tt_move, ply):
    k1, k2 = killers[ply]
    scored = []
    ap = scored.append
    pv = PIECE_VALUE
    hist = history
    for mv in moves:
        if mv == tt_move:
            sc = 3000000
        else:
            cp = (mv >> 16) & 15
            if cp != 15:
                sc = 2000000 + pv[cp] * 16 - pv[(mv >> 12) & 15]
            elif mv == k1:
                sc = 1000000
            elif mv == k2:
                sc = 900000
            else:
                sc = hist[(mv & 63) * 64 + ((mv >> 6) & 63)]
        ap((sc << 25) | mv)
    scored.sort(reverse=True)
    return scored


def negamax(alpha, beta, depth, ply):
    global nodes
    nodes += 1
    if nodes & 1023 == 0:
        if time.monotonic() > deadline:
            raise SearchTimeout()
        if nodes & 4095 == 0:
            poll_input()
    if halfmove >= 100 or hcount.get(hash, 0) >= 3 or insufficient():
        return 0
    entry = TT.get(hash)
    tt_move = 0
    if entry is not None:
        d, flag, score, bm = entry
        tt_move = bm
        if d >= depth:
            if score > MATE_THRESH:
                score -= ply
            elif score < -MATE_THRESH:
                score += ply
            if flag == EXACT:
                return score
            if flag == LOWER:
                if score >= beta:
                    return score
            elif score <= alpha:
                return score
    if depth <= 0:
        return qsearch(alpha, beta, ply, 12)
    base = 0 if side == WHITE else 6
    moves, in_check = gen_moves()
    if not moves:
        return -MATE + ply if in_check else 0
    # null move pruning
    if (not in_check) and depth >= 4 and (bb[base + 1] | bb[base + 2] | bb[base + 3] | bb[base + 4]):
        make_null()
        try:
            score = -negamax(-beta, -alpha, depth - 4, ply + 1)
        finally:
            unmake_null()
        if score >= beta:
            return score
    ordered = order_moves(moves, tt_move, ply)
    best = -INF
    best_move = 0
    alpha_orig = alpha
    for i, x in enumerate(ordered):
        mv = x & MOVE_MASK
        cp = (mv >> 16) & 15
        pr = (mv >> 20) & 7
        make_move(mv)
        try:
            if i == 0:
                score = -negamax(-beta, -alpha, depth - 1, ply + 1)
            else:
                d = depth - 1
                if depth >= 3 and i >= 4 and not in_check and cp == 15 and pr == 0:
                    if depth >= 6 and i >= 10:
                        d -= 2
                    else:
                        d -= 1
                score = -negamax(-alpha - 1, -alpha, d, ply + 1)
                if score > alpha:
                    if d < depth - 1:
                        score = -negamax(-alpha - 1, -alpha, depth - 1, ply + 1)
                    if alpha < score < beta:
                        score = -negamax(-beta, -alpha, depth - 1, ply + 1)
        finally:
            unmake_move(mv)
        if score > best:
            best = score
            best_move = mv
        if score > alpha:
            alpha = score
            if alpha >= beta:
                if cp == 15 and pr == 0:
                    k = killers[ply]
                    if k[0] != mv:
                        killers[ply] = [mv, k[0]]
                    history[(mv & 63) * 64 + ((mv >> 6) & 63)] += depth
                break
    if best > MATE_THRESH:
        s_store = best + ply
    elif best < -MATE_THRESH:
        s_store = best - ply
    else:
        s_store = best
    if best <= alpha_orig:
        flag = UPPER
    elif best >= beta:
        flag = LOWER
    else:
        flag = EXACT
    TT[hash] = (depth, flag, s_store, best_move)
    if len(TT) > 400000:
        TT.clear()
    return best


def qsearch(alpha, beta, ply, qrem):
    global nodes
    nodes += 1
    if nodes & 1023 == 0:
        if time.monotonic() > deadline:
            raise SearchTimeout()
        if nodes & 4095 == 0:
            poll_input()
    if halfmove >= 100 or hcount.get(hash, 0) >= 3 or insufficient():
        return 0
    stand = (eval_score if side == WHITE else -eval_score) + 10
    if qrem <= 0 or ply >= 40:
        return stand
    base = 0 if side == WHITE else 6
    ob = 6 - base
    b = bb
    bl = int.bit_length
    ksq_bit = b[base + 5]
    ksq = bl(ksq_bit & -ksq_bit) - 1
    occ = 0
    for i in range(12):
        occ |= b[i]
    if attacked(ksq, occ, ob):
        moves, _ = gen_moves()
        if not moves:
            return -MATE + ply
        best = -INF
        first = True
        for mv in moves:
            make_move(mv)
            try:
                if first:
                    first = False
                    score = -qsearch(-beta, -alpha, ply + 1, qrem - 1)
                else:
                    score = -qsearch(-alpha - 1, -alpha, ply + 1, qrem - 1)
                    if alpha < score < beta:
                        score = -qsearch(-beta, -alpha, ply + 1, qrem - 1)
            finally:
                unmake_move(mv)
            if score > best:
                best = score
            if score > alpha:
                alpha = score
            if alpha >= beta:
                return best
        return best
    if stand >= beta:
        return stand
    if stand > alpha:
        alpha = stand
    best = stand
    moves, _ = gen_moves(captures_only=True, known_not_in_check=True)
    if not moves:
        return best
    scored = []
    ap = scored.append
    pv = PIECE_VALUE
    for mv in moves:
        cp = (mv >> 16) & 15
        sc = pv[cp] * 16 - pv[(mv >> 12) & 15] if cp != 15 else 0
        ap((sc << 25) | mv)
    scored.sort(reverse=True)
    for x in scored:
        mv = x & MOVE_MASK
        cp = (mv >> 16) & 15
        if cp != 15 and stand + pv[cp] + 200 < alpha:
            continue
        make_move(mv)
        try:
            score = -qsearch(-beta, -alpha, ply + 1, qrem - 1)
        finally:
            unmake_move(mv)
        if score > best:
            best = score
        if score > alpha:
            alpha = score
        if alpha >= beta:
            return best
    return best


def root_search(alpha, beta, depth, moves, tt_move):
    score = -INF
    bm = 0
    alpha_orig = alpha
    ordered = order_moves(moves, tt_move, 0)
    for i, x in enumerate(ordered):
        mv = x & MOVE_MASK
        make_move(mv)
        try:
            if i == 0:
                s = -negamax(-beta, -alpha, depth - 1, 1)
            else:
                s = -negamax(-alpha - 1, -alpha, depth - 1, 1)
                if alpha < s < beta:
                    s = -negamax(-beta, -alpha, depth - 1, 1)
        finally:
            unmake_move(mv)
        if s > score:
            score = s
            bm = mv
        if s > alpha:
            alpha = s
    if score <= alpha_orig:
        return score, bm, -1
    if score >= beta:
        return score, bm, 1
    return score, bm, 0


def search_root(maxdepth, alloc):
    global deadline, nodes, last_depth
    deadline = time.monotonic() + alloc
    nodes = 0
    last_depth = 0
    moves, in_check = gen_moves()
    if not moves:
        return None, 0
    best_move = moves[0]
    best_score = 0
    entry = TT.get(hash)
    tt_move = entry[3] if entry else 0
    for depth in range(1, maxdepth + 1):
        try:
            if depth == 1:
                score, bm, flag = root_search(-INF, INF, depth, moves, tt_move)
            else:
                delta = 64
                alpha = best_score - delta
                beta = best_score + delta
                while True:
                    score, bm, flag = root_search(alpha, beta, depth, moves, tt_move)
                    if flag == 0:
                        break
                    if flag == 1:
                        alpha = score
                        beta = score + delta
                    else:
                        beta = score
                        alpha = score - delta
                    delta *= 2
                    if delta > 8192:
                        score, bm, flag = root_search(-INF, INF, depth, moves, tt_move)
                        break
            best_move = bm
            best_score = score
            tt_move = bm
            last_depth = depth
            if score > MATE_THRESH or score < -MATE_THRESH:
                break
        except SearchTimeout:
            break
        if time.monotonic() > deadline:
            break
    if best_move not in moves:
        best_move = moves[0]
    return best_move, best_score


# ---------------- UCI I/O ----------------
stdin_buf = b''
pending = []
quit_requested = False
eof = False


def send(s):
    sys.stdout.write(s + '\n')
    sys.stdout.flush()


def handle_input_line(line):
    global quit_requested
    cmd = line.decode(errors='replace').strip()
    if cmd == 'stop':
        raise SearchTimeout()
    if cmd == 'quit' or cmd.startswith('quit '):
        quit_requested = True
        raise SearchTimeout()
    if cmd:
        pending.append(cmd)


def poll_input():
    global stdin_buf, quit_requested, eof
    while True:
        i = stdin_buf.find(b'\n')
        if i < 0:
            break
        line = stdin_buf[:i]
        stdin_buf = stdin_buf[i + 1:]
        handle_input_line(line)
    r, _, _ = select.select([0], [], [], 0)
    if r:
        chunk = os.read(0, 4096)
        if not chunk:
            eof = True
            quit_requested = True
            raise SearchTimeout()
        stdin_buf += chunk
        while True:
            i = stdin_buf.find(b'\n')
            if i < 0:
                break
            line = stdin_buf[:i]
            stdin_buf = stdin_buf[i + 1:]
            handle_input_line(line)


def read_line_blocking():
    global stdin_buf, eof
    while True:
        if pending:
            return pending.pop(0)
        i = stdin_buf.find(b'\n')
        if i >= 0:
            line = stdin_buf[:i]
            stdin_buf = stdin_buf[i + 1:]
            return line.decode(errors='replace').strip()
        if eof:
            return None
        chunk = os.read(0, 4096)
        if not chunk:
            eof = True
            continue
        stdin_buf += chunk


def move_to_uci(mv):
    f = mv & 63
    t = (mv >> 6) & 63
    pr = (mv >> 20) & 7
    s = chr(97 + (f & 7)) + str((f >> 3) + 1) + chr(97 + (t & 7)) + str((t >> 3) + 1)
    if pr:
        s += 'nbrq'[pr - 1]
    return s


def apply_uci_move(mstr):
    f = (int(mstr[1]) - 1) * 8 + (ord(mstr[0]) - 97)
    t = (int(mstr[3]) - 1) * 8 + (ord(mstr[2]) - 97)
    pr = 0
    if len(mstr) > 4:
        pr = 'nbrq'.index(mstr[4]) + 1
    moves, _ = gen_moves()
    for mv in moves:
        if (mv & 63) == f and ((mv >> 6) & 63) == t and ((mv >> 20) & 7) == pr:
            make_move(mv)
            return True
    return False


def parse_position(args):
    if not args:
        return
    if args[0] == 'startpos':
        setup_fen('rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1')
        idx = 1
    elif args[0] == 'fen':
        fen_parts = []
        idx = 1
        while idx < len(args) and args[idx] != 'moves':
            fen_parts.append(args[idx])
            idx += 1
        setup_fen(' '.join(fen_parts))
    else:
        return
    if idx < len(args) and args[idx] == 'moves':
        for mstr in args[idx + 1:]:
            apply_uci_move(mstr)


def parse_go(args):
    limits = {}
    i = 0
    numeric = ('wtime', 'btime', 'winc', 'binc', 'movestogo', 'movetime', 'depth', 'nodes', 'mate')
    while i < len(args):
        a = args[i]
        if a in numeric:
            if i + 1 < len(args):
                try:
                    limits[a] = int(args[i + 1])
                except ValueError:
                    pass
                i += 2
                continue
        elif a in ('infinite', 'ponder'):
            limits[a] = True
            i += 1
            continue
        elif a == 'searchmoves':
            i += 1
            while i < len(args) and args[i] not in numeric and args[i] not in ('infinite', 'ponder'):
                i += 1
            continue
        i += 1
    return limits


def compute_limits(limits):
    if not limits:
        return None, 64  # bare "go": search until stop
    if 'movetime' in limits:
        n = limits['movetime']
        return max(0.01, (n - max(50, n // 10)) / 1000.0), 64
    if 'depth' in limits:
        return None, limits['depth']
    if 'infinite' in limits:
        return None, 64
    if side == WHITE:
        remaining = limits.get('wtime', 60000)
        inc = limits.get('winc', 0)
    else:
        remaining = limits.get('btime', 60000)
        inc = limits.get('binc', 0)
    mtg = limits.get('movestogo', 0)
    if remaining <= 0:
        return 0.001, 64
    if mtg and mtg > 0:
        alloc = remaining / mtg
    else:
        alloc = remaining / 20.0
    alloc += inc * 0.8
    alloc = min(alloc, remaining * 0.4)
    if remaining > 3000:
        alloc = min(alloc, remaining - 1500)
    else:
        alloc = min(alloc, remaining * 0.5)
    alloc = max(alloc, 0.03)
    return alloc / 1000.0, 64


def run_go(limits):
    global quit_requested
    alloc, maxdepth = compute_limits(limits)
    if alloc is None:
        alloc = 3600.0
    if max(history) > 65536:
        for i in range(4096):
            history[i] >>= 1
    for k in killers:
        k[0] = 0
        k[1] = 0
    bm, score = search_root(maxdepth, alloc)
    if bm is None:
        send('bestmove 0000')
    else:
        send('bestmove ' + move_to_uci(bm))
    if quit_requested or eof:
        sys.exit(0)


def main():
    while True:
        line = read_line_blocking()
        if line is None:
            break
        if not line:
            continue
        parts = line.split()
        if not parts:
            continue
        cmd = parts[0]
        if cmd == 'uci':
            send('id name Baccala 1.0')
            send('id author Mistral Vibe')
            send('uciok')
        elif cmd == 'isready':
            send('readyok')
        elif cmd == 'ucinewgame':
            TT.clear()
            for k in killers:
                k[0] = 0
                k[1] = 0
            history[:] = [0] * 4096
        elif cmd == 'position':
            parse_position(parts[1:])
        elif cmd == 'go':
            run_go(parse_go(parts[1:]))
        elif cmd == 'quit':
            break
        # stop / ponderhit / setoption / register / debug / unknown: ignore


# ---------------- perft (testing) ----------------
def perft(depth):
    if depth == 0:
        return 1
    moves, _ = gen_moves()
    if depth == 1:
        return len(moves)
    total = 0
    for mv in moves:
        make_move(mv)
        total += perft(depth - 1)
        unmake_move(mv)
    return total


if __name__ == '__main__':
    sys.setrecursionlimit(10000)
    main()
