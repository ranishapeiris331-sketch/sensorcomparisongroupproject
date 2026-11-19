"""Measure when the Miovision burned-in clock changes second, to align video with LiDAR time.

The clock (bottom right, "2026-10-29 HH:MM:SS") only shows whole seconds. Detecting the frame
where the seconds digit changes gives the sub-second phase of the clock. Combined with one
reading (offset 31.0 s shows 07:34:00 in both views) this gives the video start time.

Result used in render_overlay.py (2026-11-19):
    AngleView1: ticks at offset n + 0.12 s  ->  clock = 07:33:29.88 + offset
    AngleView2: ticks at offset n + 0.24 s  ->  clock = 07:33:29.76 + offset
    Tick phase constant over the 720-s file (no drift).
Accuracy: +-1 video frame (33 ms) relative to the camera clock. The camera clock itself is
not independently verified against the LiDAR clock.
"""
import sys

import cv2
import numpy as np

VID = "/home/arman/Projects/Data29OctVRU/ssdData/K305_data_28_Oct_29_Oct/MioVision_camera/trimmed_video/20261029_073329/"

for name in sys.argv[1:] or ["AngleView1.mp4", "AngleView2.mp4"]:
    cap = cv2.VideoCapture(VID + name)
    fps = cap.get(cv2.CAP_PROP_FPS)
    prev, diffs = None, []
    while True:
        ok, f = cap.read()
        if not ok:
            break
        digit = (cv2.cvtColor(f[430:450, 645:668], cv2.COLOR_BGR2GRAY) > 128).astype(np.int16)
        diffs.append(0 if prev is None else np.abs(digit - prev).mean())
        prev = digit
    t = np.where(np.array(diffs) > 0.1)[0] / fps
    t = np.array([t[0]] + [t[k] for k in range(1, len(t)) if t[k] - t[k - 1] > 0.5])
    phase = np.median(np.mod(t, 1.0))
    print(f"{name}: {len(t)} ticks detected, phase {phase:.3f} s "
          f"(5-95 %: {np.percentile(np.mod(t, 1), 5):.3f}-{np.percentile(np.mod(t, 1), 95):.3f})")
