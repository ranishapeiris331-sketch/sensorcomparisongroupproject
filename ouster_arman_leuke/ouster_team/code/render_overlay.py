"""Render the 10-minute Ouster validation video (07:34:00-07:44:00, 10 fps).

Layout (1680x960):  left = Miovision AngleView1 (top) + AngleView2 (bottom), each 720x480,
                    right = bird's-eye view (BEV) of the raw Ouster point cloud with the
                    object-list boxes, track IDs and 3-s trails, 960x960.

The camera has no published calibration to the LiDAR, so boxes are NOT projected into the
camera image; the two are shown side by side, synchronised by content.

Time alignment (reference = LiDAR time)
  * LiDAR: raw frame capture_end_ns / object-list frame_timestamp (both epoch ns, UTC).
  * The burned-in camera clocks are NOT synchronised with the LiDAR or with each other.
    Content offsets (found by Arman by watching the overlay, 2026-11-19; reference point:
    Ouster 07:35:20 <-> AngleView1 clock 07:34:26 <-> AngleView2 clock 07:34:01):
        AngleView1 burned-in clock = LiDAR time - 54 s
        AngleView2 burned-in clock = LiDAR time - 79 s   (View1's clock reads 25 s more than View2's)
    These agree with an earlier automatic cross-correlation of camera motion vs LiDAR
    moving-object counts (about +54 s for View1, about +80 s for View2). An earlier version
    (-69 s / -44 s, "confirmed" with trucks) was wrong and has been replaced.
  * Source = the full 1-hour Miovision files (the trimmed files start too late after the
    shift). Their clock tick phase was measured (calibrate_video_clock.py):
        AngleView1 file position 0 = clock 07:00:01.67, AngleView2 = clock 07:00:01.56,
        drift < 20 ms per 25 min.
    => file position (s) = (LiDAR time - offset) - clock_at_file_start

Usage
  python render_overlay.py video            # full 10-min mp4 (parallel)
  python render_overlay.py snap 07:36:12.3 [more times...]   # PNG screenshots
  python render_overlay.py clip 07:36:10 07:36:20 name       # cut a clip from the video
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

sys.path.insert(0, os.path.dirname(__file__))
from objectlist_lib import (GROUP, WIN_END_NS, WIN_START_NS, fmt_ts,  # noqa: E402
                            load_object_list, window_frames)

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.dirname(HERE)
OUT_DIR = os.path.join(TEAM, "figures_and_clips")
DATA = "/home/arman/Projects/Data29OctVRU/ssdData/K305_data_28_Oct_29_Oct"
OL_FILES = sorted(glob.glob(f"{DATA}/ouster_data/objectlist_ouster/*.json"))
RAW_DIR = f"{DATA}/ouster_data/raw_lidar_data_Ouster"
VID_DIR = f"{DATA}/MioVision_camera/full_video"
# (file, burned-in clock at file position 0, camera clock offset vs LiDAR time in s)
VIDEOS = [(f"{VID_DIR}/AngleView1/Standard_SCU3K2_2026-10-29_0600.002.mp4", "07:00:01.670", -54.0),
          (f"{VID_DIR}/AngleView2/Standard_SCU4YV_2026-10-29_0600.002.mp4", "07:00:01.560", -79.0)]
FPS = 10
N_OUT = int((WIN_END_NS - WIN_START_NS) / 1e9 * FPS)  # 6000

# BEV geometry (world frame, metres)
X0, X1, Y0, Y1 = -62.0, 58.0, -60.0, 60.0
BEV = 960
PPM = BEV / (X1 - X0)  # 8 px per metre
SENSOR_XY = (-18.002, 3.502)
TRAIL_S = 3.0

COLORS = {  # BGR
    "Pedestrian": (60, 220, 255), "Cyclist": (80, 255, 80), "Car": (255, 160, 60),
    "Truck": (60, 60, 255), "truck with trailer": (60, 60, 255), "trailer": (120, 120, 255),
    "Bus": (255, 60, 255), "tram": (200, 0, 200), "car with trailer": (255, 200, 120),
    "Unknown": (170, 170, 170), "Filler": (110, 110, 110), "VEHICLE": (255, 255, 255),
    "LARGE_VEHICLE": (255, 255, 255),
}


def hms_to_ns(s: str) -> int:
    h, m, sec = s.split(":")
    from objectlist_lib import TZ
    from datetime import datetime
    base = datetime(2026, 10, 29, int(h), int(m), 0, tzinfo=TZ)
    return int(base.timestamp()) * 10**9 + int(round(float(sec) * 1e9))


def w2p(x, y):
    return ((np.asarray(x) - X0) * PPM, (Y1 - np.asarray(y)) * PPM)


def read_pcd(fn):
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


class Ctx:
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


def draw_grid(img):
    for v in range(-200, 201, 10):
        x, _ = w2p(v, 0)
        _, y = w2p(0, v)
        cv2.line(img, (int(x), 0), (int(x), BEV), (38, 38, 38), 1)
        cv2.line(img, (0, int(y)), (BEV, int(y)), (38, 38, 38), 1)
    return img


def box_corners(x, y, yaw, L, W):
    c, s = np.cos(yaw), np.sin(yaw)
    pts = np.array([[L / 2, W / 2], [L / 2, -W / 2], [-L / 2, -W / 2], [-L / 2, W / 2]])
    R = np.array([[c, -s], [s, c]])
    w = pts @ R.T + [x, y]
    px, py = w2p(w[:, 0], w[:, 1])
    return np.stack([px, py], 1).astype(np.int32)


def render_bev(ctx: Ctx, T: int, pts_cache=None):
    img = ctx.grid.copy()
    info = {"raw": None, "ol_ns": None, "n_obj": 0, "ol_missing": False, "points": 0, "nan": 0}
    # raw lidar frame nearest to T (capture end), within 0.1 s
    if len(ctx.raw_t):
        i = int(np.clip(np.searchsorted(ctx.raw_t, T), 1, len(ctx.raw_t) - 1))
        i = i - 1 if abs(ctx.raw_t[i - 1] - T) <= abs(ctx.raw_t[i] - T) else i
        if abs(ctx.raw_t[i] - T) <= 0.1e9:
            r = ctx.raw.iloc[i]
            a = read_pcd(r.pcd)
            ok = np.isfinite(a).all(1)
            info.update(raw=r, points=len(a), nan=int((~ok).sum()))
            a = a[ok]
            px, py = w2p(a[:, 0], a[:, 1])
            m = (px >= 0) & (px < BEV) & (py >= 0) & (py < BEV) & (a[:, 2] < 8)
            px, py, it, z = px[m].astype(int), py[m].astype(int), a[m, 3], a[m, 2]
            lum = np.clip(np.log1p(it) / np.log1p(60) * 200 + 70, 70, 255).astype(np.uint8)
            canvas = np.zeros((BEV, BEV), np.uint8)
            np.maximum.at(canvas, (py, px), lum)
            mask = canvas > 0
            img[mask] = np.stack([canvas[mask]] * 3, 1)
    # object list frame nearest to the raw label timestamp (or T)
    ref = info["raw"].label_timestamp_ns if info["raw"] is not None else T
    if len(ctx.ol_t):
        j = int(np.clip(np.searchsorted(ctx.ol_t, ref), 1, len(ctx.ol_t) - 1))
        j = j - 1 if abs(ctx.ol_t[j - 1] - ref) <= abs(ctx.ol_t[j] - ref) else j
        if abs(ctx.ol_t[j] - T) <= 0.15e9:
            tol = ctx.ol_t[j]
            info["ol_ns"] = tol
            info["ol_missing"] = info["raw"] is not None and abs(info["raw"].label_delta_ms) > 50
            # trails
            lo, hi = np.searchsorted(ctx.d_t, tol - TRAIL_S * 1e9), np.searchsorted(ctx.d_t, tol, "right")
            win = ctx.d[lo:hi]
            if len(win):
                df = pd.DataFrame(win, columns=["t_ns", "id", "cls", "x", "y", "yaw", "L", "W", "speed"])
                for tid, g in df.groupby("id"):
                    if len(g) > 1:
                        px, py = w2p(g.x.astype(float).values, g.y.astype(float).values)
                        col = COLORS.get(g.cls.iloc[-1], (200, 200, 200))
                        cv2.polylines(img, [np.stack([px, py], 1).astype(np.int32)], False,
                                      tuple(int(c * 0.55) for c in col), 1, cv2.LINE_AA)
                cur = df[df.t_ns == tol]
                info["n_obj"] = len(cur)
                for _, o in cur.iterrows():
                    col = COLORS.get(o.cls, (200, 200, 200))
                    cv2.polylines(img, [box_corners(float(o.x), float(o.y), float(o.yaw),
                                                    float(o.L), float(o.W))], True, col, 2, cv2.LINE_AA)
                    px, py = w2p(float(o.x), float(o.y))
                    cv2.putText(img, str(o.id), (int(px) + 5, int(py) - 5), cv2.FONT_HERSHEY_SIMPLEX,
                                0.36 if PPM < 12 else 0.55, col, 1, cv2.LINE_AA)
    # sensor marker
    sx, sy = w2p(*SENSOR_XY)
    cv2.drawMarker(img, (int(sx), int(sy)), (0, 0, 255), cv2.MARKER_TRIANGLE_UP, 14, 2)
    return img, info


def header(img, T, info):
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
    # legend
    y = BEV - 12
    x = 10
    for k in ["Pedestrian", "Cyclist", "Car", "Truck", "Bus", "tram", "trailer", "Unknown"]:
        cv2.rectangle(img, (x, y - 10), (x + 12, y + 2), COLORS[k], -1)
        cv2.putText(img, k, (x + 16, y), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (230, 230, 230), 1, cv2.LINE_AA)
        x += 22 + 9 * len(k)
    cv2.putText(img, "10 m grid | x right, y up (world frame) | red triangle = sensor | trails 3 s",
                (10, BEV - 32), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (160, 160, 160), 1, cv2.LINE_AA)


class Cams:
    def __init__(self):
        self.caps = [cv2.VideoCapture(p) for p, _, _ in VIDEOS]
        self.start = [hms_to_ns(s) for _, s, _ in VIDEOS]
        self.offset = [o for _, _, o in VIDEOS]
        self.pos = [-1.0, -1.0]  # file position (s) of the frame in self.last
        self.last = [np.zeros((480, 720, 3), np.uint8)] * 2
        self.clock = [None, None]

    def get(self, T):
        out = []
        for k, cap in enumerate(self.caps):
            cam_clock = T + int(self.offset[k] * 1e9)          # what the burned-in clock should read
            target = (cam_clock - self.start[k]) / 1e9         # file position in seconds
            if target < self.pos[k] - 0.02 or target > self.pos[k] + 2.0:
                cap.set(cv2.CAP_PROP_POS_MSEC, max(0.0, target - 0.05) * 1000)
                self.pos[k] = -1.0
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


def compose(ctx, cams, T):
    bev, info = render_bev(ctx, T)
    header(bev, T, info)
    return np.hstack([cams.get(T), bev]), info


_CTX = None


def _init():
    global _CTX
    _CTX = Ctx()


def _chunk(args):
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


def snaps(times, outdir=None):
    outdir = outdir or os.path.join(OUT_DIR, "screenshots")
    os.makedirs(outdir, exist_ok=True)
    ctx, cams = Ctx(), Cams()
    for s in times:
        T = hms_to_ns(s)
        frame, _ = compose(ctx, cams, T)
        fn = os.path.join(outdir, f"ouster_{s.replace(':', '').replace('.', '_')}.png")
        cv2.imwrite(fn, frame)
        print(fn)


def zoom(t, cx, cy, r, tag):
    """BEV-only close-up (960x960) of a (2r x 2r) m box around (cx, cy), for evidence."""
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


def clip(a, b, name):
    src = os.path.join(OUT_DIR, "ouster_overlay_0734-0744.mp4")
    ta = (hms_to_ns(a) - WIN_START_NS) / 1e9
    tb = (hms_to_ns(b) - WIN_START_NS) / 1e9
    dst = os.path.join(OUT_DIR, "clips", f"{name}.mp4")
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{ta:.2f}", "-i", src, "-t",
                    f"{tb - ta:.2f}", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                    "-an", dst], check=True)
    print(dst)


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
