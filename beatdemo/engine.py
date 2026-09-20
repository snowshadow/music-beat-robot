"""Audio capture, bounded processing, causal replay, and JSONL recording."""
from dataclasses import dataclass
from datetime import datetime
import json
from pathlib import Path
import queue
import threading
import time
import traceback

import numpy as np

from .tracking import Tracker
from .level import InputLevel
from . import __version__


@dataclass
class Block:
    audio: np.ndarray
    start: float
    discontinuity: bool = False


class Analysis:
    def __init__(self, detector, rate, emit, clock, gain=None):
        import soxr
        self.soxr = soxr
        self.detector, self.rate, self.emit, self.clock = detector, rate, emit, clock
        self.gain = gain
        self.level = InputLevel(rate)
        self.tracker = Tracker()
        self.resampler = None
        self.pending = np.zeros(0, np.float32)
        self.base = None
        self.expected = None
        self.processed = 0
        self.quiet = False
        self.last_wave = -1
        self.discontinuities = 0

    def reset_audio(self, start):
        self.detector.reset()
        self.resampler = self.soxr.ResampleStream(self.rate, 22050, 1, dtype="float32", quality="LQ")
        self.pending = np.zeros(0, np.float32)
        self.base, self.processed = start, 0

    def flush_states(self):
        for event in self.tracker.transitions:
            self.emit(event)
        self.tracker.transitions.clear()

    def accept(self, block):
        end = block.start + len(block.audio) / self.rate
        now = self.clock()
        discontinuity = block.discontinuity or (self.expected is not None and abs(block.start - self.expected) > .01)
        self.expected = end
        if self.base is None or discontinuity:
            self.reset_audio(block.start)
            if discontinuity:
                self.discontinuities += 1
                self.tracker.reset(now, "音频丢帧或积压，已重置")
                self.emit({"type": "warning", "message": "音频不连续，重新捕捉", "time_ms": now * 1000})
        raw = block.audio
        rms = float(np.sqrt(np.mean(raw ** 2)))
        peak = float(np.max(np.abs(raw)))
        db = 20 * np.log10(max(rms, 1e-8))
        normalized = self.level.process(raw) if self.gain is None else raw * self.gain
        actual_gain = self.level.gain if self.gain is None else self.gain
        effective_db = 20 * np.log10(max(float(np.sqrt(np.mean(normalized ** 2))), 1e-8))
        # Silence is measured before normalization; a 20 ms trough is not a
        # reason to veto a beat supported by the preceding model window.
        audible = db > -60
        reset = self.tracker.audio(audible, now, end)
        if reset:
            self.reset_audio(end)
        self.flush_states()
        # 5 ms min/max buckets preserve transients without repainting raw PCM.
        size = max(1, round(self.rate * .005))
        points = [[block.start + i / self.rate, float(np.min(raw[i:i+size])), float(np.max(raw[i:i+size]))]
                  for i in range(0, len(raw), size)]
        self.emit({"type": "wave", "points": points, "time": end, "db": round(db, 1), "effective_db": round(effective_db, 1), "gain": round(actual_gain, 1),
                   "peak": peak, "discontinuities": self.discontinuities})
        # After silence do not let the temporal decoder invent beats.
        if self.tracker.state == "waiting":
            self.quiet = True
        else:
            if self.quiet:
                self.reset_audio(block.start)
                self.quiet = False
            audio = self.resampler.resample_chunk(normalized)
            self.pending = np.concatenate((self.pending, audio))
            while len(self.pending) >= self.detector.hop:
                hop = self.pending[:self.detector.hop]
                self.pending = self.pending[self.detector.hop:]
                found = self.detector.step(hop)
                self.processed += self.detector.hop
                beat_time = self.base + self.processed / 22050 - self.detector.feature_lag
                recent_sound = self.tracker.last_sound is not None and end - self.tracker.last_sound < .2
                if found and recent_sound and beat_time >= 0:
                    event = self.tracker.beat(beat_time, self.clock())
                    if event:
                        self.emit(event)
                    self.flush_states()
        self.emit({"type": "status", **self.tracker.snapshot(), "time": self.clock()})


class Session:
    def __init__(self, device=None, file=None, record=False, duration=None, gain=None, log_dir="logs", event_sink=None):
        self.event_sink = event_sink
        self.device, self.file, self.record, self.duration, self.gain = device, file, record, duration, gain
        self.log_dir = Path(log_dir)
        self.events = queue.Queue(maxsize=2000)
        self.audio = queue.Queue(maxsize=12)
        self.stop_event = threading.Event()
        self.origin = None
        self.thread = None
        self.path = None
        self.error = None
        self.last_time = 0.0
        self.summary = {}
        self._lost = False

    def start(self):
        self.thread = threading.Thread(target=self._run, daemon=True, name="beat-analysis")
        self.thread.start()

    def stop(self):
        self.stop_event.set()

    def put_ui(self, event):
        if self.event_sink:
            self.event_sink(event)
        try:
            self.events.put_nowait(event)
        except queue.Full:
            # The audio thread must never block on a paused/closed UI.
            try:
                self.events.get_nowait()
            except queue.Empty:
                pass
            self.events.put_nowait(event)

    def callback(self, data, frames, timing, status):
        # Map PortAudio ADC time to perf_counter; excludes input driver latency.
        adc_mono = time.perf_counter() + float(timing.inputBufferAdcTime - timing.currentTime)
        if self.origin is None:
            self.origin = adc_mono
        start = adc_mono - self.origin
        block = Block(data[:, 0].copy(), start, bool(status) or self._lost)
        self._lost = False
        try:
            self.audio.put_nowait(block)
        except queue.Full:
            self._lost = True

    def _run(self):
        recording = None
        log = None
        analyzer = None
        emitted_lags = []
        try:
            self.put_ui({"type": "loading", "message": "正在加载 BeatNet 模型…"})
            from .detector import BeatDetector
            import sounddevice as sd
            import soundfile as sf

            detector = BeatDetector()
            if self.stop_event.is_set():
                return
            self.log_dir.mkdir(parents=True, exist_ok=True)
            name = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            self.path = self.log_dir / (name + ".jsonl")
            log = self.path.open("w", encoding="utf-8")

            def emit(event):
                if event["type"] not in ("wave", "status"):
                    log.write(json.dumps(event, ensure_ascii=False) + "\n")
                    log.flush()
                if event["type"] == "beat":
                    emitted_lags.append(event["emitted_time_ms"] - event["beat_time_ms"])
                self.put_ui(event)

            clock = lambda: time.perf_counter() - self.origin if self.origin is not None else 0.0
            if self.file:
                source = sf.SoundFile(self.file)
                rate = source.samplerate
                device_name = f"文件回放 · {Path(self.file).name}"
            else:
                info = sd.query_devices(self.device, "input")
                rate = int(info["default_samplerate"])
                device_name = info["name"]
                source = None
            analyzer = Analysis(detector, rate, emit, clock, self.gain)
            if self.record:
                recording = sf.SoundFile(str(self.path.with_suffix(".wav")), mode="w", samplerate=rate, channels=1, subtype="PCM_16")
            emit({"type": "session", "version": __version__, "source": device_name, "sample_rate": rate,
                  "gain": self.gain, "recording": self.record, "log_path": str(self.path.resolve()),
                  "feature_lag_ms": detector.feature_lag * 1000, "silence_db": -60,
                  "decoder": "causal_forward", "input_mode": "auto" if self.gain is None else "manual"})
            self.put_ui({"type": "ready", "source": device_name})
            recorded = 0

            def accept(block):
                nonlocal recorded
                if recording:
                    at = round(block.start * rate)
                    if at > recorded:
                        recording.write(np.zeros(at - recorded, dtype=np.float32))
                    recording.write(block.audio)
                    recorded = max(at, recorded) + len(block.audio)
                analyzer.accept(block)
                self.last_time = clock()

            if source:
                self.origin = time.perf_counter()
                offset = 0
                with source:
                    while not self.stop_event.is_set():
                        skipped = False
                        if clock() - offset / rate > .3:
                            offset = min(round(clock() * rate), len(source))
                            source.seek(offset)
                            skipped = True
                        data = source.read(round(rate * .02), dtype="float32", always_2d=True)
                        if len(data) == 0:
                            break
                        end = (offset + len(data)) / rate
                        if self.stop_event.wait(max(0, end - clock())):
                            break
                        accept(Block(np.mean(data, axis=1), offset / rate, skipped))
                        offset += len(data)
                        if self.duration and clock() >= self.duration:
                            break
            else:
                with sd.InputStream(device=self.device, samplerate=rate, channels=1, dtype="float32",
                                    blocksize=round(rate * .02), latency="low", callback=self.callback):
                    last_input = time.perf_counter()
                    while not self.stop_event.is_set():
                        try:
                            block = self.audio.get(timeout=.1)
                        except queue.Empty:
                            if time.perf_counter() - last_input > 3:
                                raise RuntimeError("麦克风已超过 3 秒没有返回音频，请检查设备连接及权限")
                            continue
                        last_input = time.perf_counter()
                        if clock() - block.start > .3:
                            # Drop stale backlog as a unit; mark the retained frame.
                            while not self.audio.empty():
                                try:
                                    block = self.audio.get_nowait()
                                except queue.Empty:
                                    break
                            block.discontinuity = True
                        accept(block)
                        if self.duration and clock() >= self.duration:
                            break
            self.summary = {"type": "summary", "duration_seconds": round(self.last_time, 3),
                            "beats": analyzer.tracker.count, "state": analyzer.tracker.state,
                            "discontinuities": analyzer.discontinuities,
                            "output_lag_p95_ms": round(float(np.percentile(emitted_lags, 95)), 2) if emitted_lags else None}
            emit(self.summary)
        except Exception as exc:
            self.error = str(exc)
            self.put_ui({"type": "error", "message": str(exc)})
            if log:
                log.write(json.dumps({"type": "error", "message": str(exc)}, ensure_ascii=False) + "\n")
            traceback.print_exc()
        finally:
            if recording:
                recording.close()
            if log:
                log.close()
            self.put_ui({"type": "finished", "time": self.last_time, "error": self.error})
