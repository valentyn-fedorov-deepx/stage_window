"""Command line for the camera-window module.

    python -m stage_window.cli --detections general_modelXYZ.mp4.ndjson
    python -m stage_window.cli --detections DIR --all --videos DIR --json out.json

`--videos` enables the visibility guard.  Without it, frames where the stand is
not visible are treated as ordinary ones.
"""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from stage_window import analyse


def find_videos(directory):
    if not directory:
        return {}
    return {name.rsplit('.', 1)[0]: os.path.join(directory, name)
            for name in os.listdir(directory) if name.endswith('.mp4')}


def describe(video_id, verdict):
    claims = []
    if verdict['late_setup']:
        claims.append('camera out late, no pre-arrival')
    if verdict['cut_short_at']:
        claims.append(f'recording cut short at {verdict["cut_short_at"]}')
    if not claims:
        claims.append('window complete')
    missing = ', '.join(verdict['missing']) or '-'
    line = f'{video_id:<20}{"; ".join(claims):<44}missing: {missing}'
    if verdict['undetermined']:
        line += f'   undetermined: {", ".join(verdict["undetermined"])}'
    return line


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--detections', required=True,
                        help='a general_model ndjson, or a directory of them with --all')
    parser.add_argument('--all', action='store_true')
    parser.add_argument('--videos', help='directory of mp4s; enables the visibility guard')
    parser.add_argument('--fps', type=int, default=8)
    parser.add_argument('--json', help='write full verdicts here')
    args = parser.parse_args()

    videos = find_videos(args.videos)

    if args.all:
        paths = [os.path.join(args.detections, name)
                 for name in sorted(os.listdir(args.detections))
                 if name.startswith('general_model') and name.endswith('.ndjson')]
    else:
        paths = [args.detections]

    results = {}
    for index, path in enumerate(paths, 1):
        name = os.path.basename(path)
        video_id = name[len('general_model'):].split('.')[0]
        try:
            verdict = analyse(path, videos.get(video_id), fps=args.fps)
        except Exception as exc:
            print(f'{video_id:<20}FAILED: {type(exc).__name__}: {exc}', flush=True)
            continue
        results[video_id] = verdict
        print(f'[{index}/{len(paths)}] ' + describe(video_id, verdict), flush=True)

    if args.json:
        with open(args.json, 'w', encoding='utf-8') as f:
            json.dump(results, f, indent=2, default=str)
        print(f'\nwrote {args.json}')

    flagged = sum(1 for v in results.values() if v['missing'])
    unknown = sum(1 for v in results.values() if v['undetermined'])
    print(f'\n{len(results)} events: {flagged} with a window problem, '
          f'{unknown} with something undetermined')


if __name__ == '__main__':
    main()
