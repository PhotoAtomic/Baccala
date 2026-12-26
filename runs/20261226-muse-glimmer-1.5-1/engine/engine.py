import sys
import time
import random
import select

sys.setrecursionlimit(10000)

# Piece codes: 0 empty, 1 WP 2 WN 3 WB 4 WR 5 WQ 6 WK, 7 BP 8 BN 9 BB 10 BR 11 BQ 12 BK
TYPE = [0, 1, 2, 3, 4, 5, 6, 1, 2, 3, 4, 5, 6]
VAL = [0, 100, 320, 330, 500, 900, 20000, 100, 320, 330, 500, 900, 20000]

def _pst(rows):
    arr = [0] * 64
    for i, row in enumerate(rows):
        rank = 7 - i
        for f, v in enumerate(row):
            arr[rank * 8 + f] = v
    return tuple(arr)

PAWN_PST = _pst([
    [0, 0, 0, 0, 0, 0, 0, 0],
    [50, 50, 50, 50, 50, 50, 50, 50],
    [10, 10, 20, 30, 30, 20, 10, 10],
    [5, 5, 10, 25, 25, 10, 5, 5],
    [0, 0, 0, 20, 20, 0, 0, 0],
    [5, -5, -10, 0, 0, -10, -5, 5],
    [5, 10, 10, -20, -20, 10, 10, 5],
    [0, 0, 0, 0, 0, 0, 0, 0],
])
KNIGHT_PST = _pst([
    [-50, -40, -30, -30, -30, -30, -40, -50],
    [-40, -20, 0, 0, 0, 0, -20, -40],
    [-30, 0, 10, 15, 15, 10, 0, -30],
    [-30, 5, 15, 20, 20, 15, 5, -30],
    [-30, 0, 15, 20, 20, 15, 0, -30],
    [-30, 5, 10, 15, 15, 10, 5, -30],
    [-40, -20, 0, 5, 5, 0, -20, -40],
    [-50, -40, -30, -30, -30, -30, -40, -50],
])
BISHOP_PST = _pst([
    [-20, -10, -10, -10, -10, -10, -10, -20],
    [-10, 0, 0, 0, 0, 0, 0, -10],
    [-10, 0, 5, 10, 10, 5, 0, -10],
    [-10, 5, 5, 10, 10, 5, 5, -10],
    [-10, 0, 10, 10, 10, 10, 0, -10],
    [-10, 10, 10, 10, 10, 10, 10, -10],
    [-10, 5, 0, 0, 0, 0, 5, -10],
    [-20, -10, -10, -10, -10, -10, -10, -20],
])
ROOK_PST = _pst([
    [0, 0, 0, 0, 0, 0, 0, 0],
    [5, 10, 10, 10, 10, 10, 10, 5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [-5, 0, 0, 0, 0, 0, 0, -5],
    [0, 0, 0, 5, 5, 0, 0, 0],
])
QUEEN_PST = _pst([
    [-20, -10, -10, -5, -5, -10, -10, -20],
    [-10, 0, 0, 0, 0, 0, 0, -10],
    [-10, 0, 5, 5, 5, 5, 0, -10],
    [-5, 0, 5, 5, 5, 5, 0, -5],
    [0, 0, 5, 5, 5, 5, 0, -5],
    [-10, 5, 5, 5, 5, 5, 0, -10],
    [-10, 0, 5, 0, 0, 0, 0, -10],
    [-20, -10, -10, -5, -5, -10, -10, -20],
])
KING_MG_PST = _pst([
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-30, -40, -40, -50, -50, -40, -40, -30],
    [-20, -30, -30, -40, -40, -30, -30, -20],
    [-10, -20, -20, -20, -20, -20, -20, -10],
    [20, 20, 0, 0, 0, 0, 20, 20],
    [20, 30, 10, 0, 0, 10, 30, 20],
])
KING_EG_PST = _pst([
    [-50, -40, -30, -20, -20, -30, -40, -50],
    [-30, -20, -10, 0, 0, -10, -20, -30],
    [-30, -10, 20, 30, 30, 20, -10, -30],
    [-30, -10, 30, 40, 40, 30, -10, -30],
    [-30, -10, 30, 40, 40, 30, -10, -30],
    [-30, -10, 20, 30, 30, 20, -10, -30],
    [-30, -30, 0, 0, 0, 0, -30, -30],
    [-50, -30, -30, -30, -30, -30, -30, -50],
])
# PST by type 1..6, king uses MG here, EG handled separately
PST = [None, PAWN_PST, KNIGHT_PST, BISHOP_PST, ROOK_PST, QUEEN_PST, KING_MG_PST]
PASSED_BONUS = [0, 0, 5, 15, 25, 40, 60, 0]

# Attack tables
KNIGHT_ATTACKS = []
KING_ATTACKS = []
for sq in range(64):
    f = sq & 7; r = sq >> 3
    lst = []
    for df, dr in ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)):
        nf = f + df; nr = r + dr
        if 0 <= nf < 8 and 0 <= nr < 8:
            lst.append(nr * 8 + nf)
    KNIGHT_ATTACKS.append(tuple(lst))
    lst = []
    for df in (-1, 0, 1):
        for dr in (-1, 0, 1):
            if df == 0 and dr == 0:
                continue
            nf = f + df; nr = r + dr
            if 0 <= nf < 8 and 0 <= nr < 8:
                lst.append(nr * 8 + nf)
    KING_ATTACKS.append(tuple(lst))

ORTHO_DIRS = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIAG_DIRS = ((1, 1), (1, -1), (-1, 1), (-1, -1))
ALL_DIRS = ORTHO_DIRS + DIAG_DIRS

_rng = random.Random(1234567)
PIECE_ZOBRIST = [[_rng.getrandbits(64) for _ in range(64)] for _ in range(13)]
CASTLING_ZOBRIST = [_rng.getrandbits(64) for _ in range(16)]
EP_ZOBRIST = [_rng.getrandbits(64) for _ in range(9)]
SIDE_ZOBRIST = _rng.getrandbits(64)

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
INF = 1000000
MATE = 90000

class SearchTimeout(Exception):
    pass

def move_to_uci(move):
    if move == 0:
        return "0000"
    frm = move & 63
    to = (move >> 6) & 63
    s = chr(97 + (frm & 7)) + str((frm >> 3) + 1) + chr(97 + (to & 7)) + str((to >> 3) + 1)
    promo = (move >> 12) & 7
    if promo:
        s += "nbrq"[promo - 2] if promo <= 5 else "q"
        # mapping: 2=n,3=b,4=r,5=q ; "nbrq"[0]=n,1=b,2=r,3=q correct
    return s

class Engine:
    def __init__(self):
        self.board = [0] * 64
        self.side = 0  # 0 white, 1 black
        self.castling = 0
        self.ep = -1
        self.halfmove = 0
        self.fullmove = 1
        self.king_sq = [4, 60]
        self.hash = 0
        self.hash_counts = {}
        self.undo = []
        self.tt_size = 1 << 20
        self.tt_mask = self.tt_size - 1
        self.tt = [None] * self.tt_size
        self.killers = [[0, 0] for _ in range(512)]
        self.history = [[[0] * 64 for _ in range(64)] for _ in range(2)]
        self.nodes = 0
        self.deadline = 0.0
        self.stop_flag = False
        self.quit_requested = False
        self.pending_lines = []
        self.seldepth = 0
        self.load_fen(START_FEN)

    def compute_hash(self):
        h = 0
        for sq, p in enumerate(self.board):
            if p:
                h ^= PIECE_ZOBRIST[p][sq]
        h ^= CASTLING_ZOBRIST[self.castling]
        h ^= EP_ZOBRIST[0 if self.ep == -1 else (self.ep & 7) + 1]
        if self.side == 1:
            h ^= SIDE_ZOBRIST
        return h

    def load_fen(self, fen):
        parts = fen.split()
        if not parts:
            return
        board = [0] * 64
        rank = 7; file_ = 0
        mp = {'p': 7, 'n': 8, 'b': 9, 'r': 10, 'q': 11, 'k': 12,
              'P': 1, 'N': 2, 'B': 3, 'R': 4, 'Q': 5, 'K': 6}
        for ch in parts[0]:
            if ch == '/':
                rank -= 1; file_ = 0
            elif ch.isdigit():
                file_ += int(ch)
            else:
                board[rank * 8 + file_] = mp.get(ch, 0)
                file_ += 1
        self.board = board
        self.side = 0 if len(parts) > 1 and parts[1] == 'w' else 1
        castling = 0
        if len(parts) > 2 and parts[2] != '-':
            if 'K' in parts[2]: castling |= 1
            if 'Q' in parts[2]: castling |= 2
            if 'k' in parts[2]: castling |= 4
            if 'q' in parts[2]: castling |= 8
        self.castling = castling
        ep = -1
        if len(parts) > 3 and parts[3] != '-':
            ep = (int(parts[3][1]) - 1) * 8 + (ord(parts[3][0]) - 97)
        self.ep = ep
        self.halfmove = int(parts[4]) if len(parts) > 4 else 0
        self.fullmove = int(parts[5]) if len(parts) > 5 else 1
        self.king_sq = [4, 60]
        for sq, p in enumerate(board):
            if p == 6: self.king_sq[0] = sq
            elif p == 12: self.king_sq[1] = sq
        self.undo.clear()
        self.hash = self.compute_hash()
        self.hash_counts = {self.hash: 1}

    def is_attacked(self, sq, by_white):
        board = self.board
        f = sq & 7; r = sq >> 3
        if by_white:
            if r > 0:
                if f > 0 and board[sq - 9] == 1: return True
                if f < 7 and board[sq - 7] == 1: return True
            for nsq in KNIGHT_ATTACKS[sq]:
                if board[nsq] == 2: return True
            for nsq in KING_ATTACKS[sq]:
                if board[nsq] == 6: return True
            # orthogonal: rook/queen
            for df, dr in ORTHO_DIRS:
                nf = f + df; nr = r + dr
                while 0 <= nf < 8 and 0 <= nr < 8:
                    p = board[nr * 8 + nf]
                    if p:
                        if p == 4 or p == 5: return True
                        break
                    nf += df; nr += dr
            for df, dr in DIAG_DIRS:
                nf = f + df; nr = r + dr
                while 0 <= nf < 8 and 0 <= nr < 8:
                    p = board[nr * 8 + nf]
                    if p:
                        if p == 3 or p == 5: return True
                        break
                    nf += df; nr += dr
        else:
            if r < 7:
                if f < 7 and board[sq + 9] == 7: return True
                if f > 0 and board[sq + 7] == 7: return True
            for nsq in KNIGHT_ATTACKS[sq]:
                if board[nsq] == 8: return True
            for nsq in KING_ATTACKS[sq]:
                if board[nsq] == 12: return True
            for df, dr in ORTHO_DIRS:
                nf = f + df; nr = r + dr
                while 0 <= nf < 8 and 0 <= nr < 8:
                    p = board[nr * 8 + nf]
                    if p:
                        if p == 10 or p == 11: return True
                        break
                    nf += df; nr += dr
            for df, dr in DIAG_DIRS:
                nf = f + df; nr = r + dr
                while 0 <= nf < 8 and 0 <= nr < 8:
                    p = board[nr * 8 + nf]
                    if p:
                        if p == 9 or p == 11: return True
                        break
                    nf += df; nr += dr
        return False

    def gen_pseudo(self, captures_only=False):
        moves = []
        append = moves.append
        board = self.board
        white = self.side == 0
        ep = self.ep
        castling = self.castling
        for sq in range(64):
            p = board[sq]
            if p == 0 or (p <= 6) != white:
                continue
            pt = TYPE[p]
            f = sq & 7; r = sq >> 3
            if pt == 1:  # pawn
                direction = 8 if white else -8
                start_rank = 1 if white else 6
                promo_rank = 7 if white else 0
                one = sq + direction
                if board[one] == 0:
                    if (one >> 3) == promo_rank:
                        append(sq | (one << 6) | (5 << 12))
                        append(sq | (one << 6) | (4 << 12))
                        append(sq | (one << 6) | (3 << 12))
                        append(sq | (one << 6) | (2 << 12))
                    elif not captures_only:
                        append(sq | (one << 6))
                        if r == start_rank and board[sq + 2 * direction] == 0:
                            append(sq | ((sq + 2 * direction) << 6) | (1 << 17))
                # captures
                if f > 0:
                    to = sq + direction - 1
                    target = board[to]
                    if target and (target <= 6) != white:
                        if (to >> 3) == promo_rank:
                            append(sq | (to << 6) | (5 << 12) | (1 << 15))
                            append(sq | (to << 6) | (4 << 12) | (1 << 15))
                            append(sq | (to << 6) | (3 << 12) | (1 << 15))
                            append(sq | (to << 6) | (2 << 12) | (1 << 15))
                        else:
                            append(sq | (to << 6) | (1 << 15))
                    elif to == ep:
                        append(sq | (to << 6) | (1 << 15) | (1 << 16))
                if f < 7:
                    to = sq + direction + 1
                    target = board[to]
                    if target and (target <= 6) != white:
                        if (to >> 3) == promo_rank:
                            append(sq | (to << 6) | (5 << 12) | (1 << 15))
                            append(sq | (to << 6) | (4 << 12) | (1 << 15))
                            append(sq | (to << 6) | (3 << 12) | (1 << 15))
                            append(sq | (to << 6) | (2 << 12) | (1 << 15))
                        else:
                            append(sq | (to << 6) | (1 << 15))
                    elif to == ep:
                        append(sq | (to << 6) | (1 << 15) | (1 << 16))
            elif pt == 2 or pt == 6:
                attacks = KNIGHT_ATTACKS[sq] if pt == 2 else KING_ATTACKS[sq]
                for to in attacks:
                    target = board[to]
                    if target == 0:
                        if not captures_only:
                            append(sq | (to << 6))
                    elif (target <= 6) != white:
                        append(sq | (to << 6) | (1 << 15))
                if pt == 6 and not captures_only:
                    if white and sq == 4:
                        if (castling & 1) and board[5] == 0 and board[6] == 0 and board[7] == 4 \
                           and not self.is_attacked(4, False) and not self.is_attacked(5, False) and not self.is_attacked(6, False):
                            append(4 | (6 << 6) | (1 << 18))
                        if (castling & 2) and board[3] == 0 and board[2] == 0 and board[1] == 0 and board[0] == 4 \
                           and not self.is_attacked(4, False) and not self.is_attacked(3, False) and not self.is_attacked(2, False):
                            append(4 | (2 << 6) | (1 << 18))
                    elif (not white) and sq == 60:
                        if (castling & 4) and board[61] == 0 and board[62] == 0 and board[63] == 10 \
                           and not self.is_attacked(60, True) and not self.is_attacked(61, True) and not self.is_attacked(62, True):
                            append(60 | (62 << 6) | (1 << 18))
                        if (castling & 8) and board[59] == 0 and board[58] == 0 and board[57] == 0 and board[56] == 10 \
                           and not self.is_attacked(60, True) and not self.is_attacked(59, True) and not self.is_attacked(58, True):
                            append(60 | (58 << 6) | (1 << 18))
            else:
                if pt == 3:
                    dirs = DIAG_DIRS
                elif pt == 4:
                    dirs = ORTHO_DIRS
                else:
                    dirs = ALL_DIRS
                for df, dr in dirs:
                    nf = f + df; nr = r + dr
                    while 0 <= nf < 8 and 0 <= nr < 8:
                        to = nr * 8 + nf
                        target = board[to]
                        if target == 0:
                            if not captures_only:
                                append(sq | (to << 6))
                        else:
                            if (target <= 6) != white:
                                append(sq | (to << 6) | (1 << 15))
                            break
                        nf += df; nr += dr
        return moves

    def gen_legal(self, captures_only=False):
        pseudo = self.gen_pseudo(captures_only)
        if not pseudo:
            return []
        legal = []
        for move in pseudo:
            self.make_move(move)
            mover = self.side ^ 1
            if not self.is_attacked(self.king_sq[mover], by_white=(self.side == 0)):
                legal.append(move)
            self.unmake_move()
        return legal

    def make_move(self, move):
        frm = move & 63
        to = (move >> 6) & 63
        promo = (move >> 12) & 7
        is_capture = (move >> 15) & 1
        is_ep = (move >> 16) & 1
        is_double = (move >> 17) & 1
        is_castle = (move >> 18) & 1
        board = self.board
        piece = board[frm]
        white = piece <= 6
        mover = 0 if white else 1
        captured = 0
        cap_sq = to
        if is_ep:
            cap_sq = to - 8 if white else to + 8
            captured = board[cap_sq]
        else:
            captured = board[to]
        old_castling = self.castling
        old_ep = self.ep
        old_half = self.halfmove
        old_hash = self.hash
        self.undo.append((move, captured, old_castling, old_ep, old_half, cap_sq, old_hash))
        h = old_hash
        h ^= PIECE_ZOBRIST[piece][frm]
        new_piece = promo if (white and promo) else (promo + 6 if promo else piece)
        if promo:
            new_piece = promo if white else promo + 6
        h ^= PIECE_ZOBRIST[new_piece][to]
        if captured:
            h ^= PIECE_ZOBRIST[captured][cap_sq]
        if is_castle:
            if to == 6:
                rf, rt, rp = 7, 5, 4
            elif to == 2:
                rf, rt, rp = 0, 3, 4
            elif to == 62:
                rf, rt, rp = 63, 61, 10
            else:
                rf, rt, rp = 56, 59, 10
            h ^= PIECE_ZOBRIST[rp][rf] ^ PIECE_ZOBRIST[rp][rt]
            board[rt] = rp
            board[rf] = 0
        board[frm] = 0
        if is_ep:
            board[cap_sq] = 0
        board[to] = new_piece
        if piece == 6 or piece == 12:
            self.king_sq[mover] = to
        new_castling = old_castling
        if piece == 6:
            new_castling &= ~3
        elif piece == 12:
            new_castling &= ~12
        if frm == 0 or cap_sq == 0:
            new_castling &= ~2
        if frm == 7 or cap_sq == 7:
            new_castling &= ~1
        if frm == 56 or cap_sq == 56:
            new_castling &= ~8
        if frm == 63 or cap_sq == 63:
            new_castling &= ~4
        if new_castling != old_castling:
            h ^= CASTLING_ZOBRIST[old_castling] ^ CASTLING_ZOBRIST[new_castling]
        new_ep = to if is_double else -1
        h ^= EP_ZOBRIST[0 if old_ep == -1 else (old_ep & 7) + 1] ^ EP_ZOBRIST[0 if new_ep == -1 else (new_ep & 7) + 1]
        h ^= SIDE_ZOBRIST
        self.hash = h
        self.castling = new_castling
        self.ep = new_ep
        self.halfmove = 0 if (TYPE[piece] == 1 or captured) else old_half + 1
        self.side ^= 1
        self.hash_counts[h] = self.hash_counts.get(h, 0) + 1

    def make_null(self):
        old_castling = self.castling
        old_ep = self.ep
        old_half = self.halfmove
        old_hash = self.hash
        self.undo.append((0, 0, old_castling, old_ep, old_half, -1, old_hash))
        h = old_hash ^ EP_ZOBRIST[0 if old_ep == -1 else (old_ep & 7) + 1] ^ EP_ZOBRIST[0] ^ SIDE_ZOBRIST
        self.hash = h
        self.ep = -1
        self.halfmove = old_half + 1
        self.side ^= 1
        self.hash_counts[h] = self.hash_counts.get(h, 0) + 1

    def unmake_move(self):
        move, captured, old_castling, old_ep, old_half, cap_sq, old_hash = self.undo.pop()
        cnt = self.hash_counts.get(self.hash, 0) - 1
        if cnt <= 0:
            self.hash_counts.pop(self.hash, None)
        else:
            self.hash_counts[self.hash] = cnt
        self.side ^= 1
        self.castling = old_castling
        self.ep = old_ep
        self.halfmove = old_half
        self.hash = old_hash
        if move == 0:
            return
        frm = move & 63
        to = (move >> 6) & 63
        promo = (move >> 12) & 7
        is_ep = (move >> 16) & 1
        is_castle = (move >> 18) & 1
        board = self.board
        piece_on_to = board[to]
        white = piece_on_to <= 6
        mover = 0 if white else 1
        if promo:
            mover_piece = 1 if white else 7
        else:
            mover_piece = piece_on_to
        if is_castle:
            if to == 6:
                rf, rt, rp = 7, 5, 4
            elif to == 2:
                rf, rt, rp = 0, 3, 4
            elif to == 62:
                rf, rt, rp = 63, 61, 10
            else:
                rf, rt, rp = 56, 59, 10
            board[rf] = rp
            board[rt] = 0
        board[frm] = mover_piece
        board[to] = 0
        if captured:
            board[cap_sq] = captured
        if mover_piece == 6 or mover_piece == 12:
            self.king_sq[mover] = frm

    def evaluate(self):
        board = self.board
        score = 0
        pawn_file_w = [0] * 8
        pawn_file_b = [0] * 8
        w_bishops = b_bishops = 0
        w_queens = b_queens = 0
        w_rooks = b_rooks = 0
        w_minor = b_minor = 0
        w_king = 4; b_king = 60
        for sq in range(64):
            p = board[sq]
            if p == 0:
                continue
            pt = TYPE[p]
            if p <= 6:
                if pt == 6:
                    w_king = sq
                else:
                    score += VAL[p] + PST[pt][sq]
                if pt == 1:
                    pawn_file_w[sq & 7] |= (1 << (sq >> 3))
                elif pt == 3:
                    w_bishops += 1; w_minor += 1
                elif pt == 2:
                    w_minor += 1
                elif pt == 5:
                    w_queens += 1
                elif pt == 4:
                    w_rooks += 1
            else:
                if pt == 6:
                    b_king = sq
                else:
                    score -= VAL[p] + PST[pt][sq ^ 56]
                if pt == 1:
                    pawn_file_b[sq & 7] |= (1 << (sq >> 3))
                elif pt == 3:
                    b_bishops += 1; b_minor += 1
                elif pt == 2:
                    b_minor += 1
                elif pt == 5:
                    b_queens += 1
                elif pt == 4:
                    b_rooks += 1
        endgame = (w_queens + b_queens == 0) or (w_queens + b_queens <= 2 and w_rooks + b_rooks == 0 and w_minor + b_minor <= 6)
        if endgame:
            score += KING_EG_PST[w_king]
            score -= KING_EG_PST[b_king ^ 56]
        else:
            score += KING_MG_PST[w_king]
            score -= KING_MG_PST[b_king ^ 56]
        if w_bishops >= 2:
            score += 30
        if b_bishops >= 2:
            score -= 30
        for f in range(8):
            wm = pawn_file_w[f]; bm = pawn_file_b[f]
            if wm:
                cnt = wm.bit_count()
                if cnt > 1:
                    score -= (cnt - 1) * 12
                if (f == 0 or pawn_file_w[f - 1] == 0) and (f == 7 or pawn_file_w[f + 1] == 0):
                    score -= cnt * 10
                # passed
                neigh = 0
                if f > 0: neigh |= bm
                # actually need adjacent files, not same; fix below
                neigh = 0
                if f > 0: neigh |= pawn_file_b[f - 1]
                if f < 7: neigh |= pawn_file_b[f + 1]
                m = wm
                while m:
                    lsb = m & -m
                    rank = lsb.bit_length() - 1
                    if rank < 7 and (neigh >> (rank + 1)) == 0:
                        score += PASSED_BONUS[rank]
                    m ^= lsb
            if bm:
                cnt = bm.bit_count()
                if cnt > 1:
                    score -= (cnt - 1) * 12
                if (f == 0 or pawn_file_b[f - 1] == 0) and (f == 7 or pawn_file_b[f + 1] == 0):
                    score -= cnt * 10
                neigh = 0
                if f > 0: neigh |= pawn_file_w[f - 1]
                if f < 7: neigh |= pawn_file_w[f + 1]
                m = bm
                while m:
                    lsb = m & -m
                    rank = lsb.bit_length() - 1
                    if rank > 0 and (neigh & ((1 << rank) - 1)) == 0:
                        score -= PASSED_BONUS[7 - rank]
                    m ^= lsb
        return score

    def evaluate_side(self):
        v = self.evaluate()
        return v if self.side == 0 else -v

    def check_time(self):
        if self.stop_flag:
            raise SearchTimeout()
        if time.monotonic() >= self.deadline:
            raise SearchTimeout()
        try:
            r, _, _ = select.select([sys.stdin], [], [], 0)
            if r:
                line = sys.stdin.readline()
                if line:
                    cmd = line.strip()
                    if not cmd:
                        return
                    low = cmd.lower()
                    if low == 'stop':
                        self.stop_flag = True
                        raise SearchTimeout()
                    if low == 'quit':
                        self.stop_flag = True
                        self.quit_requested = True
                        raise SearchTimeout()
                    self.pending_lines.append(cmd)
        except SearchTimeout:
            raise
        except Exception:
            pass

    def order_moves(self, moves, tt_move, ply):
        if len(moves) <= 1:
            return moves
        board = self.board
        side = self.side
        hist = self.history[side]
        scored = []
        killer0 = self.killers[ply][0] if ply < len(self.killers) else 0
        killer1 = self.killers[ply][1] if ply < len(self.killers) else 0
        for move in moves:
            if move == tt_move:
                s = 10000000
            elif (move >> 15) & 1 or (move >> 12) & 7:
                to = (move >> 6) & 63
                if (move >> 16) & 1:
                    victim_val = 100
                else:
                    victim = board[to]
                    victim_val = VAL[victim] if victim else 0
                attacker_val = VAL[board[move & 63]]
                s = 100000 + victim_val * 10 - attacker_val // 10
                if (move >> 12) & 7:
                    s += 9000
            elif move == killer0:
                s = 80000
            elif move == killer1:
                s = 70000
            else:
                s = hist[move & 63][(move >> 6) & 63]
            scored.append((s, move))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [m for _, m in scored]

    def quiescence(self, alpha, beta, ply):
        self.nodes += 1
        if ply > self.seldepth:
            self.seldepth = ply
        if (self.nodes & 2047) == 0:
            self.check_time()
        if ply > 0 and (self.halfmove >= 100 or self.hash_counts.get(self.hash, 0) >= 3):
            return 0
        in_check = self.is_attacked(self.king_sq[self.side], by_white=(self.side ^ 1 == 0))
        if in_check:
            moves = self.gen_legal(False)
            if not moves:
                return -MATE + ply
            moves = self.order_moves(moves, 0, ply)
            for move in moves:
                self.make_move(move)
                try:
                    score = -self.quiescence(-beta, -alpha, ply + 1)
                finally:
                    self.unmake_move()
                if score > alpha:
                    alpha = score
                    if alpha >= beta:
                        break
            return alpha
        stand_pat = self.evaluate_side()
        if stand_pat >= beta:
            return beta
        if stand_pat > alpha:
            alpha = stand_pat
        moves = self.gen_legal(True)
        if not moves:
            return alpha
        moves = self.order_moves(moves, 0, ply)
        for move in moves:
            # delta pruning
            if not ((move >> 12) & 7):
                to = (move >> 6) & 63
                if (move >> 16) & 1:
                    victim_val = 100
                else:
                    victim = self.board[to]
                    victim_val = VAL[victim] if victim else 0
                if stand_pat + victim_val + 100 <= alpha:
                    continue
            self.make_move(move)
            try:
                score = -self.quiescence(-beta, -alpha, ply + 1)
            finally:
                self.unmake_move()
            if score > alpha:
                alpha = score
                if alpha >= beta:
                    break
        return alpha

    def search(self, depth, alpha, beta, ply):
        self.nodes += 1
        if (self.nodes & 2047) == 0:
            self.check_time()
        if ply > 0 and (self.halfmove >= 100 or self.hash_counts.get(self.hash, 0) >= 3):
            return 0
        if depth <= 0:
            return self.quiescence(alpha, beta, ply)
        if ply > 200:
            return self.evaluate_side()
        # TT probe
        tt_move = 0
        tt_entry = self.tt[self.hash & self.tt_mask]
        if tt_entry is not None:
            tt_move = tt_entry[3]
            if tt_entry[0] >= depth:
                val = tt_entry[2]
                if val > MATE - 1000:
                    val -= ply
                elif val < -MATE + 1000:
                    val += ply
                flag = tt_entry[1]
                if flag == 0:  # exact
                    return val
                elif flag == 1:  # lower
                    if val > alpha: alpha = val
                elif flag == 2:  # upper
                    if val < beta: beta = val
                if alpha >= beta:
                    return val
        in_check = self.is_attacked(self.king_sq[self.side], by_white=(self.side ^ 1 == 0))
        if in_check:
            depth += 1
        static_eval = None
        # Null move pruning
        if depth >= 3 and not in_check and ply > 0:
            # require a non-pawn, non-king piece
            has_major_minor = False
            for p in self.board:
                if p and (p <= 6) == (self.side == 0) and TYPE[p] not in (1, 6):
                    has_major_minor = True
                    break
            if has_major_minor:
                static_eval = self.evaluate_side()
                if static_eval >= beta:
                    R = 3 if depth >= 6 else 2
                    self.make_null()
                    try:
                        score = -self.search(depth - 1 - R, -beta, -beta + 1, ply + 1)
                    finally:
                        self.unmake_move()
                    if score >= beta:
                        return beta
        if depth <= 2 and not in_check and static_eval is None:
            static_eval = self.evaluate_side()
        moves = self.gen_legal(False)
        if not moves:
            return -MATE + ply if in_check else 0
        moves = self.order_moves(moves, tt_move, ply)
        orig_alpha = alpha
        best_value = -INF
        best_move = 0
        killer_ply = self.killers[ply] if ply < len(self.killers) else None
        for i, move in enumerate(moves):
            is_cap = bool((move >> 15) & 1)
            is_promo = bool((move >> 12) & 7)
            # futility
            if i > 0 and depth <= 2 and not in_check and not is_cap and not is_promo and static_eval is not None:
                if static_eval + 100 * depth <= alpha:
                    continue
            self.make_move(move)
            try:
                _score = self._search_child(depth, i, move, alpha, beta, ply, in_check, static_eval)
            finally:
                self.unmake_move()
            score = _score
            if score > best_value:
                best_value = score
                best_move = move
            if score > alpha:
                alpha = score
                if alpha >= beta:
                    if not is_cap and not is_promo and killer_ply is not None:
                        if killer_ply[0] != move:
                            killer_ply[1] = killer_ply[0]
                            killer_ply[0] = move
                        self.history[self.side][move & 63][(move >> 6) & 63] += depth * depth
                    break
        # store TT
        store_val = best_value
        if store_val > MATE - 1000:
            store_val += ply
        elif store_val < -MATE + 1000:
            store_val -= ply
        if best_value <= orig_alpha:
            flag = 2
        elif best_value >= beta:
            flag = 1
        else:
            flag = 0
        old = self.tt[self.hash & self.tt_mask]
        if old is None or depth >= old[0]:
            self.tt[self.hash & self.tt_mask] = (depth, flag, store_val, best_move)
        return alpha


    def _search_child(self, depth, i, move, alpha, beta, ply, in_check, static_eval):
        is_cap = bool((move >> 15) & 1)
        is_promo = bool((move >> 12) & 7)
        killer_ply = self.killers[ply] if ply < len(self.killers) else None
        if i == 0:
            score = -self.search(depth - 1, -beta, -alpha, ply + 1)
        else:
            reduced = False
            if depth >= 3 and i >= 3 and not in_check and not is_cap and not is_promo:
                if killer_ply is None or (move != killer_ply[0] and move != killer_ply[1]):
                    reduction = 1 if i < 6 else 2
                    if depth >= 6:
                        reduction += 1
                    nd = depth - 1 - reduction
                    if nd < 1:
                        nd = 1
                    score = -self.search(nd, -alpha - 1, -alpha, ply + 1)
                    reduced = True
                    if score > alpha and score < beta:
                        score = -self.search(depth - 1, -alpha - 1, -alpha, ply + 1)
            if not reduced:
                score = -self.search(depth - 1, -alpha - 1, -alpha, ply + 1)
            if score > alpha and score < beta:
                score = -self.search(depth - 1, -beta, -alpha, ply + 1)
        return score

    def search_root(self, depth, prev_best):
        moves = self.gen_legal(False)
        if not moves:
            return None, 0
        moves = self.order_moves(moves, prev_best, 0)
        alpha = -INF; beta = INF
        best_move = moves[0]
        best_score = -INF
        for i, move in enumerate(moves):
            self.make_move(move)
            try:
                if i == 0:
                    score = -self.search(depth - 1, -beta, -alpha, 1)
                else:
                    score = -self.search(depth - 1, -alpha - 1, -alpha, 1)
                    if score > alpha and score < beta:
                        score = -self.search(depth - 1, -beta, -alpha, 1)
            finally:
                self.unmake_move()
            if score > best_score:
                best_score = score
                best_move = move
            if score > alpha:
                alpha = score
        return best_move, best_score

    def iterative_deepening(self, max_depth, deadline):
        self.deadline = deadline
        self.stop_flag = False
        self.nodes = 0
        self.seldepth = 0
        legal = self.gen_legal(False)
        if not legal:
            return 0
        if len(legal) == 1:
            return legal[0]
        best_move = legal[0]
        best_score = 0
        start = time.monotonic()
        try:
            for depth in range(1, max_depth + 1):
                if time.monotonic() >= deadline:
                    break
                move, score = self.search_root(depth, best_move)
                if move is not None:
                    best_move = move
                    best_score = score
                elapsed = time.monotonic() - start
                nps = int(self.nodes / elapsed) if elapsed > 0 else 0
                try:
                    print(f"info depth {depth} score cp {score if abs(score) < MATE-1000 else 0} nodes {self.nodes} seldepth {self.seldepth} time {int(elapsed*1000)} nps {nps}", flush=True)
                except Exception:
                    pass
                if abs(score) > MATE - 1000:
                    break
                # if time used is more than half remaining and depth >=4, next iteration likely too slow - let timeout handle, but avoid waste if very little time left
                if elapsed > 0 and deadline - time.monotonic() < elapsed * 0.5 and depth >= 4:
                    # still try? break to be safe when remaining is tiny fraction
                    if deadline - time.monotonic() < 0.05:
                        break
        except SearchTimeout:
            pass
        return best_move

    def apply_uci_move(self, s):
        if len(s) < 4:
            return
        try:
            frm = (int(s[1]) - 1) * 8 + (ord(s[0]) - 97)
            to = (int(s[3]) - 1) * 8 + (ord(s[2]) - 97)
            promo = 0
            if len(s) >= 5:
                promo = {'q': 5, 'r': 4, 'b': 3, 'n': 2}.get(s[4].lower(), 0)
        except Exception:
            return
        moves = self.gen_legal(False)
        for m in moves:
            if (m & 63) == frm and ((m >> 6) & 63) == to and ((m >> 12) & 7) == promo:
                self.make_move(m)
                return
        for m in moves:
            if (m & 63) == frm and ((m >> 6) & 63) == to:
                self.make_move(m)
                return

    def perft(self, depth):
        if depth == 0:
            return 1
        moves = self.gen_legal(False)
        if depth == 1:
            return len(moves)
        total = 0
        for m in moves:
            self.make_move(m)
            total += self.perft(depth - 1)
            self.unmake_move()
        return total

def main():
    eng = Engine()
    out = sys.stdout
    pending = []
    while True:
        if pending:
            line = pending.pop(0)
        else:
            try:
                line = sys.stdin.readline()
            except Exception:
                break
            if not line:
                break
        if eng.pending_lines:
            pending = eng.pending_lines
            eng.pending_lines = []
            continue
        if not line:
            break
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        cmd = parts[0].lower()
        if cmd == 'quit':
            break
        elif cmd == 'uci':
            print("id name Baccala", flush=True)
            print("id author Baccala", flush=True)
            print("uciok", flush=True)
        elif cmd == 'isready':
            print("readyok", flush=True)
        elif cmd == 'ucinewgame':
            eng.load_fen(START_FEN)
            eng.tt = [None] * eng.tt_size
            eng.killers = [[0, 0] for _ in range(512)]
            eng.history = [[[0] * 64 for _ in range(64)] for _ in range(2)]
        elif cmd == 'position':
            if len(parts) >= 2 and parts[1] == 'startpos':
                eng.load_fen(START_FEN)
                idx = 2
                if idx < len(parts) and parts[idx] == 'moves':
                    for mv in parts[idx+1:]:
                        eng.apply_uci_move(mv)
                    eng.undo.clear()
            elif len(parts) >= 3 and parts[1] == 'fen':
                # fen fields are tokens until 'moves' (usually 6, tolerate fewer)
                idx = 2
                fen_parts = []
                while idx < len(parts) and parts[idx] != 'moves' and len(fen_parts) < 6:
                    fen_parts.append(parts[idx]); idx += 1
                eng.load_fen(' '.join(fen_parts))
                if idx < len(parts) and parts[idx] == 'moves':
                    for mv in parts[idx+1:]:
                        eng.apply_uci_move(mv)
                    eng.undo.clear()
        elif cmd == 'go':
            start = time.monotonic()
            max_depth = 64
            deadline = start + 5.0
            if 'infinite' in parts:
                deadline = start + 3600.0
                max_depth = 64
            elif 'movetime' in parts:
                try:
                    mt = int(parts[parts.index('movetime') + 1])
                except Exception:
                    mt = 1000
                deadline = start + max(0.01, mt / 1000.0 - 0.005)
            elif 'depth' in parts:
                try:
                    max_depth = int(parts[parts.index('depth') + 1])
                except Exception:
                    max_depth = 64
                deadline = start + 300.0
            else:
                wtime = btime = winc = binc = 0
                movestogo = 0
                if 'wtime' in parts:
                    try: wtime = int(parts[parts.index('wtime') + 1])
                    except Exception: pass
                if 'btime' in parts:
                    try: btime = int(parts[parts.index('btime') + 1])
                    except Exception: pass
                if 'winc' in parts:
                    try: winc = int(parts[parts.index('winc') + 1])
                    except Exception: pass
                if 'binc' in parts:
                    try: binc = int(parts[parts.index('binc') + 1])
                    except Exception: pass
                if 'movestogo' in parts:
                    try: movestogo = int(parts[parts.index('movestogo') + 1])
                    except Exception: pass
                if wtime or btime:
                    if eng.side == 0:
                        time_left = wtime; inc = winc
                    else:
                        time_left = btime; inc = binc
                    denom = movestogo if movestogo else 30
                    alloc_ms = time_left / denom + inc * 0.8
                    if time_left > 2000:
                        alloc_ms = min(alloc_ms, time_left * 0.4)
                    else:
                        alloc_ms = min(alloc_ms, time_left * 0.8)
                    alloc_ms = max(20.0, alloc_ms)
                    if time_left > 100:
                        alloc_ms = min(alloc_ms, time_left - 50)
                    deadline = start + max(0.01, alloc_ms / 1000.0 - 0.005)
                else:
                    deadline = start + 5.0
            eng.quit_requested = False
            best = eng.iterative_deepening(max_depth, deadline)
            # safety net: never print an illegal move
            if best:
                legal = eng.gen_legal(False)
                if best not in legal:
                    best = legal[0] if legal else 0
            if best:
                print(f"bestmove {move_to_uci(best)}", flush=True)
            else:
                print("bestmove 0000", flush=True)
            if eng.quit_requested:
                break
        elif cmd == 'stop':
            eng.stop_flag = True
        elif cmd == 'perft':
            try:
                d = int(parts[1])
            except Exception:
                d = 3
            t0 = time.monotonic()
            n = eng.perft(d)
            print(f"Nodes {n} Time {int((time.monotonic()-t0)*1000)}ms", flush=True)
        elif cmd in ('setoption', 'debug', 'register', 'ponderhit'):
            pass
        else:
            pass

if __name__ == '__main__':
    main()
