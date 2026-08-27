"""Camera-window checks for a turnaround recording.

Answers two operational questions about a video, and nothing else:

    LATE SETUP   the camera went out after the aircraft was already parked, so
                 there is no pre-arrival footage to judge anything against
    CUT SHORT    the recording stopped while the aircraft was still on stand, so
                 everything from that point never made it into the file

Not in scope: whether a stage inside a complete window actually happened.  From
the window's point of view that looks identical to a healthy recording, and on
two labelled sets it accounts for roughly a third of the real misses.

Costs no inference: it reads the ndjson `general_model` already writes.  The
optional visibility guard needs one sampled frame every two minutes, about three
seconds of ffmpeg per video.

    from stage_window import analyse
    verdict = analyse('general_modelXYZ.mp4.ndjson', video_path='XYZ.mp4')

Constraints the implementation observes:

  * every scale is relative to the video's own statistics - part sizes, cone
    heights and furniture counts do not carry between cameras;
  * presence is tracked through the parts, since `airplane` starts late and dies
    early, but the on-stand verdict also requires `airplane`, because
    `airplane_tail` fires on an empty night apron;
  * verdicts resting on frames where the stand is not visible are withdrawn.
"""

from .departure import PartDepartureDetector
from .io import iter_ndjson, load_detections
from .presence import AircraftPresence
from .tail_state import TailState
from .visibility import Visibility
from .window import ALREADY_THERE_SEC, CameraWindow

__all__ = [
    'analyse',
    'CameraWindow',
    'AircraftPresence',
    'PartDepartureDetector',
    'TailState',
    'Visibility',
    'load_detections',
    'iter_ndjson',
    'ALREADY_THERE_SEC',
]

FPS = 8


def analyse(detections_path, video_path=None, fps=FPS, sample_interval_sec=120):
    """Run the whole check over one event.

    detections_path : the `general_model*.ndjson` for the video
    video_path      : optional mp4; when given, the visibility guard runs and can
                      withdraw verdicts that rest on frames the camera did not show
    """
    detections = load_detections(detections_path)
    window = CameraWindow(fps=fps)
    for frame, _ in iter_ndjson(detections_path):
        window.update(frame, detections.get(frame))

    visibility = None
    if video_path:
        from .frame_detail import measure
        visibility = measure(video_path, Visibility(fps=fps, window_sec=sample_interval_sec),
                             interval_sec=sample_interval_sec, fps=fps)

    verdict = window.verdict(visibility)
    if visibility is not None:
        verdict['visibility'] = visibility.debug_info()
    return verdict
