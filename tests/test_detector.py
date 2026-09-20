import numpy as np
import pytest
from beatdemo.detector import BeatDetector


def test_streaming_features_have_documented_center_and_reset_is_safe():
    d = BeatDetector()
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
