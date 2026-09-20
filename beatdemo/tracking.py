"""State is timing consistency, not model confidence or musical correctness."""
from collections import deque
from statistics import median

LABELS = {"waiting": "等待声音", "capturing": "正在捕捉", "stable": "稳定跟拍", "recapturing": "重新捕捉"}


class Tracker:
    def __init__(self):
        self.state = "waiting"
        self.intervals = deque(maxlen=8)
        self.last_beat = None
        self.last_emitted = None
        self.last_sound = None
        self.capture_start = None
        self.stable_since = None
        self.capture_seconds = None
        self.reference = None
        self.bad = 0
        self.count = 0
        self.transitions = []

    @property
    def progress(self):
        if not self.intervals:
            return 0
        ref = median(self.intervals)
        n = 0
        for interval in reversed(self.intervals):
            if abs(interval - ref) > 0.1 * ref + 1e-9:
                break
            n += 1
        return n

    @property
    def bpm(self):
        # Missing beats must not turn into a plausible-looking 15 BPM value.
        recent = list(self.intervals)[-4:]
        if len(recent) < 4:
            return None
        period = median(recent)
        if not 60 / 215 <= period <= 60 / 55:
            return None
        if any(abs(v - period) > .1 * period + 1e-9 for v in recent):
            return None
        return round(60 / period, 1)

    def transition(self, state, now, reason):
        if self.state == state:
            return
        self.state = state
        event = {"type": "state", "state": state, "time_ms": round(now * 1000, 2), "reason": reason}
        if state == "stable":
            self.stable_since = now
            self.capture_seconds = now - self.capture_start
            event["capture_seconds"] = round(self.capture_seconds, 3)
        self.transitions.append(event)

    def clear_timing(self):
        self.intervals.clear()
        self.last_beat = self.last_emitted = self.reference = None
        self.bad = 0
        self.stable_since = self.capture_seconds = None

    def reset(self, now, reason, waiting=False):
        self.clear_timing()
        self.capture_start = None if waiting else now
        self.transition("waiting" if waiting else "recapturing", now, reason)

    def audio(self, audible, now, audio_time=None):
        """Returns True exactly once when a silence requires detector reset."""
        audio_time = now if audio_time is None else audio_time
        if audible:
            self.last_sound = audio_time
            if self.state == "waiting":
                self.capture_start = now
                self.transition("capturing", now, "检测到声音")
        elif self.last_sound is not None and audio_time - self.last_sound >= 1.0 and self.state != "waiting":
            self.reset(now, "持续静音", waiting=True)
            return True
        self.tick(now)
        return False

    def tick(self, now):
        if self.state == "stable" and self.last_emitted is not None and now - self.last_emitted > 1.5 * self.reference:
            self.reset(now, "超过 1.5 个周期未收到新 beat")
        elif self.state in ("capturing", "recapturing") and self.last_emitted is not None:
            period = median(self.intervals) if self.intervals else 60 / 55
            if now - self.last_emitted > min(1.5 * period, 1.5 * 60 / 55):
                self.clear_timing()

    def beat(self, beat_time, emitted_time):
        if self.state == "waiting":
            return None
        if self.last_beat is not None and beat_time <= self.last_beat:
            return None
        if self.last_beat is not None:
            interval = beat_time - self.last_beat
            if self.state == "stable":
                self.bad = self.bad + 1 if abs(interval - self.reference) > self.reference * 0.1 + 1e-9 else 0
                if self.bad >= 2:
                    self.reset(emitted_time, "连续两个拍间隔偏离参考周期")
            self.intervals.append(interval)
        self.last_beat, self.last_emitted = beat_time, emitted_time
        self.count += 1
        if self.state != "stable" and self.progress == 8 and self.bpm is not None:
            self.reference = median(self.intervals)
            self.transition("stable", emitted_time, "连续 8 个拍间隔稳定")
        elif self.state == "stable" and self.bad == 0:
            self.reference = median(self.intervals)
        return {"type": "beat", "beat_index": self.count,
                "beat_time_ms": round(beat_time * 1000, 2),
                "emitted_time_ms": round(emitted_time * 1000, 2),
                "bpm": self.bpm, "state": self.state}

    def snapshot(self):
        return {"state": self.state, "progress": self.progress, "bpm": self.bpm,
                "count": self.count, "stable_since": self.stable_since,
                "capture_seconds": self.capture_seconds}
