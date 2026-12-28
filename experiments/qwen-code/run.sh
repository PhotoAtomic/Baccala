#!/bin/bash
# Qwen Code experiment: run <name> under runs/, then rate it with `baccala.py rate --run <name>`.
# The box has no network; gateway.py (host) is its only way to the model and to test matches.
set -u
cd "$(dirname "$0")"
NAME=$1; MODEL=${MODEL:-qwen4-35b-a3b}; IMAGE=${IMAGE:-localhost/baccala-qwencode:0.33.1}
export TOKENS=${TOKENS:-200000}; TESTS=6; TURNS=400; MINUTES=240; TURN_TOKENS=$(python3 -c "import sys; sys.path.insert(0,'../..'); import baccala; print(baccala.TURN_TOKENS)")
RUN=$(realpath ../../runs)/$NAME
mkdir "$RUN" || exit 1
mkdir -p "$RUN/engine" "$RUN/qwen-home/.qwen" "$RUN/sock"; chmod 777 "$RUN/engine"
sed -e "s/{TOKENS}/$TOKENS/; s/{TESTS}/$TESTS/; s/{TURNS}/$TURNS/; s/{TURN_TOKENS}/$TURN_TOKENS/" prompt.md > "$RUN/prompt.md"; cp "$RUN/prompt.md" "$RUN/qwen-home/prompt.md"
cat > "$RUN/qwen-home/.qwen/settings.json" <<JSON
{
  "modelProviders": {"openai": [{"id": "$MODEL", "name": "$MODEL (llama-swap via Baccalà gateway)", "envKey": "LOCAL_API_KEY",
    "baseUrl": "http://127.0.0.1:8091/v1",
    "generationConfig": {"timeout": 1200000, "streamIdleTimeoutMs": 1200000, "contextWindowSize": 1048576}}]},
  "env": {"LOCAL_API_KEY": "local-no-key"},
  "security": {"auth": {"selectedType": "openai"}},
  "model": {"name": "$MODEL"},
  "privacy": {"usageStatisticsEnabled": false},
  "telemetry": {"enabled": false},
  "\$version": 4
}
JSON
python3 gateway.py "$RUN" "$RUN/sock/gateway.sock" --endpoint ${ENDPOINT:-http://127.0.0.1:8090} --tokens $TOKENS --tests $TESTS --turns $TURNS --minutes $MINUTES > "$RUN/gateway.log" 2>&1 &
GW=$!
sleep 2
START=$(date -Iseconds); T0=$(date +%s)
# stop the box shortly after the gateway has refused a request for budget reasons
( while sleep 30; do grep -q '"stop": "' "$RUN/gateway-state.json" 2>/dev/null && { sleep 120; podman stop -t 10 baccala-qwencode >/dev/null 2>&1; break; }; done ) &
WD=$!
timeout $((MINUTES + 10))m podman run --rm --name baccala-qwencode --init --network none --userns keep-id \
  -v "$RUN/engine:/work" -v "$RUN/sock:/sock" -v "$RUN/qwen-home:/home/q" -e HOME=/home/q -w /work "$IMAGE" \
  sh -c 'bridge.py & sleep 1; exec qwen --yolo --chat-recording -m '"$MODEL"' -p "$(cat /home/q/prompt.md)"' \
  > "$RUN/qwen-output.txt" 2>&1
RC=$?
kill $WD $GW 2>/dev/null
python3 - "$RUN" "$MODEL" "$START" "$T0" "$RC" <<'PY'
import hashlib, json, pathlib, sys, time
run, model, start, t0, rc = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
st = json.loads((run / "gateway-state.json").read_text()); eng = run / "engine" / "engine.py"
root = run.parents[1]; prompt = (run / "prompt.md").read_text()
meta = {"protocol": "0.1", "experiment": "qwen-code 0.33.1 as the agent (not the Baccalà harness)", "model": model, "endpoint": "http://127.0.0.1:8090",
        "prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
        "budget": {"completion_tokens": int(__import__("os").environ.get("TOKENS", 200000)), "minutes": 240, "tests": 6, "turns": 400}, "started": start,
        "machine": json.loads((root / "machine.json").read_text()),
        "stopped_by": st["stop"] or ("finished" if rc == 0 else f"agent exit {rc}"), "used": st["used"],
        "minutes": round((time.time() - t0) / 60, 1),
        "engine_sha256": hashlib.sha256(eng.read_bytes()).hexdigest() if eng.exists() else None,
        "engine_lines": len(eng.read_text().splitlines()) if eng.exists() else 0}
(run / "generation.json").write_text(json.dumps(meta, indent=1) + "\n")
print(json.dumps({k: meta[k] for k in ("stopped_by", "used", "minutes", "engine_lines")}))
PY
