import sys, os, time, select, random

# ---------- constants ----------
WP, WN, WB, WR, WQ, WK = 1, 2, 3, 4, 5, 6
BP, BN, BB, BR, BQ, BK = 7, 8, 9, 10, 11, 12
VALUES = [0, 100, 320, 330, 500, 900, 20000, 100, 320, 330, 500, 900, 20000]
FILES = 'abcdefgh'
PROMO_LETTER = ['', 'n', 'b', 'r', 'q']
PROMO_TYPE = [0, WN, WB, WR, WQ]  # by promo code 1..4
PROMO_VALUE = [0, 320, 330, 500, 900]

CAPTURE = 1
DOUBLE = 2
EP = 4
CASTLE = 8

INF = 1000000
MATE = 100000

# PSTs, rows rank8 -> rank1
PAWN_PST = [
0,0,0,0,0,0,0,0,
50,50,50,50,50,50,50,50,
10,10,20,30,30,20,10,10,
5,5,10,25,25,10,5,5,
0,0,0,20,20,0,0,0,
5,-5,-10,0,0,-10,-5,5,
5,10,10,-20,-20,10,10,5,
0,0,0,0,0,0,0,0]
KNIGHT_PST = [
-50,-40,-30,-30,-30,-30,-40,-50,
-40,-20,0,0,0,0,-20,-40,
-30,0,10,15,15,10,0,-30,
-30,5,15,20,20,15,5,-30,
-30,0,15,20,20,15,0,-30,
-30,5,10,15,15,10,5,-30,
-40,-20,0,5,5,0,-20,-40,
-50,-40,-30,-30,-30,-30,-40,-50]
BISHOP_PST = [
-20,-10,-10,-10,-10,-10,-10,-20,
-10,0,0,0,0,0,0,-10,
-10,0,5,10,10,5,0,-10,
-10,5,5,10,10,5,5,-10,
-10,0,10,10,10,10,0,-10,
-10,10,10,10,10,10,10,-10,
-10,5,0,0,0,0,5,-10,
-20,-10,-10,-10,-10,-10,-10,-20]
ROOK_PST = [
0,0,0,0,0,0,0,0,
5,10,10,10,10,10,10,5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
0,0,0,5,5,0,0,0]
QUEEN_PST = [
-20,-10,-10,-5,-5,-10,-10,-20,
-10,0,0,0,0,0,0,-10,
-10,0,5,5,5,5,0,-10,
-5,0,5,5,5,5,0,-5,
0,0,5,5,5,5,0,-5,
-10,5,5,5,5,5,0,-10,
-10,0,5,0,0,0,0,-10,
-20,-10,-10,-5,-5,-10,-10,-20]
KING_MG_PST = [
-30,-40,-40,-50,-50,-40,-40,-30,
-30,-40,-40,-50,-50,-40,-40,-30,
-30,-40,-40,-50,-50,-40,-40,-30,
-30,-40,-40,-50,-50,-40,-40,-30,
-20,-30,-30,-40,-40,-30,-30,-20,
-10,-20,-20,-20,-20,-20,-20,-10,
20,20,0,0,0,0,20,20,
20,30,10,0,0,10,30,20]
KING_EG_PST = [
-50,-40,-30,-20,-20,-30,-40,-50,
-30,-20,-10,0,0,-10,-20,-30,
-30,-10,20,30,30,20,-10,-30,
-30,-10,30,40,40,30,-10,-30,
-30,-10,30,40,40,30,-10,-30,
-30,-10,20,30,30,20,-10,-30,
-30,-30,0,0,0,0,-30,-30,
-50,-30,-30,-30,-30,-30,-30,-50]

def _make_pst(table, is_king=False):
    # return list indexed by sq (a1=0)
    arr = [0]*64
    for sq in range(64):
        arr[sq] = table[sq ^ 56]  # white perspective
    return arr

PST_W = {}
PST_W[WP] = _make_pst(PAWN_PST)
PST_W[WN] = _make_pst(KNIGHT_PST)
PST_W[WB] = _make_pst(BISHOP_PST)
PST_W[WR] = _make_pst(ROOK_PST)
PST_W[WQ] = _make_pst(QUEEN_PST)
PST_W[WK] = _make_pst(KING_MG_PST)

def _make_pst_black(table):
    arr = [0]*64
    for sq in range(64):
        arr[sq] = table[sq]  # black: index directly
    return arr

PST_B = {}
PST_B[BP] = _make_pst_black(PAWN_PST)
PST_B[BN] = _make_pst_black(KNIGHT_PST)
PST_B[BB] = _make_pst_black(BISHOP_PST)
PST_B[BR] = _make_pst_black(ROOK_PST)
PST_B[BQ] = _make_pst_black(QUEEN_PST)
PST_B[BK] = _make_pst_black(KING_EG_PST)  # placeholder replaced below

# PST by piece code, length 64, indexed by sq
PST_BY_PIECE = [None]*13
for _p, _t in [(WP, PAWN_PST), (WN, KNIGHT_PST), (WB, BISHOP_PST), (WR, ROOK_PST), (WQ, QUEEN_PST)]:
    PST_BY_PIECE[_p] = _make_pst(_t)
for _p, _t in [(BP, PAWN_PST), (BN, KNIGHT_PST), (BB, BISHOP_PST), (BR, ROOK_PST), (BQ, QUEEN_PST)]:
    PST_BY_PIECE[_p] = _make_pst_black(_t)
KING_MG_BY = [None]*13
KING_EG_BY = [None]*13
KING_MG_BY[WK] = _make_pst(KING_MG_PST)
KING_EG_BY[WK] = _make_pst(KING_EG_PST)
KING_MG_BY[BK] = _make_pst_black(KING_MG_PST)
KING_EG_BY[BK] = _make_pst_black(KING_EG_PST)

# attack tables
def _knight_moves():
    res = []
    for sq in range(64):
        f = sq & 7; r = sq >> 3; lst = []
        for df, dr in ((1,2),(2,1),(2,-1),(1,-2),(-1,-2),(-2,-1),(-2,1),(-1,2)):
            nf, nr = f+df, r+dr
            if 0 <= nf < 8 and 0 <= nr < 8:
                lst.append(nr*8+nf)
        res.append(tuple(lst))
    return res
def _king_moves():
    res = []
    for sq in range(64):
        f = sq & 7; r = sq >> 3; lst = []
        for df in (-1,0,1):
            for dr in (-1,0,1):
                if df==0 and dr==0: continue
                nf, nr = f+df, r+dr
                if 0 <= nf < 8 and 0 <= nr < 8:
                    lst.append(nr*8+nf)
        res.append(tuple(lst))
    return res

KNIGHT_MOVES = _knight_moves()
KING_MOVES = _king_moves()

def _rays():
    bishop = []
    rook = []
    for sq in range(64):
        f = sq & 7; r = sq >> 3
        brays = []
        for df, dr in ((1,1),(1,-1),(-1,1),(-1,-1)):
            ray = []
            nf, nr = f+df, r+dr
            while 0 <= nf < 8 and 0 <= nr < 8:
                ray.append(nr*8+nf); nf+=df; nr+=dr
            brays.append(tuple(ray))
        bishop.append(tuple(brays))
        rrays = []
        for df, dr in ((1,0),(-1,0),(0,1),(0,-1)):
            ray = []
            nf, nr = f+df, r+dr
            while 0 <= nf < 8 and 0 <= nr < 8:
                ray.append(nr*8+nf); nf+=df; nr+=dr
            rrays.append(tuple(ray))
        rook.append(tuple(rrays))
    return bishop, rook
BISHOP_RAYS, ROOK_RAYS = _rays()

def _pawn_attackers():
    w = []; b = []
    for sq in range(64):
        f = sq & 7; r = sq >> 3
        lst = []
        if r > 0:
            if f > 0: lst.append(sq-9)
            if f < 7: lst.append(sq-7)
        w.append(tuple(lst))
        lst = []
        if r < 7:
            if f > 0: lst.append(sq+7)
            if f < 7: lst.append(sq+9)
        b.append(tuple(lst))
    return w, b
PAWN_ATK_W, PAWN_ATK_B = _pawn_attackers()

# Zobrist
_rng = random.Random(0xBACCAC)
ZOB_PIECE = [[0]*64 for _ in range(13)]
for _p in range(1,13):
    for _sq in range(64):
        ZOB_PIECE[_p][_sq] = _rng.getrandbits(64)
ZOB_CASTLING = [_rng.getrandbits(64) for _ in range(16)]
ZOB_EP = [_rng.getrandbits(64) for _ in range(8)]
ZOB_SIDE = _rng.getrandbits(64)

class AbortSearch(Exception):
    pass

# ---------- input handling ----------
_input_buf = bytearray()
_stop_requested = False
_quit_requested = False

def poll_input():
    global _stop_requested, _quit_requested
    while True:
        try:
            r, _, _ = select.select([0], [], [], 0)
        except Exception:
            return
        if not r:
            break
        try:
            data = os.read(0, 4096)
        except Exception:
            break
        if not data:
            break
        _input_buf.extend(data)
        while b'\n' in _input_buf:
            raw, rest = _input_buf.split(b'\n', 1)
            _input_buf[:] = rest
            try:
                cmd = raw.decode(errors='ignore').strip()
            except Exception:
                continue
            if cmd == 'stop' or cmd.startswith('stop '):
                _stop_requested = True
            elif cmd == 'quit' or cmd.startswith('quit '):
                _quit_requested = True
                _stop_requested = True
        # if we got data but no newline, loop will select again (probably empty)

def readline_blocking():
    while b'\n' not in _input_buf:
        try:
            data = os.read(0, 4096)
        except Exception:
            return None
        if not data:
            return None
        _input_buf.extend(data)
    raw, rest = _input_buf.split(b'\n', 1)
    _input_buf[:] = rest
    return raw.decode(errors='ignore').strip()

def out_line(s):
    sys.stdout.write(s + '\n')
    sys.stdout.flush()

# ---------- engine ----------
class Engine:
    def __init__(self):
        self.board = [0]*64
        self.side = True  # True white to move
        self.castling = 0
        self.ep = -1
        self.halfmove = 0
        self.fullmove = 1
        self.king_pos = [4, 60]
        self.zobrist = 0
        self.undo_stack = []
        self.null_stack = []
        self.hash_stack = []
        self.hash_counts = {}
        self.tt = {}
        self.killers = [[0,0] for _ in range(128)]
        self.history = [[0]*64 for _ in range(64)]
        self.nodes = 0
        self.soft_deadline = float('inf')
        self.hard_deadline = float('inf')
        self.null_depth = 0
        self.set_startpos()

    # ----- position setup -----
    def set_startpos(self):
        self.set_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")

    def compute_zobrist(self):
        h = 0
        b = self.board
        for sq in range(64):
            p = b[sq]
            if p:
                h ^= ZOB_PIECE[p][sq]
        if self.castling:
            h ^= ZOB_CASTLING[self.castling]
        if self.ep != -1:
            h ^= ZOB_EP[self.ep & 7]
        if not self.side:
            h ^= ZOB_SIDE
        return h

    def set_fen(self, fen):
        self.board = [0]*64
        self.side = True
        self.castling = 0
        self.ep = -1
        self.halfmove = 0
        self.fullmove = 1
        self.king_pos = [4, 60]
        self.undo_stack = []
        self.null_stack = []
        self.null_depth = 0
        parts = fen.split()
        if not parts:
            return
        rows = parts[0].split('/')
        mp = {'P':WP,'N':WN,'B':WB,'R':WR,'Q':WQ,'K':WK,
              'p':BP,'n':BN,'b':BB,'r':BR,'q':BQ,'k':BK}
        r = 7
        for row in rows:
            f = 0
            for ch in row:
                if ch.isdigit():
                    f += int(ch)
                else:
                    p = mp.get(ch)
                    if p is not None:
                        sq = r*8+f
                        self.board[sq] = p
                        if p == WK: self.king_pos[0] = sq
                        elif p == BK: self.king_pos[1] = sq
                    f += 1
            r -= 1
            if r < 0: break
        if len(parts) > 1:
            self.side = (parts[1] == 'w')
        if len(parts) > 2 and parts[2] != '-':
            for ch in parts[2]:
                if ch == 'K': self.castling |= 1
                elif ch == 'Q': self.castling |= 2
                elif ch == 'k': self.castling |= 4
                elif ch == 'q': self.castling |= 8
        if len(parts) > 3 and parts[3] != '-':
            try:
                self.ep = (int(parts[3][1])-1)*8 + FILES.index(parts[3][0])
            except Exception:
                self.ep = -1
        if len(parts) > 4:
            try: self.halfmove = int(parts[4])
            except Exception: pass
        if len(parts) > 5:
            try: self.fullmove = int(parts[5])
            except Exception: pass
        self.zobrist = self.compute_zobrist()
        self.hash_stack = [self.zobrist]
        self.hash_counts = {self.zobrist: 1}

    def set_position(self, tokens):
        # tokens after 'position'
        if not tokens:
            return
        idx = 0
        if tokens[0] == 'startpos':
            self.set_startpos()
            idx = 1
        elif tokens[0] == 'fen':
            idx = 1
            fen_tokens = []
            while idx < len(tokens) and tokens[idx] != 'moves':
                fen_tokens.append(tokens[idx]); idx += 1
            self.set_fen(' '.join(fen_tokens))
        else:
            return
        if idx < len(tokens) and tokens[idx] == 'moves':
            for mv in tokens[idx+1:]:
                self.apply_uci_move(mv)

    def apply_uci_move(self, s):
        if len(s) < 4:
            return
        try:
            frm = (int(s[1])-1)*8 + FILES.index(s[0])
            to = (int(s[3])-1)*8 + FILES.index(s[2])
        except Exception:
            return
        promo = 0
        if len(s) >= 5:
            pl = s[4].lower()
            promo = {'n':1,'b':2,'r':3,'q':4}.get(pl, 0)
        for move in self.gen_pseudo():
            if (move & 63) == frm and ((move>>6) & 63) == to and ((move>>12) & 7) == promo:
                # legality check
                self.make_move(move)
                if self._mover_king_safe_after_move(move):
                    return
                self.unmake_move()
                return
        # fallback: ignore promo mismatch (e.g. underpromotion encoding), match frm/to only
        for move in self.gen_pseudo():
            if (move & 63) == frm and ((move>>6) & 63) == to:
                self.make_move(move)
                if self._mover_king_safe_after_move(move):
                    return
                self.unmake_move()
                return
        # last resort: do not crash; leave position unchanged

    def _mover_king_safe_after_move(self, move):
        # after make, side flipped; mover is opposite
        mover_white = not self.side
        ksq = self.king_pos[0] if mover_white else self.king_pos[1]
        if not (0 <= ksq < 64):
            raise RuntimeError(f"BAD king_pos {self.king_pos} move={move} board={self.board} undo={self.undo_stack[-3:]}")
        return not self.is_attacked(ksq, not mover_white)

    # ----- attack -----
    def is_attacked(self, sq, by_white):
        b = self.board
        if by_white:
            for s in PAWN_ATK_W[sq]:
                if b[s] == WP: return True
            for s in KNIGHT_MOVES[sq]:
                if b[s] == WN: return True
            for s in KING_MOVES[sq]:
                if b[s] == WK: return True
            for ray in BISHOP_RAYS[sq]:
                for s in ray:
                    p = b[s]
                    if p:
                        if p == WB or p == WQ: return True
                        break
            for ray in ROOK_RAYS[sq]:
                for s in ray:
                    p = b[s]
                    if p:
                        if p == WR or p == WQ: return True
                        break
        else:
            for s in PAWN_ATK_B[sq]:
                if b[s] == BP: return True
            for s in KNIGHT_MOVES[sq]:
                if b[s] == BN: return True
            for s in KING_MOVES[sq]:
                if b[s] == BK: return True
            for ray in BISHOP_RAYS[sq]:
                for s in ray:
                    p = b[s]
                    if p:
                        if p == BB or p == BQ: return True
                        break
            for ray in ROOK_RAYS[sq]:
                for s in ray:
                    p = b[s]
                    if p:
                        if p == BR or p == BQ: return True
                        break
        return False

    def is_in_check(self):
        ksq = self.king_pos[0] if self.side else self.king_pos[1]
        return self.is_attacked(ksq, not self.side)

    # ----- move generation -----
    def gen_pseudo(self):
        moves = []
        b = self.board
        white = self.side
        ep = self.ep
        for sq in range(64):
            p = b[sq]
            if p == 0:
                continue
            if white:
                if p > 6: continue
            else:
                if p <= 6: continue
            if p == WP:
                rank = sq >> 3; f = sq & 7
                one = sq + 8
                if rank < 7 and b[one] == 0:
                    if rank == 6:
                        for pr in (1,2,3,4):
                            moves.append(sq | (one<<6) | (pr<<12))
                    else:
                        moves.append(sq | (one<<6))
                        if rank == 1 and b[sq+16] == 0:
                            moves.append(sq | ((sq+16)<<6) | (DOUBLE<<15))
                if rank < 7:
                    if f > 0:
                        to = sq+7
                        tp = b[to]
                        if (tp > 6 and tp != BK) or to == ep:
                            if rank == 6:
                                for pr in (1,2,3,4):
                                    moves.append(sq | (to<<6) | (pr<<12) | (CAPTURE<<15))
                            else:
                                moves.append(sq | (to<<6) | (CAPTURE<<15))
                    if f < 7:
                        to = sq+9
                        tp = b[to]
                        if (tp > 6 and tp != BK) or to == ep:
                            if rank == 6:
                                for pr in (1,2,3,4):
                                    moves.append(sq | (to<<6) | (pr<<12) | (CAPTURE<<15))
                            else:
                                moves.append(sq | (to<<6) | (CAPTURE<<15))
            elif p == BP:
                rank = sq >> 3; f = sq & 7
                one = sq - 8
                if rank > 0 and b[one] == 0:
                    if rank == 1:
                        for pr in (1,2,3,4):
                            moves.append(sq | (one<<6) | (pr<<12))
                    else:
                        moves.append(sq | (one<<6))
                        if rank == 6 and b[sq-16] == 0:
                            moves.append(sq | ((sq-16)<<6) | (DOUBLE<<15))
                if rank > 0:
                    if f > 0:
                        to = sq-9
                        tp = b[to]
                        if (tp != 0 and tp <= 6 and tp != WK) or to == ep:
                            if rank == 1:
                                for pr in (1,2,3,4):
                                    moves.append(sq | (to<<6) | (pr<<12) | (CAPTURE<<15))
                            else:
                                moves.append(sq | (to<<6) | (CAPTURE<<15))
                    if f < 7:
                        to = sq-7
                        tp = b[to]
                        if (tp != 0 and tp <= 6 and tp != WK) or to == ep:
                            if rank == 1:
                                for pr in (1,2,3,4):
                                    moves.append(sq | (to<<6) | (pr<<12) | (CAPTURE<<15))
                            else:
                                moves.append(sq | (to<<6) | (CAPTURE<<15))
            elif p == WN or p == BN:
                enemy_white = (p == BN)  # capture if opponent
                for to in KNIGHT_MOVES[sq]:
                    tp = b[to]
                    if tp == 0:
                        moves.append(sq | (to<<6))
                    elif ((white and tp > 6 and tp != BK) or ((not white) and tp <= 6 and tp != WK)):
                        moves.append(sq | (to<<6) | (CAPTURE<<15))
            elif p == WK or p == BK:
                for to in KING_MOVES[sq]:
                    tp = b[to]
                    if tp == 0:
                        moves.append(sq | (to<<6))
                    elif ((white and tp > 6 and tp != BK) or ((not white) and tp <= 6 and tp != WK)):
                        moves.append(sq | (to<<6) | (CAPTURE<<15))
                # castling
                if white and p == WK and sq == 4:
                    if (self.castling & 1) and b[7] == WR and b[5] == 0 and b[6] == 0 \
                       and not self.is_attacked(4, False) and not self.is_attacked(5, False) and not self.is_attacked(6, False):
                        moves.append(4 | (6<<6) | (CASTLE<<15))
                    if (self.castling & 2) and b[0] == WR and b[3] == 0 and b[2] == 0 and b[1] == 0 \
                       and not self.is_attacked(4, False) and not self.is_attacked(3, False) and not self.is_attacked(2, False):
                        moves.append(4 | (2<<6) | (CASTLE<<15))
                elif (not white) and p == BK and sq == 60:
                    if (self.castling & 4) and b[63] == BR and b[61] == 0 and b[62] == 0 \
                       and not self.is_attacked(60, True) and not self.is_attacked(61, True) and not self.is_attacked(62, True):
                        moves.append(60 | (62<<6) | (CASTLE<<15))
                    if (self.castling & 8) and b[56] == BR and b[59] == 0 and b[58] == 0 and b[57] == 0 \
                       and not self.is_attacked(60, True) and not self.is_attacked(59, True) and not self.is_attacked(58, True):
                        moves.append(60 | (58<<6) | (CASTLE<<15))
            elif p == WB or p == BB or p == WQ or p == BQ:
                is_bishop_like = (p == WB or p == BB or p == WQ or p == BQ)
                # bishop rays
                if p != WR and p != BR:
                    for ray in BISHOP_RAYS[sq]:
                        for to in ray:
                            tp = b[to]
                            if tp == 0:
                                moves.append(sq | (to<<6))
                            else:
                                if (white and tp > 6 and tp != BK) or ((not white) and tp <= 6 and tp != WK):
                                    moves.append(sq | (to<<6) | (CAPTURE<<15))
                                break
                if p != WB and p != BB:
                    for ray in ROOK_RAYS[sq]:
                        for to in ray:
                            tp = b[to]
                            if tp == 0:
                                moves.append(sq | (to<<6))
                            else:
                                if (white and tp > 6 and tp != BK) or ((not white) and tp <= 6 and tp != WK):
                                    moves.append(sq | (to<<6) | (CAPTURE<<15))
                                break
            elif p == WR or p == BR:
                for ray in ROOK_RAYS[sq]:
                    for to in ray:
                        tp = b[to]
                        if tp == 0:
                            moves.append(sq | (to<<6))
                        else:
                            if (white and tp > 6 and tp != BK) or ((not white) and tp <= 6 and tp != WK):
                                moves.append(sq | (to<<6) | (CAPTURE<<15))
                            break
        return moves

    # ----- make / unmake -----
    def make_move(self, move):
        b = self.board
        frm = move & 63
        to = (move >> 6) & 63
        if frm >= 64 or to >= 64 or len(b) != 64:
            raise RuntimeError(f"BAD MOVE {move} frm={frm} to={to} len={len(b)}")
        promo = (move >> 12) & 7
        flags = (move >> 15) & 15
        piece = b[frm]
        white = piece <= 6
        ep_cap = flags & EP
        captured = 0
        cap_sq = to
        if ep_cap:
            cap_sq = to - 8 if white else to + 8
            captured = b[cap_sq]
        else:
            captured = b[to]
        self.undo_stack.append((move, captured, self.castling, self.ep, self.halfmove, self.zobrist))
        b[frm] = 0
        if ep_cap:
            b[cap_sq] = 0
        placed = piece
        if promo:
            placed = PROMO_TYPE[promo] + (0 if white else 6)
        b[to] = placed
        if piece == WK: self.king_pos[0] = to
        elif piece == BK: self.king_pos[1] = to
        if flags & CASTLE:
            if to == 6: b[5] = b[7]; b[7] = 0
            elif to == 2: b[3] = b[0]; b[0] = 0
            elif to == 62: b[61] = b[63]; b[63] = 0
            elif to == 58: b[59] = b[56]; b[56] = 0
        old_castling = self.castling
        new_castling = old_castling
        if piece == WK: new_castling &= ~3
        elif piece == BK: new_castling &= ~12
        if frm == 0 or to == 0: new_castling &= ~2
        if frm == 7 or to == 7: new_castling &= ~1
        if frm == 56 or to == 56: new_castling &= ~8
        if frm == 63 or to == 63: new_castling &= ~4
        old_ep = self.ep
        new_ep = -1
        if flags & DOUBLE:
            new_ep = frm + (8 if white else -8)
        if piece == WP or piece == BP or captured != 0:
            self.halfmove = 0
        else:
            self.halfmove += 1
        # zobrist
        h = self.zobrist
        h ^= ZOB_PIECE[piece][frm] ^ ZOB_PIECE[placed][to]
        if captured != 0:
            h ^= ZOB_PIECE[captured][cap_sq]
        if flags & CASTLE:
            if to == 6: h ^= ZOB_PIECE[WR][7] ^ ZOB_PIECE[WR][5]
            elif to == 2: h ^= ZOB_PIECE[WR][0] ^ ZOB_PIECE[WR][3]
            elif to == 62: h ^= ZOB_PIECE[BR][63] ^ ZOB_PIECE[BR][61]
            elif to == 58: h ^= ZOB_PIECE[BR][56] ^ ZOB_PIECE[BR][59]
        if new_castling != old_castling:
            h ^= ZOB_CASTLING[old_castling] ^ ZOB_CASTLING[new_castling]
        if old_ep != -1:
            h ^= ZOB_EP[old_ep & 7]
        if new_ep != -1:
            h ^= ZOB_EP[new_ep & 7]
        h ^= ZOB_SIDE
        self.zobrist = h
        self.castling = new_castling
        self.ep = new_ep
        self.side = not white
        # hash history
        self.hash_stack.append(h)
        self.hash_counts[h] = self.hash_counts.get(h, 0) + 1

    def unmake_move(self):
        move, captured, castling, ep, halfmove, zobrist = self.undo_stack.pop()
        b = self.board
        frm = move & 63
        to = (move >> 6) & 63
        promo = (move >> 12) & 7
        flags = (move >> 15) & 15
        white = not self.side  # mover
        # pop hash
        h = self.zobrist
        c = self.hash_counts.get(h, 0) - 1
        if c <= 0:
            self.hash_counts.pop(h, None)
        else:
            self.hash_counts[h] = c
        if self.hash_stack:
            self.hash_stack.pop()
        if flags & CASTLE:
            if to == 6: b[7] = b[5]; b[5] = 0
            elif to == 2: b[0] = b[3]; b[3] = 0
            elif to == 62: b[63] = b[61]; b[61] = 0
            elif to == 58: b[56] = b[59]; b[59] = 0
        if promo:
            orig = WP if white else BP
        else:
            orig = b[to]
        if flags & EP:
            b[to] = 0
            cap_sq = to - 8 if white else to + 8
            b[cap_sq] = captured
        else:
            b[to] = captured
        b[frm] = orig
        if orig == WK: self.king_pos[0] = frm
        elif orig == BK: self.king_pos[1] = frm
        self.castling = castling
        self.ep = ep
        self.halfmove = halfmove
        self.zobrist = zobrist
        self.side = white

    def make_null(self):
        self.null_stack.append((self.ep, self.halfmove, self.zobrist))
        h = self.zobrist
        if self.ep != -1:
            h ^= ZOB_EP[self.ep & 7]
        h ^= ZOB_SIDE
        self.ep = -1
        self.halfmove += 1
        self.zobrist = h
        self.side = not self.side
        self.null_depth += 1
        self.hash_stack.append(h)
        self.hash_counts[h] = self.hash_counts.get(h, 0) + 1

    def unmake_null(self):
        ep, halfmove, zobrist = self.null_stack.pop()
        h = self.zobrist
        c = self.hash_counts.get(h, 0) - 1
        if c <= 0:
            self.hash_counts.pop(h, None)
        else:
            self.hash_counts[h] = c
        if self.hash_stack:
            self.hash_stack.pop()
        self.ep = ep
        self.halfmove = halfmove
        self.zobrist = zobrist
        self.side = not self.side
        self.null_depth -= 1

    # ----- evaluation -----
    def evaluate_white(self):
        # Clean implementation (used by search)
        b = self.board
        score = 0
        phase = 0
        white_bishops = 0
        black_bishops = 0
        white_pawns = []
        black_pawns = []
        wk_sq = -1; bk_sq = -1
        for sq in range(64):
            p = b[sq]
            if p == 0: continue
            if p <= 6:
                if p == WK:
                    wk_sq = sq
                elif p == WP:
                    score += 100 + PST_BY_PIECE[p][sq]
                    white_pawns.append(sq)
                elif p == WN:
                    score += 320 + PST_BY_PIECE[p][sq]; phase += 1
                elif p == WB:
                    score += 330 + PST_BY_PIECE[p][sq]; phase += 1; white_bishops += 1
                elif p == WR:
                    score += 500 + PST_BY_PIECE[p][sq]; phase += 2
                elif p == WQ:
                    score += 900 + PST_BY_PIECE[p][sq]; phase += 4
            else:
                if p == BK:
                    bk_sq = sq
                elif p == BP:
                    score -= 100 + PST_BY_PIECE[p][sq]
                    black_pawns.append(sq)
                elif p == BN:
                    score -= 320 + PST_BY_PIECE[p][sq]; phase += 1
                elif p == BB:
                    score -= 330 + PST_BY_PIECE[p][sq]; phase += 1; black_bishops += 1
                elif p == BR:
                    score -= 500 + PST_BY_PIECE[p][sq]; phase += 2
                elif p == BQ:
                    score -= 900 + PST_BY_PIECE[p][sq]; phase += 4
        if phase > 24: phase = 24
        if wk_sq >= 0:
            score += (phase * KING_MG_BY[WK][wk_sq] + (24-phase) * KING_EG_BY[WK][wk_sq]) // 24
        if bk_sq >= 0:
            score -= (phase * KING_MG_BY[BK][bk_sq] + (24-phase) * KING_EG_BY[BK][bk_sq]) // 24
        if white_bishops >= 2: score += 30
        if black_bishops >= 2: score -= 30
        # pawn structure
        if white_pawns or black_pawns:
            wf = [0]*8; bf = [0]*8
            for sq in white_pawns: wf[sq & 7] += 1
            for sq in black_pawns: bf[sq & 7] += 1
            for sq in white_pawns:
                f = sq & 7; r = sq >> 3
                if wf[f] > 1: score -= 15 * (wf[f]-1)
                iso = True
                if f > 0 and wf[f-1] > 0: iso = False
                if f < 7 and wf[f+1] > 0: iso = False
                if iso: score -= 12
                # passed?
                passed = True
                for df in (-1,0,1):
                    nf = f+df
                    if 0 <= nf < 8:
                        for bsq in black_pawns:
                            if (bsq & 7) == nf and (bsq >> 3) > r:
                                passed = False; break
                        if not passed: break
                if passed:
                    score += 8 + r*12
            for sq in black_pawns:
                f = sq & 7; r = sq >> 3
                if bf[f] > 1: score += 15 * (bf[f]-1)
                iso = True
                if f > 0 and bf[f-1] > 0: iso = False
                if f < 7 and bf[f+1] > 0: iso = False
                if iso: score += 12
                passed = True
                for df in (-1,0,1):
                    nf = f+df
                    if 0 <= nf < 8:
                        for wsq in white_pawns:
                            if (wsq & 7) == nf and (wsq >> 3) < r:
                                passed = False; break
                        if not passed: break
                if passed:
                    score -= 8 + (7-r)*12
        return score

    def eval_fast_white(self):
        b = self.board
        score = 0
        wk = -1; bk = -1
        for sq in range(64):
            p = b[sq]
            if p == 0: continue
            if p <= 6:
                if p == WK: wk = sq
                elif p == WP: score += 100 + PST_BY_PIECE[p][sq]
                elif p == WN: score += 320 + PST_BY_PIECE[p][sq]
                elif p == WB: score += 330 + PST_BY_PIECE[p][sq]
                elif p == WR: score += 500 + PST_BY_PIECE[p][sq]
                else: score += 900 + PST_BY_PIECE[p][sq]
            else:
                if p == BK: bk = sq
                elif p == BP: score -= 100 + PST_BY_PIECE[p][sq]
                elif p == BN: score -= 320 + PST_BY_PIECE[p][sq]
                elif p == BB: score -= 330 + PST_BY_PIECE[p][sq]
                elif p == BR: score -= 500 + PST_BY_PIECE[p][sq]
                else: score -= 900 + PST_BY_PIECE[p][sq]
        if wk >= 0: score += KING_MG_BY[WK][wk]
        if bk >= 0: score -= KING_MG_BY[BK][bk]
        return score

    # alias used in search
    def eval_stm(self):
        s = self.evaluate_white()
        return s if self.side else -s

    def eval_fast_stm(self):
        s = self.eval_fast_white()
        return s if self.side else -s

    # ----- ordering -----
    def order_moves(self, moves, tt_move, ply):
        b = self.board
        scored = []
        killers = self.killers[ply] if ply < len(self.killers) else (0,0)
        hist = self.history
        for move in moves:
            if move == tt_move:
                s = 1000000
            else:
                flags = (move >> 15) & 15
                promo = (move >> 12) & 7
                if flags & CAPTURE:
                    frm = move & 63; to = (move >> 6) & 63
                    if flags & EP:
                        victim = 100
                    else:
                        victim = VALUES[b[to]] if b[to] else 0
                    attacker = VALUES[b[frm]] if b[frm] else 0
                    s = 900000 + victim*10 - attacker//10
                elif promo:
                    s = 800000 + PROMO_VALUE[promo]*10
                elif move == killers[0]:
                    s = 700000
                elif move == killers[1]:
                    s = 699999
                else:
                    s = hist[move & 63][(move >> 6) & 63]
            scored.append((s, move))
        scored.sort(key=lambda x: -x[0])
        return [m for _, m in scored]

    def _check_time(self):
        if self.nodes & 1023 == 0:
            poll_input()
            if _stop_requested or _quit_requested:
                raise AbortSearch()
            if time.time() > self.hard_deadline:
                raise AbortSearch()

    def _has_nonpawn_material(self):
        b = self.board
        for p in b:
            if p == WN or p == WB or p == WR or p == WQ or p == BN or p == BB or p == BR or p == BQ:
                return True
        return False

    # ----- quiescence -----
    def quiescence(self, alpha, beta, ply):
        self.nodes += 1
        self._check_time()
        if self.halfmove >= 100:
            return 0
        if ply > 0 and self.hash_counts.get(self.zobrist, 0) >= 3:
            return 0
        in_check = self.is_in_check()
        stand_pat = -INF
        if not in_check:
            stand_pat = self.eval_fast_stm()
            if stand_pat >= beta:
                return beta
            if stand_pat > alpha:
                alpha = stand_pat
            if ply >= 32:
                return alpha
        moves = self.gen_pseudo()
        if in_check:
            moves = self.order_moves(moves, 0, ply)
        else:
            # filter captures / promotions
            filt = []
            for m in moves:
                if ((m >> 15) & CAPTURE) or ((m >> 12) & 7):
                    filt.append(m)
            if not filt:
                return alpha
            moves = self.order_moves(filt, 0, ply)
        legal = 0
        for move in moves:
            # delta pruning (only when not in check and move is a capture)
            if not in_check and ((move >> 15) & CAPTURE) and ((move >> 12) & 7) == 0:
                to_sq = (move >> 6) & 63
                if ((move >> 15) & EP):
                    victim = 100
                else:
                    victim = VALUES[self.board[to_sq]] if self.board[to_sq] else 0
                if stand_pat + victim + 120 <= alpha:
                    continue
            self.make_move(move)
            try:
                if not self._mover_king_safe_after_move(move):
                    continue
                legal += 1
                score = -self.quiescence(-beta, -alpha, ply+1)
            finally:
                self.unmake_move()
            if score >= beta:
                return beta
            if score > alpha:
                alpha = score
        if in_check and legal == 0:
            return -MATE + ply
        return alpha

    # ----- search -----
    def search(self, depth, alpha, beta, ply):
        self.nodes += 1
        self._check_time()
        if depth <= 0:
            return self.quiescence(alpha, beta, ply)
        if self.halfmove >= 100:
            return 0
        if ply > 0 and self.hash_counts.get(self.zobrist, 0) >= 3:
            return 0
        # TT probe
        tt_move = 0
        entry = self.tt.get(self.zobrist)
        if entry is not None:
            e_depth, e_flag, e_score, e_move = entry
            tt_move = e_move
            if e_depth >= depth:
                if e_score > MATE - 1000: e_score -= ply
                elif e_score < -MATE + 1000: e_score += ply
                if e_flag == 0:
                    return e_score
                elif e_flag == 1:
                    if e_score > alpha: alpha = e_score
                else:
                    if e_score < beta: beta = e_score
                if alpha >= beta:
                    return e_score
        in_check = self.is_in_check()
        if in_check:
            depth += 1
        # null move pruning
        if depth >= 3 and not in_check and (beta - alpha == 1) and self.null_depth == 0 and self._has_nonpawn_material():
            self.make_null()
            try:
                score = -self.search(depth-1-3, -beta, -beta+1, ply+1)
            finally:
                self.unmake_null()
            if score >= beta:
                return beta
        moves = self.gen_pseudo()
        moves = self.order_moves(moves, tt_move, ply)
        # static eval for futility
        static_eval = None
        if depth <= 2 and not in_check and ply > 0:
            static_eval = self.eval_fast_stm()
        best_score = -INF
        best_move = 0
        legal = 0
        evaluated = False
        alpha_orig = alpha
        for idx, move in enumerate(moves):
            self.make_move(move)
            try:
                if not self._mover_king_safe_after_move(move):
                    continue
                legal += 1
                is_cap = bool((move >> 15) & CAPTURE)
                is_promo = bool((move >> 12) & 7)
                # futility
                if static_eval is not None and depth <= 2 and not is_cap and not is_promo and not in_check and idx >= 1:
                    margin = 120 + depth*80
                    if static_eval + margin <= alpha:
                        continue
                reduction = 0
                if idx >= 3 and depth >= 3 and not is_cap and not is_promo and not in_check and move != tt_move:
                    if ply < len(self.killers) and move != self.killers[ply][0] and move != self.killers[ply][1]:
                        reduction = 1
                        if idx >= 8 and depth >= 4:
                            reduction = 2
                        if depth >= 6:
                            reduction += 1
                        if reduction > depth - 2: reduction = depth - 2
                if idx == 0:
                    score = -self.search(depth-1, -beta, -alpha, ply+1)
                else:
                    if reduction > 0:
                        score = -self.search(depth-1-reduction, -alpha-1, -alpha, ply+1)
                        if score > alpha:
                            score = -self.search(depth-1, -alpha-1, -alpha, ply+1)
                    else:
                        score = -self.search(depth-1, -alpha-1, -alpha, ply+1)
                    if score > alpha and score < beta:
                        score = -self.search(depth-1, -beta, -alpha, ply+1)
            finally:
                self.unmake_move()
            evaluated = True
            if score > best_score:
                best_score = score; best_move = move
            if score > alpha:
                alpha = score
            if alpha >= beta:
                if not is_cap and ply < len(self.killers):
                    if self.killers[ply][0] != move:
                        self.killers[ply][1] = self.killers[ply][0]
                        self.killers[ply][0] = move
                    self.history[move & 63][(move >> 6) & 63] += depth*depth
                break
        if legal == 0:
            return -MATE + ply if in_check else 0
        if not evaluated:
            return static_eval if static_eval is not None else 0
        # TT store (only if we searched at least one? store anyway with flag based on alpha)
        score_for_tt = best_score
        if score_for_tt > MATE - 1000: score_for_tt += ply
        elif score_for_tt < -MATE + 1000: score_for_tt -= ply
        if best_score <= alpha_orig:
            flag = 2  # upper
        elif best_score >= beta:
            flag = 1  # lower
        else:
            flag = 0
        old = self.tt.get(self.zobrist)
        if old is None or depth >= old[0]:
            if len(self.tt) > 800000:
                self.tt.clear()
            self.tt[self.zobrist] = (depth, flag, score_for_tt, best_move)
        return best_score

    # ----- root -----
    def legal_moves_list(self):
        res = []
        for move in self.gen_pseudo():
            self.make_move(move)
            ok = self._mover_king_safe_after_move(move)
            self.unmake_move()
            if ok: res.append(move)
        return res

    def root_search(self, max_depth):
        legal = self.legal_moves_list()
        if not legal:
            return 0
        # order by TT move
        entry = self.tt.get(self.zobrist)
        tt_move = entry[3] if entry else 0
        # initial best
        best_move = legal[0]
        if tt_move in legal:
            best_move = tt_move
        best_score = -INF
        self.nodes = 0
        # reset history/killers? keep across iterations, clear per search
        self.killers = [[0,0] for _ in range(128)]
        self.history = [[0]*64 for _ in range(64)]
        start = time.time()
        prev_order = legal[:]
        for depth in range(1, max_depth+1):
            # order moves: previous best first, then TT, then prev_order
            ordered = []
            if best_move in legal:
                ordered.append(best_move)
            for m in prev_order:
                if m not in ordered:
                    ordered.append(m)
            # aspiration windows after depth 3
            if depth >= 4 and abs(best_score) < MATE - 1000:
                alpha = best_score - 35; beta = best_score + 35
            else:
                alpha = -INF; beta = INF
            cur_best = best_move; cur_score = -INF
            completed = True
            try:
                for idx, move in enumerate(ordered):
                    self.make_move(move)
                    try:
                        if idx == 0:
                            score = -self.search(depth-1, -beta, -alpha, 1)
                        else:
                            score = -self.search(depth-1, -alpha-1, -alpha, 1)
                            if score > alpha and score < beta:
                                score = -self.search(depth-1, -beta, -alpha, 1)
                    finally:
                        self.unmake_move()
                    if score > cur_score:
                        cur_score = score; cur_best = move
                    if score > alpha:
                        alpha = score
                    if alpha >= beta:
                        break
            except AbortSearch:
                completed = False
            if not completed:
                break
            # aspiration failure: re-search with full window
            if cur_score <= alpha or cur_score >= beta:
                alpha = -INF; beta = INF
                cur_best = best_move; cur_score = -INF
                try:
                    for idx, move in enumerate(ordered):
                        self.make_move(move)
                        try:
                            if idx == 0:
                                score = -self.search(depth-1, -beta, -alpha, 1)
                            else:
                                score = -self.search(depth-1, -alpha-1, -alpha, 1)
                                if score > alpha and score < beta:
                                    score = -self.search(depth-1, -beta, -alpha, 1)
                        finally:
                            self.unmake_move()
                        if score > cur_score:
                            cur_score = score; cur_best = move
                        if score > alpha:
                            alpha = score
                except AbortSearch:
                    break
            best_move = cur_best; best_score = cur_score; prev_order = ordered
            try:
                _sc = best_score
                if _sc > MATE - 1000:
                    _info = f"info depth {depth} score mate {((MATE - _sc + 1)//2 if _sc>0 else -((MATE + _sc + 1)//2))} nodes {self.nodes} time {int((time.time()-start)*1000)}"
                elif _sc < -MATE + 1000:
                    _info = f"info depth {depth} score mate {((MATE + _sc + 1)//2 if _sc<0 else 0)} nodes {self.nodes} time {int((time.time()-start)*1000)}"
                else:
                    _info = f"info depth {depth} score cp {best_score} nodes {self.nodes} time {int((time.time()-start)*1000)} pv {move_to_uci(best_move)}"
                out_line(_info)
            except Exception:
                pass
            if abs(best_score) > MATE - 1000:
                break
            if depth >= max_depth:
                break
            if time.time() > self.soft_deadline:
                break
            # estimate next iteration: if previous took long, stop
            elapsed = time.time() - start
            if elapsed > self.soft_deadline - start and self.soft_deadline != float('inf'):
                break
            if depth >= 3:
                # estimate: if previous iteration took more than a third of hard budget, stop
                _prev = elapsed
                if _prev > 0.35 * (self.hard_deadline - start) and self.hard_deadline != float('inf'):
                    break
        return best_move

    def handle_go(self, tokens):
        global _stop_requested, _quit_requested
        _stop_requested = False; _quit_requested = False
        wtime = btime = winc = binc = None
        movetime = None; max_depth = 64; infinite = False; movestogo = None
        i = 0
        while i < len(tokens):
            t = tokens[i]
            if t == 'wtime' and i+1 < len(tokens): wtime = int(tokens[i+1]); i += 2
            elif t == 'btime' and i+1 < len(tokens): btime = int(tokens[i+1]); i += 2
            elif t == 'winc' and i+1 < len(tokens): winc = int(tokens[i+1]); i += 2
            elif t == 'binc' and i+1 < len(tokens): binc = int(tokens[i+1]); i += 2
            elif t == 'movetime' and i+1 < len(tokens): movetime = int(tokens[i+1]); i += 2
            elif t == 'depth' and i+1 < len(tokens): max_depth = int(tokens[i+1]); i += 2
            elif t == 'infinite': infinite = True; i += 1
            elif t == 'movestogo' and i+1 < len(tokens): movestogo = int(tokens[i+1]); i += 2
            elif t == 'nodes' and i+1 < len(tokens): i += 2  # ignore (depth/time fallback)
            else: i += 1
        now = time.time()
        if movetime is not None:
            alloc = movetime / 1000.0
            self.soft_deadline = now + max(0.01, alloc * 0.95)
            self.hard_deadline = now + max(0.02, alloc * 0.98)
        elif infinite:
            self.soft_deadline = float('inf'); self.hard_deadline = float('inf')
        elif max_depth != 64:
            # explicit depth: no time limit except stop
            self.soft_deadline = float('inf'); self.hard_deadline = float('inf')
        else:
            remaining = wtime if self.side else btime
            inc = winc if self.side else binc
            if remaining is None:
                self.soft_deadline = now + 2.0; self.hard_deadline = now + 2.5
            else:
                if inc is None: inc = 0
                reserve = 50  # ms
                max_allowed = max(0.01, (remaining - reserve) / 1000.0)
                if movestogo:
                    alloc_ms = remaining / max(1, movestogo) * 0.8 + inc * 0.8
                    soft = alloc_ms / 1000.0
                else:
                    alloc_ms = remaining / 20.0 + inc * 0.9
                    soft = alloc_ms / 1000.0
                soft = min(soft, max_allowed * 0.9 if max_allowed > 0.2 else max_allowed)
                if soft < 0.02: soft = min(0.02, max_allowed)
                hard = soft * 1.6 + 0.05
                if hard > max_allowed: hard = max_allowed
                if hard < soft: hard = soft
                self.soft_deadline = now + soft
                self.hard_deadline = now + hard
        # opening book (clock-based searches only)
        if movetime is None and infinite is False and max_depth == 64:
            bm = book_move(self)
            if bm:
                out_line("bestmove " + move_to_uci(bm))
                return False
        # if depth was set via go depth, respect it; otherwise cap depth 64
        best = self.root_search(max_depth)
        if best == 0:
            legal = self.legal_moves_list()
            if legal:
                best = legal[0]
            else:
                out_line("bestmove 0000")
                q = _quit_requested
                _stop_requested = False; _quit_requested = False
                return q
        if best == 0:
            out_line("bestmove 0000")
        else:
            out_line("bestmove " + move_to_uci(best))
        q = _quit_requested
        _stop_requested = False; _quit_requested = False
        return q

    def perft(self, depth):
        if depth == 0: return 1
        total = 0
        for move in self.gen_pseudo():
            self.make_move(move)
            if self._mover_king_safe_after_move(move):
                total += self.perft(depth-1)
            self.unmake_move()
        return total


# ---- opening book ----
def _build_book():
    book = {}
    lines = [
        ["e2e4","e7e5","g1f3","b8c6","f1c4","g8f6"],
        ["e2e4","e7e5","g1f3","b8c6","f1c4","f8c5"],
        ["e2e4","e7e5","g1f3","b8c6","d2d4","e7d5"],
        ["e2e4","e7e5","g1f3","b8c6","f1c4","g8f6","d2d3","f8c5"],
        ["e2e4","e7e5","g1f3","b8c6","f1c4","g8f6","d2d3","f8c5","c1g5","d7d6"],
        ["e2e4","c7c5","g1f3","d7d6","d2d4","c5d4","f3d4","g8f6"],
        ["e2e4","c7c5","g1f3","d7d6","d2d4","c5d4","f3d4","g8f6","f1c4"],
        ["e2e4","e7e6","d2d4","d7d5","g1f3","g8f6","f1c4","e7e5"],
        ["e2e4","e7e6","d2d4","d7d5","g1f3","g8f6","f1c4","e7e5","c4d5"],
        ["e2e4","c7c6","d2d4","d7d5","g1f3","g8f6","f1c4","e7e5"],
        ["d2d4","d7d5","c1f4","g8f6","g1f3","e7e6"],
        ["d2d4","g8f6","c1g5","g7g6","g5h4","g8f6"],
        ["d2d4","g8f6","c1f4","g7g6","g1f3","f8g7"],
        ["d2d4","d7d5","g1f3","g8f6","f1c4","e7e6"],
        ["d2d4","d7d5","g1f3","g8f6","f1c4","e7e6","g2g3"],
        ["c2c4","g8f6","g1f3","g7g6","d2d4","f8g7"],
        ["c2c4","e7e5","g1f3","g8f6","g2g3","f8c5"],
        ["e2e4","e7e5","f1c4","b8c6","g1f3","g8f6"],
        ["e2e4","e7e5","f1c4","f8c5","g1f3","g8f6"],
        ["d2d4","d7d5","g1f3","g8f6","f1c4","e7e6","g2g3","f8g7"],
        ["e2e4","c7c5","g1f3","d7d6","d2d4","c5d4","f3d4","g8f6","f1c4","g8f6"],
        ["e2e4","e7e5","g1f3","b8c6","f1c4","g8f6","d2d3","f8c5","c1g5","d7d6","e1g1"],
    ]
    for line in lines:
        e = Engine()
        e.set_startpos()
        for mv in line:
            book.setdefault(e.zobrist, []).append(mv)
            e.apply_uci_move(mv)
    return book

BOOK = _build_book()

def book_move(eng):
    moves = BOOK.get(eng.zobrist)
    if not moves:
        return 0
    legal = eng.legal_moves_list()
    legal_uci = {move_to_uci(m): m for m in legal}
    candidates = [legal_uci[m] for m in moves if m in legal_uci]
    if not candidates:
        return 0
    return random.choice(candidates)

def move_to_uci(move):
    frm = move & 63; to = (move >> 6) & 63; promo = (move >> 12) & 7
    s = FILES[frm & 7] + str((frm >> 3) + 1) + FILES[to & 7] + str((to >> 3) + 1)
    if promo:
        s += PROMO_LETTER[promo]
    return s

def main():
    eng = Engine()
    while True:
        line = readline_blocking()
        if line is None:
            break
        if not line:
            continue
        tokens = line.split()
        if not tokens: continue
        cmd = tokens[0]
        if cmd == 'uci':
            out_line("id name Baccala 1.0")
            out_line("id author Baccala")
            out_line("uciok")
        elif cmd == 'isready':
            out_line("readyok")
        elif cmd == 'ucinewgame':
            eng = Engine()
        elif cmd == 'position':
            eng.set_position(tokens[1:])
        elif cmd == 'go':
            quit_flag = eng.handle_go(tokens[1:])
            if quit_flag:
                break
            if _quit_requested:
                break
        elif cmd == 'quit':
            break
        elif cmd == 'stop':
            _stop_requested = True
        elif cmd == 'perft':
            try:
                d = int(tokens[1])
            except Exception:
                d = 3
            t0 = time.time()
            print(eng.perft(d), flush=True)
            print("time", time.time()-t0, flush=True)
        elif cmd == 'eval':
            print(eng.evaluate_white(), flush=True)
        else:
            # ignore setoption, debug, etc.
            pass

if __name__ == '__main__':
    main()
