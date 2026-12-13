"""
Key idea:
    Estimate the sub-second timing phase of the clock burned into the
    Miovision camera videos.

Why this file exists:
    The camera clock displays whole seconds, so it does not reveal the
    exact moment within each second. This script detects changes in the
    displayed seconds digits to estimate that phase.

How it works:
    1. Opens one or both camera videos.
    2. Seeks to a selected interval.
    3. Extracts the image region containing the seconds digits.
    4. Detects visual changes between consecutive frames.
    5. Estimates the clock phase from the detected change timestamps.

Input:
    Full-length AngleView1 and AngleView2 video files.

Output:
    The number of detected clock ticks and the median sub-second phase.

Important:
    This estimates the camera clock's display timing. It does not determine
    the content-time offset between the camera and LiDAR. Those offsets
    were established separately through visual comparison with LiDAR data.
"""

import sys

import cv2
import numpy as np


# Paths to the original full-length Miovision camera recordings.
F = "/home/arman/Projects/Data29OctVRU/ssdData/K305_data_28_Oct_29_Oct/MioVision_camera/full_video/"
FILES = {1: F + "AngleView1/Standard_SCU3K2_2026-10-29_0600.002.mp4",
         2: F + "AngleView2/Standard_SCU4YV_2026-10-29_0600.002.mp4"}


# Command-line arguments select the camera view and video interval.
# Defaults: analyse both views between file positions 1900 and 2100 seconds.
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

        # Crop the region containing the burned-in clock's seconds digits.
        # Convert it to a binary image so digit changes can be detected.
        digit = (cv2.cvtColor(f[430:450, 645:668], cv2.COLOR_BGR2GRAY) > 128).astype(np.int16)

        # A sufficiently large pixel difference indicates a change in the displayed digits.
        if prev is not None and np.abs(digit - prev).mean() > 0.1:
            ticks.append(t)

        prev = digit

    t = np.array(ticks)

    # Ignore repeated detections of the same clock transition.
    # A gap greater than 0.5 seconds identifies a new tick.
    t = np.array([t[0]] + [t[k] for k in range(1, len(t)) if t[k] - t[k - 1] > 0.5])

    # The median fractional second estimates the sub-second clock phase.
    # An independently known clock reading is needed to determine the absolute start time.
    print(f"AngleView{v}: {len(t)} ticks in {a:.0f}-{b:.0f} s, phase {np.median(np.mod(t, 1)):.3f} s "
          "(read one clock value next to a tick to fix the absolute start)")