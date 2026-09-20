"""BeatNet CRNN + causal forward decoding, one 20 ms hop at a time.

Reuse the upstream streaming feature window. Timestamp the last feature's
center, NOT its arrival time. No file-level or future-audio inference.
"""
import collections
import collections.abc
from pathlib import Path

import numpy as np
from .level import EnvelopeActivity


def legacy_compat():
    # madmom 0.16.1 compatibility is scoped to this process, never site-packages.
    for name in ("MutableSequence", "MutableMapping", "Sequence", "Iterable"):
        if not hasattr(collections, name):
            setattr(collections, name, getattr(collections.abc, name))
    for name, value in {"float": float, "int": int, "complex": complex, "bool": bool}.items():
        if name not in np.__dict__:
            setattr(np, name, value)


class BeatDetector:
    rate = 22050
    hop = 441
    window_size = int(0.064 * rate) + 2 * hop
    # Four centered STFT frames at positions 0, hop, 2*hop, 3*hop.
    feature_lag = (window_size - 3 * hop) / rate

    def __init__(self, model=1, decoder="forward", transition_lambda=100, observation_lambda=24):
        legacy_compat()
        import torch
        import BeatNet
        from BeatNet.log_spect import LOG_SPECT
        from BeatNet.model import BDA
        from BeatNet.particle_filtering_cascade import particle_filter_cascade
        from threadpoolctl import threadpool_limits
        from madmom.features.beats import DBNBeatTrackingProcessor

        self.torch = torch
        self.decoder = decoder
        self.make_forward = lambda: DBNBeatTrackingProcessor(fps=50, online=True,
                                                            transition_lambda=transition_lambda,
                                                            observation_lambda=observation_lambda)
        torch.set_num_threads(1)
        # These tiny 20 ms matrices are slower with large BLAS thread pools,
        # especially off the main thread. Limit both NumPy and SciPy pools.
        self.blas_limit = threadpool_limits(limits=1, user_api="blas")
        self.make_features = lambda: LOG_SPECT(sample_rate=self.rate, win_length=int(.064 * self.rate),
                                             hop_size=self.hop, n_bands=[24], mode="stream")
        # online prevents upstream console printing; PF itself remains causal.
        self.make_pf = lambda: particle_filter_cascade(beats_per_bar=[], fps=50, plot=[], mode="online")
        self.model = BDA(272, 150, 2, "cpu")
        weights = Path(BeatNet.__file__).parent / f"models/model_{model}_weights.pt"
        self.model.load_state_dict(torch.load(weights, map_location="cpu", weights_only=True))
        self.model.eval()
        self.reset()
        # Warm up torch/madmom before opening any microphone.
        for _ in range(7):
            self.step(np.zeros(self.hop, dtype=np.float32))
        self.reset()

    def reset(self):
        self.features = self.make_features()
        self.pf = self.make_pf() if self.decoder == "pf" else None
        self.forward = self.make_forward() if self.decoder == "forward" else None
        self.model.hidden = self.torch.zeros(2, 1, 150)
        self.model.cell = self.torch.zeros(2, 1, 150)
        self.window = np.zeros(self.window_size, dtype=np.float32)
        self.frames = 0
        self.activity = EnvelopeActivity()

    def step(self, hop):
        active = self.activity.update(hop)
        self.window[:-self.hop] = self.window[self.hop:]
        self.window[-self.hop:] = hop
        self.frames += 1
        with self.torch.inference_mode():
            if self.frames <= 5:
                pred = np.zeros((1, 2))
            else:
                features = self.features.process_audio(self.window).T[-1].copy()
                x = self.torch.from_numpy(features).unsqueeze(0).unsqueeze(0)
                pred = self.model.final_pred(self.model(x)[0])[:2].T.numpy()
        if self.forward is not None:
            # Beat and downbeat are disjoint softmax classes; both are beats.
            activation = np.clip(np.sum(pred, axis=1), 1e-6, 1-1e-6)
            return bool(len(self.forward.process_online(activation, reset=False))) and active
        result = self.pf.process(pred)
        # Upstream forgets to assign np.delete after injecting extra particles.
        # Restore the intended fixed population after weighting/resampling.
        if len(self.pf.particles) > self.pf.particle_size:
            indices = np.random.choice(len(self.pf.particles), self.pf.particle_size, replace=False)
            self.pf.particles = self.pf.particles[indices]
        detected = len(result) > 0
        # Keep only the last event needed by the PF; avoid unbounded path copies.
        self.pf.path = self.pf.path[-1:].copy()
        return detected and active
