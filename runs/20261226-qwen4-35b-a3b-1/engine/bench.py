import engine, time
engine.parse_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
engine.deadline = time.time() + 5
engine.qdeadline = engine.deadline
t0 = time.time()
b = engine.root_search(64)
print("move", engine.move_to_uci(b), "nodes", engine.nodes, "time", time.time()-t0)
