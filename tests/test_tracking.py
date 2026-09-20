import pytest
from beatdemo.tracking import Tracker


def stable_tracker(period=.5):
    t = Tracker()
    t.audio(True, 0)
    for i in range(9):
        t.beat(.1 + i * period, .2 + i * period)
    return t


def test_stability_requires_eight_intervals_not_a_timer():
    t = Tracker()
    t.audio(True, 0)
    for i in range(8):
        t.beat(.1 + i * .5, .2 + i * .5)
    assert t.state == "capturing"
    assert t.progress == 7
    t.beat(4.1, 4.2)
    assert t.state == "stable"
    assert t.stable_since == 4.2
    assert t.bpm == 120
    assert t.transitions[-1]["time_ms"] == 4200  # confirmation, not beat time


def test_one_bad_interval_does_not_drop_stability_but_two_do():
    t = stable_tracker()
    t.beat(4.8, 4.9)
    assert t.state == "stable"
    t.beat(5.5, 5.6)
    assert t.state == "recapturing"
    assert t.progress < 8


def test_missing_beat_and_silence_reset():
    t = stable_tracker()
    t.tick(5.0)
    assert t.state == "recapturing"
    assert t.audio(False, 6)
    assert t.state == "waiting"
    assert t.bpm is None
    assert not t.audio(False, 7)
    assert t.beat(7, 7.1) is None
    t.audio(True, 8)
    assert t.state == "capturing"
    assert t.capture_start == 8


def test_out_of_supported_tempo_cannot_be_stable():
    assert stable_tracker(4).state != "stable"


def test_duplicate_or_reversed_beats_are_not_emitted():
    t = stable_tracker()
    count = t.count
    assert t.beat(4.1, 4.4) is None
    assert t.beat(3, 4.5) is None
    assert t.count == count


def test_input_gap_invalidates_existing_stability():
    t = stable_tracker()
    t.reset(5, "丢帧")
    assert t.state == "recapturing"
    assert t.progress == 0
    assert t.last_beat is None


@pytest.mark.parametrize("period", [.4, .5, .666666])
def test_tempo_is_derived_from_recent_intervals(period):
    t = stable_tracker(period)
    assert t.bpm == pytest.approx(60 / period, abs=.1)


def test_stable_wrong_tempo_is_not_called_accuracy():
    t = stable_tracker(1)
    assert t.state == "stable"
    assert t.bpm == 60  # Half-time can be stable: intentional, not confidence.


def test_missing_beats_do_not_display_very_low_bpm():
    t = Tracker()
    t.audio(True, 0)
    for i in range(6):
        t.beat(i * 4, i * 4 + .1)
    assert t.bpm is None


def test_capture_gap_clears_progress_without_restarting_capture_clock():
    t = Tracker()
    t.audio(True, 0)
    for i in range(5):
        t.beat(i * .5, i * .5 + .1)
    assert t.bpm == 120
    t.tick(3)
    assert t.bpm is None
    assert t.progress == 0
    assert t.capture_start == 0
