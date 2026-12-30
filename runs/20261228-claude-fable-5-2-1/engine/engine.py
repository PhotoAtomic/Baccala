#!/usr/bin/env python3
import sys, os, time, random, threading, queue

sys.setrecursionlimit(10000)
MATE = 30000
INF = 32000
VAL = [0, 100, 320, 330, 500, 900, 0, 0, 0, 100, 320, 330, 500, 900, 0]
PH = [0, 0, 1, 1, 2, 4, 0, 0, 0, 0, 1, 1, 2, 4, 0]
MGV = [0, 100, 320, 330, 500, 900, 0]
EGV = [0, 115, 310, 330, 520, 950, 0]
T_P = [0,0,0,0,0,0,0,0, 50,50,50,50,50,50,50,50, 10,10,20,30,30,20,10,10, 5,5,10,25,25,10,5,5,
       0,0,0,20,20,0,0,0, 5,-5,-10,0,0,-10,-5,5, 5,10,10,-20,-20,10,10,5, 0,0,0,0,0,0,0,0]
T_N = [-50,-40,-30,-30,-30,-30,-40,-50, -40,-20,0,0,0,0,-20,-40, -30,0,10,15,15,10,0,-30,
       -30,5,15,20,20,15,5,-30, -30,0,15,20,20,15,0,-30, -30,5,10,15,15,10,5,-30,
       -40,-20,0,5,5,0,-20,-40, -50,-40,-30,-30,-30,-30,-40,-50]
T_B = [-20,-10,-10,-10,-10,-10,-10,-20, -10,0,0,0,0,0,0,-10, -10,0,5,10,10,5,0,-10,
       -10,5,5,10,10,5,5,-10, -10,0,10,10,10,10,0,-10, -10,10,10,10,10,10,10,-10,
       -10,5,0,0,0,0,5,-10, -20,-10,-10,-10,-10,-10,-10,-20]
T_R = [0,0,0,0,0,0,0,0, 5,10,10,10,10,10,10,5, -5,0,0,0,0,0,0,-5, -5,0,0,0,0,0,0,-5,
       -5,0,0,0,0,0,0,-5, -5,0,0,0,0,0,0,-5, -5,0,0,0,0,0,0,-5, 0,0,0,5,5,0,0,0]
T_Q = [-20,-10,-10,-5,-5,-10,-10,-20, -10,0,0,0,0,0,0,-10, -10,0,5,5,5,5,0,-10,
       -5,0,5,5,5,5,0,-5, 0,0,5,5,5,5,0,-5, -10,5,5,5,5,5,0,-10,
       -10,0,5,0,0,0,0,-10, -20,-10,-10,-5,-5,-10,-10,-20]
T_K = [-30,-40,-40,-50,-50,-40,-40,-30, -30,-40,-40,-50,-50,-40,-40,-30,
       -30,-40,-40,-50,-50,-40,-40,-30, -30,-40,-40,-50,-50,-40,-40,-30,
       -20,-30,-30,-40,-40,-30,-30,-20, -10,-20,-20,-20,-20,-20,-20,-10,
       20,20,0,0,0,0,20,20, 20,30,10,0,0,10,30,20]
T_KE = [-50,-40,-30,-20,-20,-30,-40,-50, -30,-20,-10,0,0,-10,-20,-30, -30,-10,20,30,30,20,-10,-30,
        -30,-10,30,40,40,30,-10,-30, -30,-10,30,40,40,30,-10,-30, -30,-10,20,30,30,20,-10,-30,
        -30,-30,0,0,0,0,-30,-30, -50,-30,-30,-30,-30,-30,-30,-50]
PRK = [0, 0, 5, 15, 30, 55, 90, 0]
PMG = [0, 0, 5, 10, 20, 40, 60, 0]
PEG = [0, 5, 10, 25, 45, 80, 120, 0]
PTRANS = bytes([i if i in (1, 9) else 0 for i in range(256)])
T_PE = [PRK[7 - (i >> 3)] for i in range(64)]
MGT = [None, T_P, T_N, T_B, T_R, T_Q, T_K]
EGT = [None, T_PE, T_N, T_B, T_R, T_Q, T_KE]
MG = [[0] * 64 for _ in range(15)]
EG = [[0] * 64 for _ in range(15)]
for _pt in range(1, 7):
    for _sq in range(64):
        MG[_pt][_sq] = MGV[_pt] + MGT[_pt][_sq ^ 56]
        EG[_pt][_sq] = EGV[_pt] + EGT[_pt][_sq ^ 56]
        MG[_pt + 8][_sq] = -(MGV[_pt] + MGT[_pt][_sq])
        EG[_pt + 8][_sq] = -(EGV[_pt] + EGT[_pt][_sq])

_rng = random.Random(20240601)
ZP = [[_rng.getrandbits(64) for _ in range(64)] for _ in range(15)]
ZC = [_rng.getrandbits(64) for _ in range(16)]
ZE = [_rng.getrandbits(64) for _ in range(64)]
ZS = _rng.getrandbits(64)

NM = [[] for _ in range(64)]
KM = [[] for _ in range(64)]
RR = [[] for _ in range(64)]
BR = [[] for _ in range(64)]
PCAP = [[[] for _ in range(64)] for _ in range(2)]
for _sq in range(64):
    _f, _r = _sq & 7, _sq >> 3
    for _df, _dr in ((1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)):
        if 0 <= _f + _df < 8 and 0 <= _r + _dr < 8:
            NM[_sq].append(_f + _df + 8 * (_r + _dr))
    for _df in (-1, 0, 1):
        for _dr in (-1, 0, 1):
            if (_df or _dr) and 0 <= _f + _df < 8 and 0 <= _r + _dr < 8:
                KM[_sq].append(_f + _df + 8 * (_r + _dr))
    for _dirs, _tab in ((((1, 0), (-1, 0), (0, 1), (0, -1)), RR), (((1, 1), (1, -1), (-1, 1), (-1, -1)), BR)):
        for _df, _dr in _dirs:
            _ray = []
            _x, _y = _f + _df, _r + _dr
            while 0 <= _x < 8 and 0 <= _y < 8:
                _ray.append(_x + 8 * _y)
                _x += _df
                _y += _dr
            if _ray:
                _tab[_sq].append(_ray)
    for _df in (-1, 1):
        if 0 <= _f + _df < 8:
            if _r < 7:
                PCAP[0][_sq].append(_f + _df + 8 * (_r + 1))
            if _r > 0:
                PCAP[1][_sq].append(_f + _df + 8 * (_r - 1))
CMASK = [15] * 64
CMASK[4] = 12; CMASK[7] = 14; CMASK[0] = 13
CMASK[60] = 3; CMASK[63] = 11; CMASK[56] = 7
PCH = {'P': 1, 'N': 2, 'B': 3, 'R': 4, 'Q': 5, 'K': 6, 'p': 9, 'n': 10, 'b': 11, 'r': 12, 'q': 13, 'k': 14}
import math
LMR = [[0] * 64 for _ in range(64)]
for _d in range(1, 64):
    for _n in range(1, 64):
        LMR[_d][_n] = int(0.5 + math.log(_d) * math.log(_n) / 2.2)
AL = [[False] * 64 for _ in range(64)]
for _k in range(64):
    for _ray in RR[_k] + BR[_k]:
        for _t in _ray:
            AL[_k][_t] = True
START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'


def m2s(m):
    fr = m & 63; to = (m >> 6) & 63; pr = m >> 12
    s = 'abcdefgh'[fr & 7] + str((fr >> 3) + 1) + 'abcdefgh'[to & 7] + str((to >> 3) + 1)
    if pr:
        s += 'xxnbrq'[pr]
    return s


def s2m(s):
    fr = (ord(s[0]) - 97) + 8 * (ord(s[1]) - 49)
    to = (ord(s[2]) - 97) + 8 * (ord(s[3]) - 49)
    pr = 0
    if len(s) > 4:
        pr = {'n': 2, 'b': 3, 'r': 4, 'q': 5}.get(s[4].lower(), 5)
    return fr | (to << 6) | (pr << 12)


class Timeout(Exception):
    pass


class Pos:
    def __init__(self):
        self.set_fen(START)

    def set_fen(self, fen):
        parts = fen.split()
        self.b = b = [0] * 64
        self.mg = self.eg = self.phase = 0
        self.king = [4, 60]
        self.stack = []
        self.hist = []
        h = 0
        sq = 56
        for ch in parts[0]:
            if ch == '/':
                sq -= 16
            elif ch.isdigit():
                sq += int(ch)
            elif ch in PCH:
                p = PCH[ch]
                b[sq] = p
                h ^= ZP[p][sq]
                self.mg += MG[p][sq]; self.eg += EG[p][sq]; self.phase += PH[p]
                if p & 7 == 6:
                    self.king[p >> 3] = sq
                sq += 1
        self.side = 1 if (len(parts) > 1 and parts[1] == 'b') else 0
        c = 0
        cs = parts[2] if len(parts) > 2 else '-'
        if 'K' in cs and b[4] == 6 and b[7] == 4: c |= 1
        if 'Q' in cs and b[4] == 6 and b[0] == 4: c |= 2
        if 'k' in cs and b[60] == 14 and b[63] == 12: c |= 4
        if 'q' in cs and b[60] == 14 and b[56] == 12: c |= 8
        self.castle = c
        self.ep = -1
        if len(parts) > 3 and parts[3] != '-' and len(parts[3]) == 2:
            e = (ord(parts[3][0]) - 97) + 8 * (ord(parts[3][1]) - 49)
            if 0 <= e < 64:
                own = (self.side << 3) | 1
                for t in PCAP[self.side ^ 1][e]:
                    if b[t] == own:
                        self.ep = e
        self.half = 0
        if len(parts) > 4:
            try:
                self.half = int(parts[4])
            except ValueError:
                pass
        h ^= ZC[c]
        if self.ep >= 0: h ^= ZE[self.ep]
        if self.side: h ^= ZS
        self.h = h

    def attacked(self, sq, by):
        b = self.b
        o = by << 3
        n = o + 2
        for t in NM[sq]:
            if b[t] == n: return True
        n = o + 1
        for t in PCAP[by ^ 1][sq]:
            if b[t] == n: return True
        n = o + 6
        for t in KM[sq]:
            if b[t] == n: return True
        q = o + 5
        n = o + 4
        for ray in RR[sq]:
            for t in ray:
                p = b[t]
                if p:
                    if p == n or p == q: return True
                    break
        n = o + 3
        for ray in BR[sq]:
            for t in ray:
                p = b[t]
                if p:
                    if p == n or p == q: return True
                    break
        return False

    def gen(self, caps=False):
        b = self.b; side = self.side; ep = self.ep
        moves = []
        add = moves.append
        for fr in range(64):
            p = b[fr]
            if not p or (p >> 3) != side:
                continue
            pt = p & 7
            if pt == 1:
                d = -8 if side else 8
                to = fr + d
                prom = to >= 56 or to < 8
                if not b[to]:
                    if prom:
                        add(fr | (to << 6) | 20480)
                        if not caps:
                            add(fr | (to << 6) | 8192); add(fr | (to << 6) | 16384); add(fr | (to << 6) | 12288)
                    elif not caps:
                        add(fr | (to << 6))
                        if (fr >> 3) == (6 if side else 1) and not b[to + d]:
                            add(fr | ((to + d) << 6))
                for to in PCAP[side][fr]:
                    c = b[to]
                    if (c and (c >> 3) != side) or to == ep:
                        if prom:
                            add(fr | (to << 6) | 20480); add(fr | (to << 6) | 8192)
                            add(fr | (to << 6) | 16384); add(fr | (to << 6) | 12288)
                        else:
                            add(fr | (to << 6))
            elif pt == 2 or pt == 6:
                for to in (NM[fr] if pt == 2 else KM[fr]):
                    c = b[to]
                    if not c:
                        if not caps: add(fr | (to << 6))
                    elif (c >> 3) != side:
                        add(fr | (to << 6))
                if pt == 6 and not caps and self.castle:
                    cr = self.castle
                    if side == 0 and fr == 4:
                        if cr & 1 and not b[5] and not b[6] and b[7] == 4:
                            if not self.attacked(4, 1) and not self.attacked(5, 1): add(4 | (6 << 6))
                        if cr & 2 and not b[3] and not b[2] and not b[1] and b[0] == 4:
                            if not self.attacked(4, 1) and not self.attacked(3, 1): add(4 | (2 << 6))
                    elif side == 1 and fr == 60:
                        if cr & 4 and not b[61] and not b[62] and b[63] == 12:
                            if not self.attacked(60, 0) and not self.attacked(61, 0): add(60 | (62 << 6))
                        if cr & 8 and not b[59] and not b[58] and not b[57] and b[56] == 12:
                            if not self.attacked(60, 0) and not self.attacked(59, 0): add(60 | (58 << 6))
            else:
                if pt == 3: rays = BR[fr]
                elif pt == 4: rays = RR[fr]
                else: rays = BR[fr] + RR[fr]
                for ray in rays:
                    for to in ray:
                        c = b[to]
                        if not c:
                            if not caps: add(fr | (to << 6))
                        else:
                            if (c >> 3) != side: add(fr | (to << 6))
                            break
        return moves

    def make(self, m):
        b = self.b
        fr = m & 63; to = (m >> 6) & 63; promo = m >> 12
        p = b[fr]; cap = b[to]
        oep = self.ep
        h = self.h
        self.stack.append((m, cap, self.castle, oep, self.half, h, self.mg, self.eg, self.phase))
        self.hist.append(h)
        h ^= ZP[p][fr] ^ ZC[self.castle]
        if oep >= 0: h ^= ZE[oep]
        mg = self.mg - MG[p][fr]; eg = self.eg - EG[p][fr]
        self.half += 1
        if cap:
            h ^= ZP[cap][to]; mg -= MG[cap][to]; eg -= EG[cap][to]
            self.phase -= PH[cap]; self.half = 0
        b[fr] = 0
        ep = -1
        pt = p & 7
        if pt == 1:
            self.half = 0
            if to == oep:
                csq = to - 8 if p == 1 else to + 8
                c = b[csq]; b[csq] = 0
                h ^= ZP[c][csq]; mg -= MG[c][csq]; eg -= EG[c][csq]
            elif to - fr == 16 or fr - to == 16:
                e = (fr + to) >> 1
                enemy = 9 if p == 1 else 1
                for t in PCAP[p >> 3][e]:
                    if b[t] == enemy: ep = e
            if promo:
                p = promo | (p & 8)
                self.phase += PH[p]
        elif pt == 6:
            self.king[p >> 3] = to
            d = to - fr
            if d == 2:
                r = b[to + 1]; b[to + 1] = 0; b[to - 1] = r
                h ^= ZP[r][to + 1] ^ ZP[r][to - 1]
                mg += MG[r][to - 1] - MG[r][to + 1]; eg += EG[r][to - 1] - EG[r][to + 1]
            elif d == -2:
                r = b[to - 2]; b[to - 2] = 0; b[to + 1] = r
                h ^= ZP[r][to - 2] ^ ZP[r][to + 1]
                mg += MG[r][to + 1] - MG[r][to - 2]; eg += EG[r][to + 1] - EG[r][to - 2]
        b[to] = p
        h ^= ZP[p][to]; mg += MG[p][to]; eg += EG[p][to]
        self.castle &= CMASK[fr] & CMASK[to]
        h ^= ZC[self.castle] ^ ZS
        if ep >= 0: h ^= ZE[ep]
        self.ep = ep
        self.side ^= 1
        self.h = h; self.mg = mg; self.eg = eg

    def unmake(self):
        m, cap, self.castle, self.ep, self.half, self.h, self.mg, self.eg, self.phase = self.stack.pop()
        self.hist.pop()
        b = self.b
        fr = m & 63; to = (m >> 6) & 63
        self.side ^= 1
        p = b[to]
        if m >> 12: p = 1 | (p & 8)
        b[fr] = p; b[to] = cap
        pt = p & 7
        if pt == 1:
            if to == self.ep:
                if p == 1: b[to - 8] = 9
                else: b[to + 8] = 1
        elif pt == 6:
            self.king[p >> 3] = fr
            d = to - fr
            if d == 2:
                b[to + 1] = b[to - 1]; b[to - 1] = 0
            elif d == -2:
                b[to - 2] = b[to + 1]; b[to + 1] = 0

    def legal_moves(self):
        res = []
        side = self.side
        for m in self.gen():
            self.make(m)
            if not self.attacked(self.king[side], side ^ 1):
                res.append(m)
            self.unmake()
        return res

    def perft(self, d):
        if d == 0: return 1
        n = 0
        side = self.side
        for m in self.gen():
            self.make(m)
            if not self.attacked(self.king[side], side ^ 1):
                n += self.perft(d - 1)
            self.unmake()
        return n


class Engine:
    def __init__(self, q):
        self.pos = Pos()
        self.q = q
        self.pending = []
        self.tt = {}
        self.ec = {}
        self.last_pos = ['position', 'startpos']
        self.pc = {}
        self.quit = False
        self.nodes = 0
        self.hard = 0
        self.t0 = 0
        self.killers = [[0, 0] for _ in range(130)]
        self.hh = [[0] * 4096, [0] * 4096]

    def check_time(self):
        if self.hard and time.time() - self.t0 > self.hard:
            raise Timeout()
        q = self.q
        while not q.empty():
            try:
                line = q.get_nowait()
            except queue.Empty:
                break
            if line == 'stop':
                raise Timeout()
            if line == 'quit':
                self.quit = True
                raise Timeout()
            if line == 'isready':
                print('readyok', flush=True)
            else:
                self.pending.append(line)

    def evaluate(self, lo=-INF, hi=INF):
        p = self.pos
        h = p.h
        ec = self.ec
        c = ec.get(h)
        if c is not None:
            return c
        ph = p.phase
        if ph > 24: ph = 24
        s = (p.mg * ph + p.eg * (24 - ph)) // 24
        if p.side: s = -s
        if s < lo or s > hi:
            return s + 10
        b = p.b
        bs = bytes(b)
        pk = bs.translate(PTRANS)
        pe = self.pc.get(pk)
        if pe is None:
            wmin = [8] * 10; wmax = [-1] * 10; bmin = [8] * 10; bmax = [-1] * 10
            wc = [0] * 10; bc = [0] * 10
            mgx = egx = 0
            sq = pk.find(1)
            while sq >= 0:
                f = (sq & 7) + 1; r = sq >> 3
                wc[f] += 1
                if r < wmin[f]: wmin[f] = r
                if r > wmax[f]: wmax[f] = r
                sq = pk.find(1, sq + 1)
            sq = pk.find(9)
            while sq >= 0:
                f = (sq & 7) + 1; r = sq >> 3
                bc[f] += 1
                if r < bmin[f]: bmin[f] = r
                if r > bmax[f]: bmax[f] = r
                sq = pk.find(9, sq + 1)
            for f in range(1, 9):
                n = wc[f]
                if n:
                    if n > 1: mgx -= 10; egx -= 20
                    if not wc[f - 1] and not wc[f + 1]: mgx -= 10; egx -= 12
                    r = wmax[f]
                    if bmax[f - 1] <= r and bmax[f] <= r and bmax[f + 1] <= r:
                        mgx += PMG[r]; egx += PEG[r]
                n = bc[f]
                if n:
                    if n > 1: mgx += 10; egx += 20
                    if not bc[f - 1] and not bc[f + 1]: mgx += 10; egx += 12
                    r = bmin[f]
                    if wmin[f - 1] >= r and wmin[f] >= r and wmin[f + 1] >= r:
                        mgx -= PMG[7 - r]; egx -= PEG[7 - r]
            if len(self.pc) > 60000: self.pc.clear()
            self.pc[pk] = (mgx, egx, wc, bc, wmin, bmax)
        else:
            mgx, egx, wc, bc, wmin, bmax = pe
        if bs.count(3) >= 2: mgx += 30; egx += 40
        if bs.count(11) >= 2: mgx -= 30; egx -= 40
        sq = bs.find(4)
        while sq >= 0:
            f = (sq & 7) + 1
            if not wc[f]: mgx += 10 if bc[f] else 22
            sq = bs.find(4, sq + 1)
        sq = bs.find(12)
        while sq >= 0:
            f = (sq & 7) + 1
            if not bc[f]: mgx -= 10 if wc[f] else 22
            sq = bs.find(12, sq + 1)
        wk, bk = p.king
        kf = (wk & 7) + 1; kr = wk >> 3
        if kr <= 1 and (kf <= 3 or kf >= 6):
            for f in (kf - 1, kf, kf + 1):
                if 1 <= f <= 8:
                    if not wc[f]: mgx -= 18 if bc[f] else 28
                    elif wmin[f] > kr + 2: mgx -= 8
        kf = (bk & 7) + 1; kr = bk >> 3
        if kr >= 6 and (kf <= 3 or kf >= 6):
            for f in (kf - 1, kf, kf + 1):
                if 1 <= f <= 8:
                    if not bc[f]: mgx += 18 if wc[f] else 28
                    elif bmax[f] < kr - 2: mgx += 8
        ph = p.phase
        if ph > 24: ph = 24
        s = ((p.mg + mgx) * ph + (p.eg + egx) * (24 - ph)) // 24
        if ph <= 8 and (s > 300 or s < -300):
            d = max(abs((wk & 7) - (bk & 7)), abs((wk >> 3) - (bk >> 3)))
            if s > 0: s += (7 - d) * 8
            else: s -= (7 - d) * 8
        if ph <= 2 and s:
            if s > 0:
                if not pk.count(1) and not bs.count(4) and not bs.count(5): s //= 16
            else:
                if not pk.count(9) and not bs.count(12) and not bs.count(13): s = -((-s) // 16)
        s = (-s if p.side else s) + 10
        if len(ec) > 400000: ec.clear()
        ec[h] = s
        return s

    def qs(self, alpha, beta, ply):
        self.nodes += 1
        if not self.nodes & 1023:
            self.check_time()
        pos = self.pos
        ev = self.evaluate(alpha - 300, beta + 300)
        if ev >= beta: return ev
        if ev > alpha: alpha = ev
        if ply > 90: return ev
        b = pos.b
        side = pos.side
        ep_ = 1 if side else 9
        sc = []
        for m in pos.gen(True):
            c = b[(m >> 6) & 63]
            if not m >> 12 and c:
                if ev + VAL[c] + 200 < alpha:
                    continue
                a = b[m & 63]
                if VAL[a] > VAL[c] + 50 and (a & 7) != 6:
                    bad = False
                    for t in PCAP[side][(m >> 6) & 63]:
                        if b[t] == ep_: bad = True
                    if bad: continue
            sc.append((VAL[c] * 16 - VAL[b[m & 63]] + (m >> 12), m))
        sc.sort(reverse=True)
        best = ev
        for _, m in sc:
            pos.make(m)
            if pos.attacked(pos.king[side], side ^ 1):
                pos.unmake()
                continue
            s = -self.qs(-beta, -alpha, ply + 1)
            pos.unmake()
            if s > best:
                best = s
                if s > alpha:
                    alpha = s
                    if s >= beta: break
        return best

    def search(self, depth, alpha, beta, ply, can_null):
        pos = self.pos
        h = pos.h
        hist = pos.hist
        if pos.half >= 100: return 0
        n = len(hist)
        i = n - 2
        lim = n - pos.half
        if lim < 0: lim = 0
        while i >= lim:
            if hist[i] == h: return 0
            i -= 2
        side = pos.side
        incheck = pos.attacked(pos.king[side], side ^ 1)
        if incheck: depth += 1
        if depth <= 0:
            return self.qs(alpha, beta, ply)
        self.nodes += 1
        if not self.nodes & 1023:
            self.check_time()
        if ply > 90: return self.evaluate()
        pv = beta - alpha > 1
        ttm = 0
        e = self.tt.get(h)
        if e:
            ed, ef, es, ttm = e
            if ed >= depth and not pv:
                if es > MATE - 1000: es -= ply
                elif es < -MATE + 1000: es += ply
                if ef == 0: return es
                if ef == 1 and es >= beta: return es
                if ef == 2 and es <= alpha: return es
        ev = 0
        if not incheck and not pv:
            ev = self.evaluate(alpha - 700, beta + 700)
            if depth <= 5 and ev - 100 * depth >= beta and beta > -MATE + 1000:
                return ev
            if can_null and depth >= 3 and ev >= beta and pos.phase >= 4:
                oep = pos.ep
                hist.append(h)
                pos.h = h ^ ZS ^ (ZE[oep] if oep >= 0 else 0)
                pos.ep = -1
                pos.side ^= 1
                s = -self.search(depth - 3 - depth // 4, -beta, -beta + 1, ply + 1, False)
                pos.side ^= 1
                pos.ep = oep
                pos.h = h
                hist.pop()
                if s >= beta:
                    return beta if s > MATE - 1000 else s
        if depth >= 4 and not ttm:
            depth -= 1
        b = pos.b
        hh = self.hh[side]
        al = AL[pos.king[side]]
        ep0 = pos.ep
        legal = 0
        best = -INF
        bestm = 0
        flag = 2
        cut = False
        prune = (not pv) and (not incheck) and depth <= 4
        lmp = 5 + 3 * depth * depth
        fut = ev + 110 * depth + 50
        qlist = []
        for phase in (0, 1):
            if phase == 0:
                if not ttm: continue
                sc = [(0, ttm)]
            else:
                k1, k2 = self.killers[ply]
                sc = []
                for m in pos.gen():
                    if m == ttm: continue
                    c = b[(m >> 6) & 63]
                    if c: s = 1000000 + VAL[c] * 16 - VAL[b[m & 63]]
                    elif m >> 12: s = 900000 + (m >> 12)
                    elif m == k1: s = 800000
                    elif m == k2: s = 790000
                    else: s = hh[m & 4095]
                    sc.append((s, m))
                sc.sort(reverse=True)
            for _, m in sc:
                fr = m & 63
                to = (m >> 6) & 63
                quiet = not b[to] and not m >> 12
                need = incheck or al[fr] or fr == pos.king[side] or to == ep0
                pos.make(m)
                if need and pos.attacked(pos.king[side], side ^ 1):
                    pos.unmake()
                    continue
                legal += 1
                if prune and quiet and legal > 1 and best > -MATE + 1000 and (legal > lmp or fut <= alpha):
                    if not pos.attacked(pos.king[side ^ 1], side):
                        pos.unmake()
                        continue
                if legal == 1:
                    s = -self.search(depth - 1, -beta, -alpha, ply + 1, True)
                else:
                    r = 0
                    if depth >= 3 and legal > 3 and quiet and not incheck:
                        r = LMR[depth if depth < 63 else 63][legal if legal < 63 else 63]
                        if pv and r > 1: r -= 1
                        if r > depth - 2: r = depth - 2
                    s = -self.search(depth - 1 - r, -alpha - 1, -alpha, ply + 1, True)
                    if s > alpha and (r or pv):
                        s = -self.search(depth - 1, -beta, -alpha, ply + 1, True)
                pos.unmake()
                if quiet: qlist.append(m)
                if s > best:
                    best = s
                    bestm = m
                    if s > alpha:
                        alpha = s
                        flag = 0
                        if s >= beta:
                            flag = 1
                            cut = True
                            if quiet:
                                ks = self.killers[ply]
                                if ks[0] != m:
                                    ks[1] = ks[0]; ks[0] = m
                                if hh[m & 4095] < 700000:
                                    hh[m & 4095] += depth * depth
                                for qm in qlist:
                                    if qm != m and hh[qm & 4095] > -700000:
                                        hh[qm & 4095] -= depth * depth
                            break
            if cut: break
        if legal == 0:
            return -MATE + ply if incheck else 0
        st = best
        if best > MATE - 1000: st = best + ply
        elif best < -MATE + 1000: st = best - ply
        self.tt[h] = (depth, flag, st, bestm)
        return best

    def think(self, maxdepth, soft, hard):
        pos = self.pos
        self.t0 = time.time()
        self.hard = hard
        self.nodes = 0
        self.cur_depth = 1
        if len(self.tt) > 500000:
            self.tt.clear()
        self.killers = [[0, 0] for _ in range(130)]
        self.hh = [[0] * 4096, [0] * 4096]
        moves = pos.legal_moves()
        if not moves:
            return '0000'
        # initial ordering: captures first
        b = pos.b
        moves.sort(key=lambda m: VAL[b[(m >> 6) & 63]] * 16 - VAL[b[m & 63]] if b[(m >> 6) & 63] else -1, reverse=True)
        best = moves[0]
        if len(moves) == 1 and hard:
            return m2s(best)
        snap = (pos.b[:], pos.side, pos.castle, pos.ep, pos.half, pos.h, pos.mg, pos.eg, pos.phase,
                pos.king[:], len(pos.stack), len(pos.hist))
        try:
            score = 0
            for depth in range(1, maxdepth + 1):
                self.cur_depth = depth
                if depth < 4:
                    lo, hi = -INF, INF
                else:
                    lo, hi = score - 40, score + 40
                while True:
                    alpha = lo
                    for i, m in enumerate(moves):
                        pos.make(m)
                        if i == 0:
                            s = -self.search(depth - 1, -hi, -alpha, 1, True)
                        else:
                            s = -self.search(depth - 1, -alpha - 1, -alpha, 1, True)
                            if s > alpha:
                                s = -self.search(depth - 1, -hi, -alpha, 1, True)
                        pos.unmake()
                        if s > alpha:
                            alpha = s
                            best = m
                            if s >= hi: break
                    moves.remove(best)
                    moves.insert(0, best)
                    if alpha <= lo and lo > -INF:
                        lo = -INF
                        continue
                    if alpha >= hi and hi < INF:
                        hi = INF
                        continue
                    break
                drop = depth >= 5 and alpha < score - 30
                score = alpha
                el = time.time() - self.t0
                print('info depth %d score cp %d nodes %d time %d pv %s' % (depth, alpha, self.nodes, int(el * 1000), m2s(best)), flush=True)
                if hard:
                    if el > soft * (1.0 if drop else 0.5): break
                    if abs(alpha) > MATE - 100 and depth >= 4: break
        except Timeout:
            pos.b[:] = snap[0]
            pos.side, pos.castle, pos.ep, pos.half, pos.h, pos.mg, pos.eg, pos.phase = snap[1:9]
            pos.king[:] = snap[9]
            del pos.stack[snap[10]:]
            del pos.hist[snap[11]:]
            print('info depth %d pv %s' % (self.cur_depth, m2s(best)), flush=True)
        return m2s(best)

    def set_position(self, toks):
        pos = self.pos
        self.last_pos = toks
        i = 1
        if i < len(toks) and toks[i] == 'startpos':
            pos.set_fen(START)
            i += 1
        elif i < len(toks) and toks[i] == 'fen':
            j = i + 1
            f = []
            while j < len(toks) and toks[j] != 'moves':
                f.append(toks[j]); j += 1
            pos.set_fen(' '.join(f))
            i = j
        if i < len(toks) and toks[i] == 'moves':
            for s in toks[i + 1:]:
                if len(s) >= 4:
                    pos.make(s2m(s))
        pos.stack = []

    def go(self, toks):
        pos = self.pos
        vals = {}
        i = 1
        inf = False
        while i < len(toks):
            t = toks[i]
            if t == 'infinite':
                inf = True
            elif t in ('wtime', 'btime', 'winc', 'binc', 'movestogo', 'movetime', 'depth') and i + 1 < len(toks):
                try:
                    vals[t] = int(toks[i + 1])
                except ValueError:
                    pass
                i += 1
            i += 1
        maxdepth = 64
        soft = hard = 0
        if 'depth' in vals:
            maxdepth = max(1, min(64, vals['depth']))
        if 'movetime' in vals:
            hard = max(0.01, vals['movetime'] / 1000.0 - 0.05)
            soft = hard * 4
        elif not inf and (('wtime' in vals) or ('btime' in vals)):
            rem = vals.get('btime' if pos.side else 'wtime', 1000) / 1000.0
            inc = vals.get('binc' if pos.side else 'winc', 0) / 1000.0
            mtg = vals.get('movestogo', 0)
            if mtg > 0:
                soft = rem / (mtg + 2) + inc * 0.7
            else:
                soft = rem / 26.0 + inc * 0.8
            hard = min(soft * 3, rem / 6.0 + inc * 0.5)
            hard = min(hard, rem * 0.5, max(0.02, rem - 0.3))
            if hard < 0.02: hard = 0.02
            if soft > hard: soft = hard
        elif not inf and 'depth' not in vals:
            hard = 2.0; soft = 4.0
        try:
            bm = self.think(maxdepth, soft, hard)
        except Exception as ex:
            bm = None
            try:
                sys.stderr.write('ENGINE-EXC %r\n' % (ex,))
            except Exception:
                pass
        if not bm:
            try:
                self.set_position(self.last_pos)
                lm = self.pos.legal_moves()
                bm = m2s(lm[0]) if lm else '0000'
            except Exception:
                bm = '0000'
        print('bestmove ' + bm, flush=True)


def main():
    q = queue.Queue()

    def reader():
        try:
            for line in sys.stdin:
                q.put(line.strip())
        except Exception:
            pass
        q.put('quit')

    threading.Thread(target=reader, daemon=True).start()
    eng = Engine(q)
    while not eng.quit:
        line = eng.pending.pop(0) if eng.pending else q.get()
        toks = line.split()
        if not toks:
            continue
        c = toks[0]
        try:
            if c == 'uci':
                print('id name Baccala-Py\nid author assistant\nuciok', flush=True)
            elif c == 'isready':
                print('readyok', flush=True)
            elif c == 'ucinewgame':
                eng.tt.clear()
            elif c == 'position':
                eng.set_position(toks)
            elif c == 'go':
                eng.go(toks)
            elif c == 'perft':
                t = time.time()
                print(eng.pos.perft(int(toks[1])), round(time.time() - t, 2), flush=True)
            elif c == 'quit':
                break
        except Timeout:
            pass
    sys.stdout.flush()
    os._exit(0)


if __name__ == '__main__':
    main()
