#!/usr/bin/env python3
import sys, time, threading, random

# Piece codes: 1 WP,2 WN,3 WB,4 WR,5 WQ,6 WK, 7 BP,8 BN,9 BB,10 BR,11 BQ,12 BK
MATE = 100000
INF = 1000000

# PSTs, rank 8 first
PST_P = [0,0,0,0,0,0,0,0,
50,50,50,50,50,50,50,50,
10,10,20,30,30,20,10,10,
5,5,10,25,25,10,5,5,
0,0,0,20,20,0,0,0,
5,-5,-10,0,0,-10,-5,5,
5,10,10,-20,-20,10,10,5,
0,0,0,0,0,0,0,0]
PST_N = [-50,-40,-30,-30,-30,-30,-40,-50,
-40,-20,0,0,0,0,-20,-40,
-30,0,10,15,15,10,0,-30,
-30,5,15,20,20,15,5,-30,
-30,0,15,20,20,15,0,-30,
-30,5,10,15,15,10,5,-30,
-40,-20,0,5,5,0,-20,-40,
-50,-40,-30,-30,-30,-30,-40,-50]
PST_B = [-20,-10,-10,-10,-10,-10,-10,-20,
-10,0,0,0,0,0,0,-10,
-10,0,5,10,10,5,0,-10,
-10,5,5,10,10,5,5,-10,
-10,0,10,10,10,10,0,-10,
-10,10,10,10,10,10,10,-10,
-10,5,0,0,0,0,5,-10,
-20,-10,-10,-10,-10,-10,-10,-20]
PST_R = [0,0,0,0,0,0,0,0,
5,10,10,10,10,10,10,5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
-5,0,0,0,0,0,0,-5,
0,0,0,5,5,0,0,0]
PST_Q = [-20,-10,-10,-5,-5,-10,-10,-20,
-10,0,0,0,0,0,0,-10,
-10,0,5,5,5,5,0,-10,
-5,0,5,5,5,5,0,-5,
0,0,5,5,5,5,0,-5,
-10,5,5,5,5,5,0,-10,
-10,0,5,0,0,0,0,-10,
-20,-10,-10,-5,-5,-10,-10,-20]
PST_K_MG = [-30,-40,-40,-50,-50,-40,-40,-30,
-30,-40,-40,-50,-50,-40,-40,-30,
-30,-40,-40,-50,-50,-40,-40,-30,
-30,-40,-40,-50,-50,-40,-40,-30,
-20,-30,-30,-40,-40,-30,-30,-20,
-10,-20,-20,-20,-20,-20,-20,-10,
20,20,0,0,0,0,20,20,
20,30,10,0,0,10,30,20]
PST_K_EG = [-50,-40,-30,-20,-20,-30,-40,-50,
-30,-20,-10,0,0,-10,-20,-30,
-30,-10,20,30,30,20,-10,-30,
-30,-10,30,40,40,30,-10,-30,
-30,-10,30,40,40,30,-10,-30,
-30,-10,20,20,20,20,-10,-30,
-30,-40,-30,-30,-30,-30,-40,-30,
-50,-30,-30,-30,-30,-30,-30,-50]

# PST by piece code (1..12), king handled separately
PST_BY_CODE = [None,
 PST_P, PST_N, PST_B, PST_R, PST_Q, PST_K_MG,
 PST_P, PST_N, PST_B, PST_R, PST_Q, PST_K_MG]
PIECE_VALUES = [0,100,320,330,500,900,20000,100,320,330,500,900,20000]
# promo field 1=N,2=B,3=R,4=Q -> code
PROMO_CODE = [[0,2,3,4,5],[0,8,9,10,11]]  # index 0=white,1=black

def _build_tables():
    knight=[]
    for sq in range(64):
        r,f=sq>>3,sq&7; bb=0
        for dr,df in ((2,1),(2,-1),(-2,1),(-2,-1),(1,2),(1,-2),(-1,2),(-1,-2)):
            nr,nf=r+dr,f+df
            if 0<=nr<8 and 0<=nf<8: bb|=1<<(nr*8+nf)
        knight.append(bb)
    king=[]
    for sq in range(64):
        r,f=sq>>3,sq&7; bb=0
        for dr in (-1,0,1):
            for df in (-1,0,1):
                if dr==0 and df==0: continue
                nr,nf=r+dr,f+df
                if 0<=nr<8 and 0<=nf<8: bb|=1<<(nr*8+nf)
        king.append(bb)
    pawn_atk_w=[]; pawn_atk_b=[]
    for sq in range(64):
        r,f=sq>>3,sq&7; bb=0
        if r<7:
            if f>0: bb|=1<<((r+1)*8+f-1)
            if f<7: bb|=1<<((r+1)*8+f+1)
        pawn_atk_w.append(bb)
        bb=0
        if r>0:
            if f>0: bb|=1<<((r-1)*8+f-1)
            if f<7: bb|=1<<((r-1)*8+f+1)
        pawn_atk_b.append(bb)
    attackers_w=[0]*64; attackers_b=[0]*64
    for sq in range(64):
        atk=pawn_atk_w[sq]
        while atk:
            lsb=atk&-atk; t=lsb.bit_length()-1; atk^=lsb
            attackers_w[t]|=1<<sq
        atk=pawn_atk_b[sq]
        while atk:
            lsb=atk&-atk; t=lsb.bit_length()-1; atk^=lsb
            attackers_b[t]|=1<<sq
    def ray_mask(sq, dirs):
        r,f=sq>>3,sq&7; mask=0
        for dr,df in dirs:
            nr,nf=r+dr,f+df
            while 0<=nr<8 and 0<=nf<8:
                mask|=1<<(nr*8+nf); nr+=dr; nf+=df
        return mask
    bishop_mask=[ray_mask(sq,[(1,1),(1,-1),(-1,1),(-1,-1)]) for sq in range(64)]
    rook_mask=[ray_mask(sq,[(1,0),(-1,0),(0,1),(0,-1)]) for sq in range(64)]
    passed_w=[]; passed_b=[]
    for sq in range(64):
        r,f=sq>>3,sq&7; mask=0
        for nr in range(r+1,8):
            for nf in (f-1,f,f+1):
                if 0<=nf<8: mask|=1<<(nr*8+nf)
        passed_w.append(mask)
        mask=0
        for nr in range(r-1,-1,-1):
            for nf in (f-1,f,f+1):
                if 0<=nf<8: mask|=1<<(nr*8+nf)
        passed_b.append(mask)
    return knight,king,pawn_atk_w,pawn_atk_b,attackers_w,attackers_b,bishop_mask,rook_mask,passed_w,passed_b

KNIGHT_MOVES,KING_MOVES,PAWN_ATK_W,PAWN_ATK_B,PAWN_ATKERS_W,PAWN_ATKERS_B,BISHOP_MASK,ROOK_MASK,PASSED_W,PASSED_B=_build_tables()
FILE_MASK=[0x0101010101010101<<f for f in range(8)]

_rng=random.Random(20240501)
Z_PIECE=[[ _rng.getrandbits(64) for _ in range(64)] for _ in range(12)]
Z_CASTLING=[_rng.getrandbits(64) for _ in range(16)]
Z_EP=[_rng.getrandbits(64) for _ in range(64)]
Z_SIDE=_rng.getrandbits(64)

FILE_NAMES="abcdefgh"
PROMO_CHARS=" nbrq"  # 1->n etc, index by promo

class AbortSearch(Exception): pass

class Engine:
    def __init__(self):
        self.bb=[0]*12
        self.piece=[0]*64
        self.white_bb=0; self.black_bb=0
        self.white_to_move=True
        self.castling=0; self.ep=-1; self.halfmove=0; self.fullmove=1
        self.zobrist=0
        self.history_hashes=[]
        self.undo_stack=[]
        self.bishop_cache={}
        self.rook_cache={}
        self.tt={}
        self.nodes=0
        self.stop_event=threading.Event()
        self.hard_deadline=None
        self.soft_deadline=None
        self.search_thread=None
        self.searching=False
        self.killers=[[0,0] for _ in range(256)]
        self.history=[[[0]*64 for _ in range(64)] for _ in range(2)]
        self.countermove={}
        self.set_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")

    # ---------- FEN / hash ----------
    def compute_hash(self):
        h=0
        for sq,code in enumerate(self.piece):
            if code: h ^= Z_PIECE[code-1][sq]
        if not self.white_to_move: h ^= Z_SIDE
        h ^= Z_CASTLING[self.castling]
        if self.ep!=-1: h ^= Z_EP[self.ep]
        return h

    def set_fen(self, fen):
        self.bb=[0]*12; self.piece=[0]*64; self.white_bb=0; self.black_bb=0
        self.undo_stack=[]; self.history_hashes=[]
        parts=fen.split()
        if len(parts)<4: return
        rows=parts[0].split('/')
        char_to_code={'P':1,'N':2,'B':3,'R':4,'Q':5,'K':6,'p':7,'n':8,'b':9,'r':10,'q':11,'k':12}
        for ri,row in enumerate(rows):
            rank=7-ri; file=0
            for ch in row:
                if ch.isdigit():
                    file+=int(ch)
                else:
                    code=char_to_code.get(ch)
                    if code:
                        sq=rank*8+file
                        self.piece[sq]=code; self.bb[code-1]|=1<<sq
                        if code<=6: self.white_bb|=1<<sq
                        else: self.black_bb|=1<<sq
                        file+=1
        self.white_to_move = (parts[1]=='w')
        self.castling=0
        if len(parts)>2 and parts[2]!='-':
            if 'K' in parts[2]: self.castling|=1
            if 'Q' in parts[2]: self.castling|=2
            if 'k' in parts[2]: self.castling|=4
            if 'q' in parts[2]: self.castling|=8
        self.ep=-1
        if len(parts)>3 and parts[3]!='-':
            self.ep=(int(parts[3][1])-1)*8+FILE_NAMES.index(parts[3][0])
        self.halfmove=int(parts[4]) if len(parts)>4 else 0
        self.fullmove=int(parts[5]) if len(parts)>5 else 1
        self.zobrist=self.compute_hash()
        self.history_hashes=[self.zobrist]

    # ---------- attacks ----------
    def bishop_attacks(self, sq, occ):
        key=(sq<<64) | (occ & BISHOP_MASK[sq])
        v=self.bishop_cache.get(key)
        if v is not None: return v
        r,f=sq>>3,sq&7; atk=0
        for dr,df in ((1,1),(1,-1),(-1,1),(-1,-1)):
            nr,nf=r+dr,f+df
            while 0<=nr<8 and 0<=nf<8:
                bit=1<<(nr*8+nf); atk|=bit
                if occ & bit: break
                nr+=dr; nf+=df
        if len(self.bishop_cache)<200000: self.bishop_cache[key]=atk
        return atk
    def rook_attacks(self, sq, occ):
        key=(sq<<64) | (occ & ROOK_MASK[sq])
        v=self.rook_cache.get(key)
        if v is not None: return v
        r,f=sq>>3,sq&7; atk=0
        for dr,df in ((1,0),(-1,0),(0,1),(0,-1)):
            nr,nf=r+dr,f+df
            while 0<=nr<8 and 0<=nf<8:
                bit=1<<(nr*8+nf); atk|=bit
                if occ & bit: break
                nr+=dr; nf+=df
        if len(self.rook_cache)<300000: self.rook_cache[key]=atk
        return atk

    def is_square_attacked(self, sq, by_white):
        if by_white:
            if self.bb[0] & PAWN_ATKERS_W[sq]: return True
            if self.bb[1] & KNIGHT_MOVES[sq]: return True
            if self.bb[5] & KING_MOVES[sq]: return True
            bishop_code=3; queen_code=5; rook_code=4
        else:
            if self.bb[6] & PAWN_ATKERS_B[sq]: return True
            if self.bb[7] & KNIGHT_MOVES[sq]: return True
            if self.bb[11] & KING_MOVES[sq]: return True
            bishop_code=9; queen_code=11; rook_code=10
        r,f=sq>>3,sq&7; piece=self.piece
        for dr,df in ((1,1),(1,-1),(-1,1),(-1,-1)):
            nr,nf=r+dr,f+df
            while 0<=nr<8 and 0<=nf<8:
                code=piece[nr*8+nf]
                if code:
                    if code==bishop_code or code==queen_code: return True
                    break
                nr+=dr; nf+=df
        for dr,df in ((1,0),(-1,0),(0,1),(0,-1)):
            nr,nf=r+dr,f+df
            while 0<=nr<8 and 0<=nf<8:
                code=piece[nr*8+nf]
                if code:
                    if code==rook_code or code==queen_code: return True
                    break
                nr+=dr; nf+=df
        return False

    def is_in_check(self, white):
        kbb=self.bb[5] if white else self.bb[11]
        if not kbb: return False
        sq=kbb.bit_length()-1
        return self.is_square_attacked(sq, not white)

    def king_sq(self, white):
        kbb=self.bb[5] if white else self.bb[11]
        return kbb.bit_length()-1 if kbb else -1

    # ---------- make / unmake ----------
    def make_move(self, move):
        bbs=self.bb; piece_arr=self.piece
        from_sq=move&63; to_sq=(move>>6)&63; promo=(move>>12)&7; flags=move>>15
        white=self.white_to_move
        moving_code=piece_arr[from_sq]
        captured_code=0; captured_sq=-1
        if flags&2: # ep
            captured_sq=to_sq-8 if white else to_sq+8
            captured_code=7 if white else 1
        elif piece_arr[to_sq]:
            captured_code=piece_arr[to_sq]; captured_sq=to_sq
        self.undo_stack.append((move,captured_code,captured_sq,self.castling,self.ep,self.halfmove,self.fullmove,self.zobrist))
        # remove moving
        bbs[moving_code-1]&=~(1<<from_sq); piece_arr[from_sq]=0
        if white: self.white_bb&=~(1<<from_sq)
        else: self.black_bb&=~(1<<from_sq)
        if captured_code:
            bbs[captured_code-1]&=~(1<<captured_sq); piece_arr[captured_sq]=0
            if captured_code<=6: self.white_bb&=~(1<<captured_sq)
            else: self.black_bb&=~(1<<captured_sq)
        new_code=moving_code
        if promo:
            new_code=PROMO_CODE[0 if white else 1][promo]
        bbs[new_code-1]|=1<<to_sq; piece_arr[to_sq]=new_code
        if white: self.white_bb|=1<<to_sq
        else: self.black_bb|=1<<to_sq
        rook_from=rook_to=-1; rook_code=0
        if flags&4: # K side
            if white: rook_from,rook_to,rook_code=7,5,4
            else: rook_from,rook_to,rook_code=63,61,10
        elif flags&8:
            if white: rook_from,rook_to,rook_code=0,3,4
            else: rook_from,rook_to,rook_code=56,59,10
        if rook_from!=-1:
            bbs[rook_code-1]&=~(1<<rook_from); piece_arr[rook_from]=0
            bbs[rook_code-1]|=1<<rook_to; piece_arr[rook_to]=rook_code
            if white: self.white_bb&=~(1<<rook_from); self.white_bb|=1<<rook_to
            else: self.black_bb&=~(1<<rook_from); self.black_bb|=1<<rook_to
        new_castling=self.castling
        if moving_code==6: new_castling&=~3
        elif moving_code==12: new_castling&=~12
        if from_sq==0 or captured_sq==0: new_castling&=~2
        if from_sq==7 or captured_sq==7: new_castling&=~1
        if from_sq==56 or captured_sq==56: new_castling&=~8
        if from_sq==63 or captured_sq==63: new_castling&=~4
        new_ep=(from_sq+to_sq)//2 if (flags&1) else -1
        new_half=0 if (moving_code==1 or moving_code==7 or captured_code) else self.halfmove+1
        new_full=self.fullmove+(0 if white else 1)
        # hash
        h=self.zobrist
        if self.ep!=-1: h^=Z_EP[self.ep]
        h^=Z_CASTLING[self.castling]
        h^=Z_PIECE[moving_code-1][from_sq]
        h^=Z_PIECE[new_code-1][to_sq]
        if captured_code: h^=Z_PIECE[captured_code-1][captured_sq]
        if rook_from!=-1:
            h^=Z_PIECE[rook_code-1][rook_from]; h^=Z_PIECE[rook_code-1][rook_to]
        h^=Z_CASTLING[new_castling]
        if new_ep!=-1: h^=Z_EP[new_ep]
        h^=Z_SIDE
        self.zobrist=h; self.castling=new_castling; self.ep=new_ep; self.halfmove=new_half; self.fullmove=new_full
        self.white_to_move=not white
        self.history_hashes.append(h)

    def unmake_move(self):
        bbs=self.bb; piece_arr=self.piece
        move,captured_code,captured_sq,prev_castling,prev_ep,prev_half,prev_full,prev_hash=self.undo_stack.pop()
        from_sq=move&63; to_sq=(move>>6)&63; promo=(move>>12)&7; flags=move>>15
        white=not self.white_to_move  # moving side
        # remove piece at to
        cur_code=piece_arr[to_sq]
        bbs[cur_code-1]&=~(1<<to_sq); piece_arr[to_sq]=0
        if white: self.white_bb&=~(1<<to_sq)
        else: self.black_bb&=~(1<<to_sq)
        moving_code=(1 if white else 7) if promo else cur_code
        bbs[moving_code-1]|=1<<from_sq; piece_arr[from_sq]=moving_code
        if white: self.white_bb|=1<<from_sq
        else: self.black_bb|=1<<from_sq
        if captured_code:
            bbs[captured_code-1]|=1<<captured_sq; piece_arr[captured_sq]=captured_code
            if captured_code<=6: self.white_bb|=1<<captured_sq
            else: self.black_bb|=1<<captured_sq
        if flags&4:
            rook_from,rook_to,rook_code=(7,5,4) if white else (63,61,10)
            bbs[rook_code-1]&=~(1<<rook_to); piece_arr[rook_to]=0
            bbs[rook_code-1]|=1<<rook_from; piece_arr[rook_from]=rook_code
            if white: self.white_bb&=~(1<<rook_to); self.white_bb|=1<<rook_from
            else: self.black_bb&=~(1<<rook_to); self.black_bb|=1<<rook_from
        elif flags&8:
            rook_from,rook_to,rook_code=(0,3,4) if white else (56,59,10)
            bbs[rook_code-1]&=~(1<<rook_to); piece_arr[rook_to]=0
            bbs[rook_code-1]|=1<<rook_from; piece_arr[rook_from]=rook_code
            if white: self.white_bb&=~(1<<rook_to); self.white_bb|=1<<rook_from
            else: self.black_bb&=~(1<<rook_to); self.black_bb|=1<<rook_from
        self.castling=prev_castling; self.ep=prev_ep; self.halfmove=prev_half; self.fullmove=prev_full; self.zobrist=prev_hash
        self.white_to_move=white
        if self.history_hashes: self.history_hashes.pop()

    def make_null(self):
        self.undo_stack.append((-1,0,-1,self.castling,self.ep,self.halfmove,self.fullmove,self.zobrist))
        h=self.zobrist
        if self.ep!=-1: h^=Z_EP[self.ep]
        h^=Z_CASTLING[self.castling]^Z_CASTLING[self.castling]  # no change, keep simple below
        # castling unchanged, ep cleared
        if self.ep!=-1: h^=Z_EP[self.ep]  # wait double? redo properly
        # Actually recompute: start from old h, xor ep out, xor side
        h=self.zobrist
        if self.ep!=-1: h^=Z_EP[self.ep]
        h^=Z_SIDE
        self.zobrist=h; self.ep=-1; self.halfmove+=1; self.white_to_move=not self.white_to_move
        self.history_hashes.append(h)
    def unmake_null(self):
        move,captured_code,captured_sq,prev_castling,prev_ep,prev_half,prev_full,prev_hash=self.undo_stack.pop()
        self.castling=prev_castling; self.ep=prev_ep; self.halfmove=prev_half; self.fullmove=prev_full; self.zobrist=prev_hash
        self.white_to_move=not self.white_to_move
        if self.history_hashes: self.history_hashes.pop()

    # ---------- move generation ----------
    def generate_pseudo(self, captures_only=False):
        bb_list=self.bb; piece_arr=self.piece; white_bb=self.white_bb; black_bb=self.black_bb; bishop_attacks=self.bishop_attacks; rook_attacks=self.rook_attacks; is_square_attacked=self.is_square_attacked
        moves=[]
        white=self.white_to_move
        occ=white_bb|black_bb
        enemy=black_bb if white else white_bb
        # pawns
        if white:
            pawns=bb_list[0]
            # single non-promo: pawns not on rank 7 (bits 48-55)
            bb=pawns & ~0x00FF000000000000
            targets=(bb<<8) & ~occ
            while targets:
                lsb=targets&-targets; to=lsb.bit_length()-1; targets^=lsb
                moves.append(((to-8) | (to<<6)))
            # promotions single: pawns on rank 7 (bits 48-55)
            bb=pawns & 0x00FF000000000000
            targets=(bb<<8) & ~occ
            while targets:
                lsb=targets&-targets; to=lsb.bit_length()-1; targets^=lsb
                frm=to-8
                for pr in (4,3,2,1): moves.append(frm | (to<<6) | (pr<<12))
            # double
            bb=pawns & 0x000000000000FF00
            single=(bb<<8) & ~occ
            while single:
                lsb=single&-single; to1=lsb.bit_length()-1; single^=lsb
                frm=to1-8
                if not (occ & (1<<(frm+16))):
                    moves.append(frm | ((frm+16)<<6) | (1<<15))
            # captures
            bb=pawns
            while bb:
                lsb=bb&-bb; frm=lsb.bit_length()-1; bb^=lsb
                atk=PAWN_ATK_W[frm]
                caps=atk & enemy
                if frm>>3==6: # rank7 promotion captures
                    while caps:
                        lsb2=caps&-caps; to=lsb2.bit_length()-1; caps^=lsb2
                        for pr in (4,3,2,1): moves.append(frm | (to<<6) | (pr<<12))
                else:
                    while caps:
                        lsb2=caps&-caps; to=lsb2.bit_length()-1; caps^=lsb2
                        moves.append(frm | (to<<6))
                if self.ep!=-1 and (atk & (1<<self.ep)):
                    moves.append(frm | (self.ep<<6) | (2<<15))
        else:
            pawns=bb_list[6]
            bb=pawns & ~0x000000000000FFFF  # not rank 1 or 2 (promotion rank)
            targets=(bb>>8) & ~occ
            while targets:
                lsb=targets&-targets; to=lsb.bit_length()-1; targets^=lsb
                moves.append(((to+8) | (to<<6)))
            bb=pawns & 0xFF00  # rank2 index1
            targets=(bb>>8) & ~occ
            while targets:
                lsb=targets&-targets; to=lsb.bit_length()-1; targets^=lsb
                frm=to+8
                for pr in (4,3,2,1): moves.append(frm | (to<<6) | (pr<<12))
            bb=pawns & 0x00FF000000000000  # rank7
            single=(bb>>8) & ~occ
            while single:
                lsb=single&-single; to1=lsb.bit_length()-1; single^=lsb
                frm=to1+8
                if not (occ & (1<<(frm-16))):
                    moves.append(frm | ((frm-16)<<6) | (1<<15))
            bb=pawns
            while bb:
                lsb=bb&-bb; frm=lsb.bit_length()-1; bb^=lsb
                atk=PAWN_ATK_B[frm]
                caps=atk & enemy
                if frm>>3==1:
                    while caps:
                        lsb2=caps&-caps; to=lsb2.bit_length()-1; caps^=lsb2
                        for pr in (4,3,2,1): moves.append(frm | (to<<6) | (pr<<12))
                else:
                    while caps:
                        lsb2=caps&-caps; to=lsb2.bit_length()-1; caps^=lsb2
                        moves.append(frm | (to<<6))
                if self.ep!=-1 and (atk & (1<<self.ep)):
                    moves.append(frm | (self.ep<<6) | (2<<15))
        own=white_bb if white else black_bb
        # knights
        nbb=bb_list[1] if white else bb_list[7]
        while nbb:
            lsb=nbb&-nbb; frm=lsb.bit_length()-1; nbb^=lsb
            targets=KNIGHT_MOVES[frm] & ~own
            while targets:
                lsb2=targets&-targets; to=lsb2.bit_length()-1; targets^=lsb2
                moves.append(frm | (to<<6))
        # bishops
        bbb=bb_list[2] if white else bb_list[8]
        while bbb:
            lsb=bbb&-bbb; frm=lsb.bit_length()-1; bbb^=lsb
            targets=bishop_attacks(frm,occ) & ~own
            while targets:
                lsb2=targets&-targets; to=lsb2.bit_length()-1; targets^=lsb2
                moves.append(frm | (to<<6))
        # rooks
        rbb=bb_list[3] if white else bb_list[9]
        while rbb:
            lsb=rbb&-rbb; frm=lsb.bit_length()-1; rbb^=lsb
            targets=rook_attacks(frm,occ) & ~own
            while targets:
                lsb2=targets&-targets; to=lsb2.bit_length()-1; targets^=lsb2
                moves.append(frm | (to<<6))
        # queens as bishop+rook
        qbb=bb_list[4] if white else bb_list[10]
        while qbb:
            lsb=qbb&-qbb; frm=lsb.bit_length()-1; qbb^=lsb
            targets=(bishop_attacks(frm,occ)|rook_attacks(frm,occ)) & ~own
            while targets:
                lsb2=targets&-targets; to=lsb2.bit_length()-1; targets^=lsb2
                moves.append(frm | (to<<6))
        # king
        kbb=bb_list[5] if white else bb_list[11]
        while kbb:
            lsb=kbb&-kbb; frm=lsb.bit_length()-1; kbb^=lsb
            targets=KING_MOVES[frm] & ~own
            while targets:
                lsb2=targets&-targets; to=lsb2.bit_length()-1; targets^=lsb2
                moves.append(frm | (to<<6))
        # castling
        if white:
            if self.castling&1 and not (piece_arr[5] or piece_arr[6]) and piece_arr[7]==4 and not is_square_attacked(4,False) and not is_square_attacked(5,False) and not is_square_attacked(6,False):
                moves.append(4 | (6<<6) | (4<<15))
            if self.castling&2 and not (piece_arr[1] or piece_arr[2] or piece_arr[3]) and piece_arr[0]==4 and not is_square_attacked(4,False) and not is_square_attacked(3,False) and not is_square_attacked(2,False):
                moves.append(4 | (2<<6) | (8<<15))
        else:
            if self.castling&4 and not (piece_arr[61] or piece_arr[62]) and piece_arr[63]==10 and not is_square_attacked(60,True) and not is_square_attacked(61,True) and not is_square_attacked(62,True):
                moves.append(60 | (62<<6) | (4<<15))
            if self.castling&8 and not (piece_arr[57] or piece_arr[58] or piece_arr[59]) and piece_arr[56]==10 and not is_square_attacked(60,True) and not is_square_attacked(59,True) and not is_square_attacked(58,True):
                moves.append(60 | (58<<6) | (8<<15))
        if captures_only:
            filtered=[]
            for m in moves:
                to=(m>>6)&63; pr=(m>>12)&7; fl=m>>15
                if pr or (fl&2) or piece_arr[to]:
                    filtered.append(m)
            moves=filtered
        return moves

    def generate_legal(self, captures_only=False):
        pseudo=self.generate_pseudo(captures_only)
        legal=[]
        for m in pseudo:
            self.make_move(m)
            if not self.is_in_check(not self.white_to_move):
                legal.append(m)
            self.unmake_move()
        return legal

    def move_to_uci(self, m):
        frm=m&63; to=(m>>6)&63; pr=(m>>12)&7
        s=FILE_NAMES[frm&7]+str((frm>>3)+1)+FILE_NAMES[to&7]+str((to>>3)+1)
        if pr: s+=PROMO_CHARS[pr]
        return s

    # ---------- evaluation ----------
    def evaluate(self, mobility=True):
        score=0
        bb=self.bb; occ=self.white_bb|self.black_bb; wp=bb[0]; bp=bb[6]
        phase = (bb[1].bit_count() + bb[7].bit_count() + bb[2].bit_count() + bb[8].bit_count()
                 + 2*(bb[3].bit_count() + bb[9].bit_count()) + 4*(bb[4].bit_count() + bb[10].bit_count()))
        if phase>24: phase=24
        for code, idx in ((1,0),(2,1),(3,2),(4,3),(5,4)):
            b=bb[idx]; pst=PST_BY_CODE[code]; val=PIECE_VALUES[code]
            while b:
                lsb=b&-b; sq=lsb.bit_length()-1; b^=lsb
                score += val + pst[sq^56]
        for code, idx in ((7,6),(8,7),(9,8),(10,9),(11,10)):
            b=bb[idx]; pst=PST_BY_CODE[code]; val=PIECE_VALUES[code]
            while b:
                lsb=b&-b; sq=lsb.bit_length()-1; b^=lsb
                score -= val + pst[sq]
        kbb=bb[5]; ksq=kbb.bit_length()-1 if kbb else -1
        if ksq>=0:
            if phase>=12: score+=PST_K_MG[ksq^56]
            elif phase<=4: score+=PST_K_EG[ksq^56]
            else: score+=(PST_K_MG[ksq^56]*phase + PST_K_EG[ksq^56]*(24-phase))//24
        kbb=bb[11]; ksq=kbb.bit_length()-1 if kbb else -1
        if ksq>=0:
            if phase>=12: score-=PST_K_MG[ksq]
            elif phase<=4: score-=PST_K_EG[ksq]
            else: score-=(PST_K_MG[ksq]*phase + PST_K_EG[ksq]*(24-phase))//24
        if mobility:
            # knight mobility
            b=bb[1]
            while b:
                lsb=b&-b; sq=lsb.bit_length()-1; b^=lsb
                score += ((KNIGHT_MOVES[sq] & ~occ).bit_count()-4)*4
                if (sq>>3) in (3,4) and not (bp & PASSED_W[sq]): score+=15
            b=bb[7]
            while b:
                lsb=b&-b; sq=lsb.bit_length()-1; b^=lsb
                score -= ((KNIGHT_MOVES[sq] & ~occ).bit_count()-4)*4
                if (sq>>3) in (3,4) and not (wp & PASSED_B[sq]): score-=15
            # bishop mobility
            b=bb[2]
            while b:
                lsb=b&-b; sq=lsb.bit_length()-1; b^=lsb
                score += ((self.bishop_attacks(sq,occ) & ~occ).bit_count()-7)*3
            b=bb[8]
            while b:
                lsb=b&-b; sq=lsb.bit_length()-1; b^=lsb
                score -= ((self.bishop_attacks(sq,occ) & ~occ).bit_count()-7)*3
        wp=bb[0]; bp=bb[6]
        if mobility:
            # rook mobility + file bonus
            b=bb[3]
            while b:
                lsb=b&-b; sq=lsb.bit_length()-1; b^=lsb
                score += ((self.rook_attacks(sq,occ) & ~occ).bit_count()-7)*2
                if (sq>>3)==6: score+=18
                fm=FILE_MASK[sq&7]
                if not (wp|bp)&fm: score+=12
                elif not wp&fm: score+=6
            b=bb[9]
            while b:
                lsb=b&-b; sq=lsb.bit_length()-1; b^=lsb
                score -= ((self.rook_attacks(sq,occ) & ~occ).bit_count()-7)*2
                if (sq>>3)==1: score-=18
                fm=FILE_MASK[sq&7]
                if not (wp|bp)&fm: score-=12
                elif not bp&fm: score-=6
        if bb[2].bit_count()>=2: score+=30
        if bb[8].bit_count()>=2: score-=30
        passed_bonus=(0,0,0,10,20,35,55,90)
        b=wp
        while b:
            lsb=b&-b; sq=lsb.bit_length()-1; b^=lsb
            f=sq&7; r=sq>>3
            if not ((f>0 and (wp & FILE_MASK[f-1])) or (f<7 and (wp & FILE_MASK[f+1]))): score-=12
            cnt=(wp & FILE_MASK[f]).bit_count()
            if cnt>1: score-=(cnt-1)*10
            if not (bp & PASSED_W[sq]): score+=passed_bonus[r]
            # connected pawn: friendly pawn on adjacent file, same or next rank
            if f>0 and ((wp>>(r*8+f-1))&1 or (r<7 and ((wp>>((r+1)*8+f-1))&1))): score+=6
            elif f<7 and ((wp>>(r*8+f+1))&1 or (r<7 and ((wp>>((r+1)*8+f+1))&1))): score+=6
        b=bp
        while b:
            lsb=b&-b; sq=lsb.bit_length()-1; b^=lsb
            f=sq&7; r=sq>>3
            if not ((f>0 and (bp & FILE_MASK[f-1])) or (f<7 and (bp & FILE_MASK[f+1]))): score-=12
            cnt=(bp & FILE_MASK[f]).bit_count()
            if cnt>1: score-=(cnt-1)*10
            if not (wp & PASSED_B[sq]): score-=passed_bonus[7-r]
            if f>0 and ((bp>>(r*8+f-1))&1 or (r>0 and ((bp>>((r-1)*8+f-1))&1))): score-=6
            elif f<7 and ((bp>>(r*8+f+1))&1 or (r>0 and ((bp>>((r-1)*8+f+1))&1))): score-=6
        if phase>6:
            kbb=bb[5]; ksq=kbb.bit_length()-1 if kbb else -1
            if ksq>=0 and (ksq>>3)==0:
                f=ksq&7
                for nf in (f-1,f,f+1):
                    if 0<=nf<8:
                        score += 10 if wp & (1<<(8+nf)) else -6
            kbb=bb[11]; ksq=kbb.bit_length()-1 if kbb else -1
            if ksq>=0 and (ksq>>3)==7:
                f=ksq&7
                for nf in (f-1,f,f+1):
                    if 0<=nf<8:
                        score -= 10 if bp & (1<<(48+nf)) else -6
        return score if self.white_to_move else -score

    def insufficient_material(self):
        # only kings, or king+minor vs king, or bishops only same color
        if self.bb[0] or self.bb[6] or self.bb[3] or self.bb[9] or self.bb[4] or self.bb[10]:
            return False
        minors=self.bb[1]|self.bb[2]|self.bb[7]|self.bb[8]
        cnt=minors.bit_count()
        if cnt<=1: return True
        if cnt==2 and not (self.bb[1] or self.bb[7]): # only bishops
            # check all bishops same square color
            colors=set()
            bb=self.bb[2]|self.bb[8]
            while bb:
                lsb=bb&-bb; sq=lsb.bit_length()-1; bb^=lsb
                colors.add(((sq>>3)&1) ^ (sq&1))
                if len(colors)>1: return False
            return True
        return False

    def is_repetition(self):
        if len(self.history_hashes)<3: return False
        limit=self.halfmove
        n=len(self.history_hashes)
        idx=n-2
        while idx>=0 and (n-1-idx)<=limit:
            if self.history_hashes[idx]==self.zobrist: return True
            idx-=2
        return False

    # ---------- search ----------
    def check_time(self):
        if self.stop_event.is_set(): raise AbortSearch()
        if self.hard_deadline is not None and time.perf_counter()>=self.hard_deadline: raise AbortSearch()

    def order_moves(self, moves, tt_move, ply=0, prev_move=0):
        scored=[]
        white=self.white_to_move
        hist=self.history[0 if white else 1]
        killers=self.killers[ply] if ply<256 else (0,0)
        for m in moves:
            if m==tt_move:
                s=2000000
            else:
                frm=m&63; to=(m>>6)&63; pr=(m>>12)&7; fl=m>>15
                if fl&2 or self.piece[to]:
                    victim_code=self.piece[to] if not (fl&2) else (7 if white else 1)
                    s=1000000 + 10*PIECE_VALUES[victim_code] - PIECE_VALUES[self.piece[frm]]//10
                    if pr: s+=PIECE_VALUES[PROMO_CODE[0 if white else 1][pr]]
                elif pr:
                    s=900000 + PIECE_VALUES[PROMO_CODE[0 if white else 1][pr]]
                elif m==killers[0]:
                    s=90000
                elif m==killers[1]:
                    s=89999
                elif prev_move and m==self.countermove.get(prev_move,0):
                    s=85000
                else:
                    s=hist[frm][to]
            scored.append((s,m))
        scored.sort(key=lambda x: -x[0])
        return [m for _,m in scored]

    def search(self, depth, alpha, beta, ply, prev_move=0):
        self.nodes+=1
        if self.nodes & 1023 ==0: self.check_time()
        if depth<=0:
            return self.qsearch(alpha,beta,ply)
        if ply>0:
            if self.halfmove>=100: return 0
            if self.insufficient_material(): return 0
            if self.is_repetition(): return 0
        in_check=self.is_in_check(self.white_to_move)
        # TT probe
        tt_move=0
        tt_entry=self.tt.get(self.zobrist)
        if tt_entry is not None:
            tdepth,tflag,tscore,tmove=tt_entry
            if tmove: tt_move=tmove
            if tdepth>=depth and ply>0:
                if tscore> MATE-1000: tscore-=ply
                elif tscore< -MATE+1000: tscore+=ply
                if tflag==0: return tscore
                elif tflag==1 and tscore>=beta: return tscore
                elif tflag==2 and tscore<=alpha: return tscore
        # Null move pruning
        if depth>=3 and not in_check and (beta-alpha>1) and ply>0:
            # require non-pawn material
            if self.white_to_move:
                has_major = (self.bb[1]|self.bb[2]|self.bb[3]|self.bb[4])!=0
            else:
                has_major = (self.bb[7]|self.bb[8]|self.bb[9]|self.bb[10])!=0
            if has_major:
                self.make_null()
                try:
                    r=3 if depth>=6 else 2
                    score=-self.search(depth-1-r, -beta, -beta+1, ply+1)
                finally:
                    self.unmake_null()
                if score>=beta:
                    return beta
        moves=self.generate_legal()
        if not moves:
            if in_check: return -MATE+ply
            else: return 0
        moves=self.order_moves(moves, tt_move, ply, prev_move)
        alpha_orig=alpha
        best_move=0
        best_score=-INF
        static_eval=None
        if depth<=3 and not in_check and alpha> -MATE+1000:
            static_eval=self.evaluate()
        for i,m in enumerate(moves):
            frm=m&63; to=(m>>6)&63; pr=(m>>12)&7; fl=m>>15
            is_capture = bool(fl&2) or self.piece[to]!=0
            # futility pruning
            if static_eval is not None and not is_capture and not pr and static_eval + 150*depth + 50 <= alpha:
                continue
            self.make_move(m)
            try:
                opp_in_check=self.is_in_check(self.white_to_move)
                child_depth=depth if (opp_in_check and ply<64) else depth-1
                is_pv = i==0 or alpha+1<beta
                reduce=0
                if not is_pv and depth>=3 and i>=3 and not opp_in_check and not is_capture and not pr:
                    reduce=1
                    if i>=6: reduce=2
                    if i>=14: reduce=3
                    if reduce>=depth: reduce=depth-1
                if reduce and child_depth-reduce>=0:
                    score=-self.search(child_depth-reduce, -alpha-1, -alpha, ply+1, m)
                    if score>alpha and score<beta:
                        score=-self.search(child_depth, -beta, -alpha, ply+1, m)
                elif i==0:
                    score=-self.search(child_depth, -beta, -alpha, ply+1, m)
                else:
                    score=-self.search(child_depth, -alpha-1, -alpha, ply+1, m)
                    if score>alpha and score<beta:
                        score=-self.search(child_depth, -beta, -alpha, ply+1, m)
            finally:
                self.unmake_move()
            if score>best_score:
                best_score=score; best_move=m
            if score>alpha:
                alpha=score
            if alpha>=beta:
                if not is_capture and not pr and ply<256:
                    if self.killers[ply][0]!=m:
                        self.killers[ply][1]=self.killers[ply][0]
                        self.killers[ply][0]=m
                    self.history[0 if self.white_to_move else 1][frm][to]+= depth*depth
                    if prev_move: self.countermove[prev_move]=m
                break
        # store TT
        if best_move:
            if best_score<=alpha_orig: flag=2
            elif best_score>=beta: flag=1
            else: flag=0
            s_to_store=best_score
            if s_to_store> MATE-1000: s_to_store+=ply
            elif s_to_store< -MATE+1000: s_to_store-=ply
            if len(self.tt)>2000000:
                self.tt.clear()
            old=self.tt.get(self.zobrist)
            if old is None or depth>=old[0]:
                self.tt[self.zobrist]=(depth,flag,s_to_store,best_move)
        return alpha

    def see(self, move):
        frm=move&63; to=(move>>6)&63; pr=(move>>12)&7; fl=move>>15
        if pr: return 0
        white=self.white_to_move
        if fl&2:
            victim_code=7 if white else 1; captured_sq=to-8 if white else to+8
        elif self.piece[to]:
            victim_code=self.piece[to]; captured_sq=to
        else:
            return 0
        attacker_code=self.piece[frm]
        if not attacker_code: return 0
        bbs=self.bb[:]
        occ=self.white_bb|self.black_bb
        bbs[attacker_code-1]&=~(1<<frm)
        bbs[victim_code-1]&=~(1<<captured_sq)
        bbs[attacker_code-1]|=1<<to
        occ=(occ & ~(1<<frm) & ~(1<<captured_sq)) | (1<<to)
        def find_attacker(side_white, occ_local):
            if side_white:
                atk=bbs[0]&PAWN_ATKERS_W[to]
                if atk: return (1, (atk&-atk).bit_length()-1)
                atk=bbs[1]&KNIGHT_MOVES[to]
                if atk: return (2, (atk&-atk).bit_length()-1)
                atk=bbs[2]&self.bishop_attacks(to, occ_local)
                if atk: return (3, (atk&-atk).bit_length()-1)
                atk=bbs[3]&self.rook_attacks(to, occ_local)
                if atk: return (4, (atk&-atk).bit_length()-1)
                atk=bbs[4]&(self.bishop_attacks(to, occ_local)|self.rook_attacks(to, occ_local))
                if atk: return (5, (atk&-atk).bit_length()-1)
                atk=bbs[5]&KING_MOVES[to]
                if atk: return (6, (atk&-atk).bit_length()-1)
            else:
                atk=bbs[6]&PAWN_ATKERS_B[to]
                if atk: return (7, (atk&-atk).bit_length()-1)
                atk=bbs[7]&KNIGHT_MOVES[to]
                if atk: return (8, (atk&-atk).bit_length()-1)
                atk=bbs[8]&self.bishop_attacks(to, occ_local)
                if atk: return (9, (atk&-atk).bit_length()-1)
                atk=bbs[9]&self.rook_attacks(to, occ_local)
                if atk: return (10, (atk&-atk).bit_length()-1)
                atk=bbs[10]&(self.bishop_attacks(to, occ_local)|self.rook_attacks(to, occ_local))
                if atk: return (11, (atk&-atk).bit_length()-1)
                atk=bbs[11]&KING_MOVES[to]
                if atk: return (12, (atk&-atk).bit_length()-1)
            return None
        def exchange(side_white, piece_value_on_sq, occ_local):
            found=find_attacker(side_white, occ_local)
            if not found: return 0
            code, asq=found
            target_code=0
            for c in range(1,13):
                if bbs[c-1]>>to & 1: target_code=c; break
            saved=bbs[:]
            bbs[code-1]&=~(1<<asq)
            if target_code: bbs[target_code-1]&=~(1<<to)
            bbs[code-1]|=1<<to
            net=piece_value_on_sq - exchange(not side_white, PIECE_VALUES[code], occ_local & ~(1<<asq))
            bbs[:]=saved
            return net if net>0 else 0
        return PIECE_VALUES[victim_code] - exchange(not white, PIECE_VALUES[attacker_code], occ)

    def qsearch(self, alpha, beta, ply):
        self.nodes+=1
        if self.nodes & 1023 ==0: self.check_time()
        if ply>0 and self.halfmove>=100: return 0
        in_check=self.is_in_check(self.white_to_move)
        if in_check:
            moves=self.generate_legal()
            if not moves: return -MATE+ply
            moves=self.order_moves(moves,0)
            for m in moves:
                self.make_move(m)
                try:
                    score=-self.qsearch(-beta,-alpha,ply+1)
                finally:
                    self.unmake_move()
                if score>=beta: return beta
                if score>alpha: alpha=score
            return alpha
        stand_pat=self.evaluate()
        if stand_pat>=beta: return beta
        if stand_pat>alpha: alpha=stand_pat
        moves=self.generate_legal(captures_only=True)
        moves=self.order_moves(moves,0)
        for m in moves:
            frm=m&63; to=(m>>6)&63; pr=(m>>12)&7; fl=m>>15
            # delta pruning
            if not pr:
                victim_code=self.piece[to] if not (fl&2) else (7 if self.white_to_move else 1)
                if victim_code and stand_pat + PIECE_VALUES[victim_code] + 120 < alpha:
                    continue
                if victim_code and self.see(m) < -50:
                    continue
            self.make_move(m)
            try:
                score=-self.qsearch(-beta,-alpha,ply+1)
            finally:
                self.unmake_move()
            if score>=beta: return beta
            if score>alpha: alpha=score
        return alpha

    def root_search_depth(self, depth, alpha, beta, first_move):
        moves=self.generate_legal()
        if first_move in moves:
            moves.remove(first_move); moves.insert(0, first_move)
        cur_best=first_move; cur_score=-INF; completed=True
        for i,m in enumerate(moves):
            self.make_move(m)
            try:
                opp_in_check=self.is_in_check(self.white_to_move)
                child_depth=depth if opp_in_check else depth-1
                if i==0:
                    score=-self.search(child_depth, -beta, -alpha, 1, m)
                else:
                    score=-self.search(child_depth, -alpha-1, -alpha, 1, m)
                    if score>alpha and score<beta:
                        score=-self.search(child_depth, -beta, -alpha, 1, m)
            except AbortSearch:
                completed=False
                break
            finally:
                self.unmake_move()
            if score>cur_score:
                cur_score=score; cur_best=m
            if score>alpha: alpha=score
            if alpha>=beta: break
        return cur_best, cur_score, completed

    def iterative_search(self, max_depth):
        self.nodes=0
        self.killers=[[0,0] for _ in range(256)]
        self.history=[[[0]*64 for _ in range(64)] for _ in range(2)]
        self.countermove={}
        self.stop_event.clear()
        legal=self.generate_legal()
        if not legal: return None
        if len(legal)==1: return legal[0]
        best_move=self.order_moves(legal,0)[0]
        prev_score=0
        for depth in range(1, max_depth+1):
            if depth>1 and self.soft_deadline is not None and time.perf_counter()>=self.soft_deadline:
                break
            if depth>=3 and abs(prev_score)<MATE-1000:
                alpha=prev_score-40; beta=prev_score+40
                bm, sc, completed=self.root_search_depth(depth, alpha, beta, best_move)
                if not completed:
                    break
                if sc<=alpha or sc>=beta:
                    # fail low/high: redo with full window
                    bm, sc, completed=self.root_search_depth(depth, -INF, INF, best_move)
                    if not completed:
                        break
            else:
                bm, sc, completed=self.root_search_depth(depth, -INF, INF, best_move)
                if not completed:
                    break
            best_move=bm; prev_score=sc
            if abs(sc)>MATE-1000:
                break
            if self.stop_event.is_set(): break
            if self.hard_deadline is not None and time.perf_counter()>=self.hard_deadline:
                break
        return best_move

    def perft(self, depth):
        if depth==0: return 1
        moves=self.generate_legal()
        if depth==1: return len(moves)
        total=0
        for m in moves:
            self.make_move(m)
            total+=self.perft(depth-1)
            self.unmake_move()
        return total

    # ---------- UCI ----------
    def run_search_thread(self, max_depth):
        try:
            best=self.iterative_search(max_depth)
        except Exception as e:
            print(f"info string search error {e}", flush=True)
            try:
                legal=self.generate_legal()
                best=legal[0] if legal else None
            except Exception:
                best=None
        self.searching=False
        if best is None:
            print("bestmove (none)", flush=True)
        else:
            print(f"bestmove {self.move_to_uci(best)}", flush=True)

    def handle_go(self, tokens):
        # tokens after 'go'
        max_depth=100
        self.hard_deadline=None; self.soft_deadline=None
        movetime=None; wtime=btime=winc=binc=None; movestogo=None; infinite=False
        i=0
        while i<len(tokens):
            t=tokens[i]
            if t=="depth" and i+1<len(tokens): max_depth=int(tokens[i+1]); i+=2
            elif t=="movetime" and i+1<len(tokens): movetime=int(tokens[i+1]); i+=2
            elif t=="wtime" and i+1<len(tokens): wtime=int(tokens[i+1]); i+=2
            elif t=="btime" and i+1<len(tokens): btime=int(tokens[i+1]); i+=2
            elif t=="winc" and i+1<len(tokens): winc=int(tokens[i+1]); i+=2
            elif t=="binc" and i+1<len(tokens): binc=int(tokens[i+1]); i+=2
            elif t=="movestogo" and i+1<len(tokens): movestogo=int(tokens[i+1]); i+=2
            elif t=="infinite": infinite=True; i+=1
            else: i+=1
        now=time.perf_counter()
        if infinite:
            max_depth=100; self.hard_deadline=None; self.soft_deadline=None
        elif movetime is not None:
            hard_ms=max(1, int(movetime*0.95))
            # ensure at least some time if movetime tiny? keep 95%
            self.hard_deadline=now+hard_ms/1000.0
            self.soft_deadline=now+(hard_ms*0.7)/1000.0
        elif wtime is not None or btime is not None:
            time_left = wtime if self.white_to_move else btime
            inc = (winc or 0) if self.white_to_move else (binc or 0)
            if time_left is None: time_left=60000
            if time_left<=1000:
                hard_ms=max(5, int(time_left*0.4))
            else:
                eff = movestogo if (movestogo and movestogo>0) else 40
                budget = time_left/(eff*1.25) + inc*0.6
                hard_ms=int(budget*1.2)
                hard_ms=min(hard_ms, int(time_left*0.40))
                hard_ms=max(hard_ms, 30)
                if hard_ms>20000: hard_ms=20000
            self.hard_deadline=now+hard_ms/1000.0
            self.soft_deadline=now+(hard_ms*0.75)/1000.0
        else:
            # depth only or bare go
            max_depth = max_depth if max_depth!=100 or 'depth' in tokens else 10
            self.hard_deadline=None; self.soft_deadline=None
            if 'depth' not in tokens:
                # bare go: use depth 12 as reasonable? Use 10
                max_depth=10
        self.stop_event.clear()
        self.searching=True
        th=threading.Thread(target=self.run_search_thread, args=(max_depth,), daemon=True)
        self.search_thread=th; th.start()

    def loop(self):
        for line in sys.stdin:
            line=line.strip()
            if not line: continue
            parts=line.split()
            cmd=parts[0]
            if cmd=="uci":
                print("id name Baccala 1.0", flush=True)
                print("id author Baccala", flush=True)
                print("uciok", flush=True)
            elif cmd=="isready":
                print("readyok", flush=True)
            elif cmd=="ucinewgame":
                self.tt.clear()
                self.set_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
            elif cmd=="position":
                # parse
                idx=1
                if idx<len(parts) and parts[idx]=="startpos":
                    self.set_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"); idx+=1
                elif idx<len(parts) and parts[idx]=="fen":
                    fen_parts=parts[idx+1:idx+7]
                    self.set_fen(' '.join(fen_parts)); idx+=7
                else:
                    continue
                if idx<len(parts) and parts[idx]=="moves":
                    for mv_str in parts[idx+1:]:
                        legal=self.generate_legal()
                        found=None
                        for m in legal:
                            if self.move_to_uci(m)==mv_str: found=m; break
                        if found is None: break
                        self.make_move(found)
            elif cmd=="go":
                if self.searching:
                    self.stop_event.set()
                    if self.search_thread: self.search_thread.join(timeout=2)
                self.handle_go(parts[1:])
            elif cmd=="stop":
                self.stop_event.set()
            elif cmd=="quit":
                self.stop_event.set()
                if self.search_thread: self.search_thread.join(timeout=2)
                break
            elif cmd=="perft":
                if len(parts)>=2:
                    d=int(parts[1]); t0=time.time(); nodes=self.perft(d); print(f"Nodes: {nodes} Time: {time.time()-t0:.3f}s", flush=True)
            elif cmd=="eval":
                print(f"eval {self.evaluate()}", flush=True)
            else:
                pass

if __name__=="__main__":
    Engine().loop()
