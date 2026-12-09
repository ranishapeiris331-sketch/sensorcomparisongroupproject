# Code Guide: Sensor Comparison & Near-Miss Project

Updated 2026-12-09

## Overview

The code turns raw LiDAR object lists from intersection K305 (2026-10-29) into tables, figures, videos and a presentation. Everything is plain Python scripts. There is no package to install and no server, except the small review dashboard.

The repo holds two projects that share the same input data:

1. **Sensor comparison** (`sensorComparison/`, finished). It compares two LiDAR systems, **Ouster BlueCity** and **NewSense Engineering (NSE)**, on one fixed window, 07:34:00–07:44:00 (600 s). The same metric pipeline runs on each sensor. The results are joined into a comparison matrix, a weighted scorecard and a slide deck.
2. **Near-miss analysis** (`nearMisses/`, active since 2026-12-01). It finds dangerous moments between vulnerable road users (pedestrians, cyclists) and motor vehicles inside one marked zone. It runs on one sensor at a time and uses two standard safety measures, TTC and PET. A Streamlit dashboard lets a person check each event on video.

Both projects read the same kind of input: a JSON object list per sensor, with one entry per frame (10 per second) and, in each frame, every detected object with its position, size, heading, velocity, class and track ID.

![How the scripts connect](images/code_flow_diagram.png)

Both analysis scripts import the same loader and metric functions from `objectlist_lib.py`. The near-miss run has its own library, `nearmiss_lib.py`, and the dashboard reuses the overlay videos from the sensor comparison.

## Repository layout

Each script finds its files from its own location, so it runs from any working folder. Raw data is never in the repo: it is read from `/home/arman/Projects/Data29OctVRU/ssdData/` and never changed.

| File | What it does |
| --- | --- |
| `sensorComparison/ouster_arman_leuke/ouster_team/code/objectlist_lib.py` | Shared loader and metric functions: loads any object list, builds the track table, finds class changes, gaps, handovers, duplicates and position steps |
| `.../ouster_team/code/run_ouster_analysis.py` | Ouster pipeline: computes all metrics, writes `metrics.csv`, `tables/*.csv` and figures |
| `.../ouster_team/code/render_overlay.py` | Ouster validation video: camera views next to a bird's-eye view of the LiDAR boxes |
| `.../ouster_team/code/calibrate_video_clock.py` | Measures the time offset between the camera clocks and LiDAR time |
| `sensorComparison/nse_team/code/run_nse_analysis.py` | NSE pipeline: same steps and definitions as Ouster, so both `metrics.csv` files join on `metric_id` |
| `sensorComparison/nse_team/code/render_overlay_nse.py` | NSE validation video (same layout as Ouster); also holds the NSE → Ouster coordinate transform |
| `sensorComparison/combined_results/code/build_comparison_matrix.py` | Joins both `metrics.csv` files into `comparison_matrix.csv` (one row per metric) |
| `sensorComparison/combined_results/code/build_scorecard.py` | Applies the fixed weights and verdicts and writes `scorecard.csv` |
| `sensorComparison/presentation/build_deck.py` | Builds the PowerPoint deck from the matrix and scorecard |
| `nearMisses/code/nearmiss_lib.py` | Near-miss core: loading, zone, transform, TTC, PET, event merging (no sensor-specific code) |
| `nearMisses/code/run_near_miss.py` | Command line for one near-miss run: writes events, summaries and charts |
| `nearMisses/code/validate_synthetic.py` | Proof: made-up scenes with known answers run through the real pipeline |
| `nearMisses/configs/*.toml` | Settings: zone, thresholds, class roles (`analysis.toml`) and per-sensor files, window and transform (`ouster.toml`, `nse.toml`) |
| `nearMisses/app/dashboard.py` | Streamlit dashboard to review each near-miss event on video |

The written rules behind the comparison metrics are in `sensorComparison/ouster_arman_leuke/shared_protocol/metric_definitions.md`. Read it next to the code: every metric in both pipelines follows it.

## Sensor comparison: how the code works

The comparison is fair because both sensors go through the same code with the same definitions, and only the final step puts them side by side. The pipeline has four stages.

### 1. Load the object list (`objectlist_lib.py`)

`load_object_list()` reads the JSON files (also straight from a zip) and flattens them into one table, `det`, with one row per detected object per frame: time, track ID, class, position (x, y, z), heading (yaw), box size (L, W, H) and velocity (vx, vy). While loading it:

- keeps only the first copy when the same frame timestamp appears twice;
- cuts the data to the window 07:34:00–07:44:00 (CET, UTC+01:00);
- adds `t` (seconds from window start), `speed` and `group` (VRU-ped, VRU-bike, Vehicle or Unknown, from the `GROUP` map).

All thresholds sit as constants at the top of the file, for example a short track is under 1 s, a gap is a frame interval over 1.5 × 0.1 s, and a duplicate is two IDs closer than 0.3 m in at least 5 frames. Change them there, never inside the functions.

### 2. Compute metrics per sensor (`run_ouster_analysis.py`, `run_nse_analysis.py`)

Each script is one long top-to-bottom run, split by comment banners into the sections of the analysis template:

1. **Identification and dictionary:** what the files contain.
2. **Data quality:** frames delivered, gaps, repeated timestamps, coverage per minute.
3. **Detection:** objects per frame, density map, duplicates.
4. **Classification:** class mix, class changes inside a track.
5. **Tracking:** track lifetime, short tracks, interruptions, handovers (a track ends and a new ID starts close by within 2 s, a likely ID switch).
6. **Position quality:** jumps between frames compared with the reported velocity, jitter of stopped cars.
7. **Robustness:** how the results change with object density, range and occlusion (is the line of sight to an object blocked by another box?).
8. **Figures:** `fig01`–`fig09`.

Every result is recorded with `metric(section, metric_id, name, value, unit, definition)` and written to `metrics.csv`. The `metric_id` is the same in both scripts, which is what lets the next stage join them.

The NSE script is a copy of the Ouster one with three differences: NSE numbers track IDs per class, so a track is keyed by class + ID (shown as `Pedestrian:15280`) and class changes are N/A; it reads from the zip; and map figures are drawn in the Ouster frame with the transform from `render_overlay_nse.py` (metrics stay in NSE's own frame).

### 3. Check on video (`render_overlay.py`, `render_overlay_nse.py`)

There is no ground truth, so people checked the numbers by eye. The overlay scripts render a 10-minute video: the two Miovision camera views on the left, a bird's-eye view of the LiDAR points with boxes, IDs and 3-second trails on the right. The camera clocks are not in sync with the LiDAR: AngleView1 = LiDAR time − 54 s, AngleView2 = LiDAR time − 79 s (measured with `calibrate_video_clock.py`). Reviewers wrote what they saw into `evidence_log.csv` (Ouster E01–E16, NSE N01–N28). The scripts also cut snapshots (`snap`) and clips (`clip`).

### 4. Combine and score (`combined_results/code/`, `presentation/`)

- `build_comparison_matrix.py` reads both `metrics.csv` files and the evidence logs and writes one row per comparison with both values, which value is better, and a `comparable` flag (yes, caveat, no, context or video). Only rows with the same definition, interval, unit and denominator are scored.
- `build_scorecard.py` holds the six criteria with their fixed weights (tracking 30, detection 20, data quality 20, position 15, classification 10, robustness 5) and the verdict per criterion. A win earns the full weight, a tie half each. It scores twice, with fixed and with equal weights: the same winner under both gives a verdict, otherwise “no clear overall winner” (the current result: 55/45 and 50/50).
- `build_deck.py` reads the matrix and scorecard and draws the slides with `python-pptx`, so a changed number updates the deck when you rebuild it.

## Near-miss project: how the code works

The near-miss code is written to work on any sensor: `nearmiss_lib.py` has no sensor names in it, and everything sensor-specific comes from a TOML config. One run = one sensor; Ouster and NSE data are never mixed.

### The two safety measures

- **TTC (Time-to-Collision):** if both road users keep their current velocity, how many seconds until their boxes touch? Near miss if TTC ≤ 1.5 s.
- **PET (Post-Encroachment Time):** where the two paths cross, how much time passes between the first and the second road user reaching that point? Near miss if PET ≤ 1.5 s; 1.5–5 s is logged as an “interaction”.

Severity: **serious** if min(TTC, PET) < 1 s, **conflict** up to 1.5 s. The thresholds are the FHWA SSAM defaults.

### Settings (`configs/`)

- `analysis.toml` (shared): the zone polygon, a 10 m buffer around it, all thresholds, and the class roles (`vru`, `vehicle`, `separate` for NSE Motorcycle, which is often a cyclist).
- `ouster.toml`, `nse.toml` (per sensor): input files, time window, track key (`track_id` or `class_and_track_id`), the rotation and shift that move the sensor's coordinates into the zone frame (the Ouster world frame), and the camera clock offsets.

A new sensor or a new time window needs only a new config, not new code.

### What one run does (`run_near_miss.py` → `nearmiss_lib.py`)

1. **Load:** `load_object_list()` reads the frames in the window; `coverage()` records how many seconds of data exist.
2. **Prepare:** `prepare()` builds the track key, gives each track one class (its most common known label), maps it to a role, drops everything else, moves positions, velocities and headings into the zone frame (`Transform`), fills missing velocities from positions, and keeps only road users within 10 m of the zone.
3. **TTC:** `ttc_rows()` checks every VRU–vehicle pair in every frame. A cheap circle test throws out far pairs first; then both oriented boxes are moved forward in 0.05 s steps until they overlap (`_boxes_overlap()`, a separating-axis test). `ttc_events()` joins consecutive frames of the same pair (gaps < 1 s) into one event and keeps its worst frame.
4. **PET:** `pet_events()` finds where a VRU path and a vehicle path cross inside the zone and takes the difference in passing times; the smallest PET per pair is kept.
5. **Combine:** `combine()` keeps only events whose conflict point is inside the zone, merges a TTC event and a PET crossing of the same pair within 3 s into one row, and adds severity, speeds, angle and the camera clock times.
6. **Write:** `events.csv`, `summary_by_pair.csv`, `summary_per_minute.csv`, `run_info.json`, `map.png` and `timeline.png` in `outputs/<sensor>/`.

Version 1 has no plausibility filters on purpose: duplicate boxes and ghost tracks still create events. Columns such as `overlap_now`, `track_duration_s` and `track_n_obs` are already in `events.csv` so filters can be added later.

### Proof that it works (`validate_synthetic.py`)

The script builds 12 made-up scenes whose answers follow from simple physics: 6 that must be found (for example a car braking towards a pedestrian, TTC 0.50 s) and 6 that must not (a safe pass, the same scene 3 m outside the zone, pedestrian vs pedestrian, and others). It writes them in both sensors' JSON styles, runs them through the unchanged pipeline and compares. Exit code 0 means all 24 checks pass.

### Review dashboard (`app/dashboard.py`)

A Streamlit app that reads both `events.csv` files without changing them. The sidebar filters by sensor, type, severity, class and review status. For the chosen event it plays the overlay video from `worst_s_from_window_start`, and a form stores the reviewer's decision (genuine, not genuine, not visible, insufficient evidence) with notes in a local SQLite file, `app/data/reviews.db`. The videos and the database are git-ignored, so each machine links its own copies into `nearMisses/videos/`.

## How to run

Use the project's Python environment, `/home/arman/Projects/Data29OctVRU/.venv/bin/python` (the system `python3` has no numpy). Below it is written as `$PY`. Run the comparison scripts in this order, because each one reads the previous one's output.

```bash
PY=/home/arman/Projects/Data29OctVRU/.venv/bin/python

# Sensor comparison (from sensorComparison/)
$PY ouster_arman_leuke/ouster_team/code/run_ouster_analysis.py   # Ouster metrics, tables, figures
$PY nse_team/code/run_nse_analysis.py                            # NSE metrics, tables, figures
$PY combined_results/code/build_comparison_matrix.py             # comparison_matrix.csv
$PY combined_results/code/build_scorecard.py                     # scorecard.csv
$PY presentation/build_deck.py                                   # the .pptx deck
$PY ouster_arman_leuke/ouster_team/code/render_overlay.py snap 07:36:12.3   # one screenshot

# Near misses (from nearMisses/code/)
$PY run_near_miss.py --sensor ouster        # about 10 s
$PY run_near_miss.py --sensor nse           # about 12 s
$PY validate_synthetic.py                   # exit code 0 = all checks pass

# Review dashboard (from nearMisses/app/)
/home/arman/Projects/Data29OctVRU/.venv/bin/streamlit run dashboard.py
```

The overlay videos (`render_overlay*.py video`) take long and are not in git; get them from FAUbox if they are missing.

## Rules for changing the code

- **Raw data is read-only.** Scripts only read from `ssdData/`; never write there or copy raw data or full videos into git.
- **Change a threshold in one place:** the constants at the top of `objectlist_lib.py`, or the TOML files for near misses.
- **Keep both sensors on the same definitions.** A change to a metric in the Ouster script must also go into the NSE script, otherwise the matrix compares different things.
- **No accuracy claims.** There is no ground truth, so the code reports consistency (gaps, duplicates, ID switches), never precision, recall or position error.
- **Times:** all data is stored as epoch nanoseconds (UTC) and shown in CET (UTC+01:00).

## Glossary

| Term | Meaning |
| --- | --- |
| Object list | The sensor's output: per frame, every detected object with box, velocity, class and track ID |
| Frame | One snapshot, 10 per second (10 Hz) |
| Track / track ID | The same object followed over frames under one ID |
| VRU | Vulnerable road user: pedestrian or cyclist |
| BEV | Bird's-eye view, the top-down picture of the LiDAR points |
| Zone frame | The Ouster world coordinates, in metres; NSE data is rotated and shifted into it |
| ID switch / handover | One real object that gets a new track ID partway through |
| Duplicate | Two track IDs on top of each other (< 0.3 m apart) for the same object |
| TTC, PET | The two near-miss measures, explained above |
