import sys, os, time, random, select

# ---------- utilities ----------
def sq_from_name(s):
    return (ord(s[1])-49)*8 + (ord(s[0])-97)

def sq_to_name(sq):
    return chr(97 + (sq & 7)) + chr(49 + (sq >> 3))

def move_to_uci(move):
    frm = move & 63
    to = (move >> 6) & 63
    promo = (move >> 12) & 15
    s = sq_to_name(frm) + sq_to_name(to)
    if promo:
        s += "nobrq"[promo]  # 1:n,2:b,3:r,4:q
    return s

# ---------- precomputed attack tables ----------
KNIGHT_ATTACKS = [0]*64
KING_ATTACKS = [0]*64
PAWN_ATTACKS_W = [0]*64  # attacks from square (white pawn destinations)
PAWN_ATTACKS_B = [0]*64

for _sq in range(64):
    _f = _sq & 7; _r = _sq >> 3
    _bb = 0
    for _df, _dr in ((1,2),(2,1),(-1,2),(-2,1),(1,-2),(2,-1),(-1,-2),(-2,-1)):
        _ff, _rr = _f+_df, _r+_dr
        if 0 <= _ff < 8 and 0 <= _rr < 8:
            _bb |= 1 << (_rr*8+_ff)
    KNIGHT_ATTACKS[_sq] = _bb
    _bb = 0
    for _df in (-1,0,1):
        for _dr in (-1,0,1):
            if _df == 0 and _dr == 0: continue
            _ff, _rr = _f+_df, _r+_dr
            if 0 <= _ff < 8 and 0 <= _rr < 8:
                _bb |= 1 << (_rr*8+_ff)
    KING_ATTACKS[_sq] = _bb
    _bb = 0
    if _r < 7:
        if _f > 0: _bb |= 1 << ((_r+1)*8+_f-1)
        if _f < 7: _bb |= 1 << ((_r+1)*8+_f+1)
    PAWN_ATTACKS_W[_sq] = _bb
    _bb = 0
    if _r > 0:
        if _f > 0: _bb |= 1 << ((_r-1)*8+_f-1)
        if _f < 7: _bb |= 1 << ((_r-1)*8+_f+1)
    PAWN_ATTACKS_B[_sq] = _bb

# Ray directions: 0 N,1 S,2 E,3 W,4 NE,5 NW,6 SE,7 SW
DIR_DF = [0,0,1,-1,1,-1,-1,1]
DIR_DR = [1,-1,0,0,1,1,-1,-1]
RAY_MASK = [[0]*8 for _ in range(64)]
# RAY_PREFIX[sq][dir] is list of 64 ints: for blocker square b in ray, mask of squares up to and including b
RAY_PREFIX = [[[0]*64 for _ in range(8)] for __ in range(64)]
for _sq in range(64):
    _f = _sq & 7; _r = _sq >> 3
    for _d in range(8):
        _mask = 0
        _ff, _rr = _f, _r
        while True:
            _ff += DIR_DF[_d]; _rr += DIR_DR[_d]
            if not (0 <= _ff < 8 and 0 <= _rr < 8):
                break
            _mask |= 1 << (_rr*8+_ff)
            RAY_PREFIX[_sq][_d][_rr*8+_ff] = _mask
        RAY_MASK[_sq][_d] = _mask

def ray_attack(sq, d, occ):
    m = RAY_MASK[sq][d] & occ
    if not m:
        return RAY_MASK[sq][d]
    if d in (0,2,4,5):  # index increasing
        blocker = (m & -m).bit_length() - 1
    else:
        blocker = m.bit_length() - 1
    return RAY_PREFIX[sq][d][blocker]

def bishop_attacks(sq, occ):
    res = 0
    # NE 4
    m = RAY_MASK[sq][4] & occ
    res |= RAY_PREFIX[sq][4][(m & -m).bit_length()-1] if m else RAY_MASK[sq][4]
    m = RAY_MASK[sq][5] & occ
    res |= RAY_PREFIX[sq][5][(m & -m).bit_length()-1] if m else RAY_MASK[sq][5]
    m = RAY_MASK[sq][6] & occ
    res |= RAY_PREFIX[sq][6][m.bit_length()-1] if m else RAY_MASK[sq][6]
    m = RAY_MASK[sq][7] & occ
    res |= RAY_PREFIX[sq][7][m.bit_length()-1] if m else RAY_MASK[sq][7]
    return res

def rook_attacks(sq, occ):
    res = 0
    m = RAY_MASK[sq][0] & occ
    res |= RAY_PREFIX[sq][0][(m & -m).bit_length()-1] if m else RAY_MASK[sq][0]
    m = RAY_MASK[sq][1] & occ
    res |= RAY_PREFIX[sq][1][m.bit_length()-1] if m else RAY_MASK[sq][1]
    m = RAY_MASK[sq][2] & occ
    res |= RAY_PREFIX[sq][2][(m & -m).bit_length()-1] if m else RAY_MASK[sq][2]
    m = RAY_MASK[sq][3] & occ
    res |= RAY_PREFIX[sq][3][m.bit_length()-1] if m else RAY_MASK[sq][3]
    return res

# Passed pawn masks: squares ahead (incl adjacent files) that would block a passed pawn
PASS_MASK_W = [0]*64
PASS_MASK_B = [0]*64
for _sq in range(64):
    _f = _sq & 7; _r = _sq >> 3; _m = 0
    for _ff in (_f-1,_f,_f+1):
        if 0 <= _ff < 8:
            for _rr in range(_r+1, 8):
                _m |= 1 << (_rr*8+_ff)
    PASS_MASK_W[_sq] = _m
    _m = 0
    for _ff in (_f-1,_f,_f+1):
        if 0 <= _ff < 8:
            for _rr in range(_r-1, -1, -1):
                _m |= 1 << (_rr*8+_ff)
    PASS_MASK_B[_sq] = _m

# ---------- PSTs (given rank8 first) ----------
PST_PAWN = [
0,0,0,0,0,0,0,0,
50,50,50,50,50,50,50,50,
10,10,20,30,30,20,10,10,
5,5,10,25,25,10,5,5,
0,0,0,20,20,0,0,0,
5,-5,-10,0,0,-10,-5,5,
5,10,10,-20,-20,10,10,5,
0,0,0,0,0,0,0,0]
PST_KNIGHT = [
-50,-40,-30,-30,-30,-30,-40,-50,
-40,-20,0,0,0,0,-20,-40,
-30,0,10,15,15,10,0,-30,
-30,5,15,20,20,15,5,-30,
-30,0,15,20,20,15,0,-30,
-30,5,10,15,15,10,5,-30,
-40,-20,0,5,5,0,-20,-40,
-50,-40,-30,-30,-30,-30,-40,-50]
PST_BISHOP = [
-20,-10,-10,-10,-10,-10,-10,-20,
-10,0,0,0,0,0,0,-10,
-10,0,5,10,10,5,0,-10,
-10,5,5,10,10,5,5,-10,
-10,0,10,10,10,10,0,-10,
-10,10,10,10,10,10,10,-10,
-10,5,0,0,0,0,5,-10,
-20,-10,-10,-10,-10,-10,-10,-20]
PST_ROOK = [
0,0,0,0,0,0,0,0,
5,10,10,10,10,10,10,5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
0,0,0,5,5,0,0,0]
PST_QUEEN = [
-20,-10,-10,-5,-5,-10,-10,-20,
-10,0,0,0,0,0,0,-10,
-10,0,5,5,5,5,0,-10,
-5,0,5,5,5,5,0,-5,
0,0,5,5,5,5,0,-5,
-10,5,5,5,5,5,0,-10,
-10,0,5,0,0,0,0,-10,
-20,-10,-10,-5,-5,-10,-10,-20]
PST_KING_MG = [
-50,-40,-30,-20,-20,-30,-40,-50,
-30,-20,-10,0,0,-10,-20,-30,
-30,-10,20,30,30,20,-10,-30,
-30,-10,30,40,40,30,-10,-30,
-30,-10,30,40,40,30,-10,-30,
-20,-10,20,20,20,20,-10,-20,
-10,20,0,0,0,0,20,-10,
20,30,10,0,0,10,30,20]
PST_KING_EG = [
0,0,0,0,0,0,0,0,
5,10,10,10,10,10,10,5,
5,15,15,15,15,15,15,5,
0,0,0,20,20,0,0,0,
0,0,20,30,30,20,0,0,
0,20,30,40,40,30,20,0,
20,30,40,50,50,40,30,20,
30,40,50,60,60,50,40,30]
PSTS = [PST_PAWN, PST_KNIGHT, PST_BISHOP, PST_ROOK, PST_QUEEN, PST_KING_MG]
PIECE_VALUES = [100,320,330,500,900,20000]
PHASE_VALUES = [0,1,1,2,4,0]
MAX_PHASE = 24
PASSED_BONUS = [0,0,5,10,20,35,60,100]  # by advancement rank (0..7)

CASTLE_CLEAR = [0]*64
CASTLE_CLEAR[0] = 2   # a1
CASTLE_CLEAR[7] = 1   # h1
CASTLE_CLEAR[4] = 3   # e1
CASTLE_CLEAR[56] = 8  # a8
CASTLE_CLEAR[63] = 4  # h8
CASTLE_CLEAR[60] = 12 # e8

# ---------- Zobrist ----------
_rng = random.Random(20240501)
ZOB_PIECE = [[_rng.getrandbits(64) for _ in range(64)] for __ in range(12)]
ZOB_SIDE = _rng.getrandbits(64)
ZOB_CASTLING = [_rng.getrandbits(64) for _ in range(16)]
ZOB_EP = [_rng.getrandbits(64) for _ in range(64)]

STARTPOS = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

class SearchAbort(Exception):
    pass

# ---------- Board ----------
class Board:
    __slots__ = ('pieces','occ','occ_all','side','castling','ep','halfmove','fullmove','hash','undo_stack','history_counts','history','sq_piece')
    def __init__(self):
        self.pieces = [0]*12
        self.occ = [0,0]
        self.occ_all = 0
        self.side = 0
        self.castling = 0
        self.ep = -1
        self.halfmove = 0
        self.fullmove = 1
        self.hash = 0
        self.undo_stack = []
        self.history_counts = {}
        self.history = []
        self.sq_piece = [-1]*64
        self.load_fen(STARTPOS)

    def compute_hash(self):
        h = 0
        for idx in range(12):
            bb = self.pieces[idx]
            zp = ZOB_PIECE[idx]
            while bb:
                lsb = bb & -bb
                h ^= zp[lsb.bit_length()-1]
                bb ^= lsb
        if self.side:
            h ^= ZOB_SIDE
        h ^= ZOB_CASTLING[self.castling]
        if self.ep != -1:
            h ^= ZOB_EP[self.ep]
        return h

    def load_fen(self, fen):
        parts = fen.split()
        self.pieces = [0]*12
        self.sq_piece = [-1]*64
        self.side = 0
        self.castling = 0
        self.ep = -1
        self.halfmove = 0
        self.fullmove = 1
        if parts:
            rows = parts[0].split('/')
            piece_map = {}
            for i, ch in enumerate("PNBRQK"):
                piece_map[ch] = i
                piece_map[ch.lower()] = 6+i
            for ri, row in enumerate(rows[:8]):
                rank = 7-ri
                file_ = 0
                for ch in row:
                    if ch.isdigit():
                        file_ += int(ch)
                    else:
                        idx = piece_map[ch]
                        self.pieces[idx] |= 1 << (rank*8+file_)
                        self.sq_piece[rank*8+file_] = idx
                        file_ += 1
        if len(parts) > 1:
            self.side = 0 if parts[1] == 'w' else 1
        if len(parts) > 2:
            c = parts[2]
            if 'K' in c: self.castling |= 1
            if 'Q' in c: self.castling |= 2
            if 'k' in c: self.castling |= 4
            if 'q' in c: self.castling |= 8
        if len(parts) > 3 and parts[3] != '-':
            try: self.ep = sq_from_name(parts[3])
            except: self.ep = -1
        if len(parts) > 4:
            try: self.halfmove = int(parts[4])
            except: pass
        if len(parts) > 5:
            try: self.fullmove = int(parts[5])
            except: pass
        self.occ[0] = 0; self.occ[1] = 0
        for idx in range(6):
            self.occ[0] |= self.pieces[idx]
        for idx in range(6,12):
            self.occ[1] |= self.pieces[idx]
        self.occ_all = self.occ[0] | self.occ[1]
        self.hash = self.compute_hash()
        self.undo_stack = []
        self.history = [self.hash]
        self.history_counts = {self.hash: 1}

    def king_square(self, color):
        return self.pieces[color*6+5].bit_length() - 1

    def is_attacked(self, sq, by_color):
        # pawns
        if by_color == 0:  # white pawns attack sq from sq-9, sq-7
            f = sq & 7
            if f > 0 and sq >= 9 and (self.pieces[0] >> (sq-9)) & 1: return True
            if f < 7 and sq >= 7 and (self.pieces[0] >> (sq-7)) & 1: return True
        else:
            f = sq & 7
            if f < 7 and sq < 56 and (self.pieces[6] >> (sq+9)) & 1: return True
            if f > 0 and sq < 56 and (self.pieces[6] >> (sq+7)) & 1: return True
        if KNIGHT_ATTACKS[sq] & self.pieces[by_color*6+1]: return True
        if KING_ATTACKS[sq] & self.pieces[by_color*6+5]: return True
        _bq = self.pieces[by_color*6+2] | self.pieces[by_color*6+4]
        if _bq and (bishop_attacks(sq, self.occ_all) & _bq): return True
        _rq = self.pieces[by_color*6+3] | self.pieces[by_color*6+4]
        if _rq and (rook_attacks(sq, self.occ_all) & _rq): return True
        return False

    def make_move(self, move):
        from_sq = move & 63
        to_sq = (move >> 6) & 63
        promo = (move >> 12) & 15
        special = (move >> 16) & 15
        mover = self.side
        enemy = mover ^ 1
        base = mover*6
        moving_idx = self.sq_piece[from_sq]
        mtype = moving_idx - base
        captured_idx = -1
        captured_sq = to_sq
        is_capture = False
        if special == 2:
            captured_sq = to_sq - 8 if mover == 0 else to_sq + 8
            captured_idx = enemy*6
            is_capture = True
        else:
            _c = self.sq_piece[to_sq]
            if _c >= enemy*6:
                captured_idx = _c; is_capture = True
        self.undo_stack.append((self.castling, self.ep, self.halfmove, self.hash, captured_idx, captured_sq))
        h = self.hash
        h ^= ZOB_PIECE[moving_idx][from_sq]
        if promo:
            h ^= ZOB_PIECE[base+promo][to_sq]
        else:
            h ^= ZOB_PIECE[moving_idx][to_sq]
        if captured_idx != -1:
            h ^= ZOB_PIECE[captured_idx][captured_sq]
        h ^= ZOB_CASTLING[self.castling]
        if self.ep != -1:
            h ^= ZOB_EP[self.ep]
        h ^= ZOB_SIDE
        # bitboards
        self.pieces[moving_idx] &= ~(1 << from_sq)
        if promo:
            self.pieces[base+promo] |= 1 << to_sq
        else:
            self.pieces[moving_idx] |= 1 << to_sq
        if captured_idx != -1:
            self.pieces[captured_idx] &= ~(1 << captured_sq)
        # square->piece array
        self.sq_piece[from_sq] = -1
        self.sq_piece[to_sq] = (base+promo) if promo else moving_idx
        if captured_idx != -1 and captured_sq != to_sq:
            self.sq_piece[captured_sq] = -1
        rook_from = rook_to = -1
        if special == 3 or special == 4:
            rank_base = 0 if mover == 0 else 56
            if special == 3:
                rook_from, rook_to = rank_base+7, rank_base+5
            else:
                rook_from, rook_to = rank_base, rank_base+3
            ridx = base+3
            self.pieces[ridx] &= ~(1 << rook_from)
            self.pieces[ridx] |= 1 << rook_to
            self.sq_piece[rook_from] = -1
            self.sq_piece[rook_to] = ridx
            h ^= ZOB_PIECE[ridx][rook_from] ^ ZOB_PIECE[ridx][rook_to]
        # occupancy
        self.occ[mover] &= ~(1 << from_sq)
        self.occ[mover] |= 1 << to_sq
        if captured_idx != -1:
            self.occ[enemy] &= ~(1 << captured_sq)
        if rook_from != -1:
            self.occ[mover] &= ~(1 << rook_from)
            self.occ[mover] |= 1 << rook_to
        self.occ_all = self.occ[0] | self.occ[1]
        new_castling = self.castling & ~CASTLE_CLEAR[from_sq] & ~CASTLE_CLEAR[to_sq]
        self.castling = new_castling
        h ^= ZOB_CASTLING[new_castling]
        new_ep = ((from_sq + to_sq)//2) if special == 1 else -1
        self.ep = new_ep
        if new_ep != -1:
            h ^= ZOB_EP[new_ep]
        self.hash = h
        self.halfmove = 0 if (mtype == 0 or is_capture) else self.halfmove+1
        if mover == 1:
            self.fullmove += 1
        self.side = enemy
        self.history.append(h)
        self.history_counts[h] = self.history_counts.get(h, 0) + 1

    def unmake_move(self, move):
        from_sq = move & 63
        to_sq = (move >> 6) & 63
        promo = (move >> 12) & 15
        special = (move >> 16) & 15
        castling, ep, halfmove, h, captured_idx, captured_sq = self.undo_stack.pop()
        mover = self.side ^ 1
        base = mover*6
        _moving_restore = base if promo else self.sq_piece[to_sq]
        if promo:
            self.pieces[base+promo] &= ~(1 << to_sq)
            self.pieces[base] |= 1 << from_sq
        else:
            self.pieces[_moving_restore] &= ~(1 << to_sq)
            self.pieces[_moving_restore] |= 1 << from_sq
        if captured_idx != -1:
            self.pieces[captured_idx] |= 1 << captured_sq
        # sq_piece restore
        self.sq_piece[from_sq] = _moving_restore
        if captured_idx != -1:
            self.sq_piece[captured_sq] = captured_idx
            if captured_sq != to_sq:
                self.sq_piece[to_sq] = -1
        else:
            self.sq_piece[to_sq] = -1
        if special == 3 or special == 4:
            rank_base = 0 if mover == 0 else 56
            if special == 3:
                rook_from, rook_to = rank_base+7, rank_base+5
            else:
                rook_from, rook_to = rank_base, rank_base+3
            ridx = base+3
            self.pieces[ridx] &= ~(1 << rook_to)
            self.pieces[ridx] |= 1 << rook_from
            self.sq_piece[rook_to] = -1
            self.sq_piece[rook_from] = ridx
        self.castling = castling
        self.ep = ep
        self.halfmove = halfmove
        _cur_hash = self.hash
        self.hash = h
        self.side = mover
        # occupancy incremental
        self.occ[mover] &= ~(1 << to_sq)
        self.occ[mover] |= 1 << from_sq
        if captured_idx != -1:
            self.occ[mover ^ 1] |= 1 << captured_sq
        if special == 3 or special == 4:
            self.occ[mover] &= ~(1 << rook_to)
            self.occ[mover] |= 1 << rook_from
        self.occ_all = self.occ[0] | self.occ[1]
        self.history.pop()
        cnt = self.history_counts.get(_cur_hash, 0) - 1
        if cnt <= 0:
            self.history_counts.pop(_cur_hash, None)
        else:
            self.history_counts[_cur_hash] = cnt

    def gen_pseudo(self, captures_only=False):
        moves = []
        side = self.side
        enemy = side ^ 1
        own_occ = self.occ[side]
        enemy_occ = self.occ[enemy]
        occ_all = self.occ_all
        ep = self.ep
        base = side*6
        # Pawns
        bb = self.pieces[base]
        if side == 0:  # white
            while bb:
                lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                f = sq & 7; r = sq >> 3
                if r < 7:
                    one = sq+8
                    if not ((occ_all >> one) & 1):
                        if not captures_only or r == 6:
                            if r == 6:
                                for p in (4,3,2,1):
                                    moves.append(sq | (one<<6) | (p<<12))
                            else:
                                moves.append(sq | (one<<6))
                        if r == 1 and not ((occ_all >> (sq+16)) & 1):
                            if not captures_only:
                                moves.append(sq | ((sq+16)<<6) | (1<<16))
                    # captures
                    if f > 0:
                        to = sq+7
                        if (enemy_occ >> to) & 1:
                            if r == 6:
                                for p in (4,3,2,1):
                                    moves.append(sq | (to<<6) | (p<<12))
                            else:
                                moves.append(sq | (to<<6))
                        elif to == ep:
                            moves.append(sq | (to<<6) | (2<<16))
                    if f < 7:
                        to = sq+9
                        if (enemy_occ >> to) & 1:
                            if r == 6:
                                for p in (4,3,2,1):
                                    moves.append(sq | (to<<6) | (p<<12))
                            else:
                                moves.append(sq | (to<<6))
                        elif to == ep:
                            moves.append(sq | (to<<6) | (2<<16))
        else:  # black
            while bb:
                lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
                f = sq & 7; r = sq >> 3
                if r > 0:
                    one = sq-8
                    if not ((occ_all >> one) & 1):
                        if not captures_only or r == 1:
                            if r == 1:
                                for p in (4,3,2,1):
                                    moves.append(sq | (one<<6) | (p<<12))
                            else:
                                moves.append(sq | (one<<6))
                        if r == 6 and not ((occ_all >> (sq-16)) & 1):
                            if not captures_only:
                                moves.append(sq | ((sq-16)<<6) | (1<<16))
                    if f > 0:
                        to = sq-9
                        if (enemy_occ >> to) & 1:
                            if r == 1:
                                for p in (4,3,2,1):
                                    moves.append(sq | (to<<6) | (p<<12))
                            else:
                                moves.append(sq | (to<<6))
                        elif to == ep:
                            moves.append(sq | (to<<6) | (2<<16))
                    if f < 7:
                        to = sq-7
                        if (enemy_occ >> to) & 1:
                            if r == 1:
                                for p in (4,3,2,1):
                                    moves.append(sq | (to<<6) | (p<<12))
                            else:
                                moves.append(sq | (to<<6))
                        elif to == ep:
                            moves.append(sq | (to<<6) | (2<<16))
        # Knights
        bb = self.pieces[base+1]
        while bb:
            lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
            attacks = KNIGHT_ATTACKS[sq] & ~own_occ
            if captures_only:
                attacks &= enemy_occ
            while attacks:
                a_lsb = attacks & -attacks
                moves.append(sq | ((a_lsb.bit_length()-1) << 6))
                attacks ^= a_lsb
        # Bishops
        bb = self.pieces[base+2]
        while bb:
            lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
            attacks = bishop_attacks(sq, occ_all) & ~own_occ
            if captures_only:
                attacks &= enemy_occ
            while attacks:
                a_lsb = attacks & -attacks
                moves.append(sq | ((a_lsb.bit_length()-1) << 6))
                attacks ^= a_lsb
        # Rooks
        bb = self.pieces[base+3]
        while bb:
            lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
            attacks = rook_attacks(sq, occ_all) & ~own_occ
            if captures_only:
                attacks &= enemy_occ
            while attacks:
                a_lsb = attacks & -attacks
                moves.append(sq | ((a_lsb.bit_length()-1) << 6))
                attacks ^= a_lsb
        # Queens
        bb = self.pieces[base+4]
        while bb:
            lsb = bb & -bb; sq = lsb.bit_length()-1; bb ^= lsb
            attacks = (bishop_attacks(sq, occ_all) | rook_attacks(sq, occ_all)) & ~own_occ
            if captures_only:
                attacks &= enemy_occ
            while attacks:
                a_lsb = attacks & -attacks
                moves.append(sq | ((a_lsb.bit_length()-1) << 6))
                attacks ^= a_lsb
        # King
        bb = self.pieces[base+5]
        if bb:
            sq = bb.bit_length()-1
            attacks = KING_ATTACKS[sq] & ~own_occ
            if captures_only:
                attacks &= enemy_occ
            while attacks:
                a_lsb = attacks & -attacks
                moves.append(sq | ((a_lsb.bit_length()-1) << 6))
                attacks ^= a_lsb
            if not captures_only:
                # castling
                if side == 0 and sq == 4:
                    if (self.castling & 1) and not ((occ_all >> 5) & 1) and not ((occ_all >> 6) & 1):
                        if not self.is_attacked(4, 1) and not self.is_attacked(5, 1) and not self.is_attacked(6, 1):
                            moves.append(4 | (6<<6) | (3<<16))
                    if (self.castling & 2) and not ((occ_all >> 3) & 1) and not ((occ_all >> 2) & 1) and not ((occ_all >> 1) & 1):
                        if not self.is_attacked(4, 1) and not self.is_attacked(3, 1) and not self.is_attacked(2, 1):
                            moves.append(4 | (2<<6) | (4<<16))
                elif side == 1 and sq == 60:
                    if (self.castling & 4) and not ((occ_all >> 61) & 1) and not ((occ_all >> 62) & 1):
                        if not self.is_attacked(60, 0) and not self.is_attacked(61, 0) and not self.is_attacked(62, 0):
                            moves.append(60 | (62<<6) | (3<<16))
                    if (self.castling & 8) and not ((occ_all >> 59) & 1) and not ((occ_all >> 58) & 1) and not ((occ_all >> 57) & 1):
                        if not self.is_attacked(60, 0) and not self.is_attacked(59, 0) and not self.is_attacked(58, 0):
                            moves.append(60 | (58<<6) | (4<<16))
        return moves

    def gen_legal(self):
        res = []
        side = self.side
        enemy_king = self.pieces[(side ^ 1)*6+5]
        for mv in self.gen_pseudo(False):
            if (enemy_king >> ((mv >> 6) & 63)) & 1:
                continue
            self.make_move(mv)
            if not self.is_attacked(self.king_square(side), self.side):
                res.append(mv)
            self.unmake_move(mv)
        return res

    def gen_legal_captures(self):
        res = []
        side = self.side
        enemy_king = self.pieces[(side ^ 1)*6+5]
        for mv in self.gen_pseudo(True):
            if (enemy_king >> ((mv >> 6) & 63)) & 1:
                continue
            self.make_move(mv)
            if not self.is_attacked(self.king_square(side), self.side):
                res.append(mv)
            self.unmake_move(mv)
        return res

    def evaluate(self):
        # returns score for side to move
        pieces = self.pieces
        phase = 0
        for idx in range(12):
            t = idx % 6
            if t:
                phase += (pieces[idx].bit_count() * PHASE_VALUES[t])
        if phase > MAX_PHASE: phase = MAX_PHASE
        white = 0; black = 0
        # pawn files
        w_files = [0]*8; b_files = [0]*8
        w_pawns = []; b_pawns = []
        bb = pieces[0]
        while bb:
            l = bb & -bb; sq = l.bit_length()-1; bb ^= l
            w_files[sq & 7] += 1; w_pawns.append(sq)
        bb = pieces[6]
        while bb:
            l = bb & -bb; sq = l.bit_length()-1; bb ^= l
            b_files[sq & 7] += 1; b_pawns.append(sq)
        for t in range(6):
            val = PIECE_VALUES[t]
            pst = PSTS[t]
            # white
            bb = pieces[t]
            while bb:
                l = bb & -bb; sq = l.bit_length()-1; bb ^= l
                if t == 5:
                    bonus = (PST_KING_MG[sq ^ 56]*phase + PST_KING_EG[sq ^ 56]*(MAX_PHASE-phase))//MAX_PHASE
                else:
                    bonus = pst[sq ^ 56]
                white += val + bonus
            # black
            bb = pieces[6+t]
            while bb:
                l = bb & -bb; sq = l.bit_length()-1; bb ^= l
                if t == 5:
                    bonus = (PST_KING_MG[sq]*phase + PST_KING_EG[sq]*(MAX_PHASE-phase))//MAX_PHASE
                else:
                    bonus = pst[sq]
                black += val + bonus
        # pawn structure
        for sq in w_pawns:
            f = sq & 7; r = sq >> 3
            if w_files[f] > 1: white -= 12
            if (f == 0 and w_files[1] == 0) or (f == 7 and w_files[6] == 0) or (0 < f < 7 and w_files[f-1] == 0 and w_files[f+1] == 0):
                white -= 12
            if not (pieces[6] & PASS_MASK_W[sq]):
                white += PASSED_BONUS[r]
            if ((f > 0 and r > 0 and (pieces[0] >> (sq-9)) & 1) or (f > 0 and r < 7 and (pieces[0] >> (sq+7)) & 1) or (f < 7 and r > 0 and (pieces[0] >> (sq-7)) & 1) or (f < 7 and r < 7 and (pieces[0] >> (sq+9)) & 1)):
                white += 8
        for sq in b_pawns:
            f = sq & 7; r = sq >> 3
            if b_files[f] > 1: black -= 12
            if (f == 0 and b_files[1] == 0) or (f == 7 and b_files[6] == 0) or (0 < f < 7 and b_files[f-1] == 0 and b_files[f+1] == 0):
                black -= 12
            if not (pieces[0] & PASS_MASK_B[sq]):
                black += PASSED_BONUS[7-r]
            if ((f > 0 and r > 0 and (pieces[6] >> (sq-9)) & 1) or (f > 0 and r < 7 and (pieces[6] >> (sq+7)) & 1) or (f < 7 and r > 0 and (pieces[6] >> (sq-7)) & 1) or (f < 7 and r < 7 and (pieces[6] >> (sq+9)) & 1)):
                black += 8
        # bishop pair
        if pieces[2].bit_count() >= 2: white += 30
        if pieces[8].bit_count() >= 2: black += 30
        # knight / bishop mobility (small)
        own_occ_w = self.occ[0]; own_occ_b = self.occ[1]
        bb = pieces[1]
        while bb:
            l = bb & -bb; sq = l.bit_length()-1; bb ^= l
            white += (KNIGHT_ATTACKS[sq] & ~own_occ_w).bit_count() * 2
        bb = pieces[7]
        while bb:
            l = bb & -bb; sq = l.bit_length()-1; bb ^= l
            black += (KNIGHT_ATTACKS[sq] & ~own_occ_b).bit_count() * 2
        # rook open / semi-open files
        bb = pieces[3]
        while bb:
            l = bb & -bb; sq = l.bit_length()-1; bb ^= l
            _f = sq & 7
            if w_files[_f] == 0: white += 15 if b_files[_f] == 0 else 8
        bb = pieces[9]
        while bb:
            l = bb & -bb; sq = l.bit_length()-1; bb ^= l
            _f = sq & 7
            if b_files[_f] == 0: black += 15 if w_files[_f] == 0 else 8
        score = white - black
        if self.side == 0:
            return score + 5
        else:
            return -score + 5

# ---------- Search ----------
INF = 1000000
MATE = 100000
TT_MASK = (1<<20) - 1
TT_EXACT = 0; TT_LOWER = 1; TT_UPPER = 2

class Searcher:
    def __init__(self, board):
        self.board = board
        self.tt = [None]*(1<<20)
        self.history_table = [[0]*64 for _ in range(64)]
        self.killers = [[0,0] for _ in range(128)]
        self.eval_cache = {}
        self.nodes = 0
        self.deadline = 0.0
        self.stop_requested = False

    def eval_cached(self):
        h = self.board.hash
        v = self.eval_cache.get(h)
        if v is None:
            v = self.board.evaluate()
            if len(self.eval_cache) < 200000:
                self.eval_cache[h] = v
        return v

    def check_time(self):
        if time.monotonic() >= self.deadline or self.stop_requested:
            raise SearchAbort()
        # poll input for stop during infinite search
        poll_input()
        if globals().get('STOP_FLAG'):
            self.stop_requested = True
            raise SearchAbort()

    def is_capture_or_promo(self, move):
        if ((move >> 12) & 15) or ((move >> 16) & 15) == 2:
            return True
        return self.board.sq_piece[(move >> 6) & 63] >= (self.board.side ^ 1)*6

    def captured_value(self, move):
        to_sq = (move >> 6) & 63
        special = (move >> 16) & 15
        promo = (move >> 12) & 15
        if special == 2:
            v = 100
        else:
            _c = self.board.sq_piece[to_sq]
            v = PIECE_VALUES[_c % 6] if _c >= 0 else 0
        if promo:
            v += PIECE_VALUES[promo] - 100
        return v

    def attacker_value(self, move):
        return PIECE_VALUES[self.board.sq_piece[move & 63] % 6]

    def _attackers(self, sq, by_color, pieces, occ):
        res = []  # list of (value, piece_idx, square)
        # pawns
        if by_color == 0:
            f = sq & 7
            if f > 0 and sq >= 9 and (pieces[0] >> (sq-9)) & 1: res.append((100, 0, sq-9))
            if f < 7 and sq >= 7 and (pieces[0] >> (sq-7)) & 1: res.append((100, 0, sq-7))
        else:
            f = sq & 7
            if f > 0 and sq < 56 and (pieces[6] >> (sq+9)) & 1: res.append((100, 6, sq+9))
            if f < 7 and sq < 54 and (pieces[6] >> (sq+7)) & 1: res.append((100, 6, sq+7))
        bb = KNIGHT_ATTACKS[sq] & pieces[by_color*6+1]
        while bb:
            l = bb & -bb; res.append((320, by_color*6+1, l.bit_length()-1)); bb ^= l
        bb = KING_ATTACKS[sq] & pieces[by_color*6+5]
        while bb:
            l = bb & -bb; res.append((20000, by_color*6+5, l.bit_length()-1)); bb ^= l
        _bq = pieces[by_color*6+2] | pieces[by_color*6+4]
        if _bq:
            bb = bishop_attacks(sq, occ) & _bq
            while bb:
                l = bb & -bb; s2 = l.bit_length()-1
                res.append((330 if (pieces[by_color*6+2] >> s2) & 1 else 900, by_color*6+2 if (pieces[by_color*6+2] >> s2) & 1 else by_color*6+4, s2)); bb ^= l
        _rq = pieces[by_color*6+3] | pieces[by_color*6+4]
        if _rq:
            bb = rook_attacks(sq, occ) & _rq
            while bb:
                l = bb & -bb; s2 = l.bit_length()-1
                res.append((500 if (pieces[by_color*6+3] >> s2) & 1 else 900, by_color*6+3 if (pieces[by_color*6+3] >> s2) & 1 else by_color*6+4, s2)); bb ^= l
        return res

    def see(self, move):
        from_sq = move & 63; to_sq = (move >> 6) & 63
        special = (move >> 16) & 15; promo = (move >> 12) & 15
        if special == 2:
            victim_value = 100
            captured_sq = to_sq - 8 if self.board.side == 0 else to_sq + 8
            captured_idx = (self.board.side ^ 1)*6
        else:
            _c = self.board.sq_piece[to_sq]
            if _c < 0:
                return 0
            victim_value = PIECE_VALUES[_c % 6]
            captured_sq = to_sq; captured_idx = _c
        if promo:
            victim_value = victim_value - 100 + PIECE_VALUES[promo] if False else victim_value
        moving_idx = self.board.sq_piece[from_sq]
        pieces = list(self.board.pieces)
        occ = self.board.occ_all
        # initial capture
        pieces[moving_idx] &= ~(1 << from_sq)
        pieces[captured_idx] &= ~(1 << captured_sq)
        occ &= ~(1 << from_sq)
        if promo:
            pieces[self.board.side*6+promo] |= 1 << to_sq
            cur_idx = self.board.side*6+promo; cur_value = PIECE_VALUES[promo]
        else:
            pieces[moving_idx] |= 1 << to_sq
            cur_idx = moving_idx; cur_value = PIECE_VALUES[moving_idx % 6]
        caps = [victim_value]
        side = self.board.side ^ 1
        while True:
            atts = self._attackers(to_sq, side, pieces, occ)
            if not atts:
                break
            atts.sort(key=lambda x: x[0])
            # if only king attacker, still allow (king capture in SEE is a simplification)
            val, pidx, asq = atts[0]
            caps.append(cur_value)
            # attacker captures cur piece
            pieces[cur_idx] &= ~(1 << to_sq)
            pieces[pidx] &= ~(1 << asq)
            pieces[pidx] |= 1 << to_sq
            occ &= ~(1 << asq)
            cur_idx = pidx; cur_value = val
            side ^= 1
        # evaluate from end, allowing stops for i>=1
        future = 0
        for i in range(len(caps)-1, 0, -1):
            cand = (caps[i] if i % 2 == 0 else -caps[i]) + future
            if i % 2 == 0:  # mover's turn, wants maximise
                future = cand if cand > 0 else 0
            else:
                future = cand if cand < 0 else 0
        return caps[0] + future if len(caps) > 1 else caps[0]

    def order_moves(self, moves, tt_move, ply):
        # compute scores
        scored = []
        for mv in moves:
            sc = 0
            if mv == tt_move:
                sc = 1000000
            else:
                promo = (mv >> 12) & 15
                special = (mv >> 16) & 15
                to_sq = (mv >> 6) & 63
                if special == 2 or promo:
                    sc = 90000
                    if promo: sc += PIECE_VALUES[promo]
                    if special == 2: sc += 1000
                else:
                    _c = self.board.sq_piece[to_sq]
                    if _c >= (self.board.side ^ 1)*6:
                        sc = 80000 + PIECE_VALUES[_c % 6]*10 - PIECE_VALUES[self.board.sq_piece[mv & 63] % 6]//10
                    elif ply < 128:
                        if mv == self.killers[ply][0]:
                            sc = 70000
                        elif mv == self.killers[ply][1]:
                            sc = 69000
                        else:
                            sc = self.history_table[mv & 63][to_sq]
            scored.append((sc, mv))
        scored.sort(key=lambda x: -x[0])
        return [mv for _, mv in scored]

    def qsearch(self, alpha, beta, ply):
        self.nodes += 1
        if (self.nodes & 1023) == 0:
            self.check_time()
        if ply > 0:
            if self.board.halfmove >= 100:
                return 0
            if self.board.history_counts.get(self.board.hash, 0) >= 2:
                return 0
        if ply >= 128:
            return self.eval_cached()
        side = self.board.side
        in_check = self.board.is_attacked(self.board.king_square(side), side ^ 1)
        if not in_check:
            stand_pat = self.eval_cached()
            if stand_pat >= beta:
                return beta
            if stand_pat > alpha:
                alpha = stand_pat
            moves = self.board.gen_legal_captures()
            moves = self.order_moves(moves, 0, ply)
            best = alpha
            for mv in moves:
                # delta pruning
                if ((mv >> 12) & 15) == 0:
                    if stand_pat + self.captured_value(mv) - self.attacker_value(mv) + 120 <= alpha:
                        continue
                    if self.see(mv) < -50:
                        continue
                self.board.make_move(mv)
                try:
                    sc = -self.qsearch(-beta, -alpha, ply+1)
                finally:
                    self.board.unmake_move(mv)
                if sc > best: best = sc
                if sc > alpha: alpha = sc
                if alpha >= beta: break
            return best
        else:
            moves = self.board.gen_legal()
            if not moves:
                return -MATE + ply
            moves = self.order_moves(moves, 0, ply)
            best = -INF
            for mv in moves:
                self.board.make_move(mv)
                try:
                    sc = -self.qsearch(-beta, -alpha, ply+1)
                finally:
                    self.board.unmake_move(mv)
                if sc > best: best = sc
                if sc > alpha: alpha = sc
                if alpha >= beta: break
            return best

    def negamax(self, depth, alpha, beta, ply):
        self.nodes += 1
        if (self.nodes & 1023) == 0:
            self.check_time()
        if ply >= 128:
            return self.eval_cached()
        if ply > 0:
            if self.board.halfmove >= 100:
                return 0
            if self.board.history_counts.get(self.board.hash, 0) >= 2:
                return 0
        if depth <= 0:
            return self.qsearch(alpha, beta, ply)
        # mate distance pruning
        if alpha < -MATE + ply:
            alpha = -MATE + ply
        if beta > MATE - ply:
            beta = MATE - ply
        if alpha >= beta:
            return alpha
        # TT probe
        tt_entry = self.tt[self.board.hash & TT_MASK]
        tt_move = 0
        if tt_entry is not None:
            tt_depth, tt_flag, tt_score, tt_move = tt_entry
            if tt_depth >= depth:
                if tt_score > MATE - 1000: tt_score -= ply
                elif tt_score < -MATE + 1000: tt_score += ply
                if tt_flag == TT_EXACT:
                    return tt_score
                if tt_flag == TT_LOWER and tt_score >= beta:
                    return tt_score
                if tt_flag == TT_UPPER and tt_score <= alpha:
                    return tt_score
        side = self.board.side
        in_check = self.board.is_attacked(self.board.king_square(side), side ^ 1)
        orig_depth = depth
        if in_check:
            depth += 1
        # Null move pruning
        if orig_depth >= 3 and not in_check and (beta - alpha) == 1:
            # need non-pawn material
            has_major = False
            for t in (1,2,3,4):
                if self.board.pieces[side*6+t]:
                    has_major = True; break
            if has_major:
                eval_sc = self.eval_cached()
                if eval_sc >= beta:
                    # make null
                    saved_castling, saved_ep, saved_half, saved_hash = self.board.castling, self.board.ep, self.board.halfmove, self.board.hash
                    self.board.castling = saved_castling; self.board.ep = -1
                    self.board.halfmove += 1
                    self.board.hash = saved_hash ^ ZOB_SIDE
                    if saved_ep != -1:
                        self.board.hash ^= ZOB_EP[saved_ep]
                    self.board.side = side ^ 1
                    self.board.history.append(self.board.hash)
                    self.board.history_counts[self.board.hash] = self.board.history_counts.get(self.board.hash, 0) + 1
                    try:
                        sc = -self.negamax(depth-4, -beta, -beta+1, ply+1)
                    finally:
                        self.board.history.pop()
                        cnt = self.board.history_counts.get(self.board.hash, 0) - 1
                        if cnt <= 0: self.board.history_counts.pop(self.board.hash, None)
                        else: self.board.history_counts[self.board.hash] = cnt
                        self.board.castling = saved_castling; self.board.ep = saved_ep; self.board.halfmove = saved_half; self.board.hash = saved_hash; self.board.side = side
                    if sc >= beta:
                        return beta
        moves = self.board.gen_legal()
        if not moves:
            if in_check:
                return -MATE + ply
            else:
                return 0
        moves = self.order_moves(moves, tt_move, ply)
        alpha_orig = alpha
        best_score = -INF
        best_move = moves[0]
        # futility / razoring: static eval for low-depth non-PV nodes
        _futile_eval = None
        if orig_depth <= 2 and not in_check and (beta - alpha) == 1:
            _futile_eval = self.eval_cached()
            if _futile_eval - (100 * orig_depth) >= beta:
                return _futile_eval
        for idx, mv in enumerate(moves):
            _cap_promo = self.is_capture_or_promo(mv)
            if _futile_eval is not None and idx >= 1 and not _cap_promo:
                if _futile_eval + (120 if orig_depth == 1 else 260) <= alpha:
                    continue
            self.board.make_move(mv)
            try:
                if idx == 0:
                    sc = -self.negamax(depth-1, -beta, -alpha, ply+1)
                else:
                    do_lmr = False
                    reduction = 0
                    if orig_depth >= 3 and idx >= 3 and not _cap_promo:
                        if not (ply < 128 and (mv == self.killers[ply][0] or mv == self.killers[ply][1])):
                            do_lmr = True
                            reduction = 1 if orig_depth < 6 else 2
                    if do_lmr:
                        sc = -self.negamax(depth-1-reduction, -alpha-1, -alpha, ply+1)
                        if sc > alpha and sc < beta:
                            sc = -self.negamax(depth-1, -beta, -alpha, ply+1)
                    else:
                        sc = -self.negamax(depth-1, -alpha-1, -alpha, ply+1)
                        if sc > alpha and sc < beta:
                            sc = -self.negamax(depth-1, -beta, -alpha, ply+1)
            finally:
                self.board.unmake_move(mv)
            if sc > best_score:
                best_score = sc; best_move = mv
            if sc > alpha:
                alpha = sc
            if alpha >= beta:
                if not self.is_capture_or_promo(mv) and ply < 128:
                    if self.killers[ply][0] != mv:
                        self.killers[ply][1] = self.killers[ply][0]
                        self.killers[ply][0] = mv
                    self.history_table[mv & 63][(mv >> 6) & 63] += orig_depth * orig_depth
                break
        # TT store
        if best_score <= alpha_orig:
            flag = TT_UPPER
        elif best_score >= beta:
            flag = TT_LOWER
        else:
            flag = TT_EXACT
        store_score = best_score
        if store_score > MATE - 1000: store_score += ply
        elif store_score < -MATE + 1000: store_score -= ply
        if tt_entry is None or orig_depth >= tt_entry[0]:
            self.tt[self.board.hash & TT_MASK] = (orig_depth, flag, store_score, best_move)
        return best_score

    def search_root(self, max_depth):
        self.nodes = 0
        self.eval_cache = {}
        self.stop_requested = False
        moves = self.board.gen_legal()
        if not moves:
            return None
        if len(moves) == 1:
            return moves[0]
        best_move = moves[0]
        best_score = 0
        # order initial moves by captures
        moves = self.order_moves(moves, 0, 0)
        try:
            for depth in range(1, max_depth+1):
                # if time nearly up, don't start new iteration? let abort handle, but check quickly
                if depth > 1 and time.monotonic() >= self.deadline:
                    break
                alpha = -INF; beta = INF
                cur_best_move = best_move
                cur_best_score = -INF
                iter_moves = moves
                for idx, mv in enumerate(iter_moves):
                    self.board.make_move(mv)
                    try:
                        if idx == 0:
                            sc = -self.negamax(depth-1, -beta, -alpha, 1)
                        else:
                            sc = -self.negamax(depth-1, -alpha-1, -alpha, 1)
                            if sc > alpha and sc < beta:
                                sc = -self.negamax(depth-1, -beta, -alpha, 1)
                    finally:
                        self.board.unmake_move(mv)
                    if sc > cur_best_score:
                        cur_best_score = sc; cur_best_move = mv
                    if sc > alpha:
                        alpha = sc
                best_move = cur_best_move
                best_score = cur_best_score
                # reorder moves for next iteration: best first
                moves.remove(best_move)
                moves.insert(0, best_move)
                if abs(best_score) >= MATE - 100:
                    break
        except SearchAbort:
            pass
        return best_move

# ---------- Input handling (single threaded, non-blocking poll during search) ----------
_in_buf = bytearray()
_pending = []
STOP_FLAG = False
QUIT_FLAG = False

def _fill_blocking():
    try:
        r, _, _ = select.select([0], [], [], None)
    except Exception:
        return False
    if not r:
        return False
    try:
        data = os.read(0, 65536)
    except Exception:
        return False
    if not data:
        return False
    _in_buf.extend(data)
    return True

def read_line():
    while True:
        idx = _in_buf.find(b'\n')
        if idx >= 0:
            line = _in_buf[:idx].decode('utf-8', errors='ignore').strip()
            del _in_buf[:idx+1]
            return line
        if not _fill_blocking():
            return None

def poll_input():
    global STOP_FLAG, QUIT_FLAG
    try:
        r, _, _ = select.select([0], [], [], 0)
    except Exception:
        return
    if not r:
        return
    try:
        data = os.read(0, 65536)
    except Exception:
        return
    if not data:
        return
    _in_buf.extend(data)
    while True:
        idx = _in_buf.find(b'\n')
        if idx < 0:
            break
        line = _in_buf[:idx].decode('utf-8', errors='ignore').strip()
        del _in_buf[:idx+1]
        if not line:
            continue
        cmd = line.split(None, 1)[0]
        if cmd == 'stop':
            STOP_FLAG = True
        elif cmd == 'quit':
            QUIT_FLAG = True
            STOP_FLAG = True
        else:
            _pending.append(line)

def out_line(s):
    sys.stdout.write(s + "\n")
    sys.stdout.flush()

def apply_uci_move(board, uci):
    if len(uci) < 4:
        return False
    try:
        frm = sq_from_name(uci[0:2]); to = sq_from_name(uci[2:4])
    except Exception:
        return False
    promo = 0
    if len(uci) >= 5:
        m = {'q':4,'r':3,'b':2,'n':1}
        promo = m.get(uci[4].lower(), 0)
    for mv in board.gen_legal():
        if (mv & 63) == frm and ((mv >> 6) & 63) == to and ((mv >> 12) & 15) == promo:
            board.make_move(mv)
            return True
    # Fallback: GUI moves are legal; force-apply by decoding type so board never desyncs
    piece = board.sq_piece[frm]
    if piece < 0:
        return False
    ptype = piece % 6
    special = 0
    if ptype == 5 and abs(to - frm) == 2:
        special = 3 if to > frm else 4
    elif ptype == 0 and abs(to - frm) == 16:
        special = 1
    elif ptype == 0 and board.sq_piece[to] < 0 and (frm & 7) != (to & 7):
        special = 2
    board.make_move(frm | (to << 6) | (promo << 12) | (special << 16))
    return True

def perft(board, depth):
    if depth == 0:
        return 1
    moves = board.gen_legal()
    if depth == 1:
        return len(moves)
    total = 0
    for mv in moves:
        board.make_move(mv)
        total += perft(board, depth-1)
        board.unmake_move(mv)
    return total

def main():
    global STOP_FLAG, QUIT_FLAG
    board = Board()
    searcher = Searcher(board)
    while True:
        if _pending:
            line = _pending.pop(0)
        else:
            if QUIT_FLAG:
                break
            line = read_line()
            if line is None:
                break
        if not line:
            continue
        parts = line.split()
        if not parts:
            continue
        cmd = parts[0]
        if cmd == 'quit':
            break
        elif cmd == 'uci':
            out_line("id name Baccala 1.0")
            out_line("id author Baccala")
            out_line("uciok")
        elif cmd == 'isready':
            out_line("readyok")
        elif cmd == 'ucinewgame':
            searcher.tt = [None]*(1<<20)
            searcher.history_table = [[0]*64 for _ in range(64)]
            searcher.killers = [[0,0] for _ in range(128)]
            board = Board()
            searcher.board = board
        elif cmd == 'position':
            # parse
            idx = 1
            if idx < len(parts) and parts[idx] == 'startpos':
                board.load_fen(STARTPOS)
                idx += 1
            elif idx < len(parts) and parts[idx] == 'fen':
                idx += 1
                fen_parts = []
                while idx < len(parts) and parts[idx] != 'moves':
                    fen_parts.append(parts[idx]); idx += 1
                if fen_parts:
                    board.load_fen(' '.join(fen_parts))
            if idx < len(parts) and parts[idx] == 'moves':
                for u in parts[idx+1:]:
                    apply_uci_move(board, u)
            searcher.board = board
        elif cmd == 'go':
            params = {}
            i = 1
            while i < len(parts):
                if parts[i] in ('wtime','btime','winc','binc','movestogo','movetime','depth'):
                    if i+1 < len(parts):
                        try: params[parts[i]] = int(parts[i+1])
                        except: pass
                    i += 2
                elif parts[i] == 'infinite':
                    params['infinite'] = True
                    i += 1
                else:
                    i += 1
            # time management
            color = board.side
            if 'movetime' in params:
                alloc = max(0.01, params['movetime']/1000.0 - 0.01)
                max_depth = 64
            elif params.get('infinite'):
                alloc = float('inf')
                max_depth = 128
            elif 'depth' in params:
                alloc = 30.0
                max_depth = params['depth']
            else:
                time_left = params.get('wtime') if color == 0 else params.get('btime')
                inc = params.get('winc') if color == 0 else params.get('binc')
                if time_left is None:
                    alloc = 5.0
                else:
                    inc = inc or 0
                    movestogo = params.get('movestogo', 30)
                    if movestogo < 1: movestogo = 1
                    tls = time_left / 1000.0; incs = inc / 1000.0
                    alloc = (tls / movestogo) * 0.8 + incs * 0.5
                    alloc = min(alloc, tls * 0.25 + incs * 0.5)
                    alloc = max(0.02, alloc)
                max_depth = 64
            if alloc == float('inf'):
                searcher.deadline = time.monotonic() + 3600.0
            else:
                # reserve small buffer
                searcher.deadline = time.monotonic() + max(0.01, alloc - 0.005)
            STOP_FLAG = False
            QUIT_FLAG = False
            searcher.stop_requested = False
            try:
                best = searcher.search_root(max_depth)
            except Exception:
                legal = board.gen_legal()
                best = legal[0] if legal else None
            if best is not None:
                # safety: verify legality; fall back to first legal move if not
                try:
                    if best not in board.gen_legal():
                        legal = board.gen_legal()
                        best = legal[0] if legal else None
                except Exception:
                    pass
            if best is None:
                legal = board.gen_legal()
                if not legal:
                    out_line("bestmove 0000")
                else:
                    out_line("bestmove " + move_to_uci(legal[0]))
            else:
                out_line("bestmove " + move_to_uci(best))
            STOP_FLAG = False
            if QUIT_FLAG:
                break
        elif cmd == 'stop':
            STOP_FLAG = True
        elif cmd == 'perft':
            try:
                d = int(parts[1]) if len(parts) > 1 else 3
            except:
                d = 3
            print(perft(board, d), flush=True)
        elif cmd == 'eval':
            print(board.evaluate(), flush=True)
        else:
            # ignore setoption, debug, ponder, etc.
            pass

if __name__ == '__main__':
    main()
