"""Ouster BlueCity analysis for the DS3a window 2026-10-29 07:34:00-07:44:00.

This script evaluates the Ouster object-list output and associated raw LiDAR data. It audits dataset coverage and quality, summarizes detections and classification, evaluates tracking and position consistency, and examines robustness against density, range, occlusion, and track fragmentation. It reads object-list JSON, raw-frame metadata, and overlay metadata; it writes CSV metrics/tables and PNG figures. Classification accuracy and absolute position error are not measurable without labelled ground truth or reference positions.

Produces (in ../):  metrics.csv, data_dictionary.csv, tables/*.csv, figures_and_clips/fig*.png
Run:  python run_ouster_analysis.py
Raw data is read-only.
"""
from __future__ import annotations

import glob
import json
import os
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import ndimage  # noqa: E402

sys.path.insert(0, os.path.dirname(__file__))
from objectlist_lib import *  # noqa: E402,F403
from objectlist_lib import (LARGE, UNKNOWN_LABELS, class_changes, duplicates, fmt_ts,  # noqa: E402
                            handovers, interruptions, load_object_list, steps, track_table,
                            window_frames)
from render_overlay import RAW_DIR, SENSOR_XY, VIDEOS, raw_index  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.dirname(HERE)
TAB = os.path.join(TEAM, "tables")
FIG = os.path.join(TEAM, "figures_and_clips")
DATA = "/home/arman/Projects/Data29OctVRU/ssdData/K305_data_28_Oct_29_Oct"
OL_FILES = sorted(glob.glob(f"{DATA}/ouster_data/objectlist_ouster/*.json"))
os.makedirs(TAB, exist_ok=True)
os.makedirs(FIG, exist_ok=True)

# ---- chart style (reference palette, light mode) --------------------------------
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
C = {"Pedestrian": "#2a78d6", "Cyclist": "#eb6834", "Car": "#1baf7a",
     "Large vehicle": "#eda100", "Unknown": "#9a9893"}
DISPLAY = {"Pedestrian": "Pedestrian", "Cyclist": "Cyclist", "Car": "Car",
           "car with trailer": "Car", "VEHICLE": "Car", "Unknown": "Unknown", "Filler": "Unknown"}
for k in LARGE:
    DISPLAY[k] = "Large vehicle"
ORDER = ["Pedestrian", "Cyclist", "Car", "Large vehicle", "Unknown"]
plt.rcParams.update({"figure.dpi": 130, "font.size": 9, "axes.edgecolor": INK2,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                     "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
                     "axes.titlesize": 10, "axes.titleweight": "bold", "legend.frameon": False})

M: list[dict] = []


def metric(section, mid, name, value, unit, definition, note=""):
    """Register one analysis result with its unit, definition, and optional note.

    Float values are rounded before the metric is added to the shared output collection.
    """
    if isinstance(value, (float, np.floating)):
        value = round(float(value), 3)
    M.append({"sensor": "Ouster BlueCity", "section": section, "metric_id": mid, "metric": name,
              "value": value, "unit": unit, "definition": definition, "notes": note})


def tsec(ns):
    """Convert Unix-epoch nanosecond timestamps to seconds after the analysis-window start."""
    return (np.asarray(ns) - WIN_START_NS) / 1e9


def save(fig, name):
    """Save a Matplotlib figure in the project figures directory and release it from memory."""
    fig.savefig(os.path.join(FIG, name), bbox_inches="tight", facecolor="white")
    plt.close(fig)


# =============================================================================== load
L = load_object_list(OL_FILES)
det, frames = L.det, L.frames
wf = window_frames(frames)
det["disp"] = det.cls.map(DISPLAY).fillna("Unknown")
raw = raw_index()
raw_w = raw[(raw.capture_end_ns >= WIN_START_NS) & (raw.capture_end_ns < WIN_END_NS)]

first_ns, last_ns = int(wf.t_ns.min()), int(wf.t_ns.max())
coverage_s = (last_ns - first_ns) / 1e9 + NOMINAL_DT  # last frame represents 0.1 s
covered_min = coverage_s / 60

# ================================================================= 1. identification
inv = L.file_info.copy()
inv["kind"] = "object list (JSON)"
inv["size_bytes"] = [os.path.getsize(p) for p in inv.path]
segs = []
for seg in sorted(glob.glob(f"{RAW_DIR}/*/conversion.json")):
    d = json.load(open(seg))
    folder = os.path.dirname(seg)
    segs.append({"file": os.path.basename(folder) + "/ (lidar/*.pcd, label/*.json, conversion.json)",
                 "path": folder, "kind": "raw LiDAR segment (PCD + per-frame labels)",
                 "frame_entries": d["exported_frames"],
                 "first_timestamp_local": fmt_ts(d["frames"][0]["capture_end_ns"]),
                 "last_timestamp_local": fmt_ts(d["frames"][-1]["capture_end_ns"]),
                 "size_bytes": sum(os.path.getsize(f) for f in glob.glob(folder + "/*/*")),
                 "aggregation_start_local": fmt_ts(d["segment_start_ns"]),
                 "intersection_id": "k305", "topic": "sensor " + d["sensor"]})
for p, start, off in VIDEOS:
    segs.append({"file": os.path.basename(p), "path": p,
                 "kind": f"camera video (reference, Miovision, full hour); burned-in clock = LiDAR time {off:+.0f} s",
                 "first_timestamp_local": f"burned-in clock {start}", "last_timestamp_local": "start + ~3599 s",
                 "size_bytes": os.path.getsize(p), "frame_entries": 107873})
inv = pd.concat([inv, pd.DataFrame(segs)], ignore_index=True)
inv.to_csv(os.path.join(TAB, "file_inventory.csv"), index=False)

conv0 = json.load(open(glob.glob(f"{RAW_DIR}/*/conversion.json")[0]))
ident = [
    ("sensor", "Ouster BlueCity (LiDAR serial 992519001027), intersection K305"),
    ("object list folder", f"{DATA}/ouster_data/objectlist_ouster"),
    ("object list files", "; ".join(os.path.basename(p) for p in OL_FILES)),
    ("raw LiDAR folder", RAW_DIR),
    ("raw LiDAR segments", "; ".join(sorted(os.path.basename(os.path.dirname(s)) for s in
                                            glob.glob(f"{RAW_DIR}/*/conversion.json")))),
    ("raw source (per conversion.json)", conv0["sources"][0]["pcap"] + " + " + conv0["sources"][0]["logs"]),
    ("date", "2026-10-29"),
    ("requested window", "07:34:00.000-07:44:00.000 local (CET, UTC+01:00), 600 s"),
    ("actual first object-list frame in window", fmt_ts(first_ns)),
    ("actual last object-list frame in window", fmt_ts(last_ns)),
    ("actual coverage in window (s)", round(coverage_s, 2)),
    ("missing at start of window (s)", round((first_ns - WIN_START_NS) / 1e9, 2)),
    ("missing at end of window (s)", round(max(0, (WIN_END_NS - last_ns) / 1e9 - NOMINAL_DT), 2)),
    ("object list ends (all data)", fmt_ts(frames.t_ns.max())),
    ("formats", "object list: JSON (5-min aggregation); raw: binary PCD v0.7 (x,y,z,intensity float32) "
                "+ per-frame label JSON + conversion.json; video: MP4 H.264 720x480 29.97 fps"),
    ("timestamp format", "frame_timestamp{seconds,nanosec} = Unix epoch (UTC); timestamp_local = ISO 8601 "
                         "with +01:00 offset; both refer to the LiDAR frame (one entry per frame)"),
    ("coordinate frame", "'world' frame of the Ouster installation (conversion.json); metres; z up; "
                         f"sensor at x={SENSOR_XY[0]:.2f}, y={SENSOR_XY[1]:.2f}, z=4.55"),
    ("metadata", "intersection_id=k305, topic=object_list, aggregation_minutes=5; conversion.json: "
                 "timezone Europe/Berlin, tolerance_ms 150, time_reference end, label_z_reference center"),
]
pd.DataFrame(ident, columns=["item", "value"]).to_csv(os.path.join(TAB, "dataset_identification.csv"), index=False)

# ===================================================================== 2. dictionary
def rng(col):
    """Return the minimum-to-maximum range of a detection column for the data dictionary."""
    s = det[col]
    return f"{s.min():.3g} to {s.max():.3g}"


dd = [
    ("frames[].frame_timestamp.seconds/.nanosec", "LiDAR frame time (Unix epoch, UTC)", "int, int", "s, ns",
     "-", "no nulls; 107 timestamps delivered twice (see data quality)"),
    ("frames[].timestamp_local", "Same frame time as ISO-8601 string, local offset +01:00", "string", "-",
     "-", "consistent with frame_timestamp"),
    ("frames[].objects[]", "Objects reported in this frame", "list", "-", "-",
     f"{int(wf.n_objects.min())}-{int(wf.n_objects.max())} objects per frame in window"),
    ("track_id", "Tracker ID, intended to stay constant for one road user", "int", "-", "-",
     f"{det.track_id.nunique()} unique IDs in window; no nulls"),
    ("class_name", "Object class label", "string", "-", "-",
     "13 labels: " + ", ".join(f"{k} ({v})" for k, v in det.cls.value_counts().items())),
    ("score", "Detection/classification confidence", "float", "0-1", "-",
     f"range {rng('score')}; 0.0 for Unknown/Filler; vendor-specific scale, not an accuracy"),
    ("bounding_box.position.x / .y", "Box centre, horizontal", "float", "m", "world frame (x,y)",
     f"x {rng('x')}, y {rng('y')}; 2 decimals (1 cm)"),
    ("bounding_box.position.z", "Box centre height (label_z_reference=center)", "float", "m", "world frame (z up)",
     f"{rng('z')}; ground is not flat (box bottom z-H/2 from {np.percentile(det.z - det.H / 2, 5):.2f} "
     f"to {np.percentile(det.z - det.H / 2, 95):.2f} m, 5th-95th pct)"),
    ("bounding_box.yaw", "Heading of the box around z", "float", "rad", "world frame, CCW from +x",
     f"{rng('yaw')}"),
    ("bounding_box.scale.x / .y / .z", "Box length / width / height", "float", "m", "box frame",
     f"L {rng('L')}, W {rng('W')}, H {rng('H')}; no zero/negative sizes"),
    ("velocity.x / .y", "Velocity vector", "float", "m/s", "world frame",
     f"vx {rng('vx')}, vy {rng('vy')}; 1 decimal (0.1 m/s); agrees with displacement (median ratio ~1.00)"),
    ("label/NNNNNN.json obj_id, obj_type, psr.position/scale/rotation.z",
     "Per-raw-frame copy of the object list (same values, renamed fields)", "string/float", "m, rad",
     "world frame", "identical to object list at the matched timestamp; 707 raw frames in all 6 segments (683 inside the window) reuse a neighbouring "
     "object-list frame (label_delta ~100 ms)"),
    ("lidar/NNNNNN.pcd x, y, z, intensity", "Raw point cloud (already in world frame)", "float32", "m, -",
     "world frame", "~180k points/frame; intensity 1-245 (unitless)"),
    ("conversion.json sensor_to_world", "4x4 sensor pose in world frame", "float", "m", "-",
     "translation (-18.00, 3.50, 4.55) m; ~5 deg tilt"),
    ("conversion.json frames[].capture_start_ns / capture_end_ns", "Raw scan start / end time", "int", "ns",
     "-", "10 Hz; 15 lost LiDAR frames in all 6 segments (14 inside the window) (sensor_frame_id jumps)"),
    ("conversion.json frames[].label_timestamp_ns / label_delta_ms",
     "Object-list frame matched to this scan and the time difference", "int / float", "ns / ms", "-",
     "|delta| <1 ms normally, ~100 ms when the object-list frame is missing"),
]
pd.DataFrame(dd, columns=["field", "meaning", "data_type", "unit", "coordinate_system",
                          "missing_invalid_notes"]).to_csv(os.path.join(TEAM, "data_dictionary.csv"), index=False)

# ==================================================================== 3. data quality
S = "3. Data quality"
fw = frames[(frames.t_ns >= WIN_START_NS) & (frames.t_ns < WIN_END_NS)]
metric(S, "files_objectlist", "Object-list files covering the window", len(OL_FILES), "count",
       "JSON files whose frames fall in 07:34-07:44")
metric(S, "files_raw_pcd", "Raw PCD frames in window", len(raw_w), "count",
       "raw scans with capture_end in window")
metric(S, "coverage_s", "Actual time coverage", coverage_s, "s",
       "last - first delivered object-list frame in window + 0.1 s")
metric(S, "coverage_pct", "Coverage of the 600-s window", 100 * coverage_s / WIN_SECONDS, "%",
       "coverage_s / 600")
metric(S, "missing_start_s", "Missing at window start", (first_ns - WIN_START_NS) / 1e9, "s",
       "first frame - 07:34:00", "recording (pcap 10_29__7_34_29) starts 07:34:29.23")
metric(S, "frame_entries", "Object-list frame entries in window (incl. repeats)", len(fw), "count", "")
metric(S, "frames_unique", "Unique delivered frames (unique timestamps)", len(wf), "count",
       "first copy kept for repeated timestamps")
metric(S, "repeated_frames", "Repeated frame timestamps", int(fw.repeat_copy.sum()), "count",
       "same frame_timestamp delivered twice", "2nd copy differs slightly (objects added/removed); dropped")
exp_frames = int(round(coverage_s / NOMINAL_DT))
metric(S, "frames_expected", "Expected frames at 10 Hz over coverage", exp_frames, "count", "coverage_s / 0.1")
metric(S, "frames_delivered_pct", "Frames delivered of expected", 100 * len(wf) / exp_frames, "%",
       "frames_unique / frames_expected")
metric(S, "effective_hz", "Effective frame rate", len(wf) / coverage_s, "Hz", "frames_unique / coverage_s")
dts = np.diff(wf.t_ns.values) / 1e9
gap = dts > GAP_FACTOR * NOMINAL_DT
metric(S, "gaps_count", "Timestamp gaps (> 150 ms)", int(gap.sum()), "count",
       "consecutive unique frames > 1.5 x nominal apart")
metric(S, "gaps_missing_s", "Time lost in gaps", float((dts[gap] - NOMINAL_DT).sum()), "s",
       "sum(gap - 0.1 s)")
metric(S, "gap_max_s", "Largest gap", float(dts.max()), "s", "")
metric(S, "frame_dt_p95_ms", "Frame interval, 95th percentile", float(np.percentile(dts, 95) * 1000), "ms", "")
metric(S, "detections_raw_entries", "Object observations incl. repeated frames",
       int(fw.n_objects.sum()), "count", "")
nulls = int(det[["track_id", "cls", "score", "x", "y", "z", "yaw", "L", "W", "H", "vx", "vy"]].isna().sum().sum())
metric(S, "null_values", "Null/missing field values", nulls, "count", "over all observations and fields")
inval = int((~np.isfinite(det[["x", "y", "z"]]).all(axis=1)).sum() + ((det.L <= 0) | (det.W <= 0) | (det.H <= 0)).sum()
            + ((det.score < 0) | (det.score > 1)).sum())
metric(S, "invalid_values", "Invalid values (non-finite xyz, size <= 0, score outside 0-1)", inval, "count", "")
dup_id = int(det.duplicated(["t_ns", "track_id"]).sum())
metric(S, "same_id_twice_in_frame", "Same track_id twice in one frame", dup_id, "count", "")
metric(S, "parse_errors", "Parsing errors", len(L.parse_errors), "count", "")
metric(S, "timestamp_order_violations", "Frames out of time order (file order)",
       int((np.diff(fw.t_ns.values) < 0).sum()), "count", "timestamp decreases from one entry to the next")
loc_ns = pd.to_datetime(fw.timestamp_local).map(lambda d: int(d.timestamp() * 1e6) * 1000)
metric(S, "timestamp_local_mismatch", "timestamp_local disagrees with frame_timestamp (> 1 ms)",
       int((np.abs(loc_ns.values - fw.t_ns.values) > 1e6).sum()), "count", "")
sid = raw_w.sensor_frame_id.values
metric(S, "raw_lost_lidar_frames", "Lost raw LiDAR scans", int((np.diff(sid) - 1).sum()), "count",
       "sum of sensor_frame_id jumps - 1 (raw pcap level)")
miss_ol = int((raw_w.label_delta_ms.abs() > 50).sum())
metric(S, "raw_frames_without_own_objectlist", "Raw scans without their own object-list frame", miss_ol,
       "count", "label_delta > 50 ms (a neighbouring object-list frame was attached)",
       "object-list gaps are perception/export drop-outs, not LiDAR drop-outs")
rl = os.path.join(TAB, "render_frame_log.csv")
if os.path.exists(rl):
    r = pd.read_csv(rl)
    metric(S, "raw_nan_points", "Non-finite points in raw PCD (frames rendered)", int(r.nan_points.sum()),
           "count", "checked while rendering the overlay")
metric(S, "raw_points_median", "Points per raw scan (median)", float(raw_w.points.median()), "count", "")

pd.DataFrame({"gap_start": [fmt_ts(t) for t in wf.t_ns.values[:-1][gap]],
              "gap_end": [fmt_ts(t) for t in wf.t_ns.values[1:][gap]],
              "gap_s": dts[gap].round(3), "missing_frames": np.round(dts[gap] / NOMINAL_DT - 1).astype(int)}
             ).to_csv(os.path.join(TAB, "frame_gaps.csv"), index=False)
rep = fw[fw.repeat_copy]
first_copy = fw[~fw.repeat_copy].set_index("t_ns").n_objects
pd.DataFrame({"timestamp": [fmt_ts(t) for t in rep.t_ns], "file": rep.file.values, "entry": rep.entry.values,
              "objects_first_copy": first_copy.reindex(rep.t_ns).values,
              "objects_second_copy": rep.n_objects.values}).to_csv(os.path.join(TAB, "repeated_frames.csv"), index=False)

# per-minute quality + detection table
det["minute"] = det.t // 60
wf["minute"] = tsec(wf.t_ns) // 60
pm = pd.DataFrame({"frames_delivered": wf.groupby("minute").size()})
pm["seconds_covered"] = [min(60.0, (min(WIN_END_NS, WIN_START_NS + (m + 1) * 60e9) -
                                    max(first_ns, WIN_START_NS + m * 60e9)) / 1e9) for m in pm.index]
pm["frames_expected"] = (pm.seconds_covered / NOMINAL_DT).round().astype(int)
pm["detections"] = det.groupby("minute").size()
pm["unique_tracks"] = det.groupby("minute").track_id.nunique()
for c in ORDER:
    pm["det_" + c.replace(" ", "_")] = det[det.disp == c].groupby("minute").size()
pm = pm.fillna(0)
pm["detections_per_minute_normalised"] = pm.detections / pm.seconds_covered * 60
pm.index = [f"07:{34 + int(m):02d}" for m in pm.index]
pm.index.name = "minute"
pm.to_csv(os.path.join(TAB, "per_minute.csv"))

# =================================================================== 4. detection
S = "4. Detection"
metric(S, "detections_total", "Total detections (object observations)", len(det), "count",
       "one object in one unique delivered frame, in window")
metric(S, "detections_per_minute", "Detections per minute", len(det) / covered_min, "1/min",
       "detections_total / (coverage_s / 60)", "denominator = covered time, not 10 min")
metric(S, "detections_per_frame", "Mean objects per delivered frame", len(det) / len(wf), "count",
       "frame-rate independent; use for cross-sensor comparison")
metric(S, "objects_per_frame_p95", "Objects per frame, 95th percentile",
       float(np.percentile(wf.n_objects, 95)), "count", "")
cc = det.cls.value_counts()
cls_tab = pd.DataFrame({"detections": cc, "pct_detections": (100 * cc / len(det)).round(2),
                        "detections_per_minute": (cc / covered_min).round(1)})
trk_all = track_table(det, wf)
tc = trk_all.cls_main.value_counts()
cls_tab["tracks_main_class"] = tc
cls_tab["pct_tracks"] = (100 * tc / len(trk_all)).round(2)
cls_tab["tracks_ever_with_label"] = det.groupby("cls").track_id.nunique()
cls_tab["median_score"] = det.groupby("cls").score.median()
cls_tab["display_group"] = [DISPLAY.get(k, "Unknown") for k in cls_tab.index]
cls_tab = cls_tab.fillna(0)
cls_tab.index.name = "class_name"
cls_tab.to_csv(os.path.join(TAB, "class_counts.csv"))
for k, v in cc.items():
    metric(S, f"detections_{k.replace(' ', '_')}", f"Detections: {k}", int(v), "count",
           "original Ouster label", f"{100 * v / len(det):.2f} % of detections")

dup_rows = []
for thr in (0.3, 0.5):
    h, p = duplicates(det, thr)
    p = p.copy()
    p["threshold_m"] = thr
    dup_rows.append(p)
    ids = set(p.id_a) | set(p.id_b)
    tag = "" if thr == DUP_MAX_M else f"_{str(thr).replace('.', 'p')}m"
    note = "primary" if thr == DUP_MAX_M else "sensitivity"
    metric(S, "dup_pairs" + tag, f"Suspected duplicate ID pairs (< {thr} m, >= 5 frames)", len(p), "count",
           f"two IDs with centres < {thr} m apart in >= {DUP_MIN_FRAMES} frames", note)
    metric(S, "dup_tracks_pct" + tag, f"Tracks involved in a suspected duplicate (< {thr} m)",
           100 * len(ids) / len(trk_all), "%", "", note)
    if thr == DUP_MAX_M:
        dup_primary = p
        hh = h[h.set_index(["id_a", "id_b"]).index.isin(p.set_index(["id_a", "id_b"]).index)]
        metric(S, "dup_frames_pct", f"Frames containing a suspected duplicate (< {thr} m)",
               100 * hh.t_ns.nunique() / len(wf), "%", "")
dups = pd.concat(dup_rows)
dups.insert(0, "first", [fmt_ts(t) for t in dups.first_ns])
dups.insert(1, "last", [fmt_ts(t) for t in dups.last_ns])
dups.drop(columns=["first_ns", "last_ns"]).round(3).to_csv(os.path.join(TAB, "duplicate_pairs.csv"), index=False)

# ============================================================== 5. classification
S = "5. Classification"
tr = trk_all
ch = class_changes(det)
k2k = ch[ch.known_to_known]
metric(S, "label_change_events", "Label changes inside tracks (all)", len(ch), "count",
       "consecutive observations of one ID with different class_name")
metric(S, "first_classification_events", "Unknown -> known changes (initial classification)",
       int((ch.from_cls.isin(UNKNOWN_LABELS) & ~ch.to_cls.isin(UNKNOWN_LABELS)).sum()), "count",
       "Ouster starts tracks as Unknown, then classifies; not counted as errors")
metric(S, "known_class_change_events", "Changes between two known classes", len(k2k), "count",
       "excludes Unknown/Filler on either side")
metric(S, "tracks_with_known_change_events", "Tracks with >= 1 known->known change event",
       int(k2k.track_id.nunique()), "count", "")
metric(S, "tracks_known_class_change", "Tracks with >= 2 known classes",
       int((tr.n_known_labels >= 2).sum()), "count", "")
metric(S, "tracks_known_class_change_pct", "Tracks with >= 2 known classes (share of classified tracks)",
       100 * (tr.n_known_labels >= 2).sum() / (tr.n_known_labels >= 1).sum(), "%",
       "denominator = tracks that ever had a known label")
never = tr.n_known_labels == 0
metric(S, "tracks_never_classified", "Tracks never classified (Unknown/Filler only)", int(never.sum()), "count",
       "", f"{100 * never.mean():.1f} % of tracks; {100 * tr[never].short_1s.mean():.1f} % of them < 1 s")
first_known = det[~det.cls.isin(UNKNOWN_LABELS)].groupby("track_id").t_ns.min()
delay = (first_known - tr.first_ns.reindex(first_known.index)) / 1e9
metric(S, "classification_delay_median_s", "Time from track start to first known label (median)",
       float(delay.median()), "s", "tracks that were classified", f"90th pct {delay.quantile(.9):.2f} s")
flick = ch.groupby("track_id").size()
metric(S, "tracks_flickering", "Tracks with >= 3 label changes", int((flick >= 3).sum()), "count", "")
metric(S, "ground_truth", "Classification accuracy", "N/A", "-",
       "no labelled ground truth available", "only plausibility/consistency can be assessed")
spd = det[det.speed > 0.3].groupby("cls").speed.median()
for k in ["Pedestrian", "Cyclist", "Car"]:
    metric(S, f"median_speed_moving_{k}", f"Median reported speed when moving (> 0.3 m/s): {k}",
           float(spd.get(k, np.nan)), "m/s", "plausibility check (walking ~1.3 m/s)")
tm = pd.crosstab(ch.from_cls, ch.to_cls)
tm.to_csv(os.path.join(TAB, "class_transition_matrix.csv"))
che = ch.copy()
che.insert(1, "time", [fmt_ts(t) for t in che.t_ns])
che.drop(columns="t_ns").to_csv(os.path.join(TAB, "class_changes.csv"), index=False)

# ===================================================================== 6. tracking
S = "6. Tracking"
metric(S, "unique_tracks", "Unique track IDs", len(tr), "count", "IDs observed in window")
for k, v in tr.cls_main.value_counts().items():
    metric(S, f"tracks_{k.replace(' ', '_')}", f"Unique tracks: {k}", int(v), "count",
           "main class = most frequent known label of the track")
d = tr.duration_s
metric(S, "track_duration_mean_s", "Track duration, mean", d.mean(), "s", "last - first observation")
metric(S, "track_duration_median_s", "Track duration, median", d.median(), "s", "")
metric(S, "track_duration_p90_s", "Track duration, 90th percentile", d.quantile(.9), "s", "")
metric(S, "track_duration_max_s", "Track duration, max", d.max(), "s", "")
cl = tr[tr.n_known_labels > 0]
metric(S, "track_duration_median_classified_s", "Track duration, median (classified tracks)",
       cl.duration_s.median(), "s", "excludes never-classified tracks")
metric(S, "obs_per_track_median", "Observations per track, median", tr.n_obs.median(), "count", "")
metric(S, "obs_per_track_mean", "Observations per track, mean", tr.n_obs.mean(), "count", "")
metric(S, "short_tracks_1s", f"Short tracks (< {SHORT_TRACK_S:g} s)", int(tr.short_1s.sum()), "count",
       "proposed primary threshold (pending NSE confirmation)", f"{100 * tr.short_1s.mean():.1f} % of tracks")
metric(S, "short_tracks_1s_pct", f"Short tracks (< {SHORT_TRACK_S:g} s)", 100 * tr.short_1s.mean(), "%", "")
metric(S, "short_tracks_1s_classified_pct", "Short tracks (< 1 s) among classified tracks",
       100 * cl.short_1s.mean(), "%", "excludes never-classified tracks")
metric(S, "short_tracks_3s_pct", "Short tracks (< 3 s)", 100 * tr.short_3s.mean(), "%", "sensitivity")
metric(S, "track_continuity_mean", "Track continuity (mean)", tr.continuity.mean(), "ratio",
       "observations / delivered frames between first and last observation")
it = interruptions(det, wf)
metric(S, "interruptions", "Track interruptions (same ID lost >= 3 frames then back)", len(it), "count",
       "disappear/reappear with the same ID = recovered")
metric(S, "interrupted_tracks", "Tracks with >= 1 interruption", int(it.track_id.nunique()), "count", "")
metric(S, "interruption_gap_median_s", "Interruption duration, median", float(it.gap_s.median()), "s", "")
ho = handovers(tr)
metric(S, "handover_candidates", f"Apparent ID switches / fragmentations (<= {HANDOVER_MAX_S:g} s, "
       f"<= {HANDOVER_MAX_M:g} m)", len(ho), "count",
       "a track ends and a different ID of a compatible class starts close to its predicted position",
       "upper bound: in dense pedestrian groups a different person can start nearby")
metric(S, "handover_candidates_pct", "Tracks ending in an apparent ID switch", 100 * len(ho) / len(tr), "%", "")
metric(S, "ids_per_object_stitched", "Raw IDs per stitched object", len(tr) / (len(tr) - len(ho)), "ratio",
       "IDs / (IDs - handovers); 1.0 = no fragmentation")
sens = []
for s_ in (1.0, 2.0, 3.0):
    for m_ in (1.5, 3.0, 5.0):
        n = len(handovers(tr, s_, m_))
        sens.append({"max_gap_s": s_, "max_dist_m": m_, "handover_candidates": n,
                     "pct_tracks": round(100 * n / len(tr), 2),
                     "ids_per_object": round(len(tr) / (len(tr) - n), 3)})
pd.DataFrame(sens).to_csv(os.path.join(TAB, "handover_sensitivity.csv"), index=False)
tight = len(handovers(tr, 1.0, 1.5))
metric(S, "handover_candidates_strict", "Apparent ID switches, strict (<= 1 s, <= 1.5 m)", tight, "count",
       "sensitivity")

# =================================================================== 8 (prep). geometry
CELL = 2.0
gx = np.floor((det.x - (-70)) / CELL).astype(int)
gy = np.floor((det.y - (-70)) / CELL).astype(int)
NG = int(140 / CELL)
H = np.zeros((NG, NG), int)
np.add.at(H, (gy.clip(0, NG - 1), gx.clip(0, NG - 1)), 1)
mask = ndimage.binary_fill_holes(ndimage.binary_closing(H >= 20, iterations=1))
edge_dist = ndimage.distance_transform_edt(mask) * CELL  # metres to nearest outside cell
metric("8. Robustness", "area_covered_m2", "Area with regular detections", float(mask.sum() * CELL ** 2), "m2",
       "2 m cells with >= 20 detections, closed/hole-filled")
rng_s = np.hypot(det.x - SENSOR_XY[0], det.y - SENSOR_XY[1])
metric("8. Robustness", "range_p95_m", "Detection range from sensor, 95th percentile",
       float(np.percentile(rng_s, 95)), "m", "horizontal distance to sensor position")


def cell_edge(x, y):
    """Look up each position's distance to the boundary of the regular-detection area."""
    ix = np.clip(((np.asarray(x) + 70) / CELL).astype(int), 0, NG - 1)
    iy = np.clip(((np.asarray(y) + 70) / CELL).astype(int), 0, NG - 1)
    return edge_dist[iy, ix]


# occlusion test: is the sensor->object line of sight blocked by another object's box?
det_by_t = {t: g for t, g in det.groupby("t_ns")}


def occluder(t_ns, x, y, tid):
    """Identify a vehicle whose oriented bounding box intersects the sensor-to-object sight line.

    The target track is excluded; the vehicle covering the most sampled sight-line points is returned.
    Returns None when no qualifying vehicle is found.
    """
    g = det_by_t.get(t_ns)
    if g is None:
        return None
    g = g[(g.track_id != tid) & (g.group == "Vehicle")]
    if g.empty:
        return None
    sx, sy = SENSOR_XY
    L_ = np.hypot(x - sx, y - sy)
    u = np.linspace(0.05, 0.95, 40)
    px, py = sx + u * (x - sx), sy + u * (y - sy)
    hits = []
    for _, o in g.iterrows():
        if np.hypot(o.x - sx, o.y - sy) > L_:
            continue
        c, s = np.cos(-o.yaw), np.sin(-o.yaw)
        dx, dy = px - o.x, py - o.y
        lx, ly = dx * c - dy * s, dx * s + dy * c
        inside = (np.abs(lx) < o.L / 2) & (np.abs(ly) < o.W / 2)  # no margin
        if inside.any():
            hits.append((-inside.sum(), f"{o.cls} {int(o.track_id)}"))  # most samples inside = main occluder
    return min(hits)[1] if hits else None


def neighbour(t_ns, x, y, tid, r=1.0):
    """Return the nearest other detection within radius ``r`` at the specified timestamp.

    The target track is excluded. Returns None if no other object is within the radius.
    """
    g = det_by_t.get(t_ns)
    if g is None:
        return None
    g = g[g.track_id != tid]
    dd_ = np.hypot(g.x - x, g.y - y)
    return None if (dd_ > r).all() else f"{g.cls.values[dd_.argmin()]} {int(g.track_id.values[dd_.argmin()])}"


# ============================================================= 7. position quality
S = "7. Position"
st = steps(det, wf)
metric(S, "units", "Coordinate units", "metres", "-",
       "confirmed: box sizes (car ~4.4 x 1.9 m, pedestrian ~0.7 x 0.7 x 1.7 m), sensor_to_world translation,"
       " velocity consistent with displacement")
metric(S, "coord_system", "Coordinate system", "Ouster 'world' frame, 3D (x, y, z up)", "-",
       "same frame for object list, labels and raw PCD; different from NSE frame (not checked here)")
metric(S, "position_steps", "Consecutive position steps evaluated", len(st), "count",
       "same ID, consecutive delivered frames, dt <= 0.25 s")
mv = st[st.v_rep_mean > MOVING_MS]
metric(S, "velocity_ratio_median", "Implied / reported speed (moving), median",
       float(np.median(mv.v_implied / mv.v_rep_mean)), "ratio", "1.0 = position change matches velocity")
metric(S, "residual_median_m", "Position step vs. reported velocity, median residual (moving)",
       float(mv.residual_m.median()), "m", "|displacement - mean velocity * dt|")
metric(S, "residual_p99_m", "Position step vs. reported velocity, 99th pct residual (moving)",
       float(mv.residual_m.quantile(.99)), "m", "")
jump = st.residual_m > 1.0
metric(S, "position_jumps_1m", "Position jumps (> 1 m off the reported motion in one step)",
       int(jump.sum()), "count", "", f"{100 * jump.mean():.3f} % of steps")
metric(S, "position_jumps_1m_pct", "Position jumps (> 1 m)", 100 * jump.mean(), "% of steps", "")
big = st.step_m > 3.0
metric(S, "position_jumps_3m", "Steps > 3 m between consecutive frames", int(big.sum()), "count", "")
over = st.v_implied > st.max_speed
metric(S, "implied_speed_outliers", "Implied speed above class maximum", int(over.sum()), "count",
       "ped 4, cyclist 12, vehicle/unknown 25 m/s", f"{100 * over.mean():.3f} % of steps")
mvf = st[(st.v_rep_mean > MOVING_MS) & (st.group != "Unknown")]
flip = mvf.dyaw_deg > 150
metric(S, "heading_flips", "Sudden heading flips > 150 deg (moving, classified)", int(flip.sum()), "count",
       "", f"{100 * flip.mean():.3f} % of moving steps")
metric(S, "heading_change_median_deg", "Heading change per step (moving), median",
       float(mvf.dyaw_deg.median()), "deg", "")
# stopped jitter: Car segments with speed < 0.2 for >= 3 s
cars = det[(det.cls == "Car")].sort_values(["track_id", "t_ns"])
cars = cars.assign(stop=cars.speed < STOPPED_MS)
cars["seg"] = (cars.stop != cars.groupby("track_id").stop.shift()).cumsum()
seg = cars[cars.stop].groupby(["track_id", "seg"]).agg(n=("x", "size"), dur=("t", lambda s: s.max() - s.min()),
                                                       sx=("x", "std"), sy=("y", "std"))
seg = seg[seg.dur >= 3]
jit = np.hypot(seg.sx, seg.sy)
metric(S, "stopped_car_jitter_median_m", "Position noise of stopped cars (median std)", float(jit.median()),
       "m", f"{len(seg)} stopped segments >= 3 s, speed < 0.2 m/s")
cv = det[det.cls == "Car"].groupby("track_id").L.agg(lambda s: s.std() / s.mean() if len(s) >= 20 else np.nan)
metric(S, "car_length_cv_median", "Car box length variation within track (median CV)", float(cv.median()),
       "ratio", "tracks with >= 20 observations")
metric(S, "position_accuracy", "Absolute position error", "N/A", "-",
       "no reference positions (RTK/ground truth) available")
pj = st[jump | over | big].copy()
pj.insert(0, "time", [fmt_ts(t) for t in pj.t_ns])
pj = pj.sort_values("residual_m", ascending=False)
pj[["time", "track_id", "cls", "x", "y", "dt", "step_m", "v_implied", "speed", "residual_m", "dyaw_deg"]].round(3) \
    .to_csv(os.path.join(TAB, "position_outliers.csv"), index=False)

# ==================================================================== 8. robustness
S = "8. Robustness"
ends = tr[~tr.censored_end].copy()
ho_old = set(ho.old_id)
ends["edge_m"] = cell_edge(ends.x1, ends.y1)
cat, occ_by, nb_by = [], [], []
for tid, e in ends.iterrows():
    o = occluder(int(e.last_ns), e.x1, e.y1, tid)
    n = neighbour(int(e.last_ns), e.x1, e.y1, tid)
    occ_by.append(o)
    nb_by.append(n)
    if e.edge_m <= 4.0:
        cat.append("scene edge")
    elif tid in ho_old:
        cat.append("ID switch / fragmentation")
    elif o:
        cat.append("occluded, no recovery")
    elif n:
        cat.append("overlap with other object")
    else:
        cat.append("interior, unexplained")
ends["end_type"] = cat
ends["occluder"] = occ_by
ends["neighbour"] = nb_by
et = ends.end_type.value_counts()
for k, v in et.items():
    metric(S, "track_end_" + k.split(",")[0].split(" /")[0].replace(" ", "_"), f"Track ends: {k}", int(v), "count",
           "non-censored track ends, first matching rule: edge <= 4 m > ID switch > occluded > overlap",
           f"{100 * v / len(ends):.1f} % of ends")
ends_out = ends.reset_index()[["track_id", "cls_main", "last_ns", "x1", "y1", "duration_s", "edge_m",
                               "end_type", "occluder", "neighbour"]]
ends_out.insert(2, "end_time", [fmt_ts(t) for t in ends_out.last_ns])
ends_out.drop(columns="last_ns").round(2).to_csv(os.path.join(TAB, "track_ends.csv"), index=False)

it["occluder"] = [occluder(int(r.lost_ns), r.x_lost, r.y_lost, r.track_id) for r in it.itertuples()]
it["edge_m"] = cell_edge(it.x_lost, it.y_lost)
metric(S, "interruptions_occluded_pct", "Interruptions with an occluding vehicle at loss time",
       100 * it.occluder.notna().mean(), "%", "line of sight sensor->object crosses another vehicle box",
       "these were recovered with the same ID")
itx = it.copy()
itx.insert(1, "lost", [fmt_ts(t) for t in itx.lost_ns])
itx.insert(2, "back", [fmt_ts(t) for t in itx.back_ns])
itx.drop(columns=["lost_ns", "back_ns"]).round(3).to_csv(os.path.join(TAB, "interruptions.csv"), index=False)
hox = ho.copy()
hox.insert(0, "old_last", [fmt_ts(t) for t in hox.old_last_ns])
hox.insert(1, "new_first", [fmt_ts(t) for t in hox.new_first_ns])
hox.drop(columns=["old_last_ns", "new_first_ns", "score"]).round(3).to_csv(os.path.join(TAB, "handovers.csv"), index=False)

# density: 10-s bins
bins = (tsec(wf.t_ns.values) // 10).astype(int)
dens = pd.DataFrame({"objects_per_frame": wf.n_objects.values, "bin": bins}).groupby("bin").objects_per_frame.mean()
it_b = pd.Series((tsec(it.lost_ns) // 10).astype(int)).value_counts()
ho_b = pd.Series((tsec(ho.old_last_ns) // 10).astype(int)).value_counts()
obs_b = (det.t // 10).astype(int).value_counts()
db = pd.DataFrame({"objects_per_frame": dens, "observations": obs_b, "interruptions": it_b,
                   "id_switches": ho_b}).fillna(0)
db["density_level"] = pd.qcut(db.objects_per_frame, 3, labels=["low", "medium", "high"])
rb = db.groupby("density_level", observed=True).agg(bins=("objects_per_frame", "size"),
                                                    objects_per_frame=("objects_per_frame", "mean"),
                                                    observations=("observations", "sum"),
                                                    interruptions=("interruptions", "sum"),
                                                    id_switches=("id_switches", "sum"))
rb["interruptions_per_1000_obs"] = 1000 * rb.interruptions / rb.observations
rb["id_switches_per_1000_obs"] = 1000 * rb.id_switches / rb.observations
rb.round(3).to_csv(os.path.join(TAB, "robustness_density.csv"))
for lvl in ["low", "high"]:
    metric(S, f"id_switch_rate_{lvl}_density", f"ID switches per 1000 observations, {lvl}-density periods",
           float(rb.loc[lvl, "id_switches_per_1000_obs"]), "per 1000 obs",
           "10-s bins split into terciles by mean objects per frame")
# by range band
det["range_m"] = rng_s
bands = pd.cut(det.range_m, [0, 15, 30, 45, 60, 200], labels=["0-15", "15-30", "30-45", "45-60", "60+"])
tr["range_m"] = np.hypot(tr.x0 - SENSOR_XY[0], tr.y0 - SENSOR_XY[1])
tb = pd.cut(tr.range_m, [0, 15, 30, 45, 60, 200], labels=["0-15", "15-30", "30-45", "45-60", "60+"])
rr = pd.DataFrame({"detections": det.groupby(bands, observed=True).size(),
                   "pct_unknown_label": det.groupby(bands, observed=True).cls.agg(
                       lambda s: 100 * s.isin(UNKNOWN_LABELS).mean()),
                   "tracks_starting": tr.groupby(tb, observed=True).size(),
                   "pct_short_1s": tr.groupby(tb, observed=True).short_1s.mean() * 100})
rr.index.name = "range_band_m"
rr.round(2).to_csv(os.path.join(TAB, "robustness_range.csv"))

# per-track table
tro = tr.reset_index()
tro.insert(1, "first_time", [fmt_ts(t) for t in tro.first_ns])
tro.insert(2, "last_time", [fmt_ts(t) for t in tro.last_ns])
tro.drop(columns=["first_ns", "last_ns", "first_fidx", "last_fidx", "vx0", "vy0", "vx1", "vy1"]).round(3) \
    .to_csv(os.path.join(TAB, "track_summary.csv"), index=False)
bycls = tr.groupby("cls_main").agg(tracks=("n_obs", "size"), duration_median_s=("duration_s", "median"),
                                    duration_mean_s=("duration_s", "mean"), obs_median=("n_obs", "median"),
                                    short_1s_pct=("short_1s", lambda s: 100 * s.mean()),
                                    short_3s_pct=("short_3s", lambda s: 100 * s.mean()),
                                    continuity_mean=("continuity", "mean"))
bycls.round(3).to_csv(os.path.join(TAB, "track_stats_by_class.csv"))

# =========================================================================== figures
# fig01 coverage timeline
fig, ax = plt.subplots(2, 1, figsize=(9, 4.2), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
sec = (tsec(wf.t_ns)).astype(int)
fps = pd.Series(1, index=sec).groupby(level=0).sum().reindex(range(600), fill_value=0)
ax[0].plot(fps.index / 60, fps.values, color=C["Pedestrian"], lw=1.2)
ax[0].axvspan(0, (first_ns - WIN_START_NS) / 60e9, color="#e34948", alpha=.12, lw=0)
ax[0].text(0.05, 10.6, "no data\n07:34:00-07:34:29", fontsize=7.5, color="#b0302f", va="bottom")
ax[0].set_ylabel("frames per second")
ax[0].set_ylim(0, 12)
ax[0].set_title("Ouster object list: delivered frames per second (10 Hz nominal)", loc="left")
gt = tsec(wf.t_ns.values[:-1][gap]) / 60
ax[1].eventplot([gt, tsec(rep.t_ns) / 60], colors=["#eb6834", "#6250d6"], lineoffsets=[1, 0],
                linelengths=0.8, linewidths=0.6)
ax[1].set_yticks([0, 1], ["repeated\ntimestamp", "missing\nframe"])
ax[1].set_xlabel("minutes after 07:34:00")
ax[1].grid(False)
ax[1].set_xlim(0, 10)
save(fig, "fig01_coverage_timeline.png")

# fig02 objects per frame by class over time (10-s means)
bin_ = (det.t // 10) * 10
pv = det.groupby([bin_, "disp"]).size().unstack(fill_value=0)
nfr = pd.Series(tsec(wf.t_ns) // 10 * 10).value_counts()
pv = pv.div(nfr, axis=0).reindex(columns=ORDER, fill_value=0)
fig, ax = plt.subplots(figsize=(9, 3.6))
ax.stackplot(pv.index / 60, pv.T.values, colors=[C[k] for k in ORDER], labels=ORDER, edgecolor="white", lw=0.3)
ax.set_xlim(0, 10)
ax.set_xlabel("minutes after 07:34:00")
ax.set_ylabel("objects per frame (10-s mean)")
ax.set_title("Detections over time by class", loc="left")
ax.legend(ncol=5, loc="upper left", bbox_to_anchor=(0, -0.18), fontsize=8)
save(fig, "fig02_detections_over_time.png")

# fig03 class distribution (detections and tracks)
dc = det.disp.value_counts().reindex(ORDER).fillna(0)
tcd = tr.cls_main.map(DISPLAY).fillna("Unknown").value_counts().reindex(ORDER).fillna(0)
fig, ax = plt.subplots(1, 2, figsize=(9, 2.8))
for a, s_, t_ in [(ax[0], dc, "Detections by class"), (ax[1], tcd, "Unique tracks by main class")]:
    a.barh(ORDER[::-1], s_.values[::-1], color=[C[k] for k in ORDER[::-1]], height=0.6)
    for i, v in enumerate(s_.values[::-1]):
        a.text(v, i, f" {int(v):,}  ({100 * v / s_.sum():.1f} %)", va="center", fontsize=8, color=INK)
    a.set_title(t_, loc="left")
    a.set_xlim(0, s_.max() * 1.45)
    a.grid(axis="y", visible=False)
fig.text(0, -0.04, "Large vehicle = Truck, Bus, tram, trailer, truck with trailer; Car includes car with trailer, "
         "VEHICLE; Unknown includes Filler. Original labels in tables/class_counts.csv.", fontsize=7, color=INK2)
save(fig, "fig03_class_distribution.png")

# fig04 track duration
fig, ax = plt.subplots(1, 2, figsize=(9, 3.2))
b = np.logspace(-1.3, np.log10(200), 40)
grp = tr.cls_main.map(DISPLAY).fillna("Unknown")
ax[0].hist([np.maximum(tr.duration_s[grp == k], 0.06) for k in ORDER], bins=b, stacked=True,
           color=[C[k] for k in ORDER], label=ORDER, edgecolor="white", lw=0.3)
ax[0].set_xscale("log")
ax[0].axvline(SHORT_TRACK_S, color=INK, lw=1, ls="--")
ax[0].text(SHORT_TRACK_S * 1.05, ax[0].get_ylim()[1] * 0.92, "1 s short-track\nthreshold (proposed)", fontsize=7)
ax[0].set_xlabel("track duration (s, log)")
ax[0].set_ylabel("tracks")
ax[0].set_title("Track duration", loc="left")
ax[0].legend(fontsize=7)
for k in ORDER:
    s_ = np.sort(tr.n_obs[grp == k])
    if len(s_):
        ax[1].plot(s_, 1 - np.arange(len(s_)) / len(s_), color=C[k], lw=2, label=k)
ax[1].set_xscale("log")
ax[1].set_xlabel("observations per track (log)")
ax[1].set_ylabel("share of tracks with at least x")
ax[1].set_title("Observations per track", loc="left")
save(fig, "fig04_track_duration.png")

# fig05 detection density map + track ends
ext = [-70, 70, -70, 70]
fig, ax = plt.subplots(1, 2, figsize=(10, 4.9))
im = ax[0].imshow(np.log10(np.maximum(H, 1)), origin="lower", extent=ext, cmap="Blues")
ax[0].contour(np.linspace(-69, 69, NG), np.linspace(-69, 69, NG), mask, levels=[0.5], colors=INK2, linewidths=0.7)
ax[0].plot(*SENSOR_XY, marker="^", color="#e34948", ms=8)
ax[0].set_title("Detection density (log10 per 2 m cell)", loc="left")
plt.colorbar(im, ax=ax[0], shrink=0.75)
ecol = {"scene edge": "#9a9893", "ID switch / fragmentation": "#eb6834", "occluded, no recovery": "#6250d6",
        "overlap with other object": "#eda100", "interior, unexplained": "#2a78d6"}
ax[1].imshow(mask, origin="lower", extent=ext, cmap="Greys", alpha=0.15)
for k, c_ in ecol.items():
    e = ends[ends.end_type == k]
    ax[1].scatter(e.x1, e.y1, s=4, color=c_, label=f"{k} ({len(e)})", alpha=0.7, lw=0)
ax[1].plot(*SENSOR_XY, marker="^", color="#e34948", ms=8)
ax[1].set_title("Where tracks end, by end type", loc="left")
ax[1].legend(fontsize=7, loc="lower left", markerscale=3)
for a in ax:
    a.set_xlabel("x (m, world)")
    a.set_ylabel("y (m, world)")
    a.set_aspect("equal")
    a.grid(False)
save(fig, "fig05_density_and_track_ends.png")

# fig06 position quality
fig, ax = plt.subplots(1, 3, figsize=(10, 3))
ax[0].hist(np.clip(mv.residual_m, 0, 2), bins=60, color=C["Pedestrian"])
ax[0].set_yscale("log")
ax[0].axvline(1.0, color=INK, ls="--", lw=1)
ax[0].set_xlabel("step residual vs reported velocity (m)")
ax[0].set_title("Position steps (moving)", loc="left")
smp = mv.sample(min(30000, len(mv)), random_state=0)
ax[1].scatter(smp.v_rep_mean, smp.v_implied, s=1, alpha=0.15, color=C["Car"])
ax[1].plot([0, 20], [0, 20], color=INK, lw=0.8)
ax[1].set_xlim(0, 20)
ax[1].set_ylim(0, 20)
ax[1].set_xlabel("reported speed (m/s)")
ax[1].set_ylabel("speed from displacement (m/s)")
ax[1].set_title("Velocity consistency", loc="left")
ax[2].hist(np.clip(jit * 100, 0, 30), bins=30, color=C["Car"])
ax[2].set_xlabel("position std while stopped (cm)")
ax[2].set_title("Stopped-car jitter", loc="left")
save(fig, "fig06_position_quality.png")

# fig07 class transitions heatmap (known labels)
lbl = [k for k in ["Unknown", "Pedestrian", "Cyclist", "Car", "Truck", "Bus", "trailer", "truck with trailer",
                   "tram", "car with trailer"] if k in tm.index or k in tm.columns]
tmr = tm.reindex(index=lbl, columns=lbl, fill_value=0)
fig, ax = plt.subplots(figsize=(6, 5))
ax.imshow(np.log10(tmr.values + 1), cmap="Blues")
for i in range(len(lbl)):
    for j in range(len(lbl)):
        v = tmr.values[i, j]
        if v:
            ax.text(j, i, int(v), ha="center", va="center", fontsize=7,
                    color="white" if v > 300 else INK)
ax.set_xticks(range(len(lbl)), lbl, rotation=45, ha="right")
ax.set_yticks(range(len(lbl)), lbl)
ax.set_xlabel("to class")
ax.set_ylabel("from class")
ax.set_title("Label changes inside tracks (events)", loc="left")
ax.grid(False)
save(fig, "fig07_class_transitions.png")

# fig08 robustness vs density
fig, ax = plt.subplots(1, 2, figsize=(9, 3))
x_ = np.arange(len(rb))
ax[0].bar(x_, rb.id_switches_per_1000_obs, color=C["Cyclist"], width=0.55)
ax[0].set_xticks(x_, [f"{i}\n({v:.0f} obj/frame)" for i, v in zip(rb.index, rb.objects_per_frame)])
ax[0].set_ylabel("per 1000 observations")
ax[0].set_title("Apparent ID switches vs traffic density", loc="left")
ax[1].bar(x_, rb.interruptions_per_1000_obs, color=C["Pedestrian"], width=0.55)
ax[1].set_xticks(x_, [f"{i}\n({v:.0f} obj/frame)" for i, v in zip(rb.index, rb.objects_per_frame)])
ax[1].set_title("Track interruptions vs traffic density", loc="left")
for a in ax:
    a.grid(axis="x", visible=False)
save(fig, "fig08_robustness_density.png")

# fig09 example trajectories: stable tracks + longest fragmentation chain
G = {r.old_id: r.new_id for r in ho.itertuples()}
best = []
for a in set(ho.old_id) - set(ho.new_id):
    cch = [a]
    while cch[-1] in G:
        cch.append(G[cch[-1]])
    if len(cch) > len(best) and tr.loc[cch, "group"].ne("Unknown").all():
        best = cch
fig, ax = plt.subplots(1, 3, figsize=(13, 4.6), gridspec_kw={"width_ratios": [1.15, 1, 1]})
a = ax[0]
a.imshow(mask, origin="lower", extent=ext, cmap="Greys", alpha=0.12)
for k, disp in [("Pedestrian", "Pedestrian"), ("Cyclist", "Cyclist"), ("Car", "Car"), ("Bus", "Large vehicle")]:
    top = tr[(tr.cls_main == k) & (tr.path_len > 20)].sort_values(["continuity", "duration_s"],
                                                                  ascending=False).head(2)
    for i, tid in enumerate(top.index):
        g = det[det.track_id == tid]
        a.plot(g.x, g.y, color=C[disp], lw=1.8, label=f"{k}" if i == 0 else None)
        a.annotate(str(tid), (g.x.iloc[-1], g.y.iloc[-1]), fontsize=6.5, color=INK2)
a.plot(*SENSOR_XY, marker="^", color="#e34948", ms=8)
if best:
    xs = det[det.track_id.isin(best)]
    a.add_patch(plt.Rectangle((xs.x.min() - 3, xs.y.min() - 3), xs.x.max() - xs.x.min() + 6,
                              xs.y.max() - xs.y.min() + 6, fill=False, ec=INK, lw=1, ls="--"))
a.legend(fontsize=7, loc="lower left", title="continuous single-ID tracks", title_fontsize=7)
a.text(0.99, 0.01, "dashed box = right panels", transform=a.transAxes, ha="right", fontsize=7, color=INK2)
a.set_title("Stable example trajectories", loc="left")
a.set_aspect("equal")
a.set_xlabel("x (m, world)")
a.set_ylabel("y (m, world)")
a.grid(False)
shades = ["#2a78d6", "#eb6834"]
# which other track is closest to the chain most of the time? (context: group walking together)
nb_ids, nb_d = [], []
for r in det[det.track_id.isin(best)].itertuples():
    o = det_by_t[r.t_ns]
    o = o[o.track_id != r.track_id]
    dd_ = np.hypot(o.x - r.x, o.y - r.y)
    nb_ids.append(o.track_id.values[dd_.argmin()])
    nb_d.append(dd_.min())
companion = int(pd.Series(nb_ids).mode()[0]) if best else None
if companion is not None:
    g = det[(det.track_id == companion)]
    t_lo, t_hi = tr.loc[best[0], "first_ns"], tr.loc[best[-1], "last_ns"]
    g = g[(g.t_ns >= t_lo - 2e9) & (g.t_ns <= t_hi + 2e9)]
    ax[1].plot(g.x, g.y, color="#9a9893", lw=5, alpha=0.5, zorder=0,
               label=f"neighbour {companion} ({tr.loc[companion, 'cls_main']}, one ID throughout)")
    ax[2].barh(-1, (g.t_ns.max() - g.t_ns.min()) / 1e9, left=tsec(g.t_ns.min()), color="#9a9893", height=0.6)
    ax[1].legend(fontsize=7, loc="lower right")
for i, tid in enumerate(best):
    g = det[det.track_id == tid]
    ax[1].plot(g.x, g.y, lw=2.4, color=shades[i % 2], solid_capstyle="round")
    ax[1].annotate(str(tid), (g.x.iloc[0], g.y.iloc[0]), fontsize=6.5, color=INK2,
                   xytext=(-4 if i % 2 else 4, 6 if i % 2 else -10), textcoords="offset points")
    ax[2].barh(i, g.t.max() - g.t.min() + 0.1, left=g.t.min(), color=shades[i % 2], height=0.6)
if best:
    ax[1].set_aspect("equal")
    ax[1].set_title(f"{len(best)} short IDs in a row, ~{np.median(nb_d):.1f} m beside {companion}", loc="left")
    ax[1].set_xlabel("x (m, world)")
    ax[1].set_ylabel("y (m, world)")
    ax[2].set_yticks(range(-1, len(best)), [f"{companion} (neighbour)"] + [str(b) for b in best])
    ax[2].invert_yaxis()
    t0_, t1_ = tr.loc[best[0], "first_ns"], tr.loc[best[-1], "last_ns"]
    ax[2].set_xlabel(f"seconds after 07:34:00 ({fmt_ts(t0_)}-{fmt_ts(t1_)})")
    ax[2].set_title("ID timeline: fragments vs stable neighbour", loc="left")
    ax[2].grid(axis="y", visible=False)
save(fig, "fig09_example_trajectories.png")
pd.DataFrame({"fragmentation_chain_ids": [" -> ".join(map(str, best))],
              "closest_other_track": [companion], "median_distance_to_it_m": [round(float(np.median(nb_d)), 2)],
              "start": [fmt_ts(tr.loc[best[0], "first_ns"])] if best else [None],
              "end": [fmt_ts(tr.loc[best[-1], "last_ns"])] if best else [None]}
             ).to_csv(os.path.join(TAB, "example_fragmentation_chain.csv"), index=False)

# ================================================================== write metrics
mt = pd.DataFrame(M)
mt.to_csv(os.path.join(TEAM, "metrics.csv"), index=False)
print(mt[["metric_id", "value", "unit"]].to_string())
print("ends", et.to_dict())
print(rb.round(2).to_string())
print(rr.round(1).to_string())
print("chain", best)
