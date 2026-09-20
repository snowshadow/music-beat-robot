import numpy as np
from beatdemo.level import InputLevel, EnvelopeActivity


def test_auto_gain_preserves_raw_and_is_bounded():
    level = InputLevel(22050)
    raw = np.ones(441, np.float32) * .003
    original = raw.copy()
    for _ in range(200):
        result = level.process(raw)
    assert np.array_equal(raw, original)
    assert 20 < level.gain <= 64
    assert np.sqrt(np.mean(result ** 2)) > .1
    assert np.isfinite(level.process(np.ones(441, np.float32) * 20)).all()
    assert np.abs(result).max() <= 1


def test_silence_does_not_increase_gain():
    level = InputLevel(22050)
    for _ in range(200):
        assert not level.process(np.zeros(441, np.float32)).any()
    assert level.gain == 1


def test_flat_envelope_is_not_activity_but_pulses_are():
    gate = EnvelopeActivity()
    rng = np.random.default_rng(17)
    assert not any(gate.update(rng.normal(0, .1, 441)) for _ in range(200))
    found = [gate.update(np.ones(441) * (.1 if i % 25 < 4 else .002)) for i in range(100)]
    assert all(found[-50:])
