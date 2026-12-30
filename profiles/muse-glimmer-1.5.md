# Baccalà max profile: Muse Glimmer 1.5 30B

| Choice | Value | Source |
|---|---|---|
| Weights | Meta INT4 QAD GGUF (see models.json) | as in the strict runs |
| Agent | Pi 1.12.0 (`@earendil-works/pi-coding-agent`), `pi --mode json`, tools read, bash, edit, write, in the no-network box of `experiments/pi`; earlier reasoning is sent back (checked) | Meta has no coding agent of its own; its Glimmer demos used Pi (agent rule, PROTOCOL.md section 6) |
| Server | llama.cpp 18e1bd7e (Vulkan) via llama-swap, DFlash drafter from Meta's release, depth 7 (speculative decoding: exact) | as in the strict runs |
| Sampling | temperature 1.0, top_p 0.95, top_k 64 (server defaults; the gateway removes the agent's sampling fields) | model card |
| Thinking | `xhigh`, sent by Pi as `reasoning_effort` and by the gateway as `chat_template_kwargs.reasoning_effort` | model card: effort low to xhigh, default xhigh |
| Tokens per answer | 131,072 | no figure from the makers; the gateway caps every answer |
| Tokens per run | no budget from the makers: safety stops 1,000,000 generated tokens, 1,000 requests, 4 hours | PROTOCOL.md section 6 |
| Test matches | 6 (same as strict) | PROTOCOL.md |
