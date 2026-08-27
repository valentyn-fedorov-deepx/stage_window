"""How far did the recording get before it stopped?

Pre-arrival asks whether the camera was out in time.  This is the mirror: a
turnaround runs in a fixed order, so if the file ends while the aircraft is still
being worked on, everything after that point is missing - and which point it is
can be read off the state of the ramp in the closing minutes.

    aircraft gone / shrinking        departure happened, nothing was cut off
    pushback or tow bar at the nose  reached pre-departure, departure missing
    beltloader working the hold      still loading, pre-departure and departure missing
    aircraft parked, ramp quiet      servicing only, everything from pre-departure missing

No absolute sizes are used: the aircraft's own on-stand size is the yardstick, as
in presence_v2, because thresholds calibrated on one camera do not transfer.
"""

STAGE_ORDER = ('Pre-Arrival', 'Arrival', 'Post-Arrival', 'Download', 'Upload',
               'Pre-Departure', 'Departure')

TAIL_MIN = 5          # how much of the ending to read the ramp state from
NEAR_PAD = 1.0        # padding around a part when testing "next to it"
MIN_HITS = 0.15       # share of tail frames a signal must hold to count


def _overlap(a, b):
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    if x1 >= x2 or y1 >= y2:
        return 0.0
    return (x2 - x1) * (y2 - y1) / max(1, (b[2] - b[0]) * (b[3] - b[1]))


def _near(a, b, pad=NEAR_PAD):
    w, h = a[2] - a[0], a[3] - a[1]
    box = (a[0] - w * pad, a[1] - h * pad, a[2] + w * pad, a[3] + h * pad)
    return _overlap(box, b) > 0.3


class TailState:
    """Reads the ramp state over the closing minutes of the recording."""

    def __init__(self, fps=8, tail_min=TAIL_MIN):
        self.fps = fps
        self.tail_frames = int(tail_min * 60 * fps)
        self._frames = []          # (frame_number, detections) for the tail

    def update(self, frame_number, detections):
        self._frames.append((frame_number, detections or {}))
        # keep only the tail; the list is bounded so long videos stay cheap
        cutoff = frame_number - self.tail_frames
        if self._frames[0][0] < cutoff:
            self._frames = [(f, d) for f, d in self._frames if f >= cutoff]

    # ------------------------------------------------------------------

    def summary(self, departure_confirmed):
        total = len(self._frames)
        if not total:
            return {'reached': None, 'missing': [], 'why': 'no frames'}

        if departure_confirmed:
            return {'reached': 'Departure', 'missing': [],
                    'why': 'the aircraft left while still on camera'}

        pushback = self._share(self._pushback_at_nose)
        beltloader = self._share(self._beltloader_working)
        aircraft = self._share(lambda d: bool(self._plane_parts(d)))

        if pushback >= MIN_HITS:
            reached, why = 'Pre-Departure', 'pushback or tow bar was at the nose at the end'
        elif beltloader >= MIN_HITS:
            reached, why = 'Upload', 'a beltloader was still working the hold at the end'
        elif aircraft >= MIN_HITS:
            reached, why = 'Post-Arrival', 'the aircraft was still on stand, ramp quiet'
        else:
            return {'reached': None, 'missing': [],
                    'why': 'nothing recognisable at the end'}

        index = STAGE_ORDER.index(reached)
        return {'reached': reached, 'missing': list(STAGE_ORDER[index + 1:]),
                'why': why, 'pushback_share': round(pushback, 2),
                'beltloader_share': round(beltloader, 2)}

    # ------------------------------------------------------------------

    def _share(self, predicate):
        if not self._frames:
            return 0.0
        return sum(1 for _, d in self._frames if predicate(d)) / len(self._frames)

    @staticmethod
    def _plane_parts(detections):
        out = []
        for name in ('airplane', 'airplane_tail', 'airplane_wing', 'airplane_nose',
                     'front_wheel', 'back_wheel'):
            out.extend(detections.get(name, ()))
        return out

    @staticmethod
    def _pushback_at_nose(detections):
        anchors = list(detections.get('airplane_nose', ())) or \
            list(detections.get('front_wheel', ()))
        movers = list(detections.get('pushback', ())) + list(detections.get('tow_bar', ()))
        return any(_near(a, m) for a in anchors for m in movers)

    @staticmethod
    def _beltloader_working(detections):
        loaders = detections.get('beltloader', ())
        if not loaders:
            return False
        doors = list(detections.get('front_door', ())) + list(detections.get('back_door', ()))
        if doors:
            return any(_near(d, b, 1.5) for d in doors for b in loaders)
        return True
