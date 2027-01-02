#!/usr/bin/env python3
import sys
import time
import random

class ChessEngine:
    def __init__(self):
        self.reset()

    def reset(self):
        self.board = [None] * 64
        self.turn = 'w'
        self.castling = {'K': False, 'Q': False, 'k': False, 'q': False}
        self.ep_square = None
        self.halfmove_clock = 0
        self.fullmove_number = 1
        self.nodes = 0
        self.stop = False
        self.start_time = 0
        self.time_limit = 0
        self.movetime = None
        self.threads = {}
        self.quit = False
        self.search_depth = 0
        self.game_history = []

    @staticmethod
    def sq(file, rank):
        return rank * 8 + file

    @staticmethod
    def file(s):
        return s & 7

    @staticmethod
    def rank(s):
        return s >> 3

    def parse_fen(self, fen):
        parts = fen.split()
        placement = parts[0]
        rows = placement.split('/')
        self.board = [None] * 64
        for r_idx, row in enumerate(rows):
            rank = 8 - r_idx
            file = 0
            for ch in row:
                if ch.isdigit():
                    file += int(ch)
                else:
                    if ch.isupper():
                        piece = ch
                    else:
                        piece = ch.lower()
                    idx = self.sq(file, rank - 1)
                    self.board[idx] = piece
                    file += 1
        self.turn = parts[1] if len(parts) > 1 else 'w'
        self.castling = {}
        if len(parts) > 2 and parts[2] != '-':
            for c in parts[2]:
                if c == 'K': self.castling['K'] = True
                elif c == 'Q': self.castling['Q'] = True
                elif c == 'k': self.castling['k'] = True
                elif c == 'q': self.castling['q'] = True
        self.ep_square = None
        if len(parts) > 3 and parts[3] != '-':
            ep_file = ord(parts[3][0]) - ord('a')
            ep_rank = int(parts[3][1]) - 1
            self.ep_square = self.sq(ep_file, ep_rank)
        self.halfmove_clock = int(parts[4]) if len(parts) > 4 else 0
        self.fullmove_number = int(parts[5]) if len(parts) > 5 else 1

    def to_fen(self):
        rows = []
        for r in range(7, -1, -1):
            row = ''
            empty = 0
            for f in range(8):
                p = self.board[self.sq(f, r)]
                if p is None:
                    empty += 1
                else:
                    if empty:
                        row += str(empty)
                        empty = 0
                    row += p
            if empty:
                row += str(empty)
            rows.append(row)
        placement = '/'.join(rows)
        castling = ''
        if self.castling.get('K'): castling += 'K'
        if self.castling.get('Q'): castling += 'Q'
        if self.castling.get('k'): castling += 'k'
        if self.castling.get('q'): castling += 'q'
        if not castling: castling = '-'
        ep = '-'
        if self.ep_square is not None:
            ep = chr(ord('a') + self.file(self.ep_square)) + str(self.rank(self.ep_square) + 1)
        return f"{placement} {self.turn} {castling} {ep} {self.halfmove_clock} {self.fullmove_number}"

    def is_attacked(self, square, by_color, board=None):
        if board is None:
            board = self.board
        if by_color == 'w':
            if square >= 8:
                f = square & 7
                if f > 0 and board[square - 9] == 'P': return True
                if f < 7 and board[square - 7] == 'P': return True
        else:
            if square < 56:
                f = square & 7
                if f > 0 and board[square + 7] == 'p': return True
                if f < 7 and board[square + 9] == 'p': return True
        knight = 'N' if by_color == 'w' else 'n'
        r, f = self.rank(square), self.file(square)
        for dr, df in ((1,2),(1,-2),(-1,2),(-1,-2),(2,1),(2,-1),(-2,1),(-2,-1)):
            nr, nf = r + dr, f + df
            if 0 <= nr < 8 and 0 <= nf < 8:
                if board[self.sq(nf, nr)] == knight: return True
        king = 'K' if by_color == 'w' else 'k'
        for dr in (-1,0,1):
            for df in (-1,0,1):
                if dr == 0 and df == 0: continue
                nr, nf = r + dr, f + df
                if 0 <= nr < 8 and 0 <= nf < 8:
                    if board[self.sq(nf, nr)] == king: return True
        rook = 'R' if by_color == 'w' else 'r'
        queen = 'Q' if by_color == 'w' else 'q'
        for dr, df in ((1,0),(-1,0),(0,1),(0,-1)):
            nr, nf = r + dr, f + df
            while 0 <= nr < 8 and 0 <= nf < 8:
                pc = board[self.sq(nf, nr)]
                if pc is not None:
                    if pc == rook or pc == queen: return True
                    break
                nr += dr; nf += df
        bishop = 'B' if by_color == 'w' else 'b'
        for dr, df in ((1,1),(1,-1),(-1,1),(-1,-1)):
            nr, nf = r + dr, f + df
            while 0 <= nr < 8 and 0 <= nf < 8:
                pc = board[self.sq(nf, nr)]
                if pc is not None:
                    if pc == bishop or pc == queen: return True
                    break
                nr += dr; nf += df
        return False

    def in_check(self, color, board=None):
        if board is None: board = self.board
        ks = self.find_king(color, board)
        if ks == -1: return True
        return self.is_attacked(ks, 'b' if color == 'w' else 'w', board)

    def find_king(self, color, board=None):
        if board is None: board = self.board
        target = 'K' if color == 'w' else 'k'
        for i in range(64):
            if board[i] == target: return i
        return -1

    def gen_moves(self):
        moves = []
        board = self.board
        turn = self.turn
        for s in range(64):
            p = board[s]
            if p is None: continue
            if turn == 'w' and p.islower(): continue
            if turn == 'b' and p.isupper(): continue
            if p == 'P' or p == 'p':
                self.gen_pawn(s, moves)
            elif p == 'N' or p == 'n':
                self.gen_knight(s, moves)
            elif p == 'B' or p == 'b':
                self.gen_slider(s, moves, 'B')
            elif p == 'R' or p == 'r':
                self.gen_slider(s, moves, 'R')
            elif p == 'Q' or p == 'q':
                self.gen_slider(s, moves, 'Q')
            elif p == 'K' or p == 'k':
                self.gen_king(s, moves)
        self.gen_castling(moves)
        return moves

    def gen_pawn(self, s, moves):
        board = self.board
        turn = self.turn
        r, f = self.rank(s), self.file(s)
        if turn == 'w':
            nr = r + 1
            if nr < 8:
                dest = self.sq(f, nr)
                if board[dest] is None:
                    if nr == 7:
                        for pc in ('Q','R','B','N'): moves.append(((s, dest), turn, pc))
                    else:
                        moves.append(((s, dest), turn, None))
                for df in (-1, 1):
                    nf = f + df
                    if 0 <= nf < 8:
                        dest = self.sq(nf, nr)
                        pc = board[dest]
                        if pc is not None and pc.islower():
                            if nr == 7:
                                for pp in ('Q','R','B','N'): moves.append(((s, dest), turn, pp))
                            else:
                                moves.append(((s, dest), turn, None))
                        elif pc is None and self.ep_square is not None and dest == self.ep_square:
                            moves.append(((s, dest), turn, None))
            if r == 1:
                dest2 = self.sq(f, 3)
                if board[dest2] is None and board[self.sq(f, 2)] is None:
                    moves.append(((s, dest2), turn, None))
        else:
            nr = r - 1
            if nr >= 0:
                dest = self.sq(f, nr)
                if board[dest] is None:
                    if nr == 0:
                        for pc in ('q','r','b','n'): moves.append(((s, dest), turn, pc))
                    else:
                        moves.append(((s, dest), turn, None))
                for df in (-1, 1):
                    nf = f + df
                    if 0 <= nf < 8:
                        dest = self.sq(nf, nr)
                        pc = board[dest]
                        if pc is not None and pc.isupper():
                            if nr == 0:
                                for pp in ('q','r','b','n'): moves.append(((s, dest), turn, pp))
                            else:
                                moves.append(((s, dest), turn, None))
                        elif pc is None and self.ep_square is not None and dest == self.ep_square:
                            moves.append(((s, dest), turn, None))
            if r == 6:
                dest2 = self.sq(f, 4)
                if board[dest2] is None and board[self.sq(f, 5)] is None:
                    moves.append(((s, dest2), turn, None))

    def gen_knight(self, s, moves):
        board = self.board
        turn = self.turn
        r, f = self.rank(s), self.file(s)
        for dr, df in ((1,2),(1,-2),(-1,2),(-1,-2),(2,1),(2,-1),(-2,1),(-2,-1)):
            nr, nf = r + dr, f + df
            if 0 <= nr < 8 and 0 <= nf < 8:
                dest = self.sq(nf, nr)
                pc = board[dest]
                if pc is None or (turn == 'w' and pc.islower()) or (turn == 'b' and pc.isupper()):
                    moves.append(((s, dest), turn, None))

    def gen_slider(self, s, moves, piece_type):
        board = self.board
        turn = self.turn
        r, f = self.rank(s), self.file(s)
        if piece_type == 'B':
            dirs = [(1,1),(1,-1),(-1,1),(-1,-1)]
        elif piece_type == 'R':
            dirs = [(1,0),(-1,0),(0,1),(0,-1)]
        else:
            dirs = [(1,1),(1,-1),(-1,1),(-1,-1),(1,0),(-1,0),(0,1),(0,-1)]
        for dr, df in dirs:
            nr, nf = r + dr, f + df
            while 0 <= nr < 8 and 0 <= nf < 8:
                dest = self.sq(nf, nr)
                pc = board[dest]
                if pc is None:
                    moves.append(((s, dest), turn, None))
                else:
                    if (turn == 'w' and pc.islower()) or (turn == 'b' and pc.isupper()):
                        moves.append(((s, dest), turn, None))
                    break
                nr += dr; nf += df

    def gen_king(self, s, moves):
        board = self.board
        turn = self.turn
        r, f = self.rank(s), self.file(s)
        for dr in (-1,0,1):
            for df in (-1,0,1):
                if dr == 0 and df == 0: continue
                nr, nf = r + dr, f + df
                if 0 <= nr < 8 and 0 <= nf < 8:
                    dest = self.sq(nf, nr)
                    pc = board[dest]
                    if pc is None or (turn == 'w' and pc.islower()) or (turn == 'b' and pc.isupper()):
                        moves.append(((s, dest), turn, None))

    def gen_castling(self, moves):
        board = self.board
        turn = self.turn
        if turn == 'w':
            if self.castling.get('K') and board[4] == 'K' and board[7] == 'R' and board[5] is None and board[6] is None:
                if not self.is_attacked(4, 'b') and not self.is_attacked(5, 'b') and not self.is_attacked(6, 'b'):
                    moves.append(((4, 6), turn, 'K'))
            if self.castling.get('Q') and board[4] == 'K' and board[0] == 'R' and board[1] is None and board[2] is None and board[3] is None:
                if not self.is_attacked(4, 'b') and not self.is_attacked(3, 'b') and not self.is_attacked(2, 'b'):
                    moves.append(((4, 2), turn, 'Q'))
        else:
            if self.castling.get('k') and board[60] == 'k' and board[63] == 'r' and board[61] is None and board[62] is None:
                if not self.is_attacked(60, 'w') and not self.is_attacked(61, 'w') and not self.is_attacked(62, 'w'):
                    moves.append(((60, 62), turn, 'k'))
            if self.castling.get('q') and board[60] == 'k' and board[56] == 'r' and board[57] is None and board[58] is None and board[59] is None:
                if not self.is_attacked(60, 'w') and not self.is_attacked(59, 'w') and not self.is_attacked(58, 'w'):
                    moves.append(((60, 58), turn, 'q'))

    def make_move(self, move):
        frm, to = move[0]
        promo = move[2]
        board = self.board
        piece = board[frm]
        captured = board[to]
        state = {
            'ep': self.ep_square,
            'castling': dict(self.castling),
            'halfmove': self.halfmove_clock,
            'fullmove': self.fullmove_number,
            'turn': self.turn,
            'board': board[:]
        }
        # Handle castling (detect by king moving 2 squares)
        is_castling = (piece == 'K' or piece == 'k') and abs(to - frm) == 2
        if is_castling:
            if piece == 'K':
                if to == 6:  # e1g1
                    board[5] = board[7]
                    board[7] = None
                else:  # e1c1
                    board[3] = board[0]
                    board[0] = None
            else:
                if to == 62:  # e8g8
                    board[61] = board[63]
                    board[63] = None
                else:  # e8c8
                    board[59] = board[56]
                    board[56] = None
        
        board[frm] = None
        if promo and not is_castling:
            if piece == 'P': board[to] = 'Q'
            elif piece == 'p': board[to] = 'q'
        else:
            board[to] = piece
        if piece == 'P' and self.ep_square is not None and to == self.ep_square and self.file(to) != self.file(frm):
            cap_sq = self.sq(self.file(to), self.rank(frm))
            board[cap_sq] = None
        if piece == 'K':
            self.castling['K'] = False
            self.castling['Q'] = False
        elif piece == 'k':
            self.castling['k'] = False
            self.castling['q'] = False
        elif piece == 'R':
            if frm == 0: self.castling['Q'] = False
            if frm == 7: self.castling['K'] = False
        elif piece == 'r':
            if frm == 56: self.castling['q'] = False
            if frm == 63: self.castling['k'] = False
        if to == 0: self.castling['Q'] = False
        if to == 7: self.castling['K'] = False
        if to == 56: self.castling['q'] = False
        if to == 63: self.castling['k'] = False
        self.ep_square = None
        if piece == 'P' and abs(to - frm) == 16:
            self.ep_square = (frm + to) // 2
        if piece in ('P','p') or captured is not None:
            self.halfmove_clock = 0
        else:
            self.halfmove_clock += 1
        if self.turn == 'b': self.fullmove_number += 1
        self.turn = 'b' if self.turn == 'w' else 'w'
        return state

    def unmake_move(self, move, state):
        self.board = state['board']
        self.ep_square = state['ep']
        self.castling = state['castling']
        self.halfmove_clock = state['halfmove']
        self.fullmove_number = state['fullmove']
        self.turn = state['turn']

    def legal_moves(self):
        moves = self.gen_moves()
        legal = []
        turn = self.turn
        for move in moves:
            state = self.make_move(move)
            if not self.in_check(turn):
                legal.append(move)
            self.unmake_move(move, state)
        return legal

    def evaluate(self):
        mat = {'P':100,'N':320,'B':330,'R':500,'Q':900}
        score = 0
        for i in range(64):
            p = self.board[i]
            if p is None: continue
            if p == 'K' or p == 'k':
                continue
            val = mat[p.upper()] if p.isupper() else -mat[p.upper()]
            score += val
        def doubled_pawns(pawns):
            files = [0]*8
            for p in pawns: files[self.file(p)] += 1
            return sum(1 for x in files if x > 1)
        wpawns = [i for i in range(64) if self.board[i] == 'P']
        bpawns = [i for i in range(64) if self.board[i] == 'p']
        score -= 15 * doubled_pawns(wpawns)
        score += 15 * doubled_pawns(bpawns)
        wb = sum(1 for i in range(64) if self.board[i] == 'B')
        bb = sum(1 for i in range(64) if self.board[i] == 'b')
        if wb >= 2: score += 30
        if bb >= 2: score -= 30
        return score if self.turn == 'w' else -score

    def search(self, depth, alpha, beta):
        self.nodes += 1
        moves = self.legal_moves()
        if not moves:
            if self.in_check(self.turn): return -99999
            return 0
        if depth <= 0:
            return self.evaluate()
        moves.sort(key=lambda m: (self.board[m[0][1]] is not None), reverse=True)
        best = -99999
        for move in moves:
            state = self.make_move(move)
            score = -self.search(depth-1, -beta, -alpha)
            self.unmake_move(move, state)
            if score > best: best = score
            if score > alpha: alpha = score
            if alpha >= beta: break
        return best

    def think(self):
        moves = self.legal_moves()
        if not moves: return None
        best = moves[0]
        start = time.time()
        if self.movetime:
            limit = self.movetime * 0.001
            for d in range(1, 6):
                score, bm = self.search_depth_first(d, start, start + limit)
                if bm: best = bm
                if time.time() > start + limit * 0.85: break
        else:
            for d in range(1, 5):
                score, bm = self.search_depth_first(d, start, None)
                if bm: best = bm
        return best

    def search_depth_first(self, depth, start, deadline):
        alpha = -99999
        beta = 99999
        moves = self.legal_moves()
        if not moves:
            if self.in_check(self.turn): return (-99999, None)
            return (0, None)
        if depth <= 0:
            return (self.evaluate(), moves[0])
        moves.sort(key=lambda m: (self.board[m[0][1]] is not None), reverse=True)
        best_score = -99999
        best_move = moves[0]
        for move in moves:
            state = self.make_move(move)
            score = -self.search(depth-1, -beta, -alpha)
            self.unmake_move(move, state)
            if score > best_score:
                best_score = score
                best_move = move
            if score > alpha: alpha = score
        return (best_score, best_move)

    def flush(self):
        if self.buf:
            sys.stdout.write('\n'.join(self.buf) + '\n')
            sys.stdout.flush()
            self.buf = []

    def uci(self):
        while True:
            line = sys.stdin.readline()
            if not line: break
            line = line.strip()
            if not line: continue
            parts = line.split()
            if not parts: continue
            cmd = parts[0]
            if cmd == 'uci':
                self.buf = []
                self.buf.append('id name BaccaEngine v1.0')
                self.buf.append('id author Team')
                self.buf.append('uciok')
                self.flush()
            elif cmd == 'isready':
                self.buf.append('readyok')
                self.flush()
            elif cmd == 'ucinewgame':
                self.reset()
            elif cmd == 'position':
                if len(parts) >= 2 and parts[1] == 'startpos':
                    fen = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1'
                    self.parse_fen(fen)
                    if len(parts) > 3 and parts[2] == 'moves':
                        for mv in parts[3:]:
                            self.push_uci(mv)
                elif len(parts) >= 2 and parts[1] == 'fen':
                    fen = ' '.join(parts[2:8])
                    self.parse_fen(fen)
                    if len(parts) > 8 and parts[8] == 'moves':
                        for mv in parts[9:]:
                            self.push_uci(mv)
            elif cmd == 'go':
                self.handle_go(parts[1:])
            elif cmd == 'quit':
                self.buf.append('bestmove 0000')
                self.buf.append('quit')
                self.flush()
                break
            sys.stdout.flush()

    def push_uci(self, mv):
        if len(mv) not in (4,5): return
        frm = self.uci_to_sq(mv[0:2])
        to = self.uci_to_sq(mv[2:4])
        promo = mv[4].upper() if len(mv) == 5 else None
        move = ((frm, to), self.turn, promo)
        legal = self.legal_moves()
        found = None
        for m in legal:
            if m[0][0] == frm and m[0][1] == to and (m[2] or None) == promo:
                found = m
                break
        if found is None:
            return
        self.make_move(found)
        if not hasattr(self, 'game_history'):
            self.game_history = []
        self.game_history.append(self.to_fen())

    def uci_to_sq(self, s):
        file = ord(s[0]) - ord('a')
        rank = int(s[1]) - 1
        return self.sq(file, rank)

    def handle_go(self, args):
        wtime = btime = winc = binc = 0
        movetime = None
        depth = 0
        i = 0
        while i < len(args):
            a = args[i]
            if a == 'wtime':
                wtime = int(args[i+1]); i += 2
            elif a.startswith('wtime'):
                wtime = int(a[5:]); i += 1
            elif a == 'btime':
                btime = int(args[i+1]); i += 2
            elif a.startswith('btime'):
                btime = int(a[5:]); i += 1
            elif a == 'winc':
                winc = int(args[i+1]); i += 2
            elif a.startswith('winc'):
                winc = int(a[4:]); i += 1
            elif a == 'binc':
                binc = int(args[i+1]); i += 2
            elif a.startswith('binc'):
                binc = int(a[4:]); i += 1
            elif a == 'movetime':
                movetime = int(args[i+1]); i += 2
            elif a.startswith('movetime'):
                movetime = int(a[8:]); i += 1
            elif a == 'depth':
                depth = int(args[i+1]); i += 2
            elif a.startswith('depth'):
                depth = int(a[5:]); i += 1
            else:
                i += 1
        self.stop = False
        if movetime is not None:
            self.movetime = movetime
            self.time_limit = movetime * 0.001
        elif depth > 0:
            self.movetime = None
            self.time_limit = 0
        else:
            rem = wtime if self.turn == 'w' else btime
            inc = winc if self.turn == 'w' else binc
            if rem <= 0:
                self.movetime = 1000
            else:
                if rem < 2000:
                    self.movetime = max(100, rem - inc)
                else:
                    self.movetime = rem * 0.05 + 100
            self.movetime = min(self.movetime, rem + inc)
            self.time_limit = self.movetime * 0.001
        start = time.time()
        legal = self.legal_moves()
        if not legal:
            sys.stdout.write('bestmove 0000\n')
            sys.stdout.flush()
            return
        best = legal[0]
        for d in range(1, 6):
            score, bm = self.search_depth_first(d, start, start + self.time_limit)
            if bm is not None:
                best = bm
            if time.time() - start > self.time_limit * 0.9:
                break
        sys.stdout.write(f'bestmove {self.move_to_uci(best)}\n')
        sys.stdout.flush()

    def move_to_uci(self, move):
        frm, to = move[0]
        s = chr(ord('a') + self.file(frm)) + str(self.rank(frm) + 1)
        s += chr(ord('a') + self.file(to)) + str(self.rank(to) + 1)
        if move[2]: s += move[2]
        return s

if __name__ == '__main__':
    eng = ChessEngine()
    eng.uci()
