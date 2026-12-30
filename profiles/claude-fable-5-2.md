# Baccalà max profile: Claude Fable 5.2

| Choice | Value | Source |
|---|---|---|
| Model | `claude-fable-5-2` on the Anthropic API (prices $8 / 40 per million input / output tokens) | https://platform.claude.com/docs/en/about-claude/models/overview |
| Agent | Claude Agent SDK 0.2.205 (Python) with its bundled Claude Code CLI: `claude_code` system prompt and tools, `bypassPermissions`, no setting files; WebSearch and WebFetch removed (the box has no network). Box and gateway: `experiments/claude-agent` | the makers' agent harness (https://code.claude.com/docs/en/agent-sdk/overview); the promotional API credit covers the Agent SDK |
| Thinking | adaptive (Claude Code's own request: `thinking: {type: adaptive}`); earlier thinking blocks are sent back, as Claude Code does (logged per request as `thinking_sent_back`) | model default |
| Effort | `xhigh` | Anthropic suggests starting at high and using xhigh where a gain is measured; xhigh is the Claude Code default for coding and the hardest task here is long-horizon coding |
| Tokens per answer | 128,000 (`CLAUDE_CODE_MAX_OUTPUT_TOKENS`) | the model's maximum output |
| Prompt cache | 1 hour TTL (`ENABLE_PROMPT_CACHING_1H`): cost only, the model sees the same input | https://code.claude.com/docs/en/env-vars |
| Fallback model | none: a refusal or an API error ends the run and is reported | benchmark cleanliness |
| Tokens per run | no budget from the makers: safety stops 1,000,000 generated tokens (main model), 1,000 requests, 4 hours | PROTOCOL.md section 6 |
| Cost cap | $45 for the run, counted by the gateway from the API usage; a run stopped by it is reported as such | the promotional credit (about $80 left on 2026-12-28) |
| Test matches | 6 (same as strict) | PROTOCOL.md |
| Runs | 1 (strict and max), a rough comparison only; more runs if more credit becomes available | user decision 2026-12-28 |
