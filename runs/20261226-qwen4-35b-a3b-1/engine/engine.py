import sys, time, random, threading
from queue import Queue, Empty

MATE = 1000000
INF = 100000000
WHITE = 1
BLACK = -1
PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING = 1, 2, 3, 4, 5, 6
VAL = [0, 100, 320, 330, 500, 900, 0]
PROMO_CH = {2: 'n', 3: 'b', 4: 'r', 5: 'q'}

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
CH2P = {'P': PAWN, 'N': KNIGHT, 'B': BISHOP, 'R': ROOK, 'Q': QUEEN, 'K': KING,
        'p': -PAWN, 'n': -KNIGHT, 'b': -BISHOP, 'r': -ROOK, 'q': -QUEEN, 'k': -KING}

# piece-square tables indexed by 0x88 square, oriented for white (rank idx 0 = rank8)
def _mk_pst(tab):
    t = [0] * 128
    for r in range(8):
        for f in range(8):
            t[r * 16 + f] = tab[(7 - r) * 8 + f]
    return t

_PST_P = _mk_pst([
     0,  0,  0,  0,  0,  0,  0,  0,
    70, 70, 70, 70, 70, 70, 70, 70,
    25, 30, 45, 50, 50, 45, 30, 25,
    12, 15, 25, 35, 35, 25, 15, 12,
     5, 10, 15, 25, 25, 15, 10,  5,
     3,  3,  5, 10, 10,  5,  3,  3,
     3,  3,  3, -8, -8,  3,  3,  3,
     0,  0,  0,  0,  0,  0,  0,  0])
_PST_N = _mk_pst([
   -55,-35,-25,-20,-20,-25,-35,-55,
   -40,-20,  0,  2,  2,  0,-20,-40,
   -28,  0, 12, 18, 18, 12,  0,-28,
   -25,  5, 18, 22, 22, 18,  5,-25,
   -25,  5, 18, 22, 22, 18,  5,-25,
   -28,  0, 12, 18, 18, 12,  0,-28,
   -40,-20,  0,  2,  2,  0,-20,-40,
   -55,-35,-25,-20,-20,-25,-35,-55])
_PST_B = _mk_pst([
   -18, -8, -8, -8, -8, -8, -8,-18,
   -10,  0,  2,  2,  2,  2,  0,-10,
    -8,  4,  8,  8,  8,  8,  4, -8,
    -8,  4,  8, 10, 10,  8,  4, -8,
    -8,  4,  8, 10, 10,  8,  4, -8,
    -8,  4,  8,  8,  8,  8,  4, -8,
   -10,  2,  2,  4,  4,  2,  2,-10,
   -18, -8,-18,-18,-18,-18, -8,-18])
_PST_R = _mk_pst([
     2,  4,  6,  8,  8,  6,  4,  2,
     4,  6,  8, 10, 10,  8,  6,  4,
     0,  0,  0,  2,  2,  0,  0,  0,
     0,  0,  0,  2,  2,  0,  0,  0,
    -2,  0,  0,  2,  2,  0,  0, -2,
    -2,  0,  0,  2,  2,  0,  0, -2,
    -2,  0,  0,  2,  2,  0,  0, -2,
     4,  6,  8, 10, 10,  8,  6,  4])
_PST_Q = _mk_pst([
   -10, -6, -6, -4, -4, -6, -6,-10,
    -6,  0,  2,  0,  0,  2,  0, -6,
    -6,  2,  4,  4,  4,  4,  2, -6,
    -4,  0,  4,  6,  6,  4,  0, -4,
    -4,  0,  4,  6,  6,  4,  0, -4,
    -6,  2,  4,  4,  4,  4,  2, -6,
    -6,  0,  2,  0,  0,  0,  0, -6,
   -10, -6, -6, -4, -4, -6, -6,-10])
_PST_KM = _mk_pst([
    30, 40, 40, 45, 45, 40, 40, 30,
    32, 42, 42, 48, 48, 42, 42, 32,
    25, 32, 36, 40, 40, 36, 32, 25,
    20, 28, 32, 36, 36, 32, 28, 20,
    12, 18, 22, 26, 26, 22, 18, 12,
     4, 10, 12, 16, 16, 12, 10,  4,
    -8,  0,  4,  8,  8,  4,  0, -8,
   -30,   0,  0,  4,  4,  0,  0,-30])
_PST_KE = _mk_pst([
   -60,-50,-40,-30,-30,-40,-50,-60,
   -45,-35,-25,-15,-15,-25,-35,-45,
   -35,-25,-10,  5,  5,-10,-25,-35,
   -25,-15,  5, 20, 20,  5,-15,-25,
   -20, -8,  8, 20, 20,  8, -8,-20,
   -12,  0, 12, 18, 18, 12,  0,-12,
    12, 18, 25, 30, 30, 25, 18, 12,
   -30,  0,  0, 10, 10,  0,  0,-30])

PST = [None, _PST_P, _PST_N, _PST_B, _PST_R, _PST_Q, _PST_KM, _PST_KE]

# mirrored tables for black pieces: index by 0x88 sq, use sq^112 view
PST_MIRROR = [None] * 7
for i in range(1, 7):
    PST_MIRROR[i] = [PST[i][s ^ 112] for s in range(128)]

_r = random.Random(987654321)
ZP = [[_r.getrandbits(64) for _ in range(128)] for _ in range(13)]
ZE = [_r.getrandbits(64) for _ in range(8)]
ZC = [_r.getrandbits(64) for _ in range(16)]
ZS = _r.getrandbits(64)
ZHALF = _r.getrandbits(64)

def pkey(p):
    return p + 6

def now_ns():
    return time.time_ns()

CMASK = [15] * 128
CMASK[0] = 15 & ~2    # a1 clears WQ
CMASK[7] = 15 & ~1    # h1 clears WK
CMASK[112] = 15 & ~8  # a8 clears BQ
CMASK[119] = 15 & ~4  # h8 clears BK
CMASK[4] = 15 & ~3    # e1
CMASK[116] = 15 & ~12 # e8

KOFF = [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]
DIAG_OFF = [(-1,-1),(-1,1),(1,-1),(1,1)]
ORTH_OFF = [(-1,0),(1,0),(0,-1),(0,1)]
NOFF = [(-2,-1),(-2,1),(2,-1),(2,1),(-1,-2),(-1,2),(1,-2),(1,2)]

# ---------------- global state ----------------
board = [0] * 128
game_history = []
side = WHITE
castle = 15
ep_sq = -1
half = 0
fullmove = 1
key = 0
king_sq = {WHITE: 116, BLACK: 4}
key_history = []
end_game_tables = []

def reset_state():
    global history_tab, killers, nodes, stop_flag, abort
    parse_fen(START_FEN)
    key_history.clear()
    key_history.append(key)
    game_history.clear()
    history_tab = [0] * (128 * 128)
    killers = [[0, 0] for _ in range(256)]
    nodes = 0
    stop_flag = False
    abort = False
    tt.clear()

history_tab = [0] * (128 * 128)
killers = [[0, 0] for _ in range(256)]
nodes = 0
stop_flag = False
abort = False

def is_repetition():
    # current position appeared before within the fifty-move window
    if not key_history:
        return False
    start = len(key_history) - half - 1
    if start < 0:
        start = 0
    for i in range(start, len(key_history) - 1):
        if key_history[i] == key:
            return True
    return False

def recompute_key():
    global key
    k = 0
    for sq in range(128):
        if sq & 0x88:
            continue
        p = board[sq]
        if p:
            k ^= ZP[pkey(p)][sq]
    k ^= ZC[castle]
    if ep_sq >= 0:
        k ^= ZE[ep_sq & 7]
    if side == BLACK:
        k ^= ZS
    key = k

def parse_fen(fen):
    global board, side, castle, ep_sq, half, king_sq, fullmove
    board = [0] * 128
    parts = fen.split()
    rows = parts[0].split('/')
    for i, row in enumerate(rows):
        ridx = 7 - i
        f = 0
        for ch in row:
            if ch.isdigit():
                f += int(ch)
            else:
                p = CH2P[ch]
                sq = ridx * 16 + f
                board[sq] = p
                if abs(p) == KING:
                    if p > 0:
                        king_sq[WHITE] = sq
                    else:
                        king_sq[BLACK] = sq
                f += 1
    side = WHITE if parts[1] == 'w' else BLACK
    castle = 0
    if 'K' in parts[2]: castle |= 1
    if 'Q' in parts[2]: castle |= 2
    if 'k' in parts[2]: castle |= 4
    if 'q' in parts[2]: castle |= 8
    ep_sq = -1
    if len(parts) > 3 and parts[3] != '-':
        ep_sq = (int(parts[3][1]) - 1) * 16 + (ord(parts[3][0]) - 97)
    half = int(parts[4]) if len(parts) > 4 else 0
    fullmove = int(parts[5]) if len(parts) > 5 else 1
    recompute_key()

# ---------------- attack ----------------
def is_attacked(sq, byside):
    r = sq >> 4; f = sq & 7
    pr = -1 if byside == WHITE else 1
    for df in (-1, 1):
        nr, nc = r + pr, f + df
        if 0 <= nr < 8 and 0 <= nc < 8:
            if board[nr * 16 + nc] == byside * PAWN:
                return True
    for dr, dc in NOFF:
        nr, nc = r + dr, f + dc
        if 0 <= nr < 8 and 0 <= nc < 8:
            if board[nr * 16 + nc] == byside * KNIGHT:
                return True
    for dr, dc in KOFF:
        nr, nc = r + dr, f + dc
        if 0 <= nr < 8 and 0 <= nc < 8:
            if board[nr * 16 + nc] == byside * KING:
                return True
    for dr, dc in DIAG_OFF:
        nr, nc = r + dr, f + dc
        while 0 <= nr < 8 and 0 <= nc < 8:
            p = board[nr * 16 + nc]
            if p:
                if p == byside * BISHOP or p == byside * QUEEN:
                    return True
                break
            nr += dr; nc += dc
    for dr, dc in ORTH_OFF:
        nr, nc = r + dr, f + dc
        while 0 <= nr < 8 and 0 <= nc < 8:
            p = board[nr * 16 + nc]
            if p:
                if p == byside * ROOK or p == byside * QUEEN:
                    return True
                break
            nr += dr; nc += dc
    return False

# ---------------- move generation ----------------
def gen_legal_moves():
    moves = []
    us = side
    for sq in range(128):
        if sq & 0x88:
            continue
        p = board[sq]
        if not p or (p > 0) != (us > 0):
            continue
        r = sq >> 4; f = sq & 7
        ap = p if p > 0 else -p
        if ap == PAWN:
            dirn = 1 if us == WHITE else -1
            nr = r + dirn
            promo_r = 7 if us == WHITE else 0
            if board[nr * 16 + f] == 0:
                if nr == promo_r:
                    for pr in (QUEEN, ROOK, BISHOP, KNIGHT):
                        moves.append((sq, nr * 16 + f, pr, 0))
                else:
                    moves.append((sq, nr * 16 + f, 0, 0))
                    if r == (1 if us == WHITE else 6) and board[(r + 2 * dirn) * 16 + f] == 0:
                        moves.append((sq, (r + 2 * dirn) * 16 + f, 0, 2))
            for df in (-1, 1):
                nf = f + df
                if 0 <= nf < 8:
                    nsq = nr * 16 + nf
                    tp = board[nsq]
                    if tp and (tp > 0) != (us > 0):
                        if nr == promo_r:
                            for pr in (QUEEN, ROOK, BISHOP, KNIGHT):
                                moves.append((sq, nsq, pr, 0))
                        else:
                            moves.append((sq, nsq, 0, 0))
                    elif ep_sq >= 0 and nsq == ep_sq:
                        moves.append((sq, nsq, 0, 1))
        elif ap == KNIGHT or ap == KING:
            offs = NOFF if ap == KNIGHT else KOFF
            for dr, dc in offs:
                nr, nc = r + dr, f + dc
                if 0 <= nr < 8 and 0 <= nc < 8:
                    nsq = nr * 16 + nc
                    tp = board[nsq]
                    if tp == 0 or (tp > 0) != (us > 0):
                        moves.append((sq, nsq, 0, 0))
            if ap == KING:
                if us == WHITE and sq == 4:
                    if (castle & 1) and board[5] == 0 and board[6] == 0 and board[7] == ROOK \
                       and not is_attacked(4, BLACK) and not is_attacked(5, BLACK) and not is_attacked(6, BLACK):
                        moves.append((4, 6, 0, 3))
                    if (castle & 2) and board[3] == 0 and board[2] == 0 and board[1] == 0 and board[0] == ROOK \
                       and not is_attacked(4, BLACK) and not is_attacked(3, BLACK) and not is_attacked(2, BLACK):
                        moves.append((4, 2, 0, 3))
                elif us == BLACK and sq == 116:
                    if (castle & 4) and board[117] == 0 and board[118] == 0 and board[119] == -ROOK \
                       and not is_attacked(116, WHITE) and not is_attacked(117, WHITE) and not is_attacked(118, WHITE):
                        moves.append((116, 118, 0, 3))
                    if (castle & 8) and board[115] == 0 and board[114] == 0 and board[113] == 0 and board[112] == -ROOK \
                       and not is_attacked(116, WHITE) and not is_attacked(115, WHITE) and not is_attacked(114, WHITE):
                        moves.append((116, 114, 0, 3))
                # (black king is on row 7 = sq 112..119; white king on row 0 = sq 0..7)
        else:
            offs = []
            if ap == BISHOP or ap == QUEEN:
                offs += DIAG_OFF
            if ap == ROOK or ap == QUEEN:
                offs += ORTH_OFF
            for dr, dc in offs:
                nr, nc = r + dr, f + dc
                while 0 <= nr < 8 and 0 <= nc < 8:
                    nsq = nr * 16 + nc
                    tp = board[nsq]
                    if tp == 0:
                        moves.append((sq, nsq, 0, 0))
                    else:
                        if (tp > 0) != (us > 0):
                            moves.append((sq, nsq, 0, 0))
                        break
                    nr += dr; nc += dc
    return moves

def encode(frm, to, promo, flag):
    return frm | (to << 8) | (promo << 16) | (flag << 20)

def decode(m):
    return (m & 0xFF, (m >> 8) & 0xFF, (m >> 16) & 7, (m >> 20) & 3)

# ---------------- make / unmake ----------------
undo_stack = []

def make(m):
    global side, castle, ep_sq, half, fullmove, key
    frm, to, promo, flag = decode(m)
    us = side
    p = board[frm]
    cap = board[to]
    k = key
    k ^= ZP[pkey(p)][frm]
    if cap:
        k ^= ZP[pkey(cap)][to]
    if ep_sq >= 0:
        k ^= ZE[ep_sq & 7]
    k ^= ZC[castle]
    if side == BLACK:
        k ^= ZS
    rec = [m, cap, castle, ep_sq, half, king_sq[WHITE], king_sq[BLACK], -1, 0, key]
    board[frm] = 0
    if flag == 1:
        cap_sq = to + (-16 if us == WHITE else 16)
        cp = board[cap_sq]
        board[cap_sq] = 0
        k ^= ZP[pkey(cp)][cap_sq]
        rec[7] = cap_sq
        rec[8] = cp
    if flag == 3:
        if to == 6:
            board[7] = 0; board[5] = ROOK
            k ^= ZP[ROOK + 6][7] ^ ZP[ROOK + 6][5]
        elif to == 2:
            board[0] = 0; board[3] = ROOK
            k ^= ZP[ROOK + 6][0] ^ ZP[ROOK + 6][3]
        elif to == 118:
            board[119] = 0; board[117] = -ROOK
            k ^= ZP[-ROOK + 6][119] ^ ZP[-ROOK + 6][117]
        elif to == 114:
            board[112] = 0; board[115] = -ROOK
            k ^= ZP[-ROOK + 6][112] ^ ZP[-ROOK + 6][115]
    board[to] = us * promo if promo else p
    if promo:
        k ^= ZP[us * promo + 6][to]
    if abs(p) == KING:
        king_sq[us] = to
    nc = castle & CMASK[frm] & CMASK[to]
    if nc != castle:
        k ^= ZC[castle]
        castle = nc
        k ^= ZC[castle]
    new_ep = -1
    if flag == 2:
        new_ep = (frm + to) // 2
    ep_sq = new_ep
    if ep_sq >= 0:
        k ^= ZE[ep_sq & 7]
    if p == us * PAWN or cap or flag == 1:
        half = 0
    else:
        half += 1
    if us == BLACK:
        fullmove += 1
    side = -side
    if side == BLACK:
        k ^= ZS
    key = k
    undo_stack.append(rec)

def unmake(m):
    global side, castle, ep_sq, half, fullmove, key
    rec = undo_stack.pop()
    frm, to, promo, flag = decode(rec[0])
    us = -side
    p = board[to]
    board[frm] = p
    board[to] = 0
    if rec[1]:
        board[to] = rec[1]
    if flag == 1:
        board[rec[7]] = rec[8]
    # (en passant capture square stored at rec[7])
    if flag == 3:
        if to == 6:
            board[5] = 0; board[7] = ROOK
        elif to == 2:
            board[3] = 0; board[0] = ROOK
        elif to == 118:
            board[117] = 0; board[119] = -ROOK
        elif to == 114:
            board[115] = 0; board[112] = -ROOK
    castle = rec[2]
    ep_sq = rec[3]
    half = rec[4]
    king_sq[WHITE] = rec[5]
    king_sq[BLACK] = rec[6]
    if us == BLACK:
        fullmove -= 1
    side = us
    key = rec[9]

# ---------------- evaluation ----------------
def evaluate():
    score = 0
    w_pawn_files = [0]*8
    b_pawn_files = [0]*8
    w_bishops = 0
    b_bishops = 0
    w_king = 0
    b_king = 0
    pieces = []
    for sq in range(128):
        if sq & 0x88:
            continue
        p = board[sq]
        if p:
            pieces.append((p, sq))
    for p, sq in pieces:
        r = sq >> 4
        f = sq & 7
        if p > 0:
            score += VAL[p] + PST[p][sq]
            if p == PAWN:
                w_pawn_files[f] += 1
            elif p == BISHOP:
                w_bishops += 1
            elif p == KING:
                w_king = sq
        else:
            score -= VAL[-p] + PST_MIRROR[-p][sq]
            if p == -PAWN:
                b_pawn_files[f] += 1
            elif p == -BISHOP:
                b_bishops += 1
            elif p == -KING:
                b_king = sq
    # bishop pair
    if w_bishops >= 2:
        score += 30
    if b_bishops >= 2:
        score -= 30
    # doubled pawns
    for f in range(8):
        if w_pawn_files[f] > 1:
            score -= 12 * (w_pawn_files[f] - 1)
        if b_pawn_files[f] > 1:
            score += 12 * (b_pawn_files[f] - 1)
    # isolated pawns
    for f in range(8):
        if w_pawn_files[f] > 0:
            left = w_pawn_files[f-1] if f > 0 else 0
            right = w_pawn_files[f+1] if f < 7 else 0
            if left == 0 and right == 0:
                score -= 14
        if b_pawn_files[f] > 0:
            left = b_pawn_files[f-1] if f > 0 else 0
            right = b_pawn_files[f+1] if f < 7 else 0
            if left == 0 and right == 0:
                score += 14
    return score

# ---------------- search ----------------
tt = {}
tt_lock = threading.Lock()
tt_generation = 0
TT_BITS = 22
TT_SIZE = 1 << TT_BITS

def qsearch(alpha, beta):
    global nodes, stop_flag, abort
    nodes += 1
    if (nodes & 255) == 0 and (stop_req[0] or time.time_ns() > deadline):
        abort = True
        stop_flag = True
    if stop_flag:
        return 0
    if half >= 100:
        return 0
    if is_repetition():
        return 0
    stand = evaluate()
    if stand >= beta:
        return beta
    if stand > alpha:
        alpha = stand
    moves = gen_legal_moves()
    caps = []
    for mv in moves:
        frm, to, promo, flag = mv
        if board[to] or flag == 1 or promo:
            caps.append(mv)
    def capscore(mv):
        frm, to, promo, flag = mv
        cap = board[to]
        if flag == 1:
            cap = PAWN if side == WHITE else -PAWN
        s = 0
        if cap:
            s = 10 * VAL[abs(cap)] - VAL[abs(board[frm])]
        if promo:
            s += VAL[promo]
        return s
    caps.sort(key=capscore, reverse=True)
    for mv in caps:
        m = encode(*mv)
        make(m)
        if is_attacked(king_sq[-side], side):
            unmake(m)
            continue
        sc = -qsearch(-beta, -alpha)
        unmake(m)
        if stop_flag:
            return 0
        if sc >= beta:
            return beta
        if sc > alpha:
            alpha = sc
    return alpha

search_deadline = 0.0

def alphabeta(depth, alpha, beta, ply):
    global nodes, stop_flag, abort
    nodes += 1
    if (nodes & 255) == 0:
        if stop_req[0]:
            stop_flag = True
        if time.time_ns() > deadline:
            abort = True
            stop_flag = True
    if stop_flag:
        return 0
    if half >= 100:
        return 0
    if is_repetition():
        return 0
    in_chk = is_attacked(king_sq[side], -side)
    if depth <= 0:
        return qsearch(alpha, beta)
    alpha0 = alpha
    beta0 = beta
    key0 = key
    tt_e = tt.get(key0)
    tt_move = 0
    if tt_e is not None:
        tt_depth, tt_val, tt_flag, tt_m = tt_e
        if tt_depth >= depth:
            if tt_flag == 0:
                return tt_val
            elif tt_flag == 1:
                if tt_val > alpha0:
                    alpha0 = tt_val
            else:
                if tt_val < beta0:
                    beta0 = tt_val
            if alpha0 >= beta0:
                return tt_val
        tt_move = tt_m
    moves = gen_legal_moves()
    # move ordering
    ply_kill = killers[ply]
    def mvsc(mv):
        frm, to, promo, flag = mv
        m = encode(*mv)
        cap = board[to]
        if flag == 1:
            cap = PAWN if side == WHITE else -PAWN
        s = 0
        if cap:
            s = 1000000 + 10 * VAL[abs(cap)] - VAL[abs(board[frm])]
        if promo:
            s += 900000 + VAL[promo]
        if m == ply_kill[0]:
            s += 800000
        elif m == ply_kill[1]:
            s += 700000
        if not cap:
            s += history_tab[frm * 128 + to]
        return s
    moves.sort(key=mvsc, reverse=True)
    best = -INF
    legal = 0
    for mv in moves:
        m = encode(*mv)
        make(m)
        if is_attacked(king_sq[-side], side):
            unmake(m)
            continue
        legal += 1
        sc = -alphabeta(depth - 1, -beta, -alpha, ply + 1)
        unmake(m)
        if stop_flag:
            return 0
        if sc > best:
            best = sc
            if sc > alpha:
                alpha = sc
                if sc >= beta:
                    if not mv[2]:
                        if ply_kill[0] != m:
                            ply_kill[1] = ply_kill[0]
                            ply_kill[0] = m
                        history_tab[mv[0] * 128 + mv[1]] += depth * depth
                    _tt_store(key0, depth, best, 2, m)
                    return beta
    if legal == 0:
        if in_chk:
            return -MATE + ply
        return 0
    if best > alpha0:
        _tt_store(key0, depth, best, 0, tt_move)
    else:
        _tt_store(key0, depth, best, 1, tt_move)
    return best

def _tt_store(k, depth, val, flag, move):
    idx = k & (TT_SIZE - 1)
    e = tt.get(idx)
    if e is not None and e[0] > depth and (k & 0xFFFF) != (idx & 0xFFFF):
        return
    tt[idx] = (depth, val, flag, move)

stop_req = [False]

def root_search(maxdepth):
    global stop_flag, abort, nodes, tt_generation
    stop_flag = False
    abort = False
    stop_req[0] = False
    moves = gen_legal_moves()
    if not moves:
        return None
    def rsc(mv):
        frm, to, promo, flag = mv
        cap = board[to]
        s = 0
        if cap:
            s = 10 * VAL[abs(cap)]
        if promo:
            s += VAL[promo]
        s += history_tab[frm * 128 + to]
        return s
    moves.sort(key=rsc, reverse=True)
    best = encode(*moves[0])
    for d in range(1, maxdepth + 1):
        local_best = None
        local_score = -INF
        results = []
        for mv in moves:
            m = encode(*mv)
            make(m)
            if is_attacked(king_sq[-side], side):
                unmake(m)
                continue
            sc = -alphabeta(d - 1, -INF, INF, 1)
            unmake(m)
            if stop_flag:
                break
            results.append((sc, m))
            if sc > local_score:
                local_score = sc
                local_best = m
        if results:
            results.sort(key=lambda x: -x[0])
            best = results[0][1]
            # reorder root moves by this iteration's scores for next iteration
            moves = [decode_m(m) for _, m in results] + [mv for mv in moves if encode(*mv) not in [mm for _, mm in results]]
        elif stop_flag:
            break
        if stop_flag:
            break
    return best

def decode_m(m):
    frm, to, promo, flag = decode(m)
    return (frm, to, promo, flag)


# tiny opening book: after White's first move, play classical responses
OPENING_BOOK = {
    # (position key after moves) -> move string
}

def book_move(history):
    # history: list of UCI moves played so far
    n = len(history)
    if n == 0:
        return "e2e4"
    if n == 1 and history[0] == "e2e4":
        return "e7e5"
    if n == 2 and history[:2] == ["e2e4", "e7e5"]:
        return "g1f3"
    if n == 3 and history[:3] == ["e2e4", "e7e5", "g1f3"]:
        return "b8c6"
    if n == 4 and history[:4] == ["e2e4", "e7e5", "g1f3", "b8c6"]:
        return "f1b5"
    if n == 1 and history[0] == "d2d4":
        return "d7d5"
    if n == 2 and history[:2] == ["d2d4", "d7d5"]:
        return "c1f4"
    if n == 1 and history[0] == "c2c4":
        return "e7e5"
    if n == 1 and history[0] == "g1f3":
        return "d7d5"
    return None

# ---------------- UCI ----------------
def sq_str(s):
    return chr(97 + (s & 7)) + str(1 + (s >> 4))

def move_to_uci(m):
    frm, to, promo, flag = decode(m)
    s = sq_str(frm) + sq_str(to)
    if promo:
        s += PROMO_CH[promo]
    return s

def parse_move_str(ms, moves):
    f = ord(ms[0]) - 97
    fr = int(ms[1])
    t = ord(ms[2]) - 97
    tr = int(ms[3])
    frm = (fr - 1) * 16 + f
    to = (tr - 1) * 16 + t
    promo = 0
    if len(ms) > 4:
        promo = {'n': KNIGHT, 'b': BISHOP, 'r': ROOK, 'q': QUEEN}[ms[4]]
    for mv in moves:
        a, b, c, d = mv
        if a == frm and b == to and (promo == 0 or c == promo):
            return mv
    for mv in moves:
        a, b, c, d = mv
        if a == frm and b == to:
            return mv
    raise ValueError("illegal move " + ms)

def main():
    global side, castle, ep_sq, half, key, king_sq, deadline, stop_flag, stop_req
    global history_tab, killers, nodes, abort
    reset_state()
    q = Queue()
    def reader():
        for line in sys.stdin:
            q.put(line)
            if line.strip() == 'quit':
                return
    t = threading.Thread(target=reader, daemon=True)
    t.start()

    while True:
        try:
            line = q.get(timeout=0.05).strip()
        except Empty:
            continue
        if not line:
            continue
        toks = line.split()
        cmd = toks[0]
        if cmd == 'uci':
            print("id name BaccalaEngine")
            print("uciok")
            sys.stdout.flush()
        elif cmd == 'isready':
            print("readyok")
            sys.stdout.flush()
        elif cmd == 'ucinewgame':
            reset_state()
            key_history.clear()
            key_history.append(key)
            game_history.clear()
        elif cmd == 'position':
            i = 1
            if toks[i] == 'fen':
                # FEN may contain spaces: join tokens until 'moves' or end
                j = i + 1
                fenparts = []
                while j < len(toks) and toks[j] != 'moves':
                    fenparts.append(toks[j])
                    j += 1
                parse_fen(" ".join(fenparts))
                i = j
            else:
                parse_fen(START_FEN)
                i += 1
            key_history.clear()
            key_history.append(key)
            game_history.clear()
            if i < len(toks) and toks[i] == 'moves':
                i += 1
            while i < len(toks):
                t0 = toks[i]
                moves = gen_legal_moves()
                try:
                    mv = parse_move_str(t0, moves)
                except ValueError:
                    i += 1
                    continue
                make(encode(*mv))
                key_history.append(key)
                game_history.append(t0)
                i += 1
        elif cmd == 'go':
            wtime = btime = winc = binc = 0
            movetime = None
            depth = 64
            i = 1
            while i < len(toks):
                if toks[i] == 'movetime':
                    movetime = int(toks[i + 1]); i += 2
                elif toks[i] == 'depth':
                    depth = int(toks[i + 1]); i += 2
                elif toks[i] == 'wtime':
                    wtime = int(toks[i + 1]); i += 2
                elif toks[i] == 'btime':
                    btime = int(toks[i + 1]); i += 2
                elif toks[i] == 'winc':
                    winc = int(toks[i + 1]); i += 2
                elif toks[i] == 'binc':
                    binc = int(toks[i + 1]); i += 2
                else:
                    i += 1
            now_ns = time.time_ns
            if movetime:
                deadline = now_ns() + int(movetime * 1e6)
            elif wtime:
                my = wtime if side == WHITE else btime
                myinc = winc if side == WHITE else binc
                # Python engines are slow: keep a large safety margin.
                alloc = my / 15.0 + myinc * 0.5
                deadline = now_ns() + int(min(alloc, my * 0.45) * 1e6)
            else:
                deadline = now_ns() + 1000000000
            legal = []
            for mv in gen_legal_moves():
                m = encode(*mv)
                make(m)
                if not is_attacked(king_sq[-side], side):
                    legal.append(mv)
                unmake(m)
            if not legal:
                print("bestmove 0000")
                sys.stdout.flush()
                continue
            # opening book
            bm = book_move(game_history)
            b = None
            if bm is not None:
                for mv in legal:
                    if encode(*mv) and move_to_uci(encode(*mv)) == bm:
                        b = encode(*mv)
                        break
            if b is None:
                b = root_search(depth)
            # immediate tactical checks the shallow search may have missed
            found = None
            for mv in legal:
                m = encode(*mv)
                make(m)
                if not gen_legal_moves():
                    unmake(m)
                    found = m
                    break
                unmake(m)
            if found is not None:
                b = found
            ok = False
            if b is not None:
                bf, bt, bp, bfl = decode(b)
                for mv in legal:
                    if mv[0] == bf and mv[1] == bt and (bp == 0 or mv[2] == bp):
                        ok = True
                        break
            if not ok:
                b = encode(*legal[0])
            print("bestmove " + move_to_uci(b))
            sys.stdout.flush()
        elif cmd == 'stop':
            stop_req[0] = True
            for r in range(8):
                print(" ".join(str(board[r*16+f]).rjust(3) for f in range(8)), flush=True)
        elif cmd == 'quit':
            break

if __name__ == '__main__':
    main()