"""Tests for the stage_window module.

No cv_common, no torch: the module is self-contained.

Each case pins a rule that a real event broke first; the video id is named so the
test can be traced back to the footage that justified it.
"""

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from stage_window import CameraWindow, Visibility  # noqa: E402

FPS = 8
STAND = 400          # aircraft part height while parked
BACKGROUND = 90      # a neighbouring gate, as measured on iE9pRtOwlwj9XY


def dets(size=0, whole=True, extra=None):
    """Detections for one frame: `size` is the aircraft part height, 0 = nothing."""
    out = dict(extra or {})
    if size:
        out['airplane_tail'] = [[100, 0, 400, size]]
        if whole:
            out['airplane'] = [[100, 0, 500, size]]
    return out


def feed(window, frames, **kwargs):
    start = window.last_frame
    for i in range(frames):
        window.update(start + i + 1, dets(**kwargs))
    return window


def test_aircraft_on_stand_from_the_first_frame_is_late_setup():
    window = CameraWindow(fps=FPS)
    feed(window, 40 * 60 * FPS, size=STAND)
    assert window.verdict()['late_setup'] is True


def test_empty_apron_then_arrival_is_not_late_setup():
    window = CameraWindow(fps=FPS)
    feed(window, 10 * 60 * FPS, size=0)
    feed(window, 40 * 60 * FPS, size=STAND)
    verdict = window.verdict()
    assert verdict['late_setup'] is False
    assert 'Pre-Arrival' not in verdict['missing']


def test_phantom_tail_without_the_whole_object_is_not_an_aircraft():
    """Kh9ebXl1CEoHG8, RQTevHRi9jzZa3, Y6XGdmK1oi3Pd4: `airplane_tail` fires at
    280-300 px on an empty night apron while `airplane` stays silent."""
    window = CameraWindow(fps=FPS)
    feed(window, 10 * 60 * FPS, size=STAND, whole=False)   # phantom only
    feed(window, 30 * 60 * FPS, size=STAND)                # the real aircraft
    assert window.verdict()['late_setup'] is False


def test_recording_ending_with_the_aircraft_on_stand_is_cut_short():
    window = CameraWindow(fps=FPS)
    feed(window, 10 * 60 * FPS, size=0)
    feed(window, 40 * 60 * FPS, size=STAND)
    verdict = window.verdict()
    assert verdict['cut_short_at'] is not None
    assert 'Departure' in verdict['missing']


def test_pushback_at_the_nose_puts_the_cutoff_at_pre_departure():
    window = CameraWindow(fps=FPS)
    feed(window, 10 * 60 * FPS, size=0)
    feed(window, 30 * 60 * FPS, size=STAND)
    feed(window, 6 * 60 * FPS, size=STAND,
         extra={'pushback': [[80, 0, 260, 200]], 'airplane_nose': [[100, 0, 300, 220]]})
    verdict = window.verdict()
    assert verdict['cut_short_at'] == 'Pre-Departure'
    assert verdict['missing'] == ['Departure']


def test_departure_seen_means_nothing_was_cut_off():
    window = CameraWindow(fps=FPS)
    feed(window, 10 * 60 * FPS, size=0)
    feed(window, 30 * 60 * FPS, size=STAND)
    for step in range(20):                       # aircraft shrinking away
        feed(window, 60 * FPS, size=int(STAND * (1 - step / 22)))
    feed(window, 5 * 60 * FPS, size=0)
    verdict = window.verdict()
    assert verdict['departure_seen'] is True
    assert verdict['cut_short_at'] is None


def test_blocked_lens_withdraws_the_tail_claim():
    """vlsiKaMcmfkFAz, AZN9hVIIlKjFl3: a vest or a blur over the camera produced a
    confident verdict about a stand nobody could see."""
    window = CameraWindow(fps=FPS)
    feed(window, 10 * 60 * FPS, size=0)
    feed(window, 40 * 60 * FPS, size=STAND)

    visibility = Visibility(fps=FPS, window_sec=120)
    total = window.last_frame
    for frame in range(0, total, 120 * FPS):
        # detail collapses over the closing minutes
        detail = 4.0 if frame < total - 6 * 60 * FPS else 0.5
        visibility.add_sample(frame, detail)

    verdict = window.verdict(visibility)
    assert verdict['cut_short_at'] is None
    assert 'Departure' in verdict['undetermined']


def test_clear_footage_leaves_the_verdict_alone():
    window = CameraWindow(fps=FPS)
    feed(window, 10 * 60 * FPS, size=0)
    feed(window, 40 * 60 * FPS, size=STAND)

    visibility = Visibility(fps=FPS, window_sec=120)
    for frame in range(0, window.last_frame, 120 * FPS):
        visibility.add_sample(frame, 4.0)

    verdict = window.verdict(visibility)
    assert verdict['cut_short_at'] is not None
    assert verdict['undetermined'] == []


def test_background_aircraft_never_counts_as_on_stand():
    """iE9pRtOwlwj9XY: parts fire at 60-90% during the first minutes from
    neighbouring gates while the stand itself is empty."""
    window = CameraWindow(fps=FPS)
    feed(window, 10 * 60 * FPS, size=BACKGROUND)
    feed(window, 40 * 60 * FPS, size=STAND)
    assert window.verdict()['late_setup'] is False
