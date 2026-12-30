#!/usr/bin/env python3
"""Pause point between benchmark steps. Called before every generation and rating.

If the file PAUSE exists in the repo root: free the machine (unload the models of the local llama-swap, run the
optional hook ~/.config/baccala/on-pause), wait until PAUSE is removed, then take the machine back (run the optional
hook ~/.config/baccala/on-resume) and wait for an idle CPU. A step that is already running is never interrupted.
The hooks are machine-specific (start or stop background services, and so on) and are not part of the repository.
"""
import os, pathlib, subprocess, time, urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
FLAG = ROOT / "PAUSE"
HOOKS = pathlib.Path.home() / ".config/baccala"
UNLOAD = os.environ.get("BACCALA_UNLOAD_URL", "http://127.0.0.1:8090/unload")


def hook(name):
    h = HOOKS / name
    if h.exists() and os.access(h, os.X_OK):
        subprocess.run([str(h)])


def main():
    if not FLAG.exists():
        return
    t0 = time.time()
    print(f"pause_gate: paused at {time.strftime('%F %T')}", flush=True)
    try:
        urllib.request.urlopen(UNLOAD, timeout=60).read()
    except Exception:
        pass
    hook("on-pause")
    while FLAG.exists():
        time.sleep(30)
    hook("on-resume")
    for _ in range(90):   # back to an idle machine
        if os.getloadavg()[0] < 2.5:
            break
        time.sleep(20)
    print(f"pause_gate: resumed at {time.strftime('%F %T')} after {round((time.time() - t0) / 60)} min", flush=True)


if __name__ == "__main__":
    main()
