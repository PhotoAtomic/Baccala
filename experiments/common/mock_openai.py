#!/usr/bin/env python3
"""A fake OpenAI-compatible chat server for plumbing tests of agent boxes (no GPU needed).

Answers: 1st request -> a reasoning_content plus a tool call to the first tool offered (arguments from MOCK_ARGS, a JSON
map tool name -> arguments), later requests -> "Done." Logs every request body to the file given as argv[2].
Usage: mock_openai.py <port> <log file>
"""
import http.server, json, sys

PORT, LOG = int(sys.argv[1]), sys.argv[2]
ARGS = {"bash": {"command": "echo hello > /work/engine.py && test_match random 2"}}
N = [0]


class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        b = json.dumps({"object": "list", "data": [{"id": "mock", "object": "model"}]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        open(LOG, "a").write(json.dumps({"path": self.path, "body": body}) + "\n")
        N[0] += 1
        tools = [t["function"]["name"] for t in body.get("tools") or []]
        bash = next((t for t in tools if "bash" in t.lower() or "shell" in t.lower() or t.lower() in ("run", "exec")), tools[0] if tools else None)
        if N[0] == 1 and bash:
            delta = {"role": "assistant", "reasoning_content": "I will run a command.", "tool_calls": [{"index": 0, "id": "call_1", "type": "function",
                     "function": {"name": bash, "arguments": json.dumps({"command": ARGS["bash"]["command"]})}}]}
            finish = "tool_calls"
        else:
            delta = {"role": "assistant", "content": "Done."}; finish = "stop"
        usage = {"prompt_tokens": 100, "completion_tokens": 20, "total_tokens": 120}
        if body.get("stream"):
            self.send_response(200); self.send_header("Content-Type", "text/event-stream"); self.end_headers()
            for ev in ({"choices": [{"index": 0, "delta": delta}]}, {"choices": [{"index": 0, "delta": {}, "finish_reason": finish}]}, {"choices": [], "usage": usage}):
                self.wfile.write(b"data: " + json.dumps({"id": "x", "object": "chat.completion.chunk", "model": "mock", **ev}).encode() + b"\n\n")
            self.wfile.write(b"data: [DONE]\n\n"); self.wfile.flush()
        else:
            msg = dict(delta); msg.pop("index", None)
            for tc in msg.get("tool_calls", []): tc.pop("index", None)
            b = json.dumps({"id": "x", "object": "chat.completion", "model": "mock", "choices": [{"index": 0, "message": msg, "finish_reason": finish}], "usage": usage}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)


http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
