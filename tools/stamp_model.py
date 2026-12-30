#!/usr/bin/env python3
"""Add model_version (exact model and server, from models.json) and experiment_date to a run's generation.json.

API runs also get the model IDs the API itself returned (from the transcript). Idempotent; safe on old runs.
Usage: stamp_model.py <run dir> [<run dir> ...]
"""
import json, pathlib, sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
REG = json.loads((ROOT / "models.json").read_text())


def served_ids(run):
    ids = set()
    t = run / "transcript.jsonl"
    if t.exists():
        for line in open(t):
            r = json.loads(line)
            for k in (r.get("served_model"), (r.get("usage") or {}).get("model")):
                if k: ids.add(k)
    return sorted(ids)


def stamp(run):
    p = run / "generation.json"
    if not p.exists():
        return f"{run.name}: no generation.json"
    g = json.loads(p.read_text())
    e = REG.get(g["model"])
    if e is None:
        return f"{run.name}: model {g['model']} not in models.json"
    v = {k: e[k] for k in e if k != "servers"}
    if "servers" in e:
        nospec = "5899" in str(g.get("endpoint")) or "nospec" in run.name
        v["server"] = e["servers"].get("max") if nospec else e["servers"]["strict"]
    ids = served_ids(run)
    if ids:
        v["served_model_ids"] = ids
    g["model_version"] = v
    g["experiment_date"] = str(g.get("started", ""))[:10]
    p.write_text(json.dumps(g, indent=1) + "\n")
    return f"{run.name}: {v['name']}, {g['experiment_date']}" + (f", served {ids}" if ids else "")


if __name__ == "__main__":
    for a in sys.argv[1:]:
        print(stamp(pathlib.Path(a)))
