# Baccalà

**A model is as smart as the chess engine it can write.**

Baccalà is a benchmark for language models that can use tools. With a fixed prompt and a fixed token budget, the model
writes a UCI chess engine in Python, using the standard library only. It works through four tools: write a file, read a
file, a sandboxed shell, and a few short test matches. Then the model is switched off. The engine it wrote plays rated
games, on its own, against reference engines of known strength, and its Elo is the model's score.

The score measures how well a model designs, writes and debugs a non-trivial program under a budget. It does not
measure how well the model plays chess: the model is not involved in the rated games.

Results: [worksonmy.com/benchmark](https://worksonmy.com/benchmark/#baccala).
The rules are in [PROTOCOL.md](PROTOCOL.md); this file explains how to run the benchmark.

## Requirements

- Linux x86-64 with podman (rootless is fine), Python 3.11+, curl, git.
- An OpenAI-compatible chat completions endpoint (`/v1/chat/completions`) that serves the model, with tool calling and
  streaming. Examples: llama.cpp `llama-server --jinja`, vLLM, or llama-swap in front of them.
- About 1 GB of disk for the image, and enough CPU cores for the rated games: one game per core.

## Run it

1. **Get the runtime image.** It holds the pinned Stockfish 19, fastchess 1.8.3-alpha, the 8moves_v3 opening book, the
   reference anchors and the sandbox.
   ```
   podman pull ghcr.io/photoatomic/baccala:0.1
   ```
   The published 0.1 image has the digest `sha256:d7d44598c58b6adb5aa621b543ae03ea46cbaeade9f427919a9d53959d25d039`: check it with
   `podman image inspect --format '{{.Digest}}' ghcr.io/photoatomic/baccala:0.1` and report it with your results.
   To build it yourself instead, run `container/fetch-vendor.sh`. It downloads every input and checks it against its
   sha256. Then run `podman build -t ghcr.io/photoatomic/baccala:0.1 -f container/Containerfile .`. Use the environment
   variable `BACCALA_IMAGE` to point to any other image name.

2. **Choose the cores.** Use one logical CPU per physical core and leave out the SMT siblings. On a 16-core CPU with
   SMT that is usually `export BACCALA_CPUSET=0-15`; `lscpu -e` shows which CPU belongs to which core.

3. **Measure the machine.**
   ```
   python3 baccala.py bench
   ```
   This writes `machine.json`, with the Stockfish bench speed and the time-control factor. A machine twice as fast as
   the reference one plays with half the time, so the engines get the same amount of computation everywhere.

4. **Let the model write its engine.** The machine must be idle: no other GPU job, nothing heavy on the CPU. On machines
   where the CPU and the GPU share a power limit, any other load slows the model down. `baccala.py` refuses to start if
   the load is high or other containers are running. Name your model server's container in
   `BACCALA_SERVER_CONTAINERS=name1,name2` to allow it.
   ```
   python3 baccala.py generate --model <served-model-name> --run <date>-<model>-1 --endpoint http://127.0.0.1:8080
   ```
   This writes `runs/<run>/`, which holds:
   - `engine/`, the model's workspace and the engine;
   - `transcript.jsonl`, every answer and every tool result;
   - `generation.json`, the budget used and how the run stopped;
   - `progress.txt`, the live speed.

   Serve the model with its recommended sampling settings, and record them.

5. **Rate the engine.** Stop the model server first, so the machine is idle again.
   ```
   python3 baccala.py rate --run <run>
   ```
   First comes screening: 10 fast games against each anchor, from the weakest up. Then 40 games at 120 s + 1 s per side
   against each of the 3 nearest anchors. The result goes to `runs/<run>/rating.json`: the Elo, its 95% interval and
   every score.

6. **Repeat.** Run steps 4 and 5 three times in total. The model's score is the median of the three runs.

`pipeline-gen.sh` runs steps 4 and 5 for several models in a row. Edit its model list first.

Every run is stamped with the exact model version (`models.json`: weights file and sha256, or the API model id and the
ids the API actually served) and the date of the experiment, by `tools/stamp_model.py`, which `generate` and the
`run.sh` scripts call at the end. Add your model to `models.json` before the first run.

### Remote models (Claude) on the strict track

`baccala.py generate` talks to the Anthropic API directly when the model name starts with `claude-`. It needs the
`anthropic` Python package (2.25.0 here, for example in a virtual environment) and the API key in
`~/.config/baccala/anthropic.key` (mode 600; it is never written to the run folder). Example:
```
.venv-claude/bin/python baccala.py generate --model claude-opus-5-6 --run <date>-claude-opus-5-6-1
```
Rate as in step 5. `python3 tools/api_ledger.py` writes `runs/api-ledger.md`: money, requests, tokens and time of every
API run, discarded ones included. Set a spend limit in the Console: a run stopped by it is a harness failure.

## The max track

The max track (PROTOCOL.md, section 6) lets each model work with its own agent and its makers' recommended settings.
Each agent runs in a box with no network, built from `experiments/<agent>/Containerfile`. Its only way out is a gateway
on the host that forwards model requests, serves the test matches, enforces the limits and logs everything in
`transcript.jsonl`. The choices for each model, with their sources, are in `profiles/<model>.md`.

1. **Build the agent boxes** you need:
   ```
   podman build -t localhost/baccala-qwencode:0.33.1 experiments/qwen-code        # Qwen Code
   podman build -t localhost/baccala-vibe:3.2.9 experiments/vibe                  # Mistral Vibe
   podman build -t localhost/baccala-pi:1.12.0 experiments/pi                     # Pi
   podman build -t localhost/baccala-claude-agent:0.2.205 experiments/claude-agent # Claude Agent SDK
   ```
2. **Serve the model** as its profile says (server, speculative decoding, sampling, context), then **generate**. The
   commands used for the published runs, one per model (`N` is the run name, e.g. `20261229-mistral-5-nano-max-1`):
   ```
   # Qwen 4 35B-A3B: Gufo 0.43.0 on port 5899 without speculative decoding (see the profile)
   ENDPOINT=http://127.0.0.1:5899 MODEL=qwen4-35b-a3b TRACK=max PROFILE=profiles/qwen4-35b-a3b.md EFFORT=xhigh \
     TOKENS=1000000 TURNS=1000 MINUTES=240 TURN_TOKENS=393216 experiments/qwen-code/run.sh $N
   # Mistral 5 Nano: Gufo 0.44.0 with MTP, through llama-swap on port 8090
   MODEL=mistral-5-nano TRACK=max PROFILE=profiles/mistral-5-nano.md THINKING=high EFFORT=high \
     TOKENS=1000000 TURNS=1000 MINUTES=240 TURN_TOKENS=131072 experiments/vibe/run.sh $N
   # Muse Glimmer 1.5: llama.cpp (Vulkan) with the DFlash drafter, depth 7, through llama-swap on port 8090
   MODEL=muse-glimmer-1.5 TRACK=max PROFILE=profiles/muse-glimmer-1.5.md THINKING=xhigh EFFORT=xhigh \
     TOKENS=1000000 TURNS=1000 MINUTES=240 TURN_TOKENS=131072 experiments/pi/run.sh $N
   # Claude (API key as above; USD is a hard spending cap enforced by the gateway)
   MODEL=claude-opus-5-6 USD=30 EFFORT=xhigh TRACK=max PROFILE=profiles/claude-opus-5-6.md experiments/claude-agent/run.sh $N
   MODEL=claude-fable-5-2 USD=45 EFFORT=xhigh TRACK=max PROFILE=profiles/claude-fable-5-2.md experiments/claude-agent/run.sh $N
   ```
   Each `run.sh` writes the same files as `generate` (`generation.json` also records the track, the agent, the profile
   and the settings) plus the agent's own log.
3. **Stop the model server and rate** exactly as in step 5: the rating is the same for both tracks.

`experiments/common/mock_openai.py` is a fake model server for checking a new box end to end without a GPU.

### Ratings above the old ladder

The ladder goes up to Stockfish 3190, then Stockfish at full strength as a ceiling (PROTOCOL.md, section 4). A run
rated before a ladder extension is rated again: move `rating.json` and `rating/` to `rating-ladder-<old top>.json` and
`rating-ladder-<old top>/`, then run `rate` again. Only the new rating is published.

### Pausing a long series

`tools/pause_gate.py` runs at the start of every `generate`, `rate` and `run.sh`. If a file named `PAUSE` exists in the
repository root, it waits there, between two steps, until the file is removed and the machine is idle again. A step
already running is never interrupted, so its measure stays clean. On pause it unloads the models of a llama-swap on
port 8090 (`BACCALA_UNLOAD_URL` to change it) and runs `~/.config/baccala/on-pause` if it exists; on resume it runs
`~/.config/baccala/on-resume`. Put there what your machine needs, such as starting and stopping background services.

## Do not change

To keep results comparable, leave these exactly as they are:
- `anchors.json`: the anchors and their Elo, calibrated once for each protocol version;
- `prompts/v0.1.md`, the budget and the time controls;
- on the max track, the profiles of published runs (a different choice is a different profile, with its own source).

Report any change to them as a different protocol version. `calibrate` exists to build a new protocol version, not for a
normal run.

## Submit results

The site [worksonmy.com/benchmark](https://worksonmy.com/benchmark/) explains which data to send and how; see
[METHOD.md](https://worksonmy.com/benchmark/METHOD.md). In short, open a pull request with these items:
- each run's `generation.json` and `rating.json`, with the track and, on the max track, the profile;
- the engine;
- the transcript;
- a description of the model, its quantization, the server and the exact command line.

## Licence

Baccalà (the code, the prompt and the anchors in this repository) is free software under the GNU General Public
License v3.0: see [LICENSE](LICENSE).

### Components in the image

The image redistributes:
- Stockfish 19 (GPL-3.0, official release binary);
- Pasteque 0.0.0 (GPL-3.0, built from source in the image);
- fastchess (MIT);
- python-chess (GPL-3.0).

Their licences are in the image, in `/opt/baccala/licenses`. Their sources are at the pinned upstream versions listed in
`container/fetch-vendor.sh`.
