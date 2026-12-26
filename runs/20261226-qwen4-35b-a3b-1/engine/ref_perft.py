# Minimal independent chess move generator for perft verification.
# Board: 8x8 list, white at bottom. Move gen with legality.
import sys

class Pos:
    def __init__(self, fen):
        self.b = [[None]*8 for _ in range(8)]
        rows = fen.split()[0].split('/')
        for i, row in enumerate(rows):
            f = 0
            for ch in row:
                if ch.isdigit():
                    f += int(ch)
                else:
                    # row 0 = rank 8 -> board row index 7 - i? use row0=rank8
                    self.b[7-i][f] = ch
                    f += 1
        self.white = fen.split()[1] == 'w'
        self.castle = fen.split()[2]
        self.ep = fen.split()[3]

    def attacks(self, r, c, bywhite):
        # is square (r,c) attacked by color bywhite
        b = self.b
        # pawns
        dr = 1 if bywhite else -1  # white pawns attack upward (toward row7=rank8)
        for dc in (-1, 1):
            rr, cc = r+dr, c+dc
            if 0 <= rr < 8 and 0 <= cc < 8:
                p = b[rr][cc]
                if p and (p == 'P') == bywhite:
                    return True
        for dr, dc in [(-2,-1),(-2,1),(2,-1),(2,1),(-1,-2),(-1,2),(1,-2),(1,2)]:
            rr, cc = r+dr, c+dc
            if 0 <= rr < 8 and 0 <= cc < 8:
                p = b[rr][cc]
                if p and (p.upper() == 'N') == bywhite:
                    return True
        for dr, dc in [(-1,-1),(-1,1),(1,-1),(1,1)]:
            rr, cc = r+dr, c+dc
            while 0 <= rr < 8 and 0 <= cc < 8:
                p = b[rr][cc]
                if p:
                    if (p.upper() in ('B','Q')) == bywhite:
                        return True
                    break
                rr += dr; cc += dc
        for dr, dc in [(-1,0),(1,0),(0,-1),(0,1)]:
            rr, cc = r+dr, c+dc
            while 0 <= rr < 8 and 0 <= cc < 8:
                p = b[rr][cc]
                if p:
                    if (p.upper() in ('R','Q')) == bywhite:
                        return True
                    break
                rr += dr; cc += dc
        for dr, dc in [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]:
            rr, cc = r+dr, c+dc
            if 0 <= rr < 8 and 0 <= cc < 8:
                p = b[rr][cc]
                if p and (p.upper() == 'K') == bywhite:
                    return True
        return False

    def king_sq(self, white):
        k = 'K' if white else 'k'
        for r in range(8):
            for c in range(8):
                if self.b[r][c] == k:
                    return (r, c)

    def moves(self):
        ms = []
        white = self.white
        b = self.b
        for r in range(8):
            for c in range(8):
                p = b[r][c]
                if not p: continue
                if (p.upper() == 'P') == white:
                    dirn = 1 if white else -1
                    nr = r + dirn
                    promo_row = 7 if white else 0
                    if 0 <= nr < 8 and b[nr][c] is None:
                        ms.append((r,c,nr,c,None))
                        start = 1 if white else 6
                        if r == start and b[r+2*dirn][c] is None:
                            ms.append((r,c,r+2*dirn,c,'double'))
                    for dc in (-1,1):
                        nr2, nc2 = r+dirn, c+dc
                        if 0 <= nr2 < 8 and 0 <= nc2 < 8:
                            t = b[nr2][nc2]
                            if t and (t.upper() != 'P') == (not white) and ((t.isupper()) == white) != True:
                                pass
                            if t:
                                if (t.isupper() and not white) or (t.islower() and white):
                                    ms.append((r,c,nr2,nc2,None))
                            elif self.ep and self.ep[0] == chr(97+nc2) and self.ep[1] == str(8-nr2):
                                ms.append((r,c,nr2,nc2,'ep'))
                elif p.upper() == 'N':
                    for dr, dc in [(-2,-1),(-2,1),(2,-1),(2,1),(-1,-2),(-1,2),(1,-2),(1,2)]:
                        rr, cc = r+dr, c+dc
                        if 0 <= rr < 8 and 0 <= cc < 8:
                            t = b[rr][cc]
                            if t is None or (t.isupper() and not white) or (t.islower() and white):
                                ms.append((r,c,rr,cc,None))
                elif p.upper() == 'K':
                    for dr, dc in [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]:
                        rr, cc = r+dr, c+dc
                        if 0 <= rr < 8 and 0 <= cc < 8:
                            t = b[rr][cc]
                            if t is None or (t.isupper() and not white) or (t.islower() and white):
                                ms.append((r,c,rr,cc,None))
                else:
                    dirs = []
                    if p.upper() in ('B','Q'):
                        dirs += [(-1,-1),(-1,1),(1,-1),(1,1)]
                    if p.upper() in ('R','Q'):
                        dirs += [(-1,0),(1,0),(0,-1),(0,1)]
                    for dr, dc in dirs:
                        rr, cc = r+dr, c+dc
                        while 0 <= rr < 8 and 0 <= cc < 8:
                            t = b[rr][cc]
                            if t is None:
                                ms.append((r,c,rr,cc,None))
                            else:
                                if (t.isupper() and not white) or (t.islower() and white):
                                    ms.append((r,c,rr,cc,None))
                                break
                            rr += dr; cc += dc
        return ms

    def make(self, mv):
        r,c,nr,nc,flag = mv
        p = self.b[r][c]
        self.b[nr][nc] = p
        self.b[r][c] = None
        if flag == 'ep':
            # captured pawn is on same rank as origin, same file as dest
            cap_r = r
            self.b[cap_r][nc] = None
        if flag == 'double':
            pass
        self.white = not self.white

def perft(pos, d):
    if d == 0: return 1
    n = 0
    for mv in pos.moves():
        pos.make(mv)
        # legality: own king not attacked
        wk = pos.white
        ks = pos.king_sq(wk)
        legal = not pos.attacks(ks[0], ks[1], not wk)
        if legal:
            n += perft(pos, d-1)
        pos.make((mv[2],mv[3],mv[0],mv[1],None))  # crude undo? no
        break
    return n
