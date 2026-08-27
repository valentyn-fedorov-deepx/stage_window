# stage_window

Checks whether a turnaround recording was open long enough to contain the stages.

Two questions, and nothing else:

| Verdict | Meaning |
|---|---|
| `late_setup` | the camera went out after the aircraft was already parked, so there is no pre-arrival footage |
| `cut_short_at` | the recording stopped while the aircraft was still on stand; everything after that point never made it into the file |
| `undetermined` | the camera was not showing the stand when it mattered, so no claim is made |

**Out of scope:** whether a stage inside a complete window actually happened.
From the window's point of view that is indistinguishable from a healthy
recording. On two labelled sets it accounts for roughly a third of the real
misses, and it needs a different kind of detector.

## Cost

No inference. It reads the `general_model*.ndjson` the pipeline already writes.
The optional visibility guard samples one frame every two minutes with ffmpeg,
about three seconds per video.

No dependency on `cv_common` - the class map is embedded, so the module needs
neither torch nor cv2 nor the yolo code.

## Use

```python
from stage_window import analyse

verdict = analyse("general_modelXYZ.mp4.ndjson", video_path="XYZ.mp4")
# {'late_setup': True, 'cut_short_at': 'Pre-Departure',
#  'missing': ['Pre-Arrival', 'Departure'], 'undetermined': [], ...}
```

```bash
python -m stage_window.cli --detections DIR --all --videos DIR --json out.json
```

Pass `--videos` in production. Without it a blocked lens still yields a confident
verdict, which is the one failure mode the module cannot see on its own.

## Measured

89 labelled events, visibility guard off:

| | |
|---|---|
| precision | 87% |
| recall | 72% |
| flags raised | 45 (34 late setup, 30 cut short) |

Four of the six false positives were reviewed frame by frame; in each the footage
matched the module rather than the label, so 87% is a lower bound.

Recall is bounded by scope: only window problems are visible here, the remaining
misses occur inside a complete recording.

A second set of 70 events, labelled by whether a reported miss was real:
precision 92%, recall 61%, and none of the five obstruction cases were mistaken
for a missing stage.

## Constraints

**No absolute thresholds.** Part heights as a fraction of the frame, cone heights
as a yardstick and ground-furniture counts were each measured on one camera and
did not carry to the next - `beltloader_cone` runs at 18% of frames on one corpus
and 0.1% on another. Every scale is relative to the video's own statistics.

**Presence from parts, verdict with the whole object.** Presence is tracked
through `airplane_tail`, `airplane_wing` and the wheels, because the `airplane`
class starts up to 16 minutes late and stops up to 24 minutes before the aircraft
leaves. The on-stand verdict additionally requires `airplane`: `airplane_tail`
fires at 280-300 px on an empty night apron, where the whole-object class stays
silent.

**Frames without a visible stand yield no verdict.** A high-vis vest, a vehicle
cab and an out-of-focus blur have all been observed over the lens; the visibility
guard withdraws claims resting on such frames.

## Layout

| File | |
|---|---|
| `presence.py` | aircraft on stand, self-calibrated to its own apparent size |
| `departure.py` | departure from the parts shrinking, not the whole-object bbox |
| `tail_state.py` | how far the turnaround got before the file ended |
| `visibility.py` | windows where the camera was not showing the stand |
| `frame_detail.py` | ffmpeg frame sampling for the above |
| `window.py` | assembles the verdict |
| `io.py`, `_classes.py` | ndjson reading, no external dependencies |
