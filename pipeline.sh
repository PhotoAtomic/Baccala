#!/bin/bash
# Baccalà full pass: generation (GPU) for each model, then official calibration and rating (CPU). Never overlapped.
set -u
cd "$(dirname "$0")"
D=$(date +%Y%m%d)
for m in qwen4-35b-a3b muse-glimmer-1.5 mistral-5-nano; do
  echo "=== generate $m $(date)"
  python3 baccala.py generate --model "$m" --run "$D-$m-1" || echo "generate $m failed"
done
curl -s -X POST 127.0.0.1:8090/api/models/unload >/dev/null; curl -s 127.0.0.1:8090/unload >/dev/null; sleep 20
echo "=== calibrate official $(date)"
python3 baccala.py calibrate --games 40 --only official
for m in qwen4-35b-a3b muse-glimmer-1.5 mistral-5-nano; do
  [ -f "runs/$D-$m-1/engine/engine.py" ] || { echo "no engine for $m"; continue; }
  echo "=== rate $m $(date)"
  python3 baccala.py rate --run "$D-$m-1" --games 40 || echo "rate $m failed"
done
echo "=== done $(date)"
