import numpy as np
from beatdemo.engine import Analysis, Block
from scripts.evaluate_log import score


class FakeDetector:
    hop = 441
    feature_lag = .044

    def __init__(self):
        self.resets = 0
        self.steps = 0

    def reset(self):
        self.resets += 1

    def step(self, hop):
        self.steps += 1
        return self.steps % 25 == 0


def test_continuous_resampling_preserves_audio_time_and_reset_after_gap():
    events, now = [], [0]
    detector = FakeDetector()
    a = Analysis(detector, 48000, events.append, lambda: now[0])
    for i in range(100):
        now[0] = (i + 1) * .02
        a.accept(Block(np.ones(960, np.float32) * .1, i * .02))
    beats = [e for e in events if e["type"] == "beat"]
    assert len(beats) >= 3
    assert detector.resets == 1
    assert abs(beats[0]["beat_time_ms"] - 456) < 1
    assert all(0 <= e["emitted_time_ms"] - e["beat_time_ms"] < 150 for e in beats)
    now[0] = 4.02
    a.accept(Block(np.ones(960, np.float32) * .1, 4.0))
    assert detector.resets == 2
    assert a.discontinuities == 1
    assert a.tracker.state == "recapturing"


def test_silence_does_not_emit_beats_and_resets_only_once():
    detector = FakeDetector()
    events, now = [], [0]
    a = Analysis(detector, 48000, events.append, lambda: now[0])
    for i in range(130):
        now[0] = (i + 1) * .02
        signal = np.ones(960, np.float32) * (.1 if i < 30 else 0)
        a.accept(Block(signal, i * .02))
    assert a.tracker.state == "waiting"
    assert detector.resets == 2
    assert all(e["emitted_time_ms"] < 650 for e in events if e["type"] == "beat")


def test_evaluation_does_not_match_multiple_detections_to_one_reference():
    result = score([1, 2, 3], [1, 1.01, 2, 3])
    assert result["matched"] == 3
    assert result["precision"] == .75
