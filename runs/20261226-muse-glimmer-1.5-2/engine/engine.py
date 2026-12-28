import os, sys, time, select, random
sys.setrecursionlimit(10000)

# Piece types: 0 P, 1 N, 2 B, 3 R, 4 Q, 5 K
# Piece index: color*6+type, white 0-5, black 6-11
VAL = [100, 320, 330, 500, 900, 20000]

PST_P = [
0,0,0,0,0,0,0,0,
50,50,50,50,50,50,50,50,
10,10,20,30,30,20,10,10,
5,5,10,25,25,10,5,5,
0,0,0,20,20,0,0,0,
5,-5,-10,0,0,-10,-5,5,
5,10,10,-20,-20,10,10,5,
0,0,0,0,0,0,0,0]
PST_N = [
-50,-40,-30,-30,-30,-30,-40,-50,
-40,-20,0,0,0,0,-20,-40,
-30,0,10,15,15,10,0,-30,
-30,5,15,20,20,15,5,-30,
-30,0,15,20,20,15,0,-30,
-30,5,10,15,15,10,5,-30,
-40,-20,0,5,5,0,-20,-40,
-50,-40,-30,-30,-30,-30,-40,-50]
PST_B = [
-20,-10,-10,-10,-10,-10,-10,-20,
-10,0,0,0,0,0,0,-10,
-10,0,5,10,10,5,0,-10,
-10,5,5,10,10,5,5,-10,
-10,0,10,10,10,10,0,-10,
-10,10,10,10,10,10,10,-10,
-10,5,0,0,0,0,5,-10,
-20,-10,-10,-10,-10,-10,-10,-20]
PST_R = [
0,0,0,0,0,0,0,0,
5,10,10,10,10,10,10,5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
0,0,0,5,5,0,0,0]
PST_Q = [
-20,-10,-10,-5,-5,-10,-10,-20,
-10,0,0,0,0,0,0,-10,
-10,0,5,5,5,5,0,-10,
-5,0,5,5,5,5,0,-5,
0,0,5,5,5,5,0,-5,
-10,5,5,5,5,5,0,-10,
-10,0,5,0,0,0,0,-10,
-20,-10,-10,-5,-5,-10,-10,-20]
PST_KMG = [
-30,-40,-40,-50,-50,-40,-40,-30,
-30,-40,-40,-50,-50,-40,-40,-30,
-30,-40,-40,-50,-50,-40,-40,-30,
-30,-40,-40,-50,-50,-40,-40,-30,
-20,-30,-30,-40,-40,-30,-30,-20,
-10,-20,-20,-20,-20,-20,-20,-10,
20,20,0,0,0,0,20,20,
20,30,10,0,0,10,30,20]
PST_Keg = [
-50,-40,-30,-20,-20,-30,-40,-50,
-30,-20,-10,0,0,-10,-20,-30,
-30,-10,20,30,30,20,-10,-30,
-30,-10,30,40,40,30,-10,-30,
-30,-10,30,40,40,30,-10,-30,
-30,-10,20,30,30,20,-10,-30,
-30,-30,0,0,0,0,-30,-30,
-50,-30,-30,-30,-30,-30,-30,-50]
PST = [PST_P, PST_N, PST_B, PST_R, PST_Q, PST_KMG]

MATE = 100000
INF = 1000000
FLAG_CAPTURE = 1
FLAG_DOUBLE = 2
FLAG_EP = 4
FLAG_CASTLE = 8
TT_EXACT = 0
TT_LOWER = 1
TT_UPPER = 2

# precompute knight / king attacks
KNIGHT_ATK = [0]*64
KING_ATK = [0]*64
for _sq in range(64):
    _f = _sq & 7; _r = _sq >> 3
    _bb = 0
    for _df, _dr in ((-2,-1),(-2,1),(-1,-2),(-1,2),(1,-2),(1,2),(2,-1),(2,1)):
        _nf = _f+_df; _nr = _r+_dr
        if 0 <= _nf < 8 and 0 <= _nr < 8:
            _bb |= 1 << (_nr*8+_nf)
    KNIGHT_ATK[_sq] = _bb
    _bb = 0
    for _df in (-1,0,1):
        for _dr in (-1,0,1):
            if _df==0 and _dr==0: continue
            _nf = _f+_df; _nr = _r+_dr
            if 0 <= _nf < 8 and 0 <= _nr < 8:
                _bb |= 1 << (_nr*8+_nf)
    KING_ATK[_sq] = _bb

FILE_MASK = [0]*8
for _f in range(8):
    _m = 0
    for _r in range(8):
        _m |= 1 << (_r*8+_f)
    FILE_MASK[_f] = _m

# pawn ahead masks (squares in 3 files strictly ahead)
PAWN_AHEAD_W = [0]*64
PAWN_AHEAD_B = [0]*64
for _sq in range(64):
    _f = _sq & 7; _r = _sq >> 3
    _m = 0
    for _nr in range(_r+1, 8):
        for _nf in (_f-1, _f, _f+1):
            if 0 <= _nf < 8:
                _m |= 1 << (_nr*8+_nf)
    PAWN_AHEAD_W[_sq] = _m
    _m = 0
    for _nr in range(0, _r):
        for _nf in (_f-1, _f, _f+1):
            if 0 <= _nf < 8:
                _m |= 1 << (_nr*8+_nf)
    PAWN_AHEAD_B[_sq] = _m

# Precomputed ray tables: for each square and direction, list of squares
# starting next to sq and going outward. Directions order:
# 0:+1 1:-1 2:+8 3:-8 4:+9 5:+7 6:-7 7:-9
RAY_DIRS = (1, -1, 8, -8, 9, 7, -7, -9)
RAYS = []
for _sq in range(64):
    _rays = []
    for _step in RAY_DIRS:
        _lst = []
        _cur = _sq; _f = _sq & 7; _r = _sq >> 3
        while True:
            if _step == 1 and _f == 7: break
            if _step == -1 and _f == 0: break
            if _step == 9 and (_f == 7 or _r == 7): break
            if _step == 7 and (_f == 0 or _r == 7): break
            if _step == -7 and (_f == 7 or _r == 0): break
            if _step == -9 and (_f == 0 or _r == 0): break
            if _step == 8 and _r == 7: break
            if _step == -8 and _r == 0: break
            _cur += _step; _f = _cur & 7; _r = _cur >> 3
            _lst.append(_cur)
        _rays.append(tuple(_lst))
    RAYS.append(tuple(_rays))

_rng = random.Random(987654321)
ZOB_PIECE = [[_rng.getrandbits(64) for _ in range(64)] for _ in range(12)]
ZOB_SIDE = _rng.getrandbits(64)
ZOB_CASTLING = [_rng.getrandbits(64) for _ in range(16)]
ZOB_EP = [_rng.getrandbits(64) for _ in range(8)]

def encode_move(frm, to, promo=0, flags=0, ptype=0):
    return frm | (to << 6) | (promo << 12) | (flags << 16) | (ptype << 20)

def move_to_uci(m):
    if m == 0:
        return "0000"
    frm = m & 63; to = (m >> 6) & 63; promo = (m >> 12) & 7
    s = chr(97 + (frm & 7)) + str((frm >> 3) + 1) + chr(97 + (to & 7)) + str((to >> 3) + 1)
    if promo:
        s += "qrbn"[4-promo] if False else {4:'q',3:'r',2:'b',1:'n'}[promo]
    return s

class SearchAbort(Exception):
    pass

class Engine:
    def __init__(self):
        self.pieces = [0]*12
        self.occ_white = 0
        self.occ_black = 0
        self.occ_all = 0
        self.turn = 0  # 0 white, 1 black
        self.castling = 0
        self.ep = -1
        self.halfmove = 0
        self.fullmove = 1
        self.hash = 0
        self.hash_history = []
        self.hash_counts = {}
        self.board = [-1]*64
        self.king_sq = [0, 0]
        self.undo_stack = []
        self.tt = {}
        self.killers = [[0,0] for _ in range(128)]
        self.history = [[0]*64 for _ in range(64)]
        self.nodes = 0
        self.stop_flag = False
        self.quit_flag = False
        self.deadline = None
        self._in_buf = bytearray()
        self.pending_lines = []
        self.set_startpos()

    # ---------- input ----------
    def _read_line_blocking(self):
        while True:
            idx = self._in_buf.find(b'\n')
            if idx != -1:
                line = bytes(self._in_buf[:idx]).decode(errors='ignore').strip()
                del self._in_buf[:idx+1]
                return line
            try:
                chunk = os.read(0, 4096)
            except OSError:
                return None
            if not chunk:
                if self._in_buf:
                    line = bytes(self._in_buf).decode(errors='ignore').strip()
                    self._in_buf.clear()
                    return line
                return None
            self._in_buf.extend(chunk)

    def _extract_lines(self):
        lines = []
        while True:
            idx = self._in_buf.find(b'\n')
            if idx == -1:
                break
            lines.append(bytes(self._in_buf[:idx]).decode(errors='ignore').strip())
            del self._in_buf[:idx+1]
        return lines

    def _poll_input(self):
        lines = self._extract_lines()
        try:
            r, _, _ = select.select([0], [], [], 0)
        except Exception:
            return
        if not r:
            return
        try:
            chunk = os.read(0, 4096)
        except OSError:
            return
        if not chunk:
            self.quit_flag = True
            return
        self._in_buf.extend(chunk)
        lines.extend(self._extract_lines())
        for line in lines:
            if not line:
                continue
            if line == "stop":
                self.stop_flag = True
            else:
                self.pending_lines.append(line)

    def _check_time(self):
        if self.stop_flag:
            raise SearchAbort()
        if (self.nodes & 2047) == 0:
            if self.deadline is not None and time.monotonic() >= self.deadline:
                self.stop_flag = True
                raise SearchAbort()
            self._poll_input()
            if self.stop_flag:
                raise SearchAbort()

    # ---------- position setup ----------
    def set_startpos(self):
        self.set_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")

    def _compute_hash(self):
        h = 0
        for idx in range(12):
            bb = self.pieces[idx]
            while bb:
                lsb = bb & -bb
                sq = lsb.bit_length() - 1
                bb ^= lsb
                h ^= ZOB_PIECE[idx][sq]
        if self.turn == 1:
            h ^= ZOB_SIDE
        h ^= ZOB_CASTLING[self.castling]
        if self.ep != -1:
            h ^= ZOB_EP[self.ep & 7]
        return h

    def _recompute_occ(self):
        self.occ_white = self.pieces[0] | self.pieces[1] | self.pieces[2] | self.pieces[3] | self.pieces[4] | self.pieces[5]
        self.occ_black = self.pieces[6] | self.pieces[7] | self.pieces[8] | self.pieces[9] | self.pieces[10] | self.pieces[11]
        self.occ_all = self.occ_white | self.occ_black

    def set_fen(self, fen):
        self.pieces = [0]*12
        self.undo_stack = []
        parts = fen.split()
        if not parts:
            return
        mp = {'P':0,'N':1,'B':2,'R':3,'Q':4,'K':5,
              'p':6,'n':7,'b':8,'r':9,'q':10,'k':11}
        row = 7; file_ = 0
        for ch in parts[0]:
            if ch == '/':
                row -= 1; file_ = 0
            elif ch.isdigit():
                file_ += int(ch)
            else:
                if 0 <= row < 8 and 0 <= file_ < 8:
                    self.pieces[mp[ch]] |= 1 << (row*8+file_)
                file_ += 1
        self.turn = 1 if len(parts) > 1 and parts[1] == 'b' else 0
        self.castling = 0
        if len(parts) > 2 and parts[2] != '-':
            if 'K' in parts[2]: self.castling |= 1
            if 'Q' in parts[2]: self.castling |= 2
            if 'k' in parts[2]: self.castling |= 4
            if 'q' in parts[2]: self.castling |= 8
        self.ep = -1
        if len(parts) > 3 and parts[3] != '-':
            self.ep = (ord(parts[3][1]) - 49)*8 + (ord(parts[3][0]) - 97)
        self.halfmove = int(parts[4]) if len(parts) > 4 else 0
        self.fullmove = int(parts[5]) if len(parts) > 5 else 1
        self.board = [-1]*64
        self.king_sq = [0, 0]
        for idx in range(12):
            bb = self.pieces[idx]
            while bb:
                lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                self.board[sq] = idx
                if idx % 6 == 5:
                    self.king_sq[idx // 6] = sq
        self._recompute_occ()
        self.hash = self._compute_hash()
        self.hash_history = [self.hash]
        self.hash_counts = {self.hash: 1}

    def set_position(self, tokens):
        # tokens after 'position'
        if not tokens:
            return
        if tokens[0] == 'startpos':
            self.set_startpos()
            idx = 1
        elif tokens[0] == 'fen':
            fen_tokens = []
            idx = 1
            while idx < len(tokens) and tokens[idx] != 'moves':
                fen_tokens.append(tokens[idx]); idx += 1
            self.set_fen(' '.join(fen_tokens))
        else:
            return
        if idx < len(tokens) and tokens[idx] == 'moves':
            idx += 1
            while idx < len(tokens):
                self._apply_uci_move(tokens[idx]); idx += 1

    def _apply_uci_move(self, s):
        if len(s) < 4:
            return
        try:
            frm = (ord(s[1]) - 49)*8 + (ord(s[0]) - 97)
            to = (ord(s[3]) - 49)*8 + (ord(s[2]) - 97)
        except Exception:
            return
        promo = 0
        if len(s) >= 5:
            promo = {'q':4,'r':3,'b':2,'n':1}.get(s[4].lower(), 0)
        for m in self.gen_legal():
            if (m & 63) == frm and ((m >> 6) & 63) == to and ((m >> 12) & 7) == promo:
                self.make_move(m)
                return

    # ---------- attacks ----------
    def _find_piece(self, sq):
        bit = 1 << sq
        for idx in range(12):
            if self.pieces[idx] & bit:
                return idx
        return -1

    def is_attacked(self, sq, by_white):
        f = sq & 7
        board = self.board
        if by_white:
            if f > 0 and sq >= 9 and board[sq-9] == 0:
                return True
            if f < 7 and sq >= 7 and board[sq-7] == 0:
                return True
            if KNIGHT_ATK[sq] & self.pieces[1]:
                return True
            if KING_ATK[sq] & self.pieces[5]:
                return True
            bishops = (2, 4)
            rooks = (3, 4)
        else:
            if f > 0 and sq <= 56 and board[sq+7] == 6:
                return True
            if f < 7 and sq <= 54 and board[sq+9] == 6:
                return True
            if KNIGHT_ATK[sq] & self.pieces[7]:
                return True
            if KING_ATK[sq] & self.pieces[11]:
                return True
            bishops = (8, 10)
            rooks = (9, 10)
        rays = RAYS[sq]
        occ = self.occ_all
        for di in (4, 5, 6, 7):
            for t in rays[di]:
                if occ >> t & 1:
                    if board[t] in bishops:
                        return True
                    break
        for di in (0, 1, 2, 3):
            for t in rays[di]:
                if occ >> t & 1:
                    if board[t] in rooks:
                        return True
                    break
        return False

    def _king_square(self, white):
        return self.king_sq[0 if white else 1]

    # ---------- move generation ----------
    def _slider_moves(self, sq, dirs, ptype, own_occ, enemy_occ, moves, captures_only):
        occ = self.occ_all
        f0 = sq & 7
        for step in dirs:
            cur = sq; cf = f0; cr = sq >> 3
            while True:
                if step == 1 and cf == 7: break
                if step == -1 and cf == 0: break
                if step == 9 and (cf == 7 or cr == 7): break
                if step == 7 and (cf == 0 or cr == 7): break
                if step == -7 and (cf == 7 or cr == 0): break
                if step == -9 and (cf == 0 or cr == 0): break
                if step == 8 and cr == 7: break
                if step == -8 and cr == 0: break
                cur += step; cf = cur & 7; cr = cur >> 3
                bit = 1 << cur
                if occ & bit:
                    if enemy_occ & bit:
                        moves.append(encode_move(sq, cur, 0, FLAG_CAPTURE, ptype))
                    break
                if not captures_only:
                    moves.append(encode_move(sq, cur, 0, 0, ptype))

    def gen_pseudo(self, captures_only=False):
        moves = []
        turn = self.turn
        occ_all = self.occ_all
        if turn == 0:
            own_occ = self.occ_white; enemy_occ = self.occ_black
            # pawns
            bb = self.pieces[0]
            while bb:
                lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                rank = sq >> 3; file_ = sq & 7
                if not captures_only or rank == 6:
                    to = sq + 8
                    if to < 64 and not (occ_all >> to & 1):
                        if rank == 6:
                            for promo in (4,3,2,1):
                                moves.append(encode_move(sq, to, promo, 0, 0))
                        else:
                            moves.append(encode_move(sq, to, 0, 0, 0))
                            if rank == 1 and not (occ_all >> (sq+16) & 1):
                                moves.append(encode_move(sq, sq+16, 0, FLAG_DOUBLE, 0))
                for df in (-1, 1):
                    nf = file_ + df
                    if nf < 0 or nf > 7: continue
                    to = sq + 8 + df
                    if to < 64:
                        if enemy_occ >> to & 1:
                            if rank == 6:
                                for promo in (4,3,2,1):
                                    moves.append(encode_move(sq, to, promo, FLAG_CAPTURE, 0))
                            else:
                                moves.append(encode_move(sq, to, 0, FLAG_CAPTURE, 0))
                        elif to == self.ep:
                            moves.append(encode_move(sq, to, 0, FLAG_CAPTURE | FLAG_EP, 0))
            # knights
            bb = self.pieces[1]
            while bb:
                lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                att = KNIGHT_ATK[sq] & (enemy_occ if captures_only else ~own_occ)
                while att:
                    l2 = att & -att; to = l2.bit_length()-1; att ^= l2
                    flags = FLAG_CAPTURE if (enemy_occ >> to & 1) else 0
                    moves.append(encode_move(sq, to, 0, flags, 1))
            # bishops
            bb = self.pieces[2]
            while bb:
                lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                self._slider_moves(sq, (7,9,-7,-9), 2, own_occ, enemy_occ, moves, captures_only)
            # rooks
            bb = self.pieces[3]
            while bb:
                lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                self._slider_moves(sq, (8,-8,1,-1), 3, own_occ, enemy_occ, moves, captures_only)
            # queens
            bb = self.pieces[4]
            while bb:
                lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                self._slider_moves(sq, (7,9,-7,-9,8,-8,1,-1), 4, own_occ, enemy_occ, moves, captures_only)
            # king
            if not captures_only:
                bb = self.pieces[5]
                while bb:
                    lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                    att = KING_ATK[sq] & ~own_occ
                    while att:
                        l2 = att & -att; to = l2.bit_length()-1; att ^= l2
                        flags = FLAG_CAPTURE if (enemy_occ >> to & 1) else 0
                        moves.append(encode_move(sq, to, 0, flags, 5))
                # castling
                if self.castling & 1:
                    if not (occ_all >> 5 & 1) and not (occ_all >> 6 & 1):
                        if not self.is_attacked(4, False) and not self.is_attacked(5, False) and not self.is_attacked(6, False):
                            moves.append(encode_move(4, 6, 0, FLAG_CASTLE, 5))
                if self.castling & 2:
                    if not (occ_all >> 3 & 1) and not (occ_all >> 2 & 1) and not (occ_all >> 1 & 1):
                        if not self.is_attacked(4, False) and not self.is_attacked(3, False) and not self.is_attacked(2, False):
                            moves.append(encode_move(4, 2, 0, FLAG_CASTLE, 5))
            else:
                # in captures_only king captures still needed for qsearch in check? gen_legal(captures_only) used only when not in check,
                # but include king captures anyway
                bb = self.pieces[5]
                while bb:
                    lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                    att = KNIGHT_ATK[sq]  # placeholder replaced below
                    att = KING_ATK[sq] & enemy_occ
                    while att:
                        l2 = att & -att; to = l2.bit_length()-1; att ^= l2
                        moves.append(encode_move(sq, to, 0, FLAG_CAPTURE, 5))
        else:
            own_occ = self.occ_black; enemy_occ = self.occ_white
            bb = self.pieces[6]
            while bb:
                lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                rank = sq >> 3; file_ = sq & 7
                if not captures_only or rank == 1:
                    to = sq - 8
                    if to >= 0 and not (occ_all >> to & 1):
                        if rank == 1:
                            for promo in (4,3,2,1):
                                moves.append(encode_move(sq, to, promo, 0, 0))
                        else:
                            moves.append(encode_move(sq, to, 0, 0, 0))
                            if rank == 6 and not (occ_all >> (sq-16) & 1):
                                moves.append(encode_move(sq, sq-16, 0, FLAG_DOUBLE, 0))
                for df in (-1, 1):
                    nf = file_ + df
                    if nf < 0 or nf > 7: continue
                    to = sq - 8 + df
                    if to >= 0:
                        if enemy_occ >> to & 1:
                            if rank == 1:
                                for promo in (4,3,2,1):
                                    moves.append(encode_move(sq, to, promo, FLAG_CAPTURE, 0))
                            else:
                                moves.append(encode_move(sq, to, 0, FLAG_CAPTURE, 0))
                        elif to == self.ep:
                            moves.append(encode_move(sq, to, 0, FLAG_CAPTURE | FLAG_EP, 0))
            bb = self.pieces[7]
            while bb:
                lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                att = KNIGHT_ATK[sq] & (enemy_occ if captures_only else ~own_occ)
                while att:
                    l2 = att & -att; to = l2.bit_length()-1; att ^= l2
                    flags = FLAG_CAPTURE if (enemy_occ >> to & 1) else 0
                    moves.append(encode_move(sq, to, 0, flags, 1))
            bb = self.pieces[8]
            while bb:
                lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                self._slider_moves(sq, (7,9,-7,-9), 2, own_occ, enemy_occ, moves, captures_only)
            bb = self.pieces[9]
            while bb:
                lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                self._slider_moves(sq, (8,-8,1,-1), 3, own_occ, enemy_occ, moves, captures_only)
            bb = self.pieces[10]
            while bb:
                lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                self._slider_moves(sq, (7,9,-7,-9,8,-8,1,-1), 4, own_occ, enemy_occ, moves, captures_only)
            if not captures_only:
                bb = self.pieces[11]
                while bb:
                    lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                    att = KING_ATK[sq] & ~own_occ
                    while att:
                        l2 = att & -att; to = l2.bit_length()-1; att ^= l2
                        flags = FLAG_CAPTURE if (enemy_occ >> to & 1) else 0
                        moves.append(encode_move(sq, to, 0, flags, 5))
                if self.castling & 4:
                    if not (occ_all >> 61 & 1) and not (occ_all >> 62 & 1):
                        if not self.is_attacked(60, True) and not self.is_attacked(61, True) and not self.is_attacked(62, True):
                            moves.append(encode_move(60, 62, 0, FLAG_CASTLE, 5))
                if self.castling & 8:
                    if not (occ_all >> 59 & 1) and not (occ_all >> 58 & 1) and not (occ_all >> 57 & 1):
                        if not self.is_attacked(60, True) and not self.is_attacked(59, True) and not self.is_attacked(58, True):
                            moves.append(encode_move(60, 58, 0, FLAG_CASTLE, 5))
            else:
                bb = self.pieces[11]
                while bb:
                    lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                    att = KING_ATK[sq] & enemy_occ
                    while att:
                        l2 = att & -att; to = l2.bit_length()-1; att ^= l2
                        moves.append(encode_move(sq, to, 0, FLAG_CAPTURE, 5))
        return moves

    def gen_legal(self, captures_only=False):
        own_white = (self.turn == 0)
        ksq = self.king_sq[0 if own_white else 1]
        if self.is_attacked(ksq, not own_white):
            # in check: make/undo filter
            legal = []
            for m in self.gen_pseudo(captures_only):
                if (m >> 16) & FLAG_CAPTURE and not ((m >> 16) & FLAG_EP):
                    if self.board[(m >> 6) & 63] % 6 == 5:
                        continue
                self.make_move(m)
                if not self.is_attacked(ksq if (m >> 20) & 7 != 5 else (m >> 6) & 63, not own_white):
                    legal.append(m)
                self.undo_move()
            return legal
        # not in check: pin-based filtering (fast path)
        pins, attackers = self._compute_pins(ksq, own_white)
        pseudo = self.gen_pseudo(captures_only)
        legal = []
        for m in pseudo:
            frm = m & 63; to = (m >> 6) & 63
            if (m >> 16) & FLAG_CAPTURE and not ((m >> 16) & FLAG_EP):
                if self.board[to] % 6 == 5:
                    continue
            ptype = (m >> 20) & 7
            if ptype == 5:
                # king move: verify destination not attacked
                self.make_move(m)
                ok = not self.is_attacked(to, not own_white)
                self.undo_move()
                if ok:
                    legal.append(m)
            elif frm in pins:
                # pinned piece: must move along the pin ray
                if to not in pins[frm]:
                    continue
                legal.append(m)
            elif (m >> 16) & FLAG_EP:
                # en passant can expose the king; verify
                self.make_move(m)
                if not self.is_attacked(ksq, not own_white):
                    legal.append(m)
                self.undo_move()
            else:
                legal.append(m)
        return legal

    def _compute_pins(self, ksq, own_white):
        # returns (pins dict frm->set of allowed squares, attackers list of squares)
        pins = {}
        attackers = []
        board = self.board
        rays = RAYS[ksq]
        if own_white:
            enemy_bishop_q = (8, 10)
            enemy_rook_q = (9, 10)
            enemy_pawn = 6
            own_pawn = 0
        else:
            enemy_bishop_q = (2, 4)
            enemy_rook_q = (3, 4)
            enemy_pawn = 0
            own_pawn = 6
        # diagonal rays
        for di in (4, 5, 6, 7):
            first = -1
            for t in rays[di]:
                idx = board[t]
                if idx < 0:
                    continue
                if first < 0:
                    if (idx < 6) == own_white:
                        first = t
                    else:
                        if idx in enemy_bishop_q:
                            attackers.append(t)
                        break
                else:
                    if (idx < 6) == own_white:
                        break
                    if idx in enemy_bishop_q:
                        # pin: squares between king and attacker, plus attacker square
                        allowed = set(rays[di][:rays[di].index(t)+1])
                        pins[first] = allowed
                    break
        # straight rays
        for di in (0, 1, 2, 3):
            first = -1
            for t in rays[di]:
                idx = board[t]
                if idx < 0:
                    continue
                if first < 0:
                    if (idx < 6) == own_white:
                        first = t
                    else:
                        if idx in enemy_rook_q:
                            attackers.append(t)
                        break
                else:
                    if (idx < 6) == own_white:
                        break
                    if idx in enemy_rook_q:
                        allowed = set(rays[di][:rays[di].index(t)+1])
                        pins[first] = allowed
                    break
        # knight attackers (double check / single check)
        if KNIGHT_ATK[ksq] & (self.pieces[7] if own_white else self.pieces[1]):
            attackers.append(-1)
        # pawn attackers
        f = ksq & 7
        if own_white:
            if f > 0 and ksq >= 7 and board[ksq-7] == 6:
                attackers.append(ksq-7)
            if f < 7 and ksq >= 9 and board[ksq+9] == 6:
                attackers.append(ksq+9)
        else:
            if f > 0 and ksq <= 56 and board[ksq+7] == 0:
                attackers.append(ksq+7)
            if f < 7 and ksq <= 54 and board[ksq+9] == 0:
                attackers.append(ksq+9)
        return pins, attackers

    def perft(self, depth):
        if depth == 0:
            return 1
        moves = self.gen_legal()
        if depth == 1:
            return len(moves)
        total = 0
        for m in moves:
            self.make_move(m)
            total += self.perft(depth-1)
            self.undo_move()
        return total

    # ---------- make / unmake ----------
    def _occ_update(self, sq, was_own, is_own):
        # maintain occ_white / occ_black / occ_all when a square changes
        # was_own / is_own: -1 = empty, 0 = white, 1 = black
        if was_own == is_own:
            return
        bit = 1 << sq
        if was_own == 0:
            self.occ_white &= ~bit
            self.occ_all &= ~bit
        elif was_own == 1:
            self.occ_black &= ~bit
            self.occ_all &= ~bit
        if is_own == 0:
            self.occ_white |= bit
            self.occ_all |= bit
        elif is_own == 1:
            self.occ_black |= bit
            self.occ_all |= bit

    def make_move(self, m):
        frm = m & 63; to = (m >> 6) & 63; promo = (m >> 12) & 7
        flags = (m >> 16) & 15
        ptype = (m >> 20) & 7
        turn = self.turn
        piece_idx = turn*6 + ptype
        captured_idx = -1; cap_sq = -1
        if flags & FLAG_EP:
            cap_sq = to - 8 if turn == 0 else to + 8
            captured_idx = (1-turn)*6 + 0
        elif flags & FLAG_CAPTURE:
            cap_sq = to
            captured_idx = self.board[to]
        self.undo_stack.append((m, captured_idx, cap_sq, self.castling, self.ep, self.halfmove, self.hash))
        h = self.hash
        h ^= ZOB_PIECE[piece_idx][frm]
        if promo:
            promo_idx = turn*6 + promo
            h ^= ZOB_PIECE[promo_idx][to]
            self.pieces[piece_idx] &= ~(1 << frm)
            self.pieces[promo_idx] |= (1 << to)
        else:
            h ^= ZOB_PIECE[piece_idx][to]
            self.pieces[piece_idx] &= ~(1 << frm)
            self.pieces[piece_idx] |= (1 << to)
        if captured_idx != -1:
            h ^= ZOB_PIECE[captured_idx][cap_sq]
            self.pieces[captured_idx] &= ~(1 << cap_sq)
        if ptype == 5:
            self.king_sq[turn] = to
        if flags & FLAG_CASTLE:
            if to == 6: rfrm, rto = 7, 5
            elif to == 2: rfrm, rto = 0, 3
            elif to == 62: rfrm, rto = 63, 61
            else: rfrm, rto = 56, 59
            rook_idx = turn*6 + 3
            h ^= ZOB_PIECE[rook_idx][rfrm] ^ ZOB_PIECE[rook_idx][rto]
            self.pieces[rook_idx] &= ~(1 << rfrm)
            self.pieces[rook_idx] |= (1 << rto)
        # board / occupancy updates (unified)
        bit_f = 1 << frm; bit_t = 1 << to
        if turn == 0:
            self.occ_white = (self.occ_white & ~bit_f) | bit_t
        else:
            self.occ_black = (self.occ_black & ~bit_f) | bit_t
        if captured_idx != -1 and cap_sq != to:
            # en passant: captured pawn on a different square
            bit_c = 1 << cap_sq
            if turn == 0:
                self.occ_black &= ~bit_c
            else:
                self.occ_white &= ~bit_c
            self.occ_all &= ~bit_c
            self.board[cap_sq] = -1
        elif captured_idx != -1:
            # normal capture on 'to'
            if turn == 0:
                self.occ_black &= ~bit_t
            else:
                self.occ_white &= ~bit_t
        self.occ_all = (self.occ_all & ~bit_f) | bit_t
        self.board[frm] = -1
        self.board[to] = turn*6 + promo if promo else piece_idx
        if flags & FLAG_CASTLE:
            bit_f = 1 << rfrm; bit_t = 1 << rto
            if turn == 0:
                self.occ_white = (self.occ_white & ~bit_f) | bit_t
            else:
                self.occ_black = (self.occ_black & ~bit_f) | bit_t
            self.occ_all = (self.occ_all & ~bit_f) | bit_t
            self.board[rfrm] = -1
            self.board[rto] = turn*6 + 3
        new_castling = self.castling
        if ptype == 5:
            new_castling &= ~(1 if turn == 0 else 4)
            new_castling &= ~(2 if turn == 0 else 8)
        if frm == 0 or to == 0: new_castling &= ~2
        if frm == 7 or to == 7: new_castling &= ~1
        if frm == 56 or to == 56: new_castling &= ~8
        if frm == 63 or to == 63: new_castling &= ~4
        if new_castling != self.castling:
            h ^= ZOB_CASTLING[self.castling] ^ ZOB_CASTLING[new_castling]
            self.castling = new_castling
        new_ep = -1
        if flags & FLAG_DOUBLE:
            new_ep = (frm + to) // 2
        if new_ep != self.ep:
            if self.ep != -1: h ^= ZOB_EP[self.ep & 7]
            if new_ep != -1: h ^= ZOB_EP[new_ep & 7]
            self.ep = new_ep
        if ptype == 0 or captured_idx != -1:
            self.halfmove = 0
        else:
            self.halfmove += 1
        if turn == 1:
            self.fullmove += 1
        h ^= ZOB_SIDE
        self.hash = h
        self.turn ^= 1
        self.hash_history.append(h)
        self.hash_counts[h] = self.hash_counts.get(h, 0) + 1

    def undo_move(self):
        m, captured_idx, cap_sq, castling, ep, halfmove, hash_old = self.undo_stack.pop()
        self.hash_history.pop()
        self.hash_counts[self.hash] -= 1
        if self.hash_counts[self.hash] <= 0:
            del self.hash_counts[self.hash]
        frm = m & 63; to = (m >> 6) & 63; promo = (m >> 12) & 7
        flags = (m >> 16) & 15
        ptype = (m >> 20) & 7
        self.turn ^= 1
        turn = self.turn
        piece_idx = turn*6 + ptype
        if ptype == 5:
            self.king_sq[turn] = frm
        if flags & FLAG_CASTLE:
            if to == 6: rfrm, rto = 7, 5
            elif to == 2: rfrm, rto = 0, 3
            elif to == 62: rfrm, rto = 63, 61
            else: rfrm, rto = 56, 59
            rook_idx = turn*6 + 3
            self.pieces[rook_idx] &= ~(1 << rto)
            self.pieces[rook_idx] |= (1 << rfrm)
            bit_f = 1 << rfrm; bit_t = 1 << rto
            if turn == 0:
                self.occ_white = (self.occ_white & ~bit_t) | bit_f
            else:
                self.occ_black = (self.occ_black & ~bit_t) | bit_f
            self.occ_all = (self.occ_all & ~bit_t) | bit_f
            self.board[rto] = -1
            self.board[rfrm] = rook_idx
        if promo:
            promo_idx = turn*6 + promo
            self.pieces[promo_idx] &= ~(1 << to)
            self.pieces[piece_idx] |= (1 << frm)
            bit_f = 1 << frm; bit_t = 1 << to
            if turn == 0:
                self.occ_white = (self.occ_white & ~bit_t) | bit_f
                self.occ_all = (self.occ_all & ~bit_t) | bit_f
            else:
                self.occ_black = (self.occ_black & ~bit_t) | bit_f
                self.occ_all = (self.occ_all & ~bit_t) | bit_f
            self.board[to] = -1
            self.board[frm] = piece_idx
        else:
            self.pieces[piece_idx] &= ~(1 << to)
            self.pieces[piece_idx] |= (1 << frm)
            bit_f = 1 << frm; bit_t = 1 << to
            if turn == 0:
                self.occ_white = (self.occ_white & ~bit_t) | bit_f
                self.occ_all = (self.occ_all & ~bit_t) | bit_f
            else:
                self.occ_black = (self.occ_black & ~bit_t) | bit_f
                self.occ_all = (self.occ_all & ~bit_t) | bit_f
            self.board[to] = -1
            self.board[frm] = piece_idx
        if captured_idx != -1:
            self.pieces[captured_idx] |= (1 << cap_sq)
            bit = 1 << cap_sq
            if captured_idx < 6:
                self.occ_white |= bit
            else:
                self.occ_black |= bit
            self.occ_all |= bit
            self.board[cap_sq] = captured_idx
        self.castling = castling
        self.ep = ep
        self.halfmove = halfmove
        if self.turn == 1 and self.fullmove > 1:
            self.fullmove -= 1
        self.hash = hash_old

    def make_null(self):
        # push sentinel on undo_stack
        self.undo_stack.append((-1, -1, -1, self.castling, self.ep, self.halfmove, self.hash))
        h = self.hash
        if self.ep != -1:
            h ^= ZOB_EP[self.ep & 7]
            self.ep = -1
        self.halfmove += 1
        h ^= ZOB_SIDE
        self.hash = h
        self.turn ^= 1
        self.hash_history.append(h)
        self.hash_counts[h] = self.hash_counts.get(h, 0) + 1

    def undo_null(self):
        m, cap, cap_sq, castling, ep, halfmove, hash_old = self.undo_stack.pop()
        self.hash_history.pop()
        self.hash_counts[self.hash] -= 1
        if self.hash_counts[self.hash] <= 0:
            del self.hash_counts[self.hash]
        self.turn ^= 1
        self.castling = castling
        self.ep = ep
        self.halfmove = halfmove
        self.hash = hash_old

    # ---------- evaluation ----------
    def _insufficient_material(self):
        minors = 0
        bishop_colors = 0
        for sq, idx in enumerate(self.board):
            if idx < 0 or idx % 6 == 5:
                continue
            pt = idx % 6
            if pt == 0 or pt >= 3:
                return False
            minors += 1
            if pt == 2:
                bishop_colors |= 1 << (((sq & 7) + (sq >> 3)) & 1)
        if minors <= 1:
            return True
        # K+B vs K+B with all bishops on one color is insufficient
        if minors >= 2 and bishop_colors in (1, 2):
            # ensure all minors are bishops
            for idx in self.board:
                if idx >= 0 and idx % 6 not in (5, 2):
                    return False
            return True
        return False

    def evaluate(self):
        # white perspective; single pass over mailbox
        board = self.board
        score = 0
        phase = 0
        w_counts = [0]*8
        b_counts = [0]*8
        w_bishops = 0
        b_bishops = 0
        w_rooks = []
        b_rooks = []
        w_pawns = []
        b_pawns = []
        wk = -1; bk = -1
        for sq in range(64):
            idx = board[sq]
            if idx < 0:
                continue
            white = idx < 6
            pt = idx % 6
            if pt == 5:
                if white: wk = sq
                else: bk = sq
                continue
            if pt == 1 or pt == 2:
                phase += 1
            elif pt == 3:
                phase += 2
            elif pt == 4:
                phase += 4
            if white:
                score += VAL[pt] + PST[pt][sq ^ 56]
            else:
                score -= VAL[pt] + PST[pt][sq]
            if pt == 0:
                if white:
                    w_counts[sq & 7] += 1
                    w_pawns.append(sq)
                else:
                    b_counts[sq & 7] += 1
                    b_pawns.append(sq)
            elif pt == 2:
                if white: w_bishops += 1
                else: b_bishops += 1
            elif pt == 3:
                if white: w_rooks.append(sq)
                else: b_rooks.append(sq)
        if phase > 24: phase = 24
        if wk >= 0:
            score += (PST_KMG[wk ^ 56] * phase + PST_Keg[wk ^ 56] * (24-phase)) // 24
        if bk >= 0:
            score -= (PST_KMG[bk] * phase + PST_Keg[bk] * (24-phase)) // 24
        PASSED_BONUS = (0, 0, 8, 18, 30, 45, 65, 0)
        for f in range(8):
            if w_counts[f] > 1: score -= (w_counts[f]-1)*12
            if b_counts[f] > 1: score += (b_counts[f]-1)*12
            left = w_counts[f-1] if f > 0 else 0
            right = w_counts[f+1] if f < 7 else 0
            if w_counts[f] and left == 0 and right == 0:
                score -= w_counts[f]*10
            left = b_counts[f-1] if f > 0 else 0
            right = b_counts[f+1] if f < 7 else 0
            if b_counts[f] and left == 0 and right == 0:
                score += b_counts[f]*10
        black_pawns = self.pieces[6]
        for sq in w_pawns:
            if not (black_pawns & PAWN_AHEAD_W[sq]):
                score += PASSED_BONUS[sq >> 3]
        white_pawns = self.pieces[0]
        for sq in b_pawns:
            if not (white_pawns & PAWN_AHEAD_B[sq]):
                score -= PASSED_BONUS[(sq >> 3) ^ 7]
        if w_bishops >= 2: score += 30
        if b_bishops >= 2: score -= 30
        for sq in w_rooks:
            if w_counts[sq & 7] == 0: score += 10
        for sq in b_rooks:
            if b_counts[sq & 7] == 0: score -= 10
        return score

    def _signed_eval(self):
        s = self.evaluate()
        return s if self.turn == 0 else -s

    # ---------- ordering ----------
    def see(self, m):
        frm = m & 63; to = (m >> 6) & 63; promo = (m >> 12) & 7
        flags = (m >> 16) & 15
        if not (flags & FLAG_CAPTURE):
            return 0
        attacker = self.board[frm]
        if flags & FLAG_EP:
            victim = 100
            cap_sq = to - 8 if self.turn == 0 else to + 8
        else:
            v = self.board[to]
            if v < 0:
                return 0
            victim = VAL[v % 6]
            cap_sq = to
        if promo:
            attacker_val = VAL[promo]
        else:
            attacker_val = VAL[attacker % 6]
        # simple SEE: gain = victim - attacker if defender can recapture
        # Build attacker sets for 'to' square
        occ = self.occ_all & ~(1 << frm)
        if cap_sq != to:
            occ &= ~(1 << cap_sq)
        # defenders: use board-based attack generation
        gain = victim
        # gather attackers by value ascending (cheap approximation: pawns, knights, bishops, rooks, queens, king)
        # compute attackers
        att = []
        white = self.turn == 0
        # pawns
        f = to & 7
        if white:
            if f > 0 and to >= 9 and self.board[to-9] == 0: att.append(to-9)
            if f < 7 and to >= 7 and self.board[to-7] == 0: att.append(to-7)
        else:
            if f > 0 and to <= 56 and self.board[to+7] == 6: att.append(to+7)
            if f < 7 and to <= 54 and self.board[to+9] == 6: att.append(to+9)
        # knights
        _bb = KNIGHT_ATK[to] & (self.pieces[1] if white else self.pieces[7])
        while _bb:
            _lsb = _bb & -_bb; att.append(_lsb.bit_length() - 1); _bb ^= _lsb
        # sliders
        rays = RAYS[to]
        for di in (4, 5, 6, 7):
            for t in rays[di]:
                if occ >> t & 1:
                    if self.board[t] in ((2, 4) if white else (8, 10)):
                        att.append(t)
                    break
        for di in (0, 1, 2, 3):
            for t in rays[di]:
                if occ >> t & 1:
                    if self.board[t] in ((3, 4) if white else (9, 10)):
                        att.append(t)
                    break
        # king
        _bb = KING_ATK[to] & (self.pieces[5] if white else self.pieces[11])
        while _bb:
            _lsb = _bb & -_bb; att.append(_lsb.bit_length() - 1); _bb ^= _lsb
        # sort attackers by piece value ascending
        def aval(sq):
            idx = self.board[sq]
            return VAL[idx % 6]
        att.sort(key=aval)
        # swap sequence: current attacker captures, then defenders/attackers alternate
        # gain is net for mover; simulate
        # We approximate: first capture gives victim; each subsequent capture loses current attacker
        # Standard swap: values list
        vals = [victim]
        # attacker values in order: first is the moving piece, then att in order
        attackers_vals = [attacker_val] + [aval(sq) for sq in att]
        # Simulate: side to move is the opponent after first capture
        # gain after first capture = victim; then each recapture subtracts previous attacker value
        # Use the classic algorithm with the list of attacker values
        # After first capture, gain = victim. Then for each next attacker, if gain - attacker_value < 0 stop.
        # We track running gain from mover's perspective.
        g = victim
        prev_val = attacker_val
        # opponents alternate; we use att list as recapturers, then our remaining attackers
        # Simplify: alternate through attackers_vals starting with opponent using att[0], then our next, etc.
        # Actually after first capture, opponent recaptures with att[0] (cheapest), then we recapture with next attacker not used.
        # We'll simulate with a stack of (side, value) pairs.
        # Build sequence: first capture already done. Next captures alternate sides.
        # Opponent's attackers: att (all currently enemy pieces attacking to). Our remaining attackers: none tracked separately
        # (the moving piece is gone). For simplicity, after opponent recapture, we have no further attackers in this model
        # unless att includes both sides... att only includes side-to-move pieces. So this SEE is one-sided:
        # it estimates whether the capture is winning vs the cheapest recapture.
        if att:
            g -= aval(att[0])
            # if g >= 0, capture still winning even after recapture; if the recapturing piece is a pawn/knight
            # and g >= 0 we could consider further recaptures, but keep it simple.
        return g

    def _order_moves(self, moves, tt_move, ply):
        scored = []
        pieces = self.pieces
        for m in moves:
            if m == tt_move:
                sc = 1000000
            elif m & (FLAG_CAPTURE << 16):
                frm = m & 63; to = (m >> 6) & 63; promo = (m >> 12) & 7
                if (m >> 16) & FLAG_EP:
                    victim_val = 100
                else:
                    v_idx = self.board[to]
                    victim_val = VAL[v_idx % 6] if v_idx >= 0 else 0
                attacker_val = VAL[(m >> 20) & 7]
                sc = 10000 + victim_val*10 - attacker_val//10
                if promo:
                    sc += 9000 + VAL[promo]
                # SEE-based demotion for losing captures
                if self.see(m) < 0:
                    sc -= 2000
            elif (m >> 12) & 7:
                sc = 9000 + VAL[(m >> 12) & 7]
            elif ply < len(self.killers) and m == self.killers[ply][0]:
                sc = 80000
            elif ply < len(self.killers) and m == self.killers[ply][1]:
                sc = 79000
            else:
                sc = self.history[(m & 63)][((m >> 6) & 63)]
            scored.append((sc, m))
        scored.sort(key=lambda x: x[0], reverse=True)
        return [m for _, m in scored]

    # ---------- search ----------
    def quiescence(self, alpha, beta, ply):
        self.nodes += 1
        self._check_time()
        if self.halfmove >= 100:
            return 0
        if ply > 0 and self.hash_counts.get(self.hash, 0) > 1:
            return 0
        if ply >= 100:
            return self._signed_eval()
        in_check = self.is_attacked(self._king_square(self.turn == 0), self.turn == 1)
        if in_check:
            moves = self.gen_legal()
            if not moves:
                return -MATE + ply
            moves = self._order_moves(moves, 0, ply)
            for m in moves:
                self.make_move(m)
                sc = -self.quiescence(-beta, -alpha, ply+1)
                self.undo_move()
                if sc >= beta:
                    return beta
                if sc > alpha:
                    alpha = sc
            return alpha
        stand_pat = self._signed_eval()
        if stand_pat >= beta:
            return beta
        if stand_pat > alpha:
            alpha = stand_pat
        moves = self.gen_legal(captures_only=True)
        if not moves:
            return alpha
        moves = self._order_moves(moves, 0, ply)
        for m in moves:
            # delta pruning: skip captures that cannot improve alpha even with margin
            to = (m >> 6) & 63
            if (m >> 12) & 7:
                gain = VAL[(m >> 12) & 7]
            elif (m >> 16) & FLAG_EP:
                gain = 100
            else:
                v = self.board[to]
                gain = VAL[v % 6] if v >= 0 else 0
            if gain + 120 < alpha - stand_pat:
                continue
            if (m >> 16) & FLAG_CAPTURE and self.see(m) < -40:
                continue
            self.make_move(m)
            sc = -self.quiescence(-beta, -alpha, ply+1)
            self.undo_move()
            if sc >= beta:
                return beta
            if sc > alpha:
                alpha = sc
        return alpha

    def search(self, depth, alpha, beta, ply, in_null=False):
        self.nodes += 1
        if ply >= 200:
            return self._signed_eval()
        self._check_time()
        if ply > 0:
            if self.halfmove >= 100:
                return 0
            if self.hash_counts.get(self.hash, 0) > 1:
                return 0
        if depth <= 0:
            return self.quiescence(alpha, beta, ply)
        orig_alpha = alpha
        tt_move = 0
        entry = self.tt.get(self.hash)
        if entry is not None:
            e_depth, e_flag, e_score, e_move = entry
            tt_move = e_move
            if e_depth >= depth:
                # adjust mate scores
                sc = e_score
                if sc > MATE - 1000:
                    sc -= ply
                elif sc < -MATE + 1000:
                    sc += ply
                if e_flag == TT_EXACT:
                    return sc
                elif e_flag == TT_LOWER:
                    if sc > alpha: alpha = sc
                elif e_flag == TT_UPPER:
                    if sc < beta: beta = sc
                if alpha >= beta:
                    return sc
        in_check = self.is_attacked(self._king_square(self.turn == 0), self.turn == 1)
        if in_check:
            depth += 1
        # null move pruning
        if depth >= 3 and not in_check and not in_null and ply > 0:
            # need some non-pawn material
            if self.turn == 0:
                has_major = (self.pieces[1] | self.pieces[2] | self.pieces[3] | self.pieces[4]) != 0
            else:
                has_major = (self.pieces[7] | self.pieces[8] | self.pieces[9] | self.pieces[10]) != 0
            if has_major:
                R = 2 if depth < 6 else 3
                self.make_null()
                sc = -self.search(depth-1-R, -beta, -beta+1, ply+1, True)
                self.undo_null()
                if sc >= beta:
                    return beta
        moves = self.gen_legal()
        if not moves:
            return -MATE + ply if in_check else 0
        moves = self._order_moves(moves, tt_move, ply)
        best_score = -INF
        best_move = 0
        for i, m in enumerate(moves):
            frm = m & 63; to = (m >> 6) & 63
            is_cap = bool((m >> 16) & (FLAG_CAPTURE | FLAG_CASTLE))
            # castle flag check above includes? FLAG_CASTLE bit is in flags, but capture detection should be capture only
            is_cap = bool((m >> 16) & FLAG_CAPTURE)
            promo = (m >> 12) & 7
            use_lmr = False
            red_depth = depth - 1
            if i >= 3 and depth >= 3 and not in_check and not is_cap and not promo and m != tt_move:
                if ply >= len(self.killers) or (m != self.killers[ply][0] and m != self.killers[ply][1]):
                    reduction = 1
                    if depth >= 6 and i >= 7:
                        reduction = 2
                    red_depth = max(1, depth - 1 - reduction)
                    use_lmr = True
            self.make_move(m)
            if use_lmr:
                sc = -self.search(red_depth, -alpha-1, -alpha, ply+1)
                if alpha < sc < beta:
                    sc = -self.search(depth-1, -alpha-1, -alpha, ply+1)
            elif i == 0:
                sc = -self.search(depth-1, -beta, -alpha, ply+1)
            else:
                sc = -self.search(depth-1, -alpha-1, -alpha, ply+1)
                if alpha < sc < beta:
                    sc = -self.search(depth-1, -beta, -alpha, ply+1)
            self.undo_move()
            if sc > best_score:
                best_score = sc; best_move = m
            if sc > alpha:
                alpha = sc
            if alpha >= beta:
                if not is_cap and not promo and ply < len(self.killers):
                    if self.killers[ply][0] != m:
                        self.killers[ply][1] = self.killers[ply][0]
                        self.killers[ply][0] = m
                    self.history[frm][to] += depth*depth
                break
        # store TT
        if best_move != 0:
            if best_score <= orig_alpha:
                flag = TT_UPPER
            elif best_score >= beta:
                flag = TT_LOWER
            else:
                flag = TT_EXACT
            sc_store = best_score
            if sc_store > MATE - 1000:
                sc_store += ply
            elif sc_store < -MATE + 1000:
                sc_store -= ply
            old = self.tt.get(self.hash)
            if old is None or depth >= old[0] or len(self.tt) < 1000000:
                self.tt[self.hash] = (depth, flag, sc_store, best_move)
        return best_score

    def root_search(self, depth, alpha, beta):
        self.nodes += 1
        self._check_time()
        entry = self.tt.get(self.hash)
        tt_move = entry[3] if entry else 0
        moves = self.gen_legal()
        if not moves:
            return (-MATE if self.is_attacked(self._king_square(self.turn == 0), self.turn == 1) else 0, 0)
        moves = self._order_moves(moves, tt_move, 0)
        best_score = -INF
        best_move = moves[0]
        for i, m in enumerate(moves):
            self.make_move(m)
            if i == 0:
                sc = -self.search(depth-1, -beta, -alpha, 1)
            else:
                sc = -self.search(depth-1, -alpha-1, -alpha, 1)
                if alpha < sc < beta:
                    sc = -self.search(depth-1, -beta, -alpha, 1)
            self.undo_move()
            if sc > best_score:
                best_score = sc; best_move = m
            if sc > alpha:
                alpha = sc
        # store root
        self.tt[self.hash] = (depth, TT_EXACT, best_score, best_move)
        return best_score, best_move

    def iterative_search(self, max_depth, deadline):
        self.nodes = 0
        self.stop_flag = False
        self.deadline = deadline
        self.killers = [[0,0] for _ in range(128)]
        self.history = [[0]*64 for _ in range(64)]
        legal = self.gen_legal()
        if not legal:
            return 0
        if len(legal) == 1:
            return legal[0]
        best_move = legal[0]
        best_score = 0
        start = time.monotonic()
        try:
            for depth in range(1, max_depth+1):
                if depth >= 4 and abs(best_score) < MATE - 1000:
                    # aspiration window search
                    window = 12 if depth <= 4 else 20
                    sc, mv = self.root_search(depth, best_score - window, best_score + window)
                    if sc <= best_score - window:
                        sc, mv = self.root_search(depth, -INF, best_score - window)
                    elif sc >= best_score + window:
                        sc, mv = self.root_search(depth, best_score + window, INF)
                else:
                    sc, mv = self.root_search(depth, -INF, INF)
                if mv:
                    best_move = mv; best_score = sc
                elapsed_ms = int((time.monotonic()-start)*1000)
                try:
                    print(f"info depth {depth} score cp {best_score if abs(best_score) < MATE-1000 else best_score} nodes {self.nodes} time {elapsed_ms} pv {move_to_uci(best_move)}", flush=True)
                except Exception:
                    pass
                if abs(best_score) >= MATE - 1000:
                    break
                if deadline is not None and time.monotonic() >= deadline - 0.005:
                    break
                if deadline is not None and depth >= 4 and time.monotonic() > start + (deadline-start)*0.9:
                    break
        except SearchAbort:
            pass
        except RecursionError:
            pass
        except Exception:
            pass
        self.deadline = None
        if best_move == 0:
            legal = self.gen_legal()
            if legal:
                best_move = legal[0]
        return best_move

    # ---------- UCI ----------
    def handle_go(self, tokens):
        params = {}
        infinite = False
        max_depth = 64
        movetime = None
        movestogo = None
        i = 0
        while i < len(tokens):
            t = tokens[i]
            if t == 'infinite':
                infinite = True
            elif t == 'depth' and i+1 < len(tokens):
                try: max_depth = int(tokens[i+1])
                except: pass
                i += 1
            elif t == 'movetime' and i+1 < len(tokens):
                try: movetime = int(tokens[i+1])
                except: pass
                i += 1
            elif t in ('wtime','btime','winc','binc','movestogo') and i+1 < len(tokens):
                try: params[t] = int(tokens[i+1])
                except: pass
                i += 1
            i += 1
        deadline = None
        if not infinite and max_depth == 64 and movetime is None and not params:
            # 'go' alone: use 1 sec default
            deadline = time.monotonic() + 1.0
        elif movetime is not None:
            budget = max(0.005, movetime/1000.0*0.95 - 0.002)
            deadline = time.monotonic() + budget
            max_depth = 64
        elif 'wtime' in params or 'btime' in params:
            side_time = params.get('wtime', 0) if self.turn == 0 else params.get('btime', 0)
            inc = params.get('winc', 0) if self.turn == 0 else params.get('binc', 0)
            movestogo = params.get('movestogo')
            if side_time <= 0:
                deadline = time.monotonic() + 0.05
            elif side_time < 1000:
                deadline = time.monotonic() + side_time/1000.0*0.5
            elif movestogo:
                if movestogo == 1:
                    budget = side_time/1000.0*0.9
                else:
                    budget = (side_time + inc*max(0, movestogo-1)) / movestogo / 1000.0 * 0.9
                    if budget > side_time/1000.0 * 0.5:
                        budget = side_time/1000.0 * 0.5
                budget = max(0.01, min(budget, side_time/1000.0 - 0.02 if side_time > 100 else budget))
                deadline = time.monotonic() + budget
            else:
                budget = side_time/1000.0/30.0 + inc/1000.0*0.5
                if budget > side_time/1000.0*0.4:
                    budget = side_time/1000.0*0.4
                budget = max(0.01, budget)
                deadline = time.monotonic() + budget
            if 'depth' in tokens:
                # depth was parsed above if present
                pass
            max_depth = 64
            # if depth explicitly given, respect it and drop deadline? Keep deadline as safety but depth may finish first
            # Detect explicit depth by scanning tokens
            for j, tt in enumerate(tokens):
                if tt == 'depth' and j+1 < len(tokens):
                    max_depth = int(tokens[j+1])
                    deadline = None
                    break
        elif 'depth' in tokens:
            for j, tt in enumerate(tokens):
                if tt == 'depth' and j+1 < len(tokens):
                    max_depth = int(tokens[j+1])
            deadline = None
        if infinite:
            max_depth = 64
            deadline = None
        best = self.iterative_search(max_depth, deadline)
        print(f"bestmove {move_to_uci(best) if best else '0000'}", flush=True)

    def run(self):
        while not self.quit_flag:
            if self.pending_lines:
                line = self.pending_lines.pop(0)
            else:
                line = self._read_line_blocking()
                if line is None:
                    break
            if not line:
                continue
            parts = line.split()
            cmd = parts[0]
            if cmd == 'uci':
                print("id name Baccala", flush=True)
                print("id author Baccala", flush=True)
                print("uciok", flush=True)
            elif cmd == 'isready':
                print("readyok", flush=True)
            elif cmd == 'ucinewgame':
                self.tt.clear()
                self.set_startpos()
            elif cmd == 'position':
                self.set_position(parts[1:])
            elif cmd == 'go':
                self.handle_go(parts[1:])
            elif cmd == 'quit':
                break
            elif cmd == 'stop':
                self.stop_flag = True
            # ignore others

def main():
    Engine().run()

if __name__ == '__main__':
    main()
