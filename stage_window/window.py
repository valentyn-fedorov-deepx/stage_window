"""Camera-window module: was the recording open long enough to hold the stages?

This answers two operational questions and nothing else:

    LATE SETUP    the camera was put out after the aircraft was already parked,
                  so there is no pre-arrival footage
    CUT SHORT     the recording ended while the aircraft was still on stand, so
                  everything from that point on never made it into the file

Out of scope: whether a stage inside a complete window actually happened.  That
case is indistinguishable from a healthy recording here; on the labelled sets it
accounts for about a third of the real misses.

Everything works off the detections ndjson `general_model` already writes, so
running this costs no inference.

Constraints:

  * No absolute thresholds.  Part heights as a fraction of the frame, cone heights
    as a yardstick and ground-furniture counts were each measured on one camera
    and did not carry to the next; `beltloader_cone` alone runs at 18% of frames
    on one corpus and 0.1% on another.  Every scale is relative to the video's own
    statistics.
  * Presence is tracked through the parts, since `airplane` starts up to 16 min
    late and stops up to 24 min before the aircraft leaves.  The on-stand verdict
    additionally requires `airplane`: `airplane_tail` fires at 280-300 px on an
    empty night apron, where the whole-object class stays silent.
  * Verdicts that rest on frames where the stand is not visible are withdrawn
    rather than reported (high-vis vest, vehicle cab and out-of-focus blur have
    all been observed over the lens).
"""

from .departure import PartDepartureDetector
from .presence import AircraftPresence
from .tail_state import TailState

FPS = 8
# the aircraft counts as "already there" if it is on stand this soon after the
# recording starts; confirmed against footage, and scored 100% precision on 89
# labelled events where a 4-minute threshold scored 69%
ALREADY_THERE_SEC = 30


class CameraWindow:
    """Feed frames in order, then ask for the verdict."""

    def __init__(self, fps=FPS, already_there_sec=ALREADY_THERE_SEC):
        self.fps = fps
        self.already_there_sec = already_there_sec
        self.presence = AircraftPresence(fps=fps)
        self.departure = PartDepartureDetector(fps=fps)
        self.tail = TailState(fps=fps)
        self.last_frame = 0

    def update(self, frame_number, detections):
        self.last_frame = frame_number
        self.presence.update(frame_number, detections)
        self.departure.update(frame_number, detections)
        self.tail.update(frame_number, detections)

    # ------------------------------------------------------------------

    def verdict(self, visibility=None):
        """
        visibility : Visibility or None
            When supplied, its blind windows veto verdicts that rest on frames
            where the camera was not showing the stand.
        """
        departure = self.departure.finalize(self.last_frame)
        first_seen = self.presence.first_corroborated_frame()
        state = self.tail.summary(departure['confirmed'])

        late_setup = None
        if first_seen is not None:
            late_setup = first_seen / self.fps <= self.already_there_sec

        missing = list(state['missing'])
        if late_setup:
            missing = ['Pre-Arrival'] + missing

        result = {
            'late_setup': late_setup,
            'cut_short_at': state['reached'] if state['reached'] != 'Departure' else None,
            'missing': missing,
            'departure_seen': departure['confirmed'],
            'first_seen_frame': first_seen,
            'last_frame': self.last_frame,
            'why': state['why'],
            'undetermined': [],
        }

        if visibility is not None:
            self._apply_visibility(result, visibility)
        return result

    def _apply_visibility(self, result, visibility):
        """Withdraw any claim that rests on frames the camera did not show."""
        if not visibility.judgeable():
            result['undetermined'] = list(result['missing'])
            result['missing'] = []
            result['late_setup'] = None
            result['cut_short_at'] = None
            result['why'] = 'camera visibility could not be judged'
            return

        opening = visibility.usable_fraction(0, self.already_there_sec * self.fps)
        closing = visibility.usable_fraction(
            max(0, self.last_frame - self.tail.tail_frames), self.last_frame)

        if result['late_setup'] and opening < 0.5:
            result['missing'] = [s for s in result['missing'] if s != 'Pre-Arrival']
            result['undetermined'].append('Pre-Arrival')
            result['late_setup'] = None

        if result['cut_short_at'] and closing < 0.5:
            tail_claims = [s for s in result['missing'] if s != 'Pre-Arrival']
            result['missing'] = [s for s in result['missing'] if s == 'Pre-Arrival']
            result['undetermined'].extend(tail_claims)
            result['cut_short_at'] = None
            result['why'] = 'the camera was not showing the stand at the end'
