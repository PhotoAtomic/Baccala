import subprocess, sys, time, random

# Independent slow move generator (board list, copy-based legality)
PIECE = {'P':1,'N':2,'B':3,'R':4,'Q':5,'K':6,'p':7,'n':8,'b':9,'r':10,'q':11,'k':12}
def parse_fen(fen):
    parts = fen.split()
    board = ['.']*64
    r, f = 7, 0
    for ch in parts[0]:
        if ch == '/': r -= 1; f = 0
        elif ch.isdigit(): f += int(ch)
        else: board[r*8+f] = ch; f += 1
    return board, parts[1], parts[2] if len(parts)>2 else '-', parts[3] if len(parts)>3 else '-', int(parts[4]) if len(parts)>4 else 0, int(parts[5]) if len(parts)>5 else 1

def sq_name(sq): return chr(97+(sq&7))+str((sq>>3)+1)
def sq_idx(s): return (int(s[1])-1)*8 + (ord(s[0])-97)

def is_white_piece(p): return p.isupper()
def is_black_piece(p): return p.islower()

def attacked(board, sq, by_white):
    f, r = sq & 7, sq >> 3
    # pawns
    if by_white:
        for df in (-1, 1):
            nf = f + df
            if 0 <= nf < 8 and r > 0 and board[(r-1)*8+nf] == 'P': return True
    else:
        for df in (-1, 1):
            nf = f + df
            if 0 <= nf < 8 and r < 7 and board[(r+1)*8+nf] == 'p': return True
    # knights
    for df, dr in ((1,2),(2,1),(2,-1),(1,-2),(-1,-2),(-2,-1),(-2,1),(-1,2)):
        nf, nr = f+df, r+dr
        if 0 <= nf < 8 and 0 <= nr < 8:
            p = board[nr*8+nf]
            if p != '.' and ((by_white and p=='N') or ((not by_white) and p=='n')): return True
    # king
    for df in (-1,0,1):
        for dr in (-1,0,1):
            if df==0 and dr==0: continue
            nf, nr = f+df, r+dr
            if 0 <= nf < 8 and 0 <= nr < 8:
                p = board[nr*8+nf]
                if p != '.' and ((by_white and p=='K') or ((not by_white) and p=='k')): return True
    # sliders
    for dirs, pieces in (((1,0),(-1,0),(0,1),(0,-1)), 'RQ' if by_white else 'rq'), (((1,1),(1,-1),(-1,1),(-1,-1)), 'BQ' if by_white else 'bq'):
        for df, dr in dirs:
            nf, nr = f+df, r+dr
            while 0 <= nf < 8 and 0 <= nr < 8:
                p = board[nr*8+nf]
                if p != '.':
                    if p in pieces: return True
                    break
                nf += df; nr += dr
    return False

def gen_legal(board, side, castling, ep):
    white = side == 'w'
    moves = []  # uci strings
    def own(p): return p != '.' and ((p.isupper()) == white)
    def opp(p): return p != '.' and ((p.isupper()) != white)
    for sq in range(64):
        p = board[sq]
        if not own(p): continue
        f, r = sq & 7, sq >> 3
        if p in 'Pp':
            d = 8 if white else -8
            start = 1 if white else 6
            promo_rank = 7 if white else 0
            one = sq + d
            if 0 <= one < 64 and board[one] == '.':
                if (one >> 3) == promo_rank:
                    for pr in 'qrbn': moves.append(sq_name(sq)+sq_name(one)+pr)
                else:
                    moves.append(sq_name(sq)+sq_name(one))
                    if r == start and board[sq + 2*d] == '.':
                        moves.append(sq_name(sq)+sq_name(sq+2*d))
            for df in (-1, 1):
                nf = f + df
                if not (0 <= nf < 8): continue
                to = sq + d + df
                if not (0 <= to < 64): continue
                if opp(board[to]):
                    if (to >> 3) == promo_rank:
                        for pr in 'qrbn': moves.append(sq_name(sq)+sq_name(to)+pr)
                    else:
                        moves.append(sq_name(sq)+sq_name(to))
                elif ep != '-' and sq_name(to) == ep:
                    moves.append(sq_name(sq)+sq_name(to))
        elif p in 'Nn':
            for df, dr in ((1,2),(2,1),(2,-1),(1,-2),(-1,-2),(-2,-1),(-2,1),(-1,2)):
                nf, nr = f+df, r+dr
                if 0 <= nf < 8 and 0 <= nr < 8:
                    to = nr*8+nf
                    if not own(board[to]): moves.append(sq_name(sq)+sq_name(to))
        elif p in 'BbRrQqKk':
            dirs = []
            if p in 'BbQq': dirs += [(1,1),(1,-1),(-1,1),(-1,-1)]
            if p in 'RrQq': dirs += [(1,0),(-1,0),(0,1),(0,-1)]
            if p in 'Kk': dirs += [(1,1),(1,-1),(-1,1),(-1,-1),(1,0),(-1,0),(0,1),(0,-1)]
            if p in 'Kk':
                # castling
                if white and sq == 4:
                    if 'K' in castling and board[5]=='.' and board[6]=='.' and board[7]=='R' and not attacked(board,4,False) and not attacked(board,5,False) and not attacked(board,6,False):
                        moves.append('e1g1')
                    if 'Q' in castling and board[3]=='.' and board[2]=='.' and board[1]=='.' and board[0]=='R' and not attacked(board,4,False) and not attacked(board,3,False) and not attacked(board,2,False):
                        moves.append('e1c1')
                if (not white) and sq == 60:
                    if 'k' in castling and board[61]=='.' and board[62]=='.' and board[63]=='r' and not attacked(board,60,True) and not attacked(board,61,True) and not attacked(board,62,True):
                        moves.append('e8g8')
                    if 'q' in castling and board[59]=='.' and board[58]=='.' and board[57]=='.' and board[56]=='r' and not attacked(board,60,True) and not attacked(board,59,True) and not attacked(board,58,True):
                        moves.append('e8c8')
            for df, dr in dirs:
                nf, nr = f+df, r+dr
                while 0 <= nf < 8 and 0 <= nr < 8:
                    to = nr*8+nf
                    if not own(board[to]):
                        moves.append(sq_name(sq)+sq_name(to))
                        if opp(board[to]) or p in 'Kk': break
                    else:
                        break
                    nf += df; nr += dr
    # filter by king safety using board copy
    legal = []
    for m in legal_filter(board, side, moves):
        legal.append(m)
    return legal

def apply(board, m):
    frm, to = sq_idx(m[:2]), sq_idx(m[2:4])
    nb = list(board)
    p = nb[frm]
    nb[frm] = '.'
    # ep capture detection: pawn moving diagonally to empty square
    if p in 'Pp' and (frm & 7) != (to & 7) and nb[to] == '.':
        nb[to + (-8 if p=='P' else 8)] = '.'
    if len(m) > 4:
        nb[to] = m[4].upper() if p.isupper() else m[4]
    else:
        nb[to] = p
    # castling
    if p in 'Kk' and abs(to - frm) == 2:
        if to == 6: nb[5] = nb[7]; nb[7] = '.'
        elif to == 2: nb[3] = nb[0]; nb[0] = '.'
        elif to == 62: nb[61] = nb[63]; nb[63] = '.'
        elif to == 58: nb[59] = nb[56]; nb[56] = '.'
    return nb

def legal_filter(board, side, moves):
    white = side == 'w'
    king = 'K' if white else 'k'
    res = []
    for m in moves:
        nb = apply(board, m)
        if king not in nb: continue
        if not attacked(nb, nb.index(king), by_white=(not white)):
            res.append(m)
    return res

def to_fen(board, side, castling, ep, half, full):
    rows = []
    for r in range(7, -1, -1):
        row = ''; empty = 0
        for f in range(8):
            p = board[r*8+f]
            if p == '.': empty += 1
            else:
                if empty: row += str(empty); empty = 0
                row += p
        if empty: row += str(empty)
        rows.append(row)
    return '/'.join(rows) + f" {side} {castling} {ep} {half} {full}"

def update_state(board, side, castling, ep, half, full, m):
    frm, to = sq_idx(m[:2]), sq_idx(m[2:4])
    p = board[frm]
    captured = board[to]
    is_ep = p in 'Pp' and (frm & 7) != (to & 7) and captured == '.'
    nb = apply(board, m)
    # castling rights
    c = set() if castling == '-' else set(castling)
    if p == 'K': c -= {'K','Q'}
    if p == 'k': c -= {'k','q'}
    for sq_, rights in ((0, {'Q'}), (7, {'K'}), (56, {'q'}), (63, {'k'})):
        if frm == sq_ or to == sq_: c -= rights
    if is_ep: c -= ({'Q'} if frm == 0 else set())  # not needed
    castling = ''.join(x for x in 'KQkq' if x in c) or '-'
    nep = '-'
    if p in 'Pp' and abs(to - frm) == 16:
        nep = sq_name((frm + to)//2)
    half = 0 if p in 'Pp' or captured != '.' or is_ep else half + 1
    return nb, ('b' if side == 'w' else 'w'), castling, nep, half, full + (1 if side == 'b' else 0)

def run_game(proc, fen, go_cmd, max_moves=200, label=''):
    board, side, castling, ep, half, full = parse_fen(fen)
    history = []
    for ply in range(max_moves):
        legal = gen_legal(board, side, castling, ep)
        if not legal:
            print(f"[{label}] game over at ply {ply} (no legal moves)")
            return True
        if half >= 100:
            print(f"[{label}] 50-move at ply {ply}")
            return True
        if history:
            pos = "position fen " + fen + " moves " + " ".join(history)
        else:
            pos = f"position fen {to_fen(board, side, castling, ep, half, full)}"
        proc.stdin.write(pos + "\n" + go_cmd + "\n"); proc.stdin.flush()
        t0 = time.time()
        while True:
            line = proc.stdout.readline()
            if not line:
                print(f"[{label}] ENGINE DIED at ply {ply}")
                return False
            line = line.strip()
            if line.startswith("bestmove"):
                break
            if time.time() - t0 > 30:
                print(f"[{label}] TIMEOUT waiting bestmove ply {ply}")
                return False
        parts = line.split()
        bm = parts[1] if len(parts) > 1 else "0000"
        if bm not in legal:
            print(f"[{label}] ILLEGAL MOVE {bm} at ply {ply}")
            print("  sent pos:", pos)
            print("  history sent:", history)
            print(f"  fen: {to_fen(board, side, castling, ep, half, full)}")
            print(f"  legal: {legal}")
            return False
        board, side, castling, ep, half, full = update_state(board, side, castling, ep, half, full, bm)
        history.append(bm)
    print(f"[{label}] reached max_moves {max_moves}")
    return True

if __name__ == '__main__':
    proc = subprocess.Popen([sys.executable, 'engine.py'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
    proc.stdin.write("uci\nisready\n"); proc.stdin.flush()
    for _ in range(2):
        print(proc.stdout.readline().strip())
    print(proc.stdout.readline().strip())
    ok = True
    ok &= run_game(proc, "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "go depth 3", label="startpos-depth3")
    ok &= run_game(proc, "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1", "go depth 3", label="kiwipete-depth3")
    proc.stdin.write("quit\n"); proc.stdin.flush()
    print("ALL OK" if ok else "FAILURES")
