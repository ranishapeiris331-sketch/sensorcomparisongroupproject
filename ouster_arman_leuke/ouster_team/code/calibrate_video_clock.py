"""Camera timing for the overlay video: burned-in clock phase + content offsets vs LiDAR.

1) Burned-in clock phase (this script)
   The Miovision clock ("2026-10-29 HH:MM:SS", bottom right) shows whole seconds. Detecting
   the file position where the seconds digit changes gives the clock's sub-second phase.
   Full 1-hour files (used by render_overlay.py), measured 2026-11-19:
       AngleView1  Standard_SCU3K2_...0600.002.mp4  file position 0 = clock 07:00:01.67
       AngleView2  Standard_SCU4YV_...0600.002.mp4  file position 0 = clock 07:00:01.56
       (07:33:22 begins at position 2000.33 s / 2000.44 s; drift < 20 ms over 25 min)
   Trimmed files (no longer used): AngleView1 = 07:33:29.88 + offset, AngleView2 = 07:33:29.76.

2) Content offsets: the burned-in clocks are WRONG relative to the LiDAR
   The two cameras and the LiDAR do not show the same moment at the same clock reading.
   Found by Arman by watching the overlay (2026-11-19):
       AngleView1 clock = LiDAR time - 54 s
       AngleView2 clock = LiDAR time - 79 s        (View1's clock reads 25 s more than View2's)
   Reference point: Ouster 07:35:20 <-> AngleView1 clock 07:34:26 <-> AngleView2 clock 07:34:01.
   These agree with an earlier automatic cross-correlation of camera motion vs LiDAR
   moving-object counts (about +54 s for View1, about +80 s for View2).
   An earlier version (-69 s / -44 s, "confirmed" with two trucks) was a misidentification;
   it was wrong and has been replaced. The LiDAR (epoch timestamps) is the time reference.
   Accuracy about +-1-2 s (no sync signal; found by content).

Usage: python calibrate_video_clock.py [1|2] [start_s end_s]   (file positions, full files)
"""
import sys

import cv2
import numpy as np

F = "/home/arman/Projects/Data29OctVRU/ssdData/K305_data_28_Oct_29_Oct/MioVision_camera/full_video/"
FILES = {1: F + "AngleView1/Standard_SCU3K2_2026-10-29_0600.002.mp4",
         2: F + "AngleView2/Standard_SCU4YV_2026-10-29_0600.002.mp4"}

views = [int(sys.argv[1])] if len(sys.argv) > 1 else [1, 2]
a, b = (float(sys.argv[2]), float(sys.argv[3])) if len(sys.argv) > 3 else (1900.0, 2100.0)
for v in views:
    cap = cv2.VideoCapture(FILES[v])
    cap.set(cv2.CAP_PROP_POS_MSEC, a * 1000)
    prev, ticks = None, []
    while True:
        ok, f = cap.read()
        t = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
        if not ok or t > b:
            break
        digit = (cv2.cvtColor(f[430:450, 645:668], cv2.COLOR_BGR2GRAY) > 128).astype(np.int16)
        if prev is not None and np.abs(digit - prev).mean() > 0.1:
            ticks.append(t)
        prev = digit
    t = np.array(ticks)
    t = np.array([t[0]] + [t[k] for k in range(1, len(t)) if t[k] - t[k - 1] > 0.5])
    print(f"AngleView{v}: {len(t)} ticks in {a:.0f}-{b:.0f} s, phase {np.median(np.mod(t, 1)):.3f} s "
          "(read one clock value next to a tick to fix the absolute start)")
