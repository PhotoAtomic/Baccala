# Baccalà max profile: Qwen 4 35B-A3B

| Choice | Value | Source |
|---|---|---|
| Weights | Unsloth `Qwen4-35B-A3B-UD-Q4_K_XL` (files of 2026-12-07) | Unsloth: UD-Q4_K_XL within the confidence interval of Q8 on BFCL v3 tool calling (https://unsloth.ai/docs/models/qwen4) |
| Agent | Qwen Code 0.33.1, headless (`-p`), `--yolo`, in the no-network box of `experiments/qwen-code` | the makers' coding agent (https://github.com/QwenLM/qwen-code) |
| Server | Gufo 0.43.0, `--context 1048576`, **no speculative decoding** | with the DFlash2 drafter Qwen Code ended twice out of two with an empty answer after a corrupted reasoning (runs/_invalid/20261228-qwen4-35b-a3b-qwencode-1-empty-answer and -2); without it the same setup worked (20261228-qwen4-35b-a3b-qwencode-nospec-1, Elo 1597 on the strict budget). The makers' drafter is MTP (https://recipes.vllm.ai/Qwen/Qwen4-35B-A3B); MTP not yet checked here |
| Sampling | temperature 1.0, top_p 0.95, top_k 20, min_p 0 (server defaults; the gateway removes the agent's sampling fields) | model card, thinking mode (https://huggingface.co/Qwen/Qwen4-35B-A3B) |
| Reasoning effort | `xhigh` (chat_template_kwargs, injected by the gateway; checked: low 1.5K, high 6.4K, xhigh >12K reasoning tokens on the same question) | model card: "xhigh: for complex tasks where quality matters most" |
| Earlier reasoning sent back | whatever Qwen Code does; logged per request (`reasoning_sent_back` in transcript.jsonl) | model card default `preserve_thinking` on |
| Tokens per answer | 393,216 (262,144 reasoning + 131,072 answer) | model card: maximum output lengths for agentic tasks |
| Tokens per run | no budget from the makers: safety stops 1,000,000 generated tokens, 1,000 requests, 4 hours | PROTOCOL.md section 6 |
| Test matches | 6 (same as strict) | PROTOCOL.md |
