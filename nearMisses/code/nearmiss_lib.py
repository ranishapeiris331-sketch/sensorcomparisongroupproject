"""Near-miss detection between VRUs and motor vehicles for ONE sensor's object list.

Sensor-agnostic: works on any object list with the K305 JSON schema
  frames[] -> {frame_timestamp{seconds, nanosec}, objects[] ->
               {track_id, class_name, score, bounding_box{position{x,y,z}, yaw, scale{x,y,z}}, velocity{x,y}}}
Everything sensor-specific (files, window, track key, frame transform, class roles) comes from a config.

Measures (surrogate safety measures, thresholds from configs/analysis.toml, defaults as in FHWA SSAM):
  TTC  Time-to-Collision: both road users keep their current velocity; time until their boxes touch.
  PET  Post-Encroachment Time: time between the two road users passing the point where their paths cross.

Version 1 deliberately has NO plausibility filters (duplicates, ghost tracks, short tracks, ...).
Raw data is only read, never modified.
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

# =============================================================================== config


def load_config(sensor_cfg: str | Path, analysis_cfg: str | Path) -> dict:
    """Shared analysis settings, then the sensor config on top (a section in the sensor file replaces
    the same keys of that section in the analysis file)."""
    with open(analysis_cfg, "rb") as fh:
        cfg = tomllib.load(fh)
    with open(sensor_cfg, "rb") as fh:
        sen = tomllib.load(fh)
    for k, v in sen.items():
        if isinstance(v, dict) and isinstance(cfg.get(k), dict):
            cfg[k] = {**cfg[k], **v}
        else:
            cfg[k] = v
    for k in ("name", "files", "window_start", "window_end", "track_key", "transform"):
        if k not in cfg:
            raise ValueError(f"config is missing '{k}'")
    return cfg


def parse_time_ns(s: str) -> int:
    d = datetime.fromisoformat(s)
    if d.tzinfo is None:
        raise ValueError(f"time '{s}' needs a UTC offset, e.g. 2026-10-29T07:34:00+01:00")
    return int(round(d.timestamp() * 1e9))


# =============================================================================== loading


def expand_files(patterns: list[str]) -> list[str]:
    """Glob patterns; 'archive.zip::member_pattern' selects members inside a zip."""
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
    if "::" in p:
        zp, member = p.split("::", 1)
        with zipfile.ZipFile(zp) as z:
            return json.loads(z.read(member))
    with open(p) as fh:
        return json.load(fh)


def load_object_list(files: list[str], t0_ns: int, t1_ns: int) -> tuple[pd.DataFrame, np.ndarray]:
    """All observations in [t0, t1). Repeated frame timestamps: the first copy is kept.
    Returns (detections, sorted unique frame times in the window)."""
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
    """How much of the window the data really covers (never shift the window, report coverage)."""
    if len(frame_ns) == 0:
        return {"frames": 0, "covered_s": 0.0}
    dt = np.diff(frame_ns) / 1e9
    nominal = float(np.median(dt)) if len(dt) else 0.1
    gap_mask = dt > max(1.0, 3 * nominal)  # "uncovered" = no frame for more than 1 s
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


# =============================================================================== geometry


@dataclass
class Zone:
    polygon: np.ndarray            # (n, 2) zone frame
    buffer_m: float
    path: MplPath = field(init=False)

    def __post_init__(self):
        self.polygon = np.asarray(self.polygon, float)
        self.path = MplPath(self.polygon)

    def inside(self, x, y) -> np.ndarray:
        return self.path.contains_points(np.column_stack([x, y]))

    def distance(self, x, y) -> np.ndarray:
        """0 inside, else distance to the polygon edge (m)."""
        p = np.column_stack([x, y]).astype(float)
        a, b = self.polygon, np.roll(self.polygon, -1, axis=0)
        ab = b - a
        t = np.clip(((p[:, None, :] - a) * ab).sum(-1) / (ab ** 2).sum(-1), 0, 1)
        d = np.hypot(*(p[:, None, :] - (a + t[..., None] * ab)).transpose(2, 0, 1)).min(1)
        return np.where(self.inside(x, y), 0.0, d)


class Transform:
    """p_zone = R * p_sensor + shift (rigid: distances, speeds, TTC and PET are unchanged)."""

    def __init__(self, rotation_deg: float, shift):
        th = math.radians(rotation_deg)
        self.th = th
        self.R = np.array([[math.cos(th), -math.sin(th)], [math.sin(th), math.cos(th)]])
        self.T = np.asarray(shift, float)

    def points(self, x, y):
        p = np.column_stack([x, y]) @ self.R.T + self.T
        return p[:, 0], p[:, 1]

    def vectors(self, vx, vy):
        v = np.column_stack([vx, vy]) @ self.R.T
        return v[:, 0], v[:, 1]

    def inverse_points(self, x, y):
        p = (np.column_stack([x, y]) - self.T) @ self.R
        return p[:, 0], p[:, 1]


# =============================================================================== preparation


def prepare(det: pd.DataFrame, cfg: dict, zone: Zone, tf: Transform) -> pd.DataFrame:
    """Track key, one class per track, role, zone frame, keep only VRU/vehicle near the zone."""
    det = det.copy()
    if cfg["track_key"] == "class_and_track_id":
        det["track"] = det.cls.astype(str) + ":" + det.track_id.astype(str)
    elif cfg["track_key"] == "track_id":
        det["track"] = det.track_id.astype(str)
    else:
        raise ValueError("track_key must be 'track_id' or 'class_and_track_id'")

    roles = cfg["roles"]
    known = det[~det.cls.isin(roles.get("unknown_labels", []))]
    cnt = known.groupby(["track", "cls"]).size().reset_index(name="n")
    main = cnt.sort_values(["track", "n"], ascending=[True, False]).drop_duplicates("track")
    det["track_cls"] = det.track.map(main.set_index("track").cls)  # NaN = never classified -> dropped
    role_of = {**{c: "vru" for c in roles["vru"]}, **{c: "vehicle" for c in roles["vehicle"]},
               **{c: "separate" for c in roles.get("separate", [])}}
    det["role"] = det.track_cls.map(role_of)
    det = det[det.role.notna()].copy()

    # track stats over the whole window (before the zone filter), useful for later plausibility filters
    g = det.groupby("track")
    det["track_duration_s"] = det.track.map((g.t_ns.max() - g.t_ns.min()) / 1e9)
    det["track_n_obs"] = det.track.map(g.size())

    det["x_sensor"], det["y_sensor"] = det.x, det.y
    det["x"], det["y"] = tf.points(det.x_sensor, det.y_sensor)
    det["vx"], det["vy"] = tf.vectors(det.vx, det.vy)
    det["yaw"] = det.yaw + tf.th
    det = fill_missing_velocity(det)
    det["speed"] = np.hypot(det.vx, det.vy)
    det = det[zone.distance(det.x.values, det.y.values) <= zone.buffer_m]
    return det.sort_values(["track", "t_ns"]).reset_index(drop=True)


def fill_missing_velocity(det: pd.DataFrame) -> pd.DataFrame:
    """Use the reported velocity; where it is missing, derive it from consecutive positions of the track."""
    miss = det.vx.isna() | det.vy.isna()
    if not miss.any():
        return det
    det = det.sort_values(["track", "t_ns"])
    g = det.groupby("track")
    dt = (g.t_ns.shift(-1) - g.t_ns.shift(1)) / 1e9
    dvx = (g.x.shift(-1) - g.x.shift(1)) / dt
    dvy = (g.y.shift(-1) - g.y.shift(1)) / dt
    det.loc[miss, "vx"] = dvx[miss]
    det.loc[miss, "vy"] = dvy[miss]
    det[["vx", "vy"]] = det[["vx", "vy"]].fillna(0.0)
    return det


# =============================================================================== TTC

PAIR_COLS = ["track", "track_cls", "role", "x", "y", "vx", "vy", "yaw", "L", "W", "speed",
             "track_duration_s", "track_n_obs", "score"]


def _boxes_overlap(ca, cb, ya, yb, La, Wa, Lb, Wb) -> np.ndarray:
    """Separating-axis test for two oriented rectangles (all arguments broadcast)."""
    d = cb - ca                                   # (..., 2)
    ua = np.stack([np.cos(ya), np.sin(ya)], -1)
    va = np.stack([-np.sin(ya), np.cos(ya)], -1)
    ub = np.stack([np.cos(yb), np.sin(yb)], -1)
    vb = np.stack([-np.sin(yb), np.cos(yb)], -1)
    ok = np.ones(d.shape[:-1], bool)
    for ax in (ua, va, ub, vb):
        ra = np.abs(La / 2 * (ua * ax).sum(-1)) + np.abs(Wa / 2 * (va * ax).sum(-1))
        rb = np.abs(Lb / 2 * (ub * ax).sum(-1)) + np.abs(Wb / 2 * (vb * ax).sum(-1))
        ok &= np.abs((d * ax).sum(-1)) <= ra + rb
    return ok


def ttc_rows(det: pd.DataFrame, th: dict, chunk_frames: int = 400) -> pd.DataFrame:
    """One row per (frame, VRU, vehicle) with TTC <= ttc_max_s.
    Step 1: bounding circles (radius = half box diagonal) give a fast, conservative pre-filter.
    Step 2: the oriented boxes are moved forward in steps of ttc_step_s; TTC = first step where they overlap."""
    tmax, step = th["ttc_max_s"], th["ttc_step_s"]
    vru = det[det.role.isin(["vru", "separate"])][["t_ns"] + PAIR_COLS]
    veh = det[det.role == "vehicle"][["t_ns"] + PAIR_COLS]
    times = np.array(sorted(set(vru.t_ns) & set(veh.t_ns)))
    steps = np.arange(0, tmax + 1e-9, step)
    out = []
    for i in range(0, len(times), chunk_frames):
        tt = times[i:i + chunk_frames]
        p = vru[vru.t_ns.isin(tt)].merge(veh[veh.t_ns.isin(tt)], on="t_ns", suffixes=("_a", "_b"))
        if p.empty:
            continue
        # --- circle pre-filter: solve |dp + dv t| = R for the first t >= 0
        dpx, dpy = p.x_b.values - p.x_a.values, p.y_b.values - p.y_a.values
        dvx, dvy = p.vx_b.values - p.vx_a.values, p.vy_b.values - p.vy_a.values
        R = 0.5 * (np.hypot(p.L_a, p.W_a) + np.hypot(p.L_b, p.W_b)).values
        a = dvx ** 2 + dvy ** 2
        b = 2 * (dpx * dvx + dpy * dvy)
        c = dpx ** 2 + dpy ** 2 - R ** 2
        disc = b ** 2 - 4 * a * c
        with np.errstate(invalid="ignore", divide="ignore"):
            t_hit = np.where(c <= 0, 0.0, (-b - np.sqrt(np.maximum(disc, 0))) / (2 * a))
        cand = (c <= 0) | ((a > 0) & (disc >= 0) & (t_hit >= 0) & (t_hit <= tmax))
        p = p[cand].reset_index(drop=True)
        if p.empty:
            continue
        # --- oriented boxes moved forward in time
        S = steps[None, :, None]
        ca = np.stack([p.x_a, p.y_a], -1)[:, None, :] + np.stack([p.vx_a, p.vy_a], -1)[:, None, :] * S
        cb = np.stack([p.x_b, p.y_b], -1)[:, None, :] + np.stack([p.vx_b, p.vy_b], -1)[:, None, :] * S
        col = lambda s: p[s].values[:, None]  # noqa: E731
        hit = _boxes_overlap(ca, cb, col("yaw_a"), col("yaw_b"), col("L_a"), col("W_a"), col("L_b"), col("W_b"))
        anyhit = hit.any(1)
        if not anyhit.any():
            continue
        k = hit.argmax(1)
        p["ttc_s"] = np.where(anyhit, steps[k], np.nan)
        rows = np.arange(len(p))
        p["conflict_x"] = (ca[rows, k, 0] + cb[rows, k, 0]) / 2
        p["conflict_y"] = (ca[rows, k, 1] + cb[rows, k, 1]) / 2
        p["overlap_now"] = hit[:, 0]
        out.append(p[anyhit])
    if not out:
        return pd.DataFrame()
    r = pd.concat(out, ignore_index=True)
    r["dist_m"] = np.hypot(r.x_b - r.x_a, r.y_b - r.y_a)
    return r


def ttc_events(rows: pd.DataFrame, th: dict) -> pd.DataFrame:
    """Consecutive TTC frames of one pair (gaps < event_gap_s) = one event; the worst frame describes it."""
    if rows.empty:
        return pd.DataFrame()
    r = rows.sort_values(["track_a", "track_b", "t_ns"]).copy()
    new = (r.track_a != r.track_a.shift()) | (r.track_b != r.track_b.shift()) | \
          ((r.t_ns - r.t_ns.shift()) / 1e9 > th["event_gap_s"])
    r["ev"] = new.cumsum()
    g = r.groupby("ev")
    worst = r.loc[g.ttc_s.idxmin()].set_index("ev")
    e = worst.copy()
    e["start_ns"], e["end_ns"] = g.t_ns.min(), g.t_ns.max()
    e["ttc_frames"] = g.size()
    e["min_centre_dist_m"] = g.dist_m.min()
    e["overlap_now"] = g.overlap_now.any()
    e = e.rename(columns={"t_ns": "worst_ns"})
    return e.reset_index(drop=True)


# =============================================================================== PET


def _segments(tr: pd.DataFrame, max_gap_s: float):
    t = tr.t_ns.values
    xy = tr[["x", "y"]].values
    ok = np.diff(t) / 1e9 <= max_gap_s
    return xy[:-1][ok], xy[1:][ok], t[:-1][ok], t[1:][ok]


def pet_events(det: pd.DataFrame, zone: Zone, th: dict) -> pd.DataFrame:
    """For every VRU-vehicle pair whose paths cross inside the zone: PET = |time VRU passed the crossing
    point - time vehicle passed it|. The crossing with the smallest PET is kept per pair."""
    pmax, gap = th["pet_max_s"], th["max_segment_gap_s"]
    pmax_ns = int(pmax * 1e9)
    tracks = {k: g for k, g in det.groupby("track")}
    span = det.groupby("track").agg(role=("role", "first"), t0=("t_ns", "min"), t1=("t_ns", "max"),
                                    xmin=("x", "min"), xmax=("x", "max"), ymin=("y", "min"), ymax=("y", "max"))
    A = span[span.role.isin(["vru", "separate"])]
    B = span[span.role == "vehicle"]
    out = []
    for ka, a in A.iterrows():
        # vehicles that exist within pet_max of this VRU and whose bounding boxes touch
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
            trb = trb[(trb.t_ns >= a.t0 - pmax_ns) & (trb.t_ns <= a.t1 + pmax_ns)]
            Q0, Q1, tb0, tb1 = _segments(trb, gap)
            # only VRU segments from around the time this vehicle was there
            sel = (SA[3] >= b.t0 - pmax_ns) & (SA[2] <= b.t1 + pmax_ns)
            P0, P1, ta0, ta1 = (s[sel] for s in SA)
            if len(Q0) == 0 or len(P0) == 0:
                continue
            r, s = P1 - P0, Q1 - Q0
            qp = Q0[None, :, :] - P0[:, None, :]
            den = r[:, None, 0] * s[None, :, 1] - r[:, None, 1] * s[None, :, 0]
            with np.errstate(invalid="ignore", divide="ignore"):
                u_a = (qp[..., 0] * s[None, :, 1] - qp[..., 1] * s[None, :, 0]) / den
                u_b = (qp[..., 0] * r[:, None, 1] - qp[..., 1] * r[:, None, 0]) / den
            hit = (den != 0) & (u_a >= 0) & (u_a <= 1) & (u_b >= 0) & (u_b <= 1)
            if not hit.any():
                continue
            i, j = np.nonzero(hit)
            tA = ta0[i] + u_a[i, j] * (ta1[i] - ta0[i])
            tB = tb0[j] + u_b[i, j] * (tb1[j] - tb0[j])
            px = P0[i, 0] + u_a[i, j] * r[i, 0]
            py = P0[i, 1] + u_a[i, j] * r[i, 1]
            pet = np.abs(tB - tA) / 1e9
            keep = (pet <= pmax) & zone.inside(px, py)
            if not keep.any():
                continue
            n = np.argmin(np.where(keep, pet, np.inf))
            out.append({"track_a": ka, "track_b": kb, "pet_s": pet[n], "pet_x": px[n], "pet_y": py[n],
                        "pet_t_vru_ns": int(tA[n]), "pet_t_vehicle_ns": int(tB[n]),
                        "first_at_point": "VRU" if tA[n] < tB[n] else "vehicle"})
    return pd.DataFrame(out)


# =============================================================================== combine


def _state_at(det: pd.DataFrame, track: str, t_ns: int) -> pd.Series:
    tr = det[det.track == track]
    return tr.iloc[int(np.abs(tr.t_ns.values - t_ns).argmin())]


def combine(det: pd.DataFrame, te: pd.DataFrame, pe: pd.DataFrame, zone: Zone, tf: Transform,
            th: dict, cfg: dict) -> pd.DataFrame:
    """TTC events (conflict point inside the zone) + PET events -> one table, one row per event."""
    t0_ns = parse_time_ns(cfg["window_start"])
    rows = []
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
            lo, hi = e.start_ns - th["merge_window_s"] * 1e9, e.end_ns + th["merge_window_s"] * 1e9
            m = m[(m[["pet_t_vru_ns", "pet_t_vehicle_ns"]].max(1) >= lo) &
                  (m[["pet_t_vru_ns", "pet_t_vehicle_ns"]].min(1) <= hi)]
            if len(m):
                p = m.iloc[0]
                used_pet.add(p.name)
                row.update(_pet_fields(p))
        rows.append(row)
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
    for c in ["ttc_min_s", "pet_s", "ttc_frames", "overlap_now", "min_centre_dist_m", "first_at_point", "pet_x", "pet_y"]:
        if c not in ev:
            ev[c] = np.nan

    # severity
    worst = ev[["ttc_min_s", "pet_s"]].min(axis=1)
    ev["severity"] = np.select(
        [worst < th["serious_s"], (ev.ttc_min_s <= th["ttc_max_s"]) | (ev.pet_s <= th["pet_near_miss_s"])],
        ["serious", "conflict"], default="interaction")
    ev["near_miss"] = ev.severity != "interaction"
    ev["detected_by"] = np.select([ev.ttc_min_s.notna() & ev.pet_s.notna(), ev.ttc_min_s.notna()],
                                  ["TTC+PET", "TTC"], default="PET")
    ev["group"] = np.where(ev.role_vru == "separate", "separate: " + ev.class_vru + " vs vehicle", "VRU vs vehicle")
    ev["pair_type"] = ev.class_vru + " - " + ev.class_vehicle

    # time columns
    ev = ev.sort_values("worst_ns").reset_index(drop=True)
    ev.insert(0, "event_id", [f"{cfg['name']}-{i + 1:04d}" for i in range(len(ev))])
    tz = window_tz(cfg)
    for c in ["start_ns", "end_ns", "worst_ns"]:
        ev[c.replace("_ns", "_time")] = ev[c].map(lambda v: fmt_time(v, tz))
    ev["worst_s_from_window_start"] = (ev.worst_ns - t0_ns) / 1e9
    for cam, off in cfg.get("video_clocks", {}).items():
        ev[f"camera_clock_{cam}"] = (ev.worst_ns + off * 1e9).map(lambda v: fmt_time(v, tz))
    ev["x_sensor"], ev["y_sensor"] = tf.inverse_points(ev.x.values, ev.y.values)
    ev["sensor"] = cfg.get("label", cfg["name"])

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
    return {"pet_s": p.pet_s, "first_at_point": p.first_at_point, "pet_x": p.pet_x, "pet_y": p.pet_y}


def _angle(ax, ay, bx, by) -> float:
    """Angle between the two movement directions (0 = same direction, 180 = head-on)."""
    if math.hypot(ax, ay) < 0.3 or math.hypot(bx, by) < 0.3:
        return float("nan")  # one of them (almost) stands still
    d = math.degrees(math.atan2(by, bx) - math.atan2(ay, ax))
    return abs((d + 180) % 360 - 180)


def fmt_time(ns, tz) -> str:
    """Local clock time with 0.1 s, in the time zone of the configured window."""
    from datetime import timedelta
    d = datetime.fromtimestamp(int(ns) // 10**9, tz) + timedelta(microseconds=(int(ns) % 10**9) // 1000)
    return d.strftime("%H:%M:%S.%f")[:-5]


def window_tz(cfg: dict):
    return datetime.fromisoformat(cfg["window_start"]).tzinfo
