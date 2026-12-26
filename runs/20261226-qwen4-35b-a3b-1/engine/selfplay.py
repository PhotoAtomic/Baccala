import engine, random, sys, time

def sqstr(s):
    return chr(97+(s&7))+str(8-(s>>4))

def game(seed, maxmoves=300):
    random.seed(seed)
    engine.parse_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
    keys = []
    half = 0
    for ply in range(maxmoves):
        moves = engine.gen_legal_moves()
        if not moves:
            # checkmate or stalemate
            chk = engine.is_attacked(engine.king_sq[engine.side], -engine.side)
            return ("checkmate" if chk else "stalemate", ply)
        mv = random.choice(moves)
        engine.make(engine.encode(*mv))
        half += 1
        if half >= 100:
            return ("fifty", ply)
        keys.append(engine.key)
        # threefold
        if keys.count(engine.key) >= 3:
            return ("threefold", ply)
    return ("maxmoves", maxmoves)

t0 = time.time()
results = {}
for seed in range(50):
    r = game(seed)
    results[r[0]] = results.get(r[0], 0) + 1
print(results, "time", time.time()-t0)
