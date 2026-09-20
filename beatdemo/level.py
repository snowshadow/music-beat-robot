"""Causal, slowly varying input gain; the original audio is never changed."""
import math
from collections import deque
import numpy as np


class EnvelopeActivity:
    """Reject a flat energy envelope, not a general music/noise classifier.

    Only past 20 ms hops are used. At least 0.5 s of evidence is required.
    """
    def __init__(self):
        self.levels = deque(maxlen=50)

    def update(self, audio):
        self.levels.append(float(np.sqrt(np.mean(audio ** 2))))
        if len(self.levels) < 25:
            return False
        low, high = np.quantile(self.levels, [.1, .9])
        return high > 1.3 * max(low, 1e-6)


class InputLevel:
    def __init__(self, rate, target_db=-18):
        self.rate = rate
        self.target = 10 ** (target_db / 20)
        self.power = None
        self.gain = 1.0

    def process(self, audio):
        dt = len(audio) / self.rate
        power = float(np.mean(audio ** 2))
        if self.power is None:
            self.power = max(power, 1e-8)
        else:
            alpha = 1 - math.exp(-dt / .75)
            self.power += alpha * (power - self.power)
        # Below the raw silence floor, never turn room noise into full level.
        desired = min(64.0, max(.25, self.target / math.sqrt(max(self.power, 1e-8))))
        if power < 10 ** (-60 / 10):
            desired = min(self.gain, desired)
        tau = .12 if desired < self.gain else .6
        new_gain = self.gain + (1 - math.exp(-dt / tau)) * (desired - self.gain)
        ramp = np.linspace(self.gain, new_gain, len(audio), dtype=np.float32)
        output = audio * ramp
        # Soft limiter affects only the model input, not WAV or waveform.
        output = np.tanh(output).astype(np.float32)
        self.gain = new_gain
        return output
