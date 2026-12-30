# Baccalà max profile: Mistral 5 Nano 95B-A7B

| Choice | Value | Source |
|---|---|---|
| Weights | Unsloth `UD-Q4_K_XL`, revision 25d0e957 (see models.json) | as in the strict runs |
| Agent | Mistral Vibe 3.2.9, `vibe --prompt-file … --auto-approve`, in the no-network box of `experiments/vibe`; its own tools, system prompt and history handling (earlier reasoning is sent back, checked) | the makers' coding agent (https://github.com/mistralai/mistral-vibe) |
| Server | Gufo 0.44.0 via llama-swap, MTP sidecar (the model's own multi-token prediction head: exact decoding) | as in the strict runs |
| Sampling | temperature 1.0, top_p 1.0, min_p 0.005 (server defaults; the gateway removes the agent's sampling fields) | Unsloth recipe for Mistral 5 Nano |
| Thinking | `high`, sent by Vibe as `reasoning_effort` and by the gateway as `chat_template_kwargs.reasoning_effort` | Vibe's default for Mistral reasoning models; the levels are low, high, max |
| Tokens per answer | 131,072 | no figure from the makers; the gateway caps every answer |
| Tokens per run | no budget from the makers: safety stops 1,000,000 generated tokens, 1,000 requests, 4 hours | PROTOCOL.md section 6 |
| Test matches | 6 (same as strict) | PROTOCOL.md |
