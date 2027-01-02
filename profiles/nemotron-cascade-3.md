# Baccalà max profile: Nemotron-Labs Cascade 3 30B-A3B

| Choice | Value | Source |
|---|---|---|
| Weights | bartowski Q4_K_M GGUF (see models.json) | Q4 class like the other local models; Q8_0 measured slower (52 vs 64 tok/s) and not better on the battery of 2026-12-31 |
| Agent | Claude Code, as bundled in the Claude Agent SDK 0.2.205 (claude_code tool and system-prompt presets, WebSearch/WebFetch off: no network), in the no-network box of `experiments/claude-agent`, run with `UPSTREAM` = the local server; earlier reasoning is sent back (checked: `clear_thinking keep all`) | NVIDIA has no agent of its own; its card evaluates terminal tasks with mini-swe-agent and Claude Code 2.1.332 and lists Claude Code, OpenCode, OpenHands as supported. Claude Code chosen by the user as the more complete one (agent rule, PROTOCOL.md section 6) |
| Server | llama.cpp 18e1bd7e (Vulkan) via llama-swap, Anthropic-compatible `/v1/messages`, no speculative decoding | NVIDIA publishes no drafter |
| Sampling | temperature 1.0, top_p 0.95 (server settings) | model card: the values NVIDIA uses with Claude Code |
| Thinking | on (template default `enable_thinking=true`, history kept); Claude Code sends effort `xhigh`, which llama.cpp does not use | model card |
| Tokens per answer | 131,072 | no figure from the makers; the gateway caps every answer |
| Tokens per run | no budget from the makers: safety stops 1,000,000 generated tokens, 1,000 requests, 4 hours | PROTOCOL.md section 6 |
| Test matches | 6 (same as strict) | PROTOCOL.md |
