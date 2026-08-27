"""Aircraft presence with no camera constants at all.

The first version thresholded part heights as fractions of frame height (tail at
14%, nose 14%, wing 11%), calibrated on ATL-C5.  On cameras standing further back
the aircraft never clears those numbers: 20 of 89 videos ended up with the
aircraft "never detected" while their tails measure a perfectly healthy 50-64 px.

Scene references are not usable as a yardstick either.  Cones lie scattered
across the apron at every depth, so their median height is not the scale at the
stand: over 30 events `tail / cone` spread 19x against 10x for `tail / frame`.
The aircraft-adjacent cones (`wing_cone`, `engine_cone`, `tail_cone`) spread 22x.
`safety_zone` and `roi` never fire.

The yardstick is therefore the aircraft itself.  Over a turnaround the aircraft sits on
stand at a steady apparent size for a long stretch; whatever that size is on this
camera becomes the reference, and presence is judged as a fraction of it.  Nothing
here needs to know how far away the camera is.
"""

import statistics

PARTS = ('airplane', 'airplane_tail', 'airplane_wing', 'airplane_nose',
         'front_wheel', 'back_wheel')

# The whole-object class is a poor tracker - it starts up to 16 minutes late and
# dies up to 24 minutes before the aircraft leaves, which is why presence is built
# on parts.  But it is an honest witness: measured on four wrong pre-arrival calls
# against eight right ones, `airplane_tail` fires alone at 280-300 px on an empty
# night apron while `airplane` stays silent, and every genuine aircraft on stand
# had `airplane` firing.  So for the one question "is an aircraft on stand right
# now", the parts propose and the whole object confirms.
CORROBORATOR = 'airplane'

# a part at least this share of the aircraft's own on-stand size counts as the
# aircraft rather than a neighbouring gate
PRESENT_RATIO = 0.45
BUCKET_SEC = 30
# the on-stand size has to be held for a real stretch, not a few frames
MIN_STAND_BUCKETS = 6


class AircraftPresence:
    """Two passes: learn the aircraft's own size, then judge presence by it."""

    def __init__(self, fps=8, bucket_sec=BUCKET_SEC, present_ratio=PRESENT_RATIO):
        self.fps = fps
        self.bucket_frames = int(bucket_sec * fps)
        self.present_ratio = present_ratio
        self._buckets = {}
        self._corroborated = {}
        self.last_frame = 0

    def update(self, frame_number, detections):
        self.last_frame = frame_number
        bucket = frame_number // self.bucket_frames
        self._buckets.setdefault(bucket, []).append(self._largest_part(detections))
        self._corroborated.setdefault(bucket, []).append(
            self._largest_part(detections, require_corroboration=True))

    # ------------------------------------------------------------------

    def stand_size(self):
        """The aircraft's steady apparent size on this camera, in pixels."""
        medians = []
        for sizes in self._buckets.values():
            present = sorted(s for s in sizes if s)
            if len(present) >= len(sizes) * 0.5:
                medians.append(statistics.median(present))
        if len(medians) < MIN_STAND_BUCKETS:
            return None
        medians.sort()
        # the upper half is the aircraft on stand; the lower half is arrival,
        # departure and whatever passes through the background
        upper = medians[len(medians) // 2:]
        return statistics.median(upper)

    def timeline(self):
        """{bucket: True/False} - was the aircraft on stand in that window."""
        stand = self.stand_size()
        if not stand:
            return {}
        threshold = stand * self.present_ratio
        out = {}
        for bucket, sizes in self._buckets.items():
            present = [s for s in sizes if s >= threshold]
            out[bucket] = len(present) >= len(sizes) * 0.5
        return out

    def first_present_frame(self):
        timeline = self.timeline()
        for bucket in sorted(timeline):
            if timeline[bucket]:
                return bucket * self.bucket_frames
        return None

    def last_present_frame(self):
        timeline = self.timeline()
        for bucket in sorted(timeline, reverse=True):
            if timeline[bucket]:
                return (bucket + 1) * self.bucket_frames
        return None

    def debug_info(self):
        return {
            'stand_size_px': round(self.stand_size(), 1) if self.stand_size() else None,
            'first_present_frame': self.first_present_frame(),
            'first_corroborated_frame': self.first_corroborated_frame(),
            'last_present_frame': self.last_present_frame(),
            'buckets': len(self._buckets),
        }

    def _largest_part(self, detections, require_corroboration=False):
        best = 0
        for name in PARTS:
            for xyxy in (detections or {}).get(name, ()):
                height = xyxy[3] - xyxy[1]
                if height > best:
                    best = height
        if require_corroboration and not (detections or {}).get(CORROBORATOR):
            return 0
        return best

    def corroborated_timeline(self):
        """Presence as above, but only where the whole-object class agrees."""
        stand = self.stand_size()
        if not stand:
            return {}
        threshold = stand * self.present_ratio
        out = {}
        for bucket, sizes in self._corroborated.items():
            present = [s for s in sizes if s >= threshold]
            out[bucket] = len(present) >= len(sizes) * 0.5
        return out

    def first_corroborated_frame(self):
        timeline = self.corroborated_timeline()
        for bucket in sorted(timeline):
            if timeline[bucket]:
                return bucket * self.bucket_frames
        return None
