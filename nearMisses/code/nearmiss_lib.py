"""
===============================================================================
KEY IDEA: CORE NEAR-MISS DETECTION LIBRARY
===============================================================================

PURPOSE
-------
This file contains the core processing and mathematical functions used by
the near-miss detection system.

It analyses object-list data from ONE sensor at a time and identifies
potential conflicts between Vulnerable Road Users (VRUs) and motor vehicles.

WHY DOES THIS FILE EXIST?
-------------------------
Raw LiDAR object-list data contains information about detected objects,
such as their positions, velocities, bounding boxes, timestamps and track IDs.

However, these observations alone do not tell us whether two road users
are involved in a potentially dangerous traffic interaction.

This library processes the observations and calculates two surrogate
safety measures:

1. TTC (Time-to-Collision):
   Estimates how long it would take two road users' bounding boxes to touch
   if they continued moving at their current velocities.

2. PET (Post-Encroachment Time):
   Measures the time difference between two road users passing the same
   point where their observed paths cross.

The results are combined into events and assigned severity categories.

POSITION IN THE PROJECT
-----------------------
This is the central reusable library of the near-miss analysis pipeline.

The main execution script, run_near_miss.py, uses functions from this file
to load data, prepare observations, calculate TTC and PET, and generate
the final event table.

INPUTS
------
- Shared analysis configuration (analysis.toml).
- Sensor-specific configuration (e.g. nse.toml or ouster.toml).
- Sensor object-list JSON files, including files inside ZIP archives.

OUTPUTS
-------
- Loaded object observations.
- Sensor data coverage information.
- Prepared and classified object tracks.
- Individual TTC detections and grouped TTC events.
- PET events.
- A combined event DataFrame containing timestamps, measurements,
  object information and severity classifications.

MAIN PROCESSING WORKFLOW
------------------------
1. Load and merge configuration files.
2. Parse the analysis time window.
3. Find and read JSON files.
4. Calculate actual sensor data coverage.
5. Define the analysis zone and coordinate transformation.
6. Assign track identifiers, classes and traffic roles.
7. Transform positions, velocities and orientations.
8. Estimate missing velocities.
9. Calculate TTC using bounding-box collision detection.
10. Group consecutive TTC detections into events.
11. Calculate PET using intersecting movement paths.
12. Combine TTC and PET results.
13. Classify event severity and prepare the final output.

IMPORTANT LIMITATION
--------------------
Version 1 deliberately does NOT apply plausibility filters for duplicate
detections, ghost tracks or short tracks.

Therefore, a detected event is a potential conflict identified by the
algorithm. It is not automatically a confirmed real-world near-miss.

Raw sensor data is read only and is never modified.

===============================================================================
"""

from __future__ import annotations

import fnmatch
import glob
import json
import math
import tomllib
import zipfile

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from matplotlib.path import Path as MplPath


# =============================================================================
# CONFIGURATION
# =============================================================================

def load_config(sensor_cfg: str | Path, analysis_cfg: str | Path) -> dict:
    """
    Load and combine shared and sensor-specific configuration settings.

    The shared analysis configuration provides common settings. The
    sensor-specific configuration overrides matching settings where needed.

    Parameters:
        sensor_cfg: Path to the sensor-specific TOML configuration.
        analysis_cfg: Path to the shared analysis TOML configuration.

    Returns:
        A dictionary containing the combined configuration.

    Raises:
        ValueError: If a required configuration key is missing.
    """
    with open(analysis_cfg, "rb") as fh:
        cfg = tomllib.load(fh)

    with open(sensor_cfg, "rb") as fh:
        sen = tomllib.load(fh)

    # Merge nested sections so sensor-specific values override shared values
    # without removing other settings from the shared section.
    for k, v in sen.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k] = {**cfg[k], **v}
        else:
            cfg[k] = v

    # These settings are essential for identifying the sensor, loading its
    # data and interpreting its observations.
    for k in ("name", "files", "window_start", "window_end", "track_key", "transform"):
        if k not in cfg:
            raise ValueError(f"config is missing '{k}'")

    return cfg


def parse_time_ns(s: str) -> int:
    """
    Convert an ISO-formatted timestamp with a UTC offset into Unix nanoseconds.

    Parameters:
        s: Timestamp string, e.g. 2026-10-29T07:34:00+01:00.

    Returns:
        Timestamp as an integer representing nanoseconds since Unix epoch.

    A timezone offset is required to avoid ambiguous timestamp interpretation.
    """
    d = datetime.fromisoformat(s)

    if d.tzinfo is None:
        raise ValueError(f"time '{s}' needs a UTC offset, e.g. 2026-10-29T07:34:00+01:00")

    return int(round(d.timestamp() * 1e9))


# =============================================================================
# DATA LOADING
# =============================================================================

def expand_files(patterns: list[str]) -> list[str]:
    """
    Find input files matching the configured filesystem or ZIP-member patterns.

    Supports normal wildcard patterns and the syntax:
        archive.zip::member_pattern.json

    Returns:
        Sorted list of matching file references.

    Raises:
        FileNotFoundError: If no files match the supplied patterns.
    """
    out = []

    for p in patterns:
        if "::" in p:
            zpat, mpat = p.split("::", 1)

            for zp in sorted(glob.glob(zpat)):
                with zipfile.ZipFile(zp) as z:
                    out += [f"{zp}::{m}" for m in sorted(z.namelist()) if fnmatch.fnmatch(m, mpat)]
        else:
            out += sorted(glob.glob(p))

    if not out:
        raise FileNotFoundError(f"no files match {patterns}")

    return out


def _read_json(p: str) -> dict:
    """
    Read and parse one JSON file, either directly from disk or inside a ZIP.

    The internal helper supports both storage formats without requiring
    the calling functions to handle ZIP archives themselves.
    """
    if "::" in p:
        zp, member = p.split("::", 1)

        with zipfile.ZipFile(zp) as z:
            return json.loads(z.read(member))

    with open(p) as fh:
        return json.load(fh)


def load_object_list(files: list[str], t0_ns: int, t1_ns: int) -> tuple[pd.DataFrame, np.ndarray]:
    """
    Load object observations within the half-open interval [t0_ns, t1_ns).

    Repeated frame timestamps are processed only once; the first occurrence
    is retained.

    Parameters:
        files: JSON file references returned by expand_files().
        t0_ns: Inclusive start timestamp in nanoseconds.
        t1_ns: Exclusive end timestamp in nanoseconds.

    Returns:
        A tuple containing:
        - A DataFrame with individual object observations.
        - A sorted NumPy array of unique frame timestamps.
    """
    rows, seen = [], set()

    for p in files:
        for f in _read_json(p).get("frames", []):
            t = int(f["frame_timestamp"]["seconds"]) * 10**9 + int(f["frame_timestamp"]["nanosec"])

            if t < t0_ns or t >= t1_ns or t in seen:
                continue

            seen.add(t)

            for o in f.get("objects") or []:
                bb, v = o["bounding_box"], o.get("velocity") or {}

                rows.append((t, o.get("track_id"), o.get("class_name"), o.get("score"),
                             bb["position"]["x"], bb["position"]["y"], bb.get("yaw", 0.0),
                             bb["scale"]["x"], bb["scale"]["y"], v.get("x"), v.get("y")))

    det = pd.DataFrame(rows, columns=["t_ns", "track_id", "cls", "score", "x", "y", "yaw", "L", "W", "vx", "vy"])

    for c in ["x", "y", "yaw", "L", "W", "vx", "vy", "score"]:
        det[c] = pd.to_numeric(det[c], errors="coerce")

    return det.sort_values(["t_ns", "track_id"]).reset_index(drop=True), np.array(sorted(seen), dtype=np.int64)


def coverage(frame_ns: np.ndarray, t0_ns: int, t1_ns: int) -> dict:
    """
    Calculate the actual temporal coverage of the sensor data.

    Reports the number of frames, estimated frame rate, missing time at the
    beginning and end, gaps and total covered duration.

    The configured analysis window is never shifted to compensate for
    missing sensor data.
    """
    if len(frame_ns) == 0:
        return {"frames": 0, "covered_s": 0.0}

    dt = np.diff(frame_ns) / 1e9
    nominal = float(np.median(dt)) if len(dt) else 0.1

    # A gap is considered uncovered when it exceeds both the normal
    # sampling interval criterion and the one-second minimum.
    gap_mask = dt > max(1.0, 3 * nominal)

    gaps = [(int(frame_ns[i]), int(frame_ns[i + 1])) for i in np.nonzero(gap_mask)[0]]

    span = (frame_ns[-1] - frame_ns[0]) / 1e9 + nominal

    return {
        "frames": int(len(frame_ns)), "nominal_dt_s": round(nominal, 4),
        "rate_hz": round(1 / nominal, 2) if nominal else None,
        "first_frame_ns": int(frame_ns[0]), "last_frame_ns": int(frame_ns[-1]),
        "missing_at_start_s": round((frame_ns[0] - t0_ns) / 1e9, 2),
        "missing_at_end_s": round(max(0.0, (t1_ns - frame_ns[-1]) / 1e9 - nominal), 2),
        "gaps_over_1s": gaps,
        "covered_s": round(span - sum((b - a) / 1e9 - nominal for a, b in gaps), 1),
        "window_s": round((t1_ns - t0_ns) / 1e9, 1),
    }


# =============================================================================
# GEOMETRY AND COORDINATE TRANSFORMATIONS
# =============================================================================

@dataclass
class Zone:
    """
    Represent the polygon defining the near-miss analysis zone.

    Attributes:
        polygon: Polygon corner coordinates in the zone coordinate system.
        buffer_m: Maximum distance outside the polygon at which observations
                  are retained.
        path: Internal Matplotlib polygon representation used for
              point-in-polygon checks.
    """
    polygon: np.ndarray
    buffer_m: float
    path: MplPath = field(init=False)

    def __post_init__(self):
        """Convert polygon coordinates into the format required by Matplotlib."""
        self.polygon = np.asarray(self.polygon, float)
        self.path = MplPath(self.polygon)

    def inside(self, x, y) -> np.ndarray:
        """
        Check whether supplied points lie inside the analysis polygon.

        Returns a Boolean array, with True indicating an inside point.
        """
        return self.path.contains_points(np.column_stack([x, y]))

    def distance(self, x, y) -> np.ndarray:
        """
        Calculate each point's minimum distance to the polygon.

        Points inside the polygon receive distance zero. For outside points,
        the shortest distance to any polygon edge is returned.
        """
        p = np.column_stack([x, y]).astype(float)
        a, b = self.polygon, np.roll(self.polygon, -1, axis=0)
        ab = b - a

        # Project each point onto every finite polygon edge. Clipping t to
        # [0, 1] prevents the projection from extending beyond an edge.
        t = np.clip(((p[:, None, :] - a) * ab).sum(-1) / (ab ** 2).sum(-1), 0, 1)

        # Calculate the Euclidean distance to each projected point and retain
        # the minimum distance across all polygon edges.
        d = np.hypot(*(p[:, None, :] - (a + t[..., None] * ab)).transpose(2, 0, 1)).min(1)

        return np.where(self.inside(x, y), 0.0, d)


class Transform:
    """
    Transform positions and vectors between sensor and zone coordinates.

    Position transformation:
        p_zone = R * p_sensor + T

    R is a two-dimensional rotation matrix; T is a translation vector.

    A rigid rotation and translation preserve distances and therefore do not
    change speeds, TTC or PET.
    """

    def __init__(self, rotation_deg: float, shift):
        """Create the rotation matrix and translation vector."""
        th = math.radians(rotation_deg)
        self.th = th
        self.R = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
        self.T = np.asarray(shift, float)

    def points(self, x, y):
        """Transform absolute positions, applying both rotation and translation."""
        p = np.column_stack([x, y]) @ self.R.T + self.T
        return p[:, 0], p[:, 1]

    def vectors(self, vx, vy):
        """Rotate direction vectors such as velocity; translation is not applied."""
        v = np.column_stack([vx, vy]) @ self.R.T
        return v[:, 0], v[:, 1]

    def inverse_points(self, x, y):
        """Convert zone coordinates back into the original sensor coordinates."""
        p = (np.column_stack([x, y]) - self.T) @ self.R
        return p[:, 0], p[:, 1]


# =============================================================================
# DATA PREPARATION
# =============================================================================

def prepare(det: pd.DataFrame, cfg: dict, zone: Zone, tf: Transform) -> pd.DataFrame:
    """
    Prepare raw detections for TTC and PET analysis.

    Creates track identifiers, assigns one main class and traffic role to
    each track, calculates track statistics, transforms coordinates,
    fills missing velocities and removes observations outside the zone buffer.

    Returns:
        A prepared DataFrame containing the observations used by the detector.
    """
    det = det.copy()

    if cfg["track_key"] == "class_and_track_id":
        det["track"] = det.cls.astype(str) + ":" + det.track_id.astype(str)
    elif cfg["track_key"] == "track_id":
        det["track"] = det.track_id.astype(str)
    else:
        raise ValueError("track_key must be 'track_id' or 'class_and_track_id'")

    roles = cfg["roles"]
    known = det[~det.cls.isin(roles.get("unknown_labels", []))]

    # Assign each track its most frequently observed non-unknown class.
    cnt = known.groupby(["track", "cls"]).size().reset_index(name="n")
    main = cnt.sort_values(["track", "n"], ascending=[True, False]).drop_duplicates("track")
    det["track_cls"] = det.track.map(main.set_index("track").cls)

    # Convert the selected class into the configured traffic role.
    role_of = {**{c: "vru" for c in roles["vru"]}, **{c: "vehicle" for c in roles["vehicle"]},
               **{c: "separate" for c in roles.get("separate", [])}}
    det["role"] = det.track_cls.map(role_of)
    det = det[det.role.notna()].copy()

    # Track statistics are calculated before the zone-distance filter.
    # This preserves information about the track over the complete window.
    g = det.groupby("track")
    det["track_duration_s"] = det.track.map((g.t_ns.max() - g.t_ns.min()) / 1e9)
    det["track_n_obs"] = det.track.map(g.size())

    # Preserve original coordinates for later output and debugging.
    det["x_sensor"], det["y_sensor"] = det.x, det.y

    # Transform positions, velocities and orientations into the zone frame.
    det["x"], det["y"] = tf.points(det.x_sensor, det.y_sensor)
    det["vx"], det["vy"] = tf.vectors(det.vx, det.vy)
    det["yaw"] = det.yaw + tf.th

    det = fill_missing_velocity(det)
    det["speed"] = np.hypot(det.vx, det.vy)

    # Retain observations inside the zone or within its configured buffer.
    det = det[zone.distance(det.x.values, det.y.values) <= zone.buffer_m]

    return det.sort_values(["track", "t_ns"]).reset_index(drop=True)


def fill_missing_velocity(det: pd.DataFrame) -> pd.DataFrame:
    """
    Estimate missing velocity components from consecutive track positions.

    Reported sensor velocity is retained wherever available. Missing values
    are estimated using a central difference based on the previous and next
    observations of the same track.

    Remaining unavailable values are set to zero.
    """
    miss = det.vx.isna() | det.vy.isna()

    if not miss.any():
        return det

    det = det.sort_values(["track", "t_ns"])
    g = det.groupby("track")

    # Central difference:
    # velocity = (next position - previous position) /
    #            (next timestamp - previous timestamp).
    dt = (g.t_ns.shift(-1) - g.t_ns.shift(1)) / 1e9
    dvx = (g.x.shift(-1) - g.x.shift(1)) / dt
    dvy = (g.y.shift(-1) - g.y.shift(1)) / dt

    det.loc[miss, "vx"] = dvx[miss]
    det.loc[miss, "vy"] = dvy[miss]
    det[["vx", "vy"]] = det[["vx", "vy"]].fillna(0.0)

    return det


# =============================================================================
# TIME-TO-COLLISION (TTC)
# =============================================================================

# These columns contain the information needed for each road user during
# VRU-vehicle pair creation and collision calculations.
PAIR_COLS = ["track", "track_cls", "role", "x", "y", "vx", "vy", "yaw", "L", "W", "speed",
             "track_duration_s", "track_n_obs", "score"]


def _boxes_overlap(ca, cb, ya, yb, La, Wa, Lb, Wb) -> np.ndarray:
    """
    Check whether two oriented rectangular bounding boxes overlap.

    Implements the Separating Axis Theorem (SAT).

    SAT checks four possible separating axes: the forward and perpendicular
    axes of both rectangles. If a separating axis exists, the rectangles do
    not overlap. If none exists, they overlap.

    The arguments support NumPy broadcasting for multiple object pairs
    and future time steps.
    """
    d = cb - ca

    # Unit direction vectors for the forward and perpendicular axes
    # of each oriented rectangle.
    ua = np.stack([np.cos(ya), np.sin(ya)], -1)
    va = np.stack([-np.sin(ya), np.cos(ya)], -1)
    ub = np.stack([np.cos(yb), np.sin(yb)], -1)
    vb = np.stack([-np.sin(yb), np.cos(yb)], -1)

    ok = np.ones(d.shape[:-1], bool)

    for ax in (ua, va, ub, vb):
        # Calculate each rectangle's projected half-width on the current axis.
        ra = np.abs(La / 2 * (ua * ax).sum(-1)) + np.abs(Wa / 2 * (va * ax).sum(-1))
        rb = np.abs(Lb / 2 * (ub * ax).sum(-1)) + np.abs(Wb / 2 * (vb * ax).sum(-1))

        # The rectangles overlap on this axis only if their projected
        # centre distance does not exceed the sum of their projected radii.
        ok &= np.abs((d * ax).sum(-1)) <= ra + rb

    return ok


def ttc_rows(det: pd.DataFrame, th: dict, chunk_frames: int = 400) -> pd.DataFrame:
    """
    Calculate TTC for every possible VRU-vehicle pair in matching frames.

    Two-stage collision detection:

    1. Bounding-circle pre-filter:
       Uses the relative-motion quadratic equation to eliminate pairs that
       cannot collide within the configured TTC horizon.

    2. Oriented bounding-box test:
       Projects both objects forward in time and checks whether their
       actual rectangular bounding boxes overlap.

    The first time step at which overlap occurs is recorded as TTC.

    Parameters:
        det: Prepared object observations.
        th: Threshold dictionary from the analysis configuration.
        chunk_frames: Number of frame timestamps processed in each batch.

    Returns:
        DataFrame containing individual TTC detections.
    """
    tmax, step = th["ttc_max_s"], th["ttc_step_s"]

    vru = det[det.role.isin(["vru", "separate"])][["t_ns"] + PAIR_COLS]
    veh = det[det.role == "vehicle"][["t_ns"] + PAIR_COLS]

    # Only timestamps containing both VRU and vehicle observations can
    # produce a pair for the TTC calculation.
    times = np.array(sorted(set(vru.t_ns) & set(veh.t_ns)))
    steps = np.arange(0, tmax + 1e-9, step)
    out = []

    for i in range(0, len(times), chunk_frames):
        tt = times[i:i + chunk_frames]

        # Pair every VRU with every vehicle observed at the same timestamp.
        p = vru[vru.t_ns.isin(tt)].merge(veh[veh.t_ns.isin(tt)], on="t_ns", suffixes=("_a", "_b"))

        if p.empty:
            continue

        # --- STAGE 1: BOUNDING-CIRCLE PRE-FILTER -----------------------------

        # Relative position and relative velocity of the two objects.
        dpx, dpy = p.x_b.values - p.x_a.values, p.y_b.values - p.y_a.values
        dvx, dvy = p.vx_b.values - p.vx_a.values, p.vy_b.values - p.vy_a.values

        # Combined bounding-circle radius: half the sum of both rectangle
        # diagonals. This provides a conservative preliminary collision test.
        R = 0.5 * (np.hypot(p.L_a, p.W_a) + np.hypot(p.L_b, p.W_b)).values

        # Expand |dp + dv*t|^2 = R^2 into the quadratic equation:
        # a*t^2 + b*t + c = 0.
        a = dvx ** 2 + dvy ** 2
        b = 2 * (dpx * dvx + dpy * dvy)
        c = dpx ** 2 + dpy ** 2 - R ** 2

        # A negative discriminant means there is no real collision solution.
        disc = b ** 2 - 4 * a * c

        with np.errstate(invalid="ignore", divide="ignore"):
            # Calculate the first possible circle-contact time.
            # If the circles already overlap, the contact time is zero.
            t_hit = np.where(c <= 0, 0.0, (-b - np.sqrt(np.maximum(disc, 0))) / (2 * a))

        # Retain pairs that already overlap or have a valid future circle
        # collision within the configured TTC horizon.
        cand = (c <= 0) | ((a > 0) & (disc >= 0) & (t_hit >= 0) & (t_hit <= tmax))
        p = p[cand].reset_index(drop=True)

        if p.empty:
            continue

        # --- STAGE 2: ORIENTED BOUNDING-BOX TEST -----------------------------

        # Reshape the time-step array to enable broadcasting over all pairs.
        S = steps[None, :, None]

        # Constant-velocity model:
        # future position = current position + velocity * elapsed time.
        ca = np.stack([p.x_a, p.y_a], -1)[:, None, :] + np.stack([p.vx_a, p.vy_a], -1)[:, None, :] * S
        cb = np.stack([p.x_b, p.y_b], -1)[:, None, :] + np.stack([p.vx_b, p.vy_b], -1)[:, None, :] * S

        # Helper for accessing an object's property with a broadcast-compatible shape.
        col = lambda s: p[s].values[:, None]  # noqa: E731

        # Test bounding-box overlap at every projected time step.
        hit = _boxes_overlap(ca, cb, col("yaw_a"), col("yaw_b"), col("L_a"), col("W_a"), col("L_b"), col("W_b"))

        anyhit = hit.any(1)

        if not anyhit.any():
            continue

        # Find the first projected time step at which each pair overlaps.
        k = hit.argmax(1)
        p["ttc_s"] = np.where(anyhit, steps[k], np.nan)

        rows = np.arange(len(p))

        # Estimate the conflict point as the midpoint of the two predicted
        # object centres at their first overlapping time step.
        p["conflict_x"] = (ca[rows, k, 0] + cb[rows, k, 0]) / 2
        p["conflict_y"] = (ca[rows, k, 1] + cb[rows, k, 1]) / 2

        # Record whether the boxes were already overlapping at time zero.
        p["overlap_now"] = hit[:, 0]

        out.append(p[anyhit])

    if not out:
        return pd.DataFrame()

    r = pd.concat(out, ignore_index=True)

    # Centre-to-centre distance at the original observation time.
    r["dist_m"] = np.hypot(r.x_b - r.x_a, r.y_b - r.y_a)

    return r


def ttc_events(rows: pd.DataFrame, th: dict) -> pd.DataFrame:
    """
    Group individual TTC detections into continuous events.

    Consecutive detections of the same VRU-vehicle pair belong to one event
    when the gap between them does not exceed event_gap_s.

    The frame with the lowest TTC represents the worst moment of the event.

    Returns:
        DataFrame with one row per grouped TTC event.
    """
    if rows.empty:
        return pd.DataFrame()

    r = rows.sort_values(["track_a", "track_b", "t_ns"]).copy()

    # A new event starts when either track changes or the time gap between
    # consecutive detections exceeds the configured event gap.
    new = (r.track_a != r.track_a.shift()) | (r.track_b != r.track_b.shift()) | \
          ((r.t_ns - r.t_ns.shift()) / 1e9 > th["event_gap_s"])

    # Cumulative sum assigns a sequential event number to each group.
    r["ev"] = new.cumsum()
    g = r.groupby("ev")

    # Select the observation with the minimum TTC in each event.
    worst = r.loc[g.ttc_s.idxmin()].set_index("ev")
    e = worst.copy()

    e["start_ns"], e["end_ns"] = g.t_ns.min(), g.t_ns.max()
    e["ttc_frames"] = g.size()
    e["min_centre_dist_m"] = g.dist_m.min()
    e["overlap_now"] = g.overlap_now.any()

    e = e.rename(columns={"t_ns": "worst_ns"})

    return e.reset_index(drop=True)


# =============================================================================
# POST-ENCROACHMENT TIME (PET)
# =============================================================================

def _segments(tr: pd.DataFrame, max_gap_s: float):
    """
    Convert consecutive track observations into movement line segments.

    A segment is retained only when the time between its two observations
    does not exceed max_gap_s.

    Returns:
        Starting positions, ending positions, starting times and ending times.
    """
    t = tr.t_ns.values
    xy = tr[["x", "y"]].values

    ok = np.diff(t) / 1e9 <= max_gap_s

    return xy[:-1][ok], xy[1:][ok], t[:-1][ok], t[1:][ok]


def pet_events(det: pd.DataFrame, zone: Zone, th: dict) -> pd.DataFrame:
    """
    Calculate PET for VRU-vehicle pairs whose observed paths cross inside the zone.

    PET is the absolute time difference between the VRU and vehicle passing
    the same path-intersection point.

    The function:
        1. Builds valid movement segments for each track.
        2. Filters possible pairs using their time and spatial ranges.
        3. Calculates intersections between their path segments.
        4. Interpolates the arrival time of each object.
        5. Calculates PET and retains valid crossings inside the zone.

    Returns:
        DataFrame containing the lowest-PET crossing for each pair.
    """
    pmax, gap = th["pet_max_s"], th["max_segment_gap_s"]
    pmax_ns = int(pmax * 1e9)

    tracks = {k: g for k, g in det.groupby("track")}

    # Track-level time and spatial ranges are used to eliminate pairs
    # that cannot plausibly cross within the PET search window.
    span = det.groupby("track").agg(role=("role", "first"), t0=("t_ns", "min"), t1=("t_ns", "max"),
                                    xmin=("x", "min"), xmax=("x", "max"), ymin=("y", "min"), ymax=("y", "max"))

    A = span[span.role.isin(["vru", "separate"])]
    B = span[span.role == "vehicle"]
    out = []

    for ka, a in A.iterrows():

        # Preliminary temporal and spatial overlap filter for vehicle tracks.
        m = (B.t0 <= a.t1 + pmax_ns) & (B.t1 >= a.t0 - pmax_ns) & (B.xmin <= a.xmax) & (B.xmax >= a.xmin) & \
            (B.ymin <= a.ymax) & (B.ymax >= a.ymin)

        if not m.any():
            continue

        SA = _segments(tracks[ka], gap)

        if len(SA[0]) == 0:
            continue

        for kb in B.index[m]:
            b = B.loc[kb]
            trb = tracks[kb]

            # Restrict the vehicle track to the period around the VRU's activity.
            trb = trb[(trb.t_ns >= a.t0 - pmax_ns) & (trb.t_ns <= a.t1 + pmax_ns)]
            Q0, Q1, tb0, tb1 = _segments(trb, gap)

            # Keep VRU segments whose time intervals are close enough to
            # the period when the vehicle was observed.
            sel = (SA[3] >= b.t0 - pmax_ns) & (SA[2] <= b.t1 + pmax_ns)
            P0, P1, ta0, ta1 = (s[sel] for s in SA)

            if len(Q0) == 0 or len(P0) == 0:
                continue

            r, s = P1 - P0, Q1 - Q0
            qp = Q0[None, :, :] - P0[:, None, :]

            # Calculate the 2D cross-product denominator used to determine
            # whether two finite line segments intersect.
            den = r[:, None, 0] * s[None, :, 1] - r[:, None, 1] * s[None, :, 0]

            with np.errstate(invalid="ignore", divide="ignore"):
                # u_a and u_b describe the fractional positions along the
                # VRU and vehicle segments where their intersection occurs.
                u_a = (qp[..., 0] * s[None, :, 1] - qp[..., 1] * s[None, :, 0]) / den
                u_b = (qp[..., 0] * r[:, None, 1] - qp[..., 1] * r[:, None, 0]) / den

            # Both fractional positions must lie between 0 and 1, and the
            # segments must not be parallel or collinear.
            hit = (den != 0) & (u_a >= 0) & (u_a <= 1) & (u_b >= 0) & (u_b <= 1)

            if not hit.any():
                continue

            i, j = np.nonzero(hit)

            # Interpolate each road user's arrival timestamp at the crossing.
            tA = ta0[i] + u_a[i, j] * (ta1[i] - ta0[i])
            tB = tb0[j] + u_b[i, j] * (tb1[j] - tb0[j])

            # Calculate the crossing point using the VRU segment.
            px = P0[i, 0] + u_a[i, j] * r[i, 0]
            py = P0[i, 1] + u_a[i, j] * r[i, 1]

            # PET is the absolute difference between the two arrival times.
            pet = np.abs(tB - tA) / 1e9

            # Only retain crossings inside the analysis zone and within
            # the configured maximum PET.
            keep = (pet <= pmax) & zone.inside(px, py)

            if not keep.any():
                continue

            # Select the valid crossing with the smallest PET.
            n = np.argmin(np.where(keep, pet, np.inf))

            out.append({"track_a": ka, "track_b": kb, "pet_s": pet[n], "pet_x": px[n], "pet_y": py[n],
                        "pet_t_vru_ns": int(tA[n]), "pet_t_vehicle_ns": int(tB[n]),
                        "first_at_point": "VRU" if tA[n] < tB[n] else "vehicle"})

    return pd.DataFrame(out)


# =============================================================================
# COMBINE TTC AND PET RESULTS
# =============================================================================

def _state_at(det: pd.DataFrame, track: str, t_ns: int) -> pd.Series:
    """
    Retrieve the observation of a track closest to a specified timestamp.

    Used to obtain object properties near the PET crossing times.
    """
    tr = det[det.track == track]
    return tr.iloc[int(np.abs(tr.t_ns.values - t_ns).argmin())]


def combine(det: pd.DataFrame, te: pd.DataFrame, pe: pd.DataFrame, zone: Zone, tf: Transform,
            th: dict, cfg: dict) -> pd.DataFrame:
    """
    Combine TTC and PET detections into one final event table.

    TTC events are retained only when their predicted conflict point lies
    inside the analysis zone.

    Matching PET events belonging to the same pair are merged with TTC events
    when their time intervals fall within merge_window_s.

    PET events that are not merged are added as separate events.

    The function then calculates severity, creates event IDs, formats
    timestamps, converts coordinates and selects the final output columns.
    """
    t0_ns = parse_time_ns(cfg["window_start"])
    rows = []

    # Only retain TTC events whose predicted conflict point is inside the zone.
    if not te.empty:
        te = te[zone.inside(te.conflict_x.values, te.conflict_y.values)]

    used_pet = set()

    for _, e in te.iterrows():
        row = {
            "track_vru": e.track_a, "class_vru": e.track_cls_a, "role_vru": e.role_a,
            "track_vehicle": e.track_b, "class_vehicle": e.track_cls_b,
            "start_ns": e.start_ns, "end_ns": e.end_ns, "worst_ns": e.worst_ns,
            "ttc_min_s": e.ttc_s, "ttc_frames": e.ttc_frames, "overlap_now": bool(e.overlap_now),
            "min_centre_dist_m": e.min_centre_dist_m, "x": e.conflict_x, "y": e.conflict_y,
            "speed_vru_ms": e.speed_a, "speed_vehicle_ms": e.speed_b,
            "rel_speed_ms": math.hypot(e.vx_b - e.vx_a, e.vy_b - e.vy_a),
            "angle_deg": _angle(e.vx_a, e.vy_a, e.vx_b, e.vy_b),
            "track_vru_duration_s": e.track_duration_s_a, "track_vehicle_duration_s": e.track_duration_s_b,
            "track_vru_n_obs": e.track_n_obs_a, "track_vehicle_n_obs": e.track_n_obs_b,
        }

        if not pe.empty:
            m = pe[(pe.track_a == e.track_a) & (pe.track_b == e.track_b)]

            # Define the permitted time interval for merging a PET event
            # with this TTC event.
            lo, hi = e.start_ns - th["merge_window_s"] * 1e9, e.end_ns + th["merge_window_s"] * 1e9

            m = m[(m[["pet_t_vru_ns", "pet_t_vehicle_ns"]].max(1) >= lo) &
                  (m[["pet_t_vru_ns", "pet_t_vehicle_ns"]].min(1) <= hi)]

            if len(m):
                p = m.iloc[0]
                used_pet.add(p.name)
                row.update(_pet_fields(p))

        rows.append(row)

    # Add PET events that were not already incorporated into TTC events.
    for idx, p in (pe.iterrows() if not pe.empty else []):
        if idx in used_pet:
            continue

        t_late = max(p.pet_t_vru_ns, p.pet_t_vehicle_ns)

        sa, sb = _state_at(det, p.track_a, p.pet_t_vru_ns), _state_at(det, p.track_b, p.pet_t_vehicle_ns)

        row = {
            "track_vru": p.track_a, "class_vru": sa.track_cls, "role_vru": sa.role,
            "track_vehicle": p.track_b, "class_vehicle": sb.track_cls,
            "start_ns": min(p.pet_t_vru_ns, p.pet_t_vehicle_ns), "end_ns": t_late, "worst_ns": t_late,
            "x": p.pet_x, "y": p.pet_y, "speed_vru_ms": sa.speed, "speed_vehicle_ms": sb.speed,
            "rel_speed_ms": math.hypot(sb.vx - sa.vx, sb.vy - sa.vy),
            "angle_deg": _angle(sa.vx, sa.vy, sb.vx, sb.vy),
            "track_vru_duration_s": sa.track_duration_s, "track_vehicle_duration_s": sb.track_duration_s,
            "track_vru_n_obs": sa.track_n_obs, "track_vehicle_n_obs": sb.track_n_obs,
        }

        row.update(_pet_fields(p))
        rows.append(row)

    ev = pd.DataFrame(rows)

    if ev.empty:
        return ev

    # TTC-only and PET-only events may not have all measurement columns.
    # Create missing columns so that the final table has a consistent schema.
    for c in ["ttc_min_s", "pet_s", "ttc_frames", "overlap_now", "min_centre_dist_m", "first_at_point", "pet_x", "pet_y"]:
        if c not in ev:
            ev[c] = np.nan

    # --- SEVERITY CLASSIFICATION ---------------------------------------------

    # Use the smaller available TTC or PET value as the event's worst measure.
    worst = ev[["ttc_min_s", "pet_s"]].min(axis=1)

    # Apply the configured severity thresholds in priority order.
    ev["severity"] = np.select(
        [worst < th["serious_s"], (ev.ttc_min_s <= th["ttc_max_s"]) | (ev.pet_s <= th["pet_near_miss_s"])],
        ["serious", "conflict"], default="interaction")

    # Events classified as serious or conflict are marked as near misses.
    ev["near_miss"] = ev.severity != "interaction"

    # Identify whether an event was detected by TTC, PET or both.
    ev["detected_by"] = np.select([ev.ttc_min_s.notna() & ev.pet_s.notna(), ev.ttc_min_s.notna()],
                                  ["TTC+PET", "TTC"], default="PET")

    ev["group"] = np.where(ev.role_vru == "separate", "separate: " + ev.class_vru + " vs vehicle", "VRU vs vehicle")
    ev["pair_type"] = ev.class_vru + " - " + ev.class_vehicle

    # --- TIMESTAMPS AND COORDINATES -----------------------------------------

    ev = ev.sort_values("worst_ns").reset_index(drop=True)

    # Generate sequential event IDs, prefixed with the sensor name.
    ev.insert(0, "event_id", [f"{cfg['name']}-{i + 1:04d}" for i in range(len(ev))])

    tz = window_tz(cfg)

    # Convert event timestamps from nanoseconds into readable local times.
    for c in ["start_ns", "end_ns", "worst_ns"]:
        ev[c.replace("_ns", "_time")] = ev[c].map(lambda v: fmt_time(v, tz))

    # Calculate event time relative to the beginning of the analysis window.
    ev["worst_s_from_window_start"] = (ev.worst_ns - t0_ns) / 1e9

    # Add corresponding camera timestamps using the configured clock offsets.
    for cam, off in cfg.get("video_clocks", {}).items():
        ev[f"camera_clock_{cam}"] = (ev.worst_ns + off * 1e9).map(lambda v: fmt_time(v, tz))

    # Store event positions in both the common zone frame and original
    # sensor coordinate system.
    ev["x_sensor"], ev["y_sensor"] = tf.inverse_points(ev.x.values, ev.y.values)
    ev["sensor"] = cfg.get("label", cfg["name"])

    # Select the final output columns in a consistent order.
    cols = ["event_id", "sensor", "severity", "near_miss", "detected_by", "group", "pair_type",
            "worst_time", "start_time", "end_time", "worst_s_from_window_start",
            *[c for c in ev if c.startswith("camera_clock_")],
            "class_vru", "track_vru", "class_vehicle", "track_vehicle",
            "ttc_min_s", "pet_s", "first_at_point", "min_centre_dist_m", "speed_vru_ms", "speed_vehicle_ms",
            "rel_speed_ms", "angle_deg", "x", "y", "x_sensor", "y_sensor", "ttc_frames", "overlap_now",
            "track_vru_duration_s", "track_vehicle_duration_s", "track_vru_n_obs", "track_vehicle_n_obs",
            "worst_ns"]

    return ev[cols]


def _pet_fields(p) -> dict:
    """
    Extract PET measurements and crossing-point information from a PET event.

    Used by combine() to avoid repeating the same field mapping.
    """
    return {"pet_s": p.pet_s, "first_at_point": p.first_at_point, "pet_x": p.pet_x, "pet_y": p.pet_y}


def _angle(ax, ay, bx, by) -> float:
    """
    Calculate the angle between two movement-direction vectors in degrees.

    Interpretation:
        0 degrees   = same direction.
        90 degrees  = perpendicular directions.
        180 degrees = opposite directions.

    Returns NaN if either object is moving slower than 0.3 m/s because
    its movement direction is considered unreliable.
    """
    if math.hypot(ax, ay) < 0.3 or math.hypot(bx, by) < 0.3:
        return float("nan")

    d = math.degrees(math.atan2(by, bx) - math.atan2(ay, ax))

    # Normalize the angular difference to the range 0-180 degrees.
    return abs((d + 180) % 360 - 180)


def fmt_time(ns, tz) -> str:
    """
    Format a Unix nanosecond timestamp as local clock time.

    Output format:
        HH:MM:SS.s

    The timezone comes from the configured analysis window.
    """
    from datetime import timedelta

    # Separate whole seconds from the remaining fractional microseconds.
    d = datetime.fromtimestamp(int(ns) // 10**9, tz) + timedelta(microseconds=(int(ns) % 10**9) // 1000)

    return d.strftime("%H:%M:%S.%f")[:-5]


def window_tz(cfg: dict):
    """
    Extract the timezone from the configured analysis-window start timestamp.

    Used to display event times in the same timezone as the analysis window.
    """
    return datetime.fromisoformat(cfg["window_start"]).tzinfo