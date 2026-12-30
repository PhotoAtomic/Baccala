#!/usr/bin/env python3
"""Host side of the Qwen Code experiment: the only door out of the box, on a unix socket.

/v1/...        forwarded to the model server (llama-swap). The same limits as the Baccalà harness: at most TURN_TOKENS
               per answer, the token budget, the answer cap and the time cap; sampling parameters sent by the agent are
               removed so the server defaults apply, as in the protocol runs. Every exchange goes to transcript.jsonl.
/test_match    a short match of the current engine.py, at most `tests` per run (Baccalà's own test_match).

Usage: gateway.py <run dir> <socket path> [--endpoint URL] [--tokens N] [--tests N] [--turns N] [--minutes N]
"""
import argparse, http.server, json, pathlib, socketserver, sys, threading, time, urllib.error, urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import baccala  # noqa: E402

SAMPLING = ("temperature", "top_p", "top_k", "min_p", "presence_penalty", "frequency_penalty", "repetition_penalty", "seed")
STALL = baccala.STALL_SECONDS


class State:
    def __init__(self, a):
        self.a, self.lock, self.t0 = a, threading.Lock(), time.time()
        self.used = {"completion_tokens": 0, "prompt_tokens": 0, "turns": 0, "tests": 0, "tool_calls": 0}
        self.stop = None
        self.log = open(a.run / "transcript.jsonl", "a")

    def save(self):
        (self.a.run / "gateway-state.json").write_text(json.dumps({"used": self.used, "stop": self.stop,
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

    def reply(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        try:
            with urllib.request.urlopen(S.a.endpoint + self.path, timeout=60) as r:
                b = r.read()
            self.send_response(r.status); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
            self.end_headers(); self.wfile.write(b)
        except Exception as e:
            self.reply(502, {"error": {"message": str(e)}})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
        if self.path == "/test_match":
            return self.test_match(body)
        if not self.path.endswith("/chat/completions"):
            return self.reply(404, {"error": {"message": "not available"}})
        a, u = S.a, S.used
        with S.lock:
            left = a.tokens - u["completion_tokens"]
            if S.stop is None:
                if left <= 0: S.stop = "token budget"
                elif u["turns"] >= a.turns: S.stop = "turn budget"
                elif time.time() - S.t0 > a.minutes * 60: S.stop = "time budget"
            if S.stop:
                S.save()
                return self.reply(400, {"error": {"message": f"Baccalà budget exhausted ({S.stop}): stop now. The current engine.py is the one rated.", "type": "budget"}})
        removed = {k: body.pop(k) for k in SAMPLING + ("max_completion_tokens",) if k in body}
        body["max_tokens"] = min(a.turn_tokens, left)
        if a.effort:   # the profile's reasoning effort, passed to the chat template
            body["chat_template_kwargs"] = {**(body.get("chat_template_kwargs") or {}), "reasoning_effort": a.effort}
        stream = bool(body.get("stream"))
        if stream:
            body["stream_options"] = {"include_usage": True}
        req = urllib.request.Request(a.endpoint + "/v1/chat/completions", json.dumps(body).encode(), {"Content-Type": "application/json"})
        t1 = time.time()
        msg, calls, usage, n, finish = {"content": "", "reasoning_content": ""}, {}, {}, 0, None
        try:
            resp = urllib.request.urlopen(req, timeout=STALL)
        except urllib.error.HTTPError as e:
            b = e.read()
            self.send_response(e.code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
            self.end_headers(); self.wfile.write(b)
            S.write({"t": round(t1 - S.t0), "error": f"HTTP {e.code}", "body": b[:2000].decode(errors="replace")})
            return
        except Exception as e:
            S.write({"t": round(t1 - S.t0), "error": str(e)})
            return self.reply(502, {"error": {"message": f"model server: {e}"}})
        with resp:
            if not stream:
                b = resp.read(); r = json.loads(b)
                usage = r.get("usage", {}); m = r["choices"][0]["message"]; finish = r["choices"][0].get("finish_reason")
                msg.update({k: m.get(k) or "" for k in ("content", "reasoning_content")})
                if m.get("tool_calls"): msg["tool_calls"] = m["tool_calls"]
                self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
                self.end_headers(); self.wfile.write(b)
            else:
                self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.send_header("Transfer-Encoding", "chunked")
                self.end_headers()
                last = time.time()
                for raw in resp:
                    if time.time() - last > STALL:
                        break
                    try:
                        self.wfile.write(b"%x\r\n%s\r\n" % (len(raw), raw)); self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError):
                        pass  # client closed early (Pi does after [DONE]); keep reading so usage is still counted
                    line = raw.decode(errors="replace").strip()
                    if not line.startswith("data:") or line == "data: [DONE]":
                        continue
                    try:
                        ev = json.loads(line[5:])
                    except json.JSONDecodeError:
                        continue
                    usage = ev.get("usage") or usage
                    for ch in ev.get("choices", []):
                        finish = ch.get("finish_reason") or finish
                        d = ch.get("delta", {})
                        for k in ("content", "reasoning_content"):
                            if d.get(k):
                                msg[k] += d[k]; n += 1; last = time.time()
                        for tc in d.get("tool_calls") or []:
                            c = calls.setdefault(tc.get("index", 0), {"id": "", "name": "", "arguments": ""})
                            c["id"] = tc.get("id") or c["id"]; f = tc.get("function") or {}
                            c["name"] += f.get("name") or ""; c["arguments"] += f.get("arguments") or ""; n += 1; last = time.time()
                try:
                    self.wfile.write(b"0\r\n\r\n"); self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    pass
                if calls: msg["tool_calls"] = [calls[i] for i in sorted(calls)]
        with S.lock:
            u["turns"] += 1; u["tool_calls"] += len(msg.get("tool_calls") or [])
            u["completion_tokens"] += usage.get("completion_tokens", n); u["prompt_tokens"] = usage.get("prompt_tokens", u["prompt_tokens"])
            S.save()
        last_in = body.get("messages", [])[-1:] or [{}]
        S.write({"t": round(time.time() - S.t0), "seconds": round(time.time() - t1, 1), "usage": usage, "n_messages": len(body.get("messages", [])),
                 "reasoning_sent_back": sum(1 for m in body.get("messages", []) if m.get("role") == "assistant" and m.get("reasoning_content")),
                 "assistant_turns_in": sum(1 for m in body.get("messages", []) if m.get("role") == "assistant"),
                 "request": {k: v for k, v in body.items() if k not in ("messages", "tools")}, "tools": [t.get("function", {}).get("name") for t in body.get("tools") or []],
                 "removed": removed, "finish": finish,
                 "last_input": {"role": last_in[0].get("role"), "content": str(last_in[0].get("content"))[:4000]}, "message": msg})

    def test_match(self, body):
        with S.lock:
            if S.used["tests"] >= S.a.tests:
                return self.reply(200, "No test matches left.")
            S.used["tests"] += 1; k = S.used["tests"]; S.save()
        try:
            out_dir = S.a.run / "tests" / str(k)
            s = baccala.match("candidate", baccala.TEST_OPPONENTS[body["opponent"]], int(body.get("games", 4)), tc="dev", run_dir=S.a.run, out_dir=out_dir)
            out = baccala.describe_test(s, out_dir) + f"\nTest matches left: {S.a.tests - k}."
        except Exception as e:
            out = f"error: {type(e).__name__}: {e}"
        S.write({"t": round(time.time() - S.t0), "tool": "test_match", "args": body, "result": out[:4000]})
        self.send_response(200); b = out.encode()
        self.send_header("Content-Type", "text/plain"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=pathlib.Path); ap.add_argument("sock", type=pathlib.Path)
    ap.add_argument("--endpoint", default="http://127.0.0.1:8090"); ap.add_argument("--tokens", type=int, default=200000)
    ap.add_argument("--tests", type=int, default=6); ap.add_argument("--turns", type=int, default=400); ap.add_argument("--minutes", type=int, default=240)
    ap.add_argument("--turn-tokens", type=int, default=baccala.TURN_TOKENS); ap.add_argument("--effort", default="")
    args = ap.parse_args(); args.run = args.run.resolve()
    S = State(args)
    S.sock = S.a.sock; S.sock.unlink(missing_ok=True)
    srv = Server(str(S.sock), Handler)
    S.sock.chmod(0o666)
    S.save()
    srv.serve_forever()
