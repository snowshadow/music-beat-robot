"""Causal diagnostic replay; counts/stability are not annotation accuracy."""
import argparse
import json
import time
import numpy as np
import soundfile as sf
from beatdemo.detector import BeatDetector
from beatdemo.engine import Analysis, Block
from beatdemo.level import InputLevel
from scripts.evaluate_log import score
from pathlib import Path


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("file")
    p.add_argument("--target", type=float, default=-18)
    p.add_argument("--model", type=int, default=1)
    p.add_argument("--decoder", default="forward", choices=["pf", "forward"])
    p.add_argument("--gain", type=float)
    p.add_argument("--reference", help="Optional generated beat annotations, JSON array in seconds")
    p.add_argument("--transition", type=float, default=100)
    p.add_argument("--observation", type=float, default=24)
    args = p.parse_args()
    x, sr = sf.read(args.file, dtype="float32")
    if x.ndim == 2:
        x = np.mean(x, axis=1)
    d = BeatDetector(args.model, args.decoder, args.transition, args.observation)
    np.random.seed(42)
    d.reset()
    events, now = [], [0]
    a = Analysis(d, sr, lambda e: events.append(e) if e["type"] != "wave" else None, lambda: now[0], gain=args.gain)
    a.level = InputLevel(sr, args.target)
    start = time.perf_counter()
    for i in range(0, len(x), round(sr * .02)):
        raw = x[i:i+round(sr * .02)]
        now[0] = (i + len(raw)) / sr
        a.accept(Block(raw, i / sr))
    beats = [e for e in events if e["type"] == "beat"]
    states = [e for e in events if e["type"] == "state"]
    stable = sum(.02 for e in events if e["type"] == "status" and e["state"] == "stable")
    result = {"target_db": args.target, "gain": args.gain, "model": args.model, "decoder": args.decoder,
                      "count": len(beats), "stable_seconds": round(stable, 2),
                      "interval_median_ms": float(np.median(np.diff([e["beat_time_ms"] for e in beats]))) if len(beats)>1 else None,
                      "states": states, "compute_seconds": round(time.perf_counter()-start, 2)}
    if args.reference:
        result["score"] = score(json.loads(Path(args.reference).read_text()), [e["beat_time_ms"]/1000 for e in beats])
    print(json.dumps(result, ensure_ascii=False), flush=True)
