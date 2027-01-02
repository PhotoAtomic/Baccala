#!/usr/bin/env python3
"""Host side of the Claude max track: the only door out of the box, on a unix socket.

/v1/messages               forwarded to the Anthropic API with the key added here (the box never sees it). Limits:
                           the run's generated-token budget (max_tokens is lowered to what is left), the request
                           cap, the time cap and a cost cap in USD (the promotional credit is finite). Every request
                           goes to transcript.jsonl with its usage and a summary of the answer.
/v1/messages/count_tokens  forwarded, not counted.
/test_match                a short match of the current engine.py, at most `tests` per run (Baccalà's own test_match).

Usage: gateway.py <run dir> <socket path> [--tokens N] [--tests N] [--turns N] [--minutes N] [--usd X] [--upstream URL]

--upstream sends the requests to a local server with an Anthropic-compatible /v1/messages (llama.cpp behind llama-swap)
instead of the Anthropic API: no key is read or added and the cost is 0. Used for local models driven by Claude Code.
"""
import argparse, http.server, json, pathlib, socketserver, sys, threading, time, urllib.error, urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import baccala  # noqa: E402

API = "https://api.anthropic.com"
KEY_FILE = pathlib.Path.home() / ".config/baccala/anthropic.key"
# USD per million tokens: input, output, cache read. Cache writes: 1.25x input (5 min) or 2x input (1 h).
PRICES = {"claude-opus-5-6": (4, 20, 0.2), "claude-fable-5-2": (8, 40, 0.2), "claude-haiku-5-5": (0.1, 0.5, 0.01),
          "claude-sonnet-5-6": (2, 10, 0.1)}
PASS_HEADERS = ("anthropic-version", "anthropic-beta", "content-type", "user-agent", "x-stainless-helper-method")


def cost(model, u):
    p = next((v for k, v in PRICES.items() if model.startswith(k)), (8, 40, 0.2))   # unknown model: priced as the dearest
    cc = u.get("cache_creation") or {}
    w5, w1 = cc.get("ephemeral_5m_input_tokens"), cc.get("ephemeral_1h_input_tokens")
    if w5 is None and w1 is None:
        w5, w1 = u.get("cache_creation_input_tokens", 0) or 0, 0
    return (p[0] * ((u.get("input_tokens") or 0) + 1.25 * (w5 or 0) + 2 * (w1 or 0))
            + p[1] * (u.get("output_tokens") or 0) + p[2] * (u.get("cache_read_input_tokens") or 0)) / 1e6


class State:
    def __init__(self, a):
        self.a, self.lock, self.t0 = a, threading.Lock(), time.time()
        self.used = {"completion_tokens": 0, "turns": 0, "requests": 0, "tests": 0, "tool_calls": 0, "usd": 0.0, "api_seconds": 0.0, "test_seconds": 0.0,
                     "by_model": {}}
        self.stop = None
        self.key = None if a.upstream else KEY_FILE.read_text().strip()
        self.log = open(a.run / "transcript.jsonl", "a")

    def save(self):
        u = dict(self.used, usd=round(self.used["usd"], 4), api_seconds=round(self.used["api_seconds"]), test_seconds=round(self.used["test_seconds"]))
        (self.a.run / "gateway-state.json").write_text(json.dumps({"used": u, "stop": self.stop,
                                                                   "minutes": round((time.time() - self.t0) / 60, 1)}) + "\n")

    def write(self, rec):
        with self.lock:
            self.log.write(json.dumps(rec) + "\n"); self.log.flush()


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def address_string(self):
        return "box"

    def log_message(self, fmt, *args):
        pass

    def reply(self, code, obj, ctype="application/json"):
        b = obj.encode() if isinstance(obj, str) else json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        self.reply(404, {"type": "error", "error": {"type": "not_found_error", "message": "not available in the Baccalà box"}})

    def do_HEAD(self):
        self.send_response(200); self.send_header("Content-Length", "0"); self.end_headers()

    def upstream(self, path, raw):
        h = {k: v for k, v in self.headers.items() if k.lower() in PASS_HEADERS}
        if S.key:
            h["x-api-key"] = S.key
        h.setdefault("anthropic-version", "2023-06-01")
        return urllib.request.Request((S.a.upstream or API) + path, raw, h, method="POST")

    def forward_error(self, e, t1, model):
        b = e.read()
        self.send_response(e.code)
        for k in ("Content-Type", "retry-after", "request-id"):
            if e.headers.get(k): self.send_header(k, e.headers[k])
        self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        S.write({"t": round(t1 - S.t0), "model": model, "error": f"HTTP {e.code}", "body": b[:2000].decode(errors="replace")})

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        path = self.path.split("?")[0]
        if path == "/test_match":
            return self.test_match(json.loads(raw or b"{}"))
        if path == "/v1/messages/count_tokens":
            try:
                with urllib.request.urlopen(self.upstream(self.path, raw), timeout=120) as r:
                    return self.reply(r.status, r.read().decode())
            except urllib.error.HTTPError as e:
                return self.forward_error(e, time.time(), "count_tokens")
        if path != "/v1/messages":
            return self.reply(404, {"type": "error", "error": {"type": "not_found_error", "message": "not available in the Baccalà box"}})
        body = json.loads(raw)
        a, u = S.a, S.used
        model = body.get("model", "")
        main = model == a.model
        with S.lock:
            left = a.tokens - u["completion_tokens"]
            if S.stop is None:
                if left <= 0: S.stop = "token budget"
                elif u["turns"] >= a.turns: S.stop = "turn budget"
                elif time.time() - S.t0 > a.minutes * 60: S.stop = "time budget"
                elif u["usd"] >= a.usd: S.stop = "cost cap"
            if S.stop:
                S.save()
                # 400 invalid_request_error is not retried by the agent: it ends the turn with this message.
                return self.reply(400, {"type": "error", "error": {"type": "invalid_request_error",
                                        "message": f"Baccalà budget exhausted ({S.stop}): stop now. The current engine.py is the one rated."}})
        asked = body.get("max_tokens")
        if isinstance(asked, int) and asked > left:
            body["max_tokens"] = max(1024, left)
            raw = json.dumps(body).encode()
        stream = bool(body.get("stream"))
        t1 = time.time()
        msg = {"text": "", "thinking_blocks": 0, "tool_use": []}
        usage, stop_reason, blocks, served = {}, None, {}, None
        try:
            resp = urllib.request.urlopen(self.upstream(self.path, raw), timeout=baccala.STALL_SECONDS)
        except urllib.error.HTTPError as e:
            return self.forward_error(e, t1, model)
        except Exception as e:
            S.write({"t": round(t1 - S.t0), "model": model, "error": str(e)})
            return self.reply(529, {"type": "error", "error": {"type": "overloaded_error", "message": f"gateway: {e}"}})
        with resp:
            if not stream:
                b = resp.read(); r = json.loads(b)
                usage, stop_reason, served = r.get("usage", {}), r.get("stop_reason"), r.get("model")
                for c in r.get("content", []):
                    if c.get("type") == "text": msg["text"] += c.get("text", "")
                    elif c.get("type") in ("thinking", "redacted_thinking"): msg["thinking_blocks"] += 1
                    elif c.get("type") == "tool_use": msg["tool_use"].append({"name": c.get("name"), "input": json.dumps(c.get("input"))[:3000]})
                self.send_response(resp.status)
                for k in ("Content-Type", "request-id"):
                    if resp.headers.get(k): self.send_header(k, resp.headers[k])
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
            else:
                self.send_response(resp.status)
                for k in ("Content-Type", "request-id"):
                    if resp.headers.get(k): self.send_header(k, resp.headers[k])
                self.send_header("Transfer-Encoding", "chunked"); self.end_headers()
                try:
                    for line in resp:
                        self.wfile.write(b"%x\r\n%s\r\n" % (len(line), line)); self.wfile.flush()
                        s = line.decode(errors="replace").strip()
                        if not s.startswith("data:"):
                            continue
                        try:
                            ev = json.loads(s[5:])
                        except json.JSONDecodeError:
                            continue
                        t = ev.get("type")
                        if t == "message_start":
                            usage = dict(ev["message"].get("usage") or {}); served = ev["message"].get("model")
                        elif t == "content_block_start":
                            cb = ev.get("content_block", {}); blocks[ev.get("index")] = cb.get("type")
                            if cb.get("type") in ("thinking", "redacted_thinking"): msg["thinking_blocks"] += 1
                            elif cb.get("type") == "tool_use": msg["tool_use"].append({"name": cb.get("name"), "input": ""})
                        elif t == "content_block_delta":
                            d = ev.get("delta", {})
                            if d.get("type") == "text_delta": msg["text"] += d.get("text", "")
                            elif d.get("type") == "input_json_delta" and msg["tool_use"] and len(msg["tool_use"][-1]["input"]) < 3000:
                                msg["tool_use"][-1]["input"] += d.get("partial_json", "")
                        elif t == "message_delta":
                            usage.update({k: v for k, v in (ev.get("usage") or {}).items() if v is not None})
                            stop_reason = (ev.get("delta") or {}).get("stop_reason") or stop_reason
                    self.wfile.write(b"0\r\n\r\n"); self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError) as e:
                    S.write({"t": round(time.time() - S.t0), "model": model, "error": f"box went away: {e}"})
        c = 0.0 if S.a.upstream else cost(model, usage)
        with S.lock:
            u["requests"] += 1; u["usd"] += c; u["api_seconds"] += time.time() - t1
            out = usage.get("output_tokens") or 0
            bm = u["by_model"].setdefault(model, {"requests": 0, "output_tokens": 0, "usd": 0.0})
            bm["requests"] += 1; bm["output_tokens"] += out; bm["usd"] = round(bm["usd"] + c, 4)
            if main:
                u["turns"] += 1; u["tool_calls"] += len(msg["tool_use"]); u["completion_tokens"] += out
            S.save()
        msgs = body.get("messages", [])
        last = msgs[-1] if msgs else {}
        thinking_back = sum(1 for m in msgs if m.get("role") == "assistant" and isinstance(m.get("content"), list)
                            and any(c.get("type") in ("thinking", "redacted_thinking") for c in m["content"]))
        S.write({"t": round(time.time() - S.t0), "seconds": round(time.time() - t1, 1), "model": model, "served_model": served, "main": main,
                 "usage": usage, "usd": round(c, 4), "stop_reason": stop_reason, "n_messages": len(msgs),
                 "assistant_turns_in": sum(1 for m in msgs if m.get("role") == "assistant"), "thinking_sent_back": thinking_back,
                 "request": {k: v for k, v in body.items() if k not in ("messages", "tools", "system")},
                 "asked_max_tokens": asked, "tools": [t.get("name") for t in body.get("tools") or []],
                 "last_input": json.dumps(last.get("content"))[:3000], "message": msg})

    def test_match(self, body):
        with S.lock:
            if S.used["tests"] >= S.a.tests:
                return self.reply(200, "No test matches left.", "text/plain")
            S.used["tests"] += 1; k = S.used["tests"]; S.save()
        t1 = time.time()
        try:
            out_dir = S.a.run / "tests" / str(k)
            s = baccala.match("candidate", baccala.TEST_OPPONENTS[body["opponent"]], int(body.get("games", 4)), tc="dev", run_dir=S.a.run, out_dir=out_dir)
            out = baccala.describe_test(s, out_dir) + f"\nTest matches left: {S.a.tests - k}."
        except Exception as e:
            out = f"error: {type(e).__name__}: {e}"
        with S.lock:
            S.used["test_seconds"] += time.time() - t1; S.save()
        S.write({"t": round(time.time() - S.t0), "tool": "test_match", "args": body, "result": out[:4000]})
        self.reply(200, out, "text/plain")


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=pathlib.Path); ap.add_argument("sock", type=pathlib.Path)
    ap.add_argument("--model", required=True); ap.add_argument("--tokens", type=int, default=1_000_000)
    ap.add_argument("--tests", type=int, default=6); ap.add_argument("--turns", type=int, default=1000)
    ap.add_argument("--minutes", type=int, default=240); ap.add_argument("--usd", type=float, default=30.0)
    ap.add_argument("--upstream", default=None, help="local Anthropic-compatible server, e.g. http://127.0.0.1:8090")
    args = ap.parse_args(); args.run = args.run.resolve()
    S = State(args)
    args.sock.unlink(missing_ok=True)
    srv = Server(str(args.sock), Handler)
    args.sock.chmod(0o666)
    S.save()
    srv.serve_forever()
