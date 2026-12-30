#!/usr/bin/env python3
"""Inside the box: the Claude Agent SDK (the Claude Code harness as a library) on the Baccalà mandate.

Settings come from the environment (MODEL, EFFORT); the prompt from /home/c/prompt.md. Every message of the session
is appended to /home/c/messages.jsonl; the final result to /home/c/result.json.
"""
import asyncio, dataclasses, json, os, pathlib

from claude_agent_sdk import ClaudeAgentOptions, ResultMessage, query

HOME = pathlib.Path("/home/c")


def plain(m):
    try:
        d = dataclasses.asdict(m)
    except TypeError:
        d = {"repr": repr(m)}
    return {"type": type(m).__name__, **d}


async def main():
    opts = ClaudeAgentOptions(
        model=os.environ["MODEL"],
        effort=os.environ["EFFORT"],
        cwd="/work",
        tools={"type": "preset", "preset": "claude_code"},
        system_prompt={"type": "preset", "preset": "claude_code"},
        disallowed_tools=["WebSearch", "WebFetch"],   # the box has no network
        permission_mode="bypassPermissions",
        setting_sources=[],
        stderr=lambda line: open(HOME / "cli-stderr.txt", "a").write(line + "\n"),
    )
    prompt = (HOME / "prompt.md").read_text()
    with open(HOME / "messages.jsonl", "a") as log:
        async for m in query(prompt=prompt, options=opts):
            log.write(json.dumps(plain(m), default=str) + "\n"); log.flush()
            if isinstance(m, ResultMessage):
                (HOME / "result.json").write_text(json.dumps(plain(m), default=str, indent=1) + "\n")
                print(f"result: {m.subtype}, turns {m.num_turns}, cost estimate {m.total_cost_usd}")


asyncio.run(main())
