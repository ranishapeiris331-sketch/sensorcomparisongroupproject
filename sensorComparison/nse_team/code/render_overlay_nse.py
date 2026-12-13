"""Render the 10-minute NewSense (NSE) validation video (07:34:00-07:44:00, 10 fps).

Same layout and timing as the Ouster video (ouster_arman_leuke/ouster_team/code/render_overlay.py),
so the two videos can be compared by eye frame by frame:

Layout (1680x960):  left = Miovision AngleView1 (top) + AngleView2 (bottom), each 720x480,
                    right = bird's-eye view (BEV) of the raw NewSense point cloud with the
                    per-scan object boxes (label/*.json), track IDs and 3-s trails, 960x960.

Coordinate frame
  The NewSense raw data is in its own sensor frame (sensor at the origin). To make the BEV look
  like the Ouster BEV, every point and box is moved into the OUSTER world frame with the rigid
  2-D transform estimated in analysisByArman/sensorlib.estimate_transform (rotation about 171 deg,
  shift (-18.16, 4.55) m). The grid, extent and scale are identical to the Ouster video.

Time alignment (reference = LiDAR time)
  * NewSense scan time = the epoch-ns file name of lidar/<s>.<ns>.pcd (= label header time =
    object-list frame time).
  * NewSense clock vs Ouster clock: moving objects (> 3 m/s) of both sensors were matched in the
    common frame for time lags of -3..+3 s (NSE tracks interpolated to Ouster frame times).
    There is one sharp minimum at NSE clock = Ouster clock - 0.08 s (median distance 0.18 m,
    vs > 2 m at +-0.5 s); table nse_team/tables/nse_vs_ouster_clock_lag.csv. So the two LiDAR
    clocks agree to within one scan; the -0.08 s is applied (NSE_VS_OUSTER_S).
  * So the camera offsets found for Ouster apply unchanged (Arman, 2026-11-19, evidence E15):
        AngleView1 burned-in clock = LiDAR time - 54 s
        AngleView2 burned-in clock = LiDAR time - 79 s
    Check this by eye at the same reference point: NSE 07:35:20 <-> View 1 07:34:26 <-> View 2 07:34:01
    (screenshot figures_and_clips/screenshots_overlay/newsense_073520_0.png vs Ouster ouster_073520_0.png).
  * Full 1-hour Miovision files; clock at file position 0: 07:00:01.67 (View 1), 07:00:01.56 (View 2).

Usage (Python env: /home/arman/Projects/Data29OctVRU/.venv/bin/python)
  python render_overlay_nse.py video                         # full 10-min mp4 (parallel)
  python render_overlay_nse.py snap 07:35:20.0 [more...]     # PNG screenshots
  python render_overlay_nse.py zoom 07:43:17.0 13 0 12 E16   # BEV close-up: time, centre x y, half-size (m), tag
  python render_overlay_nse.py clip 07:36:10 07:36:20 name   # cut a clip from the video
"""
from __future__ import annotations

import glob
import json
import os
import subprocess
import sys
import zipfile
from datetime import datetime, timedelta, timezone
import multiprocessing as mp

import cv2
import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.dirname(HERE)
OUT_DIR = os.path.join(TEAM, "figures_and_clips")
TAB_DIR = os.path.join(TEAM, "tables")
DATA = "/home/arman/Projects/Data29OctVRU/ssdData/K305_data_28_Oct_29_Oct"
RAW_ZIPS = sorted(glob.glob(f"{DATA}/K305/raw_lidar_data_NewSenseEngineering/20261029_07*.zip"))
VID_DIR = f"{DATA}/MioVision_camera/full_video"
NSE_VS_OUSTER_S = -0.08  # NewSense clock - Ouster clock (measured, see docstring)
# (file, burned-in clock at file position 0, camera clock offset vs LiDAR time in s)
VIDEOS = [(f"{VID_DIR}/AngleView1/Standard_SCU3K2_2026-10-29_0600.002.mp4", "07:00:01.670", -54.0),
          (f"{VID_DIR}/AngleView2/Standard_SCU4YV_2026-10-29_0600.002.mp4", "07:00:01.560", -79.0)]

TZ = timezone(timedelta(hours=1))  # CET
WIN_START_NS = int(datetime(2026, 10, 29, 7, 34, 0, tzinfo=TZ).timestamp()) * 10**9
WIN_END_NS = int(datetime(2026, 10, 29, 7, 44, 0, tzinfo=TZ).timestamp()) * 10**9
FPS = 10
N_OUT = int((WIN_END_NS - WIN_START_NS) / 1e9 * FPS)  # 6000

# NewSense -> Ouster world frame (sensorlib.estimate_transform, cached in analysisByArman/cache/transform.npy)
TH = np.arctan2(0.15343068, -0.98815941)
R_NO = np.array([[np.cos(TH), -np.sin(TH)], [np.sin(TH), np.cos(TH)]])
T_NO = np.array([-18.1603253, 4.5520411])

# BEV geometry (Ouster world frame, metres) - identical to the Ouster video
X0, X1, Y0, Y1 = -62.0, 58.0, -60.0, 60.0
BEV = 960
PPM = BEV / (X1 - X0)  # 8 px per metre
SENSOR_XY = tuple(T_NO)  # NewSense sensor origin in the Ouster frame
TRAIL_S = 3.0

COLORS = {  # BGR, same as the Ouster video; NSE-only classes added
    "Pedestrian": (60, 220, 255), "Cyclist": (80, 255, 80), "Car": (255, 160, 60),
    "Truck": (60, 60, 255), "Bus": (255, 60, 255), "Van": (255, 255, 0),
    "Motorcycle": (0, 140, 255), "Unknown": (170, 170, 170),
}


def fmt_ts(ns) -> str:
    """Format a Unix-epoch nanosecond timestamp as local CET time (HH:MM:SS.mmm)."""
    d = datetime.fromtimestamp(int(ns) // 10**9, TZ) + timedelta(microseconds=(int(ns) % 10**9) // 1000)
    return d.strftime("%H:%M:%S.%f")[:-3]


def hms_to_ns(s: str) -> int:
    """Convert an HH:MM:SS[.fraction] time on 29 October 2026 into epoch nanoseconds in CET."""
    h, m, sec = s.split(":")
    base = datetime(2026, 10, 29, int(h), int(m), 0, tzinfo=TZ)
    return int(base.timestamp()) * 10**9 + int(round(float(sec) * 1e9))


def w2p(x, y):
    """Convert Ouster-frame world coordinates in metres to pixel coordinates in the BEV image."""
    return ((np.asarray(x) - X0) * PPM, (Y1 - np.asarray(y)) * PPM)


def to_ouster(xy):
    """Apply the calibrated rigid 2-D transform from the NewSense frame to the Ouster world frame."""
    return np.asarray(xy) @ R_NO.T + T_NO


def stamp_ns(name: str) -> int:
    """Extract epoch nanoseconds from a raw PCD filename whose stem is seconds.nanoseconds."""
    s, ns = os.path.basename(name).rsplit(".", 1)[0].split(".")
    return int(s) * 10**9 + int(ns)


def raw_index() -> pd.DataFrame:
    """Index raw NewSense PCD scans and their matching per-scan label JSON files within the render window and trail margin."""
    rows = []
    for zp in RAW_ZIPS:
        with zipfile.ZipFile(zp) as z:
            for n in z.namelist():
                if "/lidar/" in n and n.endswith(".pcd"):
                    rows.append({"zip": zp, "pcd": n, "label": n.replace("/lidar/", "/label/")[:-4] + ".json",
                                 "t_ns": stamp_ns(n)})
    df = pd.DataFrame(rows).sort_values("t_ns").reset_index(drop=True)
    lo = np.searchsorted(df.t_ns.values, WIN_START_NS - int(TRAIL_S * 1e9) - 10**9)
    hi = np.searchsorted(df.t_ns.values, WIN_END_NS + 10**9)
    return df.iloc[lo:hi].reset_index(drop=True)


def load_labels(raw: pd.DataFrame) -> pd.DataFrame:
    """All per-scan boxes in the window, already moved into the Ouster frame."""
    rows = []
    zips = {}
    for r in raw.itertuples():
        z = zips.setdefault(r.zip, zipfile.ZipFile(r.zip))
        for o in json.loads(z.read(r.label)):
            p, s = o["psr"]["position"], o["psr"]["scale"]
            rows.append((r.t_ns, int(o["obj_id"]), o["obj_type"], p["x"], p["y"],
                         o["psr"]["rotation"]["z"], s["x"], s["y"]))
    d = pd.DataFrame(rows, columns=["t_ns", "track_id", "cls", "x", "y", "yaw", "L", "W"])
    xy = to_ouster(d[["x", "y"]].values)
    d["x"], d["y"], d["yaw"] = xy[:, 0], xy[:, 1], d.yaw + TH
    return d.sort_values("t_ns").reset_index(drop=True)


def read_pcd(z: zipfile.ZipFile, name: str) -> np.ndarray:
    """Read a binary PCD file from an open ZIP archive and return its x, y, z points as float32."""
    b = z.read(name)
    h = b.index(b"DATA binary\n") + len(b"DATA binary\n")
    head = b[:h].decode()
    assert "FIELDS x y z\n" in head, head
    return np.frombuffer(b[h:], dtype="<f4").reshape(-1, 3)


class Ctx:
    """Per-worker rendering context containing indexed scans, transformed labels, ZIP handles and the reusable BEV grid."""
    def __init__(self):
        """Load the scan index and transformed labels, cache their timestamps and arrays, and prepare the worker's grid."""
        self.raw = raw_index()
        self.raw_t = self.raw.t_ns.values
        self.lab = load_labels(self.raw)
        self.d_t = self.lab.t_ns.values
        self.d = self.lab[["t_ns", "track_id", "cls", "x", "y", "yaw", "L", "W"]].to_numpy(object)
        self.zips = {}
        self.grid = draw_grid(np.zeros((BEV, BEV, 3), np.uint8))

    def zip(self, path):  # opened lazily so every worker process has its own handle
        """Return a cached ZIP handle, opening the archive lazily in this worker when first needed."""
        if path not in self.zips:
            self.zips[path] = zipfile.ZipFile(path)
        return self.zips[path]


def draw_grid(img):
    """Draw the fixed 10-metre world-coordinate grid on a BEV image and return the image."""
    for v in range(-200, 201, 10):
        x, _ = w2p(v, 0)
        _, y = w2p(0, v)
        cv2.line(img, (int(x), 0), (int(x), BEV), (38, 38, 38), 1)
        cv2.line(img, (0, int(y)), (BEV, int(y)), (38, 38, 38), 1)
    return img


def box_corners(x, y, yaw, L, W):
    """Calculate the four rotated world-space corners of an object box and convert them to BEV pixel coordinates."""
    c, s = np.cos(yaw), np.sin(yaw)
    pts = np.array([[L / 2, W / 2], [L / 2, -W / 2], [-L / 2, -W / 2], [-L / 2, W / 2]])
    w = pts @ np.array([[c, -s], [s, c]]).T + [x, y]
    px, py = w2p(w[:, 0], w[:, 1])
    return np.stack([px, py], 1).astype(np.int32)


def render_bev(ctx: Ctx, T: int):
    """Render one NewSense scan in the shared Ouster-frame BEV, including height-shaded points, object boxes, IDs and recent track trails."""
    img = ctx.grid.copy()
    info = {"raw": None, "t_ns": None, "n_obj": 0, "points": 0, "nan": 0}
    Tn = T + int(NSE_VS_OUSTER_S * 1e9)  # LiDAR reference time -> NewSense clock
    i = int(np.clip(np.searchsorted(ctx.raw_t, Tn), 1, len(ctx.raw_t) - 1))
    i = i - 1 if abs(ctx.raw_t[i - 1] - Tn) <= abs(ctx.raw_t[i] - Tn) else i
    if abs(ctx.raw_t[i] - Tn) > 0.1e9:
        return img, info
    r = ctx.raw.iloc[i]
    a = read_pcd(ctx.zip(r.zip), r.pcd)
    ok = np.isfinite(a).all(1)
    info.update(raw=r, t_ns=int(r.t_ns), points=len(a), nan=int((~ok).sum()))
    a = a[ok]
    xy = to_ouster(a[:, :2])
    px, py = w2p(xy[:, 0], xy[:, 1])
    m = (px >= 0) & (px < BEV) & (py >= 0) & (py < BEV) & (a[:, 2] < 6)
    px, py, z = px[m].astype(int), py[m].astype(int), a[m, 2]
    # no intensity channel in the NewSense PCD -> shade by height (ground dark, objects bright)
    lum = np.clip((z + 2.0) / 3.5 * 185 + 70, 70, 255).astype(np.uint8)
    canvas = np.zeros((BEV, BEV), np.uint8)
    np.maximum.at(canvas, (py, px), lum)
    mask = canvas > 0
    img[mask] = np.stack([canvas[mask]] * 3, 1)
    # trails + boxes of this scan
    tol = int(r.t_ns)
    lo, hi = np.searchsorted(ctx.d_t, tol - TRAIL_S * 1e9), np.searchsorted(ctx.d_t, tol, "right")
    win = ctx.d[lo:hi]
    if len(win):
        df = pd.DataFrame(win, columns=["t_ns", "id", "cls", "x", "y", "yaw", "L", "W"])
        for tid, g in df.groupby("id"):
            if len(g) > 1:
                px, py = w2p(g.x.astype(float).values, g.y.astype(float).values)
                col = COLORS.get(g.cls.iloc[-1], (200, 200, 200))
                cv2.polylines(img, [np.stack([px, py], 1).astype(np.int32)], False,
                              tuple(int(c * 0.55) for c in col), 1, cv2.LINE_AA)
        cur = df[df.t_ns == tol]
        info["n_obj"] = len(cur)
        for o in cur.itertuples():
            col = COLORS.get(o.cls, (200, 200, 200))
            cv2.polylines(img, [box_corners(float(o.x), float(o.y), float(o.yaw), float(o.L), float(o.W))],
                          True, col, 2, cv2.LINE_AA)
            px, py = w2p(float(o.x), float(o.y))
            cv2.putText(img, str(o.id), (int(px) + 5, int(py) - 5), cv2.FONT_HERSHEY_SIMPLEX,
                        0.36 if PPM < 12 else 0.55, col, 1, cv2.LINE_AA)
    sx, sy = w2p(*SENSOR_XY)
    cv2.drawMarker(img, (int(sx), int(sy)), (0, 0, 255), cv2.MARKER_TRIANGLE_UP, 14, 2)
    return img, info


def header(img, T, info):
    """Draw the timestamp, scan status, class legend and coordinate-frame notes over the BEV image."""
    cv2.rectangle(img, (0, 0), (BEV, 58), (0, 0, 0), -1)
    cv2.putText(img, f"NewSense (NSE)  2026-10-29 {fmt_ts(T)}", (10, 24), cv2.FONT_HERSHEY_SIMPLEX,
                0.7, (255, 255, 255), 2, cv2.LINE_AA)
    if info["raw"] is None:
        msg, col = "NO NEWSENSE SCAN WITHIN 100 ms", (60, 60, 255)
    else:
        r = info["raw"]
        msg = (f"raw {os.path.basename(r.zip)[:-4]}/{os.path.basename(r.pcd)}  pts {info['points']}  "
               f"objects {info['n_obj']}")
        col = (200, 200, 200)
    cv2.putText(img, msg, (10, 48), cv2.FONT_HERSHEY_SIMPLEX, 0.47, col, 1, cv2.LINE_AA)
    y, x = BEV - 12, 10
    for k in ["Pedestrian", "Cyclist", "Motorcycle", "Car", "Van", "Truck", "Bus"]:
        cv2.rectangle(img, (x, y - 10), (x + 12, y + 2), COLORS[k], -1)
        cv2.putText(img, k, (x + 16, y), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (230, 230, 230), 1, cv2.LINE_AA)
        x += 22 + 9 * len(k)
    cv2.putText(img, "Ouster world frame (NSE transformed) | 10 m grid | red triangle = NSE sensor | "
                "trails 3 s | points shaded by height", (10, BEV - 32), cv2.FONT_HERSHEY_SIMPLEX, 0.42,
                (160, 160, 160), 1, cv2.LINE_AA)


class Cams:
    """Manages the two Miovision video streams and selects frames using the calibrated camera-to-LiDAR time offsets."""
    def __init__(self):
        """Open both camera videos and initialise their start clocks, offsets, playback positions and last frames."""
        self.caps = [cv2.VideoCapture(p) for p, _, _ in VIDEOS]
        self.start = [hms_to_ns(s) for _, s, _ in VIDEOS]
        self.offset = [o for _, _, o in VIDEOS]
        self.pos = [-1.0, -1.0]
        self.last = [np.zeros((480, 720, 3), np.uint8)] * 2
        self.clock = [None, None]

    def get(self, T):
        """Return the vertically stacked camera frames corresponding to LiDAR time T, seeking when playback falls out of sync."""
        out = []
        for k, cap in enumerate(self.caps):
            cam_clock = T + int(self.offset[k] * 1e9)
            target = (cam_clock - self.start[k]) / 1e9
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
    """Combine the two time-aligned camera views with the rendered NewSense BEV for one output frame."""
    bev, info = render_bev(ctx, T)
    header(bev, T, info)
    return np.hstack([cams.get(T), bev]), info


_CTX = None


def _chunk(args):
    """Render and encode a contiguous range of video frames in a worker process; return per-frame rendering metadata."""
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
                      "raw_frame": None if r is None else f"{os.path.basename(r.zip)[:-4]}/{os.path.basename(r.pcd)}",
                      "scan_time": None if r is None else fmt_ts(r.t_ns),
                      "points": info["points"], "nan_points": info["nan"], "objects_drawn": info["n_obj"],
                      "angleview1_clock": fmt_ts(cams.clock[0]), "angleview2_clock": fmt_ts(cams.clock[1])})
    p.stdin.close()
    p.wait()
    return stats


def make_video(workers=10):
    """Render the complete 10-minute, 10-fps comparison video in parallel, concatenate worker segments and save the frame log."""
    global _CTX
    _CTX = Ctx()  # built once, inherited by the forked workers
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = os.path.join(OUT_DIR, "_parts_nse")
    os.makedirs(tmp, exist_ok=True)
    edges = np.linspace(0, N_OUT, workers * 2 + 1).astype(int)
    jobs = [(k, edges[k], edges[k + 1], f"{tmp}/part_{k:03d}.mp4") for k in range(len(edges) - 1)]
    with mp.get_context("fork").Pool(workers) as pool:  # fork: workers inherit _CTX (3.14+ defaults to forkserver)
        res = pool.map(_chunk, jobs)
    with open(f"{tmp}/list.txt", "w") as fh:
        for j in jobs:
            fh.write(f"file '{j[3]}'\n")
    out = os.path.join(OUT_DIR, "newsense_overlay_0734-0744.mp4")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i",
                    f"{tmp}/list.txt", "-c", "copy", "-movflags", "+faststart", out], check=True)
    for j in jobs:
        os.remove(j[3])
    os.remove(f"{tmp}/list.txt")
    os.rmdir(tmp)
    os.makedirs(TAB_DIR, exist_ok=True)
    pd.DataFrame([s for r in res for s in r]).to_csv(os.path.join(TAB_DIR, "nse_render_frame_log.csv"),
                                                    index=False)
    print("wrote", out)


def snaps(times, outdir=None):
    """Render and save still comparison frames for the requested LiDAR timestamps."""
    outdir = outdir or os.path.join(OUT_DIR, "screenshots_overlay")
    os.makedirs(outdir, exist_ok=True)
    ctx, cams = Ctx(), Cams()
    for s in times:
        frame, _ = compose(ctx, cams, hms_to_ns(s))
        fn = os.path.join(outdir, f"newsense_{s.replace(':', '').replace('.', '_')}.png")
        cv2.imwrite(fn, frame)
        print(fn)


def zoom(t, cx, cy, r, tag):
    """BEV-only close-up (960x960) of a (2r x 2r) m box around (cx, cy) in the Ouster frame.
    Same call and crop as Ouster's render_overlay.py zoom, so the two close-ups can be paired."""
    global X0, X1, Y0, Y1, PPM
    X0, X1, Y0, Y1 = cx - r, cx + r, cy - r, cy + r
    PPM = BEV / (2 * r)
    ctx = Ctx()
    T = hms_to_ns(t)
    bev, info = render_bev(ctx, T)
    header(bev, T, info)
    cv2.putText(bev, f"ZOOM: x {X0:.0f}..{X1:.0f} m, y {Y0:.0f}..{Y1:.0f} m (grid 10 m)", (10, 110),
                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    outdir = os.path.join(OUT_DIR, "screenshots_overlay")
    fn = os.path.join(outdir, f"newsense_zoom_{tag}_{t.replace(':', '').replace('.', '_')}.png")
    cv2.imwrite(fn, bev)
    print(fn)


def clip(a, b, name):
    """Extract a named time interval from the completed NewSense overlay video using ffmpeg."""
    src = os.path.join(OUT_DIR, "newsense_overlay_0734-0744.mp4")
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
