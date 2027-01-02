#!/bin/bash
# Nemotron Cascade 3: 3 strict runs, then (TRACKS=all) 3 max runs (Claude Code), each generated (GPU) then rated (CPU), never overlapped.
# Scheduled for 2027-01-01 01:00. Services and voice handed over by ~/.config/baccala/on-resume / on-pause.
set -u
export PATH=$HOME/.local/bin:$HOME/admin/bin:$PATH
cd ~/Projects/PhotoAtomic/Baccala
M=nemotron-cascade-3
T=$(overlord request "Baccalà Nemotron Cascade 3: ${TITLE:-3 strict runs}, generation and rating" -k baccala-series --cpu 16 --ram 40 --gtt 40 --gpu excl -m ${MINUTES_EST:-420} -p normal --note "strict ~1h gen, max up to 4h gen, rating ~1h each, measured on earlier series" | grep -o 'T[0-9]*' | head -1)
echo "ticket $T $(date)"; overlord wait "$T" --quiet; overlord start "$T"
trap '~/.config/baccala/on-pause; overlord done "$T"' EXIT
~/.config/baccala/on-resume; sleep 60
settle() { for i in $(seq 90); do awk '{exit !($1<2.5)}' /proc/loadavg && return; sleep 20; done; }   # generate refuses to start on a busy machine
unload() { curl -s 127.0.0.1:8090/unload >/dev/null; sleep 30; }
rate() { python3 tools/pause_gate.py; echo "=== rate $1 $(date)"; python3 baccala.py rate --run "$1" --games 40 || echo "rate $1 failed"; }
for R in ${STRICT_RUNS-1 2 3}; do
  N=${D:-$(date +%Y%m%d)}-$M-$R
  python3 tools/pause_gate.py; settle; echo "=== generate $N $(date)"
  python3 baccala.py generate --model $M --run "$N" || echo "generate $N failed"
  unload
  [ -f "runs/$N/engine/engine.py" ] && rate "$N"
done
[ "${TRACKS:-strict}" = strict ] && { echo "=== strict done, max not scheduled $(date)"; exit 0; }
for R in 1 2 3; do
  N=$(date +%Y%m%d)-$M-max-$R
  python3 tools/pause_gate.py; settle; echo "=== generate $N $(date)"
  MODEL=$M UPSTREAM=http://127.0.0.1:8090 TRACK=max PROFILE=profiles/nemotron-cascade-3.md EFFORT=xhigh \
    TOKENS=1000000 TURNS=1000 MINUTES=240 TURN_TOKENS=131072 experiments/claude-agent/run.sh "$N" || echo "generate $N failed"
  unload
  [ -f "runs/$N/engine/engine.py" ] && rate "$N"
done
echo "=== all done $(date)"
