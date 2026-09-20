"""Generate an annotated drum pattern for timing checks, not a music benchmark."""
import argparse
from pathlib import Path
import json
import numpy as np
import soundfile as sf


def make_pattern(bpm=120, seconds=30, rate=48000):
    rng = np.random.default_rng(42)
    audio = np.zeros(round(seconds * rate), dtype=np.float32)
    times = np.arange(1, seconds - .5, 60 / bpm)

    def add(t, sound):
        start = round(t * rate)
        count = min(len(sound), len(audio) - start)
        if count > 0:
            audio[start:start+count] += sound[:count]

    for i, at in enumerate(times):
        t = np.arange(round(.16 * rate)) / rate
        kick = np.sin(2 * np.pi * (55*t + 30*.018*(1-np.exp(-t/.018)))) * np.exp(-t/.036)
        add(at, .65 * kick)
        if i % 2:
            add(at, .18 * rng.standard_normal(len(t)) * np.exp(-t/.022))
        ht = np.arange(round(.035 * rate)) / rate
        for offset in (0, 30 / bpm):
            add(at + offset, .055 * rng.standard_normal(len(ht)) * np.exp(-ht/.008))
    return audio, times


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--bpm", type=float, default=120)
    p.add_argument("--seconds", type=float, default=30)
    p.add_argument("--output", default="artifacts/drums-120.wav")
    p.add_argument("--pause-change", action="store_true", help="120 BPM, silence, then 90 BPM")
    args = p.parse_args()
    audio, times = make_pattern(args.bpm, args.seconds)
    if args.pause_change:
        first, first_times = make_pattern(120, 12)
        second, second_times = make_pattern(90, 24)
        audio = np.concatenate((first, np.zeros(2 * 48000, np.float32), second))
        times = np.concatenate((first_times, second_times + 14))
    path = Path(args.output)
    path.parent.mkdir(parents=True, exist_ok=True)
    sf.write(path, audio, 48000)
    path.with_suffix(".beats.json").write_text(json.dumps(times.tolist()))
    print(path)
