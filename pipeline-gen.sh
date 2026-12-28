#!/bin/bash
# Baccalà: generation (GPU) for each model, then rating (CPU). R = run number (default 1). Waits for the 1-minute load to settle before each step.
set -u
cd "$(dirname "$0")"
D=${D:-$(date +%Y%m%d)}
R=${R:-1}
MODELS=${MODELS:-qwen4-35b-a3b muse-glimmer-1.5 mistral-5-nano}
settle() { for i in $(seq ${SETTLE_TRIES:-60}); do awk '{exit !($1<2.5)}' /proc/loadavg && return; sleep 20; done; }
for m in $MODELS; do
  [ -f "runs/$D-$m-$R/generation.json" ] && continue
  settle; echo "=== generate $m $(date)"
  python3 baccala.py generate --model "$m" --run "$D-$m-$R" || echo "generate $m failed"
done
curl -s 127.0.0.1:8090/unload >/dev/null; sleep 30
for m in $MODELS; do
  [ -f "runs/$D-$m-$R/engine/engine.py" ] || { echo "no engine for $m"; continue; }
  [ -f "runs/$D-$m-$R/rating.json" ] && continue
  settle; echo "=== rate $m $(date)"
  python3 baccala.py rate --run "$D-$m-$R" --games 40 || echo "rate $m failed"
done
echo "=== done $(date)"
