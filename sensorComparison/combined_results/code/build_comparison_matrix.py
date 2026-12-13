"""
Step D: Build combined_results/comparison_matrix.csv (Ouster vs NSE).

Purpose:
    Combines the metrics produced by the Ouster and NSE teams into one
    comparison matrix, with one row per comparison criterion.

Why this file exists:
    The two sensor teams produce separate analysis results. This script
    brings their metrics together using the shared definitions in
    ouster_arman_leuke/shared_protocol/metric_definitions.md.

Inputs:
    - ouster_arman_leuke/ouster_team/metrics.csv
    - ouster_arman_leuke/ouster_team/tables/track_summary.csv
    - ouster_arman_leuke/ouster_team/tables/handovers.csv
    - ouster_arman_leuke/ouster_team/tables/duplicate_pairs.csv
    - nse_team/metrics.csv
    - nse_team/tables/track_summary.csv
    - nse_team/tables/handovers.csv
    - nse_team/tables/duplicate_pairs.csv
    - nse_team/tables/nse_cross_group_handovers.csv
    - Both teams' evidence logs, referenced in the comparison notes.

Output:
    - combined_results/comparison_matrix.csv

The output contains the following comparison information:
    comparable:
        yes     - Same definition and suitable for direct comparison.
        caveat  - Comparable with a documented methodological difference.
        no      - Not suitable for scoring.
        context - Displayed for context, but not scored.
        video   - Based on evidence-log observations; low confidence.

    favours:
        Ouster  - Metric favours Ouster.
        NSE     - Metric favours NSE.
        tie     - No clear difference.
        -       - Not scored.

Run:
/home/arman/Projects/Data29OctVRU/.venv/bin/python combined_results/code/build_comparison_matrix.py
"""

from pathlib import Path

import pandas as pd

# Resolve the sensor-comparison project directories and output location.
ROOT = Path(__file__).resolve().parents[2]
O_DIR = ROOT / "ouster_arman_leuke" / "ouster_team"
N_DIR = ROOT / "nse_team"
OUT = ROOT / "combined_results" / "comparison_matrix.csv"

# Load both teams' metric tables and use metric_id as the lookup index.
o = pd.read_csv(O_DIR / "metrics.csv").set_index("metric_id")["value"]
n = pd.read_csv(N_DIR / "metrics.csv").set_index("metric_id")["value"]


def num(s, k):
    """
    Retrieve a metric value and convert it to a floating-point number.

    Args:
        s: Pandas Series containing metric values indexed by metric ID.
        k: Metric ID to retrieve.

    Returns:
        The selected metric value as a float.
    """
    return float(s[k])


# Ouster classified < 3 s is not in metrics.csv: compute it from the track table (same definition).
tr = pd.read_csv(O_DIR / "tables" / "track_summary.csv")
tr_cls = tr[tr.cls_main != "Unknown"]
o_short3_cls = 100 * tr_cls.short_3s.mean()
n_short3_cls = num(n, "short_tracks_3s_classified_pct")

# Derived shares (same denominators for both sensors).
def pct(a, b):
    """
    Calculate a percentage from a numerator and denominator.

    Args:
        a: Numerator.
        b: Denominator.

    Returns:
        The percentage expressed on a 0–100 scale.
    """
    return 100 * a / b


o_strict_pct = pct(num(o, "handover_candidates_strict"), num(o, "unique_tracks"))
n_strict_pct = pct(num(n, "handover_candidates_strict"), num(n, "unique_tracks"))
o_j3 = pct(num(o, "position_jumps_3m"), num(o, "position_steps"))
n_j3 = pct(num(n, "position_jumps_3m"), num(n, "position_steps"))
o_isp = pct(num(o, "implied_speed_outliers"), num(o, "position_steps"))
n_isp = pct(num(n, "implied_speed_outliers"), num(n, "position_steps"))


# Heading-flip share (% of moving steps) is stored in the notes column,
# e.g. "0.506 % of moving steps".
def note_pct(path, metric_id):
    """
    Extract a percentage stored in the notes column of a metrics CSV.

    Args:
        path: Path to the metrics CSV file.
        metric_id: Metric ID identifying the row to read.

    Returns:
        The numeric percentage appearing before the '%' character.
    """
    note = pd.read_csv(path).set_index("metric_id").loc[metric_id, "notes"]
    return float(str(note).split("%")[0])


o_hf = note_pct(O_DIR / "metrics.csv", "heading_flips")
n_hf = note_pct(N_DIR / "metrics.csv", "heading_flips")

# NSE ID switches if NSE's cross-class new IDs (class changes) were counted as switches.
n_ids_plus_cross = num(n, "handover_candidates") + num(n, "nse_cross_group_handovers")
n_switch_pct_plus = pct(n_ids_plus_cross, num(n, "unique_tracks"))


# IDs per object, all "one object, multiple IDs" mechanisms:
# link tracks by handover candidates (sequential) and < 0.3 m duplicate pairs
# (simultaneous), then count connected groups using union-find.
def ids_per_object(track_ids, edge_lists):
    """
    Estimate the average number of track IDs assigned to each object.

    Track IDs are connected when a handover or duplicate-pair relationship
    indicates that two IDs may belong to the same physical object. The
    connected components are then treated as individual objects.

    Args:
        track_ids: Set of all track IDs to include.
        edge_lists: Lists of pairs of track IDs that should be connected.

    Returns:
        Average number of track IDs per connected object group.
    """
    parent = {t: t for t in track_ids}

    def root(x):
        """
        Find the representative ID of a connected component.

        Path compression shortens future lookups by connecting each visited
        node directly to its component representative.

        Args:
            x: Track ID whose representative is required.

        Returns:
            The representative track ID of the component.
        """
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    # Merge track IDs connected by handovers or duplicate-pair relationships.
    for edges in edge_lists:
        for a, b in edges:
            if a in parent and b in parent:
                parent[root(a)] = root(b)

    # Divide the total number of track IDs by the number of connected groups.
    return len(track_ids) / len({root(t) for t in track_ids})


def edges(path, a, b, query=None):
    """
    Read track-ID relationships from a CSV file.

    Args:
        path: Path to the CSV containing the relationships.
        a: Column name containing the first track ID.
        b: Column name containing the second track ID.
        query: Optional pandas query expression used to filter rows.

    Returns:
        A list of tuples, each containing two related track IDs.
    """
    t = pd.read_csv(path, dtype={a: str, b: str})
    if query:
        t = t.query(query)
    return list(zip(t[a], t[b]))


# Collect track IDs and the relationships used to identify stitched objects.
o_ids = set(tr.track_id.astype(str))
o_ids_cls = set(tr_cls.track_id.astype(str))
o_seq = edges(O_DIR / "tables" / "handovers.csv", "old_id", "new_id")
o_dup = edges(O_DIR / "tables" / "duplicate_pairs.csv", "id_a", "id_b", "threshold_m == 0.3")
n_ids = set(pd.read_csv(N_DIR / "tables" / "track_summary.csv").track_key.astype(str))
n_seq = edges(N_DIR / "tables" / "handovers.csv", "old_id", "new_id")
n_dup = edges(N_DIR / "tables" / "duplicate_pairs.csv", "id_a", "id_b", "threshold_m == 0.3")
n_x = edges(N_DIR / "tables" / "nse_cross_group_handovers.csv", "old_id", "new_id")

# Calculate IDs per object using different combinations of relationships.
o_ids_seq_dup = ids_per_object(o_ids, [o_seq, o_dup])
o_ids_seq_dup_cls = ids_per_object(o_ids_cls, [o_seq, o_dup])
n_ids_seq_dup = ids_per_object(n_ids, [n_seq, n_dup])
n_ids_seq_x = ids_per_object(n_ids, [n_seq, n_x])
n_ids_all = ids_per_object(n_ids, [n_seq, n_x, n_dup])

# Calculate the rate of classified tracks per covered minute.
o_cls_per_min = (
    num(o, "unique_tracks") - num(o, "tracks_never_classified")
) / (num(o, "coverage_s") / 60)
n_cls_per_min = num(n, "unique_tracks") / (num(n, "coverage_s") / 60)


def f(x, d=1):
    """
    Format a numeric value for readable output in the comparison matrix.

    Args:
        x: Numeric value to format.
        d: Number of decimal places to display (default: 1).

    Returns:
        A formatted string with thousands separators and d decimal places.
    """
    return f"{x:,.{d}f}"


# Each entry in rows becomes one comparison-matrix row.
rows = []


def row(criterion, metric, unit, ov, nv, better, comparable, favours, note, source):
    """
    Append one metric comparison to the output matrix.

    Args:
        criterion: Category to which the metric belongs.
        metric: Human-readable metric name.
        unit: Measurement unit.
        ov: Ouster metric value.
        nv: NSE metric value.
        better: Direction indicating which value is preferable.
        comparable: Whether the metric can be compared or scored.
        favours: Sensor favoured by the comparison, or '-' if not scored.
        note: Explanation, caveat, or interpretation of the comparison.
        source: Metric IDs, tables, or evidence references supporting the row.

    Returns:
        None. The comparison is appended to the shared rows list.
    """
    rows.append(
        dict(
            criterion=criterion,
            metric=metric,
            unit=unit,
            ouster_value=ov,
            nse_value=nv,
            better_if=better,
            comparable=comparable,
            favours=favours,
            note=note,
            source=source,
        )
    )


# ---------------- Data quality ----------------
C = "Data quality"

row(C, "Actual time coverage", "s", f(num(o, "coverage_s")), f(num(n, "coverage_s")), "higher", "yes", "NSE",
    "Ouster starts 29.2 s late (recording starts 07:34:29.2)", "coverage_s; E01")
row(C, "Coverage of the 600-s window", "%", f(num(o, "coverage_pct")), f(num(n, "coverage_pct")), "higher", "yes",
    "NSE", "", "coverage_pct")
row(C, "Frames delivered of expected (10 Hz)", "%", f(num(o, "frames_delivered_pct")),
    f(num(n, "frames_delivered_pct")), "higher", "yes", "NSE", "", "frames_delivered_pct")
row(C, "Effective frame rate", "Hz", f(num(o, "effective_hz")), f(num(n, "effective_hz")), "higher", "yes", "NSE",
    "", "effective_hz")
row(C, "Timestamp gaps > 150 ms", "count", f(num(o, "gaps_count"), 0), f(num(n, "gaps_count"), 0), "lower", "yes",
    "NSE", "Ouster gaps come from the perception/export step, not the sensor (only 14 raw scans lost)",
    "gaps_count; E02")
row(C, "Time lost in gaps", "s", f(num(o, "gaps_missing_s")), f(num(n, "gaps_missing_s")), "lower", "yes", "NSE",
    "", "gaps_missing_s")
row(C, "Repeated frame timestamps", "count", f(num(o, "repeated_frames"), 0), f(num(n, "repeated_frames"), 0),
    "lower", "yes", "NSE", "first copy kept", "repeated_frames")
row(C, "Null / invalid values, parse errors", "count",
    f(num(o, "null_values") + num(o, "invalid_values") + num(o, "parse_errors"), 0),
    f(num(n, "null_values") + num(n, "invalid_values") + num(n, "parse_errors"), 0), "lower", "yes", "tie",
    "", "null_values; invalid_values; parse_errors")


# ---------------- Detection ----------------
C = "Detection"

row(C, "Total detections", "count", f(num(o, "detections_total"), 0), f(num(n, "detections_total"), 0), "-", "no",
    "-", "different coverage and frame rate; use per-frame / per-minute rows", "detections_total")
row(C, "Detections per covered minute", "1/min", f(num(o, "detections_per_minute"), 0),
    f(num(n, "detections_per_minute"), 0), "-", "context", "-",
    "depends on covered area (NSE range p95 34 m vs 73 m); more detections is not better without ground truth",
    "detections_per_minute")
row(C, "Detections per delivered frame", "count", f(num(o, "detections_per_frame")),
    f(num(n, "detections_per_frame")), "-", "context", "-", "same as above; frame-rate independent",
    "detections_per_frame")
row(C, "Suspected duplicates (< 0.3 m, >= 5 frames): pairs", "count", f(num(o, "dup_pairs"), 0),
    f(num(n, "dup_pairs"), 0), "lower", "yes", "Ouster",
    "NSE pairs are mostly two classes on one spot (Cyclist+Pedestrian 197, Cyclist+Motorcycle 52)", "dup_pairs")
row(C, "Suspected duplicates: share of tracks", "%", f(num(o, "dup_tracks_pct")), f(num(n, "dup_tracks_pct")),
    "lower", "yes", "Ouster", "", "dup_tracks_pct")
row(C, "Suspected duplicates: share of frames", "%", f(num(o, "dup_frames_pct")), f(num(n, "dup_frames_pct")),
    "lower", "yes", "Ouster", "", "dup_frames_pct")
row(C, "Suspected duplicates < 0.5 m (sensitivity): share of tracks", "%", f(num(o, "dup_tracks_pct_0p5m")),
    f(num(n, "dup_tracks_pct_0p5m")), "lower", "yes", "Ouster",
    "0.5 m can include people walking side by side", "dup_tracks_pct_0p5m")
row(C, "Duplicates checked on video", "-", "E09: 1 likely double box (rider + bike), visual check by Claude only",
    "confirmed one road user with two boxes in 2 of 2 checkable pairs (N25, N26); N27/N28 not checkable; "
    "N24 Truck+Bus box 1.4 s", "-", "video", "Ouster",
    "do not say all 328 pairs are confirmed", "E09; N24-N28")
row(C, "Static false tracks", "-", "none found (longest track 145 s)",
    "2 Pedestrian tracks are a pole and a sign (N23; 9.2 % of NSE pedestrian observations)", "-", "video",
    "Ouster", "", "track_duration_max_s; N23")
row(C, "Missed objects", "-", "not measurable", "not measurable", "-", "no", "-",
    "no ground truth; ambulance outside NSE coverage (N07) and full bus occlusion (E16/N16) are not misses",
    "E07/N07; E16/N16")


# ---------------- Classification ----------------
C = "Classification"

row(C, "Class distribution (display groups)", "%",
    "Car 46.4, Pedestrian 37.1, Cyclist 11.0, large 3.0, Unknown 2.4",
    "Pedestrian 51.9, Car 27.2, Cyclist(+Motorcycle) 19.5, large 1.4", "-", "context", "-",
    "different label sets and covered areas; NSE Pedestrian includes static pole/sign (N23)", "class_counts")
row(C, "Tracks with a known-to-known class change", "%", f(num(o, "tracks_known_class_change_pct")),
    "N/A (0 by construction)", "-", "no", "-",
    "NSE IDs are per class, so a track cannot change class (a change becomes a new ID: 185 cross-group "
    "handovers, descriptive only)", "tracks_known_class_change_pct; nse_cross_group_handovers")
row(C, "Classification delay (median)", "s", f(num(o, "classification_delay_median_s")), "N/A (no Unknown phase)",
    "-", "no", "-", "NSE has no Unknown phase", "classification_delay_median_s")
row(C, "Never-classified tracks", "count", f(num(o, "tracks_never_classified"), 0),
    f(num(n, "tracks_never_classified"), 0), "-", "no", "-",
    "Ouster outputs tentative Unknown tracks; NSE outputs tracks only once classified (design difference)",
    "tracks_never_classified; E12")
row(C, "Median moving speed, Cyclist", "m/s", f(num(o, "median_speed_moving_Cyclist"), 2),
    f(num(n, "median_speed_moving_Cyclist"), 2), "-", "context", "-",
    "plausibility only, not accuracy: NSE Cyclist boxes move at walking speed (cf. Cyclist+Pedestrian duplicates)",
    "median_speed_moving_Cyclist")
row(C, "Bus scene: 3 cyclists (E16/N16)", "-", "1 of 3 labelled Cyclist (2 as Pedestrian)",
    "0 of 3 labelled Cyclist (Pedestrian/Motorcycle)", "-", "video", "Ouster",
    "cyclists per Arman's review; Hammad's first review judged them pedestrians (disagreement recorded)",
    "E16; N16")
row(C, "Other label errors seen on video", "-", "ambulance flickers Car/Truck 93 times (E07)",
    "both cyclists labelled Motorcycle (N25); brief Car labels on people in VRU group (N03); "
    "pole/sign as Pedestrian (N23); van correct (N20)", "-", "video", "tie",
    "examples on both sides, no common denominator", "E07; N03; N20; N23; N25")


# ---------------- Tracking ----------------
C = "Tracking"

row(C, "Classified tracks per covered minute", "1/min", f(o_cls_per_min), f(n_cls_per_min), "-", "context", "-",
    "depends on covered area and on fragmentation", "unique_tracks; tracks_never_classified; coverage_s")
row(C, "Short tracks < 1 s (classified, primary)", "%", f(num(o, "short_tracks_1s_classified_pct")),
    f(num(n, "short_tracks_1s_classified_pct")), "lower", "caveat", "NSE",
    "NSE outputs a track only after ~10 frames (130 of 137 short tracks have 10-11 obs): 1 s sits on NSE's floor",
    "short_tracks_1s_classified_pct; nse_short_1s_at_10_11_obs")
row(C, "Short tracks < 3 s (classified, sensitivity)", "%", f(o_short3_cls), f(n_short3_cls), "lower", "yes",
    "NSE", "Ouster value computed from tables/track_summary.csv (classified tracks); above NSE's ~1 s floor",
    "track_summary.csv; short_tracks_3s_classified_pct")
row(C, "Median track duration (classified)", "s", f(num(o, "track_duration_median_classified_s")),
    f(num(n, "track_duration_median_classified_s")), "higher", "yes", "NSE",
    "NSE is longer despite covering half the area", "track_duration_median_classified_s")
row(C, "Apparent ID switches (share of tracks)", "%", f(num(o, "handover_candidates_pct")),
    f(num(n, "handover_candidates_pct")), "lower", "caveat", "NSE",
    f"upper bound; NSE class changes create new IDs that the rule excludes (cross-group). Counting NSE's 185 "
    f"cross-group handovers too: {f(n_switch_pct_plus)} % (about equal to Ouster)",
    "handover_candidates_pct; nse_cross_group_handovers")
row(C, "IDs per stitched object", "ratio", f(num(o, "ids_per_object_stitched"), 2),
    f(num(n, "ids_per_object_stitched"), 2), "lower", "caveat", "NSE",
    "same caveat; see the two 'IDs per object' rows below for duplicates and class-change IDs",
    "ids_per_object_stitched")
row(C, "Strict ID switches (share of tracks)", "%", f(o_strict_pct), f(n_strict_pct), "lower", "caveat", "NSE",
    "strict sensitivity setting; same caveat", "handover_candidates_strict / unique_tracks")
row(C, "IDs per object: ID switches + duplicate boxes", "ratio",
    f"{f(o_ids_seq_dup, 2)} (classified tracks only: {f(o_ids_seq_dup_cls, 2)})", f(n_ids_seq_dup, 2), "lower",
    "caveat", "Ouster",
    "team concern 'one object, multiple IDs': tracks linked into objects by the handover rule (one after the other) "
    "and by the < 0.3 m duplicate pairs (at the same time); same rules for both sensors. Descriptive combination of "
    "two fixed measures, added 2026-11-20 (not in metric_definitions.md); duplicates are also scored under Detection",
    "tables/handovers.csv; tables/duplicate_pairs.csv")
row(C, "IDs per object: + NSE class-change IDs", "ratio", "not computed (Ouster keeps its ID when the class changes)",
    f(n_ids_all, 2), "-", "context", "-",
    f"adds NSE's {f(num(n, 'nse_cross_group_handovers'), 0)} cross-group handovers (a class change starts a new NSE "
    f"ID); switches + class-change IDs without duplicates: {f(n_ids_seq_x, 2)}",
    "tables/nse_cross_group_handovers.csv")
row(C, "Interruptions (same ID returns after >= 3 frames)", "count", f(num(o, "interruptions"), 0),
    f(num(n, "interruptions"), 0), "-", "no", "-",
    "NSE never resumes an ID (a gap becomes a new ID), so 0 by construction", "interruptions")
row(C, "Track continuity (mean)", "ratio", f(num(o, "track_continuity_mean"), 2),
    f(num(n, "track_continuity_mean"), 2), "-", "no", "-", "1.0 by construction for NSE (same reason)",
    "track_continuity_mean")
row(C, "Longest track", "s", f(num(o, "track_duration_max_s")), f(num(n, "track_duration_max_s")), "-", "context",
    "-", f"NSE max is a pole (N23); without the two static objects {f(num(n, 'track_duration_max_excl_N23_s'))} s",
    "track_duration_max_s; N23")


# ---------------- Position ----------------
C = "Position"

row(C, "Residual vs reported velocity, median", "m", f(num(o, "residual_median_m"), 3),
    f(num(n, "residual_median_m"), 3), "lower", "yes", "NSE", "consistency, not accuracy (no reference positions)",
    "residual_median_m")
row(C, "Residual, 99th percentile", "m", f(num(o, "residual_p99_m"), 2), f(num(n, "residual_p99_m"), 2), "lower",
    "yes", "NSE", "", "residual_p99_m")
row(C, "Position jumps > 1 m (residual)", "% of steps", f(num(o, "position_jumps_1m_pct"), 2),
    f(num(n, "position_jumps_1m_pct"), 2), "lower", "yes", "NSE",
    "part of Ouster's jumps are parked cars in a parking lot (E11)", "position_jumps_1m_pct; E10; E11")
row(C, "Steps > 3 m", "% of steps", f(o_j3, 3), f(n_j3, 3), "lower", "yes", "NSE", "",
    "position_jumps_3m / position_steps")
row(C, "Implied-speed outliers", "% of steps", f(o_isp, 3), f(n_isp, 3), "lower", "yes", "NSE", "",
    "implied_speed_outliers")
row(C, "Heading flips > 150 deg while moving", "% of moving steps", f(o_hf, 2), f(n_hf, 2), "lower", "yes",
    "Ouster", "NSE: 81 % about 180 deg, mostly on VRU boxes", "heading_flips")
row(C, "Stopped-car jitter (median std)", "m", f(num(o, "stopped_car_jitter_median_m"), 3),
    f(num(n, "stopped_car_jitter_median_m"), 3), "lower", "yes", "NSE", "328 vs 75 stopped segments",
    "stopped_car_jitter_median_m")
row(C, "Car length variation within a track (median CV)", "ratio", f(num(o, "car_length_cv_median"), 3),
    f(num(n, "car_length_cv_median"), 3), "lower", "yes", "NSE", "tracks with >= 20 observations",
    "car_length_cv_median")
row(C, "Velocity ratio (displacement / reported velocity)", "ratio", f(num(o, "velocity_ratio_median"), 3),
    f(num(n, "velocity_ratio_median"), 3), "closer to 1", "yes", "tie", "", "velocity_ratio_median")
row(C, "Absolute position error", "-", "not measurable", "not measurable", "-", "no", "-", "no reference positions",
    "position_accuracy")


# ---------------- Robustness ----------------
C = "Robustness"

row(C, "Detection range (95th percentile)", "m", f(num(o, "range_p95_m")), f(num(n, "range_p95_m")), "higher",
    "yes", "Ouster", "compare p95 with p95; range gets its own trade-off slide (no extra weight)", "range_p95_m")
row(C, "Regularly covered area", "m2", f(num(o, "area_covered_m2"), 0), f(num(n, "area_covered_m2"), 0), "higher",
    "yes", "Ouster", "depends also on sensor placement and configuration", "area_covered_m2")
row(C, "ID switches per 1000 obs, low-density bins", "per 1000 obs",
    f(num(o, "id_switch_rate_low_density"), 2), f(num(n, "id_switch_rate_low_density"), 2), "lower", "caveat", "NSE",
    "terciles are sensor-specific (NSE sees fewer objects per frame); NSE cross-class caveat as in Tracking",
    "id_switch_rate_low_density")
row(C, "ID switches per 1000 obs, high-density bins", "per 1000 obs",
    f(num(o, "id_switch_rate_high_density"), 2), f(num(n, "id_switch_rate_high_density"), 2), "lower", "caveat",
    "NSE", "same caveat; increase low to high: Ouster x1.18, NSE x1.67", "id_switch_rate_high_density")

# Calculate the total number of track endings for each sensor.
o_ends = sum(num(o, k) for k in o.index if k.startswith("track_end_"))
n_ends = sum(num(n, k) for k in n.index if k.startswith("track_end_"))

row(C, "Track ends occluded without recovery", "% of ends", f(pct(num(o, "track_end_occluded"), o_ends)),
    f(pct(num(n, "track_end_occluded"), n_ends)), "-", "context", "-",
    "occlusion is judged against each sensor's own vehicle boxes", "track_end_occluded")
row(C, "Track ends inside the scene, unexplained", "% of ends",
    f(pct(num(o, "track_end_interior"), o_ends)), f(pct(num(n, "track_end_interior"), n_ends)), "-", "context",
    "-", "", "track_end_interior")
row(C, "Full occlusion by a bus (E16/N16)", "-", "3 cyclists lost 8.5 s, back as new IDs",
    "3 cyclists lost 10.3 s, back as new IDs", "-", "video", "tie", "occlusion, not a miss, for both", "E16; N16")
row(C, "ID kept through occlusion", "-", "Car 52365 recovers its ID after 8.9 s behind another car (E06)",
    "not possible by design (NSE never resumes an ID)", "-", "video", "Ouster",
    "E06: data + render check by Claude, not reviewed by a person", "E06")
row(C, "Object beyond NSE coverage (ambulance, E07/N07)", "-", "tracked (51118)", "no object (outside coverage)",
    "-", "video", "Ouster", "range difference, not an NSE miss", "E07; N07")


# Build the final DataFrame and save the comparison matrix as a CSV file.
df = pd.DataFrame(rows)
OUT.parent.mkdir(parents=True, exist_ok=True)
df.to_csv(OUT, index=False)

# Print the output location, row count, and summary counts for inspection.
print(f"wrote {OUT.relative_to(ROOT)}: {len(df)} rows")
print(df.groupby(["criterion", "comparable"]).size().unstack(fill_value=0))
print(df.groupby(["criterion", "favours"]).size().unstack(fill_value=0))