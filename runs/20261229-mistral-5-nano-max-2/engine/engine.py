#!/usr/bin/env python3
"""Baccala: a UCI chess engine in pure Python 3 (standard library only).

0x88 mailbox board, copy-on-make, negamax alpha-beta with quiescence search,
transposition table, iterative deepening, tapered evaluation, and conservative
time management. Speaks UCI over stdin/stdout.
"""

import os
import random
import select
import sys
import time

sys.setrecursionlimit(100000)

# --------------------------------------------------------------- constants
PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING = 1, 2, 3, 4, 5, 6
WHITE, BLACK = 1, -1

PV_MG = [0, 100, 320, 330, 500, 900, 0]
PV_EG = [0, 100, 340, 350, 550, 950, 0]
NW = [0, 0, 1, 1, 2, 4, 0]  # phase weights for tapered eval

MATE = 100000
INF = 10 ** 9
MAX_PLY = 128
TT_MAX = 400000

VALID = [sq for sq in range(128) if not (sq & 0x88)]

STARTPOS = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'

PIECE_FROM_CHAR = {'P': 1, 'N': 2, 'B': 3, 'R': 4, 'Q': 5, 'K': 6,
                   'p': -1, 'n': -2, 'b': -3, 'r': -4, 'q': -5, 'k': -6}

# square -> castling right bit cleared when a rook is on / captured on it
CLR = {0: 2, 7: 1, 112: 8, 119: 4}

PASSED_MG = [0, 10, 20, 35, 60, 100, 160, 0]
PASSED_EG = [0, 15, 30, 50, 80, 130, 200, 0]

# small opening book: mainline moves from startpos (UCI move lists)
BOOK_LINES = [
    'e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5a4 g8f6 e1g1',
    'e2e4 e7e5 g1f3 b8c6 f1c4 f8c5 c2c3 g8f6 d2d3',
    'e2e4 e7e5 g1f3 b8c6 f1b5 a7a6 b5c6 d7c6 e1g1',
    'e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 a7a6',
    'e2e4 c7c5 g1f3 d7d6 d2d4 c5d4 f3d4 g8f6 b1c3 g7g6',
    'e2e4 e7e6 d2d4 d7d5 b1c3 g8f6 e4e5',
    'e2e4 c7c6 d2d4 d7d5 b1c3 d5e4 c3e4',
    'd2d4 d7d5 c2c4 e7e6 b1c3 g8f6 c1g5 f8e7',
    'c2c4 e7e5 b1c3 g8f6 g1f3 b8c6',
    'e2e4 e7e5 g1f3 b8c6 f1c4 g8f6 d2d3 f8c5',
]
BOOK = {}


# --------------------------------------------------------------- tables
def _build_attacks():
    knight_d = ((-2, -1), (-2, 1), (-1, -2), (-1, 2),
                (1, -2), (1, 2), (2, -1), (2, 1))
    king_d = ((-1, -1), (-1, 0), (-1, 1), (0, -1),
              (0, 1), (1, -1), (1, 0), (1, 1))
    # N, NE, E, SE, S, SW, W, NW
    ray_d = ((1, 0), (1, 1), (0, 1), (-1, 1),
             (-1, 0), (-1, -1), (0, -1), (1, -1))
    ka = [()] * 128
    kga = [()] * 128
    rays = [None] * 128
    for sq in VALID:
        r = sq >> 4
        f = sq & 7
        lst = []
        for dr, df in knight_d:
            nr, nf = r + dr, f + df
            if 0 <= nr < 8 and 0 <= nf < 8:
                lst.append(nr * 16 + nf)
        ka[sq] = tuple(lst)
        lst = []
        for dr, df in king_d:
            nr, nf = r + dr, f + df
            if 0 <= nr < 8 and 0 <= nf < 8:
                lst.append(nr * 16 + nf)
        kga[sq] = tuple(lst)
        rl = []
        for dr, df in ray_d:
            ray = []
            nr, nf = r + dr, f + df
            while 0 <= nr < 8 and 0 <= nf < 8:
                ray.append(nr * 16 + nf)
                nr += dr
                nf += df
            rl.append(tuple(ray))
        rays[sq] = rl
    return ka, kga, rays


KNIGHT_ATTACKS, KING_ATTACKS, RAYS = _build_attacks()


def _pst(rows):
    """rows: 8 rows from rank 8 (top) down to rank 1; -> 128-list by 0x88 sq."""
    out = [0] * 128
    for i in range(8):
        rank = 7 - i
        base = rank * 16
        row = rows[i]
        for f in range(8):
            out[base + f] = row[f]
    return out


PAWN_MG = _pst([
    [0, 0, 0, 0, 0, 0, 0, 0],
    [50, 50, 50, 50, 50, 50, 50, 50],
    [10, 10, 20, 30, 30, 20, 10, 10],
    [5, 5, 10, 25, 25, 10, 5, 5],
    [0, 0, 0, 20, 20, 0, 0, 0],
    [5, -5, -10, 0, 0, -10, -5, 5],
    [5, 10, 10, -20, -20, 10, 10, 5],
    [0, 0, 0, 0, 0, 0, 0, 0],
])
KNIGHT_MG = _pst([
    [-50, -40, -30, -30, -30, -30, -40, -50],
    [-40, -20, 0, 0, 0, 0, -20, -40],
    [-30, 0, 10, 15, 15, 10, 0, -30],
    [-30, 5, 15, 20, 20, 15, 5, -30],
    [-30, 0, 15, 20, 20, 15, 0, -30],
    [-30, 5, 10, 15, 15, 10, 5, -30],
    [-40, -20, 0, 5, 5, 0, -20, -40],
    [-50, -40, -30, -30, -30, -30, -40, -50],
])
BISHOP_MG = _pst([
    [-20, -10, -10, -10, -10, -10, -10, -20],
    [-10, 0, 0, 0, 0, 0, 0, -10],
    [-10, 0, 5, 10, 10, 5, 0, -10],
    [-10, 5, 5, 10, 10, 5, 5, -10],
    [-10, 0, 10, 10, 10, 10, 0, -10],
    [-10, 10, 10, 10, 10, 10, 10, -10],
    [-10, 5, 0, 0, 0, 0, 5, -10],
    [-20, -10, -10, -10, -10, -10, -10, -20],
])
ROOK_MG = _pst([
    [0, 0, 0, 0, 0, 0, 0, 0],
    [5, 10, 10, 10, 10, 10, 10, 5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [0, 0, 0, 5, 5, 0, 0, 0],
])
QUEEN_MG = _pst([
    [-20, -10, -10, -5, -5, -10, -10, -20],
    [-10, 0, 0, 0, 0, 0, 0, -10],
    [-10, 0, 5, 5, 5, 5, 0, -10],
    [-5, 0, 5, 5, 5, 5, 0, -5],
    [0, 0, 5, 5, 5, 5, 0, -5],
    [-10, 5, 5, 5, 5, 5, 0, -10],
    [-10, 0, 5, 0, 0, 0, 0, -10],
    [-20, -10, -10, -5, -5, -10, -10, -20],
])
KING_MG = _pst([
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-20, -30, -30, -40, -40, -30, -30, -20],
    [-10, -20, -20, -20, -20, -20, -20, -10],
    [20, 20, 0, 0, 0, 0, 20, 20],
    [20, 30, 10, 0, 0, 10, 30, 20],
])
PAWN_EG = _pst([
    [0, 0, 0, 0, 0, 0, 0, 0],
    [120, 120, 120, 120, 120, 120, 120, 120],
    [60, 60, 60, 60, 60, 60, 60, 60],
    [30, 30, 30, 30, 30, 30, 30, 30],
    [15, 15, 15, 15, 15, 15, 15, 15],
    [0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0],
    [0, 0, 0, 0, 0, 0, 0, 0],
])
KNIGHT_EG = KNIGHT_MG
BISHOP_EG = BISHOP_MG
ROOK_EG = _pst([
    [0, 0, 0, 0, 0, 0, 0, 0],
    [8, 12, 12, 12, 12, 12, 12, 8],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [0, 0, 0, 5, 5, 0, 0, 0],
])
QUEEN_EG = QUEEN_MG
KING_EG = _pst([
    [-50, -40, -30, -20, -20, -30, -40, -50],
    [-30, -20, -10, 0, 0, -10, -20, -30],
    [-30, -10, 20, 30, 30, 20, -10, -30],
    [-30, -10, 30, 40, 40, 30, -10, -30],
    [-30, -10, 30, 40, 40, 30, -10, -30],
    [-30, -10, 20, 30, 30, 20, -10, -30],
    [-30, -30, 0, 0, 0, 0, -30, -30],
    [-50, -30, -30, -30, -30, -30, -30, -50],
])

PST_MG = [None, PAWN_MG, KNIGHT_MG, BISHOP_MG, ROOK_MG, QUEEN_MG, KING_MG]
PST_EG = [None, PAWN_EG, KNIGHT_EG, BISHOP_EG, ROOK_EG, QUEEN_EG, KING_EG]

# flattened value+PST tables indexed by ap*128 + sq
MG_TAB = [0] * (7 * 128)
EG_TAB = [0] * (7 * 128)
for _ap in range(1, 7):
    for _sq in VALID:
        MG_TAB[_ap * 128 + _sq] = PV_MG[_ap] + PST_MG[_ap][_sq]
        EG_TAB[_ap * 128 + _sq] = PV_EG[_ap] + PST_EG[_ap][_sq]

# --------------------------------------------------------------- zobrist
_rng = random.Random(0x5EEDBEEF)
ZP = [[0] * 128 for _ in range(13)]
for _i in range(1, 13):
    _row = ZP[_i]
    for _sq in VALID:
        _row[_sq] = _rng.getrandbits(64)
ZSIDE = _rng.getrandbits(64)
ZC = [_rng.getrandbits(64) for _ in range(16)]
ZEP = [_rng.getrandbits(64) for _ in range(8)]

# --------------------------------------------------------------- state
board = [0] * 128
side = WHITE
ep = -1
castling = 0
halfmove = 0
fullmove = 1
hsh = 0
n_pieces = 0   # non-king pieces on board
n_pawns = 0
wk = 4         # white king square
bk = 116       # black king square
npmw = 0       # white non-pawn material
npmb = 0       # black non-pawn material

state_stack = []   # undo stack: (board, side, ep, castling, halfmove, hsh,
                   #             n_pieces, n_pawns, wk, bk, npmw, npmb, rep_touched)
rep = {}           # position hash -> occurrence count on current path
tt = {}            # TT: hsh -> (hsh, depth, flag, move, score)
history = {}       # quiet move -> history score
killers = [[0, 0] for _ in range(MAX_PLY)]

# search control
nodes = 0
stop_flag = False
quit_flag = False
t_start = 0.0
budget = 0.0
node_limit = 10 ** 18
clock = {WHITE: None, BLACK: None}  # side -> (remaining_ms, inc_ms, timestamp)

# io
stdin_buf = b''
pending_lines = []


# --------------------------------------------------------------- io
def output(s):
    data = (s + '\n').encode('utf-8')
    while data:
        n = os.write(1, data)
        data = data[n:]


def read_line():
    global stdin_buf
    while True:
        if b'\n' in stdin_buf:
            line, stdin_buf = stdin_buf.split(b'\n', 1)
            return line.decode('utf-8', 'replace').strip()
        chunk = os.read(0, 65536)
        if not chunk:
            if stdin_buf:
                line = stdin_buf
                stdin_buf = b''
                return line.decode('utf-8', 'replace').strip()
            return None
        stdin_buf += chunk


def poll_input():
    """Non-blocking read of any complete lines waiting on stdin."""
    global stdin_buf, quit_flag, stop_flag
    lines = []
    while True:
        try:
            r, _, _ = select.select([0], [], [], 0)
        except Exception:
            break
        if not r:
            break
        chunk = os.read(0, 65536)
        if not chunk:  # EOF
            quit_flag = True
            stop_flag = True
            break
        stdin_buf += chunk
        while b'\n' in stdin_buf:
            line, stdin_buf = stdin_buf.split(b'\n', 1)
            lines.append(line.decode('utf-8', 'replace').strip())
    return lines


def service_input():
    """Process commands that can arrive while searching (stop/quit/isready)."""
    global stop_flag, quit_flag
    for line in poll_input():
        parts = line.split()
        if not parts:
            continue
        c = parts[0]
        if c == 'stop':
            stop_flag = True
        elif c == 'quit':
            quit_flag = True
            stop_flag = True
        elif c == 'isready':
            output('readyok')
        else:
            pending_lines.append(line)


def check_limits():
    global stop_flag
    if nodes >= node_limit:
        stop_flag = True
        return
    if time.monotonic() - t_start > budget:
        stop_flag = True
        return
    service_input()


# --------------------------------------------------------------- position setup
def compute_hash():
    h = 0
    b = board
    for sq in VALID:
        p = b[sq]
        if p:
            h ^= ZP[p if p > 0 else -p + 6][sq]
    if side == BLACK:
        h ^= ZSIDE
    h ^= ZC[castling]
    if ep != -1:
        h ^= ZEP[ep & 7]
    return h


def parse_fen(fen):
    global board, side, ep, castling, halfmove, fullmove, wk, bk
    global n_pieces, n_pawns, npmw, npmb
    parts = fen.split()
    placement = parts[0] if len(parts) > 0 else STARTPOS.split()[0]
    stm = parts[1] if len(parts) > 1 else 'w'
    cast = parts[2] if len(parts) > 2 else '-'
    epf = parts[3] if len(parts) > 3 else '-'
    hm = parts[4] if len(parts) > 4 else '0'
    fm = parts[5] if len(parts) > 5 else '1'
    b = [0] * 128
    rows = placement.split('/')
    for i in range(8):
        if i >= len(rows):
            break
        rank = 7 - i
        f = 0
        for ch in rows[i]:
            if ch.isdigit():
                f += int(ch)
            else:
                if f < 8:
                    b[rank * 16 + f] = PIECE_FROM_CHAR.get(ch, 0)
                f += 1
    board = b
    side = WHITE if stm == 'w' else BLACK
    castling = 0
    if 'K' in cast:
        castling |= 1
    if 'Q' in cast:
        castling |= 2
    if 'k' in cast:
        castling |= 4
    if 'q' in cast:
        castling |= 8
    if epf == '-':
        ep = -1
    else:
        ep = (int(epf[1]) - 1) * 16 + (ord(epf[0]) - 97)
    halfmove = int(hm) if hm.isdigit() else 0
    fullmove = int(fm) if fm.isdigit() else 1
    wk = -1
    bk = -1
    n_pieces = 0
    n_pawns = 0
    npmw = 0
    npmb = 0
    for sq in VALID:
        p = b[sq]
        if p == 0:
            continue
        ap = p if p > 0 else -p
        if ap == KING:
            if p > 0:
                wk = sq
            else:
                bk = sq
        else:
            n_pieces += 1
            if ap == PAWN:
                n_pawns += 1
            if p > 0:
                npmw += PV_MG[ap]
            else:
                npmb += PV_MG[ap]


def parse_move(s):
    frm = (int(s[1]) - 1) * 16 + (ord(s[0]) - 97)
    to = (int(s[3]) - 1) * 16 + (ord(s[2]) - 97)
    promo = 0
    if len(s) > 4:
        promo = 'nbrq'.index(s[4]) + 2
    return frm | (to << 7) | (promo << 14)


def move_to_uci(m):
    if m == 0:
        return '0000'
    frm = m & 127
    to = (m >> 7) & 127
    promo = (m >> 14) & 7
    s = chr(97 + (frm & 7)) + str((frm >> 4) + 1) + \
        chr(97 + (to & 7)) + str((to >> 4) + 1)
    if promo:
        s += 'nbrq'[promo - 2]
    return s


def handle_position(parts):
    global rep, hsh
    if not parts:
        return
    if parts[0] == 'startpos':
        fen = STARTPOS
        rest = parts[1:]
    elif parts[0] == 'fen':
        if 'moves' in parts:
            idx = parts.index('moves')
            fen = ' '.join(parts[1:idx])
            rest = parts[idx + 1:]
        else:
            fen = ' '.join(parts[1:])
            rest = []
    else:
        return
    if rest and rest[0] == 'moves':
        rest = rest[1:]
    parse_fen(fen)
    hsh = compute_hash()
    rep = {hsh: 1}
    state_stack.clear()
    for mv in rest:
        try:
            m = parse_move(mv)
        except Exception:
            continue
        found = 0
        for lm in gen_legal_moves():
            if lm == m:
                found = lm
                break
        if found:
            do_move(found)
        else:
            try:
                do_move(m)
            except Exception:
                pass
    state_stack.clear()


def new_game():
    global rep, hsh
    parse_fen(STARTPOS)
    hsh = compute_hash()
    rep = {hsh: 1}
    state_stack.clear()
    tt.clear()
    history.clear()
    clock[WHITE] = None
    clock[BLACK] = None
    for k in killers:
        k[0] = 0
        k[1] = 0


def build_book():
    """Replay book lines from startpos, mapping position hash -> book move."""
    global BOOK
    BOOK = {}
    for line in BOOK_LINES:
        new_game()
        moves = line.split()
        for i in range(min(len(moves), 8)):
            try:
                m = parse_move(moves[i])
            except Exception:
                break
            if m not in gen_legal_moves():
                break
            if hsh not in BOOK:
                BOOK[hsh] = m
            do_move(m)
        state_stack.clear()
    new_game()


# --------------------------------------------------------------- attacks
def is_attacked(sq, by):
    """Is square sq attacked by side `by` (+1 white / -1 black)?"""
    b = board
    if by == 1:
        t = sq - 17
        if not (t & 0x88) and b[t] == 1:
            return True
        t = sq - 15
        if not (t & 0x88) and b[t] == 1:
            return True
    else:
        t = sq + 15
        if not (t & 0x88) and b[t] == -1:
            return True
        t = sq + 17
        if not (t & 0x88) and b[t] == -1:
            return True
    bk_ = by * KNIGHT
    for t in KNIGHT_ATTACKS[sq]:
        if b[t] == bk_:
            return True
    kg = by * KING
    for t in KING_ATTACKS[sq]:
        if b[t] == kg:
            return True
    qb = by * BISHOP
    qq = by * QUEEN
    rays = RAYS[sq]
    for ri in (1, 3, 5, 7):
        for t in rays[ri]:
            p = b[t]
            if p:
                if p == qb or p == qq:
                    return True
                break
    qr = by * ROOK
    for ri in (0, 2, 4, 6):
        for t in rays[ri]:
            p = b[t]
            if p:
                if p == qr or p == qq:
                    return True
                break
    return False


# --------------------------------------------------------------- move gen
def gen_moves(caps=False):
    """Pseudo-legal moves. caps=True -> only captures and promotions."""
    moves = []
    b = board
    s = side
    e = ep
    c = castling
    for sq in VALID:
        p = b[sq]
        if p == 0 or (p > 0) != (s > 0):
            continue
        ap = p if p > 0 else -p
        if ap == PAWN:
            if s == 1:
                t = sq + 16
                if b[t] == 0:
                    if t >> 4 == 7:
                        moves.append(sq | (t << 7) | (KNIGHT << 14))
                        moves.append(sq | (t << 7) | (BISHOP << 14))
                        moves.append(sq | (t << 7) | (ROOK << 14))
                        moves.append(sq | (t << 7) | (QUEEN << 14))
                    elif not caps:
                        moves.append(sq | (t << 7))
                        if sq >> 4 == 1 and b[sq + 32] == 0:
                            moves.append(sq | ((sq + 32) << 7))
                for df in (-1, 1):
                    t = sq + 16 + df
                    if not (t & 0x88):
                        tp = b[t]
                        if tp and (tp > 0) != (s > 0):
                            if t >> 4 == 7:
                                moves.append(sq | (t << 7) | (KNIGHT << 14))
                                moves.append(sq | (t << 7) | (BISHOP << 14))
                                moves.append(sq | (t << 7) | (ROOK << 14))
                                moves.append(sq | (t << 7) | (QUEEN << 14))
                            else:
                                moves.append(sq | (t << 7))
                        elif t == e and b[t - 16] == -1:
                            moves.append(sq | (t << 7))
            else:
                t = sq - 16
                if b[t] == 0:
                    if t >> 4 == 0:
                        moves.append(sq | (t << 7) | (KNIGHT << 14))
                        moves.append(sq | (t << 7) | (BISHOP << 14))
                        moves.append(sq | (t << 7) | (ROOK << 14))
                        moves.append(sq | (t << 7) | (QUEEN << 14))
                    elif not caps:
                        moves.append(sq | (t << 7))
                        if sq >> 4 == 6 and b[sq - 32] == 0:
                            moves.append(sq | ((sq - 32) << 7))
                for df in (-1, 1):
                    t = sq - 16 + df
                    if not (t & 0x88):
                        tp = b[t]
                        if tp and (tp > 0) != (s > 0):
                            if t >> 4 == 0:
                                moves.append(sq | (t << 7) | (KNIGHT << 14))
                                moves.append(sq | (t << 7) | (BISHOP << 14))
                                moves.append(sq | (t << 7) | (ROOK << 14))
                                moves.append(sq | (t << 7) | (QUEEN << 14))
                            else:
                                moves.append(sq | (t << 7))
                        elif t == e and b[t + 16] == 1:
                            moves.append(sq | (t << 7))
        elif ap == KNIGHT:
            for t in KNIGHT_ATTACKS[sq]:
                tp = b[t]
                if tp:
                    if (tp > 0) != (s > 0):
                        moves.append(sq | (t << 7))
                elif not caps:
                    moves.append(sq | (t << 7))
        elif ap == KING:
            for t in KING_ATTACKS[sq]:
                tp = b[t]
                if tp:
                    if (tp > 0) != (s > 0):
                        moves.append(sq | (t << 7))
                elif not caps:
                    moves.append(sq | (t << 7))
            if not caps:
                if s == 1 and sq == 4:
                    if (c & 1) and b[5] == 0 and b[6] == 0 \
                            and not is_attacked(4, -1) and not is_attacked(5, -1) \
                            and not is_attacked(6, -1):
                        moves.append(4 | (6 << 7))
                    if (c & 2) and b[1] == 0 and b[2] == 0 and b[3] == 0 \
                            and not is_attacked(4, -1) and not is_attacked(3, -1) \
                            and not is_attacked(2, -1):
                        moves.append(4 | (2 << 7))
                elif s == -1 and sq == 116:
                    if (c & 4) and b[117] == 0 and b[118] == 0 \
                            and not is_attacked(116, 1) and not is_attacked(117, 1) \
                            and not is_attacked(118, 1):
                        moves.append(116 | (118 << 7))
                    if (c & 8) and b[113] == 0 and b[114] == 0 and b[115] == 0 \
                            and not is_attacked(116, 1) and not is_attacked(115, 1) \
                            and not is_attacked(114, 1):
                        moves.append(116 | (114 << 7))
        else:
            if ap == BISHOP:
                ris = (1, 3, 5, 7)
            elif ap == ROOK:
                ris = (0, 2, 4, 6)
            else:
                ris = (0, 1, 2, 3, 4, 5, 6, 7)
            rays = RAYS[sq]
            for ri in ris:
                for t in rays[ri]:
                    tp = b[t]
                    if tp:
                        if (tp > 0) != (s > 0):
                            moves.append(sq | (t << 7))
                        break
                    elif not caps:
                        moves.append(sq | (t << 7))
    return moves


def gen_legal_moves():
    res = []
    for m in gen_moves():
        do_move(m)
        if not is_attacked(bk if side == 1 else wk, side):
            res.append(m)
        undo_move()
    return res


# --------------------------------------------------------------- make / unmake
def do_move(m):
    global board, side, ep, castling, halfmove, hsh
    global n_pieces, n_pawns, wk, bk, npmw, npmb
    state_stack.append((board, side, ep, castling, halfmove, hsh,
                        n_pieces, n_pawns, wk, bk, npmw, npmb, True))
    b = board.copy()
    frm = m & 127
    to = (m >> 7) & 127
    promo = (m >> 14) & 7
    piece = b[frm]
    s = side
    ap = piece if piece > 0 else -piece
    captured = b[to]
    cap_sq = to
    is_ep = False
    if ap == PAWN and captured == 0 and (frm & 7) != (to & 7):
        cs = to - 16 * s
        if b[cs] == -s * PAWN:
            captured = b[cs]
            cap_sq = cs
            is_ep = True
    is_castle = ap == KING and (to - frm == 2 or frm - to == 2)
    b[frm] = 0
    if is_ep:
        b[cap_sq] = 0
    b[to] = s * promo if promo else piece
    rf = rt = -1
    if is_castle:
        if to > frm:
            rf = frm + 3
            rt = frm + 1
        else:
            rf = frm - 4
            rt = frm - 1
        b[rf] = 0
        b[rt] = s * ROOK
    new_ep = -1
    if ap == PAWN and (to - frm == 32 or frm - to == 32):
        new_ep = frm + 16 * s
    new_castling = castling
    if ap == KING:
        new_castling &= ~(3 if s == 1 else 12)
    new_castling &= ~CLR.get(frm, 0)
    new_castling &= ~CLR.get(to, 0)
    new_halfmove = 0 if (ap == PAWN or captured != 0) else halfmove + 1
    # hash
    h = hsh
    base = 0 if s == 1 else 6
    h ^= ZP[ap + base][frm]
    h ^= ZP[(promo if promo else ap) + base][to]
    if captured != 0:
        h ^= ZP[(-captured if captured < 0 else captured) + (6 if captured < 0 else 0)][cap_sq]
    if is_castle:
        h ^= ZP[ROOK + base][rf] ^ ZP[ROOK + base][rt]
    if ep != -1:
        h ^= ZEP[ep & 7]
    if new_ep != -1:
        h ^= ZEP[new_ep & 7]
    if new_castling != castling:
        h ^= ZC[castling] ^ ZC[new_castling]
    h ^= ZSIDE
    # commit
    board = b
    side = -s
    ep = new_ep
    castling = new_castling
    halfmove = new_halfmove
    hsh = h
    if captured != 0:
        n_pieces -= 1
        if captured > 0:
            npmw -= PV_MG[captured]
        else:
            npmb -= PV_MG[-captured]
    if promo:
        n_pawns -= 1
        if s == 1:
            npmw += PV_MG[promo] - 100
        else:
            npmb += PV_MG[promo] - 100
    if ap == KING:
        if s == 1:
            wk = to
        else:
            bk = to
    rep[h] = rep.get(h, 0) + 1


def undo_move():
    global board, side, ep, castling, halfmove, hsh
    global n_pieces, n_pawns, wk, bk, npmw, npmb
    st = state_stack.pop()
    if st[12]:
        c = rep.get(hsh, 0) - 1
        if c > 0:
            rep[hsh] = c
        elif hsh in rep:
            del rep[hsh]
    board = st[0]
    side = st[1]
    ep = st[2]
    castling = st[3]
    halfmove = st[4]
    hsh = st[5]
    n_pieces = st[6]
    n_pawns = st[7]
    wk = st[8]
    bk = st[9]
    npmw = st[10]
    npmb = st[11]


def do_null():
    global side, ep, hsh
    state_stack.append((board, side, ep, castling, halfmove, hsh,
                        n_pieces, n_pawns, wk, bk, npmw, npmb, False))
    h = hsh ^ ZSIDE
    if ep != -1:
        h ^= ZEP[ep & 7]
    side = -side
    ep = -1
    hsh = h


# --------------------------------------------------------------- draws
def insufficient_material():
    b = board
    pieces = []
    for sq in VALID:
        p = b[sq]
        if p:
            ap = p if p > 0 else -p
            if ap != KING:
                pieces.append((p, sq))
    n = len(pieces)
    if n <= 1:
        return True
    if n == 2:
        (p1, s1), (p2, s2) = pieces
        a1 = p1 if p1 > 0 else -p1
        a2 = p2 if p2 > 0 else -p2
        if a1 == BISHOP and a2 == BISHOP and (p1 > 0) != (p2 > 0):
            if ((s1 & 7) + (s1 >> 4)) % 2 == ((s2 & 7) + (s2 >> 4)) % 2:
                return True
    return False


def is_draw():
    if halfmove >= 100:
        return True
    if rep.get(hsh, 0) >= 3:
        return True
    if n_pawns == 0 and n_pieces <= 2:
        return insufficient_material()
    return False


# --------------------------------------------------------------- evaluation
def evaluate():
    b = board
    mg = 0
    eg = 0
    npm = 0
    pw = []
    pb = []
    bw = 0
    bb = 0
    for sq in VALID:
        p = b[sq]
        if p == 0:
            continue
        if p > 0:
            ap = p
            idx = sq
            sgn = 1
        else:
            ap = -p
            idx = sq ^ 0x70
            sgn = -1
        if ap == PAWN:
            if sgn == 1:
                pw.append((sq & 7, sq >> 4))
            else:
                pb.append((sq & 7, sq >> 4))
        elif ap == BISHOP:
            if sgn == 1:
                bw += 1
            else:
                bb += 1
        if ap != KING:
            npm += NW[ap]
        if sgn == 1:
            mg += MG_TAB[ap * 128 + idx]
            eg += EG_TAB[ap * 128 + idx]
        else:
            mg -= MG_TAB[ap * 128 + idx]
            eg -= EG_TAB[ap * 128 + idx]
    phase = npm if npm < 24 else 24
    if bw >= 2:
        mg += 25
        eg += 45
    if bb >= 2:
        mg -= 25
        eg -= 45
    # pawn structure
    fw = [0] * 8
    fb = [0] * 8
    for f, r in pw:
        fw[f] += 1
    for f, r in pb:
        fb[f] += 1
    for f in range(8):
        if fw[f] > 1:
            mg -= 12 * (fw[f] - 1)
            eg -= 8 * (fw[f] - 1)
        if fb[f] > 1:
            mg += 12 * (fb[f] - 1)
            eg += 8 * (fb[f] - 1)
    # cumulative pawn file masks
    bcum = [0] * 9
    for r in range(7, -1, -1):
        m = 0
        for f, rk in pb:
            if rk == r:
                m |= 1 << f
        bcum[r] = bcum[r + 1] | m
    wcum = [0] * 9
    for r in range(8):
        m = 0
        for f, rk in pw:
            if rk == r:
                m |= 1 << f
        wcum[r] = (wcum[r - 1] if r > 0 else 0) | m
    adj = [0] * 8
    for f in range(8):
        m = 1 << f
        if f > 0:
            m |= 1 << (f - 1)
        if f < 7:
            m |= 1 << (f + 1)
        adj[f] = m
    for f, r in pw:
        l = fw[f - 1] if f > 0 else 0
        rr = fw[f + 1] if f < 7 else 0
        if l == 0 and rr == 0:
            mg -= 14
            eg -= 10
        if bcum[r] & adj[f] == 0:
            mg += PASSED_MG[r]
            eg += PASSED_EG[r]
    for f, r in pb:
        l = fb[f - 1] if f > 0 else 0
        rr = fb[f + 1] if f < 7 else 0
        if l == 0 and rr == 0:
            mg += 14
            eg += 10
        if wcum[r] & adj[f] == 0:
            mg -= PASSED_MG[7 - r]
            eg -= PASSED_EG[7 - r]
    s = (mg * phase + eg * (24 - phase)) // 24
    return s if side == 1 else -s


# --------------------------------------------------------------- move ordering
def order_moves(moves, tt_move, ply):
    b = board
    s = side
    k0, k1 = killers[ply]
    scored = []
    for m in moves:
        frm = m & 127
        to = (m >> 7) & 127
        promo = (m >> 14) & 7
        if m == tt_move:
            sc = 20000000
        else:
            cap = b[to]
            piece = b[frm]
            if cap == 0 and promo == 0 and abs(piece) == PAWN and (frm & 7) != (to & 7):
                cap = -s * PAWN  # en passant capture
            if cap:
                sc = 10000000 + PV_MG[abs(cap)] * 16 - PV_MG[abs(piece)]
            elif promo:
                sc = 9000000 + PV_MG[promo]
            elif m == k0:
                sc = 8000000
            elif m == k1:
                sc = 7000000
            else:
                sc = history.get(m, 0)
        scored.append((sc, m))
    scored.sort(reverse=True)
    return [m for _, m in scored]


# --------------------------------------------------------------- search
def search(depth, alpha, beta, ply):
    global nodes
    nodes += 1
    if (nodes & 127) == 0:
        check_limits()
        if stop_flag:
            return 0
    if ply >= MAX_PLY - 1:
        return evaluate()
    if ply > 0 and is_draw():
        return 0
    e = tt.get(hsh)
    tt_move = 0
    if e is not None and e[0] == hsh:
        tt_move = e[3]
        if e[1] >= depth:
            s = e[4]
            if s > MATE - 1000 or s < -MATE + 1000:
                s += ply
            fl = e[2]
            if fl == 0:
                return s
            if fl == 1:
                if s >= beta:
                    return s
            elif s <= alpha:
                return s
    if depth <= 0:
        return qsearch(alpha, beta, ply)
    ks = wk if side == 1 else bk
    in_check = is_attacked(ks, -side)
    if in_check:
        depth += 1
    # null move pruning
    if (not in_check) and depth >= 3 and ply > 0 \
            and -MATE + 1000 < beta < MATE - 1000 \
            and (npmw if side == 1 else npmb) > 0:
        do_null()
        r = 2 + depth // 6
        score = -search(depth - 1 - r, -beta, -beta + 1, ply + 1)
        undo_move()
        if stop_flag:
            return 0
        if score >= beta:
            return beta
    alpha_orig = alpha
    best = -INF
    best_move = 0
    moves = gen_moves()
    if not moves:
        return -MATE + ply if in_check else 0
    moves = order_moves(moves, tt_move, ply)
    b = board
    for idx in range(len(moves)):
        m = moves[idx]
        frm = m & 127
        to = (m >> 7) & 127
        promo = (m >> 14) & 7
        quiet = (b[to] == 0 and promo == 0 and not (
            abs(b[frm]) == PAWN and (frm & 7) != (to & 7)))
        do_move(m)
        if is_attacked(bk if side == 1 else wk, side):
            undo_move()
            continue
        if (quiet and not in_check and depth >= 3 and idx >= 3
                and -MATE + 1000 < alpha and beta < MATE - 1000):
            # late move reduction (with check test)
            gives_check = is_attacked(wk if side == 1 else bk, -side)
            if not gives_check:
                r = 1
                if idx >= 8 and depth >= 6:
                    r = 2
                score = -search(depth - 1 - r, -alpha - 1, -alpha, ply + 1)
                if score > alpha and not stop_flag:
                    score = -search(depth - 1, -beta, -alpha, ply + 1)
            else:
                score = -search(depth - 1, -beta, -alpha, ply + 1)
        else:
            score = -search(depth - 1, -beta, -alpha, ply + 1)
        undo_move()
        if stop_flag:
            return 0
        if score > best:
            best = score
            best_move = m
            if score > alpha:
                alpha = score
                if alpha >= beta:
                    frm = m & 127
                    to = (m >> 7) & 127
                    promo = (m >> 14) & 7
                    if board[to] == 0 and promo == 0 and not (
                            abs(board[frm]) == PAWN and (frm & 7) != (to & 7)):
                        killers[ply] = [m, killers[ply][0]]
                        history[m] = history.get(m, 0) + depth * depth
                        if len(history) > 120000:
                            history.clear()
                    break
    if best == -INF:
        return -MATE + ply if in_check else 0
    if best > MATE - 1000 or best < -MATE + 1000:
        tts = best - ply
    else:
        tts = best
    if best <= alpha_orig:
        flag = 2
    elif best >= beta:
        flag = 1
    else:
        flag = 0
    old = tt.get(hsh)
    if old is None or old[1] <= depth:
        tt[hsh] = (hsh, depth, flag, best_move, tts)
        if len(tt) > TT_MAX:
            keys = list(tt.keys())
            for k in keys[:len(keys) // 2]:
                del tt[k]
    return best


def qsearch(alpha, beta, ply):
    global nodes
    nodes += 1
    if (nodes & 127) == 0:
        check_limits()
        if stop_flag:
            return 0
    if ply > 0 and is_draw():
        return 0
    if ply >= MAX_PLY - 1:
        return evaluate()
    ks = wk if side == 1 else bk
    in_check = is_attacked(ks, -side)
    if not in_check:
        stand = evaluate()
        if stand >= beta:
            return stand
        if stand > alpha:
            alpha = stand
    moves = gen_moves(caps=not in_check)
    if not moves:
        if in_check:
            return -MATE + ply
        return alpha
    moves = order_moves(moves, 0, ply)
    best = alpha
    legal = False
    for m in moves:
        do_move(m)
        if is_attacked(bk if side == 1 else wk, side):
            undo_move()
            continue
        legal = True
        score = -qsearch(-beta, -alpha, ply + 1)
        undo_move()
        if stop_flag:
            return 0
        if score >= beta:
            return score
        if score > best:
            best = score
    if not legal and in_check:
        return -MATE + ply
    return best


def root_search(depth):
    alpha = -INF
    beta = INF
    best_move = 0
    best_score = -INF
    scores = {}
    moves = gen_legal_moves()
    if not moves:
        return None
    moves.sort(key=lambda m: -prev_root_scores.get(m, 0))
    for m in moves:
        do_move(m)
        score = -search(depth - 1, -beta, -alpha, 1)
        undo_move()
        if stop_flag:
            return None
        scores[m] = score
        if score > best_score:
            best_score = score
            best_move = m
        if score > alpha:
            alpha = score
    return best_move, best_score, scores


prev_root_scores = {}


def quick_pick(legal):
    best = legal[0]
    best_score = -INF
    for m in legal:
        do_move(m)
        s = -evaluate()
        undo_move()
        if s > best_score:
            best_score = s
            best = m
    return best


def think(max_depth, budget_s):
    global nodes, stop_flag, t_start, budget, prev_root_scores
    t_start = time.monotonic()
    budget = budget_s
    stop_flag = False
    nodes = 0
    legal = gen_legal_moves()
    if not legal:
        output('bestmove 0000')
        return
    bm = BOOK.get(hsh)
    if bm is not None and bm in legal:
        output('info depth 0 score cp 0 nodes 0 time 0 pv ' + move_to_uci(bm))
        output('bestmove ' + move_to_uci(bm))
        return
    fallback = quick_pick(legal)
    best_move = fallback
    prev_root_scores = {}
    if budget < 0.02:
        output('bestmove ' + move_to_uci(fallback))
        return
    d = 1
    while d <= max_depth:
        res = root_search(d)
        if res is None:
            break
        best_move, score, prev_root_scores = res
        ms = int((time.monotonic() - t_start) * 1000)
        if abs(score) > MATE - 1000:
            mi = (MATE - abs(score) + 1) // 2
            sc = 'mate %d' % (mi if score > 0 else -mi)
        else:
            sc = 'cp %d' % score
        output('info depth %d score %s nodes %d time %d pv %s'
               % (d, sc, nodes, ms, move_to_uci(best_move)))
        if stop_flag:
            break
        if time.monotonic() - t_start > budget:
            break
        service_input()
        if stop_flag or quit_flag:
            break
        if abs(score) > MATE - 1000:
            break
        d += 1
    output('bestmove ' + move_to_uci(best_move))


# --------------------------------------------------------------- go handling
def handle_go(parts):
    global budget, t_start, stop_flag, nodes, node_limit
    wtime = btime = winc = binc = 0
    movestogo = 0
    depth_limit = 0
    movetime = 0
    nodes_limit = 0
    infinite = False
    i = 0
    n = len(parts)
    keys_with_val = ('wtime', 'btime', 'winc', 'binc', 'movestogo',
                     'depth', 'movetime', 'nodes', 'mate')
    while i < n:
        t = parts[i]
        if t == 'wtime' and i + 1 < n:
            wtime = int(parts[i + 1]); i += 2
        elif t == 'btime' and i + 1 < n:
            btime = int(parts[i + 1]); i += 2
        elif t == 'winc' and i + 1 < n:
            winc = int(parts[i + 1]); i += 2
        elif t == 'binc' and i + 1 < n:
            binc = int(parts[i + 1]); i += 2
        elif t == 'movestogo' and i + 1 < n:
            movestogo = int(parts[i + 1]); i += 2
        elif t == 'depth' and i + 1 < n:
            depth_limit = int(parts[i + 1]); i += 2
        elif t == 'movetime' and i + 1 < n:
            movetime = int(parts[i + 1]); i += 2
        elif t == 'nodes' and i + 1 < n:
            nodes_limit = int(parts[i + 1]); i += 2
        elif t == 'mate' and i + 1 < n:
            i += 2
        elif t == 'infinite':
            infinite = True; i += 1
        elif t == 'ponder':
            i += 1
        elif t == 'searchmoves':
            i += 1
            while i < n and parts[i] not in keys_with_val and parts[i] not in ('infinite', 'ponder'):
                i += 1
        else:
            i += 1
    t_start = time.monotonic()
    stop_flag = False
    nodes = 0
    node_limit = nodes_limit if nodes_limit > 0 else 10 ** 18
    has_clock = ('wtime' in parts) or ('btime' in parts)
    my_time = wtime if side == 1 else btime
    my_inc = winc if side == 1 else binc
    if my_time > 0:
        clock[side] = (my_time, my_inc, t_start)
    # estimate remaining time if this `go` carried no clock info
    if my_time <= 0 and clock[side] is not None and not has_clock:
        rem, inc, ts = clock[side]
        my_time = max(0, rem - (t_start - ts) * 1000.0)
        my_inc = inc
    if has_clock and my_time <= 0:
        # explicit zero clock: play instantly
        think(1, 0.01)
        return
    if infinite:
        max_depth = MAX_PLY
        bud = float('inf')
    elif movetime > 0:
        max_depth = MAX_PLY
        bud = movetime / 1000.0 * 0.95 - 0.01
        if bud < 0.005:
            bud = 0.005
    elif my_time > 0:
        if movestogo > 0:
            b_ms = my_time / movestogo + my_inc * 0.5
        else:
            b_ms = my_time / 16.0 + my_inc * 0.9
        margin_ms = max(50.0, my_time * 0.02)
        b_ms = min(b_ms, my_time - margin_ms)
        if b_ms <= 0:
            b_ms = my_time * 0.5
        b_ms = min(b_ms, my_time * 0.9)
        bud = b_ms / 1000.0
        max_depth = depth_limit if depth_limit > 0 else MAX_PLY
    elif depth_limit > 0:
        max_depth = depth_limit
        bud = float('inf')
    else:
        max_depth = MAX_PLY
        bud = 2.0
    think(max_depth, bud)


# --------------------------------------------------------------- main loop
def dispatch(line):
    global quit_flag
    parts = line.split()
    if not parts:
        return True
    c = parts[0]
    if c == 'uci':
        output('id name Baccala')
        output('id author Mistral Vibe')
        output('uciok')
    elif c == 'isready':
        output('readyok')
    elif c == 'ucinewgame':
        new_game()
    elif c == 'position':
        handle_position(parts[1:])
    elif c == 'go':
        handle_go(parts[1:])
        if quit_flag:
            return False
    elif c == 'quit':
        return False
    elif c in ('stop', 'ponderhit', 'setoption', 'register', 'debug'):
        pass
    return True


def main():
    while True:
        while pending_lines:
            line = pending_lines.pop(0)
            if not dispatch(line):
                return
        line = read_line()
        if line is None:
            return
        if not dispatch(line):
            return


# --------------------------------------------------------------- perft (testing)
def perft(depth):
    if depth == 0:
        return 1
    total = 0
    for m in gen_moves():
        do_move(m)
        if not is_attacked(bk if side == 1 else wk, side):
            total += perft(depth - 1)
        undo_move()
    return total


new_game()
build_book()

if __name__ == '__main__':
    main()
