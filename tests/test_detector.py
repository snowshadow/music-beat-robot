import numpy as np
import pytest
from beatdemo.detector import BeatDetector


def test_streaming_features_have_documented_center_and_reset_is_safe():
    d = BeatDetector(decoder="pf")
    # madmom's last (4th) centered frame is at 3 * hop in the rolling window.
    frames = d.features.pipe.processors[1].processors[0].processors[0]
    assert frames.origin == 0
    assert frames.num_frames == 4
    assert d.feature_lag == pytest.approx((d.window_size - 3 * d.hop) / d.rate)
    d.model.final_pred = lambda _: d.torch.tensor([[.99], [.005], [.005]])
    for _ in range(30):
        d.step(np.ones(441, np.float32) * .1)
        assert len(d.pf.particles) <= d.pf.particle_size
        assert len(d.pf.path) == 1
    d.reset()  # regression: inference-mode hidden tensors cannot be zeroed in-place
    assert d.frames == 0
    assert not d.model.hidden.any()


@pytest.mark.parametrize("amplitude", [0, .0001, .003, .1])
def test_online_noise_never_enters_steady_tracking(amplitude):
    from beatdemo.engine import Analysis, Block
    detector = BeatDetector()
    events, now = [], [0]
    analysis = Analysis(detector, 22050, events.append, lambda: now[0])
    rng = np.random.default_rng(17)
    for i in range(1500):
        now[0] = (i + 1) * .02
        analysis.accept(Block(rng.normal(0, amplitude, 441).astype(np.float32), i * .02))
    assert not any(e['type'] == 'state' and e['state'] == 'stable' for e in events)
    # AGC's initial ramp can produce transients; steady noise cannot sustain beats.
    assert not any(e['type'] == 'beat' and e['beat_time_ms'] > 5000 for e in events)


@pytest.mark.parametrize("bpm", [90, 120, 150])
def test_annotated_drums_remain_detectable(bpm):
    from beatdemo.engine import Analysis, Block
    from scripts.make_fixture import make_pattern
    from scripts.evaluate_log import score
    audio, reference = make_pattern(bpm, 20)
    events, now = [], [0]
    analysis = Analysis(BeatDetector(), 48000, events.append, lambda: now[0])
    for i in range(0, len(audio), 960):
        now[0] = (i + 960) / 48000
        analysis.accept(Block(audio[i:i+960], i / 48000))
    beats = [e['beat_time_ms'] / 1000 for e in events if e['type'] == 'beat']
    assert score(reference, beats)['f1'] >= .85
    assert any(e['type'] == 'state' and e['state'] == 'stable' for e in events)
