"""Proof that the near-miss detection works: made-up scenes with KNOWN answers, run through the real pipeline.

What it does
  1. Builds 12 synthetic traffic scenes (6 that must be detected, 6 that must NOT be detected). The expected
     TTC / PET of every scene follows from simple physics (see the descriptions in SCENES).
  2. Writes them as object-list JSON files in the same format as the sensors, in two styles:
       ouster_style  zone (Ouster) frame, unique track IDs, every 9th frame dropped (~8.9 Hz, like Ouster),
                     the pedestrian of S01 starts as "Unknown" (like Ouster tracks do)
       nse_style     NSE coordinate frame (rotated ~171 deg, shifted), track IDs numbered per class
  3. Runs the UNCHANGED pipeline (run_near_miss.run) on both files with the normal configs/analysis.toml.
  4. Compares detected vs expected per scene and writes a report + a picture of every scene.

Run:   /home/arman/Projects/Data29OctVRU/.venv/bin/python validate_synthetic.py
Output: ../outputs/synthetic_validation/
          validation_report.md / .csv   expected vs detected, PASS / FAIL per scene and style
          scene_gallery.png             one panel per scene: paths, boxes at the key moment, detected conflict point
          ouster_style/, nse_style/     the normal pipeline outputs (events.csv, map.png, ...) + data + config
Exit code 0 = all scenes pass, 1 = at least one fails.
"""
from __future__ import annotations

import json
import math
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import nearmiss_lib as nm  # noqa: E402
import run_near_miss as runner  # noqa: E402

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent
OUT = PROJECT / "outputs" / "synthetic_validation"
ANALYSIS_CFG = PROJECT / "configs" / "analysis.toml"

WINDOW_START = "2026-10-29T09:00:00+01:00"   # synthetic time, no real data at this time is used
WINDOW_END = "2026-10-29T09:05:00+01:00"
SLOT_S = 20.0          # each scene gets its own 20 s slot, so scenes cannot interact
KEY_S = 10.0           # the key moment of a scene is 10 s into its slot
DT = 0.1               # 10 Hz
TOL_S = 0.1            # tolerance for TTC / PET (TTC step 0.05 s, frames every 0.1 s)

# NSE-style frame = the real NSE transform, so the NSE data path is tested too
with open(PROJECT / "configs" / "nse.toml", "rb") as fh:
    import tomllib
    _nse = tomllib.load(fh)
NSE_ROT, NSE_SHIFT = _nse["transform"]["rotation_deg"], _nse["transform"]["shift"]

SIZE = {"Pedestrian": (0.6, 0.6), "Cyclist": (1.8, 0.7), "Motorcycle": (2.0, 0.8), "Car": (4.5, 1.8),
        "Van": (5.2, 2.0), "Truck": (9.0, 2.6), "Bus": (12.0, 2.6), "tram": (30.0, 2.6)}
CENTRE = np.array([9.7, 10.1])   # middle of the zone (zone frame)


# =============================================================================== scene building blocks


@dataclass
class Track:
    cls: str
    states: callable            # tau (s from key moment, array) -> dict of arrays x, y, vx, vy, yaw
    t_from: float = -6.0
    t_to: float = 6.0


@dataclass
class Scene:
    sid: str
    title: str
    how: str                    # physics behind the expected numbers
    tracks: list
    expect_event: bool
    expect: dict = field(default_factory=dict)   # severity, detected_by, pair_type, group, ttc, pet, first
    centre: np.ndarray = field(default_factory=lambda: CENTRE.copy())


def unit(deg):
    return np.array([math.cos(math.radians(deg)), math.sin(math.radians(deg))])


def standing(pos, yaw_deg):
    def f(tau):
        n = len(tau)
        return dict(x=np.full(n, pos[0]), y=np.full(n, pos[1]), vx=np.zeros(n), vy=np.zeros(n),
                    yaw=np.full(n, math.radians(yaw_deg)))
    return f


def moving(pos_at_key, heading_deg, speed):
    d = unit(heading_deg)
    def f(tau):
        p = pos_at_key[None, :] + d[None, :] * speed * tau[:, None]
        n = len(tau)
        return dict(x=p[:, 0], y=p[:, 1], vx=np.full(n, d[0] * speed), vy=np.full(n, d[1] * speed),
                    yaw=np.full(n, math.radians(heading_deg)))
    return f


def braking(stop_centre, heading_deg, v0, decel, v_at_key):
    """Drives at v0, brakes at `decel`, stops at stop_centre. The speed is v_at_key at tau = 0."""
    d = unit(heading_deg)
    t_brake = -(v0 - v_at_key) / decel
    t_stop = t_brake + v0 / decel
    def f(tau):
        v = np.where(tau < t_brake, v0, np.clip(v0 - decel * (tau - t_brake), 0, None))
        rest = np.where(tau < t_brake, v0 ** 2 / (2 * decel) + v0 * (t_brake - tau), v ** 2 / (2 * decel))
        rest = np.where(tau >= t_stop, 0.0, rest)
        p = stop_centre[None, :] - d[None, :] * rest[:, None]
        return dict(x=p[:, 0], y=p[:, 1], vx=d[0] * v, vy=d[1] * v, yaw=np.full(len(tau), math.radians(heading_deg)))
    return f


def crossing_pair(c, vru_cls, vru_speed, veh_cls, veh_speed, vru_time_at_point, veh_time_at_point):
    """VRU walks/rides north (+y) through point c, vehicle drives west (-x) through c."""
    vru = Track(vru_cls, moving(c - unit(90) * vru_speed * vru_time_at_point, 90, vru_speed))
    veh = Track(veh_cls, moving(c - unit(180) * veh_speed * veh_time_at_point, 180, veh_speed))
    return [vru, veh]


def outside_point(zone: nm.Zone, dist=3.0):
    """A point `dist` m outside the middle of the zone's bottom-left edge, plus the outward direction."""
    a, b = zone.polygon[3], zone.polygon[0]                # (5,-7.7) -> (-7.1, 8.4)
    mid = (a + b) / 2
    e = (b - a) / np.linalg.norm(b - a)
    n = np.array([e[1], -e[0]])
    if zone.inside([mid[0] + n[0]], [mid[1] + n[1]])[0]:
        n = -n
    return mid + n * dist, n


def build_scenes(zone: nm.Zone) -> list[Scene]:
    c = CENTRE
    L = lambda k: SIZE[k][0] / 2  # noqa: E731  half length
    W = lambda k: SIZE[k][1] / 2  # noqa: E731  half width
    S = []

    # S01 car brakes towards a standing pedestrian, stops 1 m short.
    # gap(v) = 1 + v^2/(2a)  ->  TTC(v) = 1/v + v/(2a), minimum at v = sqrt(2a*1) = 4 m/s  ->  TTC = 0.5 s
    stop = c + unit(0) * (1.0 + L("Car") + L("Pedestrian"))
    S.append(Scene("S01", "Car brakes hard, stops 1 m before a pedestrian",
                   "v0 8 m/s, 8 m/s^2: TTC = 1/v + v/16, min 0.50 s at v = 4 m/s",
                   [Track("Pedestrian", standing(c, 0)), Track("Car", braking(stop, 180, 8.0, 8.0, 4.0))],
                   True, dict(severity="serious", detected_by="TTC", pair_type="Pedestrian - Car",
                              group="VRU vs vehicle", ttc=0.50)))

    # S02 bus brakes towards a standing cyclist (cyclist across the lane), stops 2.25 m short.
    # TTC(v) = 2.25/v + v/8, minimum at v = sqrt(18) = 4.24 m/s -> TTC = 1.06 s
    stop = c + unit(0) * (2.25 + L("Bus") + W("Cyclist"))
    S.append(Scene("S02", "Bus brakes, stops 2.25 m before a waiting cyclist",
                   "v0 8 m/s, 4 m/s^2: TTC = 2.25/v + v/8, min 1.06 s at v = 4.24 m/s",
                   [Track("Cyclist", standing(c, 90)), Track("Bus", braking(stop, 180, 8.0, 4.0, math.sqrt(18)))],
                   True, dict(severity="conflict", detected_by="TTC", pair_type="Cyclist - Bus",
                              group="VRU vs vehicle", ttc=1.06)))

    # S03 cyclist crosses 1.2 s before a van: paths cross, boxes never on collision course -> PET only
    S.append(Scene("S03", "Cyclist crosses 1.2 s in front of a van",
                   "cyclist 5 m/s, van 10 m/s; van reaches the crossing point 1.2 s after the cyclist",
                   crossing_pair(c, "Cyclist", 5.0, "Van", 10.0, 0.0, 1.2),
                   True, dict(severity="conflict", detected_by="PET", pair_type="Cyclist - Van",
                              group="VRU vs vehicle", pet=1.2, first="VRU")))

    # S04 truck passes, pedestrian crosses the same point 3.0 s later -> interaction (not a near miss)
    S.append(Scene("S04", "Pedestrian crosses 3.0 s after a truck passed",
                   "truck 8 m/s, pedestrian 1.4 m/s; PET 3.0 s is between 1.5 and 5 s",
                   crossing_pair(c, "Pedestrian", 1.4, "Truck", 8.0, 3.0, 0.0),
                   True, dict(severity="interaction", detected_by="PET", pair_type="Pedestrian - Truck",
                              group="VRU vs vehicle", pet=3.0, first="vehicle")))

    # S05 pedestrian only 0.3 s ahead of a car: the boxes really touch -> TTC 0 and PET 0.3
    S.append(Scene("S05", "Collision course: car arrives 0.3 s after a pedestrian",
                   "pedestrian 1.4 m/s is only 0.42 m past the point when the car centre arrives -> boxes touch",
                   crossing_pair(c, "Pedestrian", 1.4, "Car", 10.0, 0.0, 0.3),
                   True, dict(severity="serious", detected_by="TTC+PET", pair_type="Pedestrian - Car",
                              group="VRU vs vehicle", ttc=0.0, pet=0.3, first="VRU")))

    # S06 like S03 but a Motorcycle -> must land in the separate group
    S.append(Scene("S06", "Motorcycle crosses 1.2 s in front of a car (separate group)",
                   "as S03; Motorcycle is reported as its own group",
                   crossing_pair(c, "Motorcycle", 5.0, "Car", 10.0, 0.0, 1.2),
                   True, dict(severity="conflict", detected_by="PET", pair_type="Motorcycle - Car",
                              group="separate: Motorcycle vs vehicle", pet=1.2, first="VRU")))

    # ---------------- must NOT be detected
    side = c + unit(90) * 2.5
    S.append(Scene("S07", "Car passes a pedestrian at 2.5 m (safe)",
                   "1.3 m between the boxes, paths never cross (bounding circles would overlap: boxes are needed)",
                   [Track("Pedestrian", standing(c, 0)), Track("Car", moving(side, 180, 10.0))], False))

    p_out, n_out = outside_point(zone)
    heading = math.degrees(math.atan2(-n_out[1], -n_out[0]))     # car comes from further outside
    stop = p_out + n_out * (1.0 + L("Car") + L("Pedestrian"))
    S.append(Scene("S08", "Same as S01 but 3 m outside the zone",
                   "TTC 0.5 s, but the conflict point is outside the zone -> not counted",
                   [Track("Pedestrian", standing(p_out, 0)), Track("Car", braking(stop, heading, 8.0, 8.0, 4.0))],
                   False, centre=p_out))

    S.append(Scene("S09", "Two pedestrians walk straight into each other",
                   "VRU vs VRU is not analysed",
                   [Track("Pedestrian", moving(c - unit(0) * 0.4, 0, 1.4)),
                    Track("Pedestrian", moving(c + unit(0) * 0.4, 180, 1.4))], False))

    S.append(Scene("S10", "Car and bus cross 1.0 s apart",
                   "vehicle vs vehicle is not analysed",
                   [Track("Car", moving(c, 90, 10.0)), Track("Bus", moving(c - unit(180) * 10.0, 180, 10.0))], False))

    S.append(Scene("S11", "Tram crosses 1.2 s after a pedestrian",
                   "'tram' is not in the vehicle roles of configs/analysis.toml -> ignored",
                   crossing_pair(c, "Pedestrian", 1.4, "tram", 8.0, 0.0, 1.2), False))

    S.append(Scene("S12", "Pedestrian crosses 7 s after a car",
                   "car passes the point 3.5 s before, pedestrian 3.5 s after the key moment: PET 7 s > 5 s limit",
                   crossing_pair(c, "Pedestrian", 1.4, "Car", 8.0, 3.5, -3.5), False))
    for s in S:
        for tr in s.tracks:
            tr.t_from, tr.t_to = -6.0, 6.0
    return S


# =============================================================================== write object lists


def frame_times(t0_ns, t1_ns):
    n = int(round((t1_ns - t0_ns) / 1e9 / DT))
    return t0_ns + (np.arange(n) * DT * 1e9).astype(np.int64)


def write_object_list(scenes, style: str, path: Path):
    """Same JSON schema as the sensors. Returns {(scene, track index): track id as written}."""
    t0, t1 = nm.parse_time_ns(WINDOW_START), nm.parse_time_ns(WINDOW_END)
    times = frame_times(t0, t1)
    if style == "ouster_style":
        times = np.delete(times, np.arange(8, len(times), 9))      # drop every 9th frame (~8.9 Hz)
        tf = None
    else:
        tf = nm.Transform(NSE_ROT, NSE_SHIFT)
    tz = datetime.fromisoformat(WINDOW_START).tzinfo
    objs_by_t = {int(t): [] for t in times}
    ids, next_id, per_class = {}, 1000, {}
    for k, s in enumerate(scenes):
        key_ns = t0 + int((k * SLOT_S + KEY_S) * 1e9)
        for j, tr in enumerate(s.tracks):
            if style == "ouster_style":
                tid = next_id
                next_id += 1
            else:
                per_class[tr.cls] = per_class.get(tr.cls, 0) + 1   # IDs per class: the same number repeats
                tid = per_class[tr.cls]
            ids[(s.sid, j)] = tid
            tt = times[(times >= key_ns + tr.t_from * 1e9) & (times <= key_ns + tr.t_to * 1e9)]
            tau = (tt - key_ns) / 1e9
            st = tr.states(tau)
            x, y, vx, vy, yaw = st["x"], st["y"], st["vx"], st["vy"], st["yaw"]
            if tf is not None:                                      # zone frame -> NSE frame
                x, y = tf.inverse_points(x, y)
                v = np.column_stack([vx, vy]) @ tf.R
                vx, vy = v[:, 0], v[:, 1]
                yaw = yaw - tf.th
            Lx, Wy = SIZE[tr.cls]
            for n, t in enumerate(tt):
                cls = tr.cls
                if style == "ouster_style" and s.sid == "S01" and tr.cls == "Pedestrian" and n < 5:
                    cls = "Unknown"                                 # Ouster tracks start as Unknown
                objs_by_t[int(t)].append({
                    "track_id": tid, "class_name": cls, "score": 0.9,
                    "bounding_box": {"position": {"x": float(x[n]), "y": float(y[n]), "z": 0.0},
                                     "yaw": float(yaw[n]), "scale": {"x": Lx, "y": Wy, "z": 1.7}},
                    "velocity": {"x": float(vx[n]), "y": float(vy[n])}})
    frames = []
    for t in times:
        t = int(t)
        frames.append({"frame_timestamp": {"seconds": t // 10**9, "nanosec": t % 10**9},
                       "timestamp_local": nm.fmt_time(t, tz), "objects": objs_by_t[t]})
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"intersection_id": "SYNTHETIC", "frames": frames}))
    return ids


def write_config(style: str, data_path: Path, path: Path):
    if style == "ouster_style":
        tr = 'rotation_deg = 0.0\nshift = [0.0, 0.0]\nsensor_position = [-18.0, 3.5]'
        key = "track_id"
    else:
        tr = f'rotation_deg = {NSE_ROT}\nshift = [{NSE_SHIFT[0]}, {NSE_SHIFT[1]}]\nsensor_position = [0.0, 0.0]'
        key = "class_and_track_id"
    path.write_text(f'''# written by validate_synthetic.py
name = "synthetic_{style}"
label = "Synthetic test data ({style.replace('_', ' ')})"
files = ["{data_path}"]
window_start = "{WINDOW_START}"
window_end = "{WINDOW_END}"
track_key = "{key}"

[transform]
{tr}
''')


# =============================================================================== compare


def evaluate(scenes, events: pd.DataFrame, style: str) -> pd.DataFrame:
    t0 = nm.parse_time_ns(WINDOW_START)
    rows = []
    for k, s in enumerate(scenes):
        a, b = t0 + int(k * SLOT_S * 1e9), t0 + int((k + 1) * SLOT_S * 1e9)
        ev = events[(events.worst_ns >= a) & (events.worst_ns < b)] if len(events) else events
        checks, got = [], ev.iloc[0] if len(ev) else None
        if not s.expect_event:
            checks.append(("no event", len(ev) == 0, f"{len(ev)} event(s)"))
        else:
            checks.append(("exactly one event", len(ev) == 1, f"{len(ev)} event(s)"))
            if got is not None:
                e = s.expect
                for name, col in [("severity", "severity"), ("detected_by", "detected_by"),
                                  ("pair_type", "pair_type"), ("group", "group")]:
                    checks.append((name, got[col] == e[name], str(got[col])))
                if "ttc" in e:
                    checks.append(("TTC", abs(got.ttc_min_s - e["ttc"]) <= TOL_S + 1e-9, f"{got.ttc_min_s:.2f} s"))
                if "pet" in e:
                    checks.append(("PET", abs(got.pet_s - e["pet"]) <= TOL_S + 1e-9, f"{got.pet_s:.2f} s"))
                if "first" in e:
                    checks.append(("first at point", got.first_at_point == e["first"], str(got.first_at_point)))
        ok = all(c[1] for c in checks)
        rows.append({
            "style": style, "scene": s.sid, "title": s.title,
            "expected": _expected_text(s), "detected": _detected_text(got) if got is not None else "nothing",
            "result": "PASS" if ok else "FAIL",
            "failed_checks": "; ".join(f"{n} (got {v})" for n, c, v in checks if not c),
            "event_id": got.event_id if got is not None else "",
            "x": got.x if got is not None else np.nan, "y": got.y if got is not None else np.nan,
        })
    return pd.DataFrame(rows)


def _expected_text(s: Scene) -> str:
    if not s.expect_event:
        return "nothing"
    e = s.expect
    parts = [e["severity"], e["pair_type"]]
    if "ttc" in e:
        parts.append(f"TTC {e['ttc']:.2f} s")
    if "pet" in e:
        parts.append(f"PET {e['pet']:.2f} s")
    return ", ".join(parts)


def _detected_text(g) -> str:
    parts = [g.severity, g.pair_type]
    if pd.notna(g.ttc_min_s):
        parts.append(f"TTC {g.ttc_min_s:.2f} s")
    if pd.notna(g.pet_s):
        parts.append(f"PET {g.pet_s:.2f} s")
    return ", ".join(parts)


# =============================================================================== gallery

VRU_C = runner.VRU_COLORS
VEH_C, IGN_C, TEXT, TEXT2 = "#4d4d4d", "#9c9c9c", "#191919", "#666666"
PASS_C, FAIL_C = "#008a17", "#c62828"


def box_outline(x, y, yaw, L, W):
    c, s = math.cos(yaw), math.sin(yaw)
    pts = np.array([[L / 2, W / 2], [-L / 2, W / 2], [-L / 2, -W / 2], [L / 2, -W / 2], [L / 2, W / 2]])
    return pts @ np.array([[c, s], [-s, c]]) + [x, y]


def gallery(scenes, report: pd.DataFrame, zone: nm.Zone, path: Path):
    ncol = 4
    nrow = math.ceil(len(scenes) / ncol)
    fig, axes = plt.subplots(nrow, ncol, figsize=(4.4 * ncol, 4.9 * nrow))
    poly = np.vstack([zone.polygon, zone.polygon[:1]])
    for ax, s in zip(axes.flat, scenes):
        tau = np.arange(-6, 6.001, 0.1)
        for tr in s.tracks:
            st = tr.states(tau)
            col = VRU_C.get(tr.cls, VEH_C if tr.cls in SIZE and tr.cls != "tram" else IGN_C)
            ls = "--" if tr.cls == "tram" else "-"
            ax.plot(st["x"], st["y"], color=col, lw=2, ls=ls, zorder=2)
            k = len(tau) // 2                                        # key moment (tau = 0)
            o = box_outline(st["x"][k], st["y"][k], st["yaw"][k], *SIZE[tr.cls])
            ax.fill(o[:, 0], o[:, 1], color=col, alpha=0.25, zorder=3)
            ax.plot(o[:, 0], o[:, 1], color=col, lw=1.2, zorder=3)
            if abs(st["vx"][k]) + abs(st["vy"][k]) > 0.1:            # arrow = direction of travel
                ax.annotate("", xy=(st["x"][k] + st["vx"][k] * 0.6, st["y"][k] + st["vy"][k] * 0.6),
                            xytext=(st["x"][k], st["y"][k]), arrowprops=dict(arrowstyle="->", color=col, lw=1.5),
                            zorder=4)
            if tr.cls not in ax.get_legend_handles_labels()[1]:
                ax.plot([], [], color=col, lw=2, ls=ls, label=tr.cls)
        ax.plot(poly[:, 0], poly[:, 1], color="#c62828", lw=1.5, zorder=1, label="zone edge")
        r = report[report.scene == s.sid]
        ro, rn = r[r["style"] == "ouster_style"].iloc[0], r[r["style"] == "nse_style"].iloc[0]
        if pd.notna(ro.x):
            ax.scatter(ro.x, ro.y, marker="x", s=110, c=TEXT, lw=2.5, zorder=6, label="detected (Ouster style)")
        if pd.notna(rn.x):
            ax.scatter(rn.x, rn.y, marker="o", s=170, facecolors="none", edgecolors=TEXT, lw=1.5, zorder=6,
                       label="detected (NSE style)")
        half = 14
        ax.set_xlim(s.centre[0] - half, s.centre[0] + half)
        ax.set_ylim(s.centre[1] - half, s.centre[1] + half)
        ax.set_aspect("equal")
        ax.grid(color="#eeeeee", lw=0.6)
        ax.tick_params(labelsize=7)
        both = "PASS" if (ro.result == "PASS" and rn.result == "PASS") else "FAIL"
        ax.set_title(f"{s.sid}  {both}\n{s.title}", fontsize=9.5, loc="left", color=TEXT)
        ax.text(0.02, 0.02, f"expected: {ro.expected}\ndetected: {ro.detected}",
                transform=ax.transAxes, fontsize=7.6, color=TEXT, va="bottom",
                bbox=dict(boxstyle="round,pad=0.3", fc="white", ec=PASS_C if both == "PASS" else FAIL_C, lw=1.5))
        ax.legend(loc="upper right", fontsize=6.5, frameon=True, framealpha=0.9)
    for ax in list(axes.flat)[len(scenes):]:
        ax.axis("off")
    n_pass = (report.result == "PASS").sum()
    fig.suptitle(f"Near-miss detection on made-up scenes with known answers: {n_pass} of {len(report)} checks "
                 f"pass (12 scenes x 2 data styles). Boxes = road users at the key moment, arrows = direction, "
                 f"x / o = detected conflict point", fontsize=11, x=0.01, ha="left", color=TEXT)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(path, dpi=130, facecolor="white")
    plt.close(fig)


# =============================================================================== main


def main() -> int:
    import tomllib  # noqa: F401
    with open(ANALYSIS_CFG, "rb") as fh:
        z = tomllib.load(fh)["zone"]
    zone = nm.Zone(z["polygon"], z["buffer_m"])
    scenes = build_scenes(zone)
    reports = []
    for style in ("ouster_style", "nse_style"):
        d = OUT / style
        data = d / "data" / f"synthetic_{style}.json"
        write_object_list(scenes, style, data)
        cfg_path = d / "config.toml"
        write_config(style, data, cfg_path)
        cfg = nm.load_config(cfg_path, ANALYSIS_CFG)
        print(f"\n######## {style}: running the normal pipeline on the synthetic data")
        runner.run(cfg, d, cfg_path)
        ev = pd.read_csv(d / "events.csv")
        reports.append(evaluate(scenes, ev, style))
    rep = pd.concat(reports, ignore_index=True)
    rep.drop(columns=["x", "y"]).to_csv(OUT / "validation_report.csv", index=False)
    gallery(scenes, rep, zone, OUT / "scene_gallery.png")
    write_markdown(scenes, rep)

    n_pass, n = int((rep.result == "PASS").sum()), len(rep)
    print(f"\n======== validation: {n_pass} of {n} scene checks PASS")
    print(rep[["style", "scene", "title", "expected", "detected", "result"]].to_string(index=False))
    if n_pass < n:
        print("\nFAILED:\n" + rep[rep.result == "FAIL"][["style", "scene", "failed_checks"]].to_string(index=False))
    print(f"\nreport: {OUT / 'validation_report.md'}\ngallery: {OUT / 'scene_gallery.png'}")
    return 0 if n_pass == n else 1


def write_markdown(scenes, rep):
    lines = ["# Near-miss detection: validation on made-up scenes", "",
             f"Generated by `code/validate_synthetic.py`. Each scene has a known answer from simple physics. "
             f"The data is written in the sensors' JSON format and run through the **unchanged** pipeline "
             f"(`run_near_miss.run`, `configs/analysis.toml`), in two styles: Ouster style (zone frame, every 9th "
             f"frame dropped, track starts as Unknown) and NSE style (NSE frame, track IDs per class). "
             f"Tolerance for TTC and PET: ±{TOL_S} s.", "",
             f"**Result: {int((rep.result == 'PASS').sum())} of {len(rep)} checks pass.**", "",
             "| Scene | What happens | Why (physics) | Expected | Detected (Ouster style) | Detected (NSE style) | Result |",
             "|---|---|---|---|---|---|---|"]
    for s in scenes:
        o = rep[(rep.scene == s.sid) & (rep["style"] == "ouster_style")].iloc[0]
        n = rep[(rep.scene == s.sid) & (rep["style"] == "nse_style")].iloc[0]
        res = "PASS" if o.result == n.result == "PASS" else "FAIL"
        lines.append(f"| {s.sid} | {s.title} | {s.how} | {o.expected} | {o.detected} | {n.detected} | **{res}** |")
    lines += ["", "![scene gallery](scene_gallery.png)", ""]
    fails = rep[rep.result == "FAIL"]
    if len(fails):
        lines += ["## Failed checks", ""] + [f"- {r.style} {r.scene}: {r.failed_checks}" for r in fails.itertuples()]
    (OUT / "validation_report.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    sys.exit(main())
