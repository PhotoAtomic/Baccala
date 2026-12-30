#!/usr/bin/env python3
import sys, time, random, threading, queue

MATE = 100000
INF = 200000
MASK64 = (1 << 64) - 1

# square: 0=a1 .. 63=h8
FILE_MASK_A = 0x0101010101010101
FILE_MASK_H = 0x8080808080808080

def _knight_attacks():
    res = []
    for sq in range(64):
        f = sq & 7; r = sq >> 3
        mask = 0
        for df, dr in ((1,2),(2,1),(-1,2),(-2,1),(1,-2),(2,-1),(-1,-2),(-2,-1)):
            nf = f+df; nr = r+dr
            if 0 <= nf < 8 and 0 <= nr < 8:
                mask |= 1 << (nr*8+nf)
        res.append(mask)
    return tuple(res)

def _king_attacks():
    res = []
    for sq in range(64):
        f = sq & 7; r = sq >> 3
        mask = 0
        for df in (-1,0,1):
            for dr in (-1,0,1):
                if df==0 and dr==0: continue
                nf=f+df; nr=r+dr
                if 0<=nf<8 and 0<=nr<8:
                    mask |= 1 << (nr*8+nf)
        res.append(mask)
    return tuple(res)

def _rays():
    bishop = []
    rook = []
    for sq in range(64):
        f=sq&7; r=sq>>3
        b=[]
        for df,dr in ((1,1),(1,-1),(-1,1),(-1,-1)):
            d=[]
            nf=f+df; nr=r+dr
            while 0<=nf<8 and 0<=nr<8:
                d.append(nr*8+nf); nf+=df; nr+=dr
            b.append(tuple(d))
        bishop.append(tuple(b))
        rk=[]
        for df,dr in ((1,0),(-1,0),(0,1),(0,-1)):
            d=[]
            nf=f+df; nr=r+dr
            while 0<=nf<8 and 0<=nr<8:
                d.append(nr*8+nf); nf+=df; nr+=dr
            rk.append(tuple(d))
        rook.append(tuple(rk))
    return tuple(bishop), tuple(rook)

KNIGHT_ATK = _knight_attacks()
KING_ATK = _king_attacks()
BISHOP_RAYS, ROOK_RAYS = _rays()

# passed pawn masks
def _passed_masks():
    white=[]; black=[]
    for sq in range(64):
        f=sq&7; r=sq>>3
        m=0
        for nf in (f-1,f,f+1):
            if 0<=nf<8:
                for nr in range(r+1,8):
                    m|=1<<(nr*8+nf)
        white.append(m)
        m=0
        for nf in (f-1,f,f+1):
            if 0<=nf<8:
                for nr in range(r):
                    m|=1<<(nr*8+nf)
        black.append(m)
    return tuple(white), tuple(black)
WHITE_PASSED_MASK, BLACK_PASSED_MASK = _passed_masks()
FILE_MASKS = tuple(sum(1 << (r*8+f) for r in range(8)) for f in range(8))

# Zobrist
_rng = random.Random(123456789)
ZOB_PIECE = [[_rng.getrandbits(64) for _ in range(64)] for _ in range(12)]
ZOB_CASTLE = [_rng.getrandbits(64) for _ in range(16)]
ZOB_EP = [_rng.getrandbits(64) for _ in range(8)]
ZOB_SIDE = _rng.getrandbits(64)

# PST in a8..h1 order, converted to a1=0
def _convert(table):
    # table 64 rows rank8 to rank1
    res=[0]*64
    for idx, v in enumerate(table):
        # idx 0 = a8, 7=h8, 8=a7...
        r_table = idx>>3  # 0=rank8
        f = idx & 7
        rank = 7 - r_table  # 0=rank1
        res[rank*8+f]=v
    return tuple(res)

PAWN_MG = _convert([
0,0,0,0,0,0,0,0,
50,50,50,50,50,50,50,50,
10,10,20,30,30,20,10,10,
5,5,10,25,25,10,5,5,
0,0,0,20,20,0,0,0,
5,-5,-10,0,0,-10,-5,5,
5,10,10,-20,-20,10,10,5,
0,0,0,0,0,0,0,0])
KNIGHT_MG = _convert([
-50,-40,-30,-30,-30,-30,-40,-50,
-40,-20,0,0,0,0,-20,-40,
-30,0,10,15,15,10,0,-30,
-30,5,15,20,20,15,5,-30,
-30,0,15,20,20,15,0,-30,
-30,5,10,15,15,10,5,-30,
-40,-20,0,5,5,0,-20,-40,
-50,-40,-30,-30,-30,-30,-40,-50])
BISHOP_MG = _convert([
-20,-10,-10,-10,-10,-10,-10,-20,
-10,0,0,0,0,0,0,-10,
-10,0,5,10,10,5,0,-10,
-10,5,5,10,10,5,5,-10,
-10,0,10,10,10,10,0,-10,
-10,10,10,10,10,10,10,-10,
-10,5,0,0,0,0,5,-10,
-20,-10,-10,-10,-10,-10,-10,-20])
ROOK_MG = _convert([
0,0,0,0,0,0,0,0,
5,10,10,10,10,10,10,5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
0,0,0,5,5,0,0,0])
QUEEN_MG = _convert([
-20,-10,-10,-5,-5,-10,-10,-20,
-10,0,0,0,0,0,0,-10,
-10,0,5,5,5,5,0,-10,
-5,0,5,5,5,5,0,-5,
0,0,5,5,5,5,0,-5,
-10,5,5,5,5,5,0,-10,
-10,0,5,0,0,0,0,-10,
-20,-10,-10,-5,-5,-10,-10,-20])
KING_MG = _convert([
-30,-40,-40,-50,-50,-40,-40,-30,
-30,-40,-40,-50,-50,-40,-40,-30,
-30,-40,-40,-50,-50,-40,-40,-30,
-30,-40,-40,-50,-50,-40,-40,-30,
-20,-30,-30,-40,-40,-30,-30,-20,
-10,-20,-20,-20,-20,-20,-20,-10,
20,20,0,0,0,0,20,20,
20,30,10,0,0,10,30,20])

# EG tables: pawn/knight/bishop/rook/queen use MG-ish but simplified; king different
PAWN_EG = _convert([
0,0,0,0,0,0,0,0,
50,50,50,50,50,50,50,50,
10,10,20,30,30,20,10,10,
5,5,10,25,25,10,5,5,
0,0,0,20,20,0,0,0,
5,-5,-10,0,0,-10,-5,5,
5,10,10,-20,-20,10,10,5,
0,0,0,0,0,0,0,0])
KNIGHT_EG = _convert([
-50,-40,-30,-30,-30,-30,-40,-50,
-40,-20,0,0,0,0,-20,-40,
-30,0,10,15,15,10,0,-30,
-30,5,15,20,20,15,5,-30,
-30,0,15,20,20,15,0,-30,
-30,5,10,15,15,10,5,-30,
-40,-20,0,5,5,0,-20,-40,
-50,-40,-30,-30,-30,-30,-40,-50])
BISHOP_EG = _convert([
-20,-10,-10,-10,-10,-10,-10,-20,
-10,0,0,0,0,0,0,-10,
-10,0,5,10,10,5,0,-10,
-10,5,5,10,10,5,5,-10,
-10,0,10,10,10,10,0,-10,
-10,10,10,10,10,10,10,-10,
-10,5,0,0,0,0,5,-10,
-20,-10,-10,-10,-10,-10,-10,-20])
ROOK_EG = _convert([
0,0,0,0,0,0,0,0,
0,0,0,0,0,0,0,0,
0,0,0,0,0,0,0,0,
0,0,0,0,0,0,0,0,
0,0,0,0,0,0,0,0,
0,0,0,0,0,0,0,0,
0,0,0,0,0,0,0,0,
0,0,0,5,5,0,0,0])
QUEEN_EG = _convert([
-20,-10,-10,-5,-5,-10,-10,-20,
-10,0,0,0,0,0,0,-10,
-10,0,5,5,5,5,0,-10,
-5,0,5,5,5,5,0,-5,
0,0,5,5,5,5,0,-5,
-10,5,5,5,5,5,0,-10,
-10,0,5,0,0,0,0,-10,
-20,-10,-10,-5,-5,-10,-10,-20])
KING_EG = _convert([
-50,-40,-30,-20,-20,-30,-40,-50,
-30,-20,-10,0,0,-10,-20,-30,
-30,-10,20,30,30,20,-10,-30,
-30,-10,30,40,40,30,-10,-30,
-30,-10,30,40,40,30,-10,-30,
-30,-10,20,30,30,20,-10,-30,
-30,-30,0,0,0,0,-30,-30,
-50,-30,-30,-30,-30,-30,-30,-50])

PST_MG = (PAWN_MG, KNIGHT_MG, BISHOP_MG, ROOK_MG, QUEEN_MG, KING_MG)
PST_EG = (PAWN_EG, KNIGHT_EG, BISHOP_EG, ROOK_EG, QUEEN_EG, KING_EG)
VAL_MG = (100,320,330,500,900,0)
VAL_EG = (100,320,330,500,900,0)
COMB_MG = tuple(tuple(VAL_MG[r]+PST_MG[r][sq] for sq in range(64)) for r in range(6))
COMB_EG = tuple(tuple(VAL_EG[r]+PST_EG[r][sq] for sq in range(64)) for r in range(6))
PHASE_VAL = (0,1,1,2,4,0)
PASSED_W = (0,0,10,25,45,80,130,0)
PASSED_B = (0,0,130,80,45,25,10,0)

STARTPOS_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

class TimeUp(Exception):
    pass

def sq_name(sq):
    return chr(97+(sq&7)) + str((sq>>3)+1)

def move_to_uci(move):
    frm = move & 63
    to = (move>>6) & 63
    promo = (move>>20) & 15
    s = sq_name(frm) + sq_name(to)
    if promo != 6:
        s += "nbrq"[promo-1] if False else "n" if promo==1 else "b" if promo==2 else "r" if promo==3 else "q"
        # promo mapping: 1=N,2=B,3=R,4=Q
    return s

class Engine:
    def __init__(self):
        self.bb = [0]*12
        self.board = [0]*64  # 1..12 global+1
        self.occ_w = 0
        self.occ_b = 0
        self.side = True  # white
        self.castling = 0
        self.ep = -1
        self.halfmove = 0
        self.fullmove = 1
        self.zobrist = 0
        self.undo_stack = []
        self.null_stack = []
        self.history_hashes = []
        self.game_hash_set = set()
        self.tt = {}
        self.killers = [[0,0] for _ in range(128)]
        self.history = [[0]*64 for _ in range(64)]
        self.nodes = 0
        self.start_time = 0.0
        self.deadline = float('inf')
        self.stop_flag = False
        self.path = []
        self.mg_score=0; self.eg_score=0; self.phase_cnt=0
        self.load_fen(STARTPOS_FEN)

    # ---------- FEN ----------
    def compute_hash(self):
        h=0
        for g in range(12):
            b=self.bb[g]
            zp=ZOB_PIECE[g]
            while b:
                lsb=b & -b
                sq=lsb.bit_length()-1
                h ^= zp[sq]
                b ^= lsb
        if not self.side:
            h ^= ZOB_SIDE
        if self.castling:
            h ^= ZOB_CASTLE[self.castling]
        if self.ep!=-1:
            h ^= ZOB_EP[self.ep & 7]
        return h

    def load_fen(self, fen):
        self.bb=[0]*12
        self.board=[0]*64
        self.occ_w=0; self.occ_b=0
        self.side=True; self.castling=0; self.ep=-1; self.halfmove=0; self.fullmove=1
        self.undo_stack=[]; self.null_stack=[]
        parts=fen.split()
        if not parts:
            return
        rows=parts[0].split('/')
        # rows[0]=rank8
        for ri, row in enumerate(rows[:8]):
            rank=7-ri
            f=0
            for ch in row:
                if ch.isdigit():
                    f+=int(ch)
                else:
                    piece_map={'p':0,'n':1,'b':2,'r':3,'q':4,'k':5}
                    rel=piece_map[ch.lower()]
                    white=ch.isupper()
                    g=rel if white else rel+6
                    sq=rank*8+f
                    self.bb[g]|=1<<sq
                    self.board[sq]=g+1
                    if white: self.occ_w|=1<<sq
                    else: self.occ_b|=1<<sq
                    f+=1
        if len(parts)>1:
            self.side = (parts[1]=='w')
        if len(parts)>2:
            self.castling=0
            c=parts[2]
            if c!='-':
                if 'K' in c: self.castling|=1
                if 'Q' in c: self.castling|=2
                if 'k' in c: self.castling|=4
                if 'q' in c: self.castling|=8
        if len(parts)>3:
            if parts[3]=='-': self.ep=-1
            else:
                self.ep=(int(parts[3][1])-1)*8 + (ord(parts[3][0])-97)
        if len(parts)>4:
            try: self.halfmove=int(parts[4])
            except: pass
        if len(parts)>5:
            try: self.fullmove=int(parts[5])
            except: pass
        self.zobrist=self.compute_hash()
        # incremental eval state
        self.mg_score=0; self.eg_score=0; self.phase_cnt=0
        for rel in range(6):
            cmg=COMB_MG[rel]; ceg=COMB_EG[rel]
            b=self.bb[rel]
            while b:
                lsb=b & -b; sq=lsb.bit_length()-1; b ^= lsb
                self.mg_score+=cmg[sq]; self.eg_score+=ceg[sq]; self.phase_cnt+=PHASE_VAL[rel]
            b=self.bb[rel+6]
            while b:
                lsb=b & -b; sq=lsb.bit_length()-1; b ^= lsb
                msq=sq^56
                self.mg_score-=cmg[msq]; self.eg_score-=ceg[msq]; self.phase_cnt+=PHASE_VAL[rel]
        self.history_hashes=[self.zobrist]
        self.game_hash_set=set()

    def load_startpos(self):
        self.load_fen(STARTPOS_FEN)

    # ---------- attack ----------
    def is_attacked(self, sq, by_white):
        board=self.board
        if by_white:
            # white pawn at sq-9 (file>0) or sq-7 (file<7)
            if sq>=9 and (sq & 7)!=0 and board[sq-9]==1:
                return True
            if sq>=7 and (sq & 7)!=7 and board[sq-7]==1:
                return True
            if KNIGHT_ATK[sq] & self.bb[1]:
                return True
            if KING_ATK[sq] & self.bb[5]:
                return True
            for direction in BISHOP_RAYS[sq]:
                for to in direction:
                    v=board[to]
                    if v:
                        if v==3 or v==5:
                            return True
                        break
            for direction in ROOK_RAYS[sq]:
                for to in direction:
                    v=board[to]
                    if v:
                        if v==4 or v==5:
                            return True
                        break
        else:
            if sq+9<64 and (sq & 7)!=7 and board[sq+9]==7:
                return True
            if sq+7<64 and (sq & 7)!=0 and board[sq+7]==7:
                return True
            if KNIGHT_ATK[sq] & self.bb[7]:
                return True
            if KING_ATK[sq] & self.bb[11]:
                return True
            for direction in BISHOP_RAYS[sq]:
                for to in direction:
                    v=board[to]
                    if v:
                        if v==9 or v==11:
                            return True
                        break
            for direction in ROOK_RAYS[sq]:
                for to in direction:
                    v=board[to]
                    if v:
                        if v==10 or v==11:
                            return True
                        break
        return False

    def king_square(self, white):
        b=self.bb[5] if white else self.bb[11]
        return b.bit_length()-1

    def in_check(self):
        return self.is_attacked(self.king_square(self.side), not self.side)

    # ---------- make / unmake ----------
    def make_move(self, move):
        frm=move & 63
        to=(move>>6) & 63
        piece_rel=(move>>12) & 15
        captured_rel=(move>>16) & 15
        promo_rel=(move>>20) & 15
        flags=(move>>24) & 15
        mover_white=self.side
        piece_global=piece_rel if mover_white else piece_rel+6
        is_promo = promo_rel!=6
        is_ep = bool(flags & 2)
        is_double = bool(flags & 1)
        is_castle_k = bool(flags & 4)
        is_castle_q = bool(flags & 8)
        is_capture = captured_rel!=6

        self.undo_stack.append((move, captured_rel, self.castling, self.ep, self.halfmove, self.zobrist, self.fullmove, self.mg_score, self.eg_score, self.phase_cnt))
        # incremental eval
        CMG=COMB_MG; CEG=COMB_EG; PV=PHASE_VAL
        mg=self.mg_score; eg=self.eg_score; ph=self.phase_cnt
        if mover_white:
            mg -= CMG[piece_rel][frm]; eg -= CEG[piece_rel][frm]
            if is_promo:
                mg += CMG[promo_rel][to]; eg += CEG[promo_rel][to]; ph += PV[promo_rel]
            else:
                mg += CMG[piece_rel][to]; eg += CEG[piece_rel][to]
        else:
            mg += CMG[piece_rel][frm^56]; eg += CEG[piece_rel][frm^56]
            if is_promo:
                mg -= CMG[promo_rel][to^56]; eg -= CEG[promo_rel][to^56]; ph += PV[promo_rel]
            else:
                mg -= CMG[piece_rel][to^56]; eg -= CEG[piece_rel][to^56]
        if is_capture:
            if is_ep:
                cap_sq_e = to-8 if mover_white else to+8
                if mover_white:
                    mg += CMG[0][cap_sq_e^56]; eg += CEG[0][cap_sq_e^56]
                else:
                    mg -= CMG[0][cap_sq_e]; eg -= CEG[0][cap_sq_e]
            else:
                if mover_white:
                    mg += CMG[captured_rel][to^56]; eg += CEG[captured_rel][to^56]
                else:
                    mg -= CMG[captured_rel][to]; eg -= CEG[captured_rel][to]
                ph -= PV[captured_rel]
        if is_castle_k:
            rf_e=7 if mover_white else 63; rt_e=5 if mover_white else 61
            if mover_white:
                mg += CMG[3][rt_e]-CMG[3][rf_e]; eg += CEG[3][rt_e]-CEG[3][rf_e]
            else:
                mg -= CMG[3][rt_e^56]-CMG[3][rf_e^56]; eg -= CEG[3][rt_e^56]-CEG[3][rf_e^56]
        elif is_castle_q:
            rf_e=0 if mover_white else 56; rt_e=3 if mover_white else 59
            if mover_white:
                mg += CMG[3][rt_e]-CMG[3][rf_e]; eg += CEG[3][rt_e]-CEG[3][rf_e]
            else:
                mg -= CMG[3][rt_e^56]-CMG[3][rf_e^56]; eg -= CEG[3][rt_e^56]-CEG[3][rf_e^56]
        self.mg_score=mg; self.eg_score=eg; self.phase_cnt=ph

        # hash
        h=self.zobrist
        if is_promo:
            promo_global=promo_rel if mover_white else promo_rel+6
            h ^= ZOB_PIECE[piece_global][frm] ^ ZOB_PIECE[promo_global][to]
        else:
            h ^= ZOB_PIECE[piece_global][frm] ^ ZOB_PIECE[piece_global][to]
        if is_capture:
            if is_ep:
                cap_sq = to-8 if mover_white else to+8
                cap_global = 6 if mover_white else 0
                h ^= ZOB_PIECE[cap_global][cap_sq]
            else:
                cap_global = captured_rel if not mover_white else captured_rel+6
                h ^= ZOB_PIECE[cap_global][to]
        # castling rights
        new_castling=self.castling
        if piece_rel==5:
            if mover_white: new_castling &= ~3
            else: new_castling &= ~12
        if piece_rel==3:
            if frm==0: new_castling &= ~2
            elif frm==7: new_castling &= ~1
            elif frm==56: new_castling &= ~8
            elif frm==63: new_castling &= ~4
        if is_capture and not is_ep and captured_rel==3:
            if to==0: new_castling &= ~2
            elif to==7: new_castling &= ~1
            elif to==56: new_castling &= ~8
            elif to==63: new_castling &= ~4
        new_castling &= 0xF
        if new_castling!=self.castling:
            h ^= ZOB_CASTLE[self.castling] ^ ZOB_CASTLE[new_castling]
            self.castling=new_castling
        # ep
        new_ep=-1
        if is_double:
            new_ep=frm+8 if mover_white else frm-8
        if new_ep!=self.ep:
            if self.ep!=-1: h ^= ZOB_EP[self.ep & 7]
            if new_ep!=-1: h ^= ZOB_EP[new_ep & 7]
            self.ep=new_ep
        if is_castle_k:
            rf=7 if mover_white else 63; rt=5 if mover_white else 61; rg=3 if mover_white else 9
            h ^= ZOB_PIECE[rg][rf] ^ ZOB_PIECE[rg][rt]
        elif is_castle_q:
            rf=0 if mover_white else 56; rt=3 if mover_white else 59; rg=3 if mover_white else 9
            h ^= ZOB_PIECE[rg][rf] ^ ZOB_PIECE[rg][rt]
        h ^= ZOB_SIDE
        # halfmove
        if piece_rel==0 or is_capture:
            self.halfmove=0
        else:
            self.halfmove+=1
        if not mover_white:
            self.fullmove+=1

        bb=self.bb; board=self.board
        # mover piece
        bb[piece_global] &= ~(1<<frm)
        board[frm]=0
        if mover_white:
            self.occ_w &= ~(1<<frm)
        else:
            self.occ_b &= ~(1<<frm)
        if is_promo:
            bb[promo_global] |= 1<<to
            board[to]=promo_global+1
        else:
            bb[piece_global] |= 1<<to
            board[to]=piece_global+1
        if mover_white:
            self.occ_w |= 1<<to
        else:
            self.occ_b |= 1<<to

        if is_capture:
            if is_ep:
                cap_sq = to-8 if mover_white else to+8
                cap_global = 6 if mover_white else 0
                bb[cap_global] &= ~(1<<cap_sq)
                board[cap_sq]=0
                if mover_white:
                    self.occ_b &= ~(1<<cap_sq)
                else:
                    self.occ_w &= ~(1<<cap_sq)
            else:
                cap_global = captured_rel if not mover_white else captured_rel+6
                bb[cap_global] &= ~(1<<to)
                if mover_white:
                    self.occ_b &= ~(1<<to)
                else:
                    self.occ_w &= ~(1<<to)
        if is_castle_k:
            if mover_white:
                rf=7; rt=5; rg=3
            else:
                rf=63; rt=61; rg=9
            bb[rg] &= ~(1<<rf); bb[rg] |= 1<<rt
            board[rf]=0; board[rt]=rg+1
            if mover_white:
                self.occ_w &= ~(1<<rf); self.occ_w |= 1<<rt
            else:
                self.occ_b &= ~(1<<rf); self.occ_b |= 1<<rt
        elif is_castle_q:
            if mover_white:
                rf=0; rt=3; rg=3
            else:
                rf=56; rt=59; rg=9
            bb[rg] &= ~(1<<rf); bb[rg] |= 1<<rt
            board[rf]=0; board[rt]=rg+1
            if mover_white:
                self.occ_w &= ~(1<<rf); self.occ_w |= 1<<rt
            else:
                self.occ_b &= ~(1<<rf); self.occ_b |= 1<<rt

        self.zobrist=h
        self.side=not mover_white

    def unmake_move(self, move):
        # move is the move being undone; undo stack top corresponds
        frm=move & 63
        to=(move>>6) & 63
        piece_rel=(move>>12) & 15
        captured_rel=(move>>16) & 15
        promo_rel=(move>>20) & 15
        flags=(move>>24) & 15
        is_promo = promo_rel!=6
        is_ep = bool(flags & 2)
        is_castle_k = bool(flags & 4)
        is_castle_q = bool(flags & 8)
        is_capture = captured_rel!=6

        _, _, prev_castling, prev_ep, prev_halfmove, prev_hash, prev_fullmove, prev_mg, prev_eg, prev_phase = self.undo_stack.pop()
        mover_white = not self.side  # side currently is opponent
        piece_global=piece_rel if mover_white else piece_rel+6

        bb=self.bb; board=self.board
        # castle rook back first (does not interfere with to/from)
        if is_castle_k:
            if mover_white:
                rf=7; rt=5; rg=3
            else:
                rf=63; rt=61; rg=9
            bb[rg] &= ~(1<<rt); bb[rg] |= 1<<rf
            board[rt]=0; board[rf]=rg+1
            if mover_white:
                self.occ_w &= ~(1<<rt); self.occ_w |= 1<<rf
            else:
                self.occ_b &= ~(1<<rt); self.occ_b |= 1<<rf
        elif is_castle_q:
            if mover_white:
                rf=0; rt=3; rg=3
            else:
                rf=56; rt=59; rg=9
            bb[rg] &= ~(1<<rt); bb[rg] |= 1<<rf
            board[rt]=0; board[rf]=rg+1
            if mover_white:
                self.occ_w &= ~(1<<rt); self.occ_w |= 1<<rf
            else:
                self.occ_b &= ~(1<<rt); self.occ_b |= 1<<rf

        # remove piece from to
        if is_promo:
            promo_global=promo_rel if mover_white else promo_rel+6
            bb[promo_global] &= ~(1<<to)
        else:
            bb[piece_global] &= ~(1<<to)
        board[to]=0
        if mover_white:
            self.occ_w &= ~(1<<to)
        else:
            self.occ_b &= ~(1<<to)

        # restore captured
        if is_capture:
            if is_ep:
                cap_sq = to-8 if mover_white else to+8
                cap_global = 6 if mover_white else 0
                bb[cap_global] |= 1<<cap_sq
                board[cap_sq]=cap_global+1
                if mover_white:
                    self.occ_b |= 1<<cap_sq
                else:
                    self.occ_w |= 1<<cap_sq
            else:
                cap_global = captured_rel if not mover_white else captured_rel+6
                bb[cap_global] |= 1<<to
                board[to]=cap_global+1
                if mover_white:
                    self.occ_b |= 1<<to
                else:
                    self.occ_w |= 1<<to
        # place mover back
        bb[piece_global] |= 1<<frm
        board[frm]=piece_global+1
        if mover_white:
            self.occ_w |= 1<<frm
        else:
            self.occ_b |= 1<<frm

        self.castling=prev_castling
        self.ep=prev_ep
        self.halfmove=prev_halfmove
        self.fullmove=prev_fullmove
        self.zobrist=prev_hash
        self.mg_score=prev_mg; self.eg_score=prev_eg; self.phase_cnt=prev_phase
        self.side=mover_white

    # null move
    def make_null(self):
        self.null_stack.append((self.ep, self.halfmove, self.zobrist))
        h=self.zobrist ^ ZOB_SIDE
        if self.ep!=-1:
            h ^= ZOB_EP[self.ep & 7]
        self.ep=-1
        self.halfmove+=1
        self.side=not self.side
        self.zobrist=h

    def unmake_null(self):
        prev_ep, prev_half, prev_hash = self.null_stack.pop()
        self.ep=prev_ep; self.halfmove=prev_half; self.zobrist=prev_hash
        self.side=not self.side

    # ---------- move generation ----------
    def generate_pseudo(self, capture_only=False):
        moves=[]
        bb=self.bb; board=self.board; white=self.side
        # pawns
        if white:
            pawn_bb=bb[0]
            while pawn_bb:
                lsb=pawn_bb & -pawn_bb; frm=lsb.bit_length()-1; pawn_bb ^= lsb
                rank=frm>>3; f=frm&7
                if not capture_only:
                    to=frm+8
                    if to<64 and board[to]==0:
                        if rank==6:
                            for promo in (4,3,2,1):
                                moves.append(frm | to<<6 | 0<<12 | 6<<16 | promo<<20)
                        else:
                            moves.append(frm | to<<6 | 0<<12 | 6<<16 | 6<<20)
                            if rank==1 and board[frm+16]==0:
                                moves.append(frm | (frm+16)<<6 | 0<<12 | 6<<16 | 6<<20 | 1<<24)
                # captures
                if f>0:
                    to=frm+7
                    if to<64:
                        v=board[to]
                        if v and v>6:  # black piece (global >=6 => board >=7)
                            cap_rel=(v-1)%6
                            if rank==6:
                                for promo in (4,3,2,1):
                                    moves.append(frm | to<<6 | 0<<12 | cap_rel<<16 | promo<<20)
                            else:
                                moves.append(frm | to<<6 | 0<<12 | cap_rel<<16 | 6<<20)
                        elif v==0 and to==self.ep:
                            moves.append(frm | to<<6 | 0<<12 | 0<<16 | 6<<20 | 2<<24)
                if f<7:
                    to=frm+9
                    if to<64:
                        v=board[to]
                        if v and v>6:
                            cap_rel=(v-1)%6
                            if rank==6:
                                for promo in (4,3,2,1):
                                    moves.append(frm | to<<6 | 0<<12 | cap_rel<<16 | promo<<20)
                            else:
                                moves.append(frm | to<<6 | 0<<12 | cap_rel<<16 | 6<<20)
                        elif v==0 and to==self.ep:
                            moves.append(frm | to<<6 | 0<<12 | 0<<16 | 6<<20 | 2<<24)
        else:
            pawn_bb=bb[6]
            while pawn_bb:
                lsb=pawn_bb & -pawn_bb; frm=lsb.bit_length()-1; pawn_bb ^= lsb
                rank=frm>>3; f=frm&7
                if not capture_only:
                    to=frm-8
                    if to>=0 and board[to]==0:
                        if rank==1:
                            for promo in (4,3,2,1):
                                moves.append(frm | to<<6 | 0<<12 | 6<<16 | promo<<20)
                        else:
                            moves.append(frm | to<<6 | 0<<12 | 6<<16 | 6<<20)
                            if rank==6 and board[frm-16]==0:
                                moves.append(frm | (frm-16)<<6 | 0<<12 | 6<<16 | 6<<20 | 1<<24)
                if f<7:
                    to=frm-7
                    if to>=0:
                        v=board[to]
                        if v and v<=6:
                            cap_rel=(v-1)%6
                            if rank==1:
                                for promo in (4,3,2,1):
                                    moves.append(frm | to<<6 | 0<<12 | cap_rel<<16 | promo<<20)
                            else:
                                moves.append(frm | to<<6 | 0<<12 | cap_rel<<16 | 6<<20)
                        elif v==0 and to==self.ep:
                            moves.append(frm | to<<6 | 0<<12 | 0<<16 | 6<<20 | 2<<24)
                if f>0:
                    to=frm-9
                    if to>=0:
                        v=board[to]
                        if v and v<=6:
                            cap_rel=(v-1)%6
                            if rank==1:
                                for promo in (4,3,2,1):
                                    moves.append(frm | to<<6 | 0<<12 | cap_rel<<16 | promo<<20)
                            else:
                                moves.append(frm | to<<6 | 0<<12 | cap_rel<<16 | 6<<20)
                        elif v==0 and to==self.ep:
                            moves.append(frm | to<<6 | 0<<12 | 0<<16 | 6<<20 | 2<<24)
        # knights
        if white:
            piece_bb=bb[1]; own_limit=6  # board <=6 white
            is_white=True
        else:
            piece_bb=bb[7]; own_limit=6; is_white=False
        while piece_bb:
            lsb=piece_bb & -piece_bb; frm=lsb.bit_length()-1; piece_bb ^= lsb
            atk=KNIGHT_ATK[frm]
            while atk:
                al=atk & -atk; to=al.bit_length()-1; atk ^= al
                v=board[to]
                if is_white:
                    if v and v<=6: continue
                    cap_rel=(v-1)%6 if v else 6
                else:
                    if v and v>6: continue
                    cap_rel=(v-1)%6 if v else 6
                if capture_only and not v: continue
                moves.append(frm | to<<6 | 1<<12 | cap_rel<<16 | 6<<20)
        # sliding: bishops, rooks, queens
        # determine piece lists
        if white:
            sliders=[(2, BISHOP_RAYS), (3, ROOK_RAYS), (4, BISHOP_RAYS), (4, ROOK_RAYS)]  # queen duplicate handled below differently
            # Instead iterate separately
            piece_list=[(2, BISHOP_RAYS), (3, ROOK_RAYS)]
            # queen will be handled as both rays combined in loop below using special
            queen_bb=bb[4]
        else:
            piece_list=[(8, BISHOP_RAYS), (9, ROOK_RAYS)]
            queen_bb=bb[10]
        for g, rays in piece_list:
            piece_bb=bb[g]
            rel=g%6
            while piece_bb:
                lsb=piece_bb & -piece_bb; frm=lsb.bit_length()-1; piece_bb ^= lsb
                for direction in rays[frm]:
                    for to in direction:
                        v=board[to]
                        if v==0:
                            if not capture_only:
                                moves.append(frm | to<<6 | rel<<12 | 6<<16 | 6<<20)
                            continue
                        if white:
                            if v<=6: break
                            cap_rel=(v-1)%6
                        else:
                            if v>6: break
                            cap_rel=(v-1)%6
                        moves.append(frm | to<<6 | rel<<12 | cap_rel<<16 | 6<<20)
                        break
        # queen
        rel=4
        while queen_bb:
            lsb=queen_bb & -queen_bb; frm=lsb.bit_length()-1; queen_bb ^= lsb
            for rays in (BISHOP_RAYS, ROOK_RAYS):
                for direction in rays[frm]:
                    for to in direction:
                        v=board[to]
                        if v==0:
                            if not capture_only:
                                moves.append(frm | to<<6 | rel<<12 | 6<<16 | 6<<20)
                            continue
                        if white:
                            if v<=6: break
                            cap_rel=(v-1)%6
                        else:
                            if v>6: break
                            cap_rel=(v-1)%6
                        moves.append(frm | to<<6 | rel<<12 | cap_rel<<16 | 6<<20)
                        break
        # king
        if white:
            piece_bb=bb[5]; rel=5
        else:
            piece_bb=bb[11]; rel=5
        while piece_bb:
            lsb=piece_bb & -piece_bb; frm=lsb.bit_length()-1; piece_bb ^= lsb
            atk=KING_ATK[frm]
            while atk:
                al=atk & -atk; to=al.bit_length()-1; atk ^= al
                v=board[to]
                if white:
                    if v and v<=6: continue
                    cap_rel=(v-1)%6 if v else 6
                else:
                    if v and v>6: continue
                    cap_rel=(v-1)%6 if v else 6
                if capture_only and not v: continue
                moves.append(frm | to<<6 | rel<<12 | cap_rel<<16 | 6<<20)
        # castling
        if not capture_only:
            if white and frm if False else False:
                pass
            # need king square known: use self.king_square? Recompute from bb
            # Actually frm variable after loop is last king square, but there is exactly one king; safe to use king_square
            ks=self.king_square(white)
            if white:
                if ks==4:
                    if self.castling & 1 and board[5]==0 and board[6]==0 and not self.is_attacked(4, False) and not self.is_attacked(5, False) and not self.is_attacked(6, False):
                        moves.append(4 | 6<<6 | 5<<12 | 6<<16 | 6<<20 | 4<<24)
                    if self.castling & 2 and board[3]==0 and board[2]==0 and board[1]==0 and not self.is_attacked(4, False) and not self.is_attacked(3, False) and not self.is_attacked(2, False):
                        moves.append(4 | 2<<6 | 5<<12 | 6<<16 | 6<<20 | 8<<24)
            else:
                if ks==60:
                    if self.castling & 4 and board[61]==0 and board[62]==0 and not self.is_attacked(60, True) and not self.is_attacked(61, True) and not self.is_attacked(62, True):
                        moves.append(60 | 62<<6 | 5<<12 | 6<<16 | 6<<20 | 4<<24)
                    if self.castling & 8 and board[59]==0 and board[58]==0 and board[57]==0 and not self.is_attacked(60, True) and not self.is_attacked(59, True) and not self.is_attacked(58, True):
                        moves.append(60 | 58<<6 | 5<<12 | 6<<16 | 6<<20 | 8<<24)
        return moves

    def generate_legal(self, capture_only=False):
        pseudo=self.generate_pseudo(capture_only)
        legal=[]
        mover_white=self.side
        ks=self.bb[5].bit_length()-1 if mover_white else self.bb[11].bit_length()-1
        if self.is_attacked(ks, not mover_white):
            for move in pseudo:
                self.make_move(move)
                k2=self.bb[5].bit_length()-1 if mover_white else self.bb[11].bit_length()-1
                if not self.is_attacked(k2, self.side):
                    legal.append(move)
                self.unmake_move(move)
            return legal
        # not in check: use pin fast path for non-king, non-ep moves
        board=self.board
        pinned={}
        # diagonals: enemy bishop/queen
        for direction in BISHOP_RAYS[ks]:
            first_sq=None
            for to in direction:
                v=board[to]
                if v==0: continue
                if first_sq is None:
                    if (mover_white and v<=6) or ((not mover_white) and v>6):
                        first_sq=to
                    else:
                        break
                else:
                    if mover_white and (v==9 or v==11) or ((not mover_white) and (v==3 or v==5)):
                        mask=0
                        for sq2 in direction:
                            mask|=1<<sq2
                            if sq2==to: break
                        mask &= ~(1<<first_sq)
                        pinned[first_sq]=mask
                    break
        for direction in ROOK_RAYS[ks]:
            first_sq=None
            for to in direction:
                v=board[to]
                if v==0: continue
                if first_sq is None:
                    if (mover_white and v<=6) or ((not mover_white) and v>6):
                        first_sq=to
                    else:
                        break
                else:
                    if mover_white and (v==10 or v==11) or ((not mover_white) and (v==4 or v==5)):
                        mask=0
                        for sq2 in direction:
                            mask|=1<<sq2
                            if sq2==to: break
                        mask &= ~(1<<first_sq)
                        pinned[first_sq]=mask
                    break
        for move in pseudo:
            frm=move & 63; to=(move>>6) & 63
            if (move>>24) & 2 or ((move>>12)&15)==5:
                self.make_move(move)
                k2=self.bb[5].bit_length()-1 if mover_white else self.bb[11].bit_length()-1
                if not self.is_attacked(k2, self.side):
                    legal.append(move)
                self.unmake_move(move)
            elif frm in pinned:
                if (pinned[frm]>>to) & 1:
                    legal.append(move)
            else:
                legal.append(move)
        return legal

    # ---------- evaluation ----------
    def evaluate(self):
        bb=self.bb
        phase=self.phase_cnt
        if phase>24: phase=24
        eg=24-phase
        score=(self.mg_score*phase + self.eg_score*eg)//24
        white_pawns=bb[0]; black_pawns=bb[6]
        w_file_count=[0]*8; b_file_count=[0]*8
        tmp=white_pawns
        while tmp:
            lsb=tmp & -tmp; sq=lsb.bit_length()-1; tmp ^= lsb
            w_file_count[sq&7]+=1
        tmp=black_pawns
        while tmp:
            lsb=tmp & -tmp; sq=lsb.bit_length()-1; tmp ^= lsb
            b_file_count[sq&7]+=1
        for f in range(8):
            wc=w_file_count[f]; bc=b_file_count[f]
            if wc>1:
                score -= (wc-1)*10*phase//24
            if wc>0 and (f==0 or w_file_count[f-1]==0) and (f==7 or w_file_count[f+1]==0):
                score -= 12*phase//24
            if bc>1:
                score += (bc-1)*10*phase//24
            if bc>0 and (f==0 or b_file_count[f-1]==0) and (f==7 or b_file_count[f+1]==0):
                score += 12*phase//24
        passed_w=0; passed_b=0
        tmp=white_pawns
        while tmp:
            lsb=tmp & -tmp; sq=lsb.bit_length()-1; tmp ^= lsb
            if black_pawns & WHITE_PASSED_MASK[sq]==0:
                score += PASSED_W[sq>>3]; passed_w|=1<<sq
        tmp=black_pawns
        while tmp:
            lsb=tmp & -tmp; sq=lsb.bit_length()-1; tmp ^= lsb
            if white_pawns & BLACK_PASSED_MASK[sq]==0:
                score -= PASSED_B[sq>>3]; passed_b|=1<<sq
        tmp=passed_w
        while tmp:
            lsb=tmp & -tmp; sq=lsb.bit_length()-1; tmp ^= lsb
            f=sq&7
            if (f>0 and passed_w & FILE_MASKS[f-1]) or (f<7 and passed_w & FILE_MASKS[f+1]):
                score += 12
        tmp=passed_b
        while tmp:
            lsb=tmp & -tmp; sq=lsb.bit_length()-1; tmp ^= lsb
            f=sq&7
            if (f>0 and passed_b & FILE_MASKS[f-1]) or (f<7 and passed_b & FILE_MASKS[f+1]):
                score -= 12
        # connected pawns
        board=self.board
        tmp=white_pawns
        while tmp:
            lsb=tmp & -tmp; sq=lsb.bit_length()-1; tmp ^= lsb
            f=sq&7
            if ((f>0 and board[sq-1]==1) or (f<7 and board[sq+1]==1) or (f>0 and board[sq+7]==1) or (f<7 and board[sq+9]==1)):
                score += 6*phase//24
        tmp=black_pawns
        while tmp:
            lsb=tmp & -tmp; sq=lsb.bit_length()-1; tmp ^= lsb
            f=sq&7
            if ((f>0 and board[sq-1]==7) or (f<7 and board[sq+1]==7) or (f>0 and board[sq-9]==7) or (f<7 and board[sq-7]==7)):
                score -= 6*phase//24
        if bb[2].bit_count()>=2:
            score += 30*phase//24
        if bb[8].bit_count()>=2:
            score -= 30*phase//24
        b=bb[3]
        while b:
            lsb=b & -b; sq=lsb.bit_length()-1; b ^= lsb
            f=sq&7
            if w_file_count[f]==0 and b_file_count[f]==0:
                score += (20*phase + 10*eg)//24
            elif w_file_count[f]==0:
                score += (10*phase + 5*eg)//24
            if (sq>>3)==6:
                score += (20*phase + 15*eg)//24
        b=bb[9]
        while b:
            lsb=b & -b; sq=lsb.bit_length()-1; b ^= lsb
            f=sq&7
            if w_file_count[f]==0 and b_file_count[f]==0:
                score -= (20*phase + 10*eg)//24
            elif b_file_count[f]==0:
                score -= (10*phase + 5*eg)//24
            if (sq>>3)==1:
                score -= (20*phase + 15*eg)//24
        own_w=self.occ_w; own_b=self.occ_b
        b=bb[1]
        while b:
            lsb=b & -b; sq=lsb.bit_length()-1; b ^= lsb
            mob=(KNIGHT_ATK[sq] & ~own_w & MASK64).bit_count()
            score += (mob-4)*3*phase//24
            if (sq>>3)>=4 and self.board[sq-8]==1:
                score += 20*phase//24
        b=bb[7]
        while b:
            lsb=b & -b; sq=lsb.bit_length()-1; b ^= lsb
            mob=(KNIGHT_ATK[sq] & ~own_b & MASK64).bit_count()
            score -= (mob-4)*3*phase//24
            if (sq>>3)<=3 and self.board[sq+8]==7:
                score -= 20*phase//24
        if phase>0:
            if w_file_count[bb[5].bit_length()-1 & 7]==0:
                score -= 10*phase//24
            if b_file_count[bb[11].bit_length()-1 & 7]==0:
                score += 10*phase//24
        if phase>8:
            board=self.board
            ks=bb[5].bit_length()-1
            if (ks>>3)<=1:
                kr=ks>>3
                for df in (-1,0,1):
                    f=(ks&7)+df
                    if 0<=f<8:
                        if board[(kr+1)*8+f]==1: score+=8
                        if kr+2<8 and board[(kr+2)*8+f]==1: score+=4
            ks=bb[11].bit_length()-1
            if (ks>>3)>=6:
                kr=ks>>3
                for df in (-1,0,1):
                    f=(ks&7)+df
                    if 0<=f<8:
                        if board[(kr-1)*8+f]==7: score-=8
                        if kr-2>=0 and board[(kr-2)*8+f]==7: score-=4
        return score

    def eval_side(self):
        e=self.evaluate()
        return e if self.side else -e

    # ---------- ordering ----------
    def order_moves(self, moves, tt_move, ply):
        scored=[]
        killers=self.killers[ply] if ply < len(self.killers) else (0,0)
        hist=self.history
        for move in moves:
            if move==tt_move and move!=0:
                s=2000000
            else:
                captured=(move>>16)&15
                promo=(move>>20)&15
                flags=(move>>24)&15
                if captured!=6 or promo!=6:
                    victim=VAL_MG[captured] if captured!=6 else 0
                    attacker=VAL_MG[(move>>12)&15]
                    s=1000000 + victim*10 - attacker//10 + (promo!=6)*9000
                elif move==killers[0] or move==killers[1]:
                    s=900000
                else:
                    s=hist[move&63][(move>>6)&63]
            scored.append((s, move))
        scored.sort(reverse=True)
        return [m for _,m in scored]

    def check_time(self):
        if self.stop_flag:
            raise TimeUp()
        if time.monotonic() >= self.deadline:
            raise TimeUp()

    # ---------- search ----------
    def quiescence(self, alpha, beta, ply):
        self.nodes+=1
        if (self.nodes & 2047)==0:
            self.check_time()
        if ply>100:
            return self.eval_side()
        if self.halfmove>=100:
            return 0
        in_check=self.in_check()
        if in_check:
            moves=self.generate_legal(False)
            if not moves:
                return -MATE+ply
            moves=self.order_moves(moves, 0, ply)
            best=-INF
            for move in moves:
                self.make_move(move)
                try:
                    score=-self.quiescence(-beta, -alpha, ply+1)
                except TimeUp:
                    self.unmake_move(move)
                    raise
                self.unmake_move(move)
                if score>best: best=score
                if score>alpha: alpha=score
                if alpha>=beta: break
            return alpha
        stand=self.eval_side()
        if stand>=beta:
            return beta
        if stand>alpha:
            alpha=stand
        moves=self.generate_legal(True)
        moves=self.order_moves(moves, 0, ply)
        for move in moves:
            captured=(move>>16)&15
            promo=(move>>20)&15
            if captured!=6 and promo==6:
                # delta pruning
                if stand + VAL_MG[captured] + 120 <= alpha:
                    continue
            self.make_move(move)
            try:
                score=-self.quiescence(-beta, -alpha, ply+1)
            except TimeUp:
                self.unmake_move(move)
                raise
            self.unmake_move(move)
            if score>alpha:
                alpha=score
                if alpha>=beta:
                    break
        return alpha

    def negamax(self, depth, alpha, beta, ply, can_null=True):
        self.nodes+=1
        if (self.nodes & 2047)==0:
            self.check_time()
        if self.halfmove>=100:
            return 0
        if ply>0 and (self.zobrist in self.path or self.zobrist in self.game_hash_set):
            return 0
        if depth<=0:
            return self.quiescence(alpha, beta, ply)
        in_check=self.in_check()
        if in_check:
            depth+=1
        # TT probe
        tt_move=0
        tt_entry=self.tt.get(self.zobrist)
        if tt_entry is not None:
            t_depth, t_flag, t_score, tt_move = tt_entry
            if t_depth>=depth:
                if t_flag==0: # exact
                    return t_score
                elif t_flag==1: # lower
                    if t_score>alpha: alpha=t_score
                else: # upper
                    if t_score<beta: beta=t_score
                if alpha>=beta:
                    return t_score
        # Null move pruning
        if depth>=3 and not in_check and can_null and ply>0:
            # need non-pawn material
            own_occ = self.occ_w if self.side else self.occ_b
            pawns = self.bb[0] if self.side else self.bb[6]
            king = self.bb[5] if self.side else self.bb[11]
            if own_occ & ~(pawns | king):
                self.make_null()
                try:
                    score=-self.negamax(depth-4, -beta, -beta+1, ply+1, False)
                except TimeUp:
                    self.unmake_null()
                    raise
                self.unmake_null()
                if score>=beta:
                    # mate score guard
                    if score < MATE-1000:
                        return beta
        static_eval=None
        if depth<=2 and not in_check and ply>0:
            static_eval=self.eval_side()
        moves=self.generate_legal(False)
        if not moves:
            if in_check:
                return -MATE+ply
            else:
                return 0
        moves=self.order_moves(moves, tt_move, ply)
        best_score=-INF
        best_move=0
        alpha_orig=alpha
        for idx, move in enumerate(moves):
            captured=(move>>16)&15
            promo=(move>>20)&15
            is_capture=captured!=6
            is_killer = (ply < len(self.killers) and move!=0 and (move==self.killers[ply][0] or move==self.killers[ply][1]))
            if static_eval is not None and idx>0 and not is_capture and promo==6 and not is_killer and static_eval + 150 + depth*50 <= alpha:
                break
            # LMR
            reduction=0
            if idx>=3 and depth>=3 and not in_check and not is_capture and promo==6 and not is_killer:
                reduction=1
                if idx>=7 and depth>=4:
                    reduction=2
            # promotion / pawn to 7th extension
            child_depth=depth-1
            if promo!=6:
                child_depth+=1
            elif (move>>12)&15==0 and ((to_rank:=(move>>6)&63)>>3)==(6 if self.side else 1):
                child_depth+=1
            self.path.append(self.zobrist)
            self.make_move(move)
            try:
                if reduction>0:
                    score=-self.negamax(child_depth-reduction, -alpha-1, -alpha, ply+1, True)
                    if score>alpha:
                        score=-self.negamax(child_depth, -beta, -alpha, ply+1, True)
                elif idx==0:
                    score=-self.negamax(child_depth, -beta, -alpha, ply+1, True)
                else:
                    score=-self.negamax(child_depth, -alpha-1, -alpha, ply+1, True)
                    if score>alpha and score<beta:
                        score=-self.negamax(child_depth, -beta, -alpha, ply+1, True)
            except TimeUp:
                self.unmake_move(move)
                self.path.pop()
                raise
            self.unmake_move(move)
            self.path.pop()
            if score>best_score:
                best_score=score; best_move=move
            if score>alpha:
                alpha=score
            if alpha>=beta:
                # cutoff
                if not is_capture and ply < len(self.killers):
                    if self.killers[ply][0]!=move:
                        self.killers[ply][1]=self.killers[ply][0]
                        self.killers[ply][0]=move
                if not is_capture:
                    frm=move&63; to=(move>>6)&63
                    h=self.history[frm][to]
                    h += depth*depth
                    if h>1000000: h=1000000
                    self.history[frm][to]=h
                break
        # store TT (depth-preferred)
        if best_score<=alpha_orig:
            flag=2
        elif best_score>=beta:
            flag=1
        else:
            flag=0
        old=self.tt.get(self.zobrist)
        if old is None or depth>=old[0]:
            self.tt[self.zobrist]=(depth, flag, best_score, best_move)
        return best_score

    def root_search(self, max_depth, deadline):
        if len(self.tt)>1000000:
            self.tt.clear()
        self.deadline=deadline
        self.start_time=time.monotonic()
        self.nodes=0
        self.stop_flag=False
        self.path=[self.zobrist]
        self.game_hash_set=set(self.history_hashes[:-1]) if len(self.history_hashes)>1 else set()
        legal=self.generate_legal(False)
        if not legal:
            self.path=[]
            return None
        if len(legal)==1:
            self.path=[]
            return legal[0]
        best_move=legal[0]
        prev_score=0
        def search_depth(depth, alpha0, beta0):
            cur_best=best_move
            cur_score=-INF
            alpha=alpha0; beta=beta0
            ordered=self.order_moves(legal, best_move, 0)
            for idx, move in enumerate(ordered):
                self.make_move(move)
                try:
                    if idx==0:
                        score=-self.negamax(depth-1, -beta, -alpha, 1, True)
                    else:
                        score=-self.negamax(depth-1, -alpha-1, -alpha, 1, True)
                        if score>alpha and score<beta:
                            score=-self.negamax(depth-1, -beta, -alpha, 1, True)
                except TimeUp:
                    self.unmake_move(move)
                    raise
                self.unmake_move(move)
                if score>cur_score:
                    cur_score=score; cur_best=move
                if score>alpha:
                    alpha=score
            return cur_best, cur_score
        # iterative deepening
        for depth in range(1, max_depth+1):
            try:
                if depth>=3 and prev_score>-INF+1000:
                    # aspiration window
                    alpha0=prev_score-60; beta0=prev_score+60
                    cur_best, cur_score = search_depth(depth, alpha0, beta0)
                    if cur_score<=alpha0 or cur_score>=beta0:
                        # fail high/low: re-search full window
                        cur_best, cur_score = search_depth(depth, -INF, INF)
                else:
                    cur_best, cur_score = search_depth(depth, -INF, INF)
            except TimeUp:
                break
            best_move=cur_best
            prev_score=cur_score
            if abs(cur_score)>=MATE-1000:
                break
            if time.monotonic()>=deadline:
                break
        self.path=[]
        return best_move

    # ---------- UCI helpers ----------
    def apply_uci_move(self, s):
        if len(s)<4: return False
        try:
            frm=(ord(s[1])-49)*8 + (ord(s[0])-97)
            to=(ord(s[3])-49)*8 + (ord(s[2])-97)
        except:
            return False
        promo=6
        if len(s)>=5:
            promo={'q':4,'r':3,'b':2,'n':1}.get(s[4].lower(),6)
        legal=self.generate_legal(False)
        for move in legal:
            if (move&63)==frm and ((move>>6)&63)==to and ((move>>20)&15)==promo:
                self.make_move(move)
                self.history_hashes.append(self.zobrist)
                return True
        return False

def main():
    eng=Engine()
    q=queue.Queue()
    stop_event=threading.Event()
    def reader():
        for line in sys.stdin:
            line=line.strip()
            if not line:
                continue
            if line.startswith('stop'):
                eng.stop_flag=True
            if line.startswith('quit'):
                # set flag so search aborts
                eng.stop_flag=True
            q.put(line)
    t=threading.Thread(target=reader, daemon=True)
    t.start()
    while True:
        try:
            line=q.get()
        except:
            break
        if line.startswith('uci'):
            print("id name Baccala 1.0", flush=True)
            print("id author Baccala", flush=True)
            print("uciok", flush=True)
        elif line.startswith('isready'):
            print("readyok", flush=True)
        elif line.startswith('ucinewgame'):
            eng.tt.clear()
            eng.killers=[[0,0] for _ in range(128)]
            eng.history=[[0]*64 for _ in range(64)]
            eng.load_startpos()
        elif line.startswith('position'):
            parts=line.split()
            if len(parts)>=2 and parts[1]=='startpos':
                eng.load_startpos()
                idx=2
            elif len(parts)>=8 and parts[1]=='fen':
                fen=' '.join(parts[2:8])
                eng.load_fen(fen)
                idx=8
            else:
                idx=len(parts)
            if idx < len(parts) and parts[idx]=='moves':
                for mv in parts[idx+1:]:
                    eng.apply_uci_move(mv)
        elif line.startswith('go'):
            parts=line.split()
            # parse params
            wtime=None; btime=None; winc=0; binc=0; movestogo=None; movetime=None; depth=None; infinite=False
            i=1
            while i < len(parts):
                if parts[i]=='wtime' and i+1<len(parts): wtime=int(parts[i+1]); i+=2
                elif parts[i]=='btime' and i+1<len(parts): btime=int(parts[i+1]); i+=2
                elif parts[i]=='winc' and i+1<len(parts): winc=int(parts[i+1]); i+=2
                elif parts[i]=='binc' and i+1<len(parts): binc=int(parts[i+1]); i+=2
                elif parts[i]=='movestogo' and i+1<len(parts): movestogo=int(parts[i+1]); i+=2
                elif parts[i]=='movetime' and i+1<len(parts): movetime=int(parts[i+1]); i+=2
                elif parts[i]=='depth' and i+1<len(parts): depth=int(parts[i+1]); i+=2
                elif parts[i]=='infinite': infinite=True; i+=1
                elif parts[i]=='movetime' or parts[i]=='depth': i+=1
                else: i+=1
            eng.stop_flag=False
            if depth is not None:
                max_depth=depth
                deadline=time.monotonic()+3600
            elif movetime is not None:
                max_depth=64
                deadline=time.monotonic()+max(0.01, movetime/1000.0*0.95)
            elif infinite:
                max_depth=64
                deadline=float('inf')
            else:
                max_depth=64
                if eng.side:
                    rem=wtime if wtime is not None else 60000
                    inc=winc
                else:
                    rem=btime if btime is not None else 60000
                    inc=binc
                if rem is None or rem<=0:
                    alloc_ms=10
                else:
                    if movestogo:
                        alloc_ms = rem / movestogo * 1.35 + inc*0.6
                        if alloc_ms > rem*0.28 and rem>1000:
                            alloc_ms = rem*0.28
                    else:
                        alloc_ms = rem*0.03 + inc*0.7
                        if alloc_ms > rem*0.35 and rem>1000:
                            alloc_ms = rem*0.35
                    if alloc_ms < 20:
                        alloc_ms=20
                    if alloc_ms > 15000:
                        alloc_ms=15000
                deadline=time.monotonic()+alloc_ms/1000.0
            try:
                best=eng.root_search(max_depth, deadline)
            except Exception as e:
                # fallback: pick first legal move
                # print error to stderr for debugging (not stdout)
                print(f"search error {e}", file=sys.stderr, flush=True)
                legal=eng.generate_legal(False)
                best=legal[0] if legal else None
            if best is None:
                print("bestmove 0000", flush=True)
            else:
                print(f"bestmove {move_to_uci(best)}", flush=True)
            eng.stop_flag=False
        elif line.startswith('stop'):
            eng.stop_flag=True
        elif line.startswith('quit'):
            break
        elif line.startswith('perft'):
            parts=line.split()
            try:
                d=int(parts[1])
            except:
                d=1
            def perft(depth):
                if depth==0:
                    return 1
                moves=eng.generate_legal(False)
                if depth==1:
                    return len(moves)
                total=0
                for mv in moves:
                    eng.make_move(mv)
                    total+=perft(depth-1)
                    eng.unmake_move(mv)
                return total
            print(perft(d), flush=True)
        elif line.startswith('eval'):
            print(eng.evaluate(), flush=True)
        elif line.startswith('debug'):
            pass
        elif line.startswith('setoption'):
            pass
        else:
            pass

if __name__=='__main__':
    main()
