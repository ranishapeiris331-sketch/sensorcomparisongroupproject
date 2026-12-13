"""
Key idea:
    Shared utility library for analysing LiDAR object-list data from the
    Ouster sensor during the agreed DS3a analysis window.

Why this file exists:
    Several analysis scripts need the same data-loading, timestamp,
    tracking and quality-checking operations. Keeping these operations
    here avoids duplicating logic and ensures consistent metric definitions.

Main responsibilities:
    1. Load object-list JSON files, including files stored inside ZIP archives.
    2. Parse timestamps and convert them into the agreed local analysis window.
    3. Remove repeated frame timestamps and prepare object detections.
    4. Calculate track-level statistics and classification changes.
    5. Identify interruptions, possible ID handovers and duplicate detections.
    6. Compare reported velocities with observed movement.

Input:
    Ouster object-list JSON files containing frames and object observations.

Output:
    Loaded data structures containing detection rows, frame information,
    file metadata and parsing errors, plus DataFrames with tracking metrics.

Raw input files are read only and are never modified.

All metric definitions follow:
    ../../shared_protocol/metric_definitions.md
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# Analysis window and tracking-quality thresholds

TZ = timezone(timedelta(hours=1))  # 29 Oct 2026 is after the DST switch -> CET, UTC+01:00
WIN_START = datetime(2026, 10, 29, 7, 34, 0, tzinfo=TZ)
WIN_END = datetime(2026, 10, 29, 7, 44, 0, tzinfo=TZ)
WIN_START_NS = int(WIN_START.timestamp()) * 10**9
WIN_END_NS = int(WIN_END.timestamp()) * 10**9
WIN_SECONDS = (WIN_END_NS - WIN_START_NS) / 1e9  # 600

NOMINAL_DT = 0.1           # 10 Hz
GAP_FACTOR = 1.5           # frame interval > 1.5 x nominal = missing frame(s)
SHORT_TRACK_S = 1.0        # agreed primary short-track threshold
SHORT_TRACK_S_2 = 3.0      # secondary (sensitivity) threshold
INTERRUPT_MIN_FRAMES = 3   # track absent >= 3 delivered frames then reappears
HANDOVER_MAX_S = 2.0       # fragmentation candidate: new ID starts <= 2 s after old ends...
HANDOVER_MAX_M = 3.0       # ...within 3 m of the old track's predicted position
DUP_MAX_M = 0.3            # two IDs closer than 0.3 m centre-to-centre (0.5 m = sensitivity)...
DUP_MIN_FRAMES = 5         # ...in >= 5 frames = suspected duplicate
MOVING_MS = 1.0            # "moving" = reported speed > 1 m/s
STOPPED_MS = 0.2           # "stopped" = reported speed < 0.2 m/s

# Plausible upper speed per class group (m/s), used only to flag outliers.
MAX_SPEED = {"VRU-ped": 4.0, "VRU-bike": 12.0, "Vehicle": 25.0, "Unknown": 25.0}

UNKNOWN_LABELS = {"Unknown", "Filler"}

# Maps individual object-class labels into the broader groups used in analysis.
GROUP = {
    "Pedestrian": "VRU-ped",
    "Cyclist": "VRU-bike",
    "Motorcycle": "VRU-bike",
    "Car": "Vehicle", "car with trailer": "Vehicle", "VEHICLE": "Vehicle", "Van": "Vehicle",
    "Truck": "Vehicle", "truck with trailer": "Vehicle", "trailer": "Vehicle",
    "Bus": "Vehicle", "tram": "Vehicle", "LARGE_VEHICLE": "Vehicle",
    "Unknown": "Unknown", "Filler": "Unknown",
}

LARGE = {"Truck", "truck with trailer", "trailer", "Bus", "tram", "LARGE_VEHICLE"}


# ---------------------------------------------------------------------------
# Timestamp conversion


def ns_to_local(ns: int | float) -> datetime:
    """
    Convert an epoch timestamp in nanoseconds into the configured local timezone.

    Args:
        ns: Timestamp expressed in nanoseconds since the Unix epoch.

    Returns:
        A timezone-aware datetime in CET (UTC+01:00).
    """
    return datetime.fromtimestamp(ns / 1e9, TZ)


def fmt_ts(ns: int | float, ms: bool = True) -> str:
    """
    Format an epoch-nanosecond timestamp as a readable local time.

    Args:
        ns: Timestamp expressed in nanoseconds since the Unix epoch.
        ms: Include milliseconds when True; otherwise show whole seconds.

    Returns:
        Formatted local time string.
    """
    d = ns_to_local(ns)
    return d.strftime("%H:%M:%S.%f")[:-3] if ms else d.strftime("%H:%M:%S")


def tsec_to_ns(t: float) -> int:
    """
    Convert seconds relative to the analysis-window start into epoch nanoseconds.

    Args:
        t: Elapsed seconds since 07:34:00.

    Returns:
        Corresponding epoch timestamp in nanoseconds.
    """
    return int(WIN_START_NS + round(t * 1e9))


# ---------------------------------------------------------------------------
# Loaded-data container


@dataclass
class Loaded:
    """
    Container for the results of loading one or more object-list files.

    Attributes:
        det: One row per object observation, after filtering and deduplication.
        frames: One row per delivered frame entry, including repeated timestamps.
        file_info: Metadata describing each input file.
        parse_errors: Messages describing frames or objects that could not be parsed.
    """

    det: pd.DataFrame          # one row per object observation (kept frames, inside window)
    frames: pd.DataFrame       # one row per delivered frame entry (incl. repeats, all times)
    file_info: pd.DataFrame
    parse_errors: list


# ---------------------------------------------------------------------------
# Input loading and detection preparation


def _read_json(p: str) -> dict:
    """
    Read an object-list JSON document from a normal file or directly from a ZIP archive.

    Args:
        p: File path, or 'archive.zip::member.json' for a file inside an archive.

    Returns:
        Parsed JSON document as a dictionary.

    Note:
        ZIP members are read directly without extracting or modifying the archive.
    """
    if "::" in p:
        import zipfile
        zp, member = p.split("::", 1)
        with zipfile.ZipFile(zp) as z:
            return json.loads(z.read(member))
    with open(p) as fh:
        return json.load(fh)


def load_object_list(paths: list[str]) -> Loaded:
    """
    Load object-list files and prepare detection and frame DataFrames.

    Args:
        paths: Paths to JSON files. ZIP members can use the 'archive.zip::member.json'
            notation.

    Returns:
        Loaded containing:
            - det: Parsed detections inside the analysis window.
            - frames: Frame-entry information, including repeated timestamps.
            - file_info: Metadata for each source file.
            - parse_errors: Parsing problems encountered during loading.

    Processing:
        - Extracts timestamps, object positions, dimensions and velocities.
        - Records malformed timestamps and objects instead of stopping the entire load.
        - Keeps only the first frame when multiple entries share a timestamp.
        - Restricts detections to the configured analysis window.
        - Calculates reported speed and broad object-class groups.
    """
    rows, frows, finfo, errors = [], [], [], []
    for p in paths:
        d = _read_json(p)
        fr = d.get("frames", [])
        finfo.append({
            "file": p.split("::")[-1].split("/")[-1], "path": p,
            "intersection_id": d.get("intersection_id"), "topic": d.get("topic"),
            "aggregation_minutes": d.get("aggregation_minutes"),
            "aggregation_start_local": d.get("aggregation_start_local"),
            "frame_entries": len(fr),
            "first_timestamp_local": fr[0]["timestamp_local"] if fr else None,
            "last_timestamp_local": fr[-1]["timestamp_local"] if fr else None,
        })
        for i, f in enumerate(fr):
            try:
                t = int(f["frame_timestamp"]["seconds"]) * 10**9 + int(f["frame_timestamp"]["nanosec"])
            except Exception as e:  # noqa: BLE001
                errors.append(f"{p}#{i}: bad frame_timestamp ({e})")
                continue
            objs = f.get("objects") or []
            frows.append({"t_ns": t, "file": p.split("::")[-1].split("/")[-1], "entry": i,
                          "timestamp_local": f.get("timestamp_local"), "n_objects": len(objs)})
            for o in objs:
                try:
                    bb = o["bounding_box"]
                    rows.append((t, p.split("::")[-1].split("/")[-1], i, o.get("track_id"), o.get("class_name"),
                                 o.get("score"), bb["position"]["x"], bb["position"]["y"],
                                 bb["position"]["z"], bb.get("yaw"), bb["scale"]["x"],
                                 bb["scale"]["y"], bb["scale"]["z"], o["velocity"]["x"],
                                 o["velocity"]["y"]))
                except Exception as e:  # noqa: BLE001
                    errors.append(f"{p}#{i}: bad object ({e})")
    frames = pd.DataFrame(frows)

    # Mark repeated timestamps so that only the first delivered copy is used.
    frames["repeat_copy"] = frames.duplicated("t_ns", keep="first")

    det = pd.DataFrame(rows, columns=["t_ns", "file", "entry", "track_id", "cls", "score", "x", "y",
                                      "z", "yaw", "L", "W", "H", "vx", "vy"])

    # Keep detections belonging to the first copy of each timestamp.
    keep = frames.loc[~frames.repeat_copy, ["file", "entry"]]
    det = det.merge(keep, on=["file", "entry"], how="inner")

    # Use a half-open interval: include the start, exclude the end.
    det = det[(det.t_ns >= WIN_START_NS) & (det.t_ns < WIN_END_NS)].copy()
    det["t"] = (det.t_ns - WIN_START_NS) / 1e9
    det["speed"] = np.hypot(det.vx, det.vy)
    det["group"] = det.cls.map(GROUP).fillna("Unknown")
    det = det.sort_values(["t_ns", "track_id"]).reset_index(drop=True)
    return Loaded(det, frames, pd.DataFrame(finfo), errors)


# ---------------------------------------------------------------------------
# Frame preparation


def window_frames(frames: pd.DataFrame) -> pd.DataFrame:
    """
    Select unique delivered frames inside the analysis window.

    Args:
        frames: Frame DataFrame returned by load_object_list().

    Returns:
        Sorted DataFrame with repeated timestamps and out-of-window frames removed.
        A sequential frame index ('fidx') is added for tracking analysis.
    """
    f = frames[~frames.repeat_copy & (frames.t_ns >= WIN_START_NS) & (frames.t_ns < WIN_END_NS)]
    f = f.sort_values("t_ns").reset_index(drop=True)
    f["fidx"] = np.arange(len(f))
    return f


# --------------------------------------------------------------------------- tracks


def track_table(det: pd.DataFrame, wf: pd.DataFrame) -> pd.DataFrame:
    """
    Calculate one summary row for each tracked object ID.

    Args:
        det: Detection DataFrame.
        wf: Unique frames inside the analysis window, including sequential frame indices.

    Returns:
        Track-level DataFrame containing observation counts, duration, continuity,
        classification, speed, path length, start/end positions and boundary flags.

    Note:
        Unknown and Filler labels are excluded when selecting the main class if
        a track also contains known class labels.
    """
    fidx = dict(zip(wf.t_ns, wf.fidx))
    det = det.assign(fidx=det.t_ns.map(fidx))
    first_t, last_t = wf.t_ns.min(), wf.t_ns.max()

    def known_mode(s):
        """Return the most frequent known class, falling back to the overall mode."""
        k = s[~s.isin(UNKNOWN_LABELS)]
        return k.mode().iloc[0] if len(k) else s.mode().iloc[0]

    g = det.groupby("track_id")
    tr = pd.DataFrame({
        "first_ns": g.t_ns.min(), "last_ns": g.t_ns.max(),
        "n_obs": g.size(), "first_fidx": g.fidx.min(), "last_fidx": g.fidx.max(),
        "cls_main": g.cls.agg(known_mode),
        "n_labels": g.cls.nunique(),
        "n_known_labels": g.cls.agg(lambda s: s[~s.isin(UNKNOWN_LABELS)].nunique()),
        "median_speed": g.speed.median(),
        "max_speed_reported": g.speed.max(),
        "median_score": g.score.median(),

        # Sum the distances between consecutive observed positions to estimate path length.
        "path_len": g.apply(lambda d: np.hypot(np.diff(d.x), np.diff(d.y)).sum(), include_groups=False),

        "x0": g.x.first(), "y0": g.y.first(), "x1": g.x.last(), "y1": g.y.last(),
        "vx1": g.vx.last(), "vy1": g.vy.last(), "vx0": g.vx.first(), "vy0": g.vy.first(),
    })
    tr["duration_s"] = (tr.last_ns - tr.first_ns) / 1e9
    tr["frames_spanned"] = tr.last_fidx - tr.first_fidx + 1

    # Continuity measures the proportion of spanned delivered frames containing an observation.
    tr["continuity"] = tr.n_obs / tr.frames_spanned

    tr["group"] = tr.cls_main.map(GROUP).fillna("Unknown")
    tr["censored_start"] = tr.first_ns == first_t
    tr["censored_end"] = tr.last_ns == last_t
    tr["short_1s"] = tr.duration_s < SHORT_TRACK_S
    tr["short_3s"] = tr.duration_s < SHORT_TRACK_S_2
    return tr


# ---------------------------------------------------------------------------
# Classification changes


def class_changes(det: pd.DataFrame) -> pd.DataFrame:
    """
    Identify every class-label change between consecutive observations of a track.

    Args:
        det: Detection DataFrame.

    Returns:
        DataFrame with track ID, timestamp, previous class, new class and a flag
        indicating whether both labels are known rather than Unknown/Filler.
    """
    d = det[["track_id", "t_ns", "cls"]].sort_values(["track_id", "t_ns"])
    prev = d.groupby("track_id").cls.shift()
    m = prev.notna() & (prev != d.cls)

    # Apply the change mask to prev as well, preserving the matching row indices.
    ch = d[m].assign(from_cls=prev[m])  # prev[m], not prev: an empty frame would adopt prev's index
    ch = ch.rename(columns={"cls": "to_cls"})
    ch["known_to_known"] = ~ch.from_cls.isin(UNKNOWN_LABELS) & ~ch.to_cls.isin(UNKNOWN_LABELS)
    return ch[["track_id", "t_ns", "from_cls", "to_cls", "known_to_known"]]


# ---------------------------------------------------------------------------
# Track interruptions


def interruptions(det: pd.DataFrame, wf: pd.DataFrame) -> pd.DataFrame:
    """
    Find tracks that disappear for at least the configured number of delivered frames
    and then reappear with the same track ID.

    Args:
        det: Detection DataFrame.
        wf: Unique delivered frames inside the analysis window.

    Returns:
        DataFrame describing each interruption, including timestamps, missing-frame
        count, positions before and after the gap, and the distance between them.
    """
    fidx = dict(zip(wf.t_ns, wf.fidx))
    d = det[["track_id", "t_ns", "x", "y", "cls"]].assign(fidx=det.t_ns.map(fidx))
    d = d.sort_values(["track_id", "fidx"])

    # A frame-index difference of 1 means consecutive observations; subtract 1
    # to obtain the number of delivered frames missing between observations.
    gapf = d.groupby("track_id").fidx.diff() - 1
    ix = np.where(gapf >= INTERRUPT_MIN_FRAMES)[0]
    out = []
    arr = d.reset_index(drop=True)
    for i in ix:
        a, b = arr.iloc[i - 1], arr.iloc[i]
        out.append({"track_id": int(b.track_id), "cls": b.cls, "lost_ns": int(a.t_ns),
                    "back_ns": int(b.t_ns), "gap_s": (b.t_ns - a.t_ns) / 1e9,
                    "missing_frames": int(gapf.iloc[i]), "x_lost": a.x, "y_lost": a.y,
                    "x_back": b.x, "y_back": b.y,
                    "jump_m": float(np.hypot(b.x - a.x, b.y - a.y))})
    return pd.DataFrame(out)


# ---------------------------------------------------------------------------
# Possible track fragmentation and ID handovers


def handovers(tr: pd.DataFrame, max_s: float = HANDOVER_MAX_S, max_m: float = HANDOVER_MAX_M) -> pd.DataFrame:
    """
    Identify possible track fragmentation or ID-switch candidates.

    Args:
        tr: Track-level DataFrame returned by track_table().
        max_s: Maximum time between the end of one track and the start of another.
        max_m: Maximum distance from the old track's predicted position to the new
            track's first position.

    Returns:
        DataFrame of candidate handovers, including old/new IDs, time gap, distance,
        class labels and the candidate score.

    Method:
        Predicts the old track's position at the new track's start using its final
        reported velocity. Candidates must satisfy the time, distance and class-group
        conditions. A greedy selection prevents a track from being reused as multiple
        old or new IDs.
    """
    ends = tr[~tr.censored_end]
    starts = tr[~tr.censored_start]
    s_first = starts.first_ns.values
    order = np.argsort(s_first)
    s_first = s_first[order]
    s = starts.iloc[order]
    cand = []
    for tid, e in ends.iterrows():

        # Binary search limits comparisons to new tracks starting within max_s.
        lo = np.searchsorted(s_first, e.last_ns, side="right")
        hi = np.searchsorted(s_first, e.last_ns + max_s * 1e9, side="right")
        for j in range(lo, hi):
            n = s.iloc[j]
            if n.name == tid:
                continue
            dt = (n.first_ns - e.last_ns) / 1e9

            # Linear extrapolation using the old track's last reported velocity.
            px, py = e.x1 + e.vx1 * dt, e.y1 + e.vy1 * dt
            dist = float(np.hypot(n.x0 - px, n.y0 - py))
            if dist > max_m:
                continue
            ga, gb = e.group, n.group
            if ga != gb and "Unknown" not in (ga, gb):
                continue
            cand.append((dist + 0.5 * dt, tid, n.name, dt, dist, e.cls_main, n.cls_main,
                         int(e.last_ns), int(n.first_ns), e.x1, e.y1))
    cand.sort()
    used_a, used_b, out = set(), set(), []
    for c in cand:
        if c[1] in used_a or c[2] in used_b:
            continue
        used_a.add(c[1]); used_b.add(c[2])
        out.append(dict(zip(["score", "old_id", "new_id", "gap_s", "dist_m", "old_cls", "new_cls",
                             "old_last_ns", "new_first_ns", "x", "y"], c)))
    return pd.DataFrame(out)


# ---------------------------------------------------------------------------
# Possible duplicate detections


def duplicates(det: pd.DataFrame, max_m: float = DUP_MAX_M) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Detect different track IDs whose object centres are unusually close in the same frame.

    Args:
        det: Detection DataFrame.
        max_m: Maximum centre-to-centre distance for a pair to be considered a hit.

    Returns:
        A tuple containing:
            - h: All close detection pairs found in individual frames.
            - p: Pairs that remain close for at least DUP_MIN_FRAMES, with summary
              statistics such as frame count and mean distance.

    Note:
        A KD-tree is used to find nearby points efficiently within each frame.
    """
    from scipy.spatial import cKDTree
    hits = []
    for t, g in det.groupby("t_ns"):
        if len(g) < 2:
            continue
        xy = g[["x", "y"]].values
        pairs = cKDTree(xy).query_pairs(max_m, output_type="ndarray")
        if len(pairs):
            ids = g.track_id.values
            cl = g.cls.values
            for a, b in pairs:
                i, j = sorted((ids[a], ids[b]))
                ci, cj = (cl[a], cl[b]) if ids[a] == i else (cl[b], cl[a])
                hits.append((t, i, j, ci, cj, float(np.hypot(*(xy[a] - xy[b]))), xy[a][0], xy[a][1]))
    h = pd.DataFrame(hits, columns=["t_ns", "id_a", "id_b", "cls_a", "cls_b", "dist_m", "x", "y"])
    if h.empty:
        return h, h

    # Aggregate frame-level hits by ID pair, then retain pairs recurring across enough frames.
    p = h.groupby(["id_a", "id_b"]).agg(n_frames=("t_ns", "size"), first_ns=("t_ns", "min"),
                                         last_ns=("t_ns", "max"), cls_a=("cls_a", "first"),
                                         cls_b=("cls_b", "first"), mean_dist_m=("dist_m", "mean"),
                                         x=("x", "mean"), y=("y", "mean")).reset_index()
    p = p[p.n_frames >= DUP_MIN_FRAMES].sort_values("n_frames", ascending=False)
    return h, p


# ---------------------------------------------------------------------------
# Consecutive movement and velocity consistency


def steps(det: pd.DataFrame, wf: pd.DataFrame, max_dt: float = 0.25) -> pd.DataFrame:
    """
    Calculate movement and velocity-consistency metrics between consecutive observations.

    Args:
        det: Detection DataFrame.
        wf: Unique delivered frames inside the analysis window.
        max_dt: Maximum time difference in seconds for a step to be retained.

    Returns:
        Detection-level DataFrame containing consecutive-observation time differences,
        position changes, implied speed, reported speed, velocity residuals,
        heading changes and class-based maximum-speed thresholds.

    Method:
        Compares the observed displacement with the displacement predicted by the
        average reported velocity at the two ends of each step.
    """
    d = det.sort_values(["track_id", "t_ns"]).copy()
    g = d.groupby("track_id")
    d["dt"] = g.t_ns.diff() / 1e9
    d["dx"] = g.x.diff(); d["dy"] = g.y.diff()
    d["step_m"] = np.hypot(d.dx, d.dy)
    d["v_implied"] = d.step_m / d.dt
    d["v_rep_mean"] = (d.speed + g.speed.shift()) / 2
    d["vx_prev"] = g.vx.shift(); d["vy_prev"] = g.vy.shift()

    # Estimate expected displacement using the average velocity over the time interval.
    pdx = (d.vx + d.vx_prev) / 2 * d.dt
    pdy = (d.vy + d.vy_prev) / 2 * d.dt

    # Residual distance measures disagreement between observed and velocity-predicted movement.
    d["residual_m"] = np.hypot(d.dx - pdx, d.dy - pdy)

    # Wrap heading differences into [-pi, pi] before converting to degrees.
    dyaw = g.yaw.diff()
    d["dyaw_deg"] = np.degrees(np.abs((dyaw + np.pi) % (2 * np.pi) - np.pi))
    d["max_speed"] = d.group.map(MAX_SPEED).fillna(25.0)
    s = d[d.dt.notna() & (d.dt <= max_dt)].copy()
    return s