#!/usr/bin/env python3
"""Baccala: a single-file UCI chess engine, Python standard library only.

A position is one flat list (copied on every move, so there is no unmake):
  0..63   piece on square (a1=0): white 1..6 = PNBRQK, black 9..14, 0 empty
  64 / 72 white / black occupancy;  64+piece = bitboard of that piece
  71 hash key, 79 packed score (eg<<16 + mg, white view), 80 side (0/8),
  81 castling rights, 82 en passant square (0 none), 83 halfmove clock, 84 phase
Moves are ints: from | to<<6 | promotion<<12.
"""
import sys, time, random, gc, threading, queue
from math import log

MATE = 30000
MATEB = 29000
INF = 32000
FULL = (1 << 64) - 1
BIT = [1 << i for i in range(64)]
FA = 0x0101010101010101
FH = FA << 7
NFA = FULL ^ FA
NFH = FULL ^ FH
R1 = 0xFF
R3 = 0xFF << 16
R6 = 0xFF << 40
R8 = 0xFF << 56
NPR = FULL ^ R1 ^ R8


class Bits(dict):
    def __missing__(self, b):
        r = []
        x = b
        while x:
            l = x & -x
            r.append(l.bit_length() - 1)
            x ^= l
        self[b] = r = tuple(r)
        return r


BITS = Bits()


def _ray(sq, dirs, occ):
    r = 0
    f0, r0 = sq & 7, sq >> 3
    for df, dr in dirs:
        f, k = f0 + df, r0 + dr
        while 0 <= f < 8 and 0 <= k < 8:
            b = 1 << (k * 8 + f)
            r |= b
            if occ & b:
                break
            f += df
            k += dr
    return r


BD = ((1, 1), (1, -1), (-1, 1), (-1, -1))
RD = ((1, 0), (-1, 0), (0, 1), (0, -1))


class Slide(dict):
    __slots__ = ('sq', 'dirs')

    def __init__(self, sq, dirs):
        self.sq = sq
        self.dirs = dirs

    def __missing__(self, occ):
        self[occ] = r = _ray(self.sq, self.dirs, occ)
        return r


def _mask(sq, dirs):
    m = 0
    for df, dr in dirs:
        f, k = (sq & 7) + df, (sq >> 3) + dr
        while 0 <= f + df < 8 and 0 <= k + dr < 8:
            m |= 1 << (k * 8 + f)
            f += df
            k += dr
    return m


BATT = [Slide(s, BD) for s in range(64)]
RATT = [Slide(s, RD) for s in range(64)]
BM = [_mask(s, BD) for s in range(64)]
RM = [_mask(s, RD) for s in range(64)]
BRAY = [_ray(s, BD, 0) for s in range(64)]
RRAY = [_ray(s, RD, 0) for s in range(64)]
LINES = [BRAY[s] | RRAY[s] for s in range(64)]


def _step(sq, ds):
    r = 0
    for df, dr in ds:
        f, k = (sq & 7) + df, (sq >> 3) + dr
        if 0 <= f < 8 and 0 <= k < 8:
            r |= 1 << (k * 8 + f)
    return r


NATT = [_step(s, ((1, 2), (2, 1), (-1, 2), (-2, 1), (1, -2), (2, -1), (-1, -2), (-2, -1))) for s in range(64)]
KATT = [_step(s, BD + RD) for s in range(64)]
# PATT[side][sq]: squares attacked by a pawn of that side standing on sq
PATT = [None] * 9
PATT[0] = [_step(s, ((1, 1), (-1, 1))) for s in range(64)]
PATT[8] = [_step(s, ((1, -1), (-1, -1))) for s in range(64)]
DIST = [[max(abs((a & 7) - (b & 7)), abs((a >> 3) - (b >> 3))) for b in range(64)] for a in range(64)]
CDIST = [max(3 - (s & 7), (s & 7) - 4) + max(3 - (s >> 3), (s >> 3) - 4) for s in range(64)]

# Tuned weights: packed (endgame << 16) + middlegame
TUNED = {
        'P1': [6160466, 6160466, 6160466, 6160466, 6160466, 6160466, 6160466, 6160466, 7536689, 6619219,
        6946876, 6881337, 7340095, 5963882, 6094966, 5636162, 6553658, 6422613, 6357066, 6684738, 6160468,
        5898326, 5898354, 5701706, 7012412, 6750290, 5701712, 5439583, 5570660, 5439579, 6094943, 6094907,
        7995465, 7209053, 6619225, 6357095, 6094953, 6160469, 6553700, 6881345, 11796560, 11665499, 10813552,
        10420337, 9437332, 9633928, 10354795, 11206725, 16974009, 16908504, 16777361, 14876850, 15007893,
        15007952, 16777332, 17760329, 6160466, 6160466, 6160466, 6160466, 6160466, 6160466, 6160466, 6160466],
        'P2': [16449776, 15139149, 16843039, 17105210, 16580937, 17039677, 15139147, 14221634, 15925567,
        17301799, 17760587, 18088284, 17629536, 16974187, 16843086, 15532362, 16974148, 18284887, 18481508,
        19267938, 18940276, 17891692, 16908659, 17039688, 17105236, 17957212, 19464552, 19923305, 19267960,
        19071339, 18809201, 17367382, 17236304, 18809200, 19726706, 19333520, 19464574, 19136925, 18678120,
        17236338, 16908586, 16974223, 19071360, 19071382, 17891756, 17826266, 17170849, 15729028, 16843025,
        17695023, 16581022, 18219389, 17695087, 16646551, 16777568, 15008072, 14418095, 15925504, 17695032,
        16580904, 16253333, 16646392, 14221642, 11993328],
        'P3': [17957197, 19267950, 18088295, 19333467, 18809184, 18481512, 19202376, 18481498, 18809201,
        18350458, 19136897, 19136874, 19464565, 18809221, 18481547, 17629546, 18940267, 18940293, 19857784,
        20185471, 19988859, 19333511, 18809218, 18350454, 19005800, 19857787, 20185467, 20185485, 19726739,
        19726715, 19202426, 18874737, 19333483, 19857780, 19857791, 19726755, 19923349, 19267984, 19857780,
        19661164, 19595616, 19202450, 19202456, 19005842, 19399055, 20054433, 19530136, 19661166, 18874706,
        19267971, 19726682, 18940259, 19464588, 19005866, 19399041, 18612545, 18612562, 18153843, 18809117,
        19136842, 19005782, 19005765, 18481526, 18022759],
        'P4': [32571858, 33030609, 33292766, 33227244, 32768492, 32506342, 33358264, 32178638, 32965044,
        32768466, 33358284, 33161684, 32375261, 32506349, 32506330, 33030553, 32833971, 33227207, 33096144,
        33358286, 32702943, 32309729, 32768473, 32375232, 33554876, 33685959, 33948119, 33292767, 32965091,
        32834007, 32637414, 32833994, 33817033, 33554904, 34144744, 33358332, 33554935, 32965122, 33030615,
        33423819, 33948121, 33817078, 33882618, 33489412, 33554929, 33096210, 32965148, 32965103, 34144762,
        34013695, 34144794, 33882654, 33096241, 33161762, 33489401, 33358348, 34472449, 33817099, 34341377,
        33554962, 33751582, 33489383, 32965116, 33423883],
        'P5': [59180035, 59507698, 59835387, 58721288, 60949490, 59180008, 59966434, 58590159, 59835359,
        59704307, 59245577, 60294148, 60032006, 59704334, 58983421, 59048957, 60294133, 59704322, 62129143,
        61604862, 61867003, 62194694, 61932563, 61604868, 60228605, 63243244, 62522364, 64291831, 63243262,
        63439871, 63702018, 62784508, 61670378, 62850027, 62915571, 64160752, 64881666, 63767571, 65012740,
        63570944, 60031986, 61735920, 61801478, 64488455, 64291870, 63374393, 62391341, 61801528, 60294122,
        62718938, 63439869, 63964162, 64881647, 62981179, 63177757, 61211702, 60752871, 62718977, 62784543,
        63046669, 62850106, 62522413, 61867052, 62653486],
        'P6': [-3080207, -1769450, -1114100, -589880, -1703928, -917537, -1114091, -2621425, -1179645,
        -196603, 393208, 655296, 1048530, 262138, -196594, -851957, -720908, 327667, 786410, 1376210, 1376213,
        1048547, 262131, -524315, -786480, 131072, 1245157, 1441752, 1572816, 1441747, 786400, -589874,
        -131088, 1441773, 1376244, 851938, 786400, 1638375, 1441778, 720862, 983032, 1114136, 1441794, 393198,
        851947, 1179651, 1310741, 851947, -524257, 917503, 720875, 983033, 1441785, 1835003, 1441755, 1310694,
        -4849729, -2162665, -1179632, -851982, -327734, 1179615, 327682, -1179635],
        'NMOB': [-1048598, -917519, -917511, -196612, 65537, 196611, 131080, 327690, -1376246],
        'BMOB': [-1703964, -1507352, -1310735, -983052, -655365, -262146, -1, 262147, 327689, 393227, 524302,
        524302, 655379, 131086],
        'RMOB': [-1703953, -1507341, -1441802, -983048, -720901, -655363, -262145, -1, 262146, 524292, 655366,
        851975, 786441, 917518, -131043],
        'QMOB': [-1703949, -1572876, -1376265, -1376265, -1048585, -983049, -917511, -786440, -458757,
        -524291, -327681, -327680, -196607, -1, 196607, 327682, 458754, 524293, 655366, 655364, 655365,
        589830, 917512, 655366, 1114121, 1310730, 1703949, 1769485],
        'KDANGER': [0, 65541, 131085, 131087, -65517, 131104, 196656, 65595, 65610, -65446, -65426, -130941,
        157, 182, 210, 240, 272, 306, 342, 380, 400, 400, 400, 400, 400, 400, 400, 400, 400, 400, 400, 400],
        'PPR': [0, 720893, 524294, 1441798, 2424856, 3014700, 2555959, 0],
        'PKE': [-196608, -65536, 524288, 1114109, 1376258, 1900544, 2097154, 2424833, -196610, 393218,
        1179650, 1900543, 2686978, 3407876, 4128772, 4521983, -262141, 5, 1769472, 2686973, 3932162, 5111812,
        6029314, 6946817, -524287, 458753, 2359297, 3538945, 5046274, 6356993, 7798788, 8978432],
        'PKO': [327681, 3, -327678, -655361, -1114116, -1310723, -1048572, -1441793, 196609, -655358, -983038,
        -983037, -1703937, -2097154, -2293756, -2752512, 196609, -1310719, -2162685, -1966079, -2490366,
        -2883583, -3211259, -3932159, -65536, -851968, -2686976, -3080192, -3735552, -4194302, -4849662,
        -5308410],
        'PBL': [-524292, -983040, -1703932, -2162682],
        'PHA': -327675,
        'NOUT': 458757,
        'BOUT': -262136,
        'TMIN': 458765,
        'SHIELD': -196597,
        'ISO': 786439,
        'DBL': 720907,
        'SUP': 131082,
        'BPAIR': 2555933,
        'ROPEN': -131042,
        'RSEMI': -131058,
        'THR': 1900575,
}
PST = [[0] * 64 for _ in range(16)]
PM = [[0] * 64 for _ in range(16)]     # middlegame-ish values for quiet ordering
for _p in range(1, 7):
    for _s in range(64):
        v = TUNED['P%d' % _p][_s]
        PST[_p][_s] = v
        PST[_p | 8][_s ^ 56] = -v
        a = ((v + 0x8000) & 0xFFFF) - 0x8000
        b = (v + 0x8000) >> 16
        PM[_p][_s] = PM[_p | 8][_s ^ 56] = (a * 2 + b) // 3
PH = [0, 0, 1, 1, 2, 4, 0, 0, 0, 0, 1, 1, 2, 4, 0, 0]
VAL = [0, 100, 325, 325, 500, 975, 20000, 0, 0, 100, 325, 325, 500, 975, 20000, 0]

_rnd = random.Random(20240607)
Z = [[_rnd.getrandbits(60) for _ in range(64)] for _ in range(16)]
ZT = _rnd.getrandbits(60)
ZEP = [_rnd.getrandbits(60) for _ in range(64)]
ZEP[0] = 0
ZC = [_rnd.getrandbits(60) for _ in range(16)]
CMASK = [15] * 64
CMASK[0] = 13
CMASK[7] = 14
CMASK[4] = 12
CMASK[56] = 7
CMASK[63] = 11
CMASK[60] = 3
ROOKC = {6: (7, 5), 2: (0, 3), 62: (63, 61), 58: (56, 59)}

PC = {c: i for i, c in enumerate(' PNBRQK')}
PC.update({c.lower(): i | 8 for c, i in list(PC.items()) if c != ' '})
START = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'


def parse_fen(fen):
    fs = fen.split()
    p = [0] * 85
    r, f = 7, 0
    for c in fs[0]:
        if c == '/':
            r -= 1
            f = 0
        elif c.isdigit():
            f += int(c)
        else:
            pc = PC[c]
            s = r * 8 + f
            p[s] = pc
            p[64 + pc] |= BIT[s]
            p[64 + (pc & 8)] |= BIT[s]
            p[71] ^= Z[pc][s]
            p[79] += PST[pc][s]
            p[84] += PH[pc]
            f += 1
    if len(fs) > 1 and fs[1] == 'b':
        p[80] = 8
        p[71] ^= ZT
    cr = 0
    c = fs[2] if len(fs) > 2 else '-'
    if 'K' in c and p[4] == 6 and p[7] == 4: cr |= 1
    if 'Q' in c and p[4] == 6 and p[0] == 4: cr |= 2
    if 'k' in c and p[60] == 14 and p[63] == 12: cr |= 4
    if 'q' in c and p[60] == 14 and p[56] == 12: cr |= 8
    p[81] = cr
    p[71] ^= ZC[cr]
    if len(fs) > 3 and fs[3] != '-':
        e = ord(fs[3][0]) - 97 + 8 * (int(fs[3][1]) - 1)
        us = p[80]
        if PATT[us ^ 8][e] & p[65 + us] and p[e + (8 if us else -8)] == (1 | (us ^ 8)):
            p[82] = e
            p[71] ^= ZEP[e]
    if len(fs) > 4 and fs[4].isdigit():
        p[83] = int(fs[4])
    return p


def make(p, m):
    n = p[:]
    f = m & 63
    t = (m >> 6) & 63
    pc = p[f]
    cap = p[t]
    us = p[80]
    z = Z[pc]
    ps = PST[pc]
    bt = BIT[t]
    mb = BIT[f] | bt
    key = p[71] ^ ZT ^ z[f] ^ z[t]
    sc = p[79] + ps[t] - ps[f]
    n[f] = 0
    n[t] = pc
    n[64 + pc] ^= mb
    n[64 + us] ^= mb
    n[83] += 1
    if cap:
        n[64 + cap] ^= bt
        n[72 - us] ^= bt
        key ^= Z[cap][t]
        sc -= PST[cap][t]
        n[84] -= PH[cap]
        n[83] = 0
    ep = p[82]
    if ep:
        key ^= ZEP[ep]
        n[82] = 0
    k = pc & 7
    if k == 1:
        n[83] = 0
        if m > 4095:
            q = (m >> 12) | us
            n[t] = q
            n[64 + pc] ^= bt
            n[64 + q] ^= bt
            key ^= z[t] ^ Z[q][t]
            sc += PST[q][t] - ps[t]
            n[84] += PH[q]
        elif t - f == 16 or f - t == 16:
            e = (f + t) >> 1
            if PATT[us][e] & p[73 - us]:
                n[82] = e
                key ^= ZEP[e]
        elif t == ep and ep:
            s = t + 8 if us else t - 8
            c = 9 - us
            n[s] = 0
            n[64 + c] ^= BIT[s]
            n[72 - us] ^= BIT[s]
            key ^= Z[c][s]
            sc -= PST[c][s]
    elif k == 6 and (t - f == 2 or f - t == 2):
        rf, rt = ROOKC[t]
        r = 4 | us
        n[rf] = 0
        n[rt] = r
        rb = BIT[rf] | BIT[rt]
        n[64 + r] ^= rb
        n[64 + us] ^= rb
        key ^= Z[r][rf] ^ Z[r][rt]
        sc += PST[r][rt] - PST[r][rf]
    cr = p[81]
    if cr:
        c = cr & CMASK[f] & CMASK[t]
        if c != cr:
            key ^= ZC[cr] ^ ZC[c]
            n[81] = c
    n[71] = key
    n[79] = sc
    n[80] = us ^ 8
    return n


def attacked(p, s, by):
    """Is square s attacked by side `by` (0/8)?"""
    if NATT[s] & p[66 + by] or PATT[by ^ 8][s] & p[65 + by]:
        return True
    q = p[69 + by]
    x = q | p[67 + by]
    if BRAY[s] & x and BATT[s][(p[64] | p[72]) & BM[s]] & x:
        return True
    x = q | p[68 + by]
    if RRAY[s] & x and RATT[s][(p[64] | p[72]) & RM[s]] & x:
        return True
    return KATT[s] & p[70 + by] != 0


def in_check(p):
    us = p[80]
    return attacked(p, p[70 + us].bit_length() - 1, us ^ 8)


def gen_caps(p):
    """Captures and queen promotions as (order<<16 | move), unsorted."""
    us = p[80]
    opp = p[72 - us]
    occ = p[64] | p[72]
    r = []
    P = p[65 + us]
    ep = p[82]
    tg = opp | BIT[ep] if ep else opp
    if us:
        a = (P & NFA) >> 9 & tg
        b = (P & NFH) >> 7 & tg
        da, db = 9, 7
        pr = (P & 0xFF00) >> 8 & ~occ
        dp = 8
    else:
        a = (P & NFA) << 7 & tg
        b = (P & NFH) << 9 & tg
        da, db = -7, -9
        pr = (P & 0xFF000000000000) << 8 & ~occ
        dp = -8
    if a:
        for t in BITS[a]:
            if 7 < t < 56:
                r.append((((p[t] & 7) * 8 + 7) << 16) | t << 6 | t + da)
            else:
                r.append((((p[t] & 7) * 8 + 47) << 16) | t << 6 | t + da | 0x5000)
    if b:
        for t in BITS[b]:
            if 7 < t < 56:
                r.append((((p[t] & 7) * 8 + 7) << 16) | t << 6 | t + db)
            else:
                r.append((((p[t] & 7) * 8 + 47) << 16) | t << 6 | t + db | 0x5000)
    if pr:
        for t in BITS[pr]:
            r.append(40 << 16 | t << 6 | t + dp | 0x5000)
    b = p[66 + us]
    if b:
        for f in BITS[b]:
            a = NATT[f] & opp
            if a:
                for t in BITS[a]:
                    r.append((((p[t] & 7) * 8 + 6) << 16) | t << 6 | f)
    b = p[67 + us]
    if b:
        for f in BITS[b]:
            if BRAY[f] & opp:
                a = BATT[f][occ & BM[f]] & opp
                if a:
                    for t in BITS[a]:
                        r.append((((p[t] & 7) * 8 + 5) << 16) | t << 6 | f)
    b = p[68 + us]
    if b:
        for f in BITS[b]:
            if RRAY[f] & opp:
                a = RATT[f][occ & RM[f]] & opp
                if a:
                    for t in BITS[a]:
                        r.append((((p[t] & 7) * 8 + 4) << 16) | t << 6 | f)
    b = p[69 + us]
    if b:
        for f in BITS[b]:
            if LINES[f] & opp:
                a = (BATT[f][occ & BM[f]] | RATT[f][occ & RM[f]]) & opp
                if a:
                    for t in BITS[a]:
                        r.append((((p[t] & 7) * 8 + 3) << 16) | t << 6 | f)
    f = p[70 + us].bit_length() - 1
    a = KATT[f] & opp
    if a:
        for t in BITS[a]:
            r.append((((p[t] & 7) * 8 + 2) << 16) | t << 6 | f)
    return r


HIST = [[0] * 64 for _ in range(16)]


def gen_quiets(p, chk):
    us = p[80]
    occ = p[64] | p[72]
    emp = FULL ^ occ
    r = []
    P = p[65 + us]
    O = p[73 - us]
    h = HIST[1 | us]
    pm = PM[1 | us]
    if us:
        a = P >> 8 & emp
        b = (a & R6) >> 8 & emp
        pr = a & R1
        d = 8
        pa = (O & NFA) << 7 | (O & NFH) << 9
    else:
        a = P << 8 & emp
        b = (a & R3) << 8 & emp
        pr = a & R8
        d = -8
        pa = (O & NFA) >> 9 | (O & NFH) >> 7
    if pr:
        a ^= pr
        for t in BITS[pr]:
            m = t << 6 | t + d
            r += (-5000 << 16 | m | 0x2000, -6000 << 16 | m | 0x4000, -6000 << 16 | m | 0x3000)
    # capturing underpromotions
    pr = P & (0xFF00 if us else 0xFF000000000000)
    if pr:
        for f in BITS[pr]:
            for t in BITS[PATT[us][f] & p[72 - us]]:
                m = t << 6 | f
                r += (-5000 << 16 | m | 0x2000, -6000 << 16 | m | 0x4000, -6000 << 16 | m | 0x3000)
    for t in BITS[a]:
        r.append((h[t] + pm[t] - pm[t + d]) << 16 | t << 6 | t + d)
    if b:
        d += d
        for t in BITS[b]:
            r.append((h[t] + pm[t] - pm[t + d]) << 16 | t << 6 | t + d)
    safe = emp & ~pa
    for k in (2, 3, 4, 5):
        b = p[64 + k + us]
        if b:
            h = HIST[k | us]
            pm = PM[k | us]
            for f in BITS[b]:
                if k == 2:
                    a = NATT[f]
                elif k == 3:
                    a = BATT[f][occ & BM[f]]
                elif k == 4:
                    a = RATT[f][occ & RM[f]]
                else:
                    a = BATT[f][occ & BM[f]] | RATT[f][occ & RM[f]]
                v = pm[f]
                if BIT[f] & pa:
                    v -= 150
                for t in BITS[a & safe]:
                    r.append((h[t] + pm[t] - v) << 16 | t << 6 | f)
                a &= pa & emp
                if a:
                    v += 300
                    for t in BITS[a]:
                        r.append((h[t] + pm[t] - v) << 16 | t << 6 | f)
    f = p[70 + us].bit_length() - 1
    h = HIST[6 | us]
    pm = PM[6 | us]
    v = pm[f]
    for t in BITS[KATT[f] & safe]:
        r.append((h[t] + pm[t] - v) << 16 | t << 6 | f)
    cr = p[81]
    if cr and not chk:
        them = us ^ 8
        if us:
            if cr & 4 and not occ & 0x6000000000000000 and not attacked(p, 61, them):
                r.append((60 + h[62]) << 16 | 62 << 6 | 60)
            if cr & 8 and not occ & 0x0E00000000000000 and not attacked(p, 59, them):
                r.append((40 + h[58]) << 16 | 58 << 6 | 60)
        else:
            if cr & 1 and not occ & 0x60 and not attacked(p, 5, them):
                r.append((60 + h[6]) << 16 | 6 << 6 | 4)
            if cr & 2 and not occ & 0x0E and not attacked(p, 3, them):
                r.append((40 + h[2]) << 16 | 2 << 6 | 4)
    return r


def legal_after(n, us):
    return not attacked(n, n[70 + us].bit_length() - 1, us ^ 8)


def legal_moves(p):
    us = p[80]
    l = gen_caps(p) + gen_quiets(p, in_check(p))
    return [m & 0xFFFF for m in l if legal_after(make(p, m & 0xFFFF), us)]


def bad_capture(p, m):
    """True if the capture loses material by static exchange evaluation."""
    f = m & 63
    t = m >> 6 & 63
    a = VAL[p[f]]
    v = VAL[p[t]]
    if a <= v or m > 4095 or a == 100:
        return False
    us = p[80]
    them = us ^ 8
    if PATT[us][t] & p[65 + them]:
        return a < 20000
    occ = (p[64] | p[72]) ^ BIT[f]
    if a == 20000:
        return False       # legality is checked elsewhere
    bq = p[67] | p[75] | p[69] | p[77]
    rq = p[68] | p[76] | p[69] | p[77]
    att = (NATT[t] & (p[66] | p[74]) | PATT[8][t] & p[65] | PATT[0][t] & p[73] | KATT[t] & (p[70] | p[78])) & occ
    bm = BM[t]
    rm = RM[t]
    att |= (BATT[t][occ & bm] & bq | RATT[t][occ & rm] & rq) & occ
    # val = what we are ahead by, assuming the opponent recaptures now
    bal = v - a            # balance after losing the capturer
    if bal >= 0:
        return False
    side = them
    # bal is from our view, after the piece standing on t is taken
    while True:
        mine = att & p[64 + side]
        if not mine:
            break
        for k in (1, 2, 3, 4, 5, 6):
            b = mine & p[64 + k + side]
            if b:
                break
        if k == 6 and att & p[72 - side]:
            break
        occ ^= b & -b
        att = (att | BATT[t][occ & bm] & bq | RATT[t][occ & rm] & rq) & occ
        side ^= 8
        # 'side' may now capture the piece k
        if side == us:
            bal += VAL[k]
            if bal < 0:
                return True   # even winning k back for free is not enough
        else:
            bal -= VAL[k]
            if bal >= 0:
                return False
    # the side to move cannot (continue to) capture: it loses the exchange test
    return side == us


# ---------------------------------------------------------------- evaluation
def S(m, e):
    return (e << 16) + m


FILES = [FA << i for i in range(8)]
ADJ = [(FILES[i - 1] if i else 0) | (FILES[i + 1] if i < 7 else 0) for i in range(8)]
PASSW = [0] * 64
PASSB = [0] * 64
SHW = [0] * 64
SHB = [0] * 64
ZONE = [0] * 64
for _s in range(64):
    _f, _r = _s & 7, _s >> 3
    _w = FILES[_f] | ADJ[_f]
    PASSW[_s] = _w & (FULL << (8 * (_r + 1))) & FULL
    PASSB[_s] = _w & ((1 << (8 * _r)) - 1)
    if _r < 2:
        SHW[_s] = _w & (0xFFFF << (8 * (_r + 1)))
    if _r > 5:
        SHB[_s] = _w & (0xFFFF << (8 * (_r - 2)))
    ZONE[_s] = KATT[_s] | BIT[_s]
NMOB = [S((c - 4) * 4, (c - 4) * 4) for c in range(9)]
BMOB = [S((c - 6) * 4, (c - 6) * 4) for c in range(14)]
RMOB = [S((c - 7) * 2, (c - 7) * 4) for c in range(15)]
QMOB = [S((c - 13), (c - 13) * 2) for c in range(28)]
KDANGER = [S(min(400, i * i + i), 0) for i in range(32)]
PPR = [S(a, b) for a, b in zip((0, 0, 0, 5, 15, 30, 45, 0), (0, 5, 10, 22, 42, 65, 80, 0))]
PKE = [S(0, (r + 1) * d * 5) for r in range(4) for d in range(8)]
PKO = [S(0, (r + 1) * d * -3) for r in range(4) for d in range(8)]
PBL = [S(0, (r + 1) * -7) for r in range(4)]
PHA = S(4, 4)
NOUT = S(15, 10)
BOUT = S(10, 5)
TMIN = S(20, 15)
ISO = S(10, 12)
DBL = S(7, 16)
SUP = S(7, 5)
BPAIR = S(25, 45)
ROPEN = S(22, 8)
RSEMI = S(10, 6)
THR = S(35, 30)
SHIELD = S(11, 0)
globals().update((k, v) for k, v in TUNED.items() if len(k) > 2)
PAWNH = {}


def pawn_eval(P, O):
    sc = 0
    pw = []
    pb = []
    wa = (P & NFA) << 7 | (P & NFH) << 9
    ba = (O & NFA) >> 9 | (O & NFH) >> 7
    sc += SUP * ((wa & P).bit_count() - (ba & O).bit_count())
    sc += PHA * ((P & (P & NFH) << 1).bit_count() - (O & (O & NFH) << 1).bit_count())
    x = wa | wa << 8
    x |= x << 16
    y = ba | ba >> 8
    y |= y >> 16
    wo = wa & ~(y | y >> 32)
    bo = ba & ~(x | x << 32)
    for s in BITS[P]:
        f = s & 7
        if not ADJ[f] & P:
            sc -= ISO
        if P & FILES[f] & PASSW[s]:
            sc -= DBL
        elif not PASSW[s] & O:
            r = s >> 3
            sc += PPR[r]
            if r > 2:
                pw.append(s)
    for s in BITS[O]:
        f = s & 7
        if not ADJ[f] & O:
            sc += ISO
        if O & FILES[f] & PASSB[s]:
            sc += DBL
        elif not PASSB[s] & P:
            r = 7 - (s >> 3)
            sc -= PPR[r]
            if r > 2:
                pb.append(s)
    r = PAWNH[(P, O)] = (sc, pw, pb, wa, ba, wo, bo)
    return r


def evaluate(p):
    """Static evaluation from the side to move's point of view."""
    P = p[65]
    O = p[73]
    W = p[64]
    B = p[72]
    occ = W | B
    sc, pw, pb, wa, ba, wo, bo = PAWNH.get((P, O)) or pawn_eval(P, O)
    sc = p[79] + sc
    wk = p[70].bit_length() - 1
    bk = p[78].bit_length() - 1
    a = wa & (B ^ O)
    if a:
        sc += THR * a.bit_count()
    a = ba & (W ^ P)
    if a:
        sc -= THR * a.bit_count()
    # white pieces
    z = ZONE[bk]
    ok = FULL ^ ba ^ (P & ~ba)
    mj = p[76] | p[77]
    n = u = 0
    b = p[66]
    if b:
        if b & wo:
            sc += NOUT * (b & wo).bit_count()
        for s in BITS[b]:
            a = NATT[s]
            sc += NMOB[(a & ok).bit_count()]
            if a & mj:
                sc += TMIN
            if a & z:
                n += 1
                u += 2
    b = p[67]
    if b:
        if b & wo:
            sc += BOUT * (b & wo).bit_count()
        for s in BITS[b]:
            a = BATT[s][occ & BM[s]]
            sc += BMOB[(a & ok).bit_count()]
            if a & mj:
                sc += TMIN
            if a & z:
                n += 1
                u += 2
        if b & (b - 1):
            sc += BPAIR
    b = p[68]
    if b:
        for s in BITS[b]:
            a = RATT[s][occ & RM[s]]
            sc += RMOB[(a & ok).bit_count()]
            if a & z:
                n += 1
                u += 3
            f = FILES[s & 7]
            if not f & P:
                sc += RSEMI if f & O else ROPEN
    b = p[69]
    if b:
        for s in BITS[b]:
            a = BATT[s][occ & BM[s]] | RATT[s][occ & RM[s]]
            sc += QMOB[(a & ok).bit_count()]
            a &= z
            if a:
                n += 1
                u += 4 + a.bit_count()
        u -= SHB[bk] != 0 and (SHB[bk] & O).bit_count()
        if n > 1 and u > 0:
            sc += KDANGER[u]
    # black pieces
    z = ZONE[wk]
    ok = FULL ^ wa ^ (O & ~wa)
    mj = p[68] | p[69]
    n = u = 0
    b = p[74]
    if b:
        if b & bo:
            sc -= NOUT * (b & bo).bit_count()
        for s in BITS[b]:
            a = NATT[s]
            sc -= NMOB[(a & ok).bit_count()]
            if a & mj:
                sc -= TMIN
            if a & z:
                n += 1
                u += 2
    b = p[75]
    if b:
        if b & bo:
            sc -= BOUT * (b & bo).bit_count()
        for s in BITS[b]:
            a = BATT[s][occ & BM[s]]
            sc -= BMOB[(a & ok).bit_count()]
            if a & mj:
                sc -= TMIN
            if a & z:
                n += 1
                u += 2
        if b & (b - 1):
            sc -= BPAIR
    b = p[76]
    if b:
        for s in BITS[b]:
            a = RATT[s][occ & RM[s]]
            sc -= RMOB[(a & ok).bit_count()]
            if a & z:
                n += 1
                u += 3
            f = FILES[s & 7]
            if not f & O:
                sc -= RSEMI if f & P else ROPEN
    b = p[77]
    if b:
        for s in BITS[b]:
            a = BATT[s][occ & BM[s]] | RATT[s][occ & RM[s]]
            sc -= QMOB[(a & ok).bit_count()]
            a &= z
            if a:
                n += 1
                u += 4 + a.bit_count()
        u -= SHW[wk] != 0 and (SHW[wk] & P).bit_count()
        if n > 1 and u > 0:
            sc -= KDANGER[u]
    sc += SHIELD * ((SHW[wk] & P).bit_count() - (SHB[bk] & O).bit_count())
    ph = p[84]
    fr = 0
    if pw:
        for s in pw:
            r = (s >> 3) * 8 - 24
            sc += PKE[r + DIST[bk][s + 8]] + PKO[r + DIST[wk][s + 8]]
            if occ & BIT[s + 8]:
                sc += PBL[r >> 3]
            if ph == 0 and p[80] == 0 and not occ & FILES[s & 7] & PASSW[s] and DIST[bk][s | 56] > 7 - (s >> 3):
                fr = 300
    if pb:
        for s in pb:
            r = 32 - (s >> 3) * 8
            sc -= PKE[r + DIST[wk][s - 8]] + PKO[r + DIST[bk][s - 8]]
            if occ & BIT[s - 8]:
                sc -= PBL[r >> 3]
            if ph == 0 and p[80] == 8 and not occ & FILES[s & 7] & PASSB[s] and DIST[wk][s & 7] > (s >> 3):
                fr = -300
    mg = ((sc + 0x8000) & 0xFFFF) - 0x8000
    eg = ((sc + 0x8000) >> 16) + fr
    if ph < 24:
        v = (mg * ph + eg * (24 - ph)) // 24
        if ph < 11:
            v = endgame(p, v, P, O, wk, bk, ph)
    else:
        v = mg
    hm = p[83]
    if hm > 20:
        v = v * (120 - hm) // 100
    return 12 - v if p[80] else v + 12


def endgame(p, v, P, O, wk, bk, ph):
    if v > 0:
        mine, theirs, lk, c, d = P, O, bk, 0, 8
    else:
        mine, theirs, lk, c, d = O, P, wk, 8, 0
    x = p[66 + c].bit_count() + p[67 + c].bit_count() + 2 * p[68 + c].bit_count() + 4 * p[69 + c].bit_count()
    y = ph - x
    if not mine:
        if x - y <= 1:
            return v // 8
        if not theirs and x == 2 and p[66 + c].bit_count() == 2:
            return v // 16
    if not theirs and x - y >= 2:
        k = CDIST[lk] * 12 + (7 - DIST[wk][bk]) * 8
        if x == 2 and y == 0 and not mine and p[66 + c] and p[67 + c]:
            # bishop and knight mate: right-coloured corner
            dark = p[67 + c] & 0xAA55AA55AA55AA55 != 0
            k += 14 * (7 - min(DIST2(lk, 0), DIST2(lk, 63))) if dark else 14 * (7 - min(DIST2(lk, 7), DIST2(lk, 56)))
        return v + k if v > 0 else v - k
    if ph == 2 and p[67] and p[75]:
        if (p[67] & 0xAA55AA55AA55AA55 != 0) != (p[75] & 0xAA55AA55AA55AA55 != 0):
            return v * 5 // 8
    return v


def DIST2(a, b):
    return (abs((a & 7) - (b & 7)) + abs((a >> 3) - (b >> 3))) // 2


# ---------------------------------------------------------------- search
class Stop(Exception):
    pass


TT = {}
TTMAX = 1100000
nodes = 0
deadline = 0.0
stopped = False
KILL = [[0, 0] for _ in range(256)]
COUNTER = {}
PATH = [0] * 2000
BASE = 0
now = time.perf_counter
INQ = queue.SimpleQueue()
PENDING = []
LMR = [[0 if d < 2 or m < 3 else max(0, int(0.5 + log(d) * log(m) / 1.65)) for m in range(256)] for d in range(128)]


def poll():
    global stopped
    if now() > deadline:
        raise Stop
    while not INQ.empty():
        c = INQ.get()
        if c == 'stop' or c == 'quit':
            if c == 'quit':
                PENDING.append(c)
            stopped = True
            raise Stop
        if c == 'isready':
            print('readyok', flush=True)
        elif c == 'ponderhit':
            pass
        else:
            PENDING.append(c)
    if len(TT) > TTMAX:
        TT.clear()
    if len(BITS) > 500000:
        BITS.clear()
    if len(PAWNH) > 200000:
        PAWNH.clear()


def qs(p, a, b, ply):
    global nodes
    nodes += 1
    if not nodes & 511:
        poll()
    key = p[71]
    e = TT.get(key)
    if e is not None:
        d, fl, s, m, ev = e
        if -MATEB < s < MATEB:
            if fl == 0 or (fl == 1 and s >= b) or (fl == 2 and s <= a):
                return s
    else:
        # lazy stand pat
        sc = p[79]
        ph = p[84]
        if 6 < ph <= 24:
            v = ((((sc + 0x8000) & 0xFFFF) - 0x8000) * ph + ((sc + 0x8000) >> 16) * (24 - ph)) // 24
            if p[80]:
                v = -v
            if v - 220 >= b:
                return v - 100
        ev = None
    if ev is None:
        ev = evaluate(p)
    best = ev
    a0 = a
    if best > a:
        if best >= b:
            if e is None:
                TT[key] = (0, 1, best, 0, ev)
            return best
        a = best
    l = gen_caps(p)
    bm = 0
    if l:
        l.sort(reverse=True)
        us = p[80]
        them = us ^ 8
        ksq = p[70 + us].bit_length() - 1
        kl = LINES[ksq] | BIT[ksq]
        lim = a - ev - 150
        for x in l:
            m = x & 0xFFFF
            v = VAL[p[m >> 6 & 63]]
            if m > 4095:
                v += 875
            elif not v:
                v = 100
            if v < lim:
                if ev + v + 150 > best:
                    best = ev + v + 150
                continue
            if bad_capture(p, m):
                continue
            n = make(p, m)
            if (BIT[m & 63] & kl or x >> 16 == 7) and attacked(n, n[70 + us].bit_length() - 1, them):
                continue
            v = -qs(n, -b, -a, ply + 1)
            if v > best:
                best = v
                if v > a:
                    bm = m
                    if v >= b:
                        break
                    a = v
                    lim = a - ev - 150
    if e is None or e[0] <= 0:
        TT[key] = (0, 1 if best >= b else 0 if best > a0 else 2, best, bm, ev)
    return best


def pick(p, ttm, ply, chk, noquiet, cm):
    """Staged move generator: hash, good captures, killers, quiets, bad captures."""
    if ttm:
        yield ttm
    l = gen_caps(p)
    bad = None
    if l:
        l.sort(reverse=True)
        for x in l:
            m = x & 0xFFFF
            if m != ttm:
                if bad_capture(p, m):
                    if bad is None:
                        bad = [m]
                    else:
                        bad.append(m)
                else:
                    yield m
    if not noquiet:
        l = gen_quiets(p, chk)
        l.sort(reverse=True)
        k1, k2 = KILL[ply]
        if k1 or cm:
            q = [x & 0xFFFF for x in l]
            for k in (k1, k2, cm):
                if k and k != ttm and k in q:
                    yield k
                    q.remove(k)
            for m in q:
                if m != ttm:
                    yield m
        else:
            for x in l:
                m = x & 0xFFFF
                if m != ttm:
                    yield m
    if bad:
        yield from bad


def search(p, d, a, b, ply, chk, donull, prev):
    global nodes
    if chk:
        d += 1
    if d <= 0:
        return qs(p, a, b, ply)
    nodes += 1
    if not nodes & 255:
        poll()
    key = p[71]
    hm = p[83]
    i = BASE + ply
    if hm > 3:
        if key in PATH[i - hm if i > hm else 0:i]:
            return 0
        if hm > 99 and (not chk or legal_moves(p)):
            return 0
    PATH[i] = key
    if p[84] < 2 and not p[65] and not p[73]:
        return 0
    if ply > 100:
        return evaluate(p)
    # mate distance pruning
    if a < ply - MATE:
        a = ply - MATE
    if b > MATE - ply - 1:
        b = MATE - ply - 1
    if a >= b:
        return a
    pv = b - a > 1
    e = TT.get(key)
    if e is not None:
        td, fl, s, ttm, ev = e
        if td >= d and not pv:
            if s > MATEB:
                s -= ply
            elif s < -MATEB:
                s += ply
            if fl == 0 or (fl == 1 and s >= b) or (fl == 2 and s <= a):
                return s
    else:
        ttm = 0
        ev = None
    if ev is None:
        ev = evaluate(p)
    us = p[80]
    them = us ^ 8
    noquiet = False
    if not chk and not pv and -MATEB < b < MATEB:
        st = ev
        if e is not None and (fl == 0 or (fl == 1 and s > ev) or (fl == 2 and s < ev)) and -MATEB < s < MATEB:
            st = s
        if d <= 5 and st - 75 * d >= b:
            return st
        if d <= 2 and st + 200 * d + 50 < a:
            v = qs(p, a, b, ply)
            if v <= a:
                return v
        if donull and d >= 2 and st >= b and p[66 + us] | p[67 + us] | p[68 + us] | p[69 + us]:
            n = p[:]
            n[80] = them
            k = key ^ ZT
            if n[82]:
                k ^= ZEP[n[82]]
                n[82] = 0
            n[71] = k
            n[83] = 0
            v = -search(n, d - 4 - d // 4 - (st - b > 200), -b, 1 - b, ply + 1, False, False, 0)
            if v >= b:
                if v > MATEB:
                    v = b
                if d < 8:
                    return v
                v = search(p, d - 5, b - 1, b, ply, False, False, prev)
                if v >= b:
                    return v
        if d <= 6 and st + 30 + 70 * d <= a:
            noquiet = True
    if d >= 4 and not ttm:
        d -= 1
    ksq = p[70 + us].bit_length() - 1
    kl = LINES[ksq] | BIT[ksq]
    ep = p[82]
    best = -INF
    bm = 0
    a0 = a
    mc = 0
    lmr = LMR[d]
    lmp = 4 + d * d if d <= 4 and not pv and not chk else 999
    kill = KILL[ply]
    tried = []
    KILL[ply + 1][:] = (0, 0)
    for m in pick(p, ttm, ply, chk, noquiet, COUNTER.get(prev, 0)):
        t = m >> 6 & 63
        f = m & 63
        quiet = not p[t] and m < 4096
        if quiet and mc >= lmp and best > -MATEB:
            continue
        n = make(p, m)
        if (chk or BIT[f] & kl or (t == ep and ep)) and attacked(n, n[70 + us].bit_length() - 1, them):
            continue
        mc += 1
        gc_ = attacked(n, p[70 + them].bit_length() - 1, us)
        pt = p[f] << 6 | t
        if mc == 1:
            v = -search(n, d - 1, -b, -a, ply + 1, gc_, True, pt)
        else:
            r = 0
            if quiet and d <= 4 and not pv and not chk and not gc_ and best > -MATEB and mc > 3 and ev + 100 * d < a:
                continue
            if mc > 2 and d > 1 and not chk and not gc_:
                if quiet:
                    r = lmr[mc]
                    if r:
                        h = HIST[p[f]][t]
                        if pv or m == kill[0] or m == kill[1] or h > 300:
                            r -= 1
                        elif h < -100:
                            r += 1
                elif mc > 6 and d > 2 and best > -MATEB:
                    r = 1
                if r > d - 1:
                    r = d - 1
            v = -search(n, d - 1 - r, -a - 1, -a, ply + 1, gc_, True, pt)
            if v > a and r:
                v = -search(n, d - 1, -a - 1, -a, ply + 1, gc_, True, pt)
            if a < v < b:
                v = -search(n, d - 1, -b, -a, ply + 1, gc_, True, pt)
        if v > best:
            best = v
            if v > a:
                a = v
                bm = m
                if v >= b:
                    if quiet:
                        if kill[0] != m:
                            kill[1] = kill[0]
                            kill[0] = m
                        if prev:
                            COUNTER[prev] = m
                        g = d * d * 4 if d < 10 else 400
                        h = HIST[p[f]]
                        h[t] += g - h[t] * g // 1600
                        for q in tried:
                            h = HIST[p[q & 63]]
                            q = q >> 6 & 63
                            h[q] -= g + h[q] * g // 1600
                    break
        if quiet:
            tried.append(m)
    if not mc:
        if noquiet:
            return a0
        return ply - MATE if chk else 0
    if noquiet and best < a0:
        best = a0
    s = best
    if s > MATEB:
        s += ply
    elif s < -MATEB:
        s -= ply
    TT[key] = (d - 1 if chk else d, 1 if best >= b else 0 if best > a0 else 2, s, bm or ttm, ev)
    return best


def uci(m):
    if not m:
        return '0000'
    f, t = m & 63, m >> 6 & 63
    return 'abcdefgh'[f & 7] + str((f >> 3) + 1) + 'abcdefgh'[t & 7] + str((t >> 3) + 1) + ' pnbrqk'[m >> 12].strip()


def parse_move(s):
    m = ord(s[0]) - 97 + 8 * (int(s[1]) - 1) | (ord(s[2]) - 97 + 8 * (int(s[3]) - 1)) << 6
    if len(s) > 4:
        m |= ' pnbrqk'.index(s[4].lower()) << 12
    return m


def pv_line(p, m, dmax):
    r = [uci(m)]
    seen = set()
    p = make(p, m)
    while len(r) < dmax:
        e = TT.get(p[71])
        if not e or not e[3] or p[71] in seen or e[3] not in legal_moves(p):
            break
        seen.add(p[71])
        r.append(uci(e[3]))
        p = make(p, e[3])
    return ' '.join(r)


def think(p, hist, soft, hard, maxdepth, t0):
    """Iterative deepening; returns the best move."""
    global nodes, deadline, BASE, stopped
    nodes = 0
    stopped = False
    deadline = t0 + hard
    if len(TT) > 450000:
        keep = [(k, e) for k, e in TT.items() if e[0] > 2]
        TT.clear()
        if len(keep) < 300000:
            TT.update(keep)
        del keep
    for h in HIST:
        for i in range(64):
            h[i] = h[i] // 4
    for k in KILL:
        k[:] = (0, 0)
    COUNTER.clear()
    hist = hist[-(p[83] + 1):]
    BASE = len(hist) - 1
    PATH[:len(hist)] = hist
    rm = legal_moves(p)
    if not rm:
        return 0
    us = p[80]
    e = TT.get(p[71])
    rm.sort(key=lambda m: (e is not None and m == e[3], VAL[p[m >> 6 & 63]] - (bad_capture(p, m) and 1000)), reverse=True)
    best = rm[0]
    if len(rm) == 1 and soft < 1e6:
        return best
    kids = {}
    for m in rm:
        n = make(p, m)
        kids[m] = (n, in_check(n), p[m & 63] << 6 | m >> 6 & 63)
    score = 0
    stable = 0
    try:
        for d in range(1, maxdepth + 1):
            w = 25 if d > 3 else INF
            lo, hi = max(-INF, score - w), min(INF, score + w)
            prevbest = best
            while True:
                a = lo
                bs = -INF
                for i, m in enumerate(rm):
                    n, c, pt = kids[m]
                    if i == 0:
                        v = -search(n, d - 1, -hi, -a, 1, c, True, pt)
                    else:
                        r = 1 if i > 5 and d > 3 and not c and not p[m >> 6 & 63] else 0
                        if r and i > 15 and d > 5:
                            r = 2
                        v = -search(n, d - 1 - r, -a - 1, -a, 1, c, True, pt)
                        if r and v > a:
                            v = -search(n, d - 1, -a - 1, -a, 1, c, True, pt)
                        if a < v < hi:
                            v = -search(n, d - 1, -hi, -a, 1, c, True, pt)
                    if v > bs:
                        bs = v
                        if v > a:
                            a = v
                            best = m
                            if i:
                                rm.remove(m)
                                rm.insert(0, m)
                            if v >= hi:
                                break
                w *= 4
                if bs <= lo and lo > -INF:
                    lo = max(-INF, bs - w) if w < 1500 else -INF
                    stable = 0
                elif bs >= hi and hi < INF:
                    hi = min(INF, bs + w) if w < 1500 else INF
                else:
                    break
            drop = score - bs
            score = bs
            TT[p[71]] = (d, 0, score, best, evaluate(p))
            stable = stable + 1 if best == prevbest else 0
            el = now() - t0
            if abs(score) > MATEB:
                k = (MATE - abs(score) + 1) // 2
                sc = 'mate %d' % (k if score > 0 else -k)
            else:
                sc = 'cp %d' % score
            print('info depth %d score %s nodes %d nps %d time %d pv %s' % (
                d, sc, nodes, nodes / (el + 1e-6), el * 1000, pv_line(p, best, d)), flush=True)
            lim = soft * (0.42 if stable > 4 else 0.52 if stable > 1 else 0.75)
            if d > 4 and drop > 30:
                lim *= 1.5
            if el > lim:
                break
            if abs(score) > MATEB and MATE - abs(score) < d - 2 and soft < 1e6:
                break
    except Stop:
        pass
    return best


def reader():
    for line in sys.stdin:
        line = line.strip()
        if line:
            INQ.put(line)
    INQ.put('quit')


def go(p, hist, args, t0):
    o = {}
    i = 0
    while i < len(args):
        k = args[i]
        if k in ('infinite', 'ponder'):
            o[k] = 1
        elif i + 1 < len(args):
            try:
                o[k] = int(args[i + 1])
                i += 1
            except ValueError:
                pass
        i += 1
    maxd = min(o.get('depth', 99), 99)
    soft = hard = 1e9
    c = 'b' if p[80] else 'w'
    if 'movetime' in o:
        hard = max(0.01, o['movetime'] / 1000 - 0.03)
        soft = hard * 3
    elif c + 'time' in o and 'infinite' not in o:
        t = o[c + 'time'] / 1000
        inc = o.get(c + 'inc', 0) / 1000
        mtg = o.get('movestogo', 0)
        t = max(0.02, t - 0.15 if t > 0.6 else t * 0.6)
        if mtg:
            soft = t / min(mtg + 1, 30) + inc * 0.7
        else:
            soft = t / 24 + inc * 0.8
        hard = min(soft * 3, t * (0.3 if mtg != 1 else 0.7))
        soft = min(soft * 1.25, hard)
    m = think(p, hist, soft, hard, maxd, t0)
    if 'infinite' in o or 'ponder' in o:
        while not stopped and not wait_stop():
            pass
    print('bestmove ' + uci(m), flush=True)


def wait_stop():
    """After an infinite search ended by itself: hold the answer until stop."""
    c = INQ.get()
    if c == 'isready':
        print('readyok', flush=True)
        return False
    if c != 'stop':
        PENDING.append(c)
    return True


def main():
    sys.setrecursionlimit(20000)
    gc.disable()
    threading.Thread(target=reader, daemon=True).start()
    p = parse_fen(START)
    hist = [p[71]]
    while True:
        line = PENDING.pop(0) if PENDING else INQ.get()
        t0 = now()
        w = line.split()
        c = w[0]
        if c == 'uci':
            print('id name Baccala\nid author Claude\nuciok', flush=True)
        elif c == 'isready':
            print('readyok', flush=True)
        elif c == 'ucinewgame':
            TT.clear()
            for h in HIST:
                h[:] = [0] * 64
        elif c == 'position' and len(w) > 1:
            i = w.index('moves') if 'moves' in w else len(w)
            p = parse_fen(START if w[1] == 'startpos' else ' '.join(w[2:i]))
            hist = [p[71]]
            for s in w[i + 1:]:
                p = make(p, parse_move(s))
                hist.append(p[71])
        elif c == 'go':
            go(p, hist, w[1:], t0)
        elif c == 'quit':
            break
    sys.stdout.flush()


if __name__ == '__main__':
    main()
