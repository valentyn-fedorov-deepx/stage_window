"""Readers for the ndjson artifacts `general_model` already writes.

One line per frame, `{frame_number: payload}`.  Detections are
`[x1, y1, x2, y2, conf, class_id]`; only the classes this module reasons about
are kept, which is most of the parsing cost on a 60 MB file.
"""

import json

from ._classes import ID_TO_CLASS

# everything the window logic looks at
WANTED = (
    # aircraft presence and departure
    'airplane', 'airplane_tail', 'airplane_wing', 'airplane_nose',
    'front_wheel', 'back_wheel',
    # what the ramp is doing at the end
    'beltloader', 'front_door', 'back_door', 'pushback', 'tow_bar',
    # visibility fallback
    'cone', 'chock',
)


def iter_ndjson(path):
    """Yield (frame_number, payload) for each line of a {frame: payload} ndjson."""
    with open(path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            for frame, payload in json.loads(line).items():
                yield int(frame), payload


def load_detections(path, wanted=WANTED):
    """-> {frame_number: {class_name: [xyxy, ...]}}"""
    keep = {i: n for i, n in ID_TO_CLASS.items() if n in wanted}
    per_frame = {}
    for frame, dets in iter_ndjson(path):
        if not dets:
            continue
        bucket = {}
        for det in dets:
            name = keep.get(int(det[5]))
            if name:
                bucket.setdefault(name, []).append([int(c) for c in det[:4]])
        if bucket:
            per_frame[frame] = bucket
    return per_frame
