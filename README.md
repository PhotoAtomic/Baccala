# Baccalà

**A model is as smart as the chess engine it can write.**

Baccalà is a benchmark for language models that can use tools. With a fixed prompt and a fixed token budget, the model
writes a UCI chess engine in Python, using the standard library only. It works through four tools: write a file, read a
file, a sandboxed shell, and a few short test matches. Then the model is switched off. The engine it wrote plays rated
games, on its own, against reference engines of known strength, and its Elo is the model's score.

The score measures how well a model designs, writes and debugs a non-trivial program under a budget. It does not
measure how well the model plays chess: the model is not involved in the rated games.

Results of local models: [worksonmy.com/benchmark](https://worksonmy.com/benchmark/#baccala).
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

## Do not change

To keep results comparable, leave these exactly as they are:
- `anchors.json`: the anchors and their Elo, calibrated once for each protocol version;
- `prompts/v0.1.md`, the budget and the time controls.

Report any change to them as a different protocol version. `calibrate` exists to build a new protocol version, not for a
normal run.

## Submit results

The site [worksonmy.com/benchmark](https://worksonmy.com/benchmark/) explains which data to send and how; see
[METHOD.md](https://worksonmy.com/benchmark/METHOD.md). In short, open a pull request with these items:
- each run's `generation.json` and `rating.json`;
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
