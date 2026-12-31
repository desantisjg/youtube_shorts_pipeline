"""Find shot changes and make contact sheets without ffmpeg.

cuts  VIDEO... [--threshold 25]   list shot changes; flags one-frame glitches
sheet VIDEO OUT.jpg [--frames 24] timestamped contact sheet with a 10% grid
"""
import argparse
import os

import cv2
import numpy as np


def cuts(paths, threshold):
    for path in paths:
        cap = cv2.VideoCapture(path)
        if not cap.isOpened():
            raise SystemExit(f"cannot open {path}")
        fps, n, prev, hits = cap.get(cv2.CAP_PROP_FPS), 0, None, []
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            small = cv2.resize(frame, (96, 54)).astype(int)
            if prev is not None and np.abs(small - prev).mean() > threshold:
                hits.append(n)
            prev, n = small, n + 1
        # Changes 1-2 frames apart mean a stray frame from the wrong shot.
        glitches = [round(a / fps, 3) for a, b in zip(hits, hits[1:]) if b - a <= 2]
        print(f"{os.path.basename(path)}: {n / fps:.2f}s {fps:.0f}fps "
              f"cuts={[round(h / fps, 3) for h in hits]} glitches={glitches or 'none'}")


def sheet(path, out, frames):
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise SystemExit(f"cannot open {path}")
    dur = cap.get(cv2.CAP_PROP_FRAME_COUNT) / cap.get(cv2.CAP_PROP_FPS)
    portrait = cap.get(4) > cap.get(3)
    w, h = (270, 480) if portrait else (480, 270)
    tiles = []
    for k in range(frames):
        t = k * dur / frames
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
        ok, img = cap.read()
        img = cv2.resize(img, (w, h)) if ok else np.zeros((h, w, 3), np.uint8)
        for g in range(1, 10):
            cv2.line(img, (w * g // 10, 0), (w * g // 10, h), (0, 255, 255), 1)
            cv2.line(img, (0, h * g // 10), (w, h * g // 10), (0, 255, 255), 1)
        cv2.putText(img, f"{t:.1f}", (5, 30), 0, 1, (0, 0, 255), 2)
        tiles.append(img)
    while len(tiles) % 4:
        tiles.append(np.zeros((h, w, 3), np.uint8))
    cv2.imwrite(out, np.vstack([np.hstack(tiles[k:k + 4]) for k in range(0, len(tiles), 4)]))
    print(out)


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
s = p.add_subparsers(dest="cmd", required=True)
a = s.add_parser("cuts"); a.add_argument("videos", nargs="+"); a.add_argument("--threshold", type=float, default=25)
a = s.add_parser("sheet"); a.add_argument("video"); a.add_argument("out"); a.add_argument("--frames", type=int, default=24)
args = p.parse_args()
cuts(args.videos, args.threshold) if args.cmd == "cuts" else sheet(args.video, args.out, args.frames)
