import sys, time, random, threading
from queue import Queue

MATE = 100000000
INF = 1000000000
WHITE = 1
BLACK = -1
PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING = 1, 2, 3, 4, 5, 6
VAL = [0, 100, 320, 330, 500, 900, 0]
PROMO_CH = {2: 'n', 3: 'b', 4: 'r', 5: 'q'}

_PST_P = [
     0,  0,  0,  0,  0,  0,  0,  0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
     5,  5, 10, 25, 25, 10,  5,  5,
     0,  0,  0, 20, 20,  0,  0,  0,
     5, -5,-10,  0,  0,-10, -5,  5,
     5, 10, 10,-20,-20, 10, 10,  5,
     0,  0,  0,  0,  0,  0,  0,  0]
_PST_N = [
   -50,-40,-30,-30,-30,-30,-40,-50,
   -40,-20,  0,  0,  0,  0,-20,-40,
   -30,  0, 10, 15, 15, 10,  0,-30,
   -30,  5, 15, 20, 20, 15,  5,-30,
   -30,  0, 15, 20, 20, 15,  0,-30,
   -30,  5, 10, 15, 15, 10,  5,-30,
   -40,-20,  0,  5,  5,  0,-20,-40,
   -50,-40,-30,-30,-30,-30,-40,-50]
_PST_B = [
   -20,-10,-10,-10,-10,-10,-10,-20,
   -10,  0,  0,  0,  0,  0,  0,-10,
   -10,  0,  5, 10, 10,  5,  0,-10,
   -10,  5,  5, 10, 10,  5,  5,-10,
   -10,  0, 10, 10, 10, 10,  0,-10,
   -10, 10, 10, 10, 10, 10, 10,-10,
   -10,  5,  0,  0,  0,  0,  5,-10,
   -20,-10,-10,-10,-10,-10,-10,-20]
_PST_R = [
     0,  0,  0,  0,  0,  0,  0,  0,
     5, 10, 10, 10, 10, 10, 10,  5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
     0,  0,  0,  5,  5,  0,  0,  0]
_PST_Q = [
   -20,-10,-10, -5, -5,-10,-10,-20,
   -10,  0,  0,  0,  0,  0,  0,-10,
   -10,  0,  5,  5,  5,  5,  0,-10,
    -5,  0,  5,  5,  5,  5,  0, -5,
     0,  0,  5,  5,  5,  5,  0, -5,
   -10,  5,  5,  5,  5,  5,  0,-10,
   -10,  0,  5,  0,  0,  0,  0,-10,
   -20,-10,-10, -5, -5,-10,-10,-20]
_PST_K = [
   -30,-40,-40,-50,-50,-40,-40,-30,
   -30,-40,-40,-50,-50,-40,-40,-30,
   -30,-40,-40,-50,-50,-40,-40,-30,
   -30,-40,-40,-50,-50,-40,-40,-30,
   -20,-30,-30,-40,-40,-30,-30,-20,
   -10,-20,-20,-20,-20,-20,-20,-10,
    20, 20,  0,  0,  0,  0, 20, 20,
    20, 30, 10,  0,  0, 10, 30, 20]

# index by 0x88 square, white's view (rank0 row = white home)
PST = [None,
       None,
       [None]*8,  # placeholder
       ]
def _mk_pst(tab, white_high):
    # returns list of 128 indexed by 0x88 square
    t = [0]*128
    for r in range(8):
        for f in range(8):
            if white_high:
                t[r*16+f] = tab[(7-r)*8+f]   # white pieces: row0=rank8 gets tab rank1 row
            else:
                t[r*16+f] = tab[r*8+f]
    return t

# white pieces use mirrored so that pawn advance gets bonus
PST_W = {PAWN: _mk_pst(_PST_P, True), KNIGHT: _mk_pst(_PST_N, True),
         BISHOP: _mk_pst(_PST_B, True), ROOK: _mk_pst(_PST_R, True),
         QUEEN: _mk_pst(_PST_Q, True), KING: _mk_pst(_PST_K, True)}
PST_B = {PAWN: _mk_pst(_PST_P, False), KNIGHT: _mk_pst(_PST_N, False),
         BISHOP: _mk_pst(_PST_B, False), ROOK: _mk_pst(_PST_R, False),
         QUEEN: _mk_pst(_PST_Q, False), KING: _mk_pst(_PST_K, False)}

_r = random.Random(20240607)
ZP = [[_r.getrandbits(64) for _ in range(128)] for _ in range(13)]
ZE = [_r.getrandbits(64) for _ in range(8)]
ZC = [_r.getrandbits(64) for _ in range(16)]
ZS = _r.getrandbits(64)
ZHALF = _r.getrandbits(64)

def pkey(p):
    return p + 6

CH2P = {'P': PAWN, 'N': KNIGHT, 'B': BISHOP, 'R': ROOK, 'Q': QUEEN, 'K': KING,
        'p': -PAWN, 'n': -KNIGHT, 'b': -BISHOP, 'r': -ROOK, 'q': -QUEEN, 'k': -KING}

# castling bits: 1=WK,2=WQ,4=BK,8=BQ
CMASK = [15]*128
CMASK[112] = 15 & ~2  # a1: clear WQ
CMASK[119] = 15 & ~1  # h1: clear WK
CMASK[0] = 15 & ~8    # a8: clear BQ
CMASK[7] = 15 & ~4    # h8: clear BK
CMASK[116] = 15 & ~3  # e1
CMASK[4] = 15 & ~12   # e8

KOFF = [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]
DIAG_OFF = [(-1,-1),(-1,1),(1,-1),(1,1)]
ORTH_OFF = [(-1,0),(1,0),(0,-1),(0,1)]
NOFF = [(-2,-1),(-2,1),(2,-1),(2,1),(-1,-2),(-1,2),(1,-2),(1,2)]

board = [0]*128
side = WHITE
castle = 15
ep_sq = -1
half = 0
key = 0
king_sq = {WHITE: 116, BLACK: 4}
history = [0]*(128*128)
killers = {}
tt = {}
nodes = 0
stop_flag = False
deadline = 0.0
qdeadline = 0.0
root_best = 0

def recompute_key():
    global key
    k = 0
    for sq in range(128):
        if sq & 0x88: continue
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
    global board, side, castle, ep_sq, half, king_sq
    board = [0]*128
    parts = fen.split()
    for i, row in enumerate(parts[0].split('/')):
        f = 0
        for ch in row:
            if ch.isdigit():
                f += int(ch)
            else:
                p = CH2P[ch]
                sq = i*16 + f
                board[sq] = p
                if p == KING:
                    king_sq[WHITE if p > 0 else BLACK] = sq
                f += 1
    side = WHITE if parts[1] == 'w' else BLACK
    castle = 0
    if 'K' in parts[2]: castle |= 1
    if 'Q' in parts[2]: castle |= 2
    if 'k' in parts[2]: castle |= 4
    if 'q' in parts[2]: castle |= 8
    ep_sq = -1
    if len(parts) > 3 and parts[3] != '-':
        ep_sq = (8-int(parts[3][1]))*16 + (ord(parts[3][0])-97)
    half = int(parts[4]) if len(parts) > 4 else 0
    recompute_key()

def is_attacked(sq, byside):
    r = sq >> 4; f = sq & 7
    pr = 1 if byside == WHITE else -1
    for df in (-1, 1):
        nr, nc = r+pr, f+df
        if 0 <= nr < 8 and 0 <= nc < 8:
            if board[nr*16+nc] == byside*PAWN:
                return True
    for dr, dc in NOFF:
        nr, nc = r+dr, f+dc
        if 0 <= nr < 8 and 0 <= nc < 8:
            if board[nr*16+nc] == byside*KNIGHT:
                return True
    for dr, dc in KOFF:
        nr, nc = r+dr, f+dc
        if 0 <= nr < 8 and 0 <= nc < 8:
            if board[nr*16+nc] == byside*KING:
                return True
    for dr, dc in DIAG_OFF:
        nr, nc = r+dr, f+dc
        while 0 <= nr < 8 and 0 <= nc < 8:
            p = board[nr*16+nc]
            if p:
                if p == byside*BISHOP or p == byside*QUEEN:
                    return True
                break
            nr += dr; nc += dc
    for dr, dc in ORTH_OFF:
        nr, nc = r+dr, f+dc
        while 0 <= nr < 8 and 0 <= nc < 8:
            p = board[nr*16+nc]
            if p:
                if p == byside*ROOK or p == byside*QUEEN:
                    return True
                break
            nr += dr; nc += dc
    return False

def gen_legal_moves():
    moves = []
    us = side
    for sq in range(128):
        if sq & 0x88: continue
        p = board[sq]
        if not p or (p > 0) != (us > 0): continue
        r = sq >> 4; f = sq & 7
        ap = p if p > 0 else -p
        if ap == PAWN:
            dirn = -1 if us == WHITE else 1
            nr = r + dirn
            promo_r = 0 if us == WHITE else 7
            if board[nr*16+f] == 0:
                if nr == promo_r:
                    for pr in (QUEEN, ROOK, BISHOP, KNIGHT):
                        moves.append((sq, nr*16+f, pr, 0))
                else:
                    moves.append((sq, nr*16+f, 0, 0))
                    if r == (6 if us == WHITE else 1) and board[(r+2*dirn)*16+f] == 0:
                        moves.append((sq, (r+2*dirn)*16+f, 0, 2))
            for df in (-1, 1):
                nf = f+df
                if 0 <= nf < 8:
                    nsq = nr*16+nf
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
                nr, nc = r+dr, f+dc
                if 0 <= nr < 8 and 0 <= nc < 8:
                    nsq = nr*16+nc
                    tp = board[nsq]
                    if tp == 0 or (tp > 0) != (us > 0):
                        moves.append((sq, nsq, 0, 0))
            if ap == KING:
                if us == WHITE and sq == 116:
                    if (castle & 1) and board[117] == 0 and board[118] == 0 and board[119] == ROOK \
                       and not is_attacked(116, BLACK) and not is_attacked(117, BLACK) and not is_attacked(118, BLACK):
                        moves.append((116, 118, 0, 3))
                    if (castle & 2) and board[115] == 0 and board[114] == 0 and board[113] == 0 and board[112] == ROOK \
                       and not is_attacked(116, BLACK) and not is_attacked(115, BLACK) and not is_attacked(114, BLACK):
                        moves.append((116, 114, 0, 3))
                elif us == BLACK and sq == 4:
                    if (castle & 4) and board[5] == 0 and board[6] == 0 and board[7] == -ROOK \
                       and not is_attacked(4, WHITE) and not is_attacked(5, WHITE) and not is_attacked(6, WHITE):
                        moves.append((4, 6, 0, 3))
                    if (castle & 8) and board[3] == 0 and board[2] == 0 and board[1] == 0 and board[0] == -ROOK \
                       and not is_attacked(4, WHITE) and not is_attacked(3, WHITE) and not is_attacked(2, WHITE):
                        moves.append((4, 2, 0, 3))
        else:
            offs = []
            if ap == BISHOP or ap == QUEEN: offs += DIAG_OFF
            if ap == ROOK or ap == QUEEN: offs += ORTH_OFF
            for dr, dc in offs:
                nr, nc = r+dr, f+dc
                while 0 <= nr < 8 and 0 <= nc < 8:
                    nsq = nr*16+nc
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

undo_stack = []

def make(m):
    global side, castle, ep_sq, half, key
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
    rec = (m, cap, castle, ep_sq, half, king_sq[WHITE], king_sq[BLACK], -1, 0)
    board[frm] = 0
    if flag == 1:
        cap_sq = to + (16 if us == WHITE else -16)
        cp = board[cap_sq]
        board[cap_sq] = 0
        k ^= ZP[pkey(cp)][cap_sq]
        rec = (m, cap, castle, ep_sq, half, king_sq[WHITE], king_sq[BLACK], cap_sq, cp)
    if flag == 3:
        if to == 118:
            board[119] = 0; board[117] = ROOK
            k ^= ZP[ROOK+6][119] ^ ZP[ROOK+6][117]
        elif to == 114:
            board[112] = 0; board[115] = ROOK
            k ^= ZP[ROOK+6][112] ^ ZP[ROOK+6][115]
        elif to == 6:
            board[7] = 0; board[5] = -ROOK
            k ^= ZP[-ROOK+6][7] ^ ZP[-ROOK+6][5]
        elif to == 2:
            board[0] = 0; board[3] = -ROOK
            k ^= ZP[-ROOK+6][0] ^ ZP[-ROOK+6][3]
    board[to] = us*promo if promo else p
    if promo:
        k ^= ZP[us*promo+6][to]
    if p == KING:
        king_sq[us] = to
    nc = castle & CMASK[frm] & CMASK[to]
    if nc != castle:
        k ^= ZC[castle]
        castle = nc
        k ^= ZC[castle]
    new_ep = -1
    if flag == 2:
        new_ep = (frm+to)//2
    if ep_sq >= 0:
        pass
    ep_sq = new_ep
    if ep_sq >= 0:
        k ^= ZE[ep_sq & 7]
    if p == us*PAWN or cap or flag == 1:
        half = 0
    else:
        half += 1
    side = -side
    if side == BLACK:
        k ^= ZS
    key = k
    undo_stack.append(rec)

def unmake(m):
    global side, castle, ep_sq, half, key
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
    if flag == 3:
        if to == 118:
            board[117] = 0; board[119] = ROOK
        elif to == 114:
            board[115] = 0; board[112] = ROOK
        elif to == 6:
            board[5] = 0; board[7] = -ROOK
        elif to == 2:
            board[3] = 0; board[0] = -ROOK
    castle = rec[2]
    ep_sq = rec[3]
    half = rec[4]
    king_sq[WHITE] = rec[5]
    king_sq[BLACK] = rec[6]
    side = us
    recompute_key()

def evaluate():
    score = 0
    for sq in range(128):
        if sq & 0x88: continue
        p = board[sq]
        if p:
            if p > 0:
                score += VAL[p] + PST_W[p][sq]
            else:
                score -= VAL[-p] + PST_B[-p][sq]
    return score

def qsearch(alpha, beta):
    global nodes, stop_flag
    nodes += 1
    if (nodes & 1023) == 0:
        if time.time() > qdeadline:
            stop_flag = True
    if stop_flag:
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
            s = 10*VAL[abs(cap)] - VAL[abs(board[frm])]
        if promo:
            s += VAL[promo]
        return s
    caps.sort(key=capscore, reverse=True)
    for mv in caps:
        m = encode(*mv)
        make(m)
        if is_attacked(king_sq[side], -side):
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

def alphabeta(depth, alpha, beta, ply):
    global nodes, stop_flag
    nodes += 1
    if (nodes & 1023) == 0 and time.time() > deadline:
        stop_flag = True
    if stop_flag:
        return 0
    if half >= 100:
        return 0
    if depth <= 0:
        return qsearch(alpha, beta)
    in_chk = is_attacked(king_sq[side], -side)
    moves = gen_legal_moves()
    def mvsc(mv):
        frm, to, promo, flag = mv
        m = encode(*mv)
        if m == 0:
            pass
        cap = board[to]
        if flag == 1:
            cap = PAWN if side == WHITE else -PAWN
        s = 0
        if cap:
            s = 1000000 + 10*VAL[abs(cap)] - VAL[abs(board[frm])]
        if promo:
            s += 900000 + VAL[promo]
        k = killers.get(ply)
        if k:
            if m == k[0]: s += 800000
            elif m == k[1]: s += 700000
        if not cap:
            s += history[frm*128+to]
        return s
    moves.sort(key=mvsc, reverse=True)
    best = -INF
    legal = 0
    for mv in moves:
        m = encode(*mv)
        make(m)
        if is_attacked(king_sq[side], -side):
            unmake(m)
            continue
        legal += 1
        sc = -alphabeta(depth-1, -beta, -alpha, ply+1)
        unmake(m)
        if stop_flag:
            return 0
        if sc > best:
            best = sc
            if sc > alpha:
                alpha = sc
                if sc >= beta:
                    if not mv[2]:
                        killers[ply] = [mv if mv == killers.get(ply, [0,0])[0] else (killers.get(ply) or [0,0])[0], m]
                        history[mv[0]*128+mv[1]] += depth*depth
                    return beta
    if legal == 0:
        if in_chk:
            return -MATE + ply
        return 0
    return best

def sq_str(s):
    return chr(97 + (s & 7)) + str(8 - (s >> 4))

def move_to_uci(m):
    frm, to, promo, flag = decode(m)
    s = sq_str(frm) + sq_str(to)
    if promo:
        s += PROMO_CH[promo]
    return s

def parse_move_str(ms, moves):
    f = ord(ms[0]) - 97
    fr = 8 - int(ms[1])
    t = ord(ms[2]) - 97
    tr = 8 - int(ms[3])
    frm = (8-fr)*16 + f
    to = (8-tr)*16 + t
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

def root_search(maxdepth):
    global stop_flag, root_best, nodes
    stop_flag = False
    moves = gen_legal_moves()
    if not moves:
        return None
    # order root moves by simple heuristic
    def rsc(mv):
        frm, to, promo, flag = mv
        cap = board[to]
        s = 0
        if cap:
            s = 10*VAL[abs(cap)]
        if promo:
            s += VAL[promo]
        s += history[frm*128+to]
        return s
    moves.sort(key=rsc, reverse=True)
    best = encode(*moves[0])
    bestscore = -INF
    for d in range(1, maxdepth+1):
        local_best = None
        local_score = -INF
        alpha = -INF
        results = []
        for mv in moves:
            m = encode(*mv)
            make(m)
            if is_attacked(king_sq[side], -side):
                unmake(m)
                continue
            sc = -alphabeta(d-1, -INF, INF, 1)
            unmake(m)
            if stop_flag:
                break
            results.append((sc, m))
            if sc > local_score:
                local_score = sc
                local_best = m
        if results:
            results.sort(key=lambda x: -x[0])
            if not stop_flag or local_best is not None:
                best = results[0][1]
                bestscore = results[0][0]
        if stop_flag:
            break
    return best

def main():
    global side, castle, ep_sq, half, key, king_sq, deadline, qdeadline, stop_flag, history, killers, tt
    parse_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
    q = Queue()
    def reader():
        for line in sys.stdin:
            q.put(line)
            if line.strip() == 'quit':
                return
    t = threading.Thread(target=reader, daemon=True)
    t.start()
    while True:
        if q.empty():
            time.sleep(0.005)
            continue
        line = q.get().strip()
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
            parse_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
        elif cmd == 'position':
            i = 1
            if toks[i] == 'fen':
                parse_fen(toks[i+1])
                i += 2
            else:
                parse_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
                i += 1
            while i < len(toks):
                moves = gen_legal_moves()
                mv = parse_move_str(toks[i], moves)
                make(encode(*mv))
                i += 1
        elif cmd == 'go':
            wtime = btime = winc = binc = 0
            movetime = None
            depth = 64
            infinite = False
            i = 1
            while i < len(toks):
                if toks[i] == 'movetime':
                    movetime = int(toks[i+1]); i += 2
                elif toks[i] == 'depth':
                    depth = int(toks[i+1]); i += 2
                elif toks[i] == 'wtime':
                    wtime = int(toks[i+1]); i += 2
                elif toks[i] == 'btime':
                    btime = int(toks[i+1]); i += 2
                elif toks[i] == 'winc':
                    winc = int(toks[i+1]); i += 2
                elif toks[i] == 'binc':
                    binc = int(toks[i+1]); i += 2
                elif toks[i] == 'infinite':
                    infinite = True; i += 1
                else:
                    i += 1
            now = time.time()
            if movetime:
                deadline = now + movetime/1000.0
            elif wtime:
                my = wtime if side == WHITE else btime
                myinc = winc if side == WHITE else binc
                alloc = my/20.0 + myinc*0.5
                deadline = now + min(alloc, my*0.6)
            else:
                deadline = now + 2
            qdeadline = deadline
            b = root_search(depth)
            if b is None:
                ms = gen_legal_moves()
                b = encode(*ms[0]) if ms else 0
            print("bestmove " + move_to_uci(b))
            sys.stdout.flush()
        elif cmd == 'stop':
            stop_flag = True
        elif cmd == 'quit':
            break

if __name__ == '__main__':
    main()