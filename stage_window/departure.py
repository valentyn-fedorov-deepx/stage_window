"""Departure from the aircraft's parts shrinking, not from its whole-object bbox.

`PlaneDepartureDetector` asks for 8 s of sustained MOVING plus an 18% shrink of
the `airplane` box.  Both halves fail on real footage:

  * the whole-object class dies well before the aircraft leaves - up to 24 minutes
    early on DjwtQRdZyt0sSk - so by pushback there is no box left to measure;
  * when there is one, an aircraft rolling out along the camera axis shrinks far
    too slowly: one measured departure logged `plane_size_change=0.0324`, five
    times under the threshold.

The parts keep detecting throughout and their heights fall off cleanly as the
aircraft moves away.  Measured against footage, `airplane_tail` as the example,
pushback moment read off the frames:

    DjwtQRdZyt0sSk   on stand 272-277   min 64: 147 (54%)   gone min 72   pushback seen 67
    xMFpSi7ZM6pQFa   on stand 227-243   min 80: 127 (55%)   gone min 88
    iE9pRtOwlwj9XY   on stand 288-294   min 65: 150 (52%)   gone min 70

**Per-frame measurement does not work.**  Taking the largest part in each frame
gives a value that jumps between the tail (~700 px) and a lone front wheel
(~100 px) depending on what happened to be detected, so any "held for 30 s"
condition never fires and the minimum ratio reflects the worst single frame
rather than the aircraft.  Five of six missed departures had a per-frame minimum
of 7-42% while the detector stayed silent.

So everything here works on windows: the per-frame maximum is reduced to a median
per window, and a departure is a *sustained final* decline - the aircraft gets
smaller and does not come back.  Reference is always the video's own parked size.
"""

PARTS = ('airplane_tail', 'airplane_wing', 'airplane_nose', 'airplane',
         'front_wheel', 'back_wheel')

WINDOW_SEC = 30
DECLINE_RATIO = 0.60        # below this share of the parked size, it is leaving
# Swept on the labelled set rather than picked: recall on complete turnarounds
# rises 26 -> 29 of 35 as this loosens to 0.50 and then plateaus, while firings on
# the "no departure" videos stay flat at 3 across the whole 0.35-0.60 range.  So
# 0.50 is the loosest setting that still buys anything - beyond it there is only
# risk on unseen footage.
CONFIRM_RATIO = 0.50
MIN_PARKED_WINDOWS = 4      # windows of on-stand measurement before we trust it


class PartDepartureDetector:
    """Aircraft size per window, relative to its own parked baseline."""

    def __init__(self, fps=8, window_sec=WINDOW_SEC):
        self.fps = fps
        self.window_frames = int(window_sec * fps)
        self._frames = {}          # window -> [per-frame max part height]
        self.last_frame = 0

    # ------------------------------------------------------------------

    def update(self, frame_number, detections, parked=None):
        self.last_frame = frame_number
        window = frame_number // self.window_frames
        self._frames.setdefault(window, []).append(self._size(detections))

    def finalize(self, last_frame=None):
        last_frame = last_frame or self.last_frame
        windows = self._window_values()
        if len(windows) < MIN_PARKED_WINDOWS + 1:
            return self._result(None, None, 'recording too short to judge', windows)

        baseline = self._baseline(windows)
        if not baseline:
            return self._result(None, None, 'aircraft never held a steady size', windows)

        keys = sorted(windows)
        ratios = {k: windows[k] / baseline for k in keys}

        # walk back from the end: the departure is the start of the final stretch
        # that never recovers above the decline threshold
        start = None
        for key in reversed(keys):
            if ratios[key] < DECLINE_RATIO:
                start = key
            else:
                break
        if start is None:
            return self._result(None, baseline, 'aircraft stayed at its parked size',
                                windows, ratios)

        tail = [ratios[k] for k in keys if k >= start]
        if len(tail) < 2:
            return self._result(None, baseline, 'decline too short to confirm',
                                windows, ratios)

        deepest = min(tail)
        if deepest >= CONFIRM_RATIO:
            reason = (f'aircraft shrank to {deepest:.0%} of its parked size, '
                      f'not enough to confirm')
            return self._result(None, baseline, reason, windows, ratios)

        reason = f'aircraft shrank to {deepest:.0%} of its parked size and did not return'
        return self._result(start * self.window_frames, baseline, reason, windows, ratios)

    # ------------------------------------------------------------------

    def _window_values(self):
        out = {}
        for window, sizes in self._frames.items():
            present = sorted(s for s in sizes if s)
            # a window is only meaningful if the aircraft was visible in most of it
            if len(present) < len(sizes) * 0.3:
                out[window] = 0.0
            else:
                out[window] = float(present[len(present) // 2])
        return out

    def _baseline(self, windows):
        """The aircraft's steady parked size: the median of its larger windows."""
        values = sorted(v for v in windows.values() if v > 0)
        if len(values) < MIN_PARKED_WINDOWS:
            return None
        upper = values[len(values) // 2:]        # ignore the leaving half
        return upper[len(upper) // 2]

    def _result(self, start_frame, baseline, reason, windows, ratios=None):
        values = sorted(v for v in windows.values() if v > 0)
        # Smallest size reached *after* the aircraft was last at full size, not
        # across the whole video: a pre-arrival period leaves empty windows at the
        # start, so a plain minimum is always 0 and carries no information.
        final_min = None
        if ratios:
            keys = sorted(ratios)
            last_full = [k for k in keys if ratios[k] >= DECLINE_RATIO]
            after = [ratios[k] for k in keys if not last_full or k > last_full[-1]]
            final_min = min(after) if after else None
        return {
            'confirmed': start_frame is not None,
            'start_frame': start_frame,
            'reason': reason,
            'baseline_size': round(baseline, 1) if baseline else None,
            'final_min_ratio': round(final_min, 3) if final_min is not None else None,
            'windows_with_aircraft': len(values),
            'last_frame': self.last_frame,
        }

    def _size(self, detections):
        best = 0
        for name in PARTS:
            for xyxy in (detections or {}).get(name, ()):
                height = xyxy[3] - xyxy[1]
                if height > best:
                    best = height
        return best
