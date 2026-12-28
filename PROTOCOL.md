# The Baccalà protocol, version 0.1 (draft, being calibrated)

> A model is as smart as the chess engine it can write.

A model receives the same prompt, the same tools and the same budget. It writes a chess engine. The engine plays a
gauntlet against reference engines of known strength, and its Elo rating is the model's Baccalà score.

## 1. What is fixed

| Item | Value in 0.1 |
|---|---|
| Prompt | `prompts/v0.1.md`, its sha256 is stored with every run |
| Engine language | Python 3.13, standard library only, one file `engine.py`, UCI |
| Budget | 200,000 generated tokens (reasoning included), at most 32,768 per answer, 6 test matches. The token budget is the only real limit: 400 answers is a safety stop (a 120-answer cap stopped Qwen 4 with 92K tokens left on 2026-12-26, which measured working style, not skill). Wall time is not part of the budget (it depends on the inference hardware); a 4-hour safety stop is recorded if hit |
| Tools | `write_file`, `read_file`, `run` (sandbox shell, 120 s), `test_match` (fast games vs `random`, `weak` = anchor `mm2`, `stockfish1320`), `finish` |
| Runtime image | `ghcr.io/photoatomic/baccala:0.1`, digest `sha256:d7d44598c58b6adb5aa621b543ae03ea46cbaeade9f427919a9d53959d25d039` (built from `container/Containerfile`): Stockfish 19 (`sf_19`), fastchess 1.8.3-alpha, python-chess 1.11.2 (anchors only), book `8moves_v3.pgn` |
| Sandbox | no network; the engine runs as uid 2000 and cannot read Stockfish or python-chess; one CPU core per game; 24 GB per container |
| Rating games | time control 120 s + 1 s at the reference speed (scaled, see 3), openings drawn from `8moves_v3.pgn` with a fixed seed, every opening played twice with colours swapped, 200-move cap (draw), no other adjudication |

Everything that makes a run differ (model, quantization, inference engine and its settings, sampling) is recorded with
the run and is what is being compared.

## 2. Anchors (reference opponents)

Stockfish's own `UCI_LimitStrength` levels are calibrated by its authors from 1320 Elo up, at 120 s + 1 s, anchored to
CCRL 40/4. Engines written by models are often weaker, so the ladder continues below 1320 with our own anchors:

| Anchor | What it is | Elo |
|---|---|---|
| `random` | uniformly random legal move | fitted |
| `mm1-r50`, `mm1-r25` | depth-1 material search, 50% / 25% random moves | fitted |
| `mm1` | depth-1 material search (greedy capturer) | fitted |
| `mm2-r25`, `mm2-r10` | depth-2 material alpha-beta, 25% / 10% random moves | fitted |
| `mm2`, `mm3` | depth-2 / depth-3 material alpha-beta | fitted |
| `pasteque` | Pasteque 0.0.0 (GPL-3.0), the weakest open-source engine on CCRL 40/4: 349 Elo. Independent check of the low end, not used to fix the scale | published 349 |
| `sf1320` ... `sf2200` | Stockfish 19, `UCI_LimitStrength=true`, `UCI_Elo` = the number, 1 thread, 16 MB hash | as calibrated by Stockfish |

The `mm` anchors search a fixed depth and ignore the clock, so their strength does not depend on the machine.
`baccala.py calibrate` plays every anchor against its two next stronger neighbours (100 games each pair) and fits all
unknown ratings at once by maximum likelihood, with the Stockfish levels fixed. Pairs with a Stockfish anchor are played
at the official time control. The fitted values are stored in `anchors.json` with their source.

## 3. Different machines

The machine must be idle during generation and rating (`baccala.py` refuses to start otherwise): on an APU the CPU and the
GPU share one power limit, and the first test run on 2026-12-24 measured Qwen 4 at 7.6 tok/s instead of ~120 while 8
Stockfish games and a ComfyUI job were running.


The Stockfish anchors depend on the clock, the `mm` anchors do not, and the candidate engine does. To make machines
comparable, `baccala.py bench` runs `stockfish bench` (1 thread) three times and takes the median nodes per second. The
time control is scaled by `factor = 2,000,000 / measured nps` (reference: GEEKOM A9 Mega, Ryzen AI Max+ 395, about
1.92 M nps, factor 1.04). A machine twice as fast plays with half the time, so both sides get the same amount of
computation as on the reference machine. Games run one per physical core (`BACCALA_CPUSET`), never on SMT siblings.

## 4. Rating

1. Screening: 10 fast games (10 s + 0.1 s, scaled) against each anchor from the weakest up, until the engine scores 0.5 or
   less against one.
2. Official games: 40 games (20 openings x 2 colours) at the official time control against the 3 anchors nearest to the
   screening estimate.
3. Elo = maximum-likelihood rating against those anchors (draws = half points), with a 95% interval from the Fisher
   information. Reported as e.g. `1180 ± 60`.

Losses by illegal move, crash or time are normal losses and are listed in the result.

## 5. One model, several engines

A model does not write the same engine twice. A Baccalà score is the **median of 3 runs** (3 independent generations,
each rated), reported with the 3 values. A single run is shown as provisional.

## 6. Two tracks: strict and max

**Baccalà strict** is everything above: same harness (`baccala.py generate`), same budget, same per-answer limit and
same history handling for every model (the harness sends back content and tool calls, not the reasoning). It compares
models under identical conditions. The scores of 2026-12-26/28 are strict scores.

**Baccalà max** measures the best a model can do. A model trained to work in certain conditions is not denied them.

- Same for every model: the mandate (the task, the engine rules, 6 test matches against the same opponents), no network
  for the agent and the engine, the rating (section 4) and the median of 3 runs (section 5).
- Chosen per model, written in `profiles/<model>.md` with the source of every choice (model card, maker's guide, or a
  measurement here), and published with the score:
  - the agent, chosen by this rule: (1) the agent its makers ship for it (Qwen Code for Qwen 4, Mistral Vibe for
    Mistral 5 Nano); otherwise (2) the agent its makers used in their own demos or evaluations (Pi for Muse Glimmer 1.5,
    used by Meta to present it); otherwise (3) a well-known agent, OpenCode by default. The Baccalà harness is not used
    in max: it has no partial-edit tool and no context compaction. The agent runs in a box with no network whose only
    way out is a gateway like `experiments/qwen-code/gateway.py` (model requests, test matches, limits, log);
  - the serving engine and speculative decoding; a drafter that changes the output is not allowed (checked by a run
    without it);
  - sampling, reasoning effort, chat template, whether earlier reasoning is sent back;
  - the token budget per answer and per run as recommended by the makers. Where they give no per-run figure, safety
    stops only (1,000,000 generated tokens, 4 hours), recorded if hit.
- The prompt is the strict prompt with only the tool section adapted to the agent's tools; its sha256 is stored.

## 7. Open points for 0.2

- Calibrate the official-TC pairs (`mm2`/`mm3` vs `sf1320`) and check the ladder is monotone.
- Decide whether to allow a compiled language (C) as a second track: Python measures the algorithm more than speed.
- Static check of `engine.py` (imports outside the standard library are already impossible; record them anyway).
- Run the whole pipeline in CI-like isolation for third-party submissions.
