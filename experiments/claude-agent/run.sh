#!/bin/bash
# Claude max track: run <name> under runs/ with the Claude Agent SDK, then rate it with `baccala.py rate --run <name>`.
# The box has no network and no API key; gateway.py (host) adds the key and is its only way out.
set -u
cd "$(dirname "$0")"
python3 ../../tools/pause_gate.py   # between steps only
NAME=$1; MODEL=${MODEL:?MODEL}; IMAGE=${IMAGE:-localhost/baccala-claude-agent:0.2.205}; SDK=0.2.205
export TOKENS=${TOKENS:-1000000} TURNS=${TURNS:-1000} MINUTES=${MINUTES:-240} EFFORT=${EFFORT:-xhigh} USD=${USD:-30}
export UPSTREAM=${UPSTREAM:-}   # set for a local model (e.g. http://127.0.0.1:8090): no API key, cost 0
export TRACK=${TRACK:-max} PROFILE=${PROFILE:-} TURN_TOKENS=${TURN_TOKENS:-128000}; TESTS=6
# A local model answers every model name Claude Code uses (titles, summaries, subagents) with the same weights.
LOCAL_ENV=(); [ -n "$UPSTREAM" ] && for v in HAIKU SONNET OPUS; do LOCAL_ENV+=(-e "ANTHROPIC_DEFAULT_${v}_MODEL=$MODEL"); done; [ -n "$UPSTREAM" ] && LOCAL_ENV+=(-e CLAUDE_CODE_SUBAGENT_MODEL="$MODEL")
RUN=$(realpath ../../runs)/$NAME
mkdir "$RUN" || exit 1
mkdir -p "$RUN/engine" "$RUN/claude-home" "$RUN/sock"; chmod 777 "$RUN/engine"
sed -e "s/{TOKENS}/$TOKENS/; s/{TESTS}/$TESTS/; s/{TURNS}/$TURNS/; s/{TURN_TOKENS}/$TURN_TOKENS/" prompt.md > "$RUN/prompt.md"; cp "$RUN/prompt.md" "$RUN/claude-home/prompt.md"
python3 gateway.py "$RUN" "$RUN/sock/gateway.sock" --model "$MODEL" --tokens $TOKENS --tests $TESTS --turns $TURNS --minutes $MINUTES --usd $USD ${UPSTREAM:+--upstream $UPSTREAM} > "$RUN/gateway.log" 2>&1 &
GW=$!
sleep 2
START=$(date -Iseconds); T0=$(date +%s)
( while sleep 30; do grep -q '"stop": "' "$RUN/gateway-state.json" 2>/dev/null && { sleep 180; podman stop -t 10 baccala-claude-agent >/dev/null 2>&1; break; }; done ) &
WD=$!
# ANTHROPIC_API_KEY is a placeholder: the gateway replaces it with the real key on the host.
timeout $((MINUTES + 15))m podman run --rm --name baccala-claude-agent --init --network none --userns keep-id \
  -v "$RUN/engine:/work" -v "$RUN/sock:/sock" -v "$RUN/claude-home:/home/c" -e HOME=/home/c -w /work \
  -e MODEL="$MODEL" -e EFFORT="$EFFORT" \
  "${LOCAL_ENV[@]}" \
  -e ANTHROPIC_BASE_URL=http://127.0.0.1:8091 -e ANTHROPIC_API_KEY=baccala-gateway-adds-the-key \
  -e CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 -e CLAUDE_CODE_MAX_OUTPUT_TOKENS=$TURN_TOKENS \
  -e ENABLE_PROMPT_CACHING_1H=1 -e API_TIMEOUT_MS=1200000 -e BASH_MAX_TIMEOUT_MS=3600000 \
  "$IMAGE" sh -c 'bridge.py & sleep 1; exec python3 /usr/local/bin/agent.py' > "$RUN/agent-output.txt" 2>&1
RC=$?
kill $WD $GW 2>/dev/null
python3 - "$RUN" "$MODEL" "$START" "$T0" "$RC" "$SDK" <<'PY'
import hashlib, json, os, pathlib, sys, time
run, model, start, t0, rc, sdk = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
st = json.loads((run / "gateway-state.json").read_text()); eng = run / "engine" / "engine.py"
root = run.parents[1]; prompt = (run / "prompt.md").read_text(); env = os.environ
meta = {"protocol": "0.1", "track": env["TRACK"], "agent": f"Claude Agent SDK {sdk} (bundled Claude Code), claude_code presets",
        "profile": env["PROFILE"], "model": model, "endpoint": (env.get("UPSTREAM") + " (local, Anthropic-compatible /v1/messages) via the Baccalà gateway") if env.get("UPSTREAM") else "Anthropic API via the Baccalà gateway",
        "settings": {"effort": env["EFFORT"], "max_output_tokens": int(env["TURN_TOKENS"]), "prompt_cache_ttl": "1h"},
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "budget": {"completion_tokens": int(env["TOKENS"]), "minutes": int(env["MINUTES"]), "tests": 6, "turns": int(env["TURNS"]), "usd": float(env["USD"])},
        "started": start, "machine": json.loads((root / "machine.json").read_text()),
        "stopped_by": st["stop"] or ("finished" if rc == 0 else f"agent exit {rc}"), "used": st["used"],
        "minutes": round((time.time() - t0) / 60, 1),
        "engine_sha256": hashlib.sha256(eng.read_bytes()).hexdigest() if eng.exists() else None,
        "engine_lines": len(eng.read_text().splitlines()) if eng.exists() else 0}
(run / "generation.json").write_text(json.dumps(meta, indent=1) + "\n")
print(json.dumps({k: meta[k] for k in ("stopped_by", "used", "minutes", "engine_lines")}))
PY
python3 ../../tools/stamp_model.py "$RUN"
