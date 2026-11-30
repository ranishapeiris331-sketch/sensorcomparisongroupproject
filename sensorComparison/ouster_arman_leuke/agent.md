# agent.md: context for AI agents working in this folder

Read this before changing anything in `ouster_arman_leuke/`. It explains what exists, why, and what
is still open. Last updated 2026-11-19 (status lines updated 2026-11-20).
**For the current stage of the whole project (presentation plan, NSE status, next steps), read `../agent.md` first.**

## Project in one paragraph
DS3a group project: compare two LiDAR perception systems at intersection K305, **Ouster BlueCity** and
**NewSense Engineering (NSE)**, on the same fixed window **2026-10-29 07:34:00–07:44:00** (600 s,
local CET = UTC+01:00). The plan and rules are in `shared_protocol/DS3a_LiDAR_Comparison_Team_Roadmap.pdf`.
Team split: **Arman + Leuke → Ouster** (done, video review done by Arman 2026-11-19), **Safeer + Hammad → NSE** (video review done 2026-11-20, in `nse_team/`),
**Dang → combine results, comparison matrix** (not started; dashboard postponed in favour of a compact presentation).

## Hard rules (from the roadmap, do not break)
- **Raw data is read-only:** `/home/arman/Projects/Data29OctVRU/ssdData/`. Never edit, move, rename or
  copy large raw folders into the repo.
- **Use exactly the 07:34–07:44 window.** If data is missing, report the coverage; never shift the window.
- **No accuracy claims:** there is no ground truth, so classification accuracy, precision/recall and
  position error are **N/A**. Only consistency and plausibility metrics are allowed.
- **Compare only values with the same definition, interval, unit and denominator.**
  Definitions are in `shared_protocol/metric_definitions.md`.
- Keep original class labels in raw results; the display grouping is for charts only.

## Folder map
```
sensorcomparisongroupproject/   (GitLab: git@lv-gitlab.intern.th-ab.de:s240792/sensorcomparisongroupproject.git)
  README.md                    <- repo overview (sensorComparison/ + nearMisses/)
sensorComparison/              <- the sensor comparison project (moved here 2026-12-01)
  README.md                    <- comparison overview: one folder per team
ouster_arman_leuke/            <- (inside sensorComparison/) everything from the Ouster pair lives here
  agent.md                     <- this file
  README.md                    <- human overview + reproduce commands
  .gitignore                   <- excludes the 552 MB full overlay video
  shared_protocol/
    DS3a_LiDAR_Comparison_Team_Roadmap.pdf
    metric_definitions.md      <- shared definitions + scoring rules (fixed 2026-11-20)
  ouster_team/                 <- Arman + Leuke deliverables
    analysis_notes.md          <- the 10 template sections + conclusion
    metrics.csv                <- every metric with id, value, unit, definition
    data_dictionary.csv
    evidence_log.csv           <- E01–E16 timestamped evidence (roadmap fields + id); E15 = video sync, E16 = bus scene
    comparison_matrix_ouster_column.csv   <- Ouster column for Dang's matrix
    tables/                    <- detailed CSVs (gaps, tracks, class changes, ID switches, ...)
    figures_and_clips/         <- fig01–fig09, screenshots/, clips/, full overlay mp4 (not in git; FAUbox link in README)
    code/
      objectlist_lib.py        <- sensor-agnostic loader + metric functions (reuse for NSE)
      run_ouster_analysis.py   <- writes metrics.csv, tables/, figures (~1 min)
      render_overlay.py        <- overlay video / snap / zoom / clip (see README)
      calibrate_video_clock.py <- camera clock phase + documented camera-vs-LiDAR offsets
```
Other teams (NSE: Safeer + Hammad; comparison/dashboard: Dang) use **their own folders in `sensorComparison/`**.
Do not put their work inside `ouster_arman_leuke/`.
Python env: `/home/arman/Projects/Data29OctVRU/.venv/bin/python` (pandas, numpy, scipy, matplotlib,
opencv-python-headless). System `python3` has no numpy.

## Data facts already established (do not re-derive)
- **Ouster object list:** `ssdData/K305_data_28_Oct_29_Oct/ouster_data/objectlist_ouster/*.json` (3 files, 5-min
  aggregation). Schema: `frames[] → {frame_timestamp{seconds,nanosec}, timestamp_local, objects[] →
  {track_id, class_name, score, bounding_box{position{x,y,z}, yaw, scale{x,y,z}}, velocity{x,y}}}`.
  **NSE uses the same schema** (files under `ssdData/.../K305/objectlist/`).
- **Ouster raw:** `ouster_data/raw_lidar_data_Ouster/<segment>/{lidar/*.pcd, label/*.json, conversion.json}`.
  PCD = binary x,y,z,intensity float32, **already in the same "world" frame as the boxes**. Labels are a
  per-scan copy of the object list.
- **Coordinates:** Ouster world frame, metres, z up, sensor at (−18.00, 3.50, 4.55). This **differs from the NSE
  frame**: transform before any spatial cross-sensor matching.
- **Coverage:** Ouster starts at **07:34:29.229**, so **29.2 s are missing** (coverage 570.8 s). It runs at 8.8 Hz
  with 685 one-frame gaps and **107 repeated timestamps (keep the first copy)**. The raw LiDAR has those
  scans, so the drops happen in perception/export.
- **Ouster starts every track as `Unknown`.** The Unknown→class step is not a class error. 494 tracks are never
  classified (almost all < 1 s).
- **Video sync (corrected 2026-11-19, important):** the Miovision burned-in clocks are **wrong relative to the
  LiDAR and to each other**. LiDAR time is the reference:
  **AngleView1 clock = LiDAR − 54 s, AngleView2 clock = LiDAR − 79 s** (View 1's clock reads 25 s more than View 2's).
  Arman found the offsets by watching the overlay. Reference point: **Ouster 07:35:20 = View 1 clock 07:34:26 =
  View 2 clock 07:34:01** (evidence E15, screenshot `ouster_073520_0.png`, clip `S01_sync_reference_073520.mp4`).
  An earlier automatic cross-correlation of camera motion vs LiDAR moving-object counts gave about +54 s (View 1)
  and +80 s (View 2), so the two estimates agree. Accuracy is about ±2 s (no sync signal).
  `render_overlay.py` applies the offsets (`VIDEOS` = file, clock at file position 0, offset) and reads the
  **full 1-hour files** in `MioVision_camera/full_video/`, because the trimmed files start too late after the shift.
  Clock phase of the full files: position 0 = 07:00:01.67 (View 1) / 07:00:01.56 (View 2). Each camera panel shows
  its offset, and `tables/render_frame_log.csv` logs the camera clock per frame. There is no camera calibration, so the
  overlay is shown **side by side**, not projected.
  - **The first two video versions were out of sync and have been replaced.** Version 1 used the burned-in clocks
    directly. Version 2 used −69 s / −44 s, "confirmed" by two trucks; that truck identification was wrong and the
    confirmation is withdrawn. Version 3 (current, −54 s / −79 s) re-rendered the video, every camera screenshot and
    every clip. Only the `zoom_*` close-ups (bird's-eye only) were unaffected. LiDAR metrics were never affected.
  - Do not "confirm" a sync with a single vehicle type (e.g. "a truck") unless the identity is unambiguous; that is
    how the −69 s / −44 s error happened.
  - Do not trust the burned-in clock in a camera frame when comparing with LiDAR; apply the offsets.
  - If the NSE team uses these videos, check that the NSE clock matches the Ouster clock first.
- **Headline Ouster results:** 275,163 detections, 54.8 objects per frame, 3,507 track IDs, median track 1.3 s,
  45.4 % of tracks < 1 s, up to 1,130 apparent ID switches (heuristic upper bound), positions smooth
  (0.06 m residual, 6 cm stopped jitter), 9.3 % of classified tracks change between known classes.
- **Validation:** an independent agent recomputed the core metrics from raw JSON with its own code. All
  matched. Its fixes (occluder rule, wording, timestamp-order metric, evidence corrections) are applied.

## Interpretation pitfalls (learned the hard way)
- **E05 is not "one pedestrian split into 10 IDs".** The 10 short IDs run about 0.5 m beside pedestrian 33619,
  which keeps one ID throughout. It is either a second person whose track keeps breaking, or duplicate
  detections. Keep this cautious wording.
- The dense pedestrian/cyclist cluster near (−8, −16) m is **probably real**: it waits, then moves off together at
  07:36:00–07:36:30. With the current sync (−54 s / −79 s), View 1 shows a group waiting at its far-left corner at
  07:35:30–07:36:00 and about 15 pedestrians and cyclists crossing at 07:36:20, matching the timing, but the spot is
  not matched one-to-one. Earlier camera claims made with wrong syncs are withdrawn. Arman's video review confirmed
  it (E03): the group stands until 07:36:04, and about 18–20 pedestrians and cyclists cross the same spot at 07:36:20.
- The (0, −33) m position hotspot (E11) is a parking lot outside both camera views (Arman, local knowledge): the
  cars are most likely parked and only their boxes jump. Do not describe it as a road-user problem.
- The 0.5 m duplicate test mostly catches people walking side by side. The primary test is < 0.3 m.
- Raw totals are not comparable across sensors with different coverage. Use per covered minute or per frame.

## OPEN TASKS
### Human review: DONE (Arman, 2026-11-19)
Arman watched the corrected-sync video and reviewed E03, E05, E07, E08, E11 and E15, and added row
**E16** (bus scene 07:43:15–29: 3 cyclists hidden by Bus 51494 for about 8.5 s, then re-detected as new Pedestrian
IDs). A second review (Arman, 2026-11-20) found the cyclists fully hidden by the bus during the gap, so E16 is
occlusion with class error and ID loss, not a miss (NSE behaves the same, N16). His findings are in `evidence_log.csv` (`reviewed_by` = "Arman (video review 2026-11-19)") and in
`analysis_notes.md` §4–§10. E05 and E11 stay open because those spots are outside the camera views.
Rows without Arman's name (E01, E02, E04, E06, E09, E10, E12–E14) are data-derived or agent visual checks; do not add
a person's name to them unless that person says they reviewed them.
- The full overlay video (553 MB, git-ignored) is on FAUbox:
  https://faubox.rrze.uni-erlangen.de/getlink/fiPCetwXu2ZpQcjEz9rP2o/ouster_overlay_0734-0744.mp4 (also linked in `README.md`).

### Team actions
- Superseded on 2026-11-20: the definitions and scoring rules are fixed, the NSE video review is done, and the
  remaining steps (NSE pipeline run, combined matrix, deck) are listed in `../agent.md`.
- If a definition in `shared_protocol/metric_definitions.md` changes, rerun `ouster_team/code/run_ouster_analysis.py`
  so both sensors use the same definitions. The combined matrix starts from
  `ouster_arman_leuke/ouster_team/comparison_matrix_ouster_column.csv`.

### Fine for an agent to do
- Rerun or extend the analysis, add metrics, fix figures. Rerun `run_ouster_analysis.py` and update
  `analysis_notes.md`, `evidence_log.csv` and `comparison_matrix_ouster_column.csv` whenever numbers change.
- Help the NSE team by pointing `objectlist_lib.load_object_list()` at the NSE files. Their deliverables go in their
  own folder in `sensorComparison/`, not in `ouster_arman_leuke/`.
- New screenshots or clips: `render_overlay.py snap|zoom|clip` (see README).

## Git / GitLab
Repo: `git@lv-gitlab.intern.th-ab.de:s240792/sensorcomparisongroupproject.git`. Local clone:
`/home/arman/Projects/Data29OctVRU/groupProject/sensorcomparisongroupproject/` (SSH key `~/.ssh/VRU_PRJ`,
set in the clone's `core.sshCommand`). First pushed 2026-11-19.
Never commit the full overlay video (552 MB, git-ignored) or raw data. Ask the user before pushing.
