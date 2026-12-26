import engine, sys

def perft(depth):
    if depth == 0:
        return 1
    n = 0
    for mv in engine.gen_legal_moves():
        engine.make(engine.encode(*mv))
        if not engine.is_attacked(engine.king_sq[engine.side], -engine.side):
            n += perft(depth-1)
        engine.unmake(engine.encode(*mv))
    return n

engine.parse_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
for d in range(1, 5):
    print("startpos d%d:" % d, perft(d))

engine.parse_fen("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1")
exp = [48, 2039, 97862]
for d in range(1, 4):
    r = perft(d)
    print("kiwipete d%d:" % d, r, "expected", exp[d-1], "OK" if r==exp[d-1] else "FAIL")

engine.parse_fen("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1")
exp = [14, 191, 2812, 43238]
for d in range(1, 5):
    r = perft(d)
    print("pos3 d%d:" % d, r, "expected", exp[d-1], "OK" if r==exp[d-1] else "FAIL")

engine.parse_fen("r3k2r/Pppppppp/8/8/8/8/8/R3K2R b KQkq - 0 1")
print("promo-ish", perft(1))

engine.parse_fen("n1n5/PPPPpppp/8/8/8/8/k6N/8 w - - 0 1")
