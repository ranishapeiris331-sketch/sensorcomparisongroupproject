# Near-miss analysis, K305 (VRU vs motor vehicle)

**New here? Start with [GUIDE.md](GUIDE.md)**: a step-by-step guide on running it, reading the results, the proof and changing settings.

Finds near misses between **vulnerable road users** (pedestrians, cyclists) and **motor vehicles** (cars, vans,
buses, trucks) inside the marked zone (`nearMissZone_coordinates.md`). Each run uses **one sensor's data only**.
Ouster and NSE are never combined or matched. Any future object list in the same JSON format works with a new config.

**Version 1 (2026-12-01): industry-standard measures, no plausibility filters.** Duplicate boxes, ghost tracks and
noisy velocities all produce events. Filters come in the next iteration.

## Run
```bash
cd nearMisses/code
PY=/home/arman/Projects/Data29OctVRU/.venv/bin/python
$PY run_near_miss.py --sensor ouster      # ~10 s
$PY run_near_miss.py --sensor nse         # ~12 s
$PY run_near_miss.py --config ../configs/<new>.toml --start 2026-10-29T08:00:00+01:00 --end 2026-10-29T08:10:00+01:00
```

## Proof that it works (synthetic validation)
```bash
$PY validate_synthetic.py      # ~5 s, exit code 0 = all pass
```
Builds 12 made-up scenes with answers known from simple physics: 6 that must be detected, for example a car
braking towards a pedestrian (TTC 0.50 s), PET 1.2 s and 3.0 s crossings, a collision course, and a Motorcycle case.
The other 6 must NOT be detected: a safe pass, the same near miss 3 m outside the zone, pedestrian vs pedestrian,
car vs bus, a tram (not in the roles), and PET 7 s. They are written in the sensors' JSON format in two styles:
- **Ouster style:** zone frame, every 9th frame dropped, the track starts as Unknown.
- **NSE style:** NSE frame, track IDs per class.

Both are run through the **unchanged** pipeline. Result: **24 of 24 checks pass**
(`outputs/synthetic_validation/validation_report.md`, picture: `scene_gallery.png`).
Tolerance ±0.1 s: TTC is computed in 0.05 s steps on 10 Hz frames. In Ouster style, S01 gives 0.55 s instead of
0.50 s because the frame at the exact minimum is one of the dropped frames.
Counter-check: with TTC limit 0.4 s and PET limit 2 s the validation correctly reports FAIL for S01, S02 and S04.

## Method
| Measure | Meaning | Near miss if |
|---|---|---|
| **TTC** (Time-to-Collision) | Both keep their current velocity (sensor's reported velocity); seconds until their boxes touch | ≤ 1.5 s |
| **PET** (Post-Encroachment Time) | Time between the two passing the point where their paths cross | ≤ 1.5 s (1.5–5 s = "interaction", logged but not a near miss) |

Thresholds are the FHWA SSAM defaults; all are in `configs/analysis.toml`.
Severity: **serious** = min(TTC, PET) < 1 s, **conflict** = up to 1.5 s, **interaction** = PET 1.5–5 s.

Steps:
1. Load the object list for the window. Repeated frame timestamps: the first copy is kept.
2. Give each track one class (its most common label, ignoring `Unknown`) and a role: `vru`, `vehicle`, or
   `separate` (NSE `Motorcycle`: many are cyclists, so they are counted as VRUs but reported as their own group).
   Ouster `tram` is ignored.
3. Keep road users within 10 m of the zone (so approach paths are not cut off). An event only counts if its
   conflict point is **inside** the zone. NSE positions are moved into the zone frame (Ouster world frame) for this.
4. **TTC:** for every VRU–vehicle pair in every frame, the oriented boxes are moved forward in 0.05 s steps.
   Consecutive frames of the same pair (gaps < 1 s) form one event.
5. **PET:** where the two centre paths cross inside the zone, PET = the difference in passing times. The smallest
   PET per pair is kept.
6. A TTC event and a PET crossing of the same pair within 3 s of each other become one event.

## Output (`outputs/<sensor>/`)
| File | Content |
|---|---|
| `events.csv` | One row per event; `near_miss` = True/False (False = interaction) |
| `summary_by_pair.csv` | Counts per pair type (e.g. Pedestrian – Car) and severity |
| `summary_per_minute.csv` | Counts per minute and the seconds of data in each minute |
| `run_info.json` | Config, files, data coverage, totals |
| `map.png`, `timeline.png` | Where and when |

Main `events.csv` columns: `worst_time` (moment of the lowest TTC, or when the second road user passed for PET),
`start_time`/`end_time`, `camera_clock_AngleView1/2` (to find it in the camera videos, ±2 s),
`class_vru`/`track_vru`, `class_vehicle`/`track_vehicle` (NSE tracks are "Class:id"), `ttc_min_s`, `pet_s`,
`first_at_point` (who passed the crossing first), `min_centre_dist_m` (centre-to-centre, not gap), speeds,
`angle_deg` (0 = same direction, 180 = head-on), `x`/`y` (zone frame) and `x_sensor`/`y_sensor` (sensor's own frame),
`overlap_now` (boxes already overlap: TTC = 0, often a data artefact), track duration and number of observations
(for later filters).

## Results, version 1 (07:34–07:44)
| Sensor | Data | Near misses VRU vs vehicle | Motorcycle vs vehicle (separate) | Interactions |
|---|---|---|---|---|
| Ouster | 570.8 of 600 s (first 29.2 s missing) | 12 (Pedestrian–Car 6, Cyclist–Car 5, Cyclist–Bus 1) | 0 | 28 |
| NSE | 600 of 600 s | 5 (Pedestrian–Car 5) | 6 (Motorcycle–Car) | 26 |

Do not compare the two counts as "which sensor sees more near misses" yet: no filters, different class labels
(NSE puts most cyclists under Motorcycle) and Ouster misses the first 29 s.
Ouster `ouster-0035` (Cyclist–Bus 51494, 07:43:13) is the bus scene reviewed in the sensor comparison (E16).

## Ideas for the next iteration (filters)
- Drop events with `overlap_now` (TTC = 0 at the first frame) or check them on video.
- Minimum track duration / observations (short ghost tracks).
- Minimum vehicle speed (a parked or waiting car is no threat) and minimum closing speed.
- Known NSE duplicate boxes and static false pedestrians (N23: Pedestrian 15280, 101947).
- Cut the zone at NSE's range (~34 m from the sensor) when both sensors' results are put side by side.
- Video check of every near miss (camera clock columns).

## Files
```
nearMisses/
  GUIDE.md                       step-by-step user guide
  README.md                      this file
  nearMissZone_coordinates.md    zone definition and context
  configs/analysis.toml          zone, thresholds, class roles (shared)
  configs/ouster.toml, nse.toml  files, window, track key, frame transform, camera clock offsets
  code/nearmiss_lib.py           loading, zone, TTC, PET, events (no sensor-specific code)
  code/run_near_miss.py          command line, tables, charts
  code/validate_synthetic.py     proof: made-up scenes with known answers through the same pipeline
  outputs/<sensor>/              results
```
