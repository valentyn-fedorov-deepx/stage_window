"""Which parts of the recording actually show the stand.

The question is whether a stage was *recorded*, not whether some detail inside it
is visible - the latter is the task modules' job, and they report "not observed"
themselves.  So all this needs to find is the windows where the camera stopped
showing the ramp: knocked round, fogged, or pointed into a vehicle cab.

Detection counts cannot supply this.  Three variants were measured and rejected:

  1. total detections per minute      - tracks how busy the ramp is.  An empty
                                        stand before arrival is legitimately
                                        quiet, so this marked pre-arrival as
                                        "not recorded".  Fired on 59/89 videos,
                                        more often on complete turnarounds than
                                        on incomplete ones.
  2. ground furniture, absolute        - cones and chocks stay in view on an empty
                                        stand (2-4 per frame on ATL-C5) and go to
                                        exactly 0 on a blind camera.  But their
                                        detection rate is a property of the
                                        camera: gates where they detect an order
                                        of magnitude weaker had whole turnarounds
                                        marked blind.
  3. ground furniture, relative        - still 80% of complete turnarounds. Cones
                                        get occluded by the aircraft and GSE, so
                                        furniture drops when the ramp is busy.

Detections measure ramp activity, not camera health.  What separates a usable
frame from a wall or a blur is image detail, measurable directly: a JPEG encoded
at fixed quality is small when the picture carries little.  Measured:

    DjwtQRdZyt0sSk  min 0-64  65-122% of the video's median   ordinary scene
                    min 72-76 37% and 33%                     blue-grey blur
    xMFpSi7ZM6pQFa  all       60-296%                         nothing flagged

Per-window detail values come from the caller (frame_detail.py samples them with
ffmpeg; general_model could emit them for free, since it already decodes every
frame) and this applies the threshold.  As everywhere in this
package, the threshold is relative to the video's own median - class and image
statistics vary by camera, so absolute numbers do not transfer.
"""

# share of the video's own median frame detail below which the camera is not
# showing the stand
DETAIL_BLIND_RATIO = 0.50


class Visibility:
    """Blind windows from per-window image-detail measurements.

    Parameters
    ----------
    fps : int
    window_sec : int
        Spacing of the samples that will be fed in.
    blind_ratio : float
        Fraction of this video's median detail below which a window is blind.
    """

    def __init__(self, fps=8, window_sec=120, blind_ratio=DETAIL_BLIND_RATIO):
        self.fps = fps
        self.window_frames = int(window_sec * fps)
        self.blind_ratio = blind_ratio
        self._detail = {}
        self.last_frame = 0

    def add_sample(self, frame_number, detail):
        """detail: any monotonic measure of image content (JPEG bytes will do)."""
        self._detail[frame_number // self.window_frames] = float(detail)
        self.last_frame = max(self.last_frame, frame_number)

    # ------------------------------------------------------------------

    def baseline(self):
        values = sorted(self._detail.values())
        return values[len(values) // 2] if values else 0.0

    def judgeable(self):
        return len(self._detail) >= 3 and self.baseline() > 0

    def blind_windows(self):
        """[(start_frame, end_frame), ...] where the stand is not on camera."""
        if not self.judgeable():
            return []
        threshold = self.baseline() * self.blind_ratio
        windows, open_start = [], None
        for bucket in sorted(self._detail):
            blind = self._detail[bucket] < threshold
            start = bucket * self.window_frames
            if blind and open_start is None:
                open_start = start
            elif not blind and open_start is not None:
                windows.append((open_start, start))
                open_start = None
        if open_start is not None:
            windows.append((open_start, self.last_frame))
        return windows

    def usable_fraction(self, start, end):
        """How much of [start, end] the camera actually showed the stand."""
        if not end or end <= start:
            return 0.0
        blind = sum(max(0, min(end, b_end) - max(start, b_start))
                    for b_start, b_end in self.blind_windows())
        return max(0.0, 1.0 - blind / (end - start))

    def debug_info(self):
        windows = self.blind_windows()
        return {
            'baseline_detail': round(self.baseline(), 1),
            'judgeable': self.judgeable(),
            'samples': len(self._detail),
            'blind_windows': windows,
            'blind_minutes': round(sum(e - s for s, e in windows) / self.fps / 60, 1),
        }
