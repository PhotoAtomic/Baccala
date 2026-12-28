import sys, time, random
sys.setrecursionlimit(10000)

# ---------------- Constants ----------------
WHITE = 0; BLACK = 1
MATE = 1000000
INF = 2000000
EP_FLAG = 1 << 22
CASTLE_FLAG = 1 << 23

KNIGHT_OFF = (-33, -31, -18, -14, 14, 18, 31, 33)
BISHOP_OFF = (-17, -15, 15, 17)
ROOK_OFF = (-16, 1, 16, -1)
KING_OFF = (-17, -16, -15, -1, 1, 15, 16, 17)
KQ_OFF = KING_OFF + BISHOP_OFF + ROOK_OFF

VALID_SQS = [sq for sq in range(128) if not (sq & 0x88)]
VALID_SET = set(VALID_SQS)

VAL = (0, 100, 320, 330, 500, 900, 0)
PHASE = (0, 0, 1, 1, 2, 4, 0)
PAWN_W = 4; PAWN_B = 1

# ---------------- Zobrist ----------------
_rng = random.Random(0xBACCABA)
ZP = [[_rng.getrandbits(64) for _ in range(128)] for _ in range(13)]
ZS = _rng.getrandbits(64)
ZC = [_rng.getrandbits(64) for _ in range(16)]
ZE = [_rng.getrandbits(64) for _ in range(8)]

def make_zkey(p, sq):
    return ZP[p + 6][sq]

# ---------------- PSTs (white's view, rank 0 = rank1) ----------------
_T_P = [
     0,  0,  0,  0,  0,  0,  0,  0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
     5,  5, 10, 25, 25, 10,  5,  5,
     0,  0,  0, 20, 20,  0,  0,  0,
     5, -5,-10,  0,  0,-10, -5,  5,
     5, 10, 10,-20,-20, 10, 10,  5,
     0,  0,  0,  0,  0,  0,  0,  0]
_T_N = [
   -50,-40,-30,-30,-30,-30,-40,-50,
   -40,-20,  0,  0,  0,  0,-20,-40,
   -30,  0, 10, 15, 15, 10,  0,-30,
   -30,  5, 15, 20, 20, 15,  5,-30,
   -30,  0, 15, 20, 20, 15,  0,-30,
   -30,  5, 10, 15, 15, 10,  5,-30,
   -40,-20,  0,  5,  5,  0,-20,-40,
   -50,-40,-30,-30,-30,-30,-40,-50]
_T_B = [
   -20,-10,-10,-10,-10,-10,-10,-20,
   -10,  0,  0,  0,  0,  0,  0,-10,
   -10,  0,  5, 10, 10,  5,  0,-10,
   -10,  5,  5, 10, 10,  5,  5,-10,
   -10,  0, 10, 10, 10, 10,  0,-10,
   -10, 10, 10, 10, 10, 10, 10,-10,
   -10,  5,  0,  0,  0,  0,  5,-10,
   -20,-10,-10,-10,-10,-10,-10,-20]
_T_R = [
     0,  0,  0,  0,  0,  0,  0,  0,
     5, 10, 10, 10, 10, 10, 10,  5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
     0,  0,  0,  5,  5,  0,  0,  0]
_T_Q = [
   -20,-10,-10, -5, -5,-10,-10,-20,
   -10,  0,  0,  0,  0,  0,  0,-10,
   -10,  0,  5,  5,  5,  5,  0,-10,
    -5,  0,  5,  5,  5,  5,  0, -5,
     0,  0,  5,  5,  5,  5,  0, -5,
   -10,  5,  5,  5,  5,  5,  0,-10,
   -10,  0,  5,  0,  0,  0,  0,-10,
   -20,-10,-10, -5, -5,-10,-10,-20]
_T_KM = [
   -30,-40,-40,-50,-50,-40,-40,-30,
   -30,-40,-40,-50,-50,-40,-40,-30,
   -30,-40,-40,-50,-50,-40,-40,-30,
   -30,-40,-40,-50,-50,-40,-40,-30,
   -20,-30,-30,-40,-40,-30,-30,-20,
   -10,-20,-20,-20,-20,-20,-20,-10,
    20, 20,  0,  0,  0,  0, 20, 20,
    20, 30, 10,  0,  0, 10, 30, 20]
_T_KE = [
   -50,-40,-30,-20,-20,-30,-40,-50,
   -30,-20,-10,  0,  0,-10,-20,-30,
   -30,-10, 20, 30, 30, 20,-10,-30,
   -30,-10, 30, 40, 40, 30,-10,-30,
   -30,-10, 30, 40, 40, 30,-10,-30,
   -30,-10, 20, 30, 30, 20,-10,-30,
   -30,-30,  0,  0,  0,  0,-30,-30,
   -50,-30,-30,-30,-30,-30,-30,-50]

def _expand(t):
    r = [0]*128
    for rank in range(8):
        for f in range(8):
            r[rank*16+f] = t[(7-rank)*8+f]
    return r

PST_P = _expand(_T_P); PST_N = _expand(_T_N); PST_B = _expand(_T_B)
PST_R = _expand(_T_R); PST_Q = _expand(_T_Q)
PST_KM = _expand(_T_KM); PST_KE = _expand(_T_KE)
PSTL = (None, PST_P, PST_N, PST_B, PST_R, PST_Q, None)

# ---------------- State ----------------
board = [0]*128
side = WHITE
castle = 15
ep = -1
halfmove = 0
kingsq = [4, 60]
key = 0
undo_stack = []
hist_keys = []
piece_list = []          # per side list of squares (maintained lazily? we keep simple)

RIGHT_DROP = [15]*128
RIGHT_DROP[4] = 15 & ~3
RIGHT_DROP[0] = 15 & ~2
RIGHT_DROP[7] = 15 & ~1
RIGHT_DROP[60] = 15 & ~12
RIGHT_DROP[56] = 15 & ~8
RIGHT_DROP[63] = 15 & ~4

# ---------------- TT ----------------
TT_BITS = 20
TT_SIZE = 1 << TT_BITS
tt = [None]*TT_SIZE
tt_mask = TT_SIZE - 1

MAXPLY = 100
killer_tab = [[0, 0] for _ in range(128)]
history = [[0]*128 for _ in range(13)]

nodes = 0
stop_time = 0.0
stop_nodes = 1 << 60
stopped = False

# ---------------- FEN ----------------
def set_fen(fen):
    global board, side, castle, ep, halfmove, key, kingsq, hist_keys, undo_stack
    board = [0]*128
    kingsq = [4, 60]
    side = WHITE
    castle = 0
    ep = -1
    halfmove = 0
    undo_stack.clear()
    hist_keys.clear()
    parts = fen.split()
    rows = parts[0].split('/')
    for i, row in enumerate(rows):
        rank = 7 - i
        f = 0
        for ch in row:
            sq = rank*16 + f
            if ch.isdigit():
                f += int(ch)
            else:
                low = 'pnbrqk'
                if ch in low:
                    p = -(low.index(ch) + 1)
                else:
                    up = 'PNBRQK'
                    p = up.index(ch) + 1
                board[sq] = p
                if p == 6: kingsq[0] = sq
                elif p == -6: kingsq[1] = sq
                f += 1
    if len(parts) > 1 and parts[1] == 'b':
        side = BLACK
    cs = parts[2] if len(parts) > 2 else '-'
    if 'K' in cs: castle |= 1
    if 'Q' in cs: castle |= 2
    if 'k' in cs: castle |= 4
    if 'q' in cs: castle |= 8
    if len(parts) > 3 and parts[3] != '-':
        f = ord(parts[3][0]) - ord('a')
        r = int(parts[3][1]) - 1
        ep = r*16 + f
    halfmove = int(parts[4]) if len(parts) > 4 else 0
    recompute_key()

def recompute_key():
    global key
    k = 0
    for sq in VALID_SQS:
        p = board[sq]
        if p:
            k ^= ZP[p+6][sq]
    if side == BLACK:
        k ^= ZS
    k ^= ZC[castle]
    if ep != -1:
        k ^= ZE[ep & 7]
    key = k & 0xFFFFFFFFFFFFFFFF

# ---------------- make / unmake ----------------
def make_move(m):
    global side, castle, ep, halfmove, key, root_best
    frm = m & 127
    to = (m >> 7) & 127
    promo = (m >> 14) & 15
    cap = (m >> 18) & 15
    old_castle = castle
    undo_stack.append((cap, old_castle, ep, halfmove, key))
    p = board[frm]
    np_ = p
    if m & EP_FLAG:
        cs = to - 16 if side == WHITE else to + 16
        board[cs] = 0
    elif cap:
        pass  # captured piece overwritten below
    if m & CASTLE_FLAG:
        if to > frm:
            rf, rt = frm + 3, to - 1
        else:
            rf, rt = frm - 2, to + 1
        rp = board[rf]
        board[rf] = 0
        board[rt] = rp
    if promo:
        np_ = promo if side == WHITE else -promo
        board[to] = np_
    else:
        board[to] = p
    board[frm] = 0
    if p == 6:
        kingsq[side] = to
    castle = old_castle & RIGHT_DROP[frm] & RIGHT_DROP[to]
    if (p == 1 or p == -1) and abs(frm - to) == 32 and not (m & (EP_FLAG | CASTLE_FLAG)):
        ep = (frm + to) // 2
    else:
        ep = -1
    if p == 1 or p == -1 or cap or (m & EP_FLAG):
        halfmove = 0
    else:
        halfmove += 1
    # zobrist
    k = key
    k ^= ZP[p+6][frm]
    k ^= ZP[np_+6][to]
    if m & EP_FLAG:
        cs = to - 16 if side == WHITE else to + 16
        cp = -1 if side == WHITE else 1
        k ^= ZP[cp+6][cs]
    elif cap:
        k ^= ZP[cap+6][to]
    k ^= ZS
    k ^= ZC[old_castle]
    k = (k ^ ZC[castle]) & 0xFFFFFFFFFFFFFFFF
    key = k
    side ^= 1
    hist_keys.append(key)

def unmake_move(m):
    global side, castle, ep, halfmove, key
    frm = m & 127
    to = (m >> 7) & 127
    promo = (m >> 14) & 15
    cap = (m >> 18) & 15
    cap0, castle0, ep0, hm0, key0 = undo_stack.pop()
    side ^= 1
    p = board[to]
    board[to] = 0
    if cap0:
        board[to] = cap0
    elif m & EP_FLAG:
        cs = to - 16 if side == WHITE else to + 16
        board[cs] = -1 if side == WHITE else 1
    if m & CASTLE_FLAG:
        if to > frm:
            rf, rt = frm + 3, to - 1
        else:
            rf, rt = frm - 2, to + 1
        board[rf] = board[rt]
        board[rt] = 0
    board[frm] = p
    if p == 6:
        kingsq[side] = frm
    castle = castle0
    ep = ep0
    halfmove = hm0
    key = key0
    hist_keys.pop()

# ---------------- attacks ----------------
def attacked(sq, by):
    b = board
    # pawns
    if by == WHITE:
        if not ((sq - 15) & 0x88) and 0 <= sq - 15 < 128 and b[sq - 15] == 1: return True
        if not ((sq - 17) & 0x88) and 0 <= sq - 17 < 128 and b[sq - 17] == 1: return True
    else:
        if not ((sq + 15) & 0x88) and 0 <= sq + 15 < 128 and b[sq + 15] == -1: return True
        if not ((sq + 17) & 0x88) and 0 <= sq + 17 < 128 and b[sq + 17] == -1: return True
    # knights
    kn = -2 if by == BLACK else 2
    for off in KNIGHT_OFF:
        t = sq + off
        if not (t & 0x88) and 0 <= t < 128 and b[t] == kn:
            return True
    # king
    kg = -6 if by == BLACK else 6
    for off in KING_OFF:
        t = sq + off
        if not (t & 0x88) and 0 <= t < 128 and b[t] == kg:
            return True
    # bishops/queens
    bq = -3 if by == BLACK else 3
    qq = -5 if by == BLACK else 5
    for off in BISHOP_OFF:
        t = sq + off
        while 0 <= t < 128 and not (t & 0x88):
            p = b[t]
            if p:
                if (p == bq or p == qq):
                    return True
                break
            t += off
    # rooks/queens
    rq = -4 if by == BLACK else 4
    for off in ROOK_OFF:
        t = sq + off
        while 0 <= t < 128 and not (t & 0x88):
            p = b[t]
            if p:
                if (p == rq or p == qq):
                    return True
                break
            t += off
    return False

# ---------------- move generation ----------------
def gen_moves(cap_only=False):
    b = board
    moves = []
    us = side
    # pawns
    for sq in VALID_SQS:
        p = b[sq]
        if side == WHITE:
            if p != 1: continue
            t = sq + 16
            if not (t & 0x88) and t < 128 and b[t] == 0:
                if not cap_only:
                    if t > 111:
                        for pr in (5, 4, 3, 2):
                            moves.append(sq | (t << 7) | (pr << 14))
                    else:
                        moves.append(sq | (t << 7))
                        if sq >= 96 and b[sq - 32] == 0:
                            moves.append(sq | ((sq - 32) << 7))
            for off in (15, 17):
                t = sq + off
                if not (t & 0x88) and t < 128 and abs(t - sq) == 17:
                    tp = b[t]
                    if tp and tp < 0:
                        if t >= 112:
                            for pr in (5, 4, 3, 2):
                                moves.append(sq | (t << 7) | (pr << 14) | (abs(tp) << 18))
                        else:
                            moves.append(sq | (t << 7) | (abs(tp) << 18))
        else:
            if p != -1: continue
            t = sq - 16
            if not (t & 0x88) and t >= 0 and b[t] == 0:
                if not cap_only:
                    if t < 16:
                        for pr in (5, 4, 3, 2):
                            moves.append(sq | (t << 7) | (pr << 14))
                    else:
                        moves.append(sq | (t << 7))
                        if sq <= 31 and b[sq + 32] == 0:
                            moves.append(sq | ((sq + 32) << 7))
            for off in (-15, -17):
                t = sq + off
                if not (t & 0x88) and t >= 0 and abs(t - sq) == 17:
                    tp = b[t]
                    if tp and tp > 0:
                        if t < 16:
                            for pr in (5, 4, 3, 2):
                                moves.append(sq | (t << 7) | (pr << 14) | (abs(tp) << 18))
                        else:
                            moves.append(sq | (t << 7) | (abs(tp) << 18))

    # knights
    kn = 2 if us == WHITE else -2
    for sq in VALID_SQS:
        if b[sq] != kn: continue
        for off in KNIGHT_OFF:
            t = sq + off
            if not (t & 0x88) and 0 <= t < 128:
                tp = b[t]
                if tp == 0:
                    if not cap_only:
                        moves.append(sq | (t << 7))
                elif (tp > 0) != (us == WHITE):
                    moves.append(sq | (t << 7) | (abs(tp) << 18))
    # sliders
    specs = ((BISHOP_OFF, 3 if us == WHITE else -3),
             (ROOK_OFF, 4 if us == WHITE else -4),
             (KQ_OFF, 5 if us == WHITE else -5))
    for offs, piece in specs:
        for sq in VALID_SQS:
            if b[sq] != piece: continue
            for off in offs:
                t = sq + off
                while 0 <= t < 128 and not (t & 0x88):
                    tp = b[t]
                    if tp == 0:
                        if not cap_only:
                            moves.append(sq | (t << 7))
                    else:
                        if (tp > 0) != (us == WHITE):
                            moves.append(sq | (t << 7) | (abs(tp) << 18))
                        break
                    t += off
    # castling
    if not cap_only:
        if us == WHITE:
            if (castle & 1) and b[5] == 0 and b[6] == 0 and \
               not attacked(4, BLACK) and not attacked(5, BLACK) and not attacked(6, BLACK):
                moves.append(4 | (6 << 7) | CASTLE_FLAG)
            if (castle & 2) and b[3] == 0 and b[2] == 0 and b[1] == 0 and \
               not attacked(4, BLACK) and not attacked(3, BLACK) and not attacked(2, BLACK):
                moves.append(4 | (2 << 7) | CASTLE_FLAG)
        else:
            if (castle & 4) and b[61] == 0 and b[62] == 0 and \
               not attacked(60, WHITE) and not attacked(61, WHITE) and not attacked(62, WHITE):
                moves.append(60 | (62 << 7) | CASTLE_FLAG)
            if (castle & 8) and b[59] == 0 and b[58] == 0 and b[57] == 0 and \
               not attacked(60, WHITE) and not attacked(59, WHITE) and not attacked(58, WHITE):
                moves.append(60 | (58 << 7) | CASTLE_FLAG)
    return moves


def in_check():
    return attacked(kingsq[side], side ^ 1)

def gen_legal():
    res = []
    for m in gen_moves():
        make_move(m)
        if not attacked(kingsq[side ^ 1], side):
            res.append(m)
        unmake_move(m)
    return res

# ---------------- eval ----------------
def evaluate():
    b = board
    mg = 0
    eg = 0
    phase = 0
    wp = wb = wr = 0
    # simple pass
    for sq in VALID_SQS:
        p = b[sq]
        if p:
            ap = p if p > 0 else -p
            phase += PHASE[ap]
    endgame = phase <= 6
    pst = PSTL
    k_mg = PST_KM if endgame else PST_KE
    for sq in VALID_SQS:
        p = b[sq]
        if p:
            if p > 0:
                v = VAL[p] + pst[p][sq]
                if p == 6: v = VAL[p] + k_mg[sq]
                mg += v; eg += v
            else:
                a = -p
                v = VAL[a] + pst[a][119 - sq]
                if a == 6: v = VAL[a] + k_mg[119 - sq]
                mg -= v; eg -= v
    sc = (mg*192 + eg*192)//256 if phase > 0 else mg
    return sc if side == WHITE else -sc

# ---------------- search ----------------
def check_time():
    global stopped
    if stopped:
        return True
    if nodes & 2047 == 0:
        if time.perf_counter() > stop_time:
            stopped = True
            return True
        if nodes > stop_nodes:
            stopped = True
            return True
    return False

def is_rep():
    n = len(hist_keys)
    lim = n - halfmove - 1
    if lim < 0: lim = 0
    k = key
    cnt = 0
    for i in range(n - 2, lim - 1, -2):
        if hist_keys[i] == k:
            cnt += 1
            if cnt >= 2:
                return True
    return False

def qsearch(alpha, beta, ply):
    global nodes
    nodes += 1
    if check_time():
        return alpha
    stand = evaluate()
    if stand >= beta:
        return beta
    if stand > alpha:
        alpha = stand
    if ply > 40:
        return alpha
    moves = gen_moves(cap_only=True)
    moves.sort(key=lambda m: VAL[(m >> 18) & 15] - VAL[(m >> 14) & 15]//10, reverse=True)
    for m in moves:
        make_move(m)
        if attacked(kingsq[side ^ 1], side):
            unmake_move(m)
            continue
        sc = -qsearch(-beta, -alpha, ply + 1)
        unmake_move(m)
        if sc >= beta:
            return beta
        if sc > alpha:
            alpha = sc
    return alpha

def search(depth, alpha, beta, ply):
    global nodes
    nodes += 1
    if check_time():
        return alpha
    in_check_now = in_check()
    if in_check_now:
        depth += 1
    if depth <= 0:
        return qsearch(alpha, beta, ply)
    alpha0 = alpha
    # TT probe
    idx = key & tt_mask
    e = tt[idx]
    if e is not None and (not isinstance(e, tuple) or len(e) != 5):
        e = None
    tt_move = 0
    if e is not None and e[0] == key:
        ttd, ttscore, ttflag, ttm = e[1], e[2], e[3], e[4]
        tt_move = ttm
        if ply == 0 or ttd >= depth:
            if ttflag == 0:
                return ttscore
            elif ttflag == 1 and ttscore >= beta:
                return ttscore
            elif ttflag == 2 and ttscore <= alpha:
                return ttscore
    else:
        tt_move = 0
    moves = gen_moves()
    # move ordering
    scored = []
    for m in moves:
        cap = (m >> 18) & 15
        pr = (m >> 14) & 15
        if m == tt_move:
            s = 10000000
        elif cap:
            s = 1000000 + VAL[cap]*10 - VAL[(m >> 14) & 15]
        elif pr:
            s = 900000 + VAL[pr]
        elif m in killer_tab[ply]:
            s = 800000
        else:
            s = history[side][m & 127]
        scored.append((s, m))
    scored.sort(key=lambda x: -x[0])
    best = -INF
    best_move = 0
    legal = 0
    for s, m in scored:
        make_move(m)
        if attacked(kingsq[side ^ 1], side):
            unmake_move(m)
            continue
        legal += 1
        ext = 0
        if legal == 1:
            ext = 1  # check extension for first legal? keep simple: no
        if legal == 1:
            nd = depth
        else:
            nd = depth - 1
        sc = -search(nd, -beta, -alpha, ply + 1)
        unmake_move(m)
        if stopped:
            return alpha
        if sc > best:
            best = sc
            best_move = m
            if sc > alpha:
                alpha = sc
                if sc >= beta:
                    # store
                    tt[idx] = (key, depth, best, 1, best_move)
                    history[side][m & 127] += nd*nd
                    if killer_tab[ply][0] != m:
                        killer_tab[ply][1] = killer_tab[ply][0]
                        killer_tab[ply][0] = m
                    break
    if legal == 0:
        if in_check_now:
            return -MATE + ply
        else:
            return 0
    # store TT
    flag = 0 if best > alpha0 else (2 if best <= alpha0 else 1)
    if best >= beta:
        flag = 1
    elif best <= alpha0:
        flag = 2
    else:
        flag = 0
    if e is None or e[0] != key or e[1] <= depth:
        tt[idx] = (key, depth, best, flag, best_move)
    return best

def iterative_search(max_depth):
    global best_move_global
    best_move_global = None
    order = []
    total = 0
    d = 1
    # quick check legal moves exist
    moves = gen_legal()
    if not moves:
        return None
    best_move_global = moves[0]
    while d <= max_depth:
        alpha = -INF
        beta = INF
        # simple aspiration: full window for small depth
        sc = search(d, -INF, INF, 0)
        if stopped:
            break
        # find best move again via re-search? search returns score only; store best root move
        global root_best
        best_move_global = root_best
        d += 1
    return best_move_global

root_best = None

def search_root(depth):
    global root_best, nodes, stopped
    alpha = -INF
    beta = INF
    best = -INF
    best_m = None
    moves = gen_legal()
    # order root moves by previous best
    if root_best is not None and root_best in moves:
        moves.remove(root_best)
        moves.insert(0, root_best)
    for m in moves:
        make_move(m)
        if attacked(kingsq[side ^ 1], side):
            unmake_move(m)
            continue
        sc = -search(depth - 1, -INF, -alpha, 1)
        unmake_move(m)
        if stopped:
            break
        if sc > best:
            best = sc
            best_m = m
            if sc > alpha:
                alpha = sc
    root_best = best_m
    return best, best_m

# ---------------- UCI ----------------
def parse_move_str(s, legal):
    for m in legal:
        frm = m & 127
        to = (m >> 7) & 127
        promo = (m >> 14) & 15
        ms = chr(97 + (frm & 7)) + str(1 + (frm >> 4)) + chr(97 + (to & 7)) + str(1 + (to >> 4))
        if promo:
            ms += 'nbrq'[promo - 2]
        if s == ms:
            return m
    return None

def uci_loop(inp, outp):
    global stop_time, stop_nodes, stopped, root_best, nodes
    set_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
    while True:
        line = inp.readline()
        if not line:
            break
        parts = line.split()
        if not parts:
            continue
        cmd = parts[0]
        if cmd == "uci":
            outp.write("id name Baccala\nuciok\n")
            outp.flush()
        elif cmd == "isready":
            outp.write("readyok\n")
            outp.flush()
        elif cmd == "ucinewgame":
            set_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
            root_best = None
            nodes = 0
        elif cmd == "position":
            i = 1
            if parts[i] == "startpos":
                set_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
                i += 1
            elif parts[i] == "fen":
                fen = " ".join(parts[i+1:i+7])
                # count tokens until known end
                cnt = i + 1
                while cnt < len(parts) and parts[cnt] not in ("moves",):
                    cnt += 1
                fen = " ".join(parts[i+1:cnt])
                set_fen(fen)
                i = cnt
            else:
                i = 1
            if i < len(parts) and parts[i] == "moves":
                for ms in parts[i+1:]:
                    legal = gen_legal()
                    m = parse_move_str(ms, legal)
                    if m is not None:
                        make_move(m)
        elif cmd == "go":
            stopped = False
            root_best = None
            nodes = 0
            i = 1
            movetime = None
            depth = None
            wtime = btime = winc = binc = None
            infinite = False
            while i < len(parts):
                if parts[i] == "movetime":
                    movetime = int(parts[i+1]); i += 2
                elif parts[i] == "depth":
                    depth = int(parts[i+1]); i += 2
                elif parts[i] == "wtime":
                    wtime = int(parts[i+1]); i += 2
                elif parts[i] == "btime":
                    btime = int(parts[i+1]); i += 2
                elif parts[i] == "winc":
                    winc = int(parts[i+1]); i += 2
                elif parts[i] == "binc":
                    binc = int(parts[i+1]); i += 2
                elif parts[i] == "infinite":
                    infinite = True; i += 1
                elif parts[i] == "movestogo":
                    i += 2
                elif parts[i] == "perpetual":
                    i += 1
                else:
                    i += 1
            if depth is not None:
                stop_nodes = 1 << 60
                stop_time = time.perf_counter() + 300
                sc, bm = search_root(depth)
                if infinite:
                    pass
                outp.write("bestmove " + move_to_uci(bm) + "\n")
                outp.flush()
            elif movetime is not None:
                stop_time = time.perf_counter() + movetime/1000.0 * 0.9 + 0.02
                stop_nodes = 1 << 60
                bm = do_search_with_time()
                outp.write("bestmove " + move_to_uci(bm) + "\n")
                outp.flush()
            elif infinite:
                stop_time = time.perf_counter() + 3600
                stop_nodes = 1 << 60
                threading.Thread(target=bg_search, daemon=True).start()
            else:
                # time control
                if side == WHITE:
                    t = wtime; inc = winc or 0
                else:
                    t = btime; inc = binc or 0
                if t is None:
                    t = 60000; inc = 0
                alloc = t * 0.45 + inc * 0.6
                alloc = min(alloc, t * 0.8)
                alloc = max(alloc, 30)
                stop_time = time.perf_counter() + alloc/1000.0
                stop_nodes = 1 << 60
                bm = do_search_with_time()
                outp.write("bestmove " + move_to_uci(bm) + "\n")
                outp.flush()
        elif cmd == "stop":
            stopped = True
        elif cmd == "quit":
            break

bg_stop = False

def bg_search():
    global root_best, stopped
    stopped = False
    d = 1
    while not stopped:
        sc, bm = search_root(d)
        if stopped:
            break
        d += 1
        if d > 60:
            break

def do_search_with_time():
    global root_best, stopped
    stopped = False
    d = 1
    sc, bm = search_root(1)
    while not stopped:
        sc2, bm2 = search_root(d + 1)
        if stopped:
            break
        d += 1
        if d > 60:
            break
        if bm2:
            sc, bm = sc2, bm2
    return bm

def move_to_uci(m):
    frm = m & 127
    to = (m >> 7) & 127
    promo = (m >> 14) & 15
    s = chr(97 + (frm & 7)) + str(1 + (frm >> 4)) + chr(97 + (to & 7)) + str(1 + (to >> 4))
    if promo:
        s += 'nbrq'[promo - 2]
    return s

if __name__ == "__main__":
    uci_loop(sys.stdin, sys.stdout)