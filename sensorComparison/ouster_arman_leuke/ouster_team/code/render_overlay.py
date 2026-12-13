"""
Key idea:
    Generate a synchronised visual comparison of the two Miovision camera views
    and the Ouster LiDAR object-list and raw point-cloud data.

Why this file exists:
    The project needs visual evidence to compare what the cameras show with
    what the LiDAR detects. Since no published camera-to-LiDAR calibration is
    available, the camera views and LiDAR bird's-eye view are displayed side
    by side rather than projecting LiDAR boxes onto camera images.

Main responsibilities:
    1. Load Ouster object-list detections and raw LiDAR frame metadata.
    2. Synchronise camera footage with LiDAR timestamps using content offsets.
    3. Render raw LiDAR point clouds in a bird's-eye view.
    4. Draw object bounding boxes, track IDs and 3-second movement trails.
    5. Combine camera and LiDAR views into a video.
    6. Generate screenshots, zoomed views and video clips.
    7. Save a frame-level log describing the rendered data.

Output:
    A 10-minute, 10-fps synchronised overlay video, screenshots, clips
    and a CSV rendering log.

Time alignment:
    LiDAR timestamps are the reference.
    AngleView1 camera clock = LiDAR time - 54 seconds.
    AngleView2 camera clock = LiDAR time - 79 seconds.

Usage:
    python render_overlay.py video
    python render_overlay.py snap 07:36:12.3
    python render_overlay.py clip 07:36:10 07:36:20 name
"""

from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
from multiprocessing import Pool

import cv2
import numpy as np
import pandas as pd

# Make the shared Ouster analysis library importable when this script runs directly.
sys.path.insert(0, os.path.dirname(__file__))
from objectlist_lib import (GROUP, WIN_END_NS, WIN_START_NS, fmt_ts,  # noqa: E402
                            load_object_list, window_frames)

# ---------------------------------------------------------------------------
# Paths and video configuration

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.dirname(HERE)
OUT_DIR = os.path.join(TEAM, "figures_and_clips")
DATA = "/home/arman/Projects/Data29OctVRU/ssdData/K305_data_28_Oct_29_Oct"
OL_FILES = sorted(glob.glob(f"{DATA}/ouster_data/objectlist_ouster/*.json"))
RAW_DIR = f"{DATA}/ouster_data/raw_lidar_data_Ouster"
VID_DIR = f"{DATA}/MioVision_camera/full_video"

# Each entry contains the video path, clock reading at file position zero,
# and the camera-clock offset relative to LiDAR time.
VIDEOS = [(f"{VID_DIR}/AngleView1/Standard_SCU3K2_2026-10-29_0600.002.mp4", "07:00:01.670", -54.0),
          (f"{VID_DIR}/AngleView2/Standard_SCU4YV_2026-10-29_0600.002.mp4", "07:00:01.560", -79.0)]

FPS = 10
N_OUT = int((WIN_END_NS - WIN_START_NS) / 1e9 * FPS)  # 6000 output frames

# ---------------------------------------------------------------------------
# Bird's-eye-view geometry

# World-coordinate boundaries in metres.
X0, X1, Y0, Y1 = -62.0, 58.0, -60.0, 60.0
BEV = 960
PPM = BEV / (X1 - X0)  # Pixels per metre.
SENSOR_XY = (-18.002, 3.502)
TRAIL_S = 3.0

# Object-class colours in OpenCV's BGR format.
COLORS = {
    "Pedestrian": (60, 220, 255), "Cyclist": (80, 255, 80), "Car": (255, 160, 60),
    "Truck": (60, 60, 255), "truck with trailer": (60, 60, 255), "trailer": (120, 120, 255),
    "Bus": (255, 60, 255), "tram": (200, 0, 200), "car with trailer": (255, 200, 120),
    "Unknown": (170, 170, 170), "Filler": (110, 110, 110), "VEHICLE": (255, 255, 255),
    "LARGE_VEHICLE": (255, 255, 255),
}


# ---------------------------------------------------------------------------
# Timestamp and coordinate conversion


def hms_to_ns(s: str) -> int:
    """
    Convert a clock string into epoch nanoseconds for 29 October 2026.

    Args:
        s: Time in HH:MM:SS or HH:MM:SS.sss format.

    Returns:
        Epoch timestamp in nanoseconds using the shared CET timezone.
    """
    h, m, sec = s.split(":")
    from objectlist_lib import TZ
    from datetime import datetime
    base = datetime(2026, 10, 29, int(h), int(m), 0, tzinfo=TZ)
    return int(base.timestamp()) * 10**9 + int(round(float(sec) * 1e9))


def w2p(x, y):
    """
    Convert world coordinates in metres into BEV pixel coordinates.

    Args:
        x: World-coordinate x values.
        y: World-coordinate y values.

    Returns:
        Pixel-coordinate x and y values.

    Note:
        The y-axis is inverted because image coordinates increase downwards,
        whereas the world-coordinate y-axis increases upwards.
    """
    return ((np.asarray(x) - X0) * PPM, (Y1 - np.asarray(y)) * PPM)


# ---------------------------------------------------------------------------
# Raw LiDAR point-cloud loading


def read_pcd(fn):
    """
    Read a binary PCD point-cloud file.

    Args:
        fn: Path to the PCD file.

    Returns:
        NumPy array with four float32 values per point (x, y, z and intensity).

    Raises:
        ValueError: If the PCD file does not use binary data encoding.
    """
    with open(fn, "rb") as fh:
        n = 0
        while True:
            line = fh.readline()
            if line.startswith(b"POINTS"):
                n = int(line.split()[1])
            if line.startswith(b"DATA"):
                if b"binary" not in line:
                    raise ValueError("only binary PCD supported")
                break
        return np.frombuffer(fh.read(n * 16), dtype="<f4").reshape(n, 4)


def raw_index() -> pd.DataFrame:
    """
    Build an index of raw LiDAR frames from all conversion.json files.

    Returns:
        DataFrame containing frame identifiers, PCD paths, capture timestamps,
        label timestamps, point counts and object counts.

    Purpose:
        Provides timestamp-based access to the raw point clouds without
        loading every point cloud into memory at once.
    """
    rows = []
    for seg in sorted(glob.glob(f"{RAW_DIR}/*/conversion.json")):
        d = json.load(open(seg))
        folder = os.path.dirname(seg)
        for f in d["frames"]:
            rows.append({"segment": os.path.basename(folder), "frame": f["frame"],
                         "pcd": f"{folder}/lidar/{f['frame']}.pcd",
                         "sensor_frame_id": f["sensor_frame_id"],
                         "capture_start_ns": f["capture_start_ns"],
                         "capture_end_ns": f["capture_end_ns"],
                         "label_timestamp_ns": f["label_timestamp_ns"],
                         "label_delta_ms": f["label_delta_ms"],
                         "points": f["points"], "objects": f["objects"]})
    return pd.DataFrame(rows).sort_values("capture_end_ns").reset_index(drop=True)


# ---------------------------------------------------------------------------
# Shared rendering context


class Ctx:
    """
    Hold the loaded LiDAR data and reusable rendering information.

    Attributes:
        det: Object-list detections.
        wf: Unique object-list frames inside the analysis window.
        ol_t: Object-list timestamps.
        d_t: Sorted detection timestamps.
        d: Detection data used for rendering.
        raw: Index of raw LiDAR frames.
        raw_t: Raw LiDAR capture-end timestamps.
        grid: Background grid for the BEV.
    """

    def __init__(self):
        L = load_object_list(OL_FILES)
        self.det = L.det
        self.wf = window_frames(L.frames)
        self.ol_t = self.wf.t_ns.values
        d = self.det.sort_values("t_ns")
        self.d_t = d.t_ns.values
        self.d = d[["t_ns", "track_id", "cls", "x", "y", "yaw", "L", "W", "speed"]].to_numpy(object)
        self.raw = raw_index()
        self.raw_t = self.raw.capture_end_ns.values
        bg = np.zeros((BEV, BEV, 3), np.uint8)
        self.grid = draw_grid(bg)


# ---------------------------------------------------------------------------
# BEV drawing functions


def draw_grid(img):
    """
    Draw the world-coordinate grid on the BEV background.

    Args:
        img: Empty BEV image.

    Returns:
        Image with the coordinate grid drawn.
    """
    for v in range(-200, 201, 10):
        x, _ = w2p(v, 0)
        _, y = w2p(0, v)
        cv2.line(img, (int(x), 0), (int(x), BEV), (38, 38, 38), 1)
        cv2.line(img, (0, int(y)), (BEV, int(y)), (38, 38, 38), 1)
    return img


def box_corners(x, y, yaw, L, W):
    """
    Calculate the four pixel-coordinate corners of an oriented object bounding box.

    Args:
        x, y: Object centre in world coordinates.
        yaw: Object orientation in radians.
        L: Object length in metres.
        W: Object width in metres.

    Returns:
        Four BEV pixel coordinates suitable for drawing a polygon.

    Method:
        Creates a rectangle around the origin, rotates it by yaw using a
        rotation matrix, translates it to the object's centre and converts
        the resulting world coordinates into pixels.
    """
    c, s = np.cos(yaw), np.sin(yaw)
    pts = np.array([[L / 2, W / 2], [L / 2, -W / 2], [-L / 2, -W / 2], [-L / 2, W / 2]])
    R = np.array([[c, -s], [s, c]])
    w = pts @ R.T + [x, y]
    px, py = w2p(w[:, 0], w[:, 1])
    return np.stack([px, py], 1).astype(np.int32)


def render_bev(ctx: Ctx, T: int, pts_cache=None):
    """
    Render the LiDAR bird's-eye view for a target timestamp.

    Args:
        ctx: Shared rendering context.
        T: Target LiDAR timestamp in epoch nanoseconds.
        pts_cache: Optional parameter retained by the original interface.

    Returns:
        Tuple containing:
            - BEV image with point cloud, bounding boxes, IDs and trails.
            - Dictionary containing frame metadata and quality information.

    Processing:
        - Finds the nearest raw LiDAR frame within 100 ms.
        - Reads and filters the raw point cloud.
        - Maps point intensity to display brightness.
        - Finds the corresponding object-list frame.
        - Draws the previous three seconds of object trails.
        - Draws current bounding boxes and track IDs.
    """
    img = ctx.grid.copy()
    info = {"raw": None, "ol_ns": None, "n_obj": 0, "ol_missing": False, "points": 0, "nan": 0}

    # Find the nearest raw LiDAR frame using its capture-end timestamp.
    if len(ctx.raw_t):
        i = int(np.clip(np.searchsorted(ctx.raw_t, T), 1, len(ctx.raw_t) - 1))
        i = i - 1 if abs(ctx.raw_t[i - 1] - T) <= abs(ctx.raw_t[i] - T) else i
        if abs(ctx.raw_t[i] - T) <= 0.1e9:
            r = ctx.raw.iloc[i]
            a = read_pcd(r.pcd)
            ok = np.isfinite(a).all(1)
            info.update(raw=r, points=len(a), nan=int((~ok).sum()))
            a = a[ok]

            # Convert point-cloud coordinates into pixels and keep only points
            # inside the BEV region and below the configured height limit.
            px, py = w2p(a[:, 0], a[:, 1])
            m = (px >= 0) & (px < BEV) & (py >= 0) & (py < BEV) & (a[:, 2] < 8)
            px, py, it, z = px[m].astype(int), py[m].astype(int), a[m, 3], a[m, 2]

            # Logarithmic scaling makes a wide range of intensity values visible.
            lum = np.clip(np.log1p(it) / np.log1p(60) * 200 + 70, 70, 255).astype(np.uint8)
            canvas = np.zeros((BEV, BEV), np.uint8)

            # Keep the maximum brightness when multiple points map to one pixel.
            np.maximum.at(canvas, (py, px), lum)
            mask = canvas > 0
            img[mask] = np.stack([canvas[mask]] * 3, 1)

    # Align the object list to the raw frame's label timestamp when available.
    ref = info["raw"].label_timestamp_ns if info["raw"] is not None else T
    if len(ctx.ol_t):
        j = int(np.clip(np.searchsorted(ctx.ol_t, ref), 1, len(ctx.ol_t) - 1))
        j = j - 1 if abs(ctx.ol_t[j - 1] - ref) <= abs(ctx.ol_t[j] - ref) else j

        if abs(ctx.ol_t[j] - T) <= 0.15e9:
            tol = ctx.ol_t[j]
            info["ol_ns"] = tol
            info["ol_missing"] = info["raw"] is not None and abs(info["raw"].label_delta_ms) > 50

            # Select detections from the preceding three seconds for track trails.
            lo, hi = np.searchsorted(ctx.d_t, tol - TRAIL_S * 1e9), np.searchsorted(ctx.d_t, tol, "right")
            win = ctx.d[lo:hi]

            if len(win):
                df = pd.DataFrame(win, columns=["t_ns", "id", "cls", "x", "y", "yaw", "L", "W", "speed"])

                # Draw each object's historical positions as a coloured trail.
                for tid, g in df.groupby("id"):
                    if len(g) > 1:
                        px, py = w2p(g.x.astype(float).values, g.y.astype(float).values)
                        col = COLORS.get(g.cls.iloc[-1], (200, 200, 200))
                        cv2.polylines(img, [np.stack([px, py], 1).astype(np.int32)], False,
                                      tuple(int(c * 0.55) for c in col), 1, cv2.LINE_AA)

                # Draw only detections belonging to the selected current frame.
                cur = df[df.t_ns == tol]
                info["n_obj"] = len(cur)
                for _, o in cur.iterrows():
                    col = COLORS.get(o.cls, (200, 200, 200))
                    cv2.polylines(img, [box_corners(float(o.x), float(o.y), float(o.yaw),
                                                    float(o.L), float(o.W))], True, col, 2, cv2.LINE_AA)
                    px, py = w2p(float(o.x), float(o.y))
                    cv2.putText(img, str(o.id), (int(px) + 5, int(py) - 5), cv2.FONT_HERSHEY_SIMPLEX,
                                0.36 if PPM < 12 else 0.55, col, 1, cv2.LINE_AA)

    # Mark the physical LiDAR sensor location.
    sx, sy = w2p(*SENSOR_XY)
    cv2.drawMarker(img, (int(sx), int(sy)), (0, 0, 255), cv2.MARKER_TRIANGLE_UP, 14, 2)
    return img, info


# ---------------------------------------------------------------------------
# BEV header and legend


def header(img, T, info):
    """
    Draw the timestamp, raw-frame status, warnings and class legend on the BEV.

    Args:
        img: BEV image.
        T: Target LiDAR timestamp in epoch nanoseconds.
        info: Metadata returned by render_bev().
    """
    cv2.rectangle(img, (0, 0), (BEV, 58), (0, 0, 0), -1)
    cv2.putText(img, f"Ouster BlueCity  2026-10-29 {fmt_ts(T)}", (10, 24), cv2.FONT_HERSHEY_SIMPLEX,
                0.7, (255, 255, 255), 2, cv2.LINE_AA)

    if info["raw"] is None:
        msg, col = "NO OUSTER DATA AT THIS TIME (recording starts 07:34:29.23)", (60, 60, 255)
    else:
        r = info["raw"]
        msg = (f"raw {r.segment}/{r.frame}  sensor_frame {r.sensor_frame_id}  pts {info['points']}  "
               f"objects {info['n_obj']}")
        col = (200, 200, 200)

    cv2.putText(img, msg, (10, 48), cv2.FONT_HERSHEY_SIMPLEX, 0.47, col, 1, cv2.LINE_AA)

    if info["ol_missing"]:
        cv2.putText(img, "OBJECT-LIST FRAME MISSING - nearest (+-100 ms) shown", (10, 80),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 140, 255), 2, cv2.LINE_AA)

    # Draw a legend showing the colour assigned to each object class.
    y = BEV - 12
    x = 10
    for k in ["Pedestrian", "Cyclist", "Car", "Truck", "Bus", "tram", "trailer", "Unknown"]:
        cv2.rectangle(img, (x, y - 10), (x + 12, y + 2), COLORS[k], -1)
        cv2.putText(img, k, (x + 16, y), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (230, 230, 230), 1, cv2.LINE_AA)
        x += 22 + 9 * len(k)

    cv2.putText(img, "10 m grid | x right, y up (world frame) | red triangle = sensor | trails 3 s",
                (10, BEV - 32), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (160, 160, 160), 1, cv2.LINE_AA)


# ---------------------------------------------------------------------------
# Camera video synchronisation


class Cams:
    """
    Manage the two camera video streams and retrieve frames for a LiDAR timestamp.

    Attributes:
        caps: OpenCV video-capture objects.
        start: Camera clock timestamps at file position zero.
        offset: Camera-clock offsets relative to LiDAR time.
        pos: Most recently decoded file positions.
        last: Last successfully decoded camera frames.
        clock: Expected camera clock timestamps for the requested LiDAR time.
    """

    def __init__(self):
        self.caps = [cv2.VideoCapture(p) for p, _, _ in VIDEOS]
        self.start = [hms_to_ns(s) for _, s, _ in VIDEOS]
        self.offset = [o for _, _, o in VIDEOS]
        self.pos = [-1.0, -1.0]  # file position (s) of the frame in self.last
        self.last = [np.zeros((480, 720, 3), np.uint8)] * 2
        self.clock = [None, None]

    def get(self, T):
        """
        Retrieve and stack the two camera frames corresponding to LiDAR time T.

        Args:
            T: Target LiDAR timestamp in epoch nanoseconds.

        Returns:
            A vertically stacked image containing AngleView1 and AngleView2.

        Method:
            Converts LiDAR time into each camera's expected file position using
            the known clock start and content offset. Seeks when the current
            decoder position is too far from the target, then reads forward.
        """
        out = []
        for k, cap in enumerate(self.caps):
            cam_clock = T + int(self.offset[k] * 1e9)          # expected burned-in camera clock
            target = (cam_clock - self.start[k]) / 1e9         # corresponding file position in seconds

            # Seek when the requested frame is behind the current position
            # or more than two seconds ahead.
            if target < self.pos[k] - 0.02 or target > self.pos[k] + 2.0:
                cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, target - 0.05) * 1000)
                self.pos[k] = -1.0

            # Decode forward until reaching the target, allowing half a frame of tolerance.
            while self.pos[k] < target - 0.5 / 29.97:
                ok, f = cap.read()
                if not ok:
                    break
                self.pos[k] = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
                self.last[k] = f

            self.clock[k] = cam_clock
            img = self.last[k].copy()
            cv2.putText(img, f"AngleView{k + 1}", (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                        (255, 255, 255), 2, cv2.LINE_AA)
            cv2.putText(img, f"cam clock = LiDAR {self.offset[k]:+.0f} s (content-synced)", (8, 44),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1, cv2.LINE_AA)
            out.append(img)
        return np.vstack(out)


# ---------------------------------------------------------------------------
# Combined frame composition


def compose(ctx, cams, T):
    """
    Combine the camera views and LiDAR BEV into one output frame.

    Args:
        ctx: LiDAR rendering context.
        cams: Camera synchronisation manager.
        T: Target LiDAR timestamp.

    Returns:
        Tuple containing the combined image and BEV frame metadata.
    """
    bev, info = render_bev(ctx, T)
    header(bev, T, info)
    return np.hstack([cams.get(T), bev]), info


# ---------------------------------------------------------------------------
# Parallel video rendering


_CTX = None


def _init():
    """
    Initialise the shared LiDAR rendering context for a worker process.

    Called by multiprocessing.Pool when each worker starts.
    """
    global _CTX
    _CTX = Ctx()


def _chunk(args):
    """
    Render a range of output frames and encode them into a temporary MP4 file.

    Args:
        args: Tuple containing chunk number, start frame, end frame and output path.

    Returns:
        List of per-frame metadata dictionaries for the rendered chunk.

    Method:
        Composes each frame, sends raw BGR image data to FFmpeg through stdin,
        and records the corresponding LiDAR and camera timestamps.
    """
    k, a, b, path = args
    cams = Cams()
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
                          "-s", "1680x960", "-r", str(FPS), "-i", "-", "-c:v", "libx264",
                          "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p", path],
                         stdin=subprocess.PIPE)
    stats = []
    for n in range(a, b):
        T = WIN_START_NS + int(n * 1e9 / FPS)
        frame, info = compose(_CTX, cams, T)
        p.stdin.write(frame.tobytes())
        r = info["raw"]
        stats.append({"out_frame": n, "time": fmt_ts(T),
                      "raw_frame": None if r is None else f"{r.segment}/{r.frame}",
                      "sensor_frame_id": None if r is None else int(r.sensor_frame_id),
                      "points": info["points"], "nan_points": info["nan"],
                      "objectlist_ts": None if info["ol_ns"] is None else fmt_ts(info["ol_ns"]),
                      "objects_drawn": info["n_obj"], "objectlist_frame_missing": info["ol_missing"],
                      "angleview1_clock": fmt_ts(cams.clock[0]), "angleview2_clock": fmt_ts(cams.clock[1])})
    p.stdin.close()
    p.wait()
    return stats


def make_video(workers=10):
    """
    Render the complete 10-minute overlay video using parallel workers.

    Args:
        workers: Number of worker processes used for rendering.

    Output:
        ouster_overlay_0734-0744.mp4 in the figures_and_clips directory,
        plus a CSV log containing information about each output frame.

    Processing:
        Divides the output frame range into chunks, renders each chunk
        independently and concatenates the temporary videos using FFmpeg.
    """
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = os.path.join(OUT_DIR, "_parts")
    os.makedirs(tmp, exist_ok=True)
    edges = np.linspace(0, N_OUT, workers * 2 + 1).astype(int)
    jobs = [(k, edges[k], edges[k + 1], f"{tmp}/part_{k:03d}.mp4") for k in range(len(edges) - 1)]
    with Pool(workers, initializer=_init) as pool:
        res = pool.map(_chunk, jobs)
    with open(f"{tmp}/list.txt", "w") as fh:
        for j in jobs:
            fh.write(f"file '{j[3]}'\n")
    out = os.path.join(OUT_DIR, "ouster_overlay_0734-0744.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i",
                    f"{tmp}/list.txt", "-c", "copy", "-movflags", "+faststart", out], check=True)
    for j in jobs:
        os.remove(j[3])
    os.remove(f"{tmp}/list.txt")
    os.rmdir(tmp)
    pd.DataFrame([s for r in res for s in r]).to_csv(
        os.path.join(TEAM, "tables", "render_frame_log.csv"), index=False)
    print("wrote", out)


# ---------------------------------------------------------------------------
# Screenshot generation


def snaps(times, outdir=None):
    """
    Generate combined camera and LiDAR screenshots at selected times.

    Args:
        times: List of clock strings in HH:MM:SS.sss format.
        outdir: Optional output directory. Defaults to screenshots/.

    Output:
        One PNG image per requested timestamp.
    """
    outdir = outdir or os.path.join(OUT_DIR, "screenshots")
    os.makedirs(outdir, exist_ok=True)
    ctx, cams = Ctx(), Cams()
    for s in times:
        T = hms_to_ns(s)
        frame, _ = compose(ctx, cams, T)
        fn = os.path.join(outdir, f"ouster_{s.replace(':', '').replace('.', '_')}.png")
        cv2.imwrite(fn, frame)
        print(fn)


# ---------------------------------------------------------------------------
# Zoomed BEV evidence generation


def zoom(t, cx, cy, r, tag):
    """
    Generate a BEV-only close-up around a selected world-coordinate location.

    Args:
        t: Target timestamp as HH:MM:SS.sss.
        cx, cy: Centre of the zoom region in world metres.
        r: Half-width and half-height of the zoom region in metres.
        tag: Name used in the output filename.

    Output:
        A PNG image showing the selected area at increased spatial resolution.
    """
    global X0, X1, Y0, Y1, PPM
    X0, X1, Y0, Y1 = cx - r, cx + r, cy - r, cy + r
    PPM = BEV / (2 * r)
    ctx = Ctx()
    T = hms_to_ns(t)
    bev, info = render_bev(ctx, T)
    header(bev, T, info)
    cv2.putText(bev, f"ZOOM: x {X0:.0f}..{X1:.0f} m, y {Y0:.0f}..{Y1:.0f} m (grid 10 m)", (10, 110),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    outdir = os.path.join(OUT_DIR, "screenshots")
    fn = os.path.join(outdir, f"zoom_{tag}_{t.replace(':', '').replace('.', '_')}.png")
    cv2.imwrite(fn, bev)
    print(fn)


# ---------------------------------------------------------------------------
# Video clip extraction


def clip(a, b, name):
    """
    Extract a time interval from the completed overlay video.

    Args:
        a: Start time in HH:MM:SS.sss format.
        b: End time in HH:MM:SS.sss format.
        name: Output filename without the MP4 extension.

    Output:
        An MP4 clip saved inside figures_and_clips/clips/.
    """
    src = os.path.join(OUT_DIR, "ouster_overlay_0734-0744.mp4")
    ta = (hms_to_ns(a) - WIN_START_NS) / 1e9
    tb = (hms_to_ns(b) - WIN_START_NS) / 1e9
    dst = os.path.join(OUT_DIR, "clips", f"{name}.mp4")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{ta:.2f}", "-i", src, "-t",
                    f"{tb - ta:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                    "-an", dst], check=True)
    print(dst)


# ---------------------------------------------------------------------------
# Command-line entry point


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "video"

    if cmd == "video":
        make_video()
    elif cmd == "snap":
        snaps(sys.argv[2:])
    elif cmd == "zoom":
        zoom(sys.argv[2], float(sys.argv[3]), float(sys.argv[4]), float(sys.argv[5]), sys.argv[6])
    elif cmd == "clip":
        clip(*sys.argv[2:5])