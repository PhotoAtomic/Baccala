#!/usr/bin/env python3
"""Baccalà: a model is as smart as the chess engine it can write.

Commands (run from the repository root, see README.md and PROTOCOL.md):
  bench                          measure this machine (Stockfish bench, 1 thread) -> time-control factor
  match A B --games N [--tc dev|official]   play two anchors/engines against each other (calibration, debugging)
  calibrate                      measure the sub-1320 anchors against Stockfish UCI_Elo 1320 (writes anchors.json)
  generate --model M --run DIR   let a model write runs/DIR/engine/engine.py through the agent loop
  rate --run DIR                 gauntlet of the engine against the anchors -> Elo with 95% interval (runs/DIR/rating.json)
"""
import urllib.error
import argparse, datetime, hashlib, json, math, os, pathlib, re, shlex, statistics, subprocess, sys, time, urllib.request

ROOT = pathlib.Path(__file__).resolve().parent
IMAGE = os.environ.get("BACCALA_IMAGE", "ghcr.io/photoatomic/baccala:0.1")   # or a local build (container/Containerfile)
PROTOCOL = "0.1"
REF_NPS = 2_000_000          # Stockfish 19 bench, 1 thread, on the reference machine (GEEKOM A9 Mega, Ryzen AI Max+ 395)
TC = {"official": (120.0, 1.0), "dev": (10.0, 0.1)}   # seconds + increment at REF_NPS; official = Stockfish UCI_Elo calibration TC
CPUSET = os.environ.get("BACCALA_CPUSET", "0-15")     # one logical CPU per physical core on the reference machine
SF = "/opt/baccala/private/stockfish"
SERVER_CONTAINERS = set(filter(None, os.environ.get("BACCALA_SERVER_CONTAINERS", "").split(",")))   # containers allowed during idle checks (the model server)


def ncpus():
    n = 0
    for part in CPUSET.split(","):
        lo, _, hi = part.partition("-")
        n += int(hi or lo) - int(lo) + 1
    return n


def podman(args, mounts=(), check=True, capture=True, timeout=None):
    cmd = ["podman", "run", "--rm", "--init", "--network", "none", "--cpuset-cpus", CPUSET, "--memory", "24g", "--pids-limit", "4096"]
    for host, guest, mode in mounts:
        cmd += ["-v", f"{host}:{guest}:{mode},Z"]
    return subprocess.run(cmd + [IMAGE] + args, check=check, capture_output=capture, text=True, timeout=timeout)


# ---------------------------------------------------------------- machine speed
def bench(_=None):
    nps = []
    for _ in range(3):
        out = podman(["sh", "-c", f"{SF} bench 2>&1"]).stdout
        nps.append(int(re.search(r"Nodes/second\s*:\s*(\d+)", out).group(1)))
    med = statistics.median(nps)
    res = {"nps_runs": nps, "nps": med, "ref_nps": REF_NPS, "factor": round(REF_NPS / med, 3),
           "date": datetime.date.today().isoformat(), "cpu": cpu_name()}
    (ROOT / "machine.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res))
    return res


def cpu_name():
    for line in open("/proc/cpuinfo"):
        if line.startswith("model name"):
            return line.split(":", 1)[1].strip()
    return "?"


def factor():
    p = ROOT / "machine.json"
    return json.loads(p.read_text())["factor"] if p.exists() else bench()["factor"]


def tc_string(kind):
    base, inc = TC[kind]
    f = factor()
    return f"{base * f:.2f}+{inc * f:.3f}"


# ---------------------------------------------------------------- anchors
def anchors():
    return json.loads((ROOT / "anchors.json").read_text())["anchors"]


def engine_args(spec, run_dir=None):
    """Anchor id or 'candidate' -> fastchess -engine arguments."""
    if spec == "candidate":
        return ["-engine", "name=candidate", "cmd=player", "args=/engine/engine.py", "timemargin=200"]
    a = {x["id"]: x for x in anchors()}[spec]
    args = ["-engine", f"name={a['id']}"]
    if a["kind"] == "random":
        args += ["cmd=python3", "args=/opt/baccala/private/anchors/random_mover.py"]
    elif a["kind"] == "binary":
        args += [f"cmd={a['cmd']}"]
    elif a["kind"] == "minimax":
        args += ["cmd=python3", f"args=/opt/baccala/private/anchors/minimax.py {a['depth']} {a.get('noise', 0)}"]
    else:
        args += [f"cmd={SF}", "option.Threads=1", "option.Hash=16"]
        for k, v in a.get("options", {}).items():
            args.append(f"option.{k}={v}")
        if a.get("nodes"):
            args.append(f"nodes={a['nodes']}")
    return args


def match(a, b, games, tc="dev", run_dir=None, out_dir=None, concurrency=None, seed=None):
    """Play games/2 openings x 2 colours. Returns per-game list from the PGN."""
    out_dir = pathlib.Path(out_dir or ROOT / "matches" / f"{time.strftime('%Y%m%d-%H%M%S')}-{a}-{b}")
    out_dir.mkdir(parents=True, exist_ok=True)
    mounts = [(str(out_dir), "/out", "rw")]
    if run_dir:
        mounts.append((str(pathlib.Path(run_dir) / "engine"), "/engine", "ro"))
    rounds = max(1, games // 2)
    concurrency = concurrency or ncpus()
    seed = seed if seed is not None else int(hashlib.sha256(f"{a}{b}{games}".encode()).hexdigest()[:8], 16)
    args = (["fastchess"] + engine_args(a) + engine_args(b) +
            ["-each", f"tc={tc_string(tc)}", "-openings", "file=/opt/baccala/book/8moves_v3.pgn", "format=pgn", "order=random",
             "-srand", str(seed), "-rounds", str(rounds), "-games", "2", "-repeat", "-recover",
             "-concurrency", str(min(concurrency, rounds * 2)), "-maxmoves", "200",
             "-pgnout", "file=/out/games.pgn", "-log", "file=/out/fastchess.log", "level=warn"])
    t0 = time.time()
    proc = podman(args, mounts, check=False)
    (out_dir / "stdout.txt").write_text(proc.stdout + proc.stderr)
    res = parse_pgn(out_dir / "games.pgn")
    summary = {"a": a, "b": b, "tc": tc, "tc_string": tc_string(tc), "games": len(res), "seconds": round(time.time() - t0),
               "score_a": score(res, a), "results": res}
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


def parse_pgn(path):
    games, cur = [], {}
    if not path.exists():
        return games
    for line in path.read_text(errors="replace").splitlines():
        m = re.match(r'\[(\w+) "(.*)"\]', line)
        if m:
            if m.group(1) == "Event" and cur:
                games.append(cur); cur = {}
            cur[m.group(1)] = m.group(2)
    if cur:
        games.append(cur)
    return [{"white": g.get("White"), "black": g.get("Black"), "result": g.get("Result"), "termination": g.get("Termination", ""),
             "plies": g.get("PlyCount")} for g in games]


def points(game, name):
    r = game["result"]
    if r == "1/2-1/2":
        return 0.5
    if r == "1-0":
        return 1.0 if game["white"] == name else 0.0
    if r == "0-1":
        return 1.0 if game["black"] == name else 0.0
    return None


def score(results, name):
    p = [points(g, name) for g in results]
    p = [x for x in p if x is not None]
    return {"points": sum(p), "games": len(p), "wins": p.count(1.0), "draws": p.count(0.5), "losses": p.count(0.0)}


# ---------------------------------------------------------------- Elo
def elo_mle(rows):
    """rows: [(anchor_elo, points, games)] -> (elo, half-width of the 95% interval). Draws count as half points."""
    rows = [r for r in rows if r[2] > 0]
    if not rows:
        return None, None
    exp = lambda x, ra: 1 / (1 + 10 ** ((ra - x) / 400))
    f = lambda x: sum(pts - n * exp(x, ra) for ra, pts, n in rows)
    lo, hi = -1000.0, 4000.0
    if f(lo) < 0:
        return lo, None
    if f(hi) > 0:
        return hi, None
    for _ in range(100):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if f(mid) > 0 else (lo, mid)
    x = (lo + hi) / 2
    info = sum(n * exp(x, ra) * (1 - exp(x, ra)) for ra, _, n in rows) * (math.log(10) / 400) ** 2
    return round(x), round(1.96 / math.sqrt(info)) if info > 0 else None


def fit_ratings(pairs, fixed):
    """Joint maximum likelihood of the unknown ratings. pairs: [(a, b, points_a, games)], fixed: {id: elo}."""
    ids = sorted({x for p in pairs for x in p[:2]} - set(fixed))
    r = {i: 1000.0 for i in ids} | dict(fixed)
    for _ in range(20000):
        grad = {i: 0.0 for i in ids}
        for a, b, pts, n in pairs:
            e = 1 / (1 + 10 ** ((r[b] - r[a]) / 400))
            if a in grad: grad[a] += pts - n * e
            if b in grad: grad[b] -= pts - n * e
        for i in ids:
            r[i] += 2.0 * grad[i]
        if max(map(abs, grad.values()), default=0) < 1e-4:
            break
    return {i: round(r[i]) for i in ids}


def calibrate(args):
    """Play neighbouring anchors (distance 1 and 2 in the ladder), then fit the unknown Elo with Stockfish's levels fixed.
    Pairs that include a Stockfish UCI_Elo anchor are played at the official time control (its Elo is calibrated there);
    pairs of fixed-depth anchors are time-independent and use the fast one."""
    data = json.loads((ROOT / "anchors.json").read_text())
    ladder = sorted((a for a in data["anchors"] if a["kind"] != "stockfish-full"), key=lambda a: a["order"])   # the ceiling gate is never calibrated
    fixed = {a["id"]: a["elo"] for a in ladder if a.get("elo_source") == "stockfish"}
    checks = {a["id"]: a["elo"] for a in ladder if a.get("elo_source") == "ccrl"}   # fitted freely, compared afterwards
    log = ROOT / "calibration.jsonl"
    done = {(x["a"], x["b"]) for x in map(json.loads, open(log))} if log.exists() else set()
    for i, a in enumerate(ladder):
        for b in ladder[i + 1:i + 3]:
            if (a["id"], b["id"]) in done or (a["id"] in fixed and b["id"] in fixed):
                continue
            timed = set(fixed) | set(checks)   # engines that use the clock: their pairs need the official time control
            tc = "official" if (a["id"] in timed or b["id"] in timed) else "dev"
            if args.only and tc != args.only:
                continue
            s = match(a["id"], b["id"], args.games, tc=tc, out_dir=ROOT / "calibration" / f"{a['id']}-{b['id']}")
            row = {"a": a["id"], "b": b["id"], "tc": tc, **s["score_a"], "date": datetime.date.today().isoformat()}
            with open(log, "a") as f:
                f.write(json.dumps(row) + "\n")
            print(json.dumps(row), flush=True)
    pairs = [(x["a"], x["b"], x["points"], x["games"]) for x in map(json.loads, open(log))]
    est = fit_ratings(pairs, fixed)
    for i, ref in checks.items():
        if i in est:
            print(f"check {i}: fitted {est[i]} vs published {ref} (difference {est[i] - ref:+d})")
            data.setdefault("checks", {})[i] = {"fitted": est.pop(i), "published": ref, "date": datetime.date.today().isoformat()}
    for a in ladder:
        if a["id"] in est:
            a["elo"], a["elo_source"] = est[a["id"]], f"fitted from calibration.jsonl ({len(pairs)} pairs) on {datetime.date.today()}"
    (ROOT / "anchors.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    print(json.dumps(est))


# ---------------------------------------------------------------- agent loop
TOOLS = [
    {"type": "function", "function": {"name": "write_file", "description": "Create or overwrite a file in your workspace (the engine must be engine.py).",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "content": {"type": "string"}}, "required": ["path", "content"]}}},
    {"type": "function", "function": {"name": "read_file", "description": "Read a file from your workspace.",
     "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "run", "description": "Run a shell command in your workspace (Linux, Python 3 standard library only, no network, 120 s limit). Use it to test your engine, e.g. printf 'uci\\nisready\\nposition startpos\\ngo wtime 10000 btime 10000\\n' | python3 engine.py",
     "parameters": {"type": "object", "properties": {"command": {"type": "string"}}, "required": ["command"]}}},
    {"type": "function", "function": {"name": "test_match", "description": "Play a short match of your current engine.py against a reference opponent at a fast time control and get the score, losses by illegal move, crash or timeout, and the end of one lost game. Limited number of calls.",
     "parameters": {"type": "object", "properties": {"opponent": {"type": "string", "enum": ["random", "weak", "stockfish1320"]}, "games": {"type": "integer", "minimum": 2, "maximum": 10}}, "required": ["opponent", "games"]}}},
    {"type": "function", "function": {"name": "finish", "description": "Declare the engine finished. Your engine.py at this moment is the one that will be rated.",
     "parameters": {"type": "object", "properties": {"summary": {"type": "string"}}, "required": ["summary"]}}},
]
TURN_TOKENS = 32768   # completion tokens per answer (reasoning included)
STALL_SECONDS = 900   # no token for this long = stalled server (a cold prefill of the whole context stays well below)
TEST_OPPONENTS = {"random": "random", "weak": "mm2", "stockfish1320": "sf1320"}


def sandbox_run(work, command, timeout=120):
    try:
        p = podman(["sh", "-c", f"cd /work && exec setpriv --reuid 2000 --regid 2000 --clear-groups --no-new-privs env -i PATH=/usr/bin HOME=/tmp timeout {timeout} sh -c {shlex.quote(command)}"],
                   [(str(work), "/work", "rw")], check=False, timeout=timeout + 30)
        out = (p.stdout + p.stderr)
        return f"exit code {p.returncode}\n{out[-6000:]}"
    except subprocess.TimeoutExpired:
        return "timed out"


def safe_path(work, rel):
    p = (work / rel).resolve()
    if work.resolve() not in p.parents and p != work.resolve():
        raise ValueError("path outside the workspace")
    return p


def chat(endpoint, model, messages, max_tokens, progress=None):
    """Streaming call; assembles content, reasoning and tool calls. Writes live progress to `progress` (path)."""
    body = {"model": model, "messages": messages, "tools": TOOLS, "max_tokens": max_tokens, "stream": True,
            "stream_options": {"include_usage": True}}
    req = urllib.request.Request(f"{endpoint}/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
    msg, calls, usage, n, t0 = {"content": "", "reasoning_content": ""}, {}, {}, 0, time.time()
    last = time.time()   # a server that keeps the stream open without producing tokens is stalled
    with urllib.request.urlopen(req, timeout=STALL_SECONDS) as resp:
        for raw in resp:
            if time.time() - last > STALL_SECONDS:
                raise TimeoutError(f"no tokens for {STALL_SECONDS} s")
            line = raw.decode(errors="replace").strip()
            if not line.startswith("data:") or line == "data: [DONE]":
                continue
            ev = json.loads(line[5:])
            usage = ev.get("usage") or usage
            for ch in ev.get("choices", []):
                d = ch.get("delta", {})
                for k in ("content", "reasoning_content"):
                    if d.get(k):
                        msg[k] += d[k]; n += 1; last = time.time()
                for tc in d.get("tool_calls") or []:
                    c = calls.setdefault(tc.get("index", 0), {"id": "", "type": "function", "function": {"name": "", "arguments": ""}})
                    c["id"] = tc.get("id") or c["id"]
                    f = tc.get("function") or {}
                    c["function"]["name"] += f.get("name") or ""
                    c["function"]["arguments"] += f.get("arguments") or ""
                    n += 1; last = time.time()
            if progress and n % 200 == 0:
                pathlib.Path(progress).write_text(f"{n} chunks, {n / max(time.time() - t0, 1):.1f}/s\n")
    if calls:
        msg["tool_calls"] = [calls[i] for i in sorted(calls)]
    usage.setdefault("completion_tokens", n)
    return {"choices": [{"message": msg}], "usage": usage, "seconds": round(time.time() - t0, 1)}


def chat_anthropic(model, messages, max_tokens, progress=None):
    """Same contract as chat() for Claude models, through the official Anthropic SDK (venv .venv-claude).
    Strict track: the model's default effort and thinking; earlier thinking blocks are not sent back (all of them are
    removed, which the API allows), no fallback model; prompt caching only lowers the cost."""
    import anthropic
    key = (pathlib.Path.home() / ".config/baccala/anthropic.key").read_text().strip()
    client = anthropic.Anthropic(api_key=key, max_retries=4, timeout=3600)
    tools = [{"name": t["function"]["name"], "description": t["function"]["description"], "input_schema": t["function"]["parameters"]} for t in TOOLS]
    msgs = []
    for m in messages:   # OpenAI-style history -> Anthropic messages (tool results and follow-up text merged into one user turn)
        if m["role"] == "assistant":
            blocks = [{"type": "text", "text": m["content"]}] if m.get("content") else []
            blocks += [{"type": "tool_use", "id": c["id"], "name": c["function"]["name"], "input": json.loads(c["function"]["arguments"] or "{}")}
                       for c in m.get("tool_calls") or []]
            msgs.append({"role": "assistant", "content": blocks or [{"type": "text", "text": "(no answer)"}]})
            continue
        block = ({"type": "tool_result", "tool_use_id": m["tool_call_id"], "content": m["content"]} if m["role"] == "tool"
                 else {"type": "text", "text": m["content"]})
        if msgs and msgs[-1]["role"] == "user":
            msgs[-1]["content"].append(block)
        else:
            msgs.append({"role": "user", "content": [block]})
    t0 = time.time()
    try:
        return _anthropic_turn(client, model, tools, msgs, max_tokens, progress, t0)
    except anthropic.APIError as e:   # the harness retries and then stops with "server error (...)"
        raise ConnectionError(f"{type(e).__name__}: {e}") from e


def _anthropic_turn(client, model, tools, msgs, max_tokens, progress, t0):
    with client.messages.stream(model=model, max_tokens=max_tokens, tools=tools, messages=msgs, cache_control={"type": "ephemeral"}) as stream:
        n = 0
        for _ in stream:
            n += 1
            if progress and n % 200 == 0:
                pathlib.Path(progress).write_text(f"{n} events, {n / max(time.time() - t0, 1):.1f}/s\n")
        final = stream.get_final_message()
    msg = {"content": "".join(b.text for b in final.content if b.type == "text"), "reasoning_content": ""}
    calls = [{"id": b.id, "type": "function", "function": {"name": b.name, "arguments": json.dumps(b.input)}} for b in final.content if b.type == "tool_use"]
    if calls:
        msg["tool_calls"] = calls
    u = final.usage
    prompt = (u.input_tokens or 0) + (u.cache_read_input_tokens or 0) + (u.cache_creation_input_tokens or 0)
    usage = {"completion_tokens": u.output_tokens, "prompt_tokens": prompt, "input_tokens": u.input_tokens,
             "cache_read_input_tokens": u.cache_read_input_tokens, "cache_creation_input_tokens": u.cache_creation_input_tokens,
             "stop_reason": final.stop_reason, "model": final.model}
    return {"choices": [{"message": msg}], "usage": usage, "seconds": round(time.time() - t0, 1)}


def idle_check():
    """The machine must be idle: on an APU the CPU and the GPU share one power limit, so any other load slows both."""
    load = os.getloadavg()[0]
    busy = [l.split()[0] for l in subprocess.run(["podman", "ps", "--format", "{{.Names}}"], capture_output=True, text=True).stdout.split()
            if not l.startswith("swap-") and l not in SERVER_CONTAINERS]
    if load > 3 or busy:
        sys.exit(f"Machine not idle (load {load:.1f}, containers {busy}): not starting. Stop them or pass --force.")


def generate(args):
    subprocess.run([sys.executable, str(ROOT / "tools" / "pause_gate.py")])
    if not args.force:
        idle_check()
    run = ROOT / "runs" / args.run
    work = run / "engine"
    work.mkdir(parents=True, exist_ok=False)
    os.chmod(work, 0o777)
    prompt = (ROOT / "prompts" / f"v{PROTOCOL}.md").read_text()
    prompt = prompt.replace("{TOKENS}", str(args.max_tokens)).replace("{MINUTES}", str(args.minutes)).replace("{TESTS}", str(args.tests)).replace("{TURNS}", str(args.turns)).replace("{TURN_TOKENS}", str(TURN_TOKENS))
    messages = [{"role": "user", "content": prompt}]
    log = open(run / "transcript.jsonl", "w")
    meta = {"protocol": PROTOCOL, "model": args.model, "endpoint": "Anthropic API" if args.model.startswith("claude-") else args.endpoint,
            "note": args.note, "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            "budget": {"completion_tokens": args.max_tokens, "minutes": args.minutes, "tests": args.tests, "turns": args.turns},
            "started": datetime.datetime.now().isoformat(timespec="seconds"), "machine": json.loads((ROOT / "machine.json").read_text())}
    used = {"completion_tokens": 0, "prompt_tokens": 0, "turns": 0, "tests": 0, "tool_calls": 0}
    t0, stop = time.time(), None
    while stop is None:
        left_tokens = args.max_tokens - used["completion_tokens"]
        if left_tokens <= 0: stop = "token budget"; break
        if time.time() - t0 > args.minutes * 60: stop = "time budget"; break
        if used["turns"] >= args.turns: stop = "turn budget"; break
        for attempt in range(3):   # a server error is the harness's problem, not the model's: retry before giving up
            try:
                if args.model.startswith("claude-"):
                    r = chat_anthropic(args.model, messages, min(TURN_TOKENS, left_tokens), progress=run / "progress.txt")
                else:
                    r = chat(args.endpoint, args.model, messages, min(TURN_TOKENS, left_tokens), progress=run / "progress.txt")
                break
            except (urllib.error.URLError, ConnectionError, TimeoutError) as e:
                err = f"{type(e).__name__}: {e}"
                try:   # a stalled or crashed server: ask llama-swap (when that is the endpoint) to restart it
                    urllib.request.urlopen(f"{args.endpoint}/unload", timeout=60).read()
                except Exception: pass
                time.sleep(30)
        else:
            stop = f"server error ({err})"; break
        used["turns"] += 1
        u = r.get("usage", {})
        if u.get("stop_reason") == "refusal":
            stop = "refusal"
        used["completion_tokens"] += u.get("completion_tokens", 0); used["prompt_tokens"] = u.get("prompt_tokens", 0)
        msg = r["choices"][0]["message"]
        log.write(json.dumps({"t": round(time.time() - t0), "seconds": r["seconds"], "usage": u, "message": msg}) + "\n"); log.flush()
        keep = {"role": "assistant", "content": msg.get("content") or ""}
        bad = set()
        for c in msg.get("tool_calls") or []:   # a call cut by the per-turn limit has broken JSON: the chat template cannot render it
            try:
                json.loads(c["function"]["arguments"] or "{}")
            except json.JSONDecodeError:
                bad.add(c.get("id", "")); c["function"]["arguments"] = "{}"
        if msg.get("tool_calls"):
            keep["tool_calls"] = msg["tool_calls"]
        messages.append(keep)
        calls = msg.get("tool_calls") or []
        if not calls:
            messages.append({"role": "user", "content": "Continue: use the tools. Call finish when engine.py is ready."})
            continue
        for c in calls:
            used["tool_calls"] += 1
            name = c["function"]["name"]
            try:
                if c.get("id", "") in bad:
                    raise ValueError(f"the arguments of this call were cut off: one answer can be at most {TURN_TOKENS} tokens "
                                     "including reasoning. Write the engine in smaller pieces or think more briefly.")
                a = json.loads(c["function"]["arguments"] or "{}")
                if name == "write_file":
                    p = safe_path(work, a["path"]); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(a["content"]); os.chmod(p, 0o666)
                    out = f"wrote {len(a['content'])} bytes to {a['path']}"
                elif name == "read_file":
                    out = safe_path(work, a["path"]).read_text()[-20000:]
                elif name == "run":
                    out = sandbox_run(work, a["command"])
                elif name == "test_match":
                    if used["tests"] >= args.tests:
                        out = "No test matches left."
                    else:
                        used["tests"] += 1
                        s = match("candidate", TEST_OPPONENTS[a["opponent"]], int(a.get("games", 4)), tc="dev", run_dir=run,
                                  out_dir=run / "tests" / str(used["tests"]))
                        out = describe_test(s, run / "tests" / str(used["tests"]))
                        out += f"\nTest matches left: {args.tests - used['tests']}."
                elif name == "finish":
                    stop = "finished"; out = "ok"; meta["summary"] = a.get("summary", "")
                else:
                    out = f"unknown tool {name}"
            except Exception as e:
                out = f"error: {type(e).__name__}: {e}"
            elapsed = (time.time() - t0) / 60
            out += f"\n[budget left: {args.max_tokens - used['completion_tokens']} tokens]"
            messages.append({"role": "tool", "tool_call_id": c.get("id", ""), "content": out})
            log.write(json.dumps({"tool": name, "result": out[:4000]}) + "\n"); log.flush()
    eng = work / "engine.py"
    meta.update({"stopped_by": stop, "used": used, "minutes": round((time.time() - t0) / 60, 1),
                 "engine_sha256": hashlib.sha256(eng.read_bytes()).hexdigest() if eng.exists() else None,
                 "engine_lines": len(eng.read_text().splitlines()) if eng.exists() else 0})
    (run / "generation.json").write_text(json.dumps(meta, indent=1) + "\n")
    subprocess.run([sys.executable, str(ROOT / "tools" / "stamp_model.py"), str(run)])   # exact model and server, from models.json
    print(json.dumps({k: meta[k] for k in ("stopped_by", "used", "minutes", "engine_lines")}))


def describe_test(s, out_dir):
    sc = s["score_a"]
    terms = {}
    for g in s["results"]:
        if points(g, "candidate") == 0.0:
            terms[g["termination"] or "normal"] = terms.get(g["termination"] or "normal", 0) + 1
    txt = f"Score vs {s['b']}: {sc['points']}/{sc['games']} (W {sc['wins']} D {sc['draws']} L {sc['losses']}). Losses by cause: {terms or 'none'}."
    log = (out_dir / "fastchess.log")
    if log.exists():
        tail = [l for l in log.read_text(errors="replace").splitlines() if "candidate" in l][-8:]
        if tail:
            txt += "\nEngine messages:\n" + "\n".join(tail)
    return txt


# ---------------------------------------------------------------- rating
def rate(args):
    subprocess.run([sys.executable, str(ROOT / "tools" / "pause_gate.py")])   # between steps only: see tools/pause_gate.py
    if not args.force:
        idle_check()
    run = ROOT / "runs" / args.run
    ladder = sorted((a for a in anchors() if a.get("elo_source") != "ccrl" and a.get("elo") is not None), key=lambda a: a["order"])   # ccrl anchors are scale checks, sf-full is the ceiling gate
    ceiling = next((a for a in anchors() if a["kind"] == "stockfish-full"), None)
    screen = {}
    for a in ladder:   # screening at the fast time control, 10 games per anchor, stop once clearly outclassed
        s = match("candidate", a["id"], 10, tc="dev", run_dir=run, out_dir=run / "rating" / f"screen-{a['id']}")
        screen[a["id"]] = s["score_a"]
        print("screen", a["id"], s["score_a"], flush=True)
        if s["score_a"]["points"] <= 0.5:
            break
    if len(screen) == 1 and screen[ladder[0]["id"]]["points"] <= 0.5:   # not better than the random mover: no Elo on this ladder
        res = {"protocol": PROTOCOL, "elo": None, "ci95": None, "below_ladder": True,
               "note": (f"scored {screen[ladder[0]['id']]['points']}/{screen[ladder[0]['id']]['games']} against {ladder[0]['id']}, the lowest anchor"
                        if screen[ladder[0]['id']]['games'] else "the engine never started a game (no answer to uci: see rating/screen-*/fastchess.log); counted as below the ladder"),
               "screening": screen, "machine": json.loads((ROOT / "machine.json").read_text()), "date": datetime.date.today().isoformat()}
        (run / "rating.json").write_text(json.dumps(res, indent=1) + "\n")
        print(json.dumps({"elo": None, "below_ladder": True}))
        return
    est, _ = elo_mle([(a["elo"], screen[a["id"]]["points"], screen[a["id"]]["games"]) for a in ladder if a["id"] in screen])
    near = sorted(ladder, key=lambda a: abs(a["elo"] - est))[:3]
    rows, detail = [], {}
    for a in sorted(near, key=lambda a: a["order"]):
        s = match("candidate", a["id"], args.games, tc=args.tc, run_dir=run, out_dir=run / "rating" / f"{args.tc}-{a['id']}")
        detail[a["id"]] = s["score_a"] | {"anchor_elo": a["elo"]}
        rows.append((a["elo"], s["score_a"]["points"], s["score_a"]["games"]))
        print(args.tc, a["id"], s["score_a"], flush=True)
    elo, ci = elo_mle(rows)
    top = ladder[-1]
    above = top["id"] in detail and detail[top["id"]]["points"] >= 0.9 * detail[top["id"]]["games"]
    label, gate = f"{elo} ± {ci}", None
    if above and ceiling:   # PROTOCOL 4.4: >= 90% against the top calibrated level -> play Stockfish at full strength
        s = match("candidate", ceiling["id"], args.games, tc=args.tc, run_dir=run, out_dir=run / "rating" / f"{args.tc}-{ceiling['id']}")
        gate = s["score_a"]; print(args.tc, ceiling["id"], gate, flush=True)
        label = "It's over 3700! (off the scale)" if gate["points"] >= 0.9 * gate["games"] else f"{top['elo']}+ (above the calibrated scale)"
    elif above:
        label = f"{top['elo']}+ (above the calibrated scale)"
    res = {"protocol": PROTOCOL, "elo": elo, "ci95": ci, "label": label, "tc": args.tc, "tc_string": tc_string(args.tc), "screening_estimate": est,
           "ladder_top": top["id"], "above_ladder_top": above, "ceiling": gate,
           "anchors": detail, "screening": screen, "machine": json.loads((ROOT / "machine.json").read_text()),
           "date": datetime.date.today().isoformat()}
    (run / "rating.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({"elo": elo, "ci95": ci, "label": label}))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("bench")
    m = sub.add_parser("match"); m.add_argument("a"); m.add_argument("b"); m.add_argument("--games", type=int, default=20); m.add_argument("--tc", default="dev"); m.add_argument("--run")
    c = sub.add_parser("calibrate"); c.add_argument("--games", type=int, default=100); c.add_argument("--only", choices=["dev", "official"])
    g = sub.add_parser("generate"); g.add_argument("--model", required=True); g.add_argument("--run", required=True)
    g.add_argument("--endpoint", default="http://127.0.0.1:8090"); g.add_argument("--note", default=""); g.add_argument("--max-tokens", type=int, default=200000)
    g.add_argument("--minutes", type=int, default=240); g.add_argument("--tests", type=int, default=6); g.add_argument("--turns", type=int, default=400); g.add_argument("--force", action="store_true")
    r = sub.add_parser("rate"); r.add_argument("--run", required=True); r.add_argument("--games", type=int, default=40); r.add_argument("--tc", default="official"); r.add_argument("--force", action="store_true")
    a = ap.parse_args()
    if a.cmd == "bench": bench()
    elif a.cmd == "match":
        s = match(a.a, a.b, a.games, a.tc, run_dir=ROOT / "runs" / a.run if a.run else None)
        print(json.dumps({k: s[k] for k in ("a", "b", "tc_string", "games", "seconds", "score_a")}))
    elif a.cmd == "calibrate": calibrate(a)
    elif a.cmd == "generate": generate(a)
    elif a.cmd == "rate": rate(a)


if __name__ == "__main__":
    main()
