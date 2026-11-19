# Ouster BlueCity: analysis notes (DS3a sensor comparison)

**Team:** Arman + Leuke · **Window:** 2026-10-29 07:34:00–07:44:00 (600 s) · **Prepared:** 2026-11-19
**Status:** draft for team review. Items marked *NEEDS human video review* in `evidence_log.csv`
have not been checked by a person yet.

Definitions: `../shared_protocol/metric_definitions.md`. All numbers come from `metrics.csv` and `tables/`.
Rerun everything with `code/run_ouster_analysis.py` (about 1 min) and `code/render_overlay.py video` (about 5 min).

---

## 1. Dataset identification

| Item | Value |
|---|---|
| Sensor | Ouster BlueCity, LiDAR serial 992519001027, intersection K305 |
| Object list | `ssdData/K305_data_28_Oct_29_Oct/ouster_data/objectlist_ouster/` – `k305_object_list_2026-10-29_07-30_to_07-34.json`, `…07-35_to_07-39.json`, `…07-40_to_07-44.json` (JSON, 5-min aggregation) |
| Raw LiDAR | `ouster_data/raw_lidar_data_Ouster/20261029_0734…0744/` – 6 two-minute segments, each with `lidar/*.pcd` (binary PCD, x y z intensity float32), `label/*.json` (per-scan copy of the object list), `conversion.json` (sensor pose, scan timing) |
| Reference video | `MioVision_camera/full_video/AngleView1/Standard_SCU3K2_2026-10-29_0600.002.mp4`, `AngleView2/Standard_SCU4YV_…mp4` (720×480, 29.97 fps, 1 h). **Burned-in camera clocks are offset from LiDAR time: AngleView1 −54 s, AngleView2 −79 s** (see §9, E15) |
| Date | 2026-10-29 (CET, UTC+01:00) |
| Actual start / end in window | **07:34:29.229 / 07:43:59.931** |
| Actual coverage | **570.8 s = 95.1 % of 600 s**. **29.2 s missing at the start** (the recording begins 07:34:29.23); nothing missing at the end (the data continues to 07:44:21) |
| Timestamps | `frame_timestamp{seconds,nanosec}` = Unix epoch UTC, one entry per LiDAR frame; `timestamp_local` = same moment with +01:00 |
| Metadata | intersection_id k305, topic object_list, aggregation 5 min; conversion.json: timezone Europe/Berlin, label tolerance 150 ms, time_reference "end" |

Full file list with sizes: `tables/file_inventory.csv`; key facts: `tables/dataset_identification.csv`.

## 2. Data dictionary

See `data_dictionary.csv`. Key points:
- Fields per object: `track_id`, `class_name` (13 labels), `score` (0–1), box centre `x,y,z`,
  `yaw` (rad), size `scale.x/y/z` = length/width/height, `velocity.x/y`.
- **Units are metres and m/s, confirmed.** Box sizes are realistic (car ≈ 4.4 × 1.9 × 1.5 m,
  pedestrian ≈ 0.7 × 0.7 × 1.7 m), the sensor pose translation is in metres, and reported velocity
  matches displacement (median ratio 1.004).
- **Coordinate system:** the Ouster "world" frame. It is 3D with z up, and the sensor sits at (−18.00, 3.50, 4.55)
  with about 5° tilt. The object list, per-scan labels and raw point clouds all share this frame (checked: the
  label positions equal the object list exactly, and in a sample frame 92 % of boxes contain raw points). **It is not the NSE frame**; a
  transform would be needed before any spatial cross-sensor comparison.
- `score` is a vendor confidence (0.0 for Unknown/Filler), **not an accuracy**.

## 3. Data quality

| Metric | Value |
|---|---|
| Object-list files / raw PCD scans in window | 3 / 5,693 |
| Frame entries (incl. repeats) / unique frames | 5,130 / **5,023** |
| Expected frames at 10 Hz over coverage | 5,708 → **88.0 % delivered, effective 8.8 Hz** |
| Timestamp gaps > 150 ms | **685**, all single missing frames (max gap 0.20 s), 68.5 s lost in total |
| Repeated timestamps | **107** (2nd copy differs slightly; first copy kept) |
| Object observations | 275,163 (281,143 including repeated frames) |
| Null values / invalid values / same ID twice in a frame / parse errors | 0 / 0 / 0 / 0 |
| Frames out of time order / timestamp_local ≠ frame_timestamp | 0 / 0 |
| Raw LiDAR: lost scans (sensor_frame_id jumps) | 14 |
| Raw scans without their own object-list frame | 683 → object-list drop-outs happen in perception/export, **not** in the LiDAR |
| Non-finite raw points | 0 |

Figure: `figures_and_clips/fig01_coverage_timeline.png`. Lists: `tables/frame_gaps.csv`,
`tables/repeated_frames.csv`, `tables/per_minute.csv`.
**Data quality is good in content (no invalid values) but weaker in timing:** the late start,
12 % of frames missing, and repeated timestamps.

## 4. Detection

| Metric | Value |
|---|---|
| Total detections | **275,163** |
| Detections per minute (covered time) | **28,924** |
| Objects per delivered frame | mean **54.8**, 95th pct 71, max 81 (07:34:30.8) |
| By class (original labels) | Car 127,578 (46.4 %), Pedestrian 102,216 (37.1 %), Cyclist 30,354 (11.0 %), Unknown 6,721 (2.4 %), Truck 4,174, Bus 2,080, trailer 1,009, truck with trailer 567, tram 392, car with trailer 42, LARGE_VEHICLE 21, Filler 6, VEHICLE 3 |
| Suspected duplicates (< 0.3 m, ≥ 5 frames) | **12 pairs**, 0.6 % of tracks, 1.3 % of frames |
| … sensitivity (< 0.5 m) | 294 pairs, 10.0 % of tracks: mostly pedestrian–pedestrian in dense groups, so ambiguous |

Reviewed examples: a pedestrian box on top of a cyclist (E09, 07:39:43), the dense VRU group (E03, 07:35:30–07:36:45;
camera confirmation pending), and the peak load (E04). **Misses could not be counted.** There is no ground truth,
and the cameras do not show the same area as the LiDAR one-to-one.
Per-minute counts: `tables/per_minute.csv`; class table: `tables/class_counts.csv`; charts: fig02, fig03.

## 5. Classification

| Metric | Value |
|---|---|
| Tracks by main class | Pedestrian 1,491 · Car 1,111 · Unknown 494 · Cyclist 324 · Truck 33 · Bus 29 · trailer 11 · truck with trailer 9 · tram 3 · car with trailer 2 |
| Label changes inside tracks | 3,681. Of these, 2,908 are the initial Unknown → class step, which is normal for Ouster |
| Changes between two known classes | **725 events in 275 tracks**; 281 tracks (9.3 % of classified tracks) carry ≥ 2 known labels |
| Most common swaps | Pedestrian↔Cyclist 349, Car↔Truck 285, Bus↔Truck 20 |
| Tracks with ≥ 3 label changes | 140 |
| Time to first known label | median 0.1 s (90th pct 0.2 s) |
| Never classified | 494 tracks (14.1 %); 99.4 % of them last < 1 s |
| Plausibility: median speed when moving | Pedestrian 1.39 m/s, Cyclist 3.67 m/s, Car 5.24 m/s: plausible |

Example: track 51118 flips Car↔Truck 93 times over 88 s (E07). **True classification accuracy is N/A**
because there are no labels. Transition matrix: `tables/class_transition_matrix.csv`, fig07.

## 6. Tracking

| Metric | Value |
|---|---|
| Unique track IDs | **3,507** |
| Track duration | mean 9.1 s, **median 1.3 s** (2.1 s for classified tracks), 90th pct 25.8 s, max 145 s |
| Observations per track | median 12, mean 78 |
| Short tracks < 1 s (proposed threshold, pending NSE confirmation) | **1,592 = 45.4 %**; 36.5 % among classified tracks. < 3 s: 61.9 % |
| Continuity (obs / frames in life) | 0.98 |
| Interruptions, same ID recovered | 411 in 317 tracks, median gap 2.1 s |
| Apparent ID switches / fragmentation (≤ 2 s, ≤ 3 m) | **1,130 candidates (32 % of tracks) → 1.48 IDs per stitched object** (strict ≤ 1 s, ≤ 1.5 m: 648, 1.23 IDs/object) |

By class (`tables/track_stats_by_class.csv`): Cars median 2.9 s, Cyclists 4.1 s, Pedestrians 1.6 s,
Unknown 0.5 s. **Tracking is the weakest area**: many short IDs, especially for pedestrians in groups
(see E05). There, 10 short IDs follow one another about 0.5 m beside a pedestrian that keeps one stable ID.
On the positive side, IDs are often **kept through long occlusions** (E06: a car hidden for 8.9 s behind another car, with a bus passing,
returns with the same ID). The ID-switch count is an upper bound; the sensitivity grid is in
`tables/handover_sensitivity.csv`. Figures: fig04, fig09.

## 7. Position

| Metric | Value |
|---|---|
| Units / system | metres, Ouster world frame (3D, z up) |
| Steps evaluated | 271,243 |
| Displacement vs reported velocity (moving) | median residual **0.06 m**, 99th pct 1.44 m; speed ratio 1.004 |
| Position jumps > 1 m off the reported motion | 2,824 (1.04 % of steps); > 3 m in one step: 232 (0.09 %) |
| Implied-speed outliers | 5,665 (2.1 % of steps), mostly pedestrian jitter over 0.1 s steps |
| Heading flips > 150° (moving) | 662 (0.5 %); median heading change 0.5° per step |
| Stopped-car jitter | median **6 cm** |
| Car length stability within track | median CV 2.9 % |

Positions are **smooth and physically plausible for most of the data**. Outliers cluster at one spot
around (0, −33) m (E11), and there are isolated box reassignments (E10). **Absolute position accuracy is N/A**
because there are no reference positions. Outlier list: `tables/position_outliers.csv`; fig06.

## 8. Robustness

- **Occlusion:** 50 % of the 411 recovered interruptions had a vehicle box crossing the sensor's line of sight
  at the moment of loss, so the tracker bridges occlusions with the same ID (E06). 273 track ends (7.9 %)
  were occluded with no recovery (E08: a 103-s cyclist track ends behind a car).
- **Overlap / groups:** dense pedestrian and cyclist groups at the crossing south of the sensor produce most
  short IDs and suspected duplicates (E03, E05, E09). 7.2 % of track ends overlap another object.
- **Dense traffic:** ID switches per 1000 observations rise from 3.6 (low density, 44 objects/frame)
  to 4.3 (high density, 66 objects/frame), and interruptions stay at 1.3–1.8. That is a moderate effect
  (`tables/robustness_density.csv`, fig08).
- **Scene edges and range:** 64 % of track ends are at the edge of the covered area (normal exits).
  Coverage is 4,868 m², and the 95th-percentile range is 73 m. The Unknown-label share stays low out to 60 m+ (≤ 3.2 %)
  (`tables/robustness_range.csv`, fig05).

## 9. Video validation

- **Rendered overlay:** `figures_and_clips/ouster_overlay_0734-0744.mp4` (not in git; download: https://faubox.rrze.uni-erlangen.de/getlink/fiPCetwXu2ZpQcjEz9rP2o/ouster_overlay_0734-0744.mp4). It covers the full 600 s at 10 fps,
  1680×960, 552 MB. Left: both Miovision views. Right: a bird's-eye view of the raw point cloud with
  object-list boxes, IDs and 3-s trails. Banners mark "no Ouster data" (07:34:00–07:34:29) and
  "object-list frame missing". The per-frame log is in `tables/render_frame_log.csv`.
- **Sync (corrected 2026-11-19):** the burned-in camera clocks do **not** match the LiDAR clock or each other.
  Content offsets: **AngleView1 clock = LiDAR − 54 s, AngleView2 clock = LiDAR − 79 s** (View 1's clock reads 25 s
  more than View 2's). Arman found them by watching the overlay (reference point: Ouster 07:35:20 = View 1 clock
  07:34:26 = View 2 clock 07:34:01, screenshot `ouster_073520_0.png`, clip S01). They agree with an earlier automatic
  cross-correlation of camera motion against LiDAR moving-object counts (about 54 s / 80 s).
  LiDAR time is the reference. Because of the shift, the overlay uses the full 1-hour camera files (clock phase
  measured with `code/calibrate_video_clock.py`: file position 0 = 07:00:01.67 / 07:00:01.56). Each camera panel is
  labelled with its offset, and `tables/render_frame_log.csv` lists the camera clock shown in every output frame.
  The first two versions of the video were out of sync and have been replaced: the first used the burned-in clocks
  directly, the second used −69 s / −44 s, based on a truck "confirmation" that was a misidentification (withdrawn).
- **Not projected into the camera:** there is no camera intrinsic/extrinsic calibration, so the overlay is
  side by side.
- **Timestamps reviewed:** 07:34:10, 07:34:30.8, 07:34:31, 07:34:35, 07:34:42–54, 07:35:20 (sync reference),
  07:35:30, 07:36:00, 07:36:20, 07:36:39, 07:38:00, 07:39:43.8, 07:41:50–52.5, 07:42:34, 07:43:10, 07:43:15–24,
  07:43:55. Screenshots are in `figures_and_clips/screenshots/` (`zoom_*` = bird's-eye close-ups, not affected by
  the camera sync); clips E01, E03a/b, E05–E08 and the sync reference S01 (07:35:10–07:35:30) are in
  `figures_and_clips/clips/`. All camera screenshots and clips were regenerated with the corrected sync.
- **Findings (draft, human review pending):** with the corrected sync, View 1 shows a group of people waiting at the
  far-left corner at 07:35:30–07:36:00 and a group of about 15 pedestrians and cyclists crossing towards the camera
  at 07:36:20, which matches the timing of the LiDAR VRU group waiting and moving off (E03). At 07:38:00 View 1
  shows several cyclists and pedestrians crossing while Ouster has a stream of cyclists and pedestrians on the
  diagonal path (E14). Individual objects were not matched one-to-one. The cameras cover only part of the LiDAR
  area, so far-range events (E03, E05, E11) still need human review against the video.
- Requested examples: normal traffic E14; pedestrian E03; cyclist E09/E08; occlusion/overlap E06/E05;
  failure cases E05, E08, E10.

## 10. Conclusion

**Strengths (supported by evidence)**
- Clean content: 0 nulls, 0 invalid values, 0 parse errors, metric units confirmed, and raw point clouds
  in the same frame as the boxes. This makes rendering and verification straightforward.
- Wide coverage: about 4,900 m² and a 73-m range (95th pct), with a low Unknown share even far away.
- Smooth, plausible positions: 6 cm residual against reported velocity, 6 cm stopped jitter, 0.5 % heading
  flips, and plausible speeds per class.
- Occlusions are often bridged with the same ID (50 % of recoveries happen behind a vehicle).

**Weaknesses (supported by evidence)**
- 29.2 s of the window is missing, and the frame rate is 8.8 Hz with 107 repeated timestamps.
- Many short tracks: 45 % < 1 s, median duration 1.3 s, and 14 % never classified.
- Fragmentation in VRU groups: up to 1,130 apparent ID switches (upper bound) and chains of short IDs beside
  stable tracks.
- Label instability: Pedestrian↔Cyclist and Car↔Truck swaps in 9.3 % of classified tracks.

**Unresolved:** whether E05-type chains are second persons or duplicates; the exact miss rate; the cause of
the position hotspot at (0, −33) m; the exact camera offsets to better than about ±2 s
(−54 s / −79 s, found by watching, not from a sync signal; to be re-checked on further road users).

**Confidence:** high for data-quality and descriptive metrics; medium for tracking and robustness
(heuristic thresholds, a sensitivity grid is provided); **no claims on accuracy** (no ground truth).

**What the evidence does / does not support:** it supports statements about completeness, consistency and
stability of the Ouster output in this 10-minute sample. It does **not** support statements about true
detection rate, classification accuracy or position error.

---

### Handover values for Dang's comparison matrix
`comparison_matrix_ouster_column.csv` gives the Ouster column for each row of the roadmap's matrix, with
definitions. **Do not compare** raw totals (detections, tracks) with NSE without normalising by covered
time or per frame: Ouster covers 570.8 s, not 600 s.
