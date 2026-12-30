#!/usr/bin/env python3
"""Money and time spent on the Anthropic API by every Claude run (strict, max, discarded), from the transcripts.

Writes runs/api-ledger.json and runs/api-ledger.md. Costs are computed from the usage the API returned, at list
prices; the Console's billing page is the authority (it showed 10.89 USD spent after the first two strict runs).
Time: wall = the whole generation; api = waiting for the model; rest = the agent's own tools (tests, experiments).
"""
import json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "experiments/claude-agent"))
from gateway import cost  # noqa: E402


def ledger(run):
    gen = json.loads((run / "generation.json").read_text()) if (run / "generation.json").exists() else {}
    model = gen.get("model") or next(m for m in ("claude-opus-5-6", "claude-fable-5-2") if m in run.name)
    usd, api, req, out, by = 0.0, 0.0, 0, 0, {}
    for line in open(run / "transcript.jsonl"):
        r = json.loads(line)
        if "usage" not in r:
            continue
        m = r.get("model", model)
        u = dict(r["usage"]); u.setdefault("output_tokens", u.get("completion_tokens", 0))
        c = cost(m, u)
        usd += c; api += r.get("seconds", 0); req += 1
        if r.get("main", True): out += u["output_tokens"]
        by[m] = round(by.get(m, 0) + c, 4)
    wall = gen.get("minutes", 0) * 60
    return {"run": run.name, "model": model, "date": str(gen.get("started", ""))[:10],
            "served_model_ids": (gen.get("model_version") or {}).get("served_model_ids", []), "track": gen.get("track", "strict"), "discarded": run.parent.name == "_invalid",
            "stopped_by": gen.get("stopped_by"), "requests": req, "output_tokens": out, "usd": round(usd, 2), "usd_by_model": by,
            "wall_minutes": round(wall / 60, 1), "api_minutes": round(api / 60, 1), "tool_minutes": round(max(0, wall - api) / 60, 1),
            "tests": (gen.get("used") or {}).get("tests"), "engine_lines": gen.get("engine_lines")}


rows = [ledger(r) for r in sorted(list((ROOT / "runs").glob("*claude-*")) + list((ROOT / "runs/_invalid").glob("*claude-*")))
        if (r / "transcript.jsonl").exists()]
(ROOT / "runs/api-ledger.json").write_text(json.dumps(rows, indent=1) + "\n")
md = ["# Anthropic API ledger", "", "Computed from the API usage at list prices (Console billing is the authority).", "",
      "| Run | Model (served ID) | Date | Track | Stopped by | Requests | Output tokens | USD | Wall min | API min | Tool min |", "|---|---|---|---|---|---|---|---|---|---|---|"]
for r in rows:
    md.append(f"| {r['run']}{' (discarded)' if r['discarded'] else ''} | {r['model']} ({', '.join(r['served_model_ids']) or 'not recorded'}) | {r['date']} | {r['track']} | {str(r['stopped_by'])[:40]} | {r['requests']} | "
              f"{r['output_tokens']:,} | {r['usd']:.2f} | {r['wall_minutes']} | {r['api_minutes']} | {r['tool_minutes']} |")
md += ["", f"Total: {sum(r['usd'] for r in rows):.2f} USD, {sum(r['wall_minutes'] for r in rows) / 60:.1f} hours of generation."]
(ROOT / "runs/api-ledger.md").write_text("\n".join(md) + "\n")
print("\n".join(md))
