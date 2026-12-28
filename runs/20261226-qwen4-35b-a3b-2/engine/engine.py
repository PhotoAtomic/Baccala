import sys, time, random

# ============================== constants ==============================
INF = 1000000
MATE = 100000
MAXPLY = 64

def lsb(x): return (x & -x).bit_length() - 1

# squares: 0=a1 .. 63=h8 ; rank = sq>>3 (0 = rank1), file = sq&7
KNIGHT_MOVES = [[] for _ in range(64)]
KING_MOVES = [[] for _ in range(64)]
KNIGHT_AT = [0]*64
KING_AT = [0]*64
PAWN_ATT_W = [0]*64   # squares attacked by a white pawn on s (s+7/s+9)
PAWN_ATT_B = [0]*64   # squares attacked by a black pawn on s (s-7/s-9)
PAWN_CAP_W = [[] for _ in range(64)]  # capture targets for white pawn on s
PAWN_CAP_B = [[] for _ in range(64)]
RAY_SQS = [[[] for _ in range(8)] for _ in range(64)]  # ray squares, dirs: 0=N,1=E,2=S,3=W,4=NW,5=NE,6=SW,7=SE

for s in range(64):
    r, f = s >> 3, s & 7
    for dr, df in ((1,2),(2,1),(2,-1),(1,-2),(-1,2),(-2,1),(-2,-1),(-1,-2)):
        rr, ff = r+dr, f+df
        if 0 <= rr < 8 and 0 <= ff < 8:
            t = rr*8+ff
            KNIGHT_MOVES[s].append(t)
            KNIGHT_AT[s] |= 1 << t
    for dr in (-1,0,1):
        for df in (-1,0,1):
            if dr or df:
                rr, ff = r+dr, f+df
                if 0 <= rr < 8 and 0 <= ff < 8:
                    t = rr*8+ff
                    KING_MOVES[s].append(t)
                    KING_AT[s] |= 1 << t
    if r < 7:  # white pawn on s attacks (r+1,f-1),(r+1,f+1)
        if f > 0:
            PAWN_ATT_W[s] |= 1 << ((r+1)*8+f-1)
            PAWN_CAP_W[s].append((r+1)*8+f-1)
        if f < 7:
            PAWN_ATT_W[s] |= 1 << ((r+1)*8+f+1)
            PAWN_CAP_W[s].append((r+1)*8+f+1)
    if r > 0:  # black pawn on s attacks (r-1,f-1),(r-1,f+1)
        if f > 0:
            PAWN_ATT_B[s] |= 1 << ((r-1)*8+f-1)
            PAWN_CAP_B[s].append((r-1)*8+f-1)
        if f < 7:
            PAWN_ATT_B[s] |= 1 << ((r-1)*8+f+1)
            PAWN_CAP_B[s].append((r-1)*8+f+1)
    dirs = [(-1,0),(0,1),(1,0),(0,-1),(-1,-1),(-1,1),(1,-1),(1,1)]
    for d in range(8):
        dr, df = dirs[d]
        rr, ff = r+dr, f+df
        while 0 <= rr < 8 and 0 <= ff < 8:
            RAY_SQS[s][d].append(rr*8+ff)
            rr += dr; ff += df

CASTLE_MASK = [15]*64
CASTLE_MASK[0] = 15 & ~2   # a1 rook moved -> lose WQC
CASTLE_MASK[7] = 15 & ~1   # h1 -> lose WKC
CASTLE_MASK[56] = 15 & ~8  # a8 -> lose BQC
CASTLE_MASK[63] = 15 & ~4  # h8 -> lose BKC

# piece square tables indexed by square (0=a1), white perspective
PST_MG = [None]*7
PST_EG = [None]*7
_P = ( 0,  0,  0,  0,  0,  0,  0,  0,
      5, 10, 10,-20,-20, 10, 10,  5,
      5, -5,-10,  0,  0,-10, -5,  5,
      0,  0,  0, 20, 20,  0,  0,  0,
      5,  5, 10, 25, 25, 10,  5,  5,
     10, 10, 20, 30, 30, 20, 10, 10,
     50, 50, 50, 50, 50, 50, 50, 50,
      0,  0,  0,  0,  0,  0,  0,  0)
_N = (-50,-40,-30,-30,-30,-30,-40,-50,
     -40,-20,  0,  0,  0,  0,-20,-40,
     -30,  0, 10, 15, 15, 10,  0,-30,
     -30,  5, 15, 20, 20, 15,  5,-30,
     -30,  0, 15, 20, 20, 15,  0,-30,
     -30,  5, 10, 15, 15, 10,  5,-30,
     -40,-20,  0,  5,  5,  0,-20,-40,
     -50,-40,-30,-30,-30,-30,-40,-50)
_B = (-20,-10,-10,-10,-10,-10,-10,-20,
     -10,  0,  0,  0,  0,  0,  0,-10,
     -10,  0,  5, 10, 10,  5,  0,-10,
     -10,  5,  5, 10, 10,  5,  5,-10,
     -10,  0,  5, 10, 10,  5,  0,-10,
     -10, 10, 10, 10, 10, 10,  0,-10,
     -10,  5,  0,  0,  0,  0,  5,-10,
     -20,-10,-10,-10,-10,-10,-10,-20)
_R = (  0,  0,  0,  0,  0,  0,  0,  0,
        5, 10, 10, 10, 10, 10, 10,  5,
       -5,  0,  0,  0,  0,  0,  0, -5,
       -5,  0,  0,  0,  0,  0,  0, -5,
       -5,  0,  0,  0,  0,  0,  0, -5,
       -5,  0,  0,  0,  0,  0,  0, -5,
       -5,  0,  0,  0,  0,  0,  0, -5,
        0,  0,  5, 10, 10,  5,  0,  0)
_Q = (-20,-10,-10, -5, -5,-10,-10,-20,
     -10,  0,  0,  0,  0,  0,  0,-10,
     -10,  0,  5,  5,  5,  5,  0,-10,
      -5,  0,  5,  5,  5,  5,  0, -5,
       0,  0,  5,  5,  5,  5,  0, -5,
     -10,  5,  5,  5,  5,  5,  0,-10,
     -10,  0,  5,  0,  0,  0,  0,-10,
     -20,-10,-10, -5, -5,-10,-10,-20)
_KM = (-30,-40,-40,-50,-50,-40,-40,-30,
       -30,-40,-40,-50,-50,-40,-40,-30,
       -30,-40,-40,-50,-50,-40,-40,-30,
       -30,-40,-40,-50,-50,-40,-40,-30,
       -20,-30,-30,-40,-40,-30,-30,-20,
       -10,-20,-20,-20,-20,-20,-20,-10,
        20, 20,  0,  0,  0,  0, 20, 20,
        20, 30, 10,  0,  0, 10, 30, 20)
_KE = (-50,-40,-30,-20,-20,-30,-40,-50,
       -30,-20,-10,  0,  0,-10,-20,-30,
       -30,-10, 20, 30, 30, 20,-10,-30,
       -30,-10, 30, 40, 40, 30,-10,-30,
       -30,-10, 30, 40, 40, 30,-10,-30,
       -30,-10, 20, 30, 30, 20,-10,-30,
       -30,-30,  0,  0,  0,  0,-30,-30,
       -50,-30,-30,-30,-30,-30,-30,-50)
PST_MG[1] = PST_EG[1] = _P
PST_MG[2] = PST_EG[2] = _N
PST_MG[3] = PST_EG[3] = _B
PST_MG[4] = PST_EG[4] = _R
PST_MG[5] = PST_EG[5] = _Q
PST_MG[6] = _KM
PST_EG[6] = _KE

VAL_MG = [0, 100, 320, 330, 500, 900, 0]
VAL_EG = [0, 120, 300, 500, 900, 0, 0]
PHASE_UNIT = [0, 0, 1, 1, 2, 4, 0]

rnd = random.Random(987654321)
ZP = [[rnd.getrandbits(63) for _ in range(64)] for _ in range(13)]  # pc+6: 0 empty, 1..6 white, 7..12 black
ZSIDE = rnd.getrandbits(63)
ZCASTLE = [rnd.getrandbits(63) for _ in range(16)]
ZEPFILE = [rnd.getrandbits(63) for _ in range(8)]
ZEPMISS = rnd.getrandbits(63)

# ============================== state ==============================
board = [0]*64
WP=WN=WB=WR=WQ=WK=0
BP=BN=BB=BR=BQ=BK=0
white_bb = 0
black_bb = 0
side = 0            # 0 white to move
castling = 15
ep_sq = -1
halfmove = 0
fullmove = 1
key = 0
KING_SQ = [4, 60]
tt = {}
path_keys = []
rep = {}
stop_flag = False
nodes = 0
deadline = 1e18
hist = []

def _place_bb(pc, sq):
    global WP,WN,WB,WR,WQ,WK,BP,BN,BB,BR,BQ,BK,white_bb,black_bb
    bit = 1 << sq
    if pc > 0: white_bb |= bit
    else: black_bb |= bit
    if pc == 1: WP |= bit
    elif pc == 2: WN |= bit
    elif pc == 3: WB |= bit
    elif pc == 4: WR |= bit
    elif pc == 5: WQ |= bit
    elif pc == 6: WK |= bit
    elif pc == -1: BP |= bit
    elif pc == -2: BN |= bit
    elif pc == -3: BB |= bit
    elif pc == -4: BR |= bit
    elif pc == -5: BQ |= bit
    elif pc == -6: BK |= bit

def _clear_bb(pc, sq):
    global WP,WN,WB,WR,WQ,WK,BP,BN,BB,BR,BQ,BK,white_bb,black_bb
    bit = 1 << sq
    white_bb &= ~bit
    black_bb &= ~bit
    if pc == 1: WP &= ~bit
    elif pc == 2: WN &= ~bit
    elif pc == 3: WB &= ~bit
    elif pc == 4: WR &= ~bit
    elif pc == 5: WQ &= ~bit
    elif pc == 6: WK &= ~bit
    elif pc == -1: BP &= ~bit
    elif pc == -2: BN &= ~bit
    elif pc == -3: BB &= ~bit
    elif pc == -4: BR &= ~bit
    elif pc == -5: BQ &= ~bit
    elif pc == -6: BK &= ~bit

def _move_piece_bb(pc, fr, to):
    global WP,WN,WB,WR,WQ,WK,BP,BN,BB,BR,BQ,BK,white_bb,black_bb
    bf = 1 << fr
    bt = 1 << to
    if pc > 0:
        white_bb ^= bf; white_bb ^= bt
        if pc == 1: WP ^= bf; WP ^= bt
        elif pc == 2: WN ^= bf; WN ^= bt
        elif pc == 3: WB ^= bf; WB ^= bt
        elif pc == 4: WR ^= bf; WR ^= bt
        elif pc == 5: WQ ^= bf; WQ ^= bt
        elif pc == 6: WK ^= bf; WK ^= bt
    else:
        black_bb ^= bf; black_bb ^= bt
        if pc == -1: BP ^= bf; BP ^= bt
        elif pc == -2: BN ^= bf; BN ^= bt
        elif pc == -3: BB ^= bf; BB ^= bt
        elif pc == -4: BR ^= bf; BR ^= bt
        elif pc == -5: BQ ^= bf; BQ ^= bt
        elif pc == -6: BK ^= bf; BK ^= bt

def reset_state():
    global board, WP,WN,WB,WR,WQ,WK,BP,BN,BB,BR,BQ,BK
    global white_bb, black_bb, side, castling, ep_sq, halfmove, fullmove, key
    global KING_SQ, path_keys, rep, nodes, hist
    board = [0]*64
    WP=WN=WB=WR=WQ=WK=BP=BN=BB=BR=BQ=BK=0
    white_bb = black_bb = 0
    side = 0
    castling = 15
    ep_sq = -1
    halfmove = 0
    fullmove = 1
    key = 0
    KING_SQ = [4, 60]
    path_keys = []
    rep = {}
    nodes = 0
    hist = []
    tt.clear()

def set_fen(fen):
    global board, WP,WN,WB,WR,WQ,WK,BP,BN,BB,BR,BQ,BK
    global white_bb, black_bb, side, castling, ep_sq, halfmove, fullmove, key
    global KING_SQ, path_keys, rep, nodes, hist
    reset_state()
    parts = fen.split()
    sq = 56
    for ch in parts[0]:
        if ch == '/':
            sq -= 16
            continue
        if ch.isdigit():
            sq += int(ch)
        else:
            pc = {'p':-1,'n':-2,'b':-3,'r':-4,'q':-5,'k':-6,
                  'P':1,'N':2,'B':3,'R':4,'Q':5,'K':6}[ch]
            board[sq] = pc
            _place_bb(pc, sq)
            sq += 1
    side = 0 if parts[1] == 'w' else 1
    castling = 0
    if len(parts) > 2:
        for ch in parts[2]:
            if ch == 'K': castling |= 1
            elif ch == 'Q': castling |= 2
            elif ch == 'k': castling |= 4
            elif ch == 'q': castling |= 8
    if len(parts) > 3 and parts[3] != '-':
        ep = parts[3]
        ep_sq = (8 - int(ep[1])) * 8 + (ord(ep[0]) - 97)
    if len(parts) > 4: halfmove = int(parts[4])
    if len(parts) > 5: fullmove = int(parts[5])
    KING_SQ = [board.index(6), board.index(-6)]
    recompute_key()
    rep[key] = 1
    path_keys.append(key)

def recompute_key():
    global key
    key = 0
    for sq in range(64):
        pc = board[sq]
        if pc:
            key ^= ZP[pc+6][sq]
    if side == 1: key ^= ZSIDE
    key ^= ZCASTLE[castling]
    if ep_sq >= 0:
        key ^= ZEPFILE[ep_sq & 7]

# ============================== attacks ==============================
def is_attacked(sq, att):
    # is square sq attacked by side `att` (0 white, 1 black)?
    if att == 0:
        if WP & PAWN_ATT_W[sq]: return True
        if WK & KING_AT[sq]: return True
    else:
        if BP & PAWN_ATT_B[sq]: return True
        if BK & KING_AT[sq]: return True
    if att == 0:
        t = WN & KNIGHT_AT[sq]
        if t: return True
    else:
        t = BN & KNIGHT_AT[sq]
        if t: return True
    # sliders: check rays
    for d in (0,1,2,3):
        for s2 in RAY_SQS[sq][d]:
            pc = board[s2]
            if pc:
                if att == 0:
                    if pc == 4 or pc == 5: return True
                else:
                    if pc == -4 or pc == -5: return True
                break
    for d in (4,5,6,7):
        for s2 in RAY_SQS[sq][d]:
            pc = board[s2]
            if pc:
                if att == 0:
                    if pc == 3 or pc == 5: return True
                else:
                    if pc == -3 or pc == -5: return True
                break
    return False

# ============================== make / unmake ==============================
# move: from | to<<6 | promo<<12 | flag<<15 ; promo 0,2,3,4,5 ; flag 0 normal,1 double,2 ep,3 castleK,4 castleQ
def make(m):
    global board, side, castling, ep_sq, halfmove, fullmove, key
    fr = m & 63
    to = (m >> 6) & 63
    promo = (m >> 12) & 7
    flag = (m >> 15) & 7
    piece = board[fr]
    w = side == 0
    capsq = to
    cap = board[to]
    if flag == 2:
        capsq = to - 8 if w else to + 8
        cap = board[capsq]
    hist.append((m, cap, capsq, castling, ep_sq, halfmove, key))
    key ^= ZSIDE
    if ep_sq >= 0:
        key ^= ZEPFILE[ep_sq & 7]
    if cap:
        board[capsq] = 0
        _clear_bb(cap, capsq)
        key ^= ZP[cap+6][capsq]
    board[fr] = 0
    np = piece if promo == 0 else (promo if w else -promo)
    board[to] = np
    _move_piece_bb(piece, fr, to)
    key ^= ZP[piece+6][fr] ^ ZP[np+6][to]
    if piece == 6:
        KING_SQ[0] = to
    elif piece == -6:
        KING_SQ[1] = to
    if flag == 3:
        if w:
            board[5] = 4; board[7] = 0
            _clear_bb(4, 7); _place_bb(4, 5)
            key ^= ZP[10][7] ^ ZP[10][5]
        else:
            board[61] = -4; board[63] = 0
            _clear_bb(-4, 63); _place_bb(-4, 61)
            key ^= ZP[2][63] ^ ZP[2][61]
    elif flag == 4:
        if w:
            board[3] = 4; board[0] = 0
            _clear_bb(4, 0); _place_bb(4, 3)
            key ^= ZP[10][0] ^ ZP[10][3]
        else:
            board[59] = -4; board[56] = 0
            _clear_bb(-4, 56); _place_bb(-4, 59)
            key ^= ZP[2][56] ^ ZP[2][59]
    oldc = castling
    if piece == 6: castling &= ~3
    elif piece == -6: castling &= ~12
    elif piece == 4 and fr == 0: castling &= ~2
    elif piece == 4 and fr == 7: castling &= ~1
    elif piece == -4 and fr == 56: castling &= ~8
    elif piece == -4 and fr == 63: castling &= ~4
    if cap:
        castling &= CASTLE_MASK[capsq]
    key ^= ZCASTLE[oldc] ^ ZCASTLE[castling]
    ep_sq = -1
    if flag == 1:
        ep_sq = (fr + to) >> 1
    if ep_sq >= 0:
        key ^= ZEPFILE[ep_sq & 7]
    else:
        key ^= ZEPMISS
    if piece == 1 or piece == -1 or cap:
        halfmove = 0
    else:
        halfmove += 1
    if not w:
        fullmove += 1
    side ^= 1
    path_keys.append(key)
    rep[key] = rep.get(key, 0) + 1

def unmake(m, cap, capsq, oldc, oldep, oldhalf, oldkey):
    global board, side, castling, ep_sq, halfmove, fullmove, key
    fr = m & 63
    to = (m >> 6) & 63
    promo = (m >> 12) & 7
    flag = (m >> 15) & 7
    side ^= 1
    w = (side == 0)
    castling = oldc
    ep_sq = oldep
    halfmove = oldhalf
    key = oldkey
    if promo:
        piece = promo if w else -promo
    else:
        piece = board[to]
    if piece == 6: KING_SQ[0] = fr
    elif piece == -6: KING_SQ[1] = fr
    if flag == 3:
        if w:
            board[7] = 4; board[5] = 0
            _clear_bb(4, 5); _place_bb(4, 7)
        else:
            board[63] = -4; board[61] = 0
            _clear_bb(-4, 61); _place_bb(-4, 63)
    elif flag == 4:
        if w:
            board[0] = 4; board[3] = 0
            _clear_bb(4, 3); _place_bb(4, 0)
        else:
            board[56] = -4; board[59] = 0
            _clear_bb(-4, 59); _place_bb(-4, 56)
    board[to] = 0
    board[fr] = piece
    _move_piece_bb(piece, to, fr)
    if cap:
        board[capsq] = cap
        _place_bb(cap, capsq)
    if not w:
        fullmove -= 1
    rep[path_keys.pop()] -= 1

def make_null():
    global key, ep_sq, side
    hist.append((0, 0, 0, castling, ep_sq, halfmove, key))
    key ^= ZSIDE
    if ep_sq >= 0:
        key ^= ZEPFILE[ep_sq & 7]
        ep_sq = -1
    side ^= 1
    path_keys.append(key)
    rep[key] = rep.get(key, 0) + 1

def unmake_null():
    global key, ep_sq, side
    m, cap, capsq, oldc, oldep, oldhalf, oldkey = hist.pop()
    key = oldkey
    ep_sq = oldep
    side ^= 1
    rep[path_keys.pop()] -= 1

# ============================== move generation ==============================
def gen_moves(caps_only=False):
    moves = []
    ap = moves.append
    w = side == 0
    if w:
        pawns = WP; knights = WN; bishops = WB; rooks = WR; queens = WQ; kings = WK
        enemy = black_bb
    else:
        pawns = BP; knights = BN; bishops = BB; rooks = BR; queens = BQ; kings = BK
        enemy = white_bb
    # pawns
    tmp = pawns
    while tmp:
        b = tmp & -tmp
        s = b.bit_length() - 1
        tmp ^= b
        if w:
            r = s >> 3
            to = s + 8
            if not caps_only and board[to] == 0:
                if r == 6:
                    ap(s | (to << 6) | (5 << 12))
                    ap(s | (to << 6) | (4 << 12))
                    ap(s | (to << 6) | (3 << 12))
                    ap(s | (to << 6) | (2 << 12))
                    if board[s+16] == 0:
                        ap(s | ((s+16) << 6) | (1 << 15))
                else:
                    ap(s | (to << 6))
                    if r == 1 and board[s+16] == 0:
                        ap(s | ((s+16) << 6) | (1 << 15))
            for t in PAWN_CAP_W[s]:
                if enemy & (1 << t):
                    if t >= 56:
                        ap(s | (t << 6) | (5 << 12))
                        ap(s | (t << 6) | (4 << 12))
                        ap(s | (t << 6) | (3 << 12))
                        ap(s | (t << 6) | (2 << 12))
                    else:
                        ap(s | (t << 6))
                elif ep_sq == t:
                    ap(s | (t << 6) | (2 << 15))
        else:
            r = s >> 3
            to = s - 8
            if not caps_only and board[to] == 0:
                if r == 1:
                    ap(s | (to << 6) | (5 << 12))
                    ap(s | (to << 6) | (4 << 12))
                    ap(s | (to << 6) | (3 << 12))
                    ap(s | (to << 6) | (2 << 12))
                    if board[s-16] == 0:
                        ap(s | ((s-16) << 6) | (1 << 15))
                else:
                    ap(s | (to << 6))
                    if r == 6 and board[s-16] == 0:
                        ap(s | ((s-16) << 6) | (1 << 15))
            for t in PAWN_CAP_B[s]:
                if enemy & (1 << t):
                    if t < 8:
                        ap(s | (t << 6) | (5 << 12))
                        ap(s | (t << 6) | (4 << 12))
                        ap(s | (t << 6) | (3 << 12))
                        ap(s | (t << 6) | (2 << 12))
                    else:
                        ap(s | (t << 6))
                elif ep_sq == t:
                    ap(s | (t << 6) | (2 << 15))
    # knights
    own = white_bb if w else black_bb
    tmp = knights
    while tmp:
        b = tmp & -tmp
        s = b.bit_length() - 1
        tmp ^= b
        for t in KNIGHT_MOVES[s]:
            if enemy & (1 << t):
                ap(s | (t << 6))
            elif not (own & (1 << t)) and not caps_only:
                ap(s | (t << 6))
    # bishops
    tmp = bishops
    while tmp:
        b = tmp & -tmp
        s = b.bit_length() - 1
        tmp ^= b
        for d in (4,5,6,7):
            for t in RAY_SQS[s][d]:
                if board[t] == 0:
                    if not caps_only: ap(s | (t << 6))
                else:
                    if (board[t] > 0) == w:
                        break
                    ap(s | (t << 6))
                    break
    # rooks
    tmp = rooks
    while tmp:
        b = tmp & -tmp
        s = b.bit_length() - 1
        tmp ^= b
        for d in (0,1,2,3):
            for t in RAY_SQS[s][d]:
                if board[t] == 0:
                    if not caps_only: ap(s | (t << 6))
                else:
                    if (board[t] > 0) == w:
                        break
                    ap(s | (t << 6))
                    break
    # queens
    tmp = queens
    while tmp:
        b = tmp & -tmp
        s = b.bit_length() - 1
        tmp ^= b
        for d in range(8):
            for t in RAY_SQS[s][d]:
                if board[t] == 0:
                    if not caps_only: ap(s | (t << 6))
                else:
                    if (board[t] > 0) == w:
                        break
                    ap(s | (t << 6))
                    break
    # king
    tmp = kings
    while tmp:
        b = tmp & -tmp
        s = b.bit_length() - 1
        tmp ^= b
        for t in KING_MOVES[s]:
            if enemy & (1 << t):
                ap(s | (t << 6))
            elif not (own & (1 << t)) and not caps_only:
                ap(s | (t << 6))
    # castling
    if not caps_only:
        if w:
            if castling & 1 and board[5] == 0 and board[6] == 0 and \
               not is_attacked(4,1) and not is_attacked(5,1) and not is_attacked(6,1):
                ap(4 | (6 << 6) | (3 << 15))
            if castling & 2 and board[3] == 0 and board[2] == 0 and board[1] == 0 and \
               not is_attacked(4,1) and not is_attacked(3,1) and not is_attacked(2,1):
                ap(4 | (2 << 6) | (4 << 15))
        else:
            if castling & 4 and board[61] == 0 and board[62] == 0 and \
               not is_attacked(60,0) and not is_attacked(61,0) and not is_attacked(62,0):
                ap(60 | (62 << 6) | (3 << 15))
            if castling & 8 and board[59] == 0 and board[58] == 0 and board[57] == 0 and \
               not is_attacked(60,0) and not is_attacked(59,0) and not is_attacked(58,0):
                ap(60 | (58 << 6) | (4 << 15))
    return moves

def gen_legal():
    res = []
    for m in gen_moves():
        make(m)
        if not is_attacked(KING_SQ[side ^ 1], side):
            res.append(m)
        unmake(*hist.pop())
    return res

# ============================== evaluation ==============================
def evaluate():
    mg = 0
    eg = 0
    phase = 0
    wB = bB = 0
    for sq in range(64):
        pc = board[sq]
        if pc == 0: continue
        p = pc if pc > 0 else -pc
        if p == 3:
            if pc > 0: wB += 1
            else: bB += 1
        if pc > 0:
            mg += VAL_MG[p] + PST_MG[p][sq]
            eg += VAL_EG[p] + PST_EG[p][sq]
            phase += PHASE_UNIT[p]
        else:
            mg += VAL_MG[p] + PST_MG[p][sq ^ 56]
            eg += VAL_EG[p] + PST_EG[p][sq ^ 56]
            phase += PHASE_UNIT[p]
    if wB >= 2: mg += 30; eg += 45
    if bB >= 2: mg -= 30; eg -= 45
    if phase > 24: phase = 24
    score = (mg * phase + eg * (24 - phase)) // 24
    return score if side == 0 else -score

# ============================== search ==============================
class TimeoutExc(Exception):
    pass

def tick():
    global nodes
    nodes += 1
    if (nodes & 2047) == 0:
        if stop_flag or time.monotonic() > deadline:
            raise TimeoutExc()

def qsearch(alpha, beta, ply):
    tick()
    stand = evaluate()
    if stand >= beta:
        return stand
    if stand > alpha:
        alpha = stand
    if ply >= MAXPLY - 4:
        return alpha
    moves = []
    for m in gen_moves(caps_only=True):
        promo = (m >> 12) & 7
        if promo:
            moves.append(m)
        elif board[(m >> 6) & 63] or ((m >> 15) & 7) == 2:
            moves.append(m)
    scored = []
    for m in moves:
        to = (m >> 6) & 63
        fr = m & 63
        vv = abs(board[to]) if board[to] else 100
        sc = vv * 16 - abs(board[fr]) + ((m >> 12) & 7) * 100
        scored.append((sc, m))
    scored.sort(key=lambda x: -x[0])
    best = alpha
    for _, m in scored:
        make(m)
        if is_attacked(KING_SQ[side], side ^ 1):
            unmake(*hist.pop())
            continue
        sc = -qsearch(-beta, -alpha, ply + 1)
        unmake(*hist.pop())
        if sc > best:
            best = sc
            if sc > alpha:
                alpha = sc
            if alpha >= beta:
                break
    return best

def search(depth, alpha, beta, ply, can_null=True):
    tick()
    incheck = is_attacked(KING_SQ[side], side ^ 1)
    if incheck:
        depth += 1
    if depth <= 0:
        return qsearch(alpha, beta, ply)
    if halfmove >= 100:
        return 0
    if rep.get(key, 0) >= 2:
        return 0
    alpha0 = alpha
    e = tt.get(key)
    ttmove = 0
    if e:
        ttmove = e[3]
        if e[0] >= depth:
            s = e[1]
            fl = e[2]
            if fl == 0:
                return s
            if fl == 1 and s >= beta:
                return s
            if fl == 2 and s <= alpha:
                return s
    # null move
    if can_null and not incheck and depth >= 3 and abs(beta) < MATE - 1000:
        R = 2 + depth // 6
        make_null()
        sc = -search(depth - 1 - R, -beta, -beta + 1, ply + 1, False)
        unmake_null()
        if sc >= beta:
            return beta
    moves = gen_moves()
    # order: tt move first, then MVV-LVA
    scored = []
    for m in moves:
        if m == ttmove:
            scored.append((-2000000, m))
            continue
        fr = m & 63
        to = (m >> 6) & 63
        promo = (m >> 12) & 7
        sc = 0
        if promo:
            sc = 90000 + promo * 100
        else:
            victim = board[to]
            if victim:
                sc = 10000 + abs(victim) * 16 - abs(board[fr])
        scored.append((sc, m))
    scored.sort(key=lambda x: -x[0])
    best = -INF
    bestmove = 0
    legal = 0
    for _, m in scored:
        make(m)
        if is_attacked(KING_SQ[side], side ^ 1):
            unmake(*hist.pop())
            continue
        legal += 1
        if legal == 1:
            sc = -search(depth - 1, -beta, -alpha, ply + 1)
        else:
            if legal > 3 and depth >= 3 and not incheck and not is_attacked(KING_SQ[side ^ 1], side):
                sc = -search(depth - 2, -alpha - 1, -alpha, ply + 1, False)
                if sc > alpha:
                    sc = -search(depth - 1, -alpha - 1, -alpha, ply + 1)
            else:
                sc = -search(depth - 1, -alpha - 1, -alpha, ply + 1)
            if sc > alpha and sc < beta:
                sc = -search(depth - 1, -beta, -alpha, ply + 1)
        unmake(*hist.pop())
        if sc > best:
            best = sc
            bestmove = m
            if sc > alpha:
                alpha = sc
                if alpha >= beta:
                    break
    if legal == 0:
        if incheck:
            return -MATE + ply
        return 0
    if best <= alpha0:
        tt[key] = (depth, best, 2, ttmove)
    else:
        tt[key] = (depth, best, 0, bestmove)
    return best

def find_root(depth):
    best_move = 0
    best_score = -INF
    moves = gen_legal()
    if not moves:
        return 0, -MATE
    e = tt.get(key)
    if e and e[3]:
        pref = e[3]
        moves.sort(key=lambda m: 0 if m == pref else 1)
    alpha = -INF
    for m in moves:
        make(m)
        sc = -search(depth - 1, -INF, INF, 1)
        unmake(*hist.pop())
        if sc > best_score:
            best_score = sc
            best_move = m
        alpha = max(alpha, sc)
    return best_move, best_score

def iterative_deepening(max_time):
    global deadline, nodes
    deadline = max_time
    nodes = 0
    moves = gen_legal()
    if not moves:
        return 0, 0
    best_move = moves[0]
    best_score = 0
    depth = 1
    while True:
        try:
            bm, sc = find_root(depth)
            best_move = bm
            best_score = sc
            depth += 1
            if abs(sc) > MATE - 1000:
                break
        except TimeoutExc:
            break
        if time.monotonic() > max_time:
            break
    return best_move, best_score

# ============================== UCI ==============================
def sq_from_str(s):
    return (ord(s[0]) - 97) + (int(s[1]) - 1) * 8

def move_to_str(m):
    fr = m & 63
    to = (m >> 6) & 63
    promo = (m >> 12) & 7
    s = chr(97 + (fr & 7)) + str(1 + (fr >> 3))
    s += chr(97 + (to & 7)) + str(1 + (to >> 3))
    if promo:
        s += 'nbrq'[promo - 2]
    return s

def parse_move_str(s):
    fr = sq_from_str(s[:2])
    to = sq_from_str(s[2:4])
    promo = 0
    if len(s) > 4:
        promo = {'n':2,'b':3,'r':4,'q':5}[s[4]]
    for m in gen_legal():
        if (m & 63) == fr and ((m >> 6) & 63) == to:
            if promo == 0 or ((m >> 12) & 7) == promo:
                return m
    return None

def apply_moves(moves_str):
    for ms in moves_str:
        m = parse_move_str(ms)
        if m is None:
            return False
        make(m)
    return True

def main():
    global side, deadline, stop_flag, nodes, tt
    set_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
    out = sys.stdout
    while True:
        line = sys.stdin.readline()
        if not line:
            break
        parts = line.split()
        if not parts:
            continue
        if parts[0] == 'uci':
            out.write("id name PyBac\nid author me\nuciok\n")
            out.flush()
        elif parts[0] == 'isready':
            out.write("readyok\n")
            out.flush()
        elif parts[0] == 'ucinewgame':
            set_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
        elif parts[0] == 'position':
            if len(parts) > 1 and parts[1] == 'startpos':
                set_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
                idx = 2
            elif len(parts) > 2 and parts[1] == 'fen':
                set_fen(parts[2])
                idx = 3
            else:
                idx = 2
            if idx < len(parts) and parts[idx] == 'moves':
                apply_moves(parts[idx+1:])
        elif parts[0] == 'go':
            stop_flag = False
            mt = None
            wtime = btime = winc = binc = 0
            movestogo = 30
            infinite = False
            i = 1
            while i < len(parts):
                if parts[i] == 'movetime':
                    mt = int(parts[i+1]) / 1000.0
                    i += 2
                elif parts[i] == 'wtime':
                    wtime = int(parts[i+1]); i += 2
                elif parts[i] == 'btime':
                    btime = int(parts[i+1]); i += 2
                elif parts[i] == 'winc':
                    winc = int(parts[i+1]); i += 2
                elif parts[i] == 'binc':
                    binc = int(parts[i+1]); i += 2
                elif parts[i] == 'movestogo':
                    movestogo = int(parts[i+1]); i += 2
                elif parts[i] == 'infinite':
                    infinite = True; i += 1
                else:
                    i += 1
            now = time.monotonic()
            if mt is not None:
                budget = mt * 0.95 + 0.05
            elif infinite:
                budget = 1e9
            else:
                my = wtime if side == 0 else btime
                inc = winc if side == 0 else binc
                budget = my / max(movestogo, 1) * 0.9 + inc * 0.7
                budget = min(budget, my * 0.8 + 0.1)
                budget = max(0.05, budget - 0.03)
            bm, sc = iterative_deepening(now + budget)
            if bm == 0:
                ms = gen_legal()
                bm = ms[0] if ms else 0
            out.write("bestmove " + (move_to_str(bm) if bm else "(none)") + "\n")
            out.flush()
        elif parts[0] == 'stop':
            stop_flag = True
        elif parts[0] == 'quit':
            break

