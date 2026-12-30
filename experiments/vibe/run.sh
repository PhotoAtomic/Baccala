#!/bin/bash
# Mistral Vibe max run: run <name> under runs/, then rate it with `baccala.py rate --run <name>`.
# The box has no network; the qwen-code gateway (host) is its only way to the model and to test matches.
set -u
cd "$(dirname "$0")"
python3 ../../tools/pause_gate.py   # between steps only
NAME=$1; MODEL=${MODEL:-mistral-5-nano}; IMAGE=${IMAGE:-localhost/baccala-vibe:3.2.9}; AGENT="Mistral Vibe 3.2.9"
export TOKENS=${TOKENS:-1000000} TURNS=${TURNS:-1000} MINUTES=${MINUTES:-240} EFFORT=${EFFORT:-} THINKING=${THINKING:-high}
export TRACK=${TRACK:-max} PROFILE=${PROFILE:-} TURN_TOKENS=${TURN_TOKENS:-131072} ENDPOINT=${ENDPOINT:-http://127.0.0.1:8090}; TESTS=6
RUN=$(realpath ../../runs)/$NAME
mkdir "$RUN" || exit 1
mkdir -p "$RUN/engine" "$RUN/home/.vibe" "$RUN/sock"; chmod 777 "$RUN/engine"
sed -e "s/{TOKENS}/$TOKENS/; s/{TESTS}/$TESTS/; s/{TURNS}/$TURNS/; s/{TURN_TOKENS}/$TURN_TOKENS/" prompt.md > "$RUN/prompt.md"; cp "$RUN/prompt.md" "$RUN/home/prompt.md"
cat > "$RUN/home/.vibe/config.toml" <<TOML
active_model = "$MODEL"
enable_telemetry = false
enable_auto_update = false

[experiments]
enable = false

[[providers]]
name = "local"
api_base = "http://127.0.0.1:8091/v1"
api_key_env_var = "LOCAL_API_KEY"
backend = "generic"

[[models]]
name = "$MODEL"
provider = "local"
alias = "$MODEL"
thinking = "$THINKING"
max_output_tokens = $TURN_TOKENS
max_context_length = 1048576
TOML
python3 ../qwen-code/gateway.py "$RUN" "$RUN/sock/gateway.sock" --endpoint $ENDPOINT --tokens $TOKENS --tests $TESTS --turns $TURNS --minutes $MINUTES --turn-tokens $TURN_TOKENS ${EFFORT:+--effort $EFFORT} > "$RUN/gateway.log" 2>&1 &
GW=$!
sleep 2
START=$(date -Iseconds); T0=$(date +%s)
( while sleep 30; do grep -q '"stop": "' "$RUN/gateway-state.json" 2>/dev/null && { sleep 120; podman stop -t 10 baccala-vibe >/dev/null 2>&1; break; }; done ) &
WD=$!
timeout $((MINUTES + 10))m podman run --rm --name baccala-vibe --init --network none --userns keep-id \
  -v "$RUN/engine:/work" -v "$RUN/sock:/sock" -v "$RUN/home:/home/v" -e HOME=/home/v -e LOCAL_API_KEY=local-no-key -w /work "$IMAGE" \
  sh -c 'bridge.py & sleep 1; exec vibe --prompt-file /home/v/prompt.md --auto-approve --max-turns '"$TURNS"' --time-limit '"$((MINUTES*60))"' --output streaming --output-dir /home/v/out' \
  > "$RUN/agent-output.jsonl" 2> "$RUN/agent-stderr.txt"
RC=$?
kill $WD $GW 2>/dev/null
python3 - "$RUN" "$MODEL" "$START" "$T0" "$RC" "$AGENT" <<'PY'
import hashlib, json, os, pathlib, sys, time
run, model, start, t0, rc, agent = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), sys.argv[6]
st = json.loads((run / "gateway-state.json").read_text()); eng = run / "engine" / "engine.py"
root = run.parents[1]; prompt = (run / "prompt.md").read_text(); env = os.environ
exp = run / "home/out/export.json"
meta = {"protocol": "0.1", "track": env["TRACK"], "agent": agent, "profile": env["PROFILE"], "model": model, "endpoint": env["ENDPOINT"],
        "settings": {"thinking": env["THINKING"], "reasoning_effort": env["EFFORT"] or "agent's own", "turn_tokens": int(env["TURN_TOKENS"])},
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "budget": {"completion_tokens": int(env["TOKENS"]), "minutes": int(env["MINUTES"]), "tests": 6, "turns": int(env["TURNS"])}, "started": start,
        "machine": json.loads((root / "machine.json").read_text()),
        "stopped_by": st["stop"] or ("finished" if rc == 0 else f"agent exit {rc}" + (f" ({json.loads(exp.read_text()).get('outcome')})" if exp.exists() else "")),
        "used": st["used"], "minutes": round((time.time() - t0) / 60, 1),
        "engine_sha256": hashlib.sha256(eng.read_bytes()).hexdigest() if eng.exists() else None,
        "engine_lines": len(eng.read_text().splitlines()) if eng.exists() else 0}
(run / "generation.json").write_text(json.dumps(meta, indent=1) + "\n")
print(json.dumps({k: meta[k] for k in ("stopped_by", "used", "minutes", "engine_lines")}))
PY
python3 ../../tools/stamp_model.py "$RUN"
