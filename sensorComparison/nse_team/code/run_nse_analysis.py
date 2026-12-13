"""NewSense Engineering (NSE) analysis for the DS3a window 2026-10-29 07:34:00-07:44:00.

Same pipeline and definitions as the Ouster analysis
(ouster_arman_leuke/ouster_team/code/run_ouster_analysis.py, definitions in
ouster_arman_leuke/shared_protocol/metric_definitions.md), so the two metrics.csv files can be joined
on `metric_id`. NSE-specific handling (from the shared protocol):
  * Track key = (class_name, track_id): NSE numbers track IDs separately per class. Internally every
    (class, id) pair gets one integer key; all output tables show it as "Class:id" (e.g. Pedestrian:15280).
    Consequence: an NSE track cannot change class -> class-change metrics are reported as N/A.
  * NSE velocity and score come from the JSON object list (0 % missing) and are used exactly as for Ouster.
  * All metrics are computed in NSE's own frame (metres, sensor at the origin). The map figures (fig05, fig09)
    are drawn in the Ouster world frame (rigid transform R_NO, T_NO from render_overlay_nse.py) so they can be
    put next to the Ouster figures; this changes no metric.

Produces (in ../):  metrics.csv, data_dictionary.csv, comparison_matrix_nse_column.csv, tables/*.csv,
                    figures_and_clips/fig01-fig09*.png
Run:  /home/arman/Projects/Data29OctVRU/.venv/bin/python run_nse_analysis.py
Raw data is read-only (object lists are read straight from the zip).
"""
from __future__ import annotations

import glob
import os
import sys
import zipfile

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from scipy import ndimage  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
TEAM = os.path.dirname(HERE)
REPO = os.path.dirname(TEAM)
sys.path.insert(0, os.path.join(REPO, "ouster_arman_leuke", "ouster_team", "code"))
sys.path.insert(0, HERE)
from objectlist_lib import *  # noqa: E402,F403
from objectlist_lib import (LARGE, UNKNOWN_LABELS, class_changes, duplicates, fmt_ts,  # noqa: E402
                            handovers, interruptions, load_object_list, steps, track_table,
                            window_frames)
from render_overlay_nse import RAW_ZIPS, R_NO, T_NO, stamp_ns  # noqa: E402

SENSOR = "NewSense Engineering (NSE)"
TAB = os.path.join(TEAM, "tables")
FIG = os.path.join(TEAM, "figures_and_clips")
DATA = "/home/arman/Projects/Data29OctVRU/ssdData/K305_data_28_Oct_29_Oct"
OL_ZIP = f"{DATA}/K305/objectlist/k305_object_list_2026-10-29_aggregation_5min.zip"
OL_MEMBERS = ["k305_object_list_2026-10-29_07-30_to_07-34.json",
              "k305_object_list_2026-10-29_07-35_to_07-39.json",
              "k305_object_list_2026-10-29_07-40_to_07-44.json"]
OL_FILES = [f"{OL_ZIP}::{m}" for m in OL_MEMBERS]
SENSOR_XY = (0.0, 0.0)  # NSE frame: sensor at the origin
# N23 (video-reviewed by Arman): static objects (pole, sign) reported as pedestrians
N23_KEYS = [("Pedestrian", 15280), ("Pedestrian", 101947)]
os.makedirs(TAB, exist_ok=True)
os.makedirs(FIG, exist_ok=True)

# ---- chart style (same as Ouster) ---------------------------------------------------
INK, INK2, GRID = "#0b0b0b", "#52514e", "#e4e3df"
C = {"Pedestrian": "#2a78d6", "Cyclist": "#eb6834", "Car": "#1baf7a",
     "Large vehicle": "#eda100", "Unknown": "#9a9893"}
DISPLAY = {"Pedestrian": "Pedestrian", "Cyclist": "Cyclist", "Motorcycle": "Cyclist", "Car": "Car",
           "Van": "Car", "car with trailer": "Car", "VEHICLE": "Car", "Unknown": "Unknown", "Filler": "Unknown"}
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
    """Append one normalised metric record to the report collection.

    Args: section and mid identify the metric; name, value, unit, and definition
        describe it; note records any qualification or limitation.
    """
    if isinstance(value, (float, np.floating)):
        value = round(float(value), 3)
    M.append({"sensor": SENSOR, "section": section, "metric_id": mid, "metric": name,
              "value": value, "unit": unit, "definition": definition, "notes": note})


def mval(mid):
    """Return the value of the metric identified by its shared metric ID."""
    return next(m["value"] for m in M if m["metric_id"] == mid)


def tsec(ns):
    """Convert Unix-nanosecond timestamps to seconds relative to the analysis window."""
    return (np.asarray(ns) - WIN_START_NS) / 1e9


def save(fig, name):
    """Save a Matplotlib figure in the team output directory and close it."""
    fig.savefig(os.path.join(FIG, name), bbox_inches="tight", facecolor="white")
    plt.close(fig)


def to_ouster(x, y):
    """Transform NSE-frame x/y coordinates into the Ouster world frame for plotting.

    The rigid transform affects visualisation only; calculated metrics remain in
    the original NSE sensor coordinate frame.
    """
    xy = np.stack([np.asarray(x, float), np.asarray(y, float)], axis=-1) @ R_NO.T + T_NO
    return xy[..., 0], xy[..., 1]


# =============================================================================== load
L = load_object_list(OL_FILES)
det, frames = L.det, L.frames
wf = window_frames(frames)
# NSE track key = (class, track_id) -> one integer per pair; KEY maps it back to "Class:id"
det = det.rename(columns={"track_id": "nse_id"})
codes, uniq = pd.factorize(pd.MultiIndex.from_arrays([det.cls, det.nse_id]))
det["track_id"] = codes
KEY = {i: f"{c}:{int(n)}" for i, (c, n) in enumerate(uniq)}
NSEID = {i: int(n) for i, (c, n) in enumerate(uniq)}
UID = {(c, int(n)): i for i, (c, n) in enumerate(uniq)}
det["disp"] = det.cls.map(DISPLAY).fillna("Unknown")


def keys(s):
    """Map internal integer track keys to their readable ``Class:track_id`` labels."""
    return pd.Series(s).map(KEY).values


first_ns, last_ns = int(wf.t_ns.min()), int(wf.t_ns.max())
coverage_s = (last_ns - first_ns) / 1e9 + NOMINAL_DT  # last frame represents 0.1 s
covered_min = coverage_s / 60

# raw NSE scans (only the file names are read: name = scan time = object-list frame time)
raw_rows = []
for zp in RAW_ZIPS:
    with zipfile.ZipFile(zp) as z:
        raw_rows += [(zp, n, stamp_ns(n)) for n in z.namelist() if "/lidar/" in n and n.endswith(".pcd")]
raw = pd.DataFrame(raw_rows, columns=["zip", "pcd", "t_ns"]).sort_values("t_ns").drop_duplicates("t_ns")
raw_w = raw[(raw.t_ns >= WIN_START_NS) & (raw.t_ns < WIN_END_NS)]
render_log = pd.read_csv(os.path.join(TAB, "nse_render_frame_log.csv"))

# ================================================================= 1. identification
inv = L.file_info.copy()
inv["path"] = [OL_ZIP + " :: " + f for f in inv.file]
inv["kind"] = "object list (JSON inside zip)"
with zipfile.ZipFile(OL_ZIP) as z:
    inv["size_bytes"] = [z.getinfo(m).file_size for m in inv.file]
segs = []
for zp in RAW_ZIPS:
    r_ = raw[raw.zip == zp]
    if r_.empty or r_.t_ns.max() < WIN_START_NS or r_.t_ns.min() >= WIN_END_NS:
        continue
    segs.append({"file": os.path.basename(zp) + " (lidar/*.pcd, label/*.json, objects_counter/)", "path": zp,
                 "kind": "raw LiDAR segment (zip: PCD + per-scan labels)", "frame_entries": len(r_),
                 "first_timestamp_local": fmt_ts(r_.t_ns.min()), "last_timestamp_local": fmt_ts(r_.t_ns.max()),
                 "size_bytes": os.path.getsize(zp), "intersection_id": "k305", "topic": "NewSense raw LiDAR"})
inv = pd.concat([inv, pd.DataFrame(segs)], ignore_index=True)
inv.to_csv(os.path.join(TAB, "file_inventory.csv"), index=False)

ident = [
    ("sensor", "NewSense Engineering (NSE) LiDAR perception, intersection K305"),
    ("object list archive", OL_ZIP),
    ("object list files (zip members)", "; ".join(OL_MEMBERS)),
    ("raw LiDAR folder", os.path.dirname(RAW_ZIPS[0])),
    ("raw LiDAR segments in window", "; ".join(os.path.basename(s["path"]) for s in segs)),
    ("date", "2026-10-29"),
    ("requested window", "07:34:00.000-07:44:00.000 local (CET, UTC+01:00), 600 s"),
    ("actual first object-list frame in window", fmt_ts(first_ns)),
    ("actual last object-list frame in window", fmt_ts(last_ns)),
    ("actual coverage in window (s)", round(coverage_s, 2)),
    ("missing at start of window (s)", round((first_ns - WIN_START_NS) / 1e9, 2)),
    ("missing at end of window (s)", round(max(0, (WIN_END_NS - last_ns) / 1e9 - NOMINAL_DT), 2)),
    ("formats", "object list: JSON (5-min aggregation, inside a daily zip); raw: binary PCD v0.7 (x,y,z float32) "
                "+ per-scan label JSON, one zip per 2 min"),
    ("timestamp format", "frame_timestamp{seconds,nanosec} = Unix epoch (UTC); timestamp_local = ISO 8601 "
                         "with +01:00 offset; raw PCD file name = epoch seconds.nanoseconds of the scan"),
    ("clock vs Ouster", "NSE = Ouster - 0.08 s (moving-object matching, tables/nse_vs_ouster_clock_lag.csv)"),
    ("coordinate frame", "NSE's own frame, metres, sensor at the origin (x, y), z up. NSE -> Ouster world: "
                         "rotation ~171 deg, shift (-18.16, 4.55) m (render_overlay_nse.py R_NO, T_NO)"),
    ("track identity", "track_id is numbered per class; track key = (class_name, track_id)"),
    ("metadata", "intersection_id=k305, topic=object_list, aggregation_minutes=5"),
]
pd.DataFrame(ident, columns=["item", "value"]).to_csv(os.path.join(TAB, "dataset_identification.csv"), index=False)

# ==================================================================== 3. data quality
S = "3. Data quality"
fw = frames[(frames.t_ns >= WIN_START_NS) & (frames.t_ns < WIN_END_NS)]
metric(S, "files_objectlist", "Object-list files covering the window", len(OL_FILES), "count",
       "JSON files whose frames fall in 07:34-07:44", "members of the daily object-list zip")
metric(S, "files_raw_pcd", "Raw PCD frames in window", len(raw_w), "count",
       "raw scans with scan time in window", "scan time = PCD file name")
metric(S, "coverage_s", "Actual time coverage", coverage_s, "s",
       "last - first delivered object-list frame in window + 0.1 s")
metric(S, "coverage_pct", "Coverage of the 600-s window", 100 * coverage_s / WIN_SECONDS, "%",
       "coverage_s / 600")
metric(S, "missing_start_s", "Missing at window start", (first_ns - WIN_START_NS) / 1e9, "s",
       "first frame - 07:34:00")
metric(S, "frame_entries", "Object-list frame entries in window (incl. repeats)", len(fw), "count", "")
metric(S, "frames_unique", "Unique delivered frames (unique timestamps)", len(wf), "count",
       "first copy kept for repeated timestamps")
metric(S, "repeated_frames", "Repeated frame timestamps", int(fw.repeat_copy.sum()), "count",
       "same frame_timestamp delivered twice")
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
nulls = int(det[["nse_id", "cls", "score", "x", "y", "z", "yaw", "L", "W", "H", "vx", "vy"]].isna().sum().sum())
metric(S, "null_values", "Null/missing field values", nulls, "count", "over all observations and fields",
       "velocity and score present in the JSON (the older NSE CSV export had them empty)")
inval = int((~np.isfinite(det[["x", "y", "z"]]).all(axis=1)).sum() + ((det.L <= 0) | (det.W <= 0) | (det.H <= 0)).sum()
            + ((det.score < 0) | (det.score > 1)).sum())
metric(S, "invalid_values", "Invalid values (non-finite xyz, size <= 0, score outside 0-1)", inval, "count", "")
dup_id = int(det.duplicated(["t_ns", "track_id"]).sum())
metric(S, "same_id_twice_in_frame", "Same track_id twice in one frame", dup_id, "count", "",
       "track key = (class, track_id)")
raw_dup = int(det.duplicated(["t_ns", "nse_id"]).sum())
shared_ids = det.groupby("nse_id").cls.nunique()
metric(S, "nse_raw_id_shared_across_classes", "Raw NSE track_id values used by more than one class",
       int((shared_ids > 1).sum()), "count", "NSE-specific: track_id alone is not unique",
       f"{raw_dup} observations share a raw track_id with another class in the same frame; "
       "reason for the (class, track_id) key")
metric(S, "parse_errors", "Parsing errors", len(L.parse_errors), "count", "")
metric(S, "timestamp_order_violations", "Frames out of time order (file order)",
       int((np.diff(fw.t_ns.values) < 0).sum()), "count", "timestamp decreases from one entry to the next")
loc_ns = pd.to_datetime(fw.timestamp_local).map(lambda d: int(d.timestamp() * 1e6) * 1000)
metric(S, "timestamp_local_mismatch", "timestamp_local disagrees with frame_timestamp (> 1 ms)",
       int((np.abs(loc_ns.values - fw.t_ns.values) > 1e6).sum()), "count", "")
rdt = np.diff(raw_w.t_ns.values) / 1e9
metric(S, "raw_lost_lidar_frames", "Lost raw LiDAR scans", int(np.round(rdt[rdt > GAP_FACTOR * NOMINAL_DT]
                                                                       / NOMINAL_DT - 1).sum()), "count",
       "missing scans from PCD time gaps > 150 ms",
       "NSE has no sensor_frame_id; Ouster value uses frame-id jumps (same meaning, different source)")
ol_t = wf.t_ns.values
pos = np.clip(np.searchsorted(ol_t, raw_w.t_ns.values), 1, len(ol_t) - 1)
near = np.minimum(np.abs(raw_w.t_ns.values - ol_t[pos - 1]), np.abs(raw_w.t_ns.values - ol_t[pos])) / 1e6
metric(S, "raw_frames_without_own_objectlist", "Raw scans without their own object-list frame",
       int((near > 50).sum()), "count", "no object-list frame within 50 ms of the scan time")
metric(S, "raw_nan_points", "Non-finite points in raw PCD (frames rendered)", int(render_log.nan_points.sum()),
       "count", "checked while rendering the overlay")
metric(S, "raw_points_median", "Points per raw scan (median)", float(render_log.points.median()), "count",
       "from the overlay render log (6000 scans)")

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
n23_uid = [UID[k] for k in N23_KEYS]
n23_obs = int(det.track_id.isin(n23_uid).sum())
for k, v in cc.items():
    note = f"{100 * v / len(det):.2f} % of detections"
    if k == "Pedestrian":
        note += (f"; includes {n23_obs} observations ({100 * n23_obs / v:.1f} %) of two static objects "
                 "(pole, sign; evidence N23)")
    metric(S, f"detections_{k.replace(' ', '_')}", f"Detections: {k}", int(v), "count",
           "original NSE label", note)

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
        hh = h[h.set_index(["id_a", "id_b"]).index.isin(p.set_index(["id_a", "id_b"]).index)] if len(p) else h.iloc[:0]
        metric(S, "dup_frames_pct", f"Frames containing a suspected duplicate (< {thr} m)",
               100 * hh.t_ns.nunique() / len(wf), "%", "")
dups = pd.concat(dup_rows)
if len(dups):
    dups["id_a"], dups["id_b"] = keys(dups.id_a), keys(dups.id_b)
    dups.insert(0, "first", [fmt_ts(t) for t in dups.first_ns])
    dups.insert(1, "last", [fmt_ts(t) for t in dups.last_ns])
    dups = dups.drop(columns=["first_ns", "last_ns"])
dups.round(3).to_csv(os.path.join(TAB, "duplicate_pairs.csv"), index=False)

# ============================================================== 5. classification
S = "5. Classification"
tr = trk_all
ch = class_changes(det)
NA_CLS = ("not comparable: NSE numbers track IDs per class, so a (class, track_id) track cannot change class "
          f"(0 by construction; computed value {len(ch)})")
metric(S, "label_change_events", "Label changes inside tracks (all)", "N/A", "-",
       "consecutive observations of one ID with different class_name", NA_CLS)
metric(S, "first_classification_events", "Unknown -> known changes (initial classification)", "N/A", "-",
       "", "NSE has no Unknown start phase (no Unknown label in the window)")
metric(S, "known_class_change_events", "Changes between two known classes", "N/A", "-",
       "excludes Unknown/Filler on either side", NA_CLS)
metric(S, "tracks_with_known_change_events", "Tracks with >= 1 known->known change event", "N/A", "-", "", NA_CLS)
metric(S, "tracks_known_class_change", "Tracks with >= 2 known classes", "N/A", "-", "", NA_CLS)
metric(S, "tracks_known_class_change_pct", "Tracks with >= 2 known classes (share of classified tracks)", "N/A",
       "-", "denominator = tracks that ever had a known label", NA_CLS)
never = tr.n_known_labels == 0
metric(S, "tracks_never_classified", "Tracks never classified (Unknown/Filler only)", int(never.sum()), "count",
       "", "NSE emits no Unknown/Filler label in this window")
metric(S, "classification_delay_median_s", "Time from track start to first known label (median)", "N/A", "-",
       "tracks that were classified", "not comparable: every NSE track carries a class from its first observation")
metric(S, "tracks_flickering", "Tracks with >= 3 label changes", "N/A", "-", "", NA_CLS)
metric(S, "ground_truth", "Classification accuracy", "N/A", "-",
       "no labelled ground truth available", "only plausibility/consistency can be assessed")
spd = det[det.speed > 0.3].groupby("cls").speed.median()
for k in ["Pedestrian", "Cyclist", "Car"]:
    metric(S, f"median_speed_moving_{k}", f"Median reported speed when moving (> 0.3 m/s): {k}",
           float(spd.get(k, np.nan)), "m/s", "plausibility check (walking ~1.3 m/s)")
if len(ch):
    pd.crosstab(ch.from_cls, ch.to_cls).to_csv(os.path.join(TAB, "class_transition_matrix.csv"))
else:
    pd.DataFrame({"note": ["no label changes: NSE track key (class, track_id) cannot change class"]}) \
        .to_csv(os.path.join(TAB, "class_transition_matrix.csv"), index=False)
che = ch.copy()
che["track_id"] = keys(che.track_id)
che.insert(1, "time", [fmt_ts(t) for t in che.t_ns])
che.drop(columns="t_ns").to_csv(os.path.join(TAB, "class_changes.csv"), index=False)
# NSE-specific: raw ID ranges per class (why the key is (class, track_id))
idr = det.groupby("cls").nse_id.agg(["min", "max", "nunique"]).rename(
    columns={"min": "track_id_min", "max": "track_id_max", "nunique": "tracks"}).sort_values("track_id_min")
idr.to_csv(os.path.join(TAB, "nse_track_id_ranges_by_class.csv"))

# ===================================================================== 6. tracking
S = "6. Tracking"
metric(S, "unique_tracks", "Unique track IDs", len(tr), "count", "IDs observed in window",
       f"track key = (class, track_id); {det.nse_id.nunique()} distinct raw track_id values")
for k, v in tr.cls_main.value_counts().items():
    metric(S, f"tracks_{k.replace(' ', '_')}", f"Unique tracks: {k}", int(v), "count",
           "main class = most frequent known label of the track",
           "includes 2 static objects (N23)" if k == "Pedestrian" else "")
d = tr.duration_s
metric(S, "track_duration_mean_s", "Track duration, mean", d.mean(), "s", "last - first observation")
metric(S, "track_duration_median_s", "Track duration, median", d.median(), "s", "")
metric(S, "track_duration_p90_s", "Track duration, 90th percentile", d.quantile(.9), "s", "")
metric(S, "track_duration_max_s", "Track duration, max", d.max(), "s", "",
       "set by static Pedestrian 15280 (a pole, N23)")
metric(S, "track_duration_max_excl_N23_s", "Track duration, max (without the two N23 static objects)",
       d.drop(n23_uid).max(), "s", "NSE-specific sensitivity", "N23 = pole and sign reported as pedestrians")
cl = tr[tr.n_known_labels > 0]
metric(S, "track_duration_median_classified_s", "Track duration, median (classified tracks)",
       cl.duration_s.median(), "s", "excludes never-classified tracks", "all NSE tracks are classified")
metric(S, "obs_per_track_median", "Observations per track, median", tr.n_obs.median(), "count", "")
metric(S, "obs_per_track_mean", "Observations per track, mean", tr.n_obs.mean(), "count", "")
metric(S, "short_tracks_1s", f"Short tracks (< {SHORT_TRACK_S:g} s)", int(tr.short_1s.sum()), "count",
       "agreed primary threshold", f"{100 * tr.short_1s.mean():.1f} % of tracks")
metric(S, "short_tracks_1s_pct", f"Short tracks (< {SHORT_TRACK_S:g} s)", 100 * tr.short_1s.mean(), "%", "")
metric(S, "short_tracks_1s_classified_pct", "Short tracks (< 1 s) among classified tracks",
       100 * cl.short_1s.mean(), "%", "excludes never-classified tracks",
       "primary cross-sensor value; all NSE tracks are classified")
metric(S, "short_tracks_3s_pct", "Short tracks (< 3 s)", 100 * tr.short_3s.mean(), "%", "sensitivity")
metric(S, "short_tracks_3s_classified_pct", "Short tracks (< 3 s) among classified tracks",
       100 * cl.short_3s.mean(), "%", "sensitivity, classified tracks only")
lt10 = tr.n_obs < 10
metric(S, "nse_tracks_lt10_obs", "Tracks with < 10 observations (NSE-specific)", int(lt10.sum()), "count",
       "descriptive", f"{int((lt10 & (tr.censored_start | tr.censored_end)).sum())} of them touch the window start/end; "
       "NSE practically never outputs a track shorter than ~10 frames")
short_floor = int((tr.short_1s & tr.n_obs.between(10, 11)).sum())
metric(S, "nse_short_1s_at_10_11_obs", "Short tracks (< 1 s) with exactly 10-11 observations (NSE-specific)",
       short_floor, "count", "descriptive",
       f"{short_floor} of {int(tr.short_1s.sum())} short tracks sit at NSE's ~10-frame floor (0.9-1.0 s); "
       "11-observation tracks fall under 1.0 s only through timestamp jitter, so read < 3 s too")
metric(S, "track_continuity_mean", "Track continuity (mean)", tr.continuity.mean(), "ratio",
       "observations / delivered frames between first and last observation")
it = interruptions(det, wf)
if it.empty:
    it = pd.DataFrame(columns=["track_id", "cls", "lost_ns", "back_ns", "gap_s", "missing_frames",
                               "x_lost", "y_lost", "x_back", "y_back", "jump_m"])
metric(S, "interruptions", "Track interruptions (same ID lost >= 3 frames then back)", len(it), "count",
       "disappear/reappear with the same ID = recovered")
metric(S, "interrupted_tracks", "Tracks with >= 1 interruption", int(it.track_id.nunique()), "count", "")
metric(S, "interruption_gap_median_s", "Interruption duration, median",
       float(it.gap_s.median()) if len(it) else "N/A", "s" if len(it) else "-", "",
       "" if len(it) else "no interruptions: NSE never re-uses an ID after a gap of >= 3 frames")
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
# NSE-specific: cross-class handovers (class change that shows up as a new ID). Same rule, any classes.
_tr_any = tr.assign(group="Unknown")  # "Unknown" group = compatible with everything in handovers()
ho_any = handovers(_tr_any)
xcls = ho_any[ho_any.old_cls.map(GROUP) != ho_any.new_cls.map(GROUP)]
metric(S, "nse_cross_group_handovers", "Handover candidates between different class groups (NSE-specific)",
       len(xcls), "count", "same <= 2 s / <= 3 m rule, but without the class-compatibility condition; "
       "pairs whose classes are in different groups",
       "descriptive only, not in the shared definitions: a class change in NSE can only appear as a new ID")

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
       "2 m cells with >= 20 detections, closed/hole-filled", "grid in NSE's own frame")
rng_s = np.hypot(det.x - SENSOR_XY[0], det.y - SENSOR_XY[1])
metric("8. Robustness", "range_p95_m", "Detection range from sensor, 95th percentile",
       float(np.percentile(rng_s, 95)), "m", "horizontal distance to sensor position", "sensor at NSE origin")


def cell_edge(x, y):
    """Return the precomputed distance, in metres, to the edge of the detection area."""
    ix = np.clip(((np.asarray(x, float) + 70) / CELL).astype(int), 0, NG - 1)
    iy = np.clip(((np.asarray(y, float) + 70) / CELL).astype(int), 0, NG - 1)
    return edge_dist[iy, ix]


det_by_t = {t: g for t, g in det.groupby("t_ns")}


def occluder(t_ns, x, y, tid):
    """Identify a nearer vehicle box intersecting the sensor-to-track line of sight.

    Returns the class and raw NSE ID of the first qualifying occluding vehicle,
    or ``None`` when no such vehicle is found in that timestamped frame.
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
            hits.append((-inside.sum(), f"{o.cls} {int(o.nse_id)}"))
    return min(hits)[1] if hits else None


def neighbour(t_ns, x, y, tid, r=1.0):
    """Return the nearest other detection within radius ``r`` metres, if present."""
    g = det_by_t.get(t_ns)
    if g is None:
        return None
    g = g[g.track_id != tid]
    dd_ = np.hypot(g.x - x, g.y - y)
    return None if (dd_ > r).all() else f"{g.cls.values[dd_.argmin()]} {int(g.nse_id.values[dd_.argmin()])}"


# ============================================================= 7. position quality
S = "7. Position"
st = steps(det, wf)
_bc = det[det.cls == "Car"][["L", "W"]].median()
_bp = det[det.cls == "Pedestrian"][["L", "W", "H"]].median()
metric(S, "units", "Coordinate units", "metres", "-",
       f"confirmed: box sizes (car {_bc.L:.2f} x {_bc.W:.2f} m, pedestrian {_bp.L:.2f} x {_bp.W:.2f} x {_bp.H:.2f} m), "
       "rigid fit to the Ouster frame "
       "(median 0.18 m, nse_vs_ouster_clock_lag.csv), velocity consistent with displacement")
metric(S, "coord_system", "Coordinate system", "NSE sensor frame, 3D (x, y, z up), sensor at origin", "-",
       "different from the Ouster frame: NSE -> Ouster rotation ~171 deg, shift (-18.16, 4.55) m")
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
metric(S, "position_jumps_3m", "Steps > 3 m between consecutive frames", int(big.sum()), "count", "",
       f"{100 * big.mean():.3f} % of steps")
over = st.v_implied > st.max_speed
metric(S, "implied_speed_outliers", "Implied speed above class maximum", int(over.sum()), "count",
       "ped 4, cyclist 12, vehicle/unknown 25 m/s", f"{100 * over.mean():.3f} % of steps")
mvf = st[(st.v_rep_mean > MOVING_MS) & (st.group != "Unknown")]
flip = mvf.dyaw_deg > 150
metric(S, "heading_flips", "Sudden heading flips > 150 deg (moving, classified)", int(flip.sum()), "count",
       "", f"{100 * flip.mean():.3f} % of moving steps")
metric(S, "heading_change_median_deg", "Heading change per step (moving), median",
       float(mvf.dyaw_deg.median()), "deg", "")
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
pj["track_id"] = keys(pj.track_id)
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
ends_out["track_id"] = keys(ends_out.track_id)
ends_out.insert(2, "end_time", [fmt_ts(t) for t in ends_out.last_ns])
ends_out.drop(columns="last_ns").round(2).to_csv(os.path.join(TAB, "track_ends.csv"), index=False)

it["occluder"] = [occluder(int(r.lost_ns), r.x_lost, r.y_lost, r.track_id) for r in it.itertuples()]
it["edge_m"] = cell_edge(it.x_lost, it.y_lost) if len(it) else []
metric(S, "interruptions_occluded_pct", "Interruptions with an occluding vehicle at loss time",
       100 * it.occluder.notna().mean() if len(it) else "N/A", "%" if len(it) else "-",
       "line of sight sensor->object crosses another vehicle box",
       "these were recovered with the same ID" if len(it) else "no interruptions (see 6. Tracking)")
itx = it.copy()
itx["track_id"] = keys(itx.track_id) if len(itx) else []
itx.insert(1, "lost", [fmt_ts(t) for t in itx.lost_ns])
itx.insert(2, "back", [fmt_ts(t) for t in itx.back_ns])
itx.drop(columns=["lost_ns", "back_ns"]).round(3).to_csv(os.path.join(TAB, "interruptions.csv"), index=False)
hox = ho.copy()
hox["old_id"], hox["new_id"] = keys(hox.old_id), keys(hox.new_id)
hox.insert(0, "old_last", [fmt_ts(t) for t in hox.old_last_ns])
hox.insert(1, "new_first", [fmt_ts(t) for t in hox.new_first_ns])
hox.drop(columns=["old_last_ns", "new_first_ns", "score"]).round(3).to_csv(os.path.join(TAB, "handovers.csv"), index=False)
xcx = xcls.copy()
xcx["old_id"], xcx["new_id"] = keys(xcx.old_id), keys(xcx.new_id)
xcx.insert(0, "old_last", [fmt_ts(t) for t in xcx.old_last_ns])
xcx.insert(1, "new_first", [fmt_ts(t) for t in xcx.new_first_ns])
xcx.drop(columns=["old_last_ns", "new_first_ns", "score"]).round(3) \
    .to_csv(os.path.join(TAB, "nse_cross_group_handovers.csv"), index=False)

# density: 10-s bins
bins = (tsec(wf.t_ns.values) // 10).astype(int)
dens = pd.DataFrame({"objects_per_frame": wf.n_objects.values, "bin": bins}).groupby("bin").objects_per_frame.mean()
it_b = pd.Series((tsec(it.lost_ns.astype(float)) // 10).astype(int)).value_counts()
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
           "10-s bins split into terciles by mean objects per frame",
           "density terciles are sensor-specific (NSE sees fewer objects per frame)")
det["range_m"] = rng_s
RB = [0, 15, 30, 45, 60, 200]
RL = ["0-15", "15-30", "30-45", "45-60", "60+"]
bands = pd.cut(det.range_m, RB, labels=RL)
tr["range_m"] = np.hypot(tr.x0 - SENSOR_XY[0], tr.y0 - SENSOR_XY[1])
tb = pd.cut(tr.range_m, RB, labels=RL)
rr = pd.DataFrame({"detections": det.groupby(bands, observed=True).size(),
                   "pct_unknown_label": det.groupby(bands, observed=True).cls.agg(
                       lambda s: 100 * s.isin(UNKNOWN_LABELS).mean()),
                   "tracks_starting": tr.groupby(tb, observed=True).size(),
                   "pct_short_1s": tr.groupby(tb, observed=True).short_1s.mean() * 100})
rr.index.name = "range_band_m"
rr.round(2).to_csv(os.path.join(TAB, "robustness_range.csv"))

# per-track table
tro = tr.reset_index()
tro.insert(1, "track_key", keys(tro.track_id))
tro.insert(2, "nse_track_id", tro.track_id.map(NSEID))
tro.insert(3, "first_time", [fmt_ts(t) for t in tro.first_ns])
tro.insert(4, "last_time", [fmt_ts(t) for t in tro.last_ns])
tro["static_object_N23"] = tro.track_id.isin(n23_uid)
tro.drop(columns=["track_id", "first_ns", "last_ns", "first_fidx", "last_fidx", "vx0", "vy0", "vx1", "vy1"]) \
    .round(3).to_csv(os.path.join(TAB, "track_summary.csv"), index=False)
bycls = tr.groupby("cls_main").agg(tracks=("n_obs", "size"), duration_median_s=("duration_s", "median"),
                                    duration_mean_s=("duration_s", "mean"), obs_median=("n_obs", "median"),
                                    short_1s_pct=("short_1s", lambda s: 100 * s.mean()),
                                    short_3s_pct=("short_3s", lambda s: 100 * s.mean()),
                                    continuity_mean=("continuity", "mean"))
bycls.round(3).to_csv(os.path.join(TAB, "track_stats_by_class.csv"))

# ===================================================================== 2. dictionary
def rng(col):
    """Format the minimum and maximum observed values of a detection column."""
    s = det[col]
    return f"{s.min():.3g} to {s.max():.3g}"


dd = [
    ("frames[].frame_timestamp.seconds/.nanosec", "LiDAR frame time (Unix epoch, UTC)", "int, int", "s, ns",
     "-", f"no nulls; {int(fw.repeat_copy.sum())} repeated timestamps, {int(gap.sum())} gaps in window"),
    ("frames[].timestamp_local", "Same frame time as ISO-8601 string, local offset +01:00", "string", "-",
     "-", "consistent with frame_timestamp"),
    ("frames[].objects[]", "Objects reported in this frame", "list", "-", "-",
     f"{int(wf.n_objects.min())}-{int(wf.n_objects.max())} objects per frame in window"),
    ("track_id", "Tracker ID, numbered separately per class", "int", "-", "-",
     f"{det.nse_id.nunique()} raw values, {len(tr)} (class, track_id) tracks in window; "
     f"{int((shared_ids > 1).sum())} raw values used by two classes; no nulls. Use (class_name, track_id) as key"),
    ("class_name", "Object class label", "string", "-", "-",
     f"{det.cls.nunique()} labels: " + ", ".join(f"{k} ({v})" for k, v in det.cls.value_counts().items())
     + "; no Unknown label"),
    ("score", "Detection/classification confidence", "float", "0-1", "-",
     f"range {rng('score')}; 0 % missing; vendor-specific scale, not an accuracy"),
    ("bounding_box.position.x / .y", "Box centre, horizontal", "float", "m", "NSE sensor frame (sensor at origin)",
     f"x {rng('x')}, y {rng('y')}; float32 precision"),
    ("bounding_box.position.z", "Box centre height", "float", "m", "NSE sensor frame (z up)", f"{rng('z')}"),
    ("bounding_box.yaw", "Heading of the box around z", "float", "rad", "NSE sensor frame", f"{rng('yaw')}"),
    ("bounding_box.scale.x / .y / .z", "Box length / width / height", "float", "m", "box frame",
     f"L {rng('L')}, W {rng('W')}, H {rng('H')}; {int(((det.L <= 0) | (det.W <= 0) | (det.H <= 0)).sum())} "
     "zero/negative sizes"),
    ("velocity.x / .y", "Velocity vector", "float", "m/s", "NSE sensor frame",
     f"vx {rng('vx')}, vy {rng('vy')}; 0 % missing; implied/reported speed when moving, median "
     f"{float(np.median(mv.v_implied / mv.v_rep_mean)):.2f}"),
    ("raw zip: <segment>/lidar/<s>.<ns>.pcd x, y, z", "Raw point cloud; file name = scan time (epoch)", "float32",
     "m", "NSE sensor frame", f"median {int(render_log.points.median())} points per scan; no intensity field"),
    ("raw zip: <segment>/label/<s>.<ns>.json obj_id, obj_type, psr.position/scale/rotation.z",
     "Per-scan copy of the object list (renamed fields)", "string/float", "m, rad", "NSE sensor frame",
     "some label files are empty (scans without objects)"),
]
pd.DataFrame(dd, columns=["field", "meaning", "data_type", "unit", "coordinate_system",
                          "missing_invalid_notes"]).to_csv(os.path.join(TEAM, "data_dictionary.csv"), index=False)

# =========================================================================== figures
OX = "x (m, Ouster world frame)"
OY = "y (m, Ouster world frame)"
SO = to_ouster(*SENSOR_XY)

# fig01 coverage timeline
fig, ax = plt.subplots(2, 1, figsize=(9, 4.2), sharex=True, gridspec_kw={"height_ratios": [2, 1]})
sec = (tsec(wf.t_ns)).astype(int)
fps = pd.Series(1, index=sec).groupby(level=0).sum().reindex(range(600), fill_value=0)
ax[0].plot(fps.index / 60, fps.values, color=C["Pedestrian"], lw=1.2)
miss0 = (first_ns - WIN_START_NS) / 1e9
if miss0 > 0.5:
    ax[0].axvspan(0, miss0 / 60, color="#e34948", alpha=.12, lw=0)
ax[0].set_ylabel("frames per second")
ax[0].set_ylim(0, 12)
ax[0].set_title("NSE object list: delivered frames per second (10 Hz nominal)", loc="left")
gt = tsec(wf.t_ns.values[:-1][gap]) / 60
ax[1].eventplot([np.asarray(gt, float), np.asarray(tsec(rep.t_ns) / 60, float)], colors=["#eb6834", "#6250d6"],
                lineoffsets=[1, 0], linelengths=0.8, linewidths=0.6)
ax[1].set_yticks([0, 1], ["repeated\ntimestamp", "missing\nframe"])
ax[1].set_ylim(-0.6, 1.6)
if not gap.any() and rep.empty:
    ax[1].text(5, 0.5, f"no gaps and no repeated timestamps ({len(wf):,} frames, "
                       f"{fmt_ts(first_ns)}-{fmt_ts(last_ns)})", ha="center", va="center", fontsize=8, color=INK2)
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
ax.set_title("NSE detections over time by class", loc="left")
ax.legend(ncol=5, loc="upper left", bbox_to_anchor=(0, -0.18), fontsize=8)
save(fig, "fig02_detections_over_time.png")

# fig03 class distribution (detections and tracks)
dc = det.disp.value_counts().reindex(ORDER).fillna(0)
tcd = tr.cls_main.map(DISPLAY).fillna("Unknown").value_counts().reindex(ORDER).fillna(0)
fig, ax = plt.subplots(1, 2, figsize=(9, 2.8))
for a, s_, t_ in [(ax[0], dc, "NSE detections by class"), (ax[1], tcd, "NSE unique tracks by main class")]:
    a.barh(ORDER[::-1], s_.values[::-1], color=[C[k] for k in ORDER[::-1]], height=0.6)
    for i, v in enumerate(s_.values[::-1]):
        a.text(v, i, f" {int(v):,}  ({100 * v / s_.sum():.1f} %)", va="center", fontsize=8, color=INK)
    a.set_title(t_, loc="left")
    a.set_xlim(0, s_.max() * 1.45)
    a.grid(axis="y", visible=False)
fig.subplots_adjust(wspace=0.4)
fig.text(0, -0.04, "Cyclist includes Motorcycle; Car includes Van; Large vehicle = Truck, Bus. NSE has no Unknown "
         f"label. Pedestrian includes 2 static objects (pole, sign; N23: {n23_obs:,} detections). "
         "Original labels in tables/class_counts.csv.", fontsize=7, color=INK2)
save(fig, "fig03_class_distribution.png")

# fig04 track duration
fig, ax = plt.subplots(1, 2, figsize=(9, 3.2))
b = np.logspace(-1.3, np.log10(650), 42)
grp = tr.cls_main.map(DISPLAY).fillna("Unknown")
present = [k for k in ORDER if (grp == k).any()]
ax[0].hist([np.maximum(tr.duration_s[grp == k], 0.06) for k in present], bins=b, stacked=True,
           color=[C[k] for k in present], label=present, edgecolor="white", lw=0.3)
ax[0].set_xscale("log")
ax[0].axvline(SHORT_TRACK_S, color=INK, lw=1, ls="--")
ax[0].text(SHORT_TRACK_S * 1.05, ax[0].get_ylim()[1] * 0.92, "1 s short-track\nthreshold (agreed)", fontsize=7)
ax[0].set_xlabel("track duration (s, log)")
ax[0].set_ylabel("tracks")
ax[0].set_title("NSE track duration", loc="left")
ax[0].text(0.66, 0.66, f"{short_floor} of {int(tr.short_1s.sum())} tracks < 1 s\nhave 10-11 observations\n"
           f"(0.9-1.0 s); only {int(lt10.sum())} tracks\nhave < 10 observations", transform=ax[0].transAxes,
           fontsize=7, color=INK2, va="top")
ax[0].legend(fontsize=7)
for k in present:
    s_ = np.sort(tr.n_obs[grp == k])
    ax[1].plot(s_, 1 - np.arange(len(s_)) / len(s_), color=C[k], lw=2, label=k)
ax[1].set_xscale("log")
ax[1].set_xlabel("observations per track (log)")
ax[1].set_ylabel("share of tracks with at least x")
ax[1].set_title("Observations per track", loc="left")
save(fig, "fig04_track_duration.png")

# fig05 detection density map + track ends (metrics in NSE frame; drawn in the Ouster frame)
ext = [-70, 70, -70, 70]
edges = -70 + CELL * np.arange(NG + 1)
cen = edges[:-1] + CELL / 2
EXo, EYo = to_ouster(*np.meshgrid(edges, edges))
CXo, CYo = to_ouster(*np.meshgrid(cen, cen))
fig, ax = plt.subplots(1, 2, figsize=(10, 4.9))
Hm = np.ma.masked_where(H == 0, np.log10(np.maximum(H, 1)))
im = ax[0].pcolormesh(EXo, EYo, Hm, cmap="Blues", shading="flat")
ax[0].contour(CXo, CYo, mask.astype(float), levels=[0.5], colors=INK2, linewidths=0.7)
ax[0].plot(*SO, marker="^", color="#e34948", ms=8)
ax[0].set_title("NSE detection density (log10 per 2 m cell)", loc="left")
plt.colorbar(im, ax=ax[0], shrink=0.75)
ecol = {"scene edge": "#9a9893", "ID switch / fragmentation": "#eb6834", "occluded, no recovery": "#6250d6",
        "overlap with other object": "#eda100", "interior, unexplained": "#2a78d6"}
ax[1].pcolormesh(EXo, EYo, np.ma.masked_where(~mask, mask.astype(float)), cmap="Greys", alpha=0.15,
                 vmin=0, vmax=1, shading="flat")
for k, c_ in ecol.items():
    e = ends[ends.end_type == k]
    ex, ey = to_ouster(e.x1, e.y1)
    ax[1].scatter(ex, ey, s=4, color=c_, label=f"{k} ({len(e)})", alpha=0.7, lw=0)
ax[1].plot(*SO, marker="^", color="#e34948", ms=8)
ax[1].set_title("Where NSE tracks end, by end type", loc="left")
ax[1].legend(fontsize=7, loc="lower left", markerscale=3)
for a in ax:
    a.set_xlim(ext[:2])
    a.set_ylim(ext[2:])
    a.set_xlabel(OX)
    a.set_ylabel(OY)
    a.set_aspect("equal")
    a.grid(False)
fig.text(0, -0.02, "Drawn in the Ouster world frame (NSE -> Ouster: rotation ~171 deg, shift (-18.16, 4.55) m) for "
         "side-by-side comparison; grid and metrics computed in NSE's own frame. Red triangle = NSE sensor.",
         fontsize=7, color=INK2)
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

# fig07: class changes are N/A for NSE -> show why (per-class ID numbering) + cross-group handovers
fig, ax = plt.subplots(1, 2, figsize=(10, 3.4), gridspec_kw={"width_ratios": [1.3, 1]})
a = ax[0]
idp = idr.sort_values("track_id_min")
for i, (k, r_) in enumerate(idp.iterrows()):
    a.barh(i, r_.track_id_max - r_.track_id_min, left=r_.track_id_min, height=0.55,
           color=C[DISPLAY.get(k, "Unknown")], alpha=0.85)
    a.text(r_.track_id_max, i, f"  {int(r_.tracks):,} tracks", va="center", fontsize=7, color=INK2)
a.set_yticks(range(len(idp)), idp.index)
a.set_xscale("log")
a.set_xlim(right=idp.track_id_max.max() * 6)
a.set_xlabel("raw track_id range in window (log)")
a.set_title("NSE numbers track IDs per class", loc="left")
a.grid(axis="y", visible=False)
a.text(0, -0.32, f"{int((shared_ids > 1).sum())} raw IDs are used by two classes in this window -> track key = "
       "(class, track_id). Such a track cannot change class,\nso 'label changes inside a track' (Ouster fig07) "
       "is not comparable for NSE.", transform=a.transAxes, fontsize=7, color=INK2, va="top")
a = ax[1]
if len(xcls):
    pr = (xcls.old_cls + " -> " + xcls.new_cls).value_counts().head(10)[::-1]
    a.barh(pr.index, pr.values, color="#6250d6", height=0.6)
    for i, v in enumerate(pr.values):
        a.text(v, i, f" {v}", va="center", fontsize=7)
a.set_title("Class change shown as a new ID\n(handover <= 2 s, <= 3 m, different class group)", loc="left")
a.set_xlabel("candidate pairs (descriptive only)")
a.grid(axis="y", visible=False)
save(fig, "fig07_class_transitions.png")

# fig08 robustness vs density
fig, ax = plt.subplots(1, 2, figsize=(9, 3))
x_ = np.arange(len(rb))
ax[0].bar(x_, rb.id_switches_per_1000_obs, color=C["Cyclist"], width=0.55)
ax[0].set_xticks(x_, [f"{i}\n({v:.0f} obj/frame)" for i, v in zip(rb.index, rb.objects_per_frame)])
ax[0].set_ylabel("per 1000 observations")
ax[0].set_title("NSE apparent ID switches vs traffic density", loc="left")
ax[1].bar(x_, rb.interruptions_per_1000_obs, color=C["Pedestrian"], width=0.55)
ax[1].set_xticks(x_, [f"{i}\n({v:.0f} obj/frame)" for i, v in zip(rb.index, rb.objects_per_frame)])
ax[1].set_title("Track interruptions vs traffic density", loc="left")
if rb.interruptions.sum() == 0:
    ax[1].text(1, 0.5, "no interruptions\n(NSE never resumes an ID\nafter >= 3 missing frames)",
               ha="center", va="center", fontsize=8, color=INK2, transform=ax[1].get_xaxis_transform())
    ax[1].set_ylim(0, 1)
for a in ax:
    a.grid(axis="x", visible=False)
save(fig, "fig08_robustness_density.png")

# fig09 example trajectories: stable tracks + longest fragmentation chain (drawn in the Ouster frame)
G = {r.old_id: r.new_id for r in ho.itertuples()}
best = []
for a in set(ho.old_id) - set(ho.new_id):
    cch = [a]
    while cch[-1] in G:
        cch.append(G[cch[-1]])
    if len(cch) > len(best) and tr.loc[cch, "group"].ne("Unknown").all():
        best = cch
lab = {u: f"{NSEID[u]}" for u in KEY}  # short label (class is in the legend / colour)
fig, ax = plt.subplots(1, 3, figsize=(13, 4.6), gridspec_kw={"width_ratios": [1.15, 1, 1]})
a = ax[0]
a.pcolormesh(EXo, EYo, np.ma.masked_where(~mask, mask.astype(float)), cmap="Greys", alpha=0.12,
             vmin=0, vmax=1, shading="flat")
cand_tr = tr.drop(n23_uid)
for k, disp in [("Pedestrian", "Pedestrian"), ("Cyclist", "Cyclist"), ("Car", "Car"), ("Bus", "Large vehicle"),
                ("Truck", "Large vehicle")]:
    top = cand_tr[(cand_tr.cls_main == k) & (cand_tr.path_len > 20)].sort_values(["continuity", "duration_s"],
                                                                                 ascending=False).head(2)
    for i, tid in enumerate(top.index):
        g = det[det.track_id == tid]
        gx_, gy_ = to_ouster(g.x, g.y)
        a.plot(gx_, gy_, color=C[disp], lw=1.8, label=f"{k}" if i == 0 else None)
        a.annotate(KEY[tid], (gx_[-1], gy_[-1]), fontsize=6.5, color=INK2)
a.plot(*SO, marker="^", color="#e34948", ms=8)
if best:
    xs = det[det.track_id.isin(best)]
    bx, by = to_ouster(xs.x, xs.y)
    a.add_patch(plt.Rectangle((bx.min() - 3, by.min() - 3), bx.max() - bx.min() + 6,
                              by.max() - by.min() + 6, fill=False, ec=INK, lw=1, ls="--"))
a.legend(fontsize=7, loc="lower left", title="continuous single-ID tracks", title_fontsize=7)
a.text(0.99, 0.01, "dashed box = right panels", transform=a.transAxes, ha="right", fontsize=7, color=INK2)
a.set_title("NSE stable example trajectories", loc="left")
a.set_xlim(-70, 70)
a.set_ylim(-70, 70)
a.set_aspect("equal")
a.set_xlabel(OX)
a.set_ylabel(OY)
a.grid(False)
shades = ["#2a78d6", "#eb6834"]
nb_ids, nb_d = [], []
for r in det[det.track_id.isin(best)].itertuples():
    o = det_by_t[r.t_ns]
    o = o[o.track_id != r.track_id]
    if o.empty:
        continue
    dd_ = np.hypot(o.x - r.x, o.y - r.y)
    nb_ids.append(o.track_id.values[dd_.argmin()])
    nb_d.append(dd_.min())
companion = int(pd.Series(nb_ids).mode()[0]) if best and nb_ids else None
if companion is not None:
    g = det[(det.track_id == companion)]
    t_lo, t_hi = tr.loc[best[0], "first_ns"], tr.loc[best[-1], "last_ns"]
    g = g[(g.t_ns >= t_lo - 2e9) & (g.t_ns <= t_hi + 2e9)]
    gx_, gy_ = to_ouster(g.x, g.y)
    ax[1].plot(gx_, gy_, color="#9a9893", lw=5, alpha=0.5, zorder=0,
               label=f"neighbour {KEY[companion]} (one ID throughout)")
    ax[2].barh(-1, (g.t_ns.max() - g.t_ns.min()) / 1e9, left=tsec(g.t_ns.min()), color="#9a9893", height=0.6)
    ax[1].legend(fontsize=7, loc="upper left")
for i, tid in enumerate(best):
    g = det[det.track_id == tid]
    gx_, gy_ = to_ouster(g.x, g.y)
    ax[1].plot(gx_, gy_, lw=2.4, color=shades[i % 2], solid_capstyle="round")
    ax[1].annotate(lab[tid], (gx_[0], gy_[0]), fontsize=6.5, color=INK2,
                   xytext=(-4 if i % 2 else 4, 6 if i % 2 else -10), textcoords="offset points")
    ax[2].barh(i, g.t.max() - g.t.min() + 0.1, left=g.t.min(), color=shades[i % 2], height=0.6)
if best:
    ax[1].set_aspect("equal")
    ax[1].set_title(f"{len(best)} {tr.loc[best[0], 'cls_main']} IDs in a row\n"
                    f"(nearest other track: median {np.median(nb_d):.1f} m)", loc="left")
    fig.subplots_adjust(wspace=0.45)
    ax[1].set_xlabel(OX)
    ax[1].set_ylabel(OY)
    ax[2].set_yticks(range(-1, len(best)), [f"{KEY[companion]} (neighbour)" if companion is not None else ""]
                     + [KEY[b_] for b_ in best])
    ax[2].invert_yaxis()
    t0_, t1_ = tr.loc[best[0], "first_ns"], tr.loc[best[-1], "last_ns"]
    ax[2].set_xlabel(f"seconds after 07:34:00 ({fmt_ts(t0_)}-{fmt_ts(t1_)})")
    ax[2].set_title("ID timeline: fragments vs stable neighbour", loc="left")
    ax[2].grid(axis="y", visible=False)
save(fig, "fig09_example_trajectories.png")
pd.DataFrame({"fragmentation_chain_ids": [" -> ".join(KEY[b_] for b_ in best)],
              "closest_other_track": [KEY[companion] if companion is not None else None],
              "median_distance_to_it_m": [round(float(np.median(nb_d)), 2) if nb_d else None],
              "start": [fmt_ts(tr.loc[best[0], "first_ns"])] if best else [None],
              "end": [fmt_ts(tr.loc[best[-1], "last_ns"])] if best else [None]}
             ).to_csv(os.path.join(TAB, "example_fragmentation_chain.csv"), index=False)

# ================================================================== write metrics
mt = pd.DataFrame(M)
mt.to_csv(os.path.join(TEAM, "metrics.csv"), index=False)

# ======================================================= comparison matrix NSE column
v = mval
cls_share = (100 * det.disp.value_counts() / len(det)).reindex(ORDER).dropna()
grp_txt = ", ".join(f"{k} {p:.1f} %" for k, p in cls_share.items() if p > 0)
_dp = dup_primary.cls_a + "+" + dup_primary.cls_b  # original labels
_dp = _dp.map(lambda s_: "+".join(sorted(s_.split("+"))))
dup_mix = ", ".join(f"{k} {n}" for k, n in _dp.value_counts().head(4).items())
mx = [
    ("Actual time coverage (seconds)",
     f"{v('coverage_s'):.1f} ({v('coverage_pct'):.1f} % of 600; {v('missing_start_s'):.2f} s missing at start)",
     "last - first frame in window + 0.1 s", "comparable (same definition)", "fig01; tables/dataset_identification.csv"),
    ("Total detections", f"{v('detections_total')}", "objects in unique delivered frames in window",
     "NOT directly comparable: different coverage, frame rate and range - use the rows below",
     "tables/class_counts.csv"),
    ("Detections per minute", f"{v('detections_per_minute'):.0f}", "detections / covered minutes",
     "comparable (same denominator rule); NSE range is shorter (p95 "
     f"{v('range_p95_m'):.1f} m), so fewer objects are in view", "tables/per_minute.csv"),
    ("Detections per delivered frame", f"{v('detections_per_frame'):.1f}", "detections / unique frames",
     "best for comparison (frame-rate independent); still depends on covered area", "fig02"),
    ("Suspected duplicates",
     f"{v('dup_pairs')} pairs < 0.3 m in >= 5 frames ({v('dup_tracks_pct'):.1f} % of tracks, "
     f"{v('dup_frames_pct'):.1f} % of frames); 0.5 m: {v('dup_pairs_0p5m')} pairs",
     "two IDs with centres < 0.3 m apart in >= 5 frames (0.5 m = sensitivity)",
     f"comparable (same definition); NSE pairs are mostly two boxes of different classes on one spot: {dup_mix} "
     "(original labels). Video check of 4 pairs (Arman): both checkable pairs are one road user with two boxes "
     "(N25 Cyclist+Motorcycle on one of two cyclists, N26 Car box on a van); Cyclist+Pedestrian (N27) and "
     "Pedestrian+Pedestrian (N28) not checkable (glare, blur). N24 Truck/Bus duplicate appears only in the 0.5 m list", "tables/duplicate_pairs.csv; N24-N28"),
    ("Class distribution", f"{grp_txt} (display groups; Cyclist incl. Motorcycle, Car incl. Van); no Unknown label",
     "share of detections by display group",
     f"compare only via the display mapping; Pedestrian includes {100 * n23_obs / cc['Pedestrian']:.1f} % static "
     "false detections (N23)", "fig03; tables/class_counts.csv"),
    ("Unique tracks", f"{v('unique_tracks')} (all classified)", "distinct (class, track_id) in window",
     f"normalise per covered minute ({v('unique_tracks') / covered_min:.1f}/min); NSE has no tentative Unknown "
     "tracks, so compare with Ouster classified tracks", "tables/track_summary.csv"),
    ("Track duration summary",
     f"median {v('track_duration_median_s'):.1f} s, mean {v('track_duration_mean_s'):.1f} s, p90 "
     f"{v('track_duration_p90_s'):.1f} s, max {v('track_duration_max_s'):.1f} s (without the 2 static N23 "
     f"objects {v('track_duration_max_excl_N23_s'):.1f} s)", "last - first observation",
     "comparable; NSE max is set by a pole reported as a pedestrian (N23)", "fig04"),
    ("Short/broken tracks",
     f"< 1 s: {v('short_tracks_1s_classified_pct'):.1f} % ({v('short_tracks_1s')} of {v('unique_tracks')}, all "
     f"classified); < 3 s: {v('short_tracks_3s_classified_pct'):.1f} %; {v('interruptions')} interruptions in "
     f"{v('interrupted_tracks')} tracks", "agreed 1 s threshold (classified tracks); interruption = >= 3 frames absent",
     f"comparable with Ouster classified < 1 s, but {v('nse_short_1s_at_10_11_obs')} of the {v('short_tracks_1s')} "
     "NSE short tracks have exactly 10-11 observations: NSE seems to output a track only after ~10 frames, so the "
     "1 s threshold sits on NSE's floor (also report < 3 s); interruptions differ in kind (NSE does not resume IDs, "
     "gaps become new IDs)", "tables/track_stats_by_class.csv; tables/interruptions.csv"),
    ("Apparent ID switches",
     f"{v('handover_candidates')} candidates ({v('handover_candidates_pct'):.1f} % of tracks; "
     f"{v('ids_per_object_stitched'):.2f} IDs per stitched object); strict {v('handover_candidates_strict')}",
     "<= 2 s and <= 3 m handover heuristic", "upper bound; same heuristic and grid as Ouster",
     "tables/handover_sensitivity.csv; fig09"),
    ("Class changes within a track", "N/A (0 by construction)",
     "consecutive observations of one track with different labels",
     "NOT comparable: NSE IDs are per class, so a track cannot change class; a class change shows up as a new "
     f"ID instead ({v('nse_cross_group_handovers')} cross-group handover candidates, descriptive only)",
     "fig07; tables/nse_track_id_ranges_by_class.csv"),
    ("Position stability checks",
     f"residual median {v('residual_median_m'):.2f} m; jumps > 1 m {v('position_jumps_1m_pct'):.2f} % of steps; "
     f"> 3 m {100 * big.mean():.2f} %; heading flips {100 * flip.mean():.1f} %; stopped jitter "
     f"{100 * v('stopped_car_jitter_median_m'):.0f} cm", "see shared_protocol",
     "comparable (sensor-own frames, metres; reported velocity used for both)", "fig06; tables/position_outliers.csv"),
    ("Data gaps / invalid records",
     f"{v('gaps_count')} gaps ({v('gaps_missing_s'):.1f} s), {v('effective_hz'):.1f} Hz effective, "
     f"{v('repeated_frames')} repeated timestamps, {v('null_values')} null / {v('invalid_values')} invalid",
     "see shared_protocol", "comparable", "fig01; tables/frame_gaps.csv"),
    ("Robustness examples",
     "dense VRU group tracked, mostly stable IDs with slight flicker, brief Car labels with ID change (N03); "
     "3 cyclists lost during full bus occlusion (10.3 s), back only as new Pedestrian IDs, none labelled Cyclist "
     "(N16; cyclists per Arman's review, Hammad's first review: pedestrians); cyclist disappears after a crowd moves in, cause not established (N08); ambulance outside NSE "
     "coverage, not a miss (N07); pole and sign reported as static pedestrians (N23); duplicate Truck/Bus box for "
     "1.4 s (N24). Range p95 " f"{v('range_p95_m'):.1f} m, covered area {v('area_covered_m2'):.0f} m2",
     "timestamped evidence", "qualitative", "evidence_log.csv"),
    ("Evidence and limitations",
     "no ground truth; no camera calibration (side-by-side render); NSE clock = Ouster - 0.08 s, camera offsets "
     "-54 s / -79 s apply unchanged; video review by Hammad (N01-N21) and Arman (N16 second review, N23, N24); "
     "N16 class assessment differs between reviewers; N21 unresolved; thresholds heuristic", "-", "-",
     "analysis_notes.md section 3"),
]
pd.DataFrame(mx, columns=["metric", "nse_value", "definition", "comparability_note", "evidence"]) \
    .to_csv(os.path.join(TEAM, "comparison_matrix_nse_column.csv"), index=False)

print(mt[["metric_id", "value", "unit"]].to_string())
print("ends", et.to_dict())
print(rb.round(2).to_string())
print(rr.round(1).to_string())
print("chain", [KEY[b_] for b_ in best])
print("cross-group handovers", (xcls.old_cls + "->" + xcls.new_cls).value_counts().head(8).to_dict())
