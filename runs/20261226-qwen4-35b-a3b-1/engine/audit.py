import subprocess, time, random, engine as E

def uci_of(mv):
    return E.sq_str(mv[0]) + E.sq_str(mv[1]) + ({2:'n',3:'b',4:'r',5:'q'}.get(mv[2],''))

def truly_legal(hist):
    E.reset_state()
    for ms in hist:
        mv = E.parse_move_str(ms, E.gen_legal_moves())
        E.make(E.encode(*mv))
    res = []
    side0 = E.side
    for mv in E.gen_legal_moves():
        m = E.encode(*mv)
        E.make(m)
        # mover is -side0 (side flipped after make)
        if not E.is_attacked(E.king_sq[-E.side], E.side):
            res.append(uci_of(mv))
        E.unmake(m)
    return res

def run_audit(seeds, plies=120, movetime=15):
    p = subprocess.Popen(['python3','engine.py'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    def send(cmd):
        p.stdin.write(cmd + "\n"); p.stdin.flush()
    def rl(prefix, timeout=30):
        t0 = time.time()
        while time.time() - t0 < timeout:
            line = p.stdout.readline()
            if not line: return None
            if line.startswith(prefix): return line
        return None
    send("uci"); rl("uciok")
    bad = 0
    for game, seed in enumerate(seeds):
        send("ucinewgame")
        random.seed(seed)
        history = []
        for ply in range(plies):
            poscmd = "position startpos moves " + " ".join(history) if history else "position startpos"
            send(poscmd)
            send("go movetime %d" % movetime)
            line = rl("bestmove")
            if line is None:
                print("timeout game", game, "ply", ply); break
            bm = line.split()[1]
            legal = truly_legal(history)
            if not legal:
                if bm != "0000":
                    bad += 1; print("TERMINAL issue game", game, "ply", ply, bm)
                break
            if bm not in legal:
                bad += 1
                print("ILLEGAL game", game, "ply", ply, bm)
                print("  legal:", legal[:8])
                break
            history.append(bm)
    send("quit")
    try: p.wait(timeout=5)
    except Exception: p.kill()
    err = p.stderr.read()
    if err: print("ERR:", err[-300:])
    return bad

if __name__ == "__main__":
    bad = run_audit(range(600, 610))
    print("total bad:", bad)
