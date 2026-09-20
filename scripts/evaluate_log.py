"""Match detected beat positions to annotations; report lag separately."""
import argparse
import json
from pathlib import Path
import numpy as np


def score(reference, detected, tolerance=.07):
    i = j = matched = 0
    errors = []
    while i < len(reference) and j < len(detected):
        delta = detected[j] - reference[i]
        if abs(delta) <= tolerance:
            errors.append(delta)
            matched += 1
            i += 1
            j += 1
        elif delta < 0:
            j += 1
        else:
            i += 1
    precision = matched / len(detected) if len(detected) else 0
    recall = matched / len(reference) if len(reference) else 0
    return {"reference_beats": len(reference), "detected_beats": len(detected), "matched": matched,
            "precision": round(precision, 3), "recall": round(recall, 3),
            "f1": round(2 * precision * recall / (precision + recall), 3) if precision + recall else 0,
            "matched_error_median_ms": round(float(np.median(errors)) * 1000, 2) if errors else None}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("log")
    p.add_argument("reference")
    p.add_argument("--start", type=float, default=0, help="Explicit evaluation start in audio seconds")
    p.add_argument("--end", type=float, default=float("inf"))
    args = p.parse_args()
    events = [json.loads(line) for line in Path(args.log).read_text().splitlines()]
    beats = [e for e in events if e["type"] == "beat" and args.start <= e["beat_time_ms"] / 1000 <= args.end]
    ref = [t for t in json.loads(Path(args.reference).read_text()) if args.start <= t <= args.end]
    result = score(ref, [e["beat_time_ms"] / 1000 for e in beats])
    lags = [e["emitted_time_ms"] - e["beat_time_ms"] for e in beats]
    result["output_lag_p95_ms"] = round(float(np.percentile(lags, 95)), 2) if lags else None
    result["states"] = [e for e in events if e["type"] == "state"]
    print(json.dumps(result, ensure_ascii=False, indent=2))
