import sys, time, random, math

MATE = 100000
INF = 1000000

PAWN = 1
KNIGHT = 2
BISHOP = 3
ROOK = 4
QUEEN = 5
KING = 6

PIECE_VAL = [0, 100, 320, 330, 500, 900, 0]

PST_PAWN = [
    0,   0,   0,   0,   0,   0,   0,   0,
    5,  10,  10,  10,  10,  10,  10,   5,
    5,  15,  20,  30,  30,  20,  15,   5,
    0,  15,  20,  30,  30,  20,  15,   0,
    0,  20,  30,  40,  40,  30,  20,   0,
    0,  15,  20,  30,  30,  20,  15,   0,
    5,  10,  15,  20,  20,  15,  10,   5,
    0,   0,   0,   0,   0,   0,   0,   0
]
PST_KNIGHT = [
    -50, -40, -30, -30, -30, -30, -40, -50,
    -40, -20,   0,   0,   0,   0, -20, -40,
    -30,   0,  10,  15,  15,  10,   0, -30,
    -30,   5,  15,  20,  20,  15,   5, -30,
    -30,   0,  15,  20,  20,  15,   0, -30,
    -30,   5,  10,  15,  15,  10,   5, -30,
    -40, -20,   0,   5,   5,   0, -20, -40,
    -50, -40, -30, -30, -30, -30, -40, -50
]
PST_BISHOP = [
    -20, -10, -10, -10, -10, -10, -10, -20,
    -10,   0,   0,   0,   0,   0,   0, -10,
    -10,   0,  10,  10,  10,  10,   0, -10,
    -10,   0,  10,  10,  10,  10,   0, -10,
    -10,   0,  10,  10,  10,  10,   0, -10,
    -10,   0,   0,   0,   0,   0,   0, -10,
    -10,   0,   0,   0,   0,   0,   0, -10,
    -20, -10, -10, -10, -10, -10, -10, -20
]
PST_ROOK = [
    0,   0,   0,   0,   0,   0,   0,   0,
    5,  10,  10,  10,  10,  10,  10,   5,
    -5,   0,   0,   0,   0,   0,   0,  -5,
    -5,   0,   0,   0,   0,   0,   0,  -5,
    -5,   0,   0,   0,   0,   0,   0,  -5,
    -5,   0,   0,   0,   0,   0,   0,  -5,
    -5,   0,   0,   0,   0,   0,   0,  -5,
    0,   0,   0,   5,   5,   0,   0,   0
]
PST_QUEEN = [
    -20, -10, -10,  -5,  -5, -10, -10, -20,
    -10,   0,   0,   0,   0,   0,   0, -10,
    -10,   0,   5,   5,   5,   5,   0, -10,
    -5,   0,   5,   5,   5,   5,   0,  -5,
    0,   0,   5,   5,   5,   5,   0,   0,
    -10,   5,   5,   5,   5,   5,   0, -10,
    -10,   0,   5,   0,   0,   0,   0, -10,
    -20, -10, -10,  -5,  -5, -10, -10, -20
]
PST_KING = [
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -20, -30, -30, -40, -40, -30, -30, -20,
    -10, -20, -20, -20, -20, -20, -20, -10,
    20,  20,   0,   0,   0,   0,  20,  20,
    20,  30,  10,   0,   0,   10,  30,  20
]

PST = {PAWN: PST_PAWN, KNIGHT: PST_KNIGHT, BISHOP: PST_BISHOP,
       ROOK: PST_ROOK, QUEEN: PST_QUEEN, KING: PST_KING}

def _in_board(sq):
    return 0 <= sq < 128 and not (sq & 0x88)

KNIGHT_ATT = [ [] for _ in range(128) ]
KING_ATT = [ [] for _ in range(128) ]

for sq in range(128):
    if _in_board(sq):
        f = sq & 7
        r = sq >> 4
        for df, dr in ((1,2),(2,1),(2,-1),(1,-2),(-1,-2),(-2,-1),(-2,1),(-1,2)):
            nf, nr = f+df, r+dr
            if 0 <= nf < 8 and 0 <= nr < 8:
                KNIGHT_ATT[sq].append((nr<<4) | nf)
        for df in (-1,0,1):
            for dr in (-1,0,1):
                if df==0 and dr==0: continue
                nf, nr = f+df, r+dr
                if 0 <= nf < 8 and 0 <= nr < 8:
                    KING_ATT[sq].append((nr<<4) | nf)

class Timeout(Exception):
    pass

class Engine:
    def __init__(self):
        self.board = [0]*128
        self.turn = 1
        self.castling = 0
        self.ep = -1
        self.halfmove = 0
        self.fullmove = 1
        self.history = []
        self.king_sq = [4, 116]
        self.stop_flag = False
        self.deadline = float('inf')
        self.move_start = 0.0
        self.movetime = 0
        self.depth_limit = 64
        self.infinite = False
        self.game_history = []
        self.last_move_uci = None
        self.wtime = 120000
        self.btime = 120000
        self.winc = 1000
        self.binc = 1000

    def sq_name(self, sq):
        return "abcdefgh"[sq & 7] + str((sq >> 4) + 1)

    def move_to_uci(self, move):
        frm = move & 0xff
        to = (move >> 8) & 0xff
        promo = (move >> 16) & 7
        s = self.sq_name(frm) + self.sq_name(to)
        if promo:
            s += {2:'n',3:'b',4:'r',5:'q'}[promo]
        return s

    def parse_uci(self, uci):
        frm = self.sq_index(uci[0:2])
        to = self.sq_index(uci[2:4])
        promo = 0
        if len(uci) >= 5:
            promo = {'n':2,'b':3,'r':4,'q':5}[uci[4].lower()]
        return frm | (to<<8) | (promo<<16)

    def sq_index(self, s):
        f = "abcdefgh".find(s[0])
        r = int(s[1]) - 1
        return r*16 + f

    def is_attacked(self, sq, by):
        b = self.board
        if by == 1:
            for s in (sq-15, sq-17):
                if _in_board(s) and b[s] == PAWN:
                    return True
        else:
            for s in (sq+15, sq+17):
                if _in_board(s) and b[s] == PAWN+8:
                    return True
        for s in range(128):
            if sq in KNIGHT_ATT[s]:
                p = b[s]
                if by == 1 and p == KNIGHT:
                    return True
                if by == -1 and p == KNIGHT+8:
                    return True
        for s in range(128):
            if sq in KING_ATT[s]:
                p = b[s]
                if by == 1 and p == KING:
                    return True
                if by == -1 and p == KING+8:
                    return True
        want_white = (by == 1)
        for off in (1, -1, 16, -16):
            x = sq + off
            while _in_board(x):
                p = b[x]
                if p:
                    if ((p & 8) == 0) == want_white and (p & 7) in (ROOK, QUEEN):
                        return True
                    break
                x += off
        for off in (15, -15, 17, -17):
            x = sq + off
            while _in_board(x):
                p = b[x]
                if p:
                    if ((p & 8) == 0) == want_white and (p & 7) in (BISHOP, QUEEN):
                        return True
                    break
                x += off
        return False

    def in_check(self):
        if self.turn == 1:
            return self.is_attacked(self.king_sq[0], -1)
        else:
            return self.is_attacked(self.king_sq[1], 1)

    def gen_pseudo(self, captures_only=False):
        b = self.board
        moves = []
        us = self.turn
        if us == 1:
            # Pawns
            for sq in range(128):
                if b[sq] != PAWN:
                    continue
                one = sq + 16
                if one < 128 and b[one] == 0:
                    if one >= 112:
                        for promo in (QUEEN, ROOK, BISHOP, KNIGHT):
                            moves.append(sq | (one<<8) | (promo<<16))
                    else:
                        moves.append(sq | (one<<8))
                        if 16 <= sq < 24 and b[sq+32] == 0:
                            moves.append(sq | ((sq+32)<<8))
                for d in (15, 17):
                    to = sq + d
                    if not _in_board(to): continue
                    t = b[to]
                    if t != 0 and (t & 8):
                        if to >= 112:
                            for promo in (QUEEN, ROOK, BISHOP, KNIGHT):
                                moves.append(sq | (to<<8) | (promo<<16))
                        else:
                            moves.append(sq | (to<<8))
                    elif self.ep == to and t == 0 and not captures_only:
                        moves.append(sq | (to<<8))
            # Knights
            for sq in range(128):
                if b[sq] != KNIGHT:
                    continue
                for to in KNIGHT_ATT[sq]:
                    t = b[to]
                    if t == 0:
                        if not captures_only: moves.append(sq | (to<<8))
                    else:
                        if (t & 8): moves.append(sq | (to<<8))
            # Bishops
            for sq in range(128):
                if b[sq] != BISHOP:
                    continue
                for off in (15,-15,17,-17):
                    to = sq + off
                    while _in_board(to):
                        t = b[to]
                        if t == 0:
                            if not captures_only: moves.append(sq | (to<<8))
                        else:
                            if (t & 8): moves.append(sq | (to<<8))
                            break
                        to += off
            # Rooks
            for sq in range(128):
                if b[sq] != ROOK:
                    continue
                for off in (1,-1,16,-16):
                    to = sq + off
                    while _in_board(to):
                        t = b[to]
                        if t == 0:
                            if not captures_only: moves.append(sq | (to<<8))
                        else:
                            if (t & 8): moves.append(sq | (to<<8))
                            break
                        to += off
            # Queens
            for sq in range(128):
                if b[sq] != QUEEN:
                    continue
                for off in (15,-15,17,-17,1,-1,16,-16):
                    to = sq + off
                    while _in_board(to):
                        t = b[to]
                        if t == 0:
                            if not captures_only: moves.append(sq | (to<<8))
                        else:
                            if (t & 8): moves.append(sq | (to<<8))
                            break
                        to += off
            # King
            for sq in range(128):
                if b[sq] != KING:
                    continue
                for to in KING_ATT[sq]:
                    t = b[to]
                    if t == 0:
                        if not captures_only: moves.append(sq | (to<<8))
                    else:
                        if (t & 8): moves.append(sq | (to<<8))
                if sq == 4:
                    if (self.castling & 1) and b[5]==0 and b[6]==0 and b[7]==ROOK:
                        if not self.is_attacked(4,-1) and not self.is_attacked(5,-1) and not self.is_attacked(6,-1):
                            moves.append(4 | (6<<8))
                    if (self.castling & 2) and b[1]==0 and b[2]==0 and b[3]==0 and b[0]==ROOK:
                        if not self.is_attacked(4,-1) and not self.is_attacked(3,-1) and not self.is_attacked(2,-1):
                            moves.append(4 | (2<<8))
        else:
            # Black to move
            for sq in range(128):
                if b[sq] != PAWN+8:
                    continue
                one = sq - 16
                if one >= 0 and b[one] == 0:
                    if one < 8:
                        for promo in (QUEEN, ROOK, BISHOP, KNIGHT):
                            moves.append(sq | (one<<8) | (promo<<16))
                    else:
                        moves.append(sq | (one<<8))
                        if 96 <= sq < 104 and b[sq-32] == 0:
                            moves.append(sq | ((sq-32)<<8))
                for d in (-15, -17):
                    to = sq + d
                    if not _in_board(to): continue
                    t = b[to]
                    if t != 0 and not (t & 8):
                        if to < 8:
                            for promo in (QUEEN, ROOK, BISHOP, KNIGHT):
                                moves.append(sq | (to<<8) | (promo<<16))
                        else:
                            moves.append(sq | (to<<8))
                    elif self.ep == to and t == 0 and not captures_only:
                        moves.append(sq | (to<<8))
            for sq in range(128):
                if b[sq] != KNIGHT+8:
                    continue
                for to in KNIGHT_ATT[sq]:
                    t = b[to]
                    if t == 0:
                        if not captures_only: moves.append(sq | (to<<8))
                    else:
                        if not (t & 8): moves.append(sq | (to<<8))
            for sq in range(128):
                if b[sq] != BISHOP+8:
                    continue
                for off in (15,-15,17,-17):
                    to = sq + off
                    while _in_board(to):
                        t = b[to]
                        if t == 0:
                            if not captures_only: moves.append(sq | (to<<8))
                        else:
                            if not (t & 8): moves.append(sq | (to<<8))
                            break
                        to += off
            for sq in range(128):
                if b[sq] != ROOK+8:
                    continue
                for off in (1,-1,16,-16):
                    to = sq + off
                    while _in_board(to):
                        t = b[to]
                        if t == 0:
                            if not captures_only: moves.append(sq | (to<<8))
                        else:
                            if not (t & 8): moves.append(sq | (to<<8))
                            break
                        to += off
            for sq in range(128):
                if b[sq] != QUEEN+8:
                    continue
                for off in (15,-15,17,-17,1,-1,16,-16):
                    to = sq + off
                    while _in_board(to):
                        t = b[to]
                        if t == 0:
                            if not captures_only: moves.append(sq | (to<<8))
                        else:
                            if not (t & 8): moves.append(sq | (to<<8))
                            break
                        to += off
            for sq in range(128):
                if b[sq] != KING+8:
                    continue
                for to in KING_ATT[sq]:
                    t = b[to]
                    if t == 0:
                        if not captures_only: moves.append(sq | (to<<8))
                    else:
                        if not (t & 8): moves.append(sq | (to<<8))
                if sq == 116:
                    if (self.castling & 4) and b[117]==0 and b[118]==0 and b[119]==ROOK+8:
                        if not self.is_attacked(116,1) and not self.is_attacked(117,1) and not self.is_attacked(118,1):
                            moves.append(116 | (118<<8))
                    if (self.castling & 8) and b[113]==0 and b[114]==0 and b[115]==0 and b[112]==ROOK+8:
                        if not self.is_attacked(116,1) and not self.is_attacked(115,1) and not self.is_attacked(114,1):
                            moves.append(116 | (114<<8))
        return moves

    def legal_moves(self):
        res = []
        for m in self.gen_pseudo():
            if self.make_move(m):
                res.append(m)
                self.unmake_move()
        return res

    def perft(self, depth):
        if depth == 0:
            return 1
        nodes = 0
        for m in self.gen_pseudo():
            if self.make_move(m):
                nodes += self.perft(depth-1)
                self.unmake_move()
        return nodes

    def make_move(self, move):
        b = self.board
        frm = move & 0xff
        to = (move >> 8) & 0xff
        promo = (move >> 16) & 7
        piece = b[frm]
        captured = b[to]
        us_color = -1 if (piece & 8) else 1
        if captured == 0 and (piece & 7) == PAWN and self.ep == to:
            captured_sq = to - 16 if us_color == 1 else to + 16
        else:
            captured_sq = to
        castle = (piece & 7 == KING) and abs(to - frm) == 2
        undo = (frm, to, captured, captured_sq, piece, promo, self.ep, self.castling,
                self.halfmove, self.fullmove, self.king_sq[0], self.king_sq[1], castle)
        if captured_sq != to:
            b[captured_sq] = 0
        b[frm] = 0
        if promo:
            b[to] = (piece & 8) + promo
        else:
            b[to] = piece
        if castle:
            if frm == 4:
                if to == 6:
                    b[7] = 0; b[5] = ROOK
                else:
                    b[0] = 0; b[3] = ROOK
            else:
                if to == 118:
                    b[119] = 0; b[117] = ROOK+8
                else:
                    b[112] = 0; b[115] = ROOK+8
        nc = self.castling
        if piece & 7 == KING:
            nc &= ~3 if us_color == 1 else ~12
        if frm == 7: nc &= ~1
        elif frm == 0: nc &= ~2
        elif frm == 119: nc &= ~4
        elif frm == 112: nc &= ~8
        if captured_sq == 7: nc &= ~1
        elif captured_sq == 0: nc &= ~2
        elif captured_sq == 119: nc &= ~4
        elif captured_sq == 112: nc &= ~8
        nep = -1
        if (piece & 7) == PAWN:
            if us_color == 1 and to - frm == 32:
                nep = frm + 16
            elif us_color == -1 and frm - to == 32:
                nep = frm - 16
        if (piece & 7) == PAWN or captured != 0:
            nhalf = 0
        else:
            nhalf = self.halfmove + 1
        nfull = self.fullmove + (1 if us_color == -1 else 0)
        nk0, nk1 = self.king_sq
        if piece & 7 == KING:
            if us_color == 1: nk0 = to
            else: nk1 = to
        self.turn = -self.turn
        self.castling = nc
        self.ep = nep
        self.halfmove = nhalf
        self.fullmove = nfull
        self.king_sq[0] = nk0; self.king_sq[1] = nk1
        if self.is_attacked(self.king_sq[0 if us_color==1 else 1], -us_color):
            self._unmake(undo)
            return False
        self.history.append(undo)
        return True

    def _unmake(self, undo):
        frm, to, captured, captured_sq, piece, promo, old_ep, old_castle, old_half, old_full, old_k0, old_k1, castle = undo
        b = self.board
        b[frm] = piece
        b[to] = 0
        if captured != 0:
            b[captured_sq] = captured
        if castle:
            if frm == 4:
                if to == 6:
                    b[5] = 0; b[7] = ROOK
                else:
                    b[3] = 0; b[0] = ROOK
            else:
                if to == 118:
                    b[117] = 0; b[119] = ROOK+8
                else:
                    b[115] = 0; b[112] = ROOK+8
        self.turn = -self.turn
        self.castling = old_castle
        self.ep = old_ep
        self.halfmove = old_half
        self.fullmove = old_full
        self.king_sq[0] = old_k0; self.king_sq[1] = old_k1

    def unmake_move(self):
        self._unmake(self.history.pop())

    def board_to_fen(self):
        ranks = []
        for r in range(7, -1, -1):
            row = ""
            empty = 0
            for f in range(8):
                sq = r*16 + f
                p = self.board[sq]
                if p == 0:
                    empty += 1
                else:
                    if empty:
                        row += str(empty); empty=0
                    row += {1:'P',2:'N',3:'B',4:'R',5:'Q',6:'K',9:'p',10:'n',11:'b',12:'r',13:'q',14:'k'}[p]
            if empty: row += str(empty)
            ranks.append(row)
        return "/".join(ranks) + " " + ("w" if self.turn==1 else "b") + " " + self.castling_str() + " " + ("-"+str(self.ep//16) if self.ep>=0 else "-") + " " + str(self.halfmove) + " " + str(self.fullmove)

    def castling_str(self):
        s = ""
        if self.castling & 1: s += "K"
        if self.castling & 2: s += "Q"
        if self.castling & 4: s += "k"
        if self.castling & 8: s += "q"
        return s if s else "-"

    def load_position(self, fen):
        self.board = [0]*128
        self.turn = 1
        self.castling = 0
        self.ep = -1
        self.halfmove = 0
        self.fullmove = 1
        self.history = []
        self.game_history = []
        parts = fen.split()
        rows = parts[0].split("/")
        for r in range(8):
            rank = 7 - r
            f = 0
            for ch in rows[r]:
                if ch.isdigit():
                    f += int(ch)
                else:
                    base = {'p':PAWN,'n':KNIGHT,'b':BISHOP,'r':ROOK,'q':QUEEN,'k':KING}[ch.lower()]
                    code = base if ch.isupper() else base + 8
                    self.board[rank*16+f] = code
                    f += 1
        if len(parts) > 2 and parts[2] != "-":
            for ch in parts[2]:
                if ch == 'K': self.castling |= 1
                elif ch == 'Q': self.castling |= 2
                elif ch == 'k': self.castling |= 4
                elif ch == 'q': self.castling |= 8
        if len(parts) > 3 and parts[3] != "-":
            self.ep = self.sq_index(parts[3])
        if len(parts) > 4: self.halfmove = int(parts[4])
        if len(parts) > 5: self.fullmove = int(parts[5])
        if len(parts) > 1 and parts[1] == 'b': self.turn = -1
        for sq in range(128):
            p = self.board[sq]
            if p == KING: self.king_sq[0] = sq
            elif p == KING+8: self.king_sq[1] = sq

    def evaluate(self):
        score = 0
        for sq in range(128):
            p = self.board[sq]
            if p == 0: continue
            idx = (sq >> 4) * 8 + (sq & 7)
            t = p & 7
            if p < 8:
                score += PIECE_VAL[t] + PST[t][idx]
            else:
                mir = (7 - idx//8)*8 + idx%8
                score -= PIECE_VAL[t] + PST[t][mir]
        return score if self.turn == 1 else -score

    def order_moves(self, moves, ply):
        killers = getattr(self, 'killers', None)
        if killers is None or ply >= len(killers):
            killers = getattr(self, 'killers', [[ ] for _ in range(128)])
            self.killers = killers
        hist = getattr(self, 'history_score', {})
        scores = []
        for m in moves:
            frm = m & 0xff
            to = (m >> 8) & 0xff
            promo = (m >> 16) & 7
            cap = self.board[to]
            if promo:
                s = 100000 + PIECE_VAL[promo]
            elif cap:
                s = 100000 + PIECE_VAL[cap & 7] * 10 - PIECE_VAL[self.board[frm] & 7]
            else:
                s = 0
                if m in killers[ply]:
                    s += 5000
                else:
                    s += hist.get(frm*128+to, 0)
            scores.append((s, m))
        scores.sort(key=lambda x: x[0], reverse=True)
        return [m for _, m in scores]

    def quiescence(self, alpha, beta, ply):
        if ply > 60:
            return self.evaluate() if self.evaluate() > alpha else alpha
        if self.stop_flag or time.monotonic() > self.deadline:
            raise Timeout()
        stand = self.evaluate()
        if stand >= beta: return beta
        if stand > alpha: alpha = stand
        moves = self.gen_pseudo(captures_only=True)
        moves = self.order_moves(moves, ply)
        for m in moves:
            if self.make_move(m):
                try:
                    score = -self.quiescence(-beta, -alpha, ply+1)
                except Timeout:
                    self.unmake_move()
                    raise
                self.unmake_move()
                if score >= beta: return beta
                if score > alpha: alpha = score
        return alpha

    def negamax(self, depth, alpha, beta, ply):
        if self.stop_flag or time.monotonic() > self.deadline:
            raise Timeout()
        if depth <= 0:
            return self.quiescence(alpha, beta, ply)
        moves = self.gen_pseudo()
        if not moves:
            if self.in_check(): return -MATE + ply
            return 0
        moves = self.order_moves(moves, ply)
        best = -INF
        for m in moves:
            if self.make_move(m):
                try:
                    score = -self.negamax(depth-1, -beta, -alpha, ply+1)
                except Timeout:
                    self.unmake_move()
                    raise
                self.unmake_move()
                if score > best:
                    best = score
                if score > alpha:
                    alpha = score
                if alpha >= beta:
                    break
        return best

    def go(self, movetime=0, depth=0, infinite=False):
        self.stop_flag = False
        self.movetime = movetime
        if movetime > 0 and depth == 0:
            depth = 64  # no depth limit, use movetime
        elif depth == 0 and movetime == 0 and not infinite:
            depth = 4
        self.depth_limit = depth
        self.infinite = infinite
        self.move_start = time.monotonic()
        self.deadline = self.move_start + self.time_limit()
        self.killers = [[ ] for _ in range(128)]
        self.history_score = {}
        best = None
        try:
            best = self._search_root(movetime, depth)
        except Timeout:
            pass
        if best is None:
            lm = self.legal_moves()
            if lm: best = lm[0]
        if best is None:
            return "0000"
        return self.move_to_uci(best)

    def _search_root(self, movetime, depth_limit):
        root_moves = self.order_moves(self.gen_pseudo(), 0)
        best = None
        best_score = -INF
        if depth_limit <= 0 or depth_limit >= 60:
            max_depth = 64
        else:
            max_depth = depth_limit
        for d in range(1, max_depth+1):
            local_best = None
            local_best_score = -INF
            local_alpha = -INF
            local_beta = INF
            try:
                for m in root_moves:
                    if self.stop_flag or time.monotonic() > self.deadline:
                        raise Timeout()
                    if not self.make_move(m):
                        continue
                    try:
                        score = -self.negamax(d-1, -local_beta, -local_alpha, 1)
                    except Timeout:
                        self.unmake_move()
                        raise
                    self.unmake_move()
                    if score > local_best_score:
                        local_best_score = score
                        local_best = m
                    if score > local_alpha:
                        local_alpha = score
            except Timeout:
                break
            if local_best is not None:
                best = local_best
                best_score = local_best_score
            if best_score > MATE - 1000:
                break
        return best

    def time_limit(self):
        if self.movetime:
            return self.movetime / 1000.0
        if self.depth_limit < 60:
            return float('inf')
        if self.infinite:
            return float('inf')
        rem = self.btime if self.turn == -1 else self.wtime
        inc = self.binc if self.turn == -1 else self.winc
        if rem <= 0: return 0.05
        t = rem * 0.8 + inc * 0.8
        if t < 0.1: t = 0.1
        if t > rem - 0.02: t = max(0.05, rem - 0.02)
        return t

    def set_position(self, fen=None, moves=None):
        if fen:
            self.load_position(fen)
        else:
            self.load_position("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
        if moves:
            for u in moves.split():
                mv = self.parse_uci(u)
                if not self.make_move(mv):
                    break

    def cmd(self, line):
        parts = line.split()
        if not parts: return
        if parts[0] == 'uci':
            print("id name Bacchial")
            print("id author test")
            print("uciok")
        elif parts[0] == 'isready':
            print("readyok")
        elif parts[0] == 'ucinewgame':
            self.game_history = []
        elif parts[0] == 'position':
            fen = None
            moves = []
            if len(parts) >= 2 and parts[1] == 'startpos':
                fen = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
                idx = 2
                if idx < len(parts) and parts[idx] == 'moves':
                    moves = parts[idx+1:]
            elif len(parts) >= 2 and parts[1] == 'fen':
                idx = 2
                fen_parts = []
                while idx < len(parts) and parts[idx] != 'moves':
                    fen_parts.append(parts[idx]); idx += 1
                fen = " ".join(fen_parts)
                if idx < len(parts) and parts[idx] == 'moves':
                    moves = parts[idx+1:]
            self.set_position(fen, " ".join(moves) if moves else None)
        elif parts[0] == 'go':
            movetime = 0; depth = 0; infinite = False
            if 'movetime' in parts:
                movetime = int(parts[parts.index('movetime')+1])
            if 'depth' in parts:
                depth = int(parts[parts.index('depth')+1])
            if 'infinite' in parts:
                infinite = True
            wtime = btime = winc = binc = 0
            if 'wtime' in parts: wtime = int(parts[parts.index('wtime')+1])
            if 'btime' in parts: btime = int(parts[parts.index('btime')+1])
            if 'winc' in parts: winc = int(parts[parts.index('winc')+1])
            if 'binc' in parts: binc = int(parts[parts.index('binc')+1])
            self.wtime = wtime; self.btime = btime; self.winc = winc; self.binc = binc
            uci = self.go(movetime, depth, infinite)
            print("bestmove " + uci)
            sys.stdout.flush()
        elif parts[0] == 'stop':
            self.stop_flag = True
        elif parts[0] == 'quit':
            pass
        elif parts[0] == 'perft':
            if len(parts) > 1:
                d = int(parts[1])
                print(self.perft(d))

def main():
    eng = Engine()
    for line in sys.stdin:
        line = line.strip()
        if not line: continue
        try:
            eng.cmd(line)
        except Exception as e:
            sys.stderr.write("error: %s\n" % e)
    sys.stdout.flush()

if __name__ == '__main__':
    main()
