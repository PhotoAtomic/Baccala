import sys
import os
import select
import time
import random

# ---------------------------------------------------------------------------
# 0x88 mailbox chess engine, UCI protocol, standard library only.
# Squares: sq = rank*16 + file, rank 0 = rank 1, file 0 = a-file.
# Pieces: 0 empty; white 1..6 = P N B R Q K; black = white + 8.
# Move encoding: (from << 10) | (to << 3) | promo
#   promo: 0 = none, 2 = N, 3 = B, 4 = R, 5 = Q
# ---------------------------------------------------------------------------

WP, WN, WB, WR, WQ, WK = 1, 2, 3, 4, 5, 6
BP, BN, BB, BR, BQ, BK = 9, 10, 11, 12, 13, 14

VAL = [0, 100, 320, 330, 500, 900, 20000]

VALID = [r * 16 + f for r in range(8) for f in range(8)]

BD = (15, 17, -15, -17)   # bishop diagonals
RD = (16, -16, 1, -1)     # rook orthogonals
AD = BD + RD

STARTPOS = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

PIECE_FROM_CHAR = {'P': WP, 'N': WN, 'B': WB, 'R': WR, 'Q': WQ, 'K': WK,
                   'p': BP, 'n': BN, 'b': BB, 'r': BR, 'q': BQ, 'k': BK}
PROMO_FROM_CHAR = {'n': 2, 'b': 3, 'r': 4, 'q': 5, 'N': 2, 'B': 3, 'R': 4, 'Q': 5}
PROMO_TO_CHAR = {2: 'n', 3: 'b', 4: 'r', 5: 'q'}

INF = 10 ** 9
MATE = 100000
MATE_T = MATE - 1000

_GO_KEYWORDS = {'wtime', 'btime', 'winc', 'binc', 'movestogo', 'movetime',
                'depth', 'infinite', 'searchmoves', 'ponder', 'mate', 'nodes'}


def _knight_table():
    t = [None] * 128
    for r in range(8):
        for f in range(8):
            sq = r * 16 + f
            lst = []
            for dr, df in ((2, 1), (2, -1), (-2, 1), (-2, -1),
                           (1, 2), (1, -2), (-1, 2), (-1, -2)):
                nr, nf = r + dr, f + df
                if 0 <= nr < 8 and 0 <= nf < 8:
                    lst.append(nr * 16 + nf)
            t[sq] = tuple(lst)
    return t


def _king_table():
    t = [None] * 128
    for r in range(8):
        for f in range(8):
            sq = r * 16 + f
            lst = []
            for dr in (-1, 0, 1):
                for df in (-1, 0, 1):
                    if dr == 0 and df == 0:
                        continue
                    nr, nf = r + dr, f + df
                    if 0 <= nr < 8 and 0 <= nf < 8:
                        lst.append(nr * 16 + nf)
            t[sq] = tuple(lst)
    return t


KNIGHT = _knight_table()
KING = _king_table()

# Piece-square tables, visual layout rank 8 -> rank 1 (white perspective)
PST_PAWN = [
    0, 0, 0, 0, 0, 0, 0, 0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
    5, 5, 10, 25, 25, 10, 5, 5,
    0, 0, 0, 20, 20, 0, 0, 0,
    5, -5, -10, 0, 0, -10, -5, 5,
    5, 10, 10, -20, -20, 10, 10, 5,
    0, 0, 0, 0, 0, 0, 0, 0]
PST_KNIGHT = [
    -50, -40, -30, -30, -30, -30, -40, -50,
    -40, -20, 0, 0, 0, 0, -20, -40,
    -30, 0, 10, 15, 15, 10, 0, -30,
    -30, 5, 15, 20, 20, 15, 5, -30,
    -30, 0, 15, 20, 20, 15, 0, -30,
    -30, 5, 10, 15, 15, 10, 5, -30,
    -40, -20, 0, 5, 5, 0, -20, -40,
    -50, -40, -30, -30, -30, -30, -40, -50]
PST_BISHOP = [
    -20, -10, -10, -10, -10, -10, -10, -20,
    -10, 0, 0, 0, 0, 0, 0, -10,
    -10, 0, 5, 10, 10, 5, 0, -10,
    -10, 5, 5, 10, 10, 5, 5, -10,
    -10, 0, 10, 10, 10, 10, 0, -10,
    -10, 10, 10, 10, 10, 10, 10, -10,
    -10, 5, 0, 0, 0, 0, 5, -10,
    -20, -10, -10, -10, -10, -10, -10, -20]
PST_ROOK = [
    0, 0, 0, 0, 0, 0, 0, 0,
    5, 10, 10, 10, 10, 10, 10, 5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    -5, 0, 0, 0, 0, 0, 0, -5,
    0, 0, 0, 5, 5, 0, 0, 0]
PST_QUEEN = [
    -20, -10, -10, -5, -5, -10, -10, -20,
    -10, 0, 0, 0, 0, 0, 0, -10,
    -10, 0, 5, 5, 5, 5, 0, -10,
    -5, 0, 5, 5, 5, 5, 0, -5,
    0, 0, 5, 5, 5, 5, 0, -5,
    -10, 5, 5, 5, 5, 5, 0, -10,
    -10, 0, 5, 0, 0, 0, 0, -10,
    -20, -10, -10, -5, -5, -10, -10, -20]
PST_KING = [
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -30, -40, -40, -50, -50, -40, -40, -30,
    -20, -30, -30, -40, -40, -30, -30, -20,
    -10, -20, -20, -20, -20, -20, -20, -10,
    20, 20, 0, 0, 0, 0, 20, 20,
    20, 30, 10, 0, 0, 10, 30, 20]

PST_TABLES = [None, PST_PAWN, PST_KNIGHT, PST_BISHOP, PST_ROOK, PST_QUEEN, PST_KING]

PSTW = [[0] * 128 for _ in range(8)]
PSTB = [[0] * 128 for _ in range(8)]
for _t in range(1, 7):
    _tab = PST_TABLES[_t]
    for _r in range(8):
        for _f in range(8):
            _sq = _r * 16 + _f
            PSTW[_t][_sq] = _tab[(7 - _r) * 8 + _f]
            PSTB[_t][_sq] = _tab[_r * 8 + _f]


CONTRIB = [[0] * 128 for _ in range(16)]
for _p in list(range(1, 7)) + list(range(9, 15)):
    _t = _p & 7
    if _p < 8:
        for _sq in VALID:
            CONTRIB[_p][_sq] = VAL[_t] + PSTW[_t][_sq]
    else:
        for _sq in VALID:
            CONTRIB[_p][_sq] = -(VAL[_t] + PSTB[_t][_sq])


def contrib(p, sq):
    return CONTRIB[p][sq]


_rng = random.Random(0x5EED5EED)
ZP = [[_rng.getrandbits(64) for _ in range(128)] for _ in range(16)]
ZC = [_rng.getrandbits(64) for _ in range(16)]
ZE = [_rng.getrandbits(64) for _ in range(8)]
ZS = _rng.getrandbits(64)


def uci_to_move(s):
    if len(s) < 4:
        return None
    f1 = ord(s[0]) - 97
    r1 = ord(s[1]) - 49
    f2 = ord(s[2]) - 97
    r2 = ord(s[3]) - 49
    if not (0 <= f1 < 8 and 0 <= r1 < 8 and 0 <= f2 < 8 and 0 <= r2 < 8):
        return None
    promo = PROMO_FROM_CHAR.get(s[4], 0) if len(s) > 4 else 0
    return ((r1 * 16 + f1) << 10) | ((r2 * 16 + f2) << 3) | promo


def move_to_uci(m):
    frm = m >> 10
    to = (m >> 3) & 127
    promo = m & 7
    s = ('abcdefgh'[frm & 7] + str((frm >> 4) + 1) +
         'abcdefgh'[to & 7] + str((to >> 4) + 1))
    if promo:
        s += PROMO_TO_CHAR[promo]
    return s


class SearchTimeout(Exception):
    pass


INBUF = b''
QUIT = False


def read_line(block=True):
    global INBUF
    while True:
        idx = INBUF.find(b'\n')
        if idx >= 0:
            line = INBUF[:idx]
            INBUF = INBUF[idx + 1:]
            return line.decode('utf-8', 'replace').strip()
        if block:
            select.select([0], [], [])
        else:
            r, _, _ = select.select([0], [], [], 0)
            if not r:
                return None
        data = os.read(0, 65536)
        if not data:
            return None
        INBUF += data


def out(s):
    sys.stdout.write(s + '\n')
    sys.stdout.flush()


class Engine:
    def __init__(self):
        self.board = [0] * 128
        self.side = 0
        self.castle = 0
        self.ep = -1
        self.ep_hash = -1
        self.halfmove = 0
        self.king = [0, 0]
        self.hash = 0
        self.score = 0
        self.undo = []
        self.rep = []
        self.nodes = 0
        self.tt = {}
        self.killers = [[0, 0] for _ in range(128)]
        self.null_stack = []
        self.nbis = [0, 0]
        self.nmat = [0, 0]
        self.history = [0] * 16384
        self.deadline = float('inf')
        self.infinite = False
        self.stop_flag = False
        self.pending = []
        self.load_fen(STARTPOS)

    # ---------------- setup ----------------

    def load_fen(self, fen):
        parts = fen.split()
        placement = parts[0]
        b = [0] * 128
        rank = 7
        file = 0
        for ch in placement:
            if ch == '/':
                rank -= 1
                file = 0
            elif '1' <= ch <= '8':
                file += int(ch)
            else:
                b[(rank << 4) | file] = PIECE_FROM_CHAR[ch]
                file += 1
        self.board = b
        self.side = 0 if (len(parts) < 2 or parts[1] == 'w') else 1
        cstr = parts[2] if len(parts) > 2 else '-'
        castle = 0
        if 'K' in cstr:
            castle |= 1
        if 'Q' in cstr:
            castle |= 2
        if 'k' in cstr:
            castle |= 4
        if 'q' in cstr:
            castle |= 8
        self.castle = castle
        epstr = parts[3] if len(parts) > 3 else '-'
        ep = -1
        ep_hash = -1
        if epstr != '-' and len(epstr) >= 2:
            f = ord(epstr[0]) - 97
            r = ord(epstr[1]) - 49
            if 0 <= f < 8 and 0 <= r < 8:
                ep = (r << 4) | f
                base = ep + (16 if self.side == 1 else -16)
                epawn = BP if self.side == 1 else WP
                for s in (base - 1, base + 1):
                    if not (s & 0x88) and b[s] == epawn:
                        ep_hash = ep & 7
                        break
        self.ep = ep
        self.ep_hash = ep_hash
        self.halfmove = int(parts[4]) if len(parts) > 4 and parts[4].isdigit() else 0
        self.king = [0, 0]
        h = 0
        score = 0
        self.nbis = [0, 0]
        self.nmat = [0, 0]
        for sq in VALID:
            p = b[sq]
            if p:
                h ^= ZP[p][sq]
                score += contrib(p, sq)
                t = p & 7
                c = p >> 3
                if t == 3:
                    self.nbis[c] += 1
                if t != 1 and t != 6:
                    self.nmat[c] += 1
                if p == WK:
                    self.king[0] = sq
                elif p == BK:
                    self.king[1] = sq
        if self.side == 1:
            h ^= ZS
        h ^= ZC[castle]
        if ep_hash >= 0:
            h ^= ZE[ep_hash]
        self.hash = h
        self.score = score
        self.undo = []
        self.rep = [h]

    def new_game(self):
        self.tt.clear()
        self.killers = [[0, 0] for _ in range(128)]
        self.null_stack = []
        self.history = [0] * 16384
        self.load_fen(STARTPOS)

    def set_position(self, args):
        if not args:
            return
        if args[0] == 'startpos':
            fen = STARTPOS
            rest = args[1:]
        elif args[0] == 'fen':
            fields = []
            i = 1
            while i < len(args) and args[i] != 'moves':
                fields.append(args[i])
                i += 1
            fen = ' '.join(fields)
            rest = args[i + 1:] if i < len(args) else []
        else:
            return
        self.load_fen(fen)
        if rest and rest[0] == 'moves':
            rest = rest[1:]
        for mv in rest:
            m = uci_to_move(mv)
            if m is not None:
                self.make_legal(m)

    # ---------------- debug helpers ----------------

    def hash_slow(self):
        h = 0
        for sq in VALID:
            p = self.board[sq]
            if p:
                h ^= ZP[p][sq]
        if self.side:
            h ^= ZS
        h ^= ZC[self.castle]
        if self.ep_hash >= 0:
            h ^= ZE[self.ep_hash]
        return h

    def eval_slow(self):
        s = 0
        for sq in VALID:
            p = self.board[sq]
            if p:
                s += contrib(p, sq)
        return s

    def evaluate(self):
        s = self.score
        if self.nbis[0] >= 2:
            s += 30
        if self.nbis[1] >= 2:
            s -= 30
        return s if self.side == 0 else -s

    # ---------------- attacks ----------------

    def is_attacked(self, sq, by):
        b = self.board
        if by == 0:
            s = sq - 15
            if not (s & 0x88) and b[s] == WP:
                return True
            s = sq - 17
            if not (s & 0x88) and b[s] == WP:
                return True
            knight = WN
            king = WK
            rook = WR
            bishop = WB
            queen = WQ
        else:
            s = sq + 15
            if not (s & 0x88) and b[s] == BP:
                return True
            s = sq + 17
            if not (s & 0x88) and b[s] == BP:
                return True
            knight = BN
            king = BK
            rook = BR
            bishop = BB
            queen = BQ
        for s in KNIGHT[sq]:
            if b[s] == knight:
                return True
        for s in KING[sq]:
            if b[s] == king:
                return True
        for d in RD:
            s = sq + d
            while not (s & 0x88):
                p = b[s]
                if p != 0:
                    if p == rook or p == queen:
                        return True
                    break
                s += d
        for d in BD:
            s = sq + d
            while not (s & 0x88):
                p = b[s]
                if p != 0:
                    if p == bishop or p == queen:
                        return True
                    break
                s += d
        return False

    # ---------------- move generation ----------------

    def gen_pseudo(self, captures_only=False):
        b = self.board
        side = self.side
        moves = []
        ap = moves.append
        ep = self.ep
        castle = self.castle
        is_att = self.is_attacked
        for sq in VALID:
            p = b[sq]
            if p == 0 or (p >> 3) != side:
                continue
            t = p & 7
            if t == 1:
                fwd = 16 if side == 0 else -16
                one = sq + fwd
                promo_rank = 7 if side == 0 else 0
                if not (one & 0x88) and b[one] == 0:
                    if (one >> 4) == promo_rank:
                        base = (sq << 10) | (one << 3)
                        ap(base | 2)
                        ap(base | 3)
                        ap(base | 4)
                        ap(base | 5)
                    elif not captures_only:
                        ap((sq << 10) | (one << 3))
                        if (sq >> 4) == (1 if side == 0 else 6):
                            two = sq + (fwd << 1)
                            if b[two] == 0:
                                ap((sq << 10) | (two << 3))
                for d in (fwd - 1, fwd + 1):
                    to = sq + d
                    if to & 0x88:
                        continue
                    tp = b[to]
                    if tp != 0:
                        if (tp >> 3) != side:
                            if (to >> 4) == promo_rank:
                                base = (sq << 10) | (to << 3)
                                ap(base | 2)
                                ap(base | 3)
                                ap(base | 4)
                                ap(base | 5)
                            else:
                                ap((sq << 10) | (to << 3))
                    elif to == ep:
                        ap((sq << 10) | (to << 3))
            elif t == 2:
                for to in KNIGHT[sq]:
                    tp = b[to]
                    if tp == 0:
                        if not captures_only:
                            ap((sq << 10) | (to << 3))
                    elif (tp >> 3) != side:
                        ap((sq << 10) | (to << 3))
            elif t == 6:
                for to in KING[sq]:
                    tp = b[to]
                    if tp == 0:
                        if not captures_only:
                            ap((sq << 10) | (to << 3))
                    elif (tp >> 3) != side:
                        ap((sq << 10) | (to << 3))
                if not captures_only:
                    if side == 0:
                        if (castle & 1 and b[0x07] == WR and b[0x05] == 0 and b[0x06] == 0
                                and not is_att(0x04, 1) and not is_att(0x05, 1)
                                and not is_att(0x06, 1)):
                            ap((0x04 << 10) | (0x06 << 3))
                        if (castle & 2 and b[0x00] == WR and b[0x03] == 0 and b[0x02] == 0
                                and b[0x01] == 0 and not is_att(0x04, 1)
                                and not is_att(0x03, 1) and not is_att(0x02, 1)):
                            ap((0x04 << 10) | (0x02 << 3))
                    else:
                        if (castle & 4 and b[0x77] == BR and b[0x75] == 0 and b[0x76] == 0
                                and not is_att(0x74, 0) and not is_att(0x75, 0)
                                and not is_att(0x76, 0)):
                            ap((0x74 << 10) | (0x76 << 3))
                        if (castle & 8 and b[0x70] == BR and b[0x73] == 0 and b[0x72] == 0
                                and b[0x71] == 0 and not is_att(0x74, 0)
                                and not is_att(0x73, 0) and not is_att(0x72, 0)):
                            ap((0x74 << 10) | (0x72 << 3))
            else:
                if t == 3:
                    dirs = BD
                elif t == 4:
                    dirs = RD
                else:
                    dirs = AD
                for d in dirs:
                    to = sq + d
                    while not (to & 0x88):
                        tp = b[to]
                        if tp == 0:
                            if not captures_only:
                                ap((sq << 10) | (to << 3))
                        else:
                            if (tp >> 3) != side:
                                ap((sq << 10) | (to << 3))
                            break
                        to += d
        return moves

    def gen_legal(self, captures_only=False):
        res = []
        for m in self.gen_pseudo(captures_only):
            if self.make_legal(m):
                self.unmake()
                res.append(m)
        return res

    # ---------------- make / unmake ----------------

    def make(self, m):
        frm = m >> 10
        to = (m >> 3) & 127
        promo = m & 7
        b = self.board
        piece = b[frm]
        t = piece & 7
        side = self.side
        captured = b[to]
        cap_sq = to
        if t == 1 and to == self.ep and captured == 0 and (frm & 7) != (to & 7):
            cap_sq = to - 16 if side == 0 else to + 16
            captured = b[cap_sq]
        castle_rook = None
        if t == 6 and abs((to & 7) - (frm & 7)) == 2:
            if to > frm:
                castle_rook = ((frm & 0x70) | 7, (frm & 0x70) | 5)
            else:
                castle_rook = ((frm & 0x70) | 0, (frm & 0x70) | 3)
        new_ep = -1
        new_ep_hash = -1
        if t == 1 and abs(to - frm) == 32:
            step = 16 if side == 0 else -16
            new_ep = frm + step
            base = new_ep + step
            epawn = BP if side == 0 else WP
            s = base - 1
            if not (s & 0x88) and b[s] == epawn:
                new_ep_hash = new_ep & 7
            else:
                s = base + 1
                if not (s & 0x88) and b[s] == epawn:
                    new_ep_hash = new_ep & 7
        new_castle = self.castle
        if t == 6:
            new_castle &= 12 if side == 0 else 3
        if piece == WR:
            if frm == 0x00:
                new_castle &= 13
            elif frm == 0x07:
                new_castle &= 14
        elif piece == BR:
            if frm == 0x70:
                new_castle &= 7
            elif frm == 0x77:
                new_castle &= 11
        if captured == WR:
            if cap_sq == 0x00:
                new_castle &= 13
            elif cap_sq == 0x07:
                new_castle &= 14
        elif captured == BR:
            if cap_sq == 0x70:
                new_castle &= 7
            elif cap_sq == 0x77:
                new_castle &= 11
        h = self.hash
        h ^= ZP[piece][frm]
        if captured:
            h ^= ZP[captured][cap_sq]
        if promo:
            h ^= ZP[promo | (side << 3)][to]
        else:
            h ^= ZP[piece][to]
        if castle_rook is not None:
            rf, rt = castle_rook
            rp = b[rf]
            h ^= ZP[rp][rf] ^ ZP[rp][rt]
        if new_castle != self.castle:
            h ^= ZC[self.castle] ^ ZC[new_castle]
        if self.ep_hash >= 0:
            h ^= ZE[self.ep_hash]
        if new_ep_hash >= 0:
            h ^= ZE[new_ep_hash]
        h ^= ZS
        self.score -= CONTRIB[piece][frm]
        if captured:
            self.score -= CONTRIB[captured][cap_sq]
            ct = captured & 7
            if ct == 3:
                self.nbis[side ^ 1] -= 1
            if ct != 1 and ct != 6:
                self.nmat[side ^ 1] -= 1
        if castle_rook is not None:
            rf, rt = castle_rook
            rp = b[rf]
            self.score -= CONTRIB[rp][rf]
            self.score += CONTRIB[rp][rt]
        if promo:
            self.score += CONTRIB[promo | (side << 3)][to]
            if promo == 3:
                self.nbis[side] += 1
            self.nmat[side] += 1
        else:
            self.score += CONTRIB[piece][to]
        b[frm] = 0
        if captured:
            b[cap_sq] = 0
        if castle_rook is not None:
            rf, rt = castle_rook
            b[rt] = b[rf]
            b[rf] = 0
        b[to] = (promo | (side << 3)) if promo else piece
        if t == 6:
            self.king[side] = to
        self.undo.append((m, captured, cap_sq, self.castle, self.ep, self.ep_hash,
                          self.halfmove, self.hash, castle_rook))
        self.castle = new_castle
        self.ep = new_ep
        self.ep_hash = new_ep_hash
        self.halfmove = 0 if (t == 1 or captured) else self.halfmove + 1
        self.hash = h
        self.side = side ^ 1
        self.rep.append(h)

    def unmake(self):
        (m, captured, cap_sq, castle, ep, ep_hash, halfmove, h,
         castle_rook) = self.undo.pop()
        self.rep.pop()
        frm = m >> 10
        to = (m >> 3) & 127
        promo = m & 7
        b = self.board
        side = self.side ^ 1
        cur = b[to]
        piece = (WP if side == 0 else BP) if promo else cur
        t = piece & 7
        self.score -= CONTRIB[cur][to]
        if captured:
            self.score += CONTRIB[captured][cap_sq]
            ct = captured & 7
            if ct == 3:
                self.nbis[side ^ 1] += 1
            if ct != 1 and ct != 6:
                self.nmat[side ^ 1] += 1
        if castle_rook is not None:
            rf, rt = castle_rook
            rp = b[rt]
            self.score -= CONTRIB[rp][rt]
            self.score += CONTRIB[rp][rf]
        if promo:
            if promo == 3:
                self.nbis[side] -= 1
            self.nmat[side] -= 1
        self.score += CONTRIB[piece][frm]
        b[frm] = piece
        b[to] = 0
        if captured:
            b[cap_sq] = captured
        if castle_rook is not None:
            rf, rt = castle_rook
            b[rf] = b[rt]
            b[rt] = 0
        if t == 6:
            self.king[side] = frm
        self.side = side
        self.castle = castle
        self.ep = ep
        self.ep_hash = ep_hash
        self.halfmove = halfmove
        self.hash = h

    def make_legal(self, m):
        frm = m >> 10
        to = (m >> 3) & 127
        piece = self.board[frm]
        if (piece & 7) == 6 and abs((to & 7) - (frm & 7)) == 2:
            opp = self.side ^ 1
            step = 1 if to > frm else -1
            if (self.is_attacked(frm, opp) or self.is_attacked(frm + step, opp)
                    or self.is_attacked(to, opp)):
                return False
        self.make(m)
        if self.is_attacked(self.king[self.side ^ 1], self.side):
            self.unmake()
            return False
        return True

    # ---------------- search ----------------

    def is_repetition(self):
        if self.halfmove == 0:
            return False
        h = self.hash
        rep = self.rep
        n = len(rep)
        limit = n - 1 - self.halfmove
        if limit < 0:
            limit = 0
        cnt = 0
        for i in range(n - 2, limit - 1, -1):
            if rep[i] == h:
                cnt += 1
                if cnt >= 2:
                    return True
        return False

    def score_moves(self, moves, tt_move, ply):
        b = self.board
        ep = self.ep
        side = self.side
        history = self.history
        k = self.killers[ply]
        k0 = k[0]
        k1 = k[1]
        scored = []
        ap = scored.append
        for m in moves:
            if m == tt_move:
                ap((20000000, m))
                continue
            frm = m >> 10
            to = (m >> 3) & 127
            promo = m & 7
            cap = b[to]
            if cap == 0 and promo == 0 and (b[frm] & 7) == 1 and to == ep \
                    and (frm & 7) != (to & 7):
                cap = BP if side == 0 else WP
            if promo:
                ap((10000000 + VAL[promo], m))
            elif cap:
                ap((1000000 + VAL[cap & 7] * 16 - VAL[b[frm] & 7], m))
            elif m == k0:
                ap((900000, m))
            elif m == k1:
                ap((800000, m))
            else:
                ap((history[frm * 128 + to], m))
        return scored

    def make_null(self):
        h = self.hash ^ ZS
        if self.ep_hash >= 0:
            h ^= ZE[self.ep_hash]
        self.null_stack.append((self.hash, self.ep, self.ep_hash))
        self.hash = h
        self.ep = -1
        self.ep_hash = -1
        self.side ^= 1
        self.rep.append(h)

    def unmake_null(self):
        h, ep, ep_hash = self.null_stack.pop()
        self.rep.pop()
        self.side ^= 1
        self.hash = h
        self.ep = ep
        self.ep_hash = ep_hash

    def check_time(self):
        if self.infinite:
            self.poll_input()
            if self.stop_flag:
                raise SearchTimeout
        elif time.monotonic() >= self.deadline:
            raise SearchTimeout
        if (self.nodes & 16383) == 0:
            hist = self.history
            for i in range(16384):
                hist[i] >>= 1

    def poll_input(self):
        global INBUF, QUIT
        try:
            r, _, _ = select.select([0], [], [], 0)
        except Exception:
            return
        if not r:
            return
        data = os.read(0, 65536)
        if not data:
            self.stop_flag = True
            return
        INBUF += data
        while True:
            idx = INBUF.find(b'\n')
            if idx < 0:
                break
            line = INBUF[:idx].decode('utf-8', 'replace').strip()
            INBUF = INBUF[idx + 1:]
            if line == 'stop':
                self.stop_flag = True
            elif line == 'quit':
                self.stop_flag = True
                QUIT = True
            elif line:
                self.pending.append(line)

    def negamax(self, alpha, beta, depth, ply):
        if (self.nodes & 127) == 0:
            self.check_time()
        self.nodes += 1
        if ply > 100:
            return self.evaluate()
        if ply > 0:
            if self.halfmove >= 100:
                return 0
            if self.is_repetition():
                return 0
        if depth <= 0:
            return self.qsearch(alpha, beta, ply)
        h = self.hash
        entry = self.tt.get(h)
        tt_move = 0
        if entry is not None:
            ed, flag, escore, emove = entry
            if escore > MATE_T:
                escore -= ply
            elif escore < -MATE_T:
                escore += ply
            if ed >= depth:
                if flag == 0:
                    return escore
                if flag == 1:
                    if escore >= beta:
                        return escore
                elif escore <= alpha:
                    return escore
            tt_move = emove
        in_check = None
        if depth >= 3:
            in_check = self.is_attacked(self.king[self.side], self.side ^ 1)
            if not in_check and self.nmat[self.side] > 0:
                self.make_null()
                try:
                    sc = -self.negamax(-beta, -beta + 1, depth - 4, ply + 1)
                finally:
                    self.unmake_null()
                if sc >= beta:
                    return sc
            if in_check:
                depth += 1
        moves = self.gen_pseudo()
        if not moves:
            if in_check is None:
                in_check = self.is_attacked(self.king[self.side], self.side ^ 1)
            if in_check:
                return -MATE + ply
            return 0
        scored = self.score_moves(moves, tt_move, ply)
        scored.sort(reverse=True)
        alpha_orig = alpha
        best = -INF
        best_move = 0
        first = True
        move_num = 0
        board = self.board
        ep = self.ep
        for s, m in scored:
            frm = m >> 10
            to = (m >> 3) & 127
            promo = m & 7
            cap = board[to]
            quiet = (cap == 0 and promo == 0 and not (
                (board[frm] & 7) == 1 and to == ep and (frm & 7) != (to & 7)))
            if not self.make_legal(m):
                continue
            move_num += 1
            try:
                if first:
                    sc = -self.negamax(-beta, -alpha, depth - 1, ply + 1)
                    first = False
                elif (depth >= 3 and move_num >= 4 and quiet and not in_check
                        and m != tt_move):
                    red = 1 if (move_num < 8 or depth < 6) else 2
                    sc = -self.negamax(-alpha - 1, -alpha, depth - 1 - red, ply + 1)
                    if sc > alpha:
                        sc = -self.negamax(-beta, -alpha, depth - 1, ply + 1)
                else:
                    sc = -self.negamax(-alpha - 1, -alpha, depth - 1, ply + 1)
                    if alpha < sc < beta:
                        sc = -self.negamax(-beta, -alpha, depth - 1, ply + 1)
            finally:
                self.unmake()
            if sc > best:
                best = sc
                best_move = m
            if sc > alpha:
                alpha = sc
            if alpha >= beta:
                if quiet:
                    k = self.killers[ply]
                    if m != k[0]:
                        k[1] = k[0]
                        k[0] = m
                    self.history[frm * 128 + to] += depth * depth
                break
        if best_move == 0:
            if in_check is None:
                in_check = self.is_attacked(self.king[self.side], self.side ^ 1)
            if in_check:
                return -MATE + ply
            return 0
        flag = 0
        if best <= alpha_orig:
            flag = 2
        elif best >= beta:
            flag = 1
        ts = best
        if ts > MATE_T:
            ts += ply
        elif ts < -MATE_T:
            ts -= ply
        self.tt[h] = (depth, flag, ts, best_move)
        if len(self.tt) > 400000:
            self.tt.clear()
            if not self.infinite and time.monotonic() >= self.deadline:
                raise SearchTimeout
        return best

    def qsearch(self, alpha, beta, ply):
        if (self.nodes & 127) == 0:
            self.check_time()
        self.nodes += 1
        if ply > 100:
            return self.evaluate()
        if ply > 0:
            if self.halfmove >= 100:
                return 0
            if self.is_repetition():
                return 0
        in_check = self.is_attacked(self.king[self.side], self.side ^ 1)
        stand = 0
        if not in_check:
            stand = self.evaluate()
            if stand >= beta:
                return stand
            if stand > alpha:
                alpha = stand
        moves = self.gen_pseudo(captures_only=not in_check)
        scored = self.score_moves(moves, 0, ply)
        scored.sort(reverse=True)
        best = -INF
        legal = False
        board = self.board
        ep = self.ep
        for s, m in scored:
            if not in_check:
                to = (m >> 3) & 127
                cap = board[to]
                promo = m & 7
                if cap and not promo and stand + VAL[cap & 7] + 200 < alpha:
                    continue
                if cap == 0 and promo == 0 and (board[m >> 10] & 7) == 1 \
                        and to == ep and ((m >> 10) & 7) != (to & 7):
                    if stand + 100 + 200 < alpha:
                        continue
            if not self.make_legal(m):
                continue
            legal = True
            try:
                sc = -self.qsearch(-beta, -alpha, ply + 1)
            finally:
                self.unmake()
            if sc > best:
                best = sc
            if sc >= beta:
                return sc
            if sc > alpha:
                alpha = sc
        if in_check:
            if not legal:
                return -MATE + ply
            return best
        return alpha

    def root_iter(self, depth, alpha, beta):
        h = self.hash
        entry = self.tt.get(h)
        tt_move = entry[3] if entry is not None else 0
        moves = self.gen_pseudo()
        scored = self.score_moves(moves, tt_move, 0)
        scored.sort(reverse=True)
        best_score = -INF
        best_move = 0
        first = True
        for s, m in scored:
            if not self.make_legal(m):
                continue
            try:
                if depth == 1:
                    sc = -self.qsearch(-beta, -alpha, 1)
                elif first:
                    sc = -self.negamax(-beta, -alpha, depth - 1, 1)
                else:
                    sc = -self.negamax(-alpha - 1, -alpha, depth - 1, 1)
                    if alpha < sc < beta:
                        sc = -self.negamax(-beta, -alpha, depth - 1, 1)
                first = False
            finally:
                self.unmake()
            if sc > best_score:
                best_score = sc
                best_move = m
            if sc > alpha:
                alpha = sc
        return best_score, best_move

    def search(self, depth_limit, budget_ms, infinite):
        self.nodes = 0
        self.stop_flag = False
        self.infinite = infinite
        if infinite:
            self.deadline = float('inf')
        else:
            self.deadline = time.monotonic() + max(
                0.002, budget_ms / 1000.0 - max(0.015, budget_ms * 0.00003))
        root_moves = self.gen_legal()
        if not root_moves:
            return 0
        best_move = root_moves[0]
        best_score = -INF
        prev = None
        maxd = depth_limit if depth_limit < 64 else 64
        for d in range(1, maxd + 1):
            if prev is None or abs(prev) > MATE_T or d < 5:
                try:
                    score, move = self.root_iter(d, -INF, INF)
                except SearchTimeout:
                    break
            else:
                delta = 64
                timed_out = False
                while True:
                    try:
                        score, move = self.root_iter(d, prev - delta, prev + delta)
                    except SearchTimeout:
                        timed_out = True
                        break
                    if score <= prev - delta or score >= prev + delta:
                        delta *= 2
                        if delta >= 4096:
                            try:
                                score, move = self.root_iter(d, -INF, INF)
                            except SearchTimeout:
                                timed_out = True
                            break
                        continue
                    break
                if timed_out:
                    break
            prev = score
            best_score = score
            best_move = move
            if abs(best_score) > MATE_T:
                break
            if self.stop_flag:
                break
        return best_move

    def time_budget(self, remaining, inc, movestogo):
        remaining = max(1, remaining)
        inc = inc or 0
        if movestogo and movestogo > 0:
            base = remaining / movestogo
        else:
            base = remaining / 30.0
        budget = base + inc * 0.5
        margin = max(80, int(remaining * 0.08))
        budget = min(budget, remaining - margin)
        if budget < 5:
            budget = max(1, remaining // 2)
        return budget

    def go(self, args):
        wtime = btime = winc = binc = movestogo = movetime = depth = None
        infinite = False
        i = 0
        n = len(args)
        while i < n:
            t = args[i]
            if t == 'wtime' and i + 1 < n:
                wtime = int(args[i + 1])
                i += 2
            elif t == 'btime' and i + 1 < n:
                btime = int(args[i + 1])
                i += 2
            elif t == 'winc' and i + 1 < n:
                winc = int(args[i + 1])
                i += 2
            elif t == 'binc' and i + 1 < n:
                binc = int(args[i + 1])
                i += 2
            elif t == 'movestogo' and i + 1 < n:
                movestogo = int(args[i + 1])
                i += 2
            elif t == 'movetime' and i + 1 < n:
                movetime = int(args[i + 1])
                i += 2
            elif t == 'depth' and i + 1 < n:
                depth = int(args[i + 1])
                i += 2
            elif t == 'infinite':
                infinite = True
                i += 1
            elif t == 'searchmoves':
                i += 1
                while i < n and args[i] not in _GO_KEYWORDS:
                    i += 1
            else:
                i += 1
        if self.side == 0:
            remaining, inc = wtime, winc
        else:
            remaining, inc = btime, binc
        if infinite:
            budget = None
            depth_limit = 64
        elif movetime is not None:
            budget = max(1, movetime)
            depth_limit = depth if depth else 64
        else:
            depth_limit = depth if depth else 64
            if remaining is None:
                budget = 30000 if depth else 5000
            else:
                budget = self.time_budget(remaining, inc, movestogo)
        move = self.search(depth_limit, budget, infinite)
        if move == 0:
            out('bestmove 0000')
        else:
            out('bestmove ' + move_to_uci(move))


def main():
    eng = Engine()
    while True:
        if eng.pending:
            line = eng.pending.pop(0)
        else:
            line = read_line(True)
            if line is None:
                break
        if not line:
            continue
        parts = line.split()
        cmd = parts[0]
        try:
            if cmd == 'uci':
                out('id name Baccala')
                out('id author Mistral Vibe')
                out('uciok')
            elif cmd == 'isready':
                out('readyok')
            elif cmd == 'ucinewgame':
                eng.new_game()
            elif cmd == 'position':
                eng.set_position(parts[1:])
            elif cmd == 'go':
                eng.go(parts[1:])
                if QUIT:
                    break
            elif cmd == 'quit':
                break
            # stop, ponderhit, setoption, debug, register: ignored
        except Exception:
            # Safety net: never die without answering a pending go.
            try:
                if cmd == 'go':
                    moves = eng.gen_legal()
                    if moves:
                        out('bestmove ' + move_to_uci(moves[0]))
                    else:
                        out('bestmove 0000')
            except Exception:
                try:
                    out('bestmove 0000')
                except Exception:
                    pass


if __name__ == '__main__':
    main()
