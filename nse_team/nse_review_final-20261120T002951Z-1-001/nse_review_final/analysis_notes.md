# NewSense Engineering (NSE) LiDAR Analysis — 29 October 2026 (07:34–07:44 CET)

- **Author / Analyst**: Gallage Leuke Ranisha Peiris (NSE Team)
- **Review Date**: 20 November 2026

## 1. Dataset Identification
- **Sensor**: NewSense Engineering (NSE) LiDAR
- **Source Folder & Files**: `~/comparison_10min/newsense_objectlist/` (`k305_object_list_2026-10-29_07-30_to_07-34.json`, `07-35_to_07-39.json`, `07-40_to_07-44.json`)
- **Analysis Window**: 29 October 2026, `07:34:00.009` – `07:43:59.909` CET (`599.9` seconds)
- **Format**: JSON object lists (`frames` -> `objects`)

## 2. Data Dictionary
- Full schema documented in `nse_team/data_dictionary.csv`.
- Object coordinates (`bounding_box.position.x`, `bounding_box.position.y`, `bounding_box.position.z`) are in meters in the local K305 intersection Cartesian frame; timestamps are converted to `Europe/Berlin` (CET).
- **Schema Rule (Per-Class IDs)**: NSE assigns `track_id` independently per `class_name`. Unique physical tracks must be keyed by `(class_name, track_id)`.

## 3. Data Quality
- **Actual Time Coverage**: `599.9` s out of `600.0` s (`0.1` s boundary offset; `99.98%` coverage)
- **Unique Timestamps**: `6,000` frames (consistent `10.0 Hz` sampling)
- **Timestamp Gaps (> 1.0 s)**: `0` (maximum consecutive gap: `0.102` s)
- **Duplicate `(time, class_name, track_id)` Records**: `0`
- **Null/Invalid Coordinates**: `0`

## 4. Detection
- **Total Detections (Observations)**: `201,879` (`20,187.9` detections/minute)
- **Unique Tracks**: `1,777` (with 5 numeric IDs shared across `Cyclist` and `Van`, representing `1,782` distinct `(class_name, track_id)` objects)
- **Stationary Objects**: Two static Pedestrian detections (`Pedestrian 15280` for `599.9` s, `0.11` m displacement; `Pedestrian 101947` for `362.9` s, `0.00` m displacement) persist without movement (`N23`).

## 5. Classification
- **Class Distribution (Observations / Track IDs)**:
  - **Pedestrian**: `104,699` obs (`51.86%`) / `814` tracks
  - **Car**: `50,110` obs (`24.82%`) / `412` tracks
  - **Cyclist**: `30,495` obs (`15.11%`) / `345` tracks
  - **Motorcycle**: `8,860` obs (`4.39%`) / `146` tracks
  - **Van**: `4,830` obs (`2.39%`) / `38` tracks
  - **Truck**: `1,631` obs (`0.81%`) / `16` tracks
  - **Bus**: `1,254` obs (`0.62%`) / `6` tracks
- **Per-Class ID Numbering (Correction to Earlier Note)**: Earlier inspection flagged 5 track IDs (`9718`, `9735`, `9782`, `9801`, `9841`) appearing under both `Cyclist` and `Van`. Data lookup (`N20`) confirms these are **two separate physical objects sharing a numeric ID** because NSE numbers track IDs per class (e.g., `Cyclist 9718` appears at `07:34:14–07:34:18`, while `Van 9718` appears three minutes later at `07:37:16–07:37:19`). Across all individual objects, **0 intra-track class switches** occurred.
- **Limitation**: Without frame-level ground-truth labels, classification precision/recall cannot be reported.

## 6. Tracking
- **Unique Track IDs**: `1,777` (`113.61` mean observations/track)
- **Track Duration**: Min `0.0` s, Mean `11.97` s, Median `5.2` s, Max `599.9` s
- **Short/Broken Tracks (< 5 obs / < 0.5 s)**: Only `2` tracks (`0.11%` of all tracks), both occurring at `07:43:59` right as the 600 s window ends (`Car 12575` with 1 obs; `Pedestrian 109402` with 3 obs; see `N22`).

## 7. Position
- **Coordinate System & Range**: Local Cartesian coordinates in meters (`X`: `-39.7` m to `34.3` m; `Y`: `-41.4` m to `34.9` m). Empirical radial detection reach is `p95 = 34.1` m, `p99 = 37.4` m, `max = 47.8` m (`41.0` m max for VRUs).
- **Consecutive Jumps (> 3.0 m per object)**: `0` single-step jumps $> 3.0$ m when grouped properly by `(class_name, track_id)` (the 5 jumps reported earlier were artifacts of grouping shared `Cyclist`/`Van` IDs together).
- **Speed Outliers (> 35 m/s)**: `0` occurrences.

## 8. Robustness
- **Morning Rush Peak (`07:34–07:44`)**: Captures peak commute flow without frame drops or trajectory fragmentation.
- **Occlusion (`N16`)**: Heavy vehicles passing between the sensor and crosswalks temporarily occlude line-of-sight detections for ~10 s.
- **Range Boundary (`N07`, `N21`)**: Vehicles beyond `~47.8` m are outside sensor coverage rather than intermittent misses.

## 9. Video Validation
All scene clips and screenshots are stored in `nse_team/figures_and_clips/review_clips/` and logged in `nse_team/evidence_log.csv`:
- **Sync Check (`N01`)**: Verified camera clock offsets (`AngleView1 = LiDAR - 54 s`, `AngleView2 = LiDAR - 79 s` at `0:20`), simultaneous VRU wave departure at `07:36:04`, and synchronized motion of `Car 12514` (`07:43:09–07:43:32`, `9:08–9:35`).
- **Waiting Group (`N03`, `1:25–2:45`)**: NSE maintains continuous, non-fragmented boxes on stationary waiting pedestrians and cyclists before departure at `07:36:04`.
- **Ambulance Van (`N07`, `8:30–9:58`)**: Travels outside NSE's `~47.8` m detection radius and is recorded as `outside coverage`.
- **Cyclist in Crowd (`N08`, `7:48–7:56`)**: Cyclist passing through a pedestrian cluster retains a clean, separate track without box merging.
- **Normal Traffic (`N14`, `4:00`)**: Mixed vehicles and VRUs match camera positions cleanly across the intersection core.
- **Bus Occlusion (`N16`, `9:12–9:32`)**: Passing bus blocks line of sight to waiting VRUs for ~10 s, causing temporary box dropout during physical occlusion.
- **Per-Class ID Verification (`N20`, `3:16`)**: Confirms `Van 9718` (`07:37:16–07:37:19`) and `Cyclist 9718` (`07:34:14–07:34:18`) are distinct objects under per-class ID numbering.
- **Range Limit (`N21`, `07:35:09`, `07:40:56`, `07:43:23`)**: Distant vehicles on the camera approach roads beyond `46.4–47.8` m have no LiDAR box, establishing NSE's effective range boundary.

### Scene-by-Scene NSE vs. Ouster Comparison
- **N01 (Video Sync)**: Both NSE and Ouster align cleanly with the dual camera views once the `-54 s` / `-79 s` clock offsets are applied, though NSE covers the full `599.9` s window whereas Ouster starts `29.2` s late (`570.8` s coverage).
- **N03 (Waiting VRU Group)**: NSE holds steady, unbroken tracks on the waiting pedestrian/cyclist group, whereas Ouster exhibits heavy short-ID fragmentation (`10` rapid IDs beside one pedestrian in `E05`) and high overall short-track share (`45.4%` vs. NSE's `0.11%`).
- **N07 (Ambulance Van)**: The ambulance van falls outside NSE's `~48` m range (`outside coverage`), whereas Ouster's longer `73` m reach detects it (`Track 51118`) but suffers `93` Car/Truck label flickers (`E07`).
- **N08 (Cyclist in Crowd)**: NSE preserves clean separation and class stability for the cyclist moving through pedestrians, while Ouster shows occasional duplicate overlapping boxes (`E09`) and occluded track ends in dense crowds (`E08`).
- **N14 (Normal Traffic)**: Both sensors track core intersection vehicles and crosswalk VRUs consistently during unobstructed flow, with NSE delivering steady `10.0` Hz frames versus Ouster's `8.8` Hz (`685` single-frame object-list gaps in `E02`).
- **N16 (Bus Occlusion)**: Both sensors lose line-of-sight detections behind the passing transit bus for ~8.5–10 s (`Ouster E16` vs. `NSE N16`), showing that single-sensor LiDAR occlusion behind large vehicles affects both systems similarly.
- **N20 (Per-Class IDs / Classification)**: NSE exhibits `0` intra-track class switches (numeric overlaps like `9718` are per-class IDs), offering substantially higher label stability than Ouster (`281` tracks / `9.3%` with class switches in `E07`).
- **N21 (Detection Range)**: Ouster covers a much wider spatial footprint (`p95 = 73` m, `4,868 m²` in `E13`) than NSE (`p95 = 34.1` m, `max = 47.8` m), making Ouster stronger on far approach lanes while NSE is tighter and cleaner within the core intersection.

## 10. Conclusion
- **Strengths**: Near-perfect temporal completeness (`599.9/600` s at `10.0` Hz, `0` gaps > 1 s), virtually zero track fragmentation (`0.11%` short tracks vs. Ouster's `45.4%`), and complete intra-track class stability (`0` label switches when keyed by `(class_name, track_id)`).
- **Weaknesses**: Shorter spatial detection range (`max 47.8` m vs. Ouster's `73` m `p95`), line-of-sight occlusion behind buses (`N16`), and 2 persistent stationary pedestrian detections (`N23`) that require a displacement filter ($\ge 1.5$ m) for active-crossing counts.
- **Confidence**: High for core-intersection VRU flow, continuous trajectory analysis, and classification stability within `~48` m; limited by lack of external reference ground truth and absence of far-approach coverage beyond `48` m.