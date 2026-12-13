"""
===============================================================================
KEY IDEA: SYNTHETIC VALIDATION OF THE NEAR-MISS DETECTION PIPELINE
===============================================================================

PURPOSE
-------
This script validates whether the near-miss detection pipeline works correctly
by testing it against artificially generated traffic scenarios with known
expected results.

It creates 12 synthetic scenes:
    - 6 scenes that MUST produce an event.
    - 6 scenes that MUST NOT produce an event.

The expected TTC and PET values are defined using simple physics.

WHY DOES THIS FILE EXIST?
-------------------------
Real sensor data does not provide ground-truth labels telling us exactly
which interactions should be detected as near misses.

Synthetic validation solves this problem by creating controlled situations
where the expected outcome is already known.

For example:
    - A car approaches a pedestrian and brakes.
    - A cyclist crosses before a van.
    - A vehicle passes a pedestrian at a safe distance.
    - Two vehicles cross each other's paths.
    - A conflict occurs outside the analysis zone.

We can then compare the pipeline's output with the expected result.

POSITION IN THE PROJECT
-----------------------
This script is a validation and testing component.

It uses:
    - nearmiss_lib.py for the real detection algorithms.
    - run_near_miss.py for the normal analysis execution.
    - analysis.toml for shared analysis settings.
    - nse.toml for the real NSE coordinate transformation.

It does NOT implement a second version of the near-miss detector.
Instead, it generates synthetic sensor data and passes it through the
existing pipeline.

TWO SYNTHETIC SENSOR STYLES
---------------------------
1. ouster_style:
   - Uses the zone/Ouster coordinate frame.
   - Uses unique track IDs.
   - Drops every ninth frame to simulate approximately 8.9 Hz.
   - The pedestrian in S01 initially has class "Unknown".

2. nse_style:
   - Uses the NSE coordinate frame.
   - Applies the real NSE rotation and translation.
   - Uses track IDs numbered separately for each class.

Both styles are processed using the normal analysis configuration.

OUTPUTS
-------
outputs/synthetic_validation/

    validation_report.md
        Human-readable validation results.

    validation_report.csv
        Expected versus detected results for every scene and style.

    scene_gallery.png
        Visual gallery showing the synthetic scenes and detected conflict
        points.

    ouster_style/
        Generated data, configuration and normal pipeline outputs.

    nse_style/
        Generated data, configuration and normal pipeline outputs.

VALIDATION CRITERIA
-------------------
The script checks:
    - Whether an event should or should not exist.
    - Whether exactly one event was detected when expected.
    - Severity classification.
    - Detection method (TTC, PET or both).
    - Road-user pair type.
    - Road-user group.
    - TTC and PET values within the configured tolerance.
    - Which road user passed the crossing point first.

A successful validation returns exit code 0.
A failed validation returns exit code 1.

IMPORTANT
---------
Synthetic validation demonstrates that the implemented algorithms behave
as expected for the designed test cases.

It does not prove that every event detected in real-world sensor data is
a genuine near miss.

===============================================================================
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

# The synthetic scenes use an artificial five-minute window.
# No real sensor observations are used for these timestamps.
WINDOW_START = "2026-10-29T09:00:00+01:00"
WINDOW_END = "2026-10-29T09:05:00+01:00"

SLOT_S = 20.0          # Each scene gets its own 20-second slot.
KEY_S = 10.0           # Key moment is 10 seconds into its slot.
DT = 0.1               # Synthetic sampling interval: 10 Hz.
TOL_S = 0.1            # Allowed TTC/PET difference.

# NSE-style data is generated in the sensor's real coordinate frame.
with open(PROJECT / "configs" / "nse.toml", "rb") as fh:
    import tomllib
    _nse = tomllib.load(fh)

NSE_ROT, NSE_SHIFT = _nse["transform"]["rotation_deg"], _nse["transform"]["shift"]

# Approximate object dimensions in metres: (length, width).
# These dimensions determine the rectangular bounding boxes used by TTC.
SIZE = {"Pedestrian": (0.6, 0.6), "Cyclist": (1.8, 0.7), "Motorcycle": (2.0, 0.8), "Car": (4.5, 1.8),
        "Van": (5.2, 2.0), "Truck": (9.0, 2.6), "Bus": (12.0, 2.6), "tram": (30.0, 2.6)}

# Centre of the analysis zone in the common zone coordinate frame.
CENTRE = np.array([9.7, 10.1])


# =============================================================================
# SCENE BUILDING BLOCKS
# =============================================================================

@dataclass
class Track:
    """
    Represent one road user's synthetic movement.

    Attributes:
        cls:
            Object class, e.g. Pedestrian, Cyclist, Car or Bus.

        states:
            Function that receives time offsets from the key moment and
            returns position, velocity and orientation arrays.

        t_from:
            Start of the track relative to the key moment, in seconds.

        t_to:
            End of the track relative to the key moment, in seconds.
    """
    cls: str
    states: callable            # tau (s from key moment, array) -> dict of arrays x, y, vx, vy, yaw
    t_from: float = -6.0
    t_to: float = 6.0


@dataclass
class Scene:
    """
    Describe one complete synthetic traffic scenario.

    Attributes:
        sid:
            Unique scene identifier, such as S01.

        title:
            Human-readable scenario description.

        how:
            Explanation of the physics behind the expected result.

        tracks:
            List of Track objects participating in the scenario.

        expect_event:
            True if the detector should produce an event; otherwise False.

        expect:
            Expected output properties such as severity, TTC, PET and pair type.

        centre:
            Centre used when plotting the scene.
    """
    sid: str
    title: str
    how: str                    # Physics behind the expected numbers.
    tracks: list
    expect_event: bool
    expect: dict = field(default_factory=dict)   # severity, detected_by, pair_type, group, ttc, pet, first
    centre: np.ndarray = field(default_factory=lambda: CENTRE.copy())


def unit(deg):
    """
    Convert a direction angle in degrees into a 2D unit vector.

    The resulting vector has length 1 and can be multiplied by a speed
    or distance to obtain a movement vector.

    Examples:
        0 degrees   -> positive x direction.
        90 degrees  -> positive y direction.
        180 degrees -> negative x direction.
    """
    return np.array([math.cos(math.radians(deg)), math.sin(math.radians(deg))])


def standing(pos, yaw_deg):
    """
    Create a movement function for a stationary road user.

    Position and orientation remain constant for every supplied timestamp.
    Velocity is zero in both directions.

    Returns:
        A function that generates the object's state arrays.
    """
    def f(tau):
        n = len(tau)
        return dict(x=np.full(n, pos[0]), y=np.full(n, pos[1]), vx=np.zeros(n), vy=np.zeros(n),
                    yaw=np.full(n, math.radians(yaw_deg)))
    return f


def moving(pos_at_key, heading_deg, speed):
    """
    Create a constant-velocity movement function.

    The supplied position represents the object's position at tau = 0,
    which is the key moment of the scene.

    Position at any other time is calculated using:
        position = initial_position + direction * speed * time

    Returns:
        A function that generates position, velocity and yaw arrays.
    """
    d = unit(heading_deg)

    def f(tau):
        p = pos_at_key[None, :] + d[None, :] * speed * tau[:, None]
        n = len(tau)

        return dict(x=p[:, 0], y=p[:, 1], vx=np.full(n, d[0] * speed), vy=np.full(n, d[1] * speed),
                    yaw=np.full(n, math.radians(heading_deg)))

    return f


def braking(stop_centre, heading_deg, v0, decel, v_at_key):
    """
    Create a movement function for a vehicle that brakes to a complete stop.

    The vehicle initially moves at v0, starts braking at a calculated time,
    and stops at stop_centre.

    Parameters:
        stop_centre: Final vehicle centre position.
        heading_deg: Direction of travel.
        v0: Initial speed in m/s.
        decel: Positive deceleration magnitude in m/s².
        v_at_key: Vehicle speed at tau = 0.

    Returns:
        A function generating position, velocity and orientation arrays.

    The model uses constant deceleration during braking:
        v(t) = v0 - decel * elapsed_time

    Braking distance follows:
        d = v² / (2a)
    """
    d = unit(heading_deg)

    # Determine when braking begins and when the vehicle reaches zero speed.
    t_brake = -(v0 - v_at_key) / decel
    t_stop = t_brake + v0 / decel

    def f(tau):
        v = np.where(tau < t_brake, v0, np.clip(v0 - decel * (tau - t_brake), 0, None))

        # Remaining distance to the stopping position:
        # Before braking, include the distance travelled before braking starts.
        # During braking, use the standard stopping-distance equation.
        rest = np.where(tau < t_brake, v0 ** 2 / (2 * decel) + v0 * (t_brake - tau), v ** 2 / (2 * decel))
        rest = np.where(tau >= t_stop, 0.0, rest)

        p = stop_centre[None, :] - d[None, :] * rest[:, None]

        return dict(x=p[:, 0], y=p[:, 1], vx=d[0] * v, vy=d[1] * v,
                    yaw=np.full(len(tau), math.radians(heading_deg)))

    return f


def crossing_pair(c, vru_cls, vru_speed, veh_cls, veh_speed, vru_time_at_point, veh_time_at_point):
    """
    Create a VRU and vehicle moving through the same crossing point.

    The VRU moves north (+y), while the vehicle moves west (-x).

    The time parameters determine when each road user reaches point c.

    Their arrival-time difference is the expected PET when their paths
    intersect at that point.
    """
    vru = Track(vru_cls, moving(c - unit(90) * vru_speed * vru_time_at_point, 90, vru_speed))
    veh = Track(veh_cls, moving(c - unit(180) * veh_speed * veh_time_at_point, 180, veh_speed))

    return [vru, veh]


def outside_point(zone: nm.Zone, dist=3.0):
    """
    Calculate a point outside the bottom-left edge of the analysis zone.

    The function finds the middle of the selected polygon edge and calculates
    its outward normal direction.

    Parameters:
        zone: Analysis-zone polygon.
        dist: Distance outside the zone in metres.

    Returns:
        A tuple containing the outside point and outward unit direction.
    """
    a, b = zone.polygon[3], zone.polygon[0]
    mid = (a + b) / 2
    e = (b - a) / np.linalg.norm(b - a)

    # A perpendicular vector gives a candidate outward normal.
    n = np.array([e[1], -e[0]])

    # Determine whether the candidate normal points inside the polygon.
    if zone.inside([mid[0] + n[0]], [mid[1] + n[1]])[0]:
        n = -n

    return mid + n * dist, n


def build_scenes(zone: nm.Zone) -> list[Scene]:
    """
    Build all 12 synthetic traffic scenarios with predefined expected results.

    S01-S06:
        Scenarios that should produce events.

    S07-S12:
        Scenarios that should not produce events.

    The scenarios test braking, TTC, PET, safe distances, zone boundaries,
    unsupported road-user combinations and the maximum PET threshold.

    Returns:
        List of Scene objects containing all synthetic tracks and expectations.
    """
    c = CENTRE

    # Half length and half width are used when positioning bounding boxes.
    L = lambda k: SIZE[k][0] / 2  # noqa: E731
    W = lambda k: SIZE[k][1] / 2  # noqa: E731

    S = []

    # S01: Car brakes towards a standing pedestrian and stops 1 m short.
    # TTC(v) = 1/v + v/(2a), with a = 8 m/s².
    # The minimum occurs at v = sqrt(2a * 1) = 4 m/s, giving TTC = 0.50 s.
    stop = c + unit(0) * (1.0 + L("Car") + L("Pedestrian"))

    S.append(Scene("S01", "Car brakes hard, stops 1 m before a pedestrian",
                   "v0 8 m/s, 8 m/s^2: TTC = 1/v + v/16, min 0.50 s at v = 4 m/s",
                   [Track("Pedestrian", standing(c, 0)), Track("Car", braking(stop, 180, 8.0, 8.0, 4.0))],
                   True, dict(severity="serious", detected_by="TTC", pair_type="Pedestrian - Car",
                              group="VRU vs vehicle", ttc=0.50)))

    # S02: Bus brakes towards a standing cyclist and stops 2.25 m short.
    # TTC(v) = 2.25/v + v/8.
    # Its minimum occurs at sqrt(18) = 4.24 m/s, giving TTC = 1.06 s.
    stop = c + unit(0) * (2.25 + L("Bus") + W("Cyclist"))

    S.append(Scene("S02", "Bus brakes, stops 2.25 m before a waiting cyclist",
                   "v0 8 m/s, 4 m/s^2: TTC = 2.25/v + v/8, min 1.06 s at v = 4.24 m/s",
                   [Track("Cyclist", standing(c, 90)), Track("Bus", braking(stop, 180, 8.0, 4.0, math.sqrt(18)))],
                   True, dict(severity="conflict", detected_by="TTC", pair_type="Cyclist - Bus",
                              group="VRU vs vehicle", ttc=1.06)))

    # S03: Cyclist crosses 1.2 s before a van.
    # The paths cross, but the boxes are not on a collision course.
    # Therefore, this is expected to be detected using PET only.
    S.append(Scene("S03", "Cyclist crosses 1.2 s in front of a van",
                   "cyclist 5 m/s, van 10 m/s; van reaches the crossing point 1.2 s after the cyclist",
                   crossing_pair(c, "Cyclist", 5.0, "Van", 10.0, 0.0, 1.2),
                   True, dict(severity="conflict", detected_by="PET", pair_type="Cyclist - Van",
                              group="VRU vs vehicle", pet=1.2, first="VRU")))

    # S04: Pedestrian crosses 3.0 s after a truck passed.
    # PET is within the interaction range but outside the near-miss threshold.
    S.append(Scene("S04", "Pedestrian crosses 3.0 s after a truck passed",
                   "truck 8 m/s, pedestrian 1.4 m/s; PET 3.0 s is between 1.5 and 5 s",
                   crossing_pair(c, "Pedestrian", 1.4, "Truck", 8.0, 3.0, 0.0),
                   True, dict(severity="interaction", detected_by="PET", pair_type="Pedestrian - Truck",
                              group="VRU vs vehicle", pet=3.0, first="vehicle")))

    # S05: The pedestrian is only 0.42 m beyond the crossing point when the
    # car centre arrives. The bounding boxes touch, producing TTC = 0.
    S.append(Scene("S05", "Collision course: car arrives 0.3 s after a pedestrian",
                   "pedestrian 1.4 m/s is only 0.42 m past the point when the car centre arrives -> boxes touch",
                   crossing_pair(c, "Pedestrian", 1.4, "Car", 10.0, 0.0, 0.3),
                   True, dict(severity="serious", detected_by="TTC+PET", pair_type="Pedestrian - Car",
                              group="VRU vs vehicle", ttc=0.0, pet=0.3, first="VRU")))

    # S06: Similar to S03, but the VRU is a motorcycle.
    # It should be classified in the separate group.
    S.append(Scene("S06", "Motorcycle crosses 1.2 s in front of a car (separate group)",
                   "as S03; Motorcycle is reported as its own group",
                   crossing_pair(c, "Motorcycle", 5.0, "Car", 10.0, 0.0, 1.2),
                   True, dict(severity="conflict", detected_by="PET", pair_type="Motorcycle - Car",
                              group="separate: Motorcycle vs vehicle", pet=1.2, first="VRU")))

    # -------------------------------------------------------------------------
    # Scenarios that must NOT be detected
    # -------------------------------------------------------------------------

    # S07: Safe passing distance. The bounding circles could overlap,
    # but the oriented rectangular boxes should not overlap.
    side = c + unit(90) * 2.5

    S.append(Scene("S07", "Car passes a pedestrian at 2.5 m (safe)",
                   "1.3 m between the boxes, paths never cross (bounding circles would overlap: boxes are needed)",
                   [Track("Pedestrian", standing(c, 0)), Track("Car", moving(side, 180, 10.0))], False))

    # S08: The same braking situation as S01, but outside the analysis zone.
    # The conflict point must be rejected by the zone check.
    p_out, n_out = outside_point(zone)
    heading = math.degrees(math.atan2(-n_out[1], -n_out[0]))

    stop = p_out + n_out * (1.0 + L("Car") + L("Pedestrian"))

    S.append(Scene("S08", "Same as S01 but 3 m outside the zone",
                   "TTC 0.5 s, but the conflict point is outside the zone -> not counted",
                   [Track("Pedestrian", standing(p_out, 0)), Track("Car", braking(stop, heading, 8.0, 8.0, 4.0))],
                   False, centre=p_out))

    # S09: VRU-versus-VRU interactions are not part of this detector.
    S.append(Scene("S09", "Two pedestrians walk straight into each other",
                   "VRU vs VRU is not analysed",
                   [Track("Pedestrian", moving(c - unit(0) * 0.4, 0, 1.4)),
                    Track("Pedestrian", moving(c + unit(0) * 0.4, 180, 1.4))], False))

    # S10: Vehicle-versus-vehicle interactions are not analysed.
    S.append(Scene("S10", "Car and bus cross 1.0 s apart",
                   "vehicle vs vehicle is not analysed",
                   [Track("Car", moving(c, 90, 10.0)), Track("Bus", moving(c - unit(180) * 10.0, 180, 10.0))], False))

    # S11: Tram is deliberately not included in the configured vehicle roles.
    S.append(Scene("S11", "Tram crosses 1.2 s after a pedestrian",
                   "'tram' is not in the vehicle roles of configs/analysis.toml -> ignored",
                   crossing_pair(c, "Pedestrian", 1.4, "tram", 8.0, 0.0, 1.2), False))

    # S12: The two road users pass the crossing point 7 seconds apart.
    # This exceeds the configured maximum PET of 5 seconds.
    S.append(Scene("S12", "Pedestrian crosses 7 s after a car",
                   "car passes the point 3.5 s before, pedestrian 3.5 s after the key moment: PET 7 s > 5 s limit",
                   crossing_pair(c, "Pedestrian", 1.4, "Car", 8.0, 3.5, -3.5), False))

    # Give every track the same time range relative to its scene's key moment.
    for s in S:
        for tr in s.tracks:
            tr.t_from, tr.t_to = -6.0, 6.0

    return S


# =============================================================================
# WRITE SYNTHETIC OBJECT LISTS
# =============================================================================

def frame_times(t0_ns, t1_ns):
    """
    Generate synthetic frame timestamps at the configured sampling interval.

    DT is 0.1 seconds, corresponding to 10 Hz.

    Returns:
        NumPy array of Unix timestamps in nanoseconds.
    """
    n = int(round((t1_ns - t0_ns) / 1e9 / DT))
    return t0_ns + (np.arange(n) * DT * 1e9).astype(np.int64)


def write_object_list(scenes, style: str, path: Path):
    """
    Generate sensor-compatible JSON object-list data for all synthetic scenes.

    The JSON structure follows the format expected by nearmiss_lib.py.

    Ouster style:
        - Uses the zone coordinate frame.
        - Drops every ninth frame.
        - Assigns globally unique track IDs.
        - Starts the S01 pedestrian with class Unknown.

    NSE style:
        - Transforms positions and velocities into the NSE coordinate frame.
        - Uses track IDs numbered separately per object class.

    Parameters:
        scenes: List of synthetic Scene objects.
        style: Either ouster_style or nse_style.
        path: Destination JSON file.

    Returns:
        Dictionary mapping (scene ID, track index) to the written track ID.
    """
    t0, t1 = nm.parse_time_ns(WINDOW_START), nm.parse_time_ns(WINDOW_END)
    times = frame_times(t0, t1)

    if style == "ouster_style":
        # Remove every ninth frame to simulate the lower Ouster sampling rate.
        times = np.delete(times, np.arange(8, len(times), 9))
        tf = None
    else:
        tf = nm.Transform(NSE_ROT, NSE_SHIFT)

    tz = datetime.fromisoformat(WINDOW_START).tzinfo

    # Each timestamp gets a list of objects that are present in that frame.
    objs_by_t = {int(t): [] for t in times}

    ids, next_id, per_class = {}, 1000, {}

    for k, s in enumerate(scenes):
        key_ns = t0 + int((k * SLOT_S + KEY_S) * 1e9)

        for j, tr in enumerate(s.tracks):
            if style == "ouster_style":
                tid = next_id
                next_id += 1
            else:
                # Track IDs repeat between classes to test the class_and_track_id
                # strategy used by the NSE configuration.
                per_class[tr.cls] = per_class.get(tr.cls, 0) + 1
                tid = per_class[tr.cls]

            ids[(s.sid, j)] = tid

            # Select the timestamps during which this track is active.
            tt = times[(times >= key_ns + tr.t_from * 1e9) & (times <= key_ns + tr.t_to * 1e9)]
            tau = (tt - key_ns) / 1e9

            st = tr.states(tau)
            x, y, vx, vy, yaw = st["x"], st["y"], st["vx"], st["vy"], st["yaw"]

            if tf is not None:
                # The scene is defined in zone coordinates. Convert it back
                # into the NSE sensor coordinate frame before writing JSON.
                x, y = tf.inverse_points(x, y)

                # Vectors require rotation only, not translation.
                v = np.column_stack([vx, vy]) @ tf.R
                vx, vy = v[:, 0], v[:, 1]

                yaw = yaw - tf.th

            Lx, Wy = SIZE[tr.cls]

            for n, t in enumerate(tt):
                cls = tr.cls

                # Simulate Ouster's initial unknown classification for S01.
                if style == "ouster_style" and s.sid == "S01" and tr.cls == "Pedestrian" and n < 5:
                    cls = "Unknown"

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
    """
    Generate a sensor-specific TOML configuration for synthetic data.

    The configuration differs depending on the simulated sensor style.

    Ouster style:
        Identity coordinate transformation and track_id identifiers.

    NSE style:
        Real NSE coordinate transformation and class_and_track_id identifiers.

    The generated configuration is later merged with analysis.toml.
    """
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


# =============================================================================
# COMPARE EXPECTED AND DETECTED RESULTS
# =============================================================================

def evaluate(scenes, events: pd.DataFrame, style: str) -> pd.DataFrame:
    """
    Compare actual pipeline events against the expected result for each scene.

    Each scene occupies a separate 20-second time slot. Events are assigned
    to a scene based on their worst-event timestamp.

    The checks include:
        - Event presence or absence.
        - Exactly one event when expected.
        - Severity.
        - Detection method.
        - Pair type and group.
        - TTC and PET within TOL_S.
        - First road user to pass the crossing point.

    Returns:
        A DataFrame with PASS or FAIL for every scene.
    """
    t0 = nm.parse_time_ns(WINDOW_START)
    rows = []

    for k, s in enumerate(scenes):
        a, b = t0 + int(k * SLOT_S * 1e9), t0 + int((k + 1) * SLOT_S * 1e9)

        # Select events whose worst moment falls inside this scene's slot.
        ev = events[(events.worst_ns >= a) & (events.worst_ns < b)] if len(events) else events

        checks, got = [], ev.iloc[0] if len(ev) else None

        if not s.expect_event:
            checks.append(("no event", len(ev) == 0, f"{len(ev)} event(s)"))
        else:
            checks.append(("exactly one event", len(ev) == 1, f"{len(ev)} event(s)"))

            if got is not None:
                e = s.expect

                # Compare categorical results directly with the expected values.
                for name, col in [("severity", "severity"), ("detected_by", "detected_by"),
                                  ("pair_type", "pair_type"), ("group", "group")]:
                    checks.append((name, got[col] == e[name], str(got[col])))

                # TTC and PET are floating-point measurements, so compare
                # them using a tolerance rather than exact equality.
                if "ttc" in e:
                    checks.append(("TTC", abs(got.ttc_min_s - e["ttc"]) <= TOL_S + 1e-9, f"{got.ttc_min_s:.2f} s"))

                if "pet" in e:
                    checks.append(("PET", abs(got.pet_s - e["pet"]) <= TOL_S + 1e-9, f"{got.pet_s:.2f} s"))

                if "first" in e:
                    checks.append(("first at point", got.first_at_point == e["first"], str(got.first_at_point)))

        # A scene passes only if every applicable check passes.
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
    """
    Convert a scene's expected outcome into a readable summary string.

    Includes severity, pair type and any expected TTC/PET values.
    """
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
    """
    Convert one detected event into a readable summary string.

    Includes its severity, pair type and available TTC/PET measurements.
    """
    parts = [g.severity, g.pair_type]

    if pd.notna(g.ttc_min_s):
        parts.append(f"TTC {g.ttc_min_s:.2f} s")

    if pd.notna(g.pet_s):
        parts.append(f"PET {g.pet_s:.2f} s")

    return ", ".join(parts)


# =============================================================================
# VISUAL VALIDATION GALLERY
# =============================================================================

VRU_C = runner.VRU_COLORS
VEH_C, IGN_C, TEXT, TEXT2 = "#4d4d4d", "#9c9c9c", "#191919", "#666666"
PASS_C, FAIL_C = "#008a17", "#c62828"


def box_outline(x, y, yaw, L, W):
    """
    Calculate the corner coordinates of an oriented rectangular bounding box.

    Parameters:
        x, y: Centre position.
        yaw: Orientation in radians.
        L: Rectangle length.
        W: Rectangle width.

    Returns:
        Array of corner coordinates, including the first corner again
        at the end to close the polygon.
    """
    c, s = math.cos(yaw), math.sin(yaw)

    pts = np.array([[L / 2, W / 2], [-L / 2, W / 2], [-L / 2, -W / 2], [L / 2, -W / 2], [L / 2, W / 2]])

    return pts @ np.array([[c, s], [-s, c]]) + [x, y]


def gallery(scenes, report: pd.DataFrame, zone: nm.Zone, path: Path):
    """
    Create a visual gallery of all synthetic scenarios.

    Each panel displays:
        - Road-user movement paths.
        - Bounding boxes at the key moment.
        - Movement-direction arrows.
        - Analysis-zone boundary.
        - Detected conflict points for both sensor styles.
        - PASS/FAIL status and expected-versus-detected information.

    The complete gallery is saved as one PNG image.
    """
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

            # Plot the full movement trajectory.
            ax.plot(st["x"], st["y"], color=col, lw=2, ls=ls, zorder=2)

            # tau = 0 is the key moment used for displaying the bounding box.
            k = len(tau) // 2

            o = box_outline(st["x"][k], st["y"][k], st["yaw"][k], *SIZE[tr.cls])

            ax.fill(o[:, 0], o[:, 1], color=col, alpha=0.25, zorder=3)
            ax.plot(o[:, 0], o[:, 1], color=col, lw=1.2, zorder=3)

            # Display an arrow only when the object is actually moving.
            if abs(st["vx"][k]) + abs(st["vy"][k]) > 0.1:
                ax.annotate("", xy=(st["x"][k] + st["vx"][k] * 0.6, st["y"][k] + st["vy"][k] * 0.6),
                            xytext=(st["x"][k], st["y"][k]), arrowprops=dict(arrowstyle="->", color=col, lw=1.5),
                            zorder=4)

            if tr.cls not in ax.get_legend_handles_labels()[1]:
                ax.plot([], [], color=col, lw=2, ls=ls, label=tr.cls)

        ax.plot(poly[:, 0], poly[:, 1], color="#c62828", lw=1.5, zorder=1, label="zone edge")

        # Retrieve the corresponding validation results for both sensor styles.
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

    # Hide unused subplot positions if the number of scenes is not divisible by four.
    for ax in list(axes.flat)[len(scenes):]:
        ax.axis("off")

    n_pass = (report.result == "PASS").sum()

    fig.suptitle(f"Near-miss detection on made-up scenes with known answers: {n_pass} of {len(report)} checks "
                 f"pass (12 scenes x 2 data styles). Boxes = road users at the key moment, arrows = direction, "
                 f"x / o = detected conflict point", fontsize=11, x=0.01, ha="left", color=TEXT)

    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(path, dpi=130, facecolor="white")
    plt.close(fig)


# =============================================================================
# MAIN VALIDATION WORKFLOW
# =============================================================================

def main() -> int:
    """
    Run synthetic validation using both Ouster-style and NSE-style data.

    Workflow:
        1. Load the analysis-zone configuration.
        2. Build all 12 synthetic scenes.
        3. Generate sensor-compatible JSON data for each style.
        4. Generate the corresponding sensor configuration.
        5. Run the normal near-miss pipeline.
        6. Evaluate detected results against expected results.
        7. Save CSV, Markdown and gallery outputs.
        8. Return exit code 0 if all checks pass, otherwise 1.

    Returns:
        0 if every validation check passes.
        1 if at least one validation check fails.
    """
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

        # Run the actual production analysis pipeline on the generated data.
        runner.run(cfg, d, cfg_path)

        ev = pd.read_csv(d / "events.csv")

        reports.append(evaluate(scenes, ev, style))

    # Combine the validation results from both sensor styles.
    rep = pd.concat(reports, ignore_index=True)

    # Save the machine-readable report without plot coordinates.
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
    """
    Generate the human-readable Markdown validation report.

    For every scene, the report includes:
        - Scenario description.
        - Physics behind the expected result.
        - Expected outcome.
        - Ouster-style detected outcome.
        - NSE-style detected outcome.
        - Overall PASS/FAIL result.

    Failed checks are listed separately at the end of the report.
    The scene gallery is embedded as an image reference.
    """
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


# =============================================================================
# SCRIPT ENTRY POINT
# =============================================================================

if __name__ == "__main__":
    sys.exit(main())