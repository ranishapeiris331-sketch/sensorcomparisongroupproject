# How to use the near-miss analysis: a step-by-step guide

This guide explains how to run the near-miss analysis, read its results, prove that it works, and change it.
You don't need to read any code. The technical details are in `README.md`.

---

## 1. What the tool does, in one minute

The tool reads the object list of **one LiDAR sensor** (Ouster, NSE, or a future one). It looks for moments where
a **pedestrian or cyclist** and a **car, van, bus or truck** came dangerously close to each other **inside the
marked zone** (the red rectangle, see `nearMissZone_coordinates.md`).

It uses two standard traffic-safety measures:

- **TTC (Time-to-Collision):** "If both keep going exactly as they are, how many seconds until they hit each
  other?" **1.5 s or less = near miss.**
- **PET (Post-Encroachment Time):** "One road user passed a spot. How many seconds later did the other one pass
  the same spot?" **1.5 s or less = near miss.** 1.5 to 5 s is logged as a milder **interaction**.

Every event gets a **severity**:

| Severity | Meaning | Counts as near miss? |
|---|---|---|
| `serious` | TTC or PET below 1 s | yes |
| `conflict` | TTC or PET between 1 and 1.5 s | yes |
| `interaction` | PET between 1.5 and 5 s | no, logged for context |

> **Version 1 has no plausibility filters.** Bad detections (duplicate boxes, ghost tracks) can create events.
> Check important events on video (section 4).

---

## 2. Run it (three commands)

Open a terminal and go to the code folder:
```bash
cd /home/arman/Projects/Data29OctVRU/groupProject/sensorcomparisongroupproject/nearMisses/code
```

Always use this Python. The system `python3` doesn't have the needed packages:
```bash
PY=/home/arman/Projects/Data29OctVRU/.venv/bin/python
```

Run one sensor at a time:
```bash
$PY run_near_miss.py --sensor ouster     # Ouster data, about 10 s
$PY run_near_miss.py --sensor nse        # NSE data, about 12 s
```

The terminal ends with a short summary, for example:
```
=== Ouster BlueCity: near-miss summary ===
window 07:34:00 .. 07:44:00; data covers 570.8 of 600.0 s (missing at start 29.23 s, ...)
near misses VRU vs vehicle: 12   |   separate (motorcycle): 0   |   milder PET interactions: 28
```

Running again overwrites the previous results of that sensor. Copy the output folder first if you want to keep
an old run.

---

## 3. Read the results

All results are in `nearMisses/outputs/<sensor>/` (for example `outputs/ouster/`).

| File | Open it to... |
|---|---|
| `map.png` | See **where** the events happened. Filled dot = near miss, hollow dot = interaction, colour = pedestrian / cyclist / motorcycle, red line = zone. |
| `timeline.png` | See **when** they happened. One row per pair type (e.g. "Pedestrian - Car"); grey hatched area = no data. |
| `summary_by_pair.csv` | Get the **counts**: how many serious / conflict / interaction per pair type, and the totals (`ALL`). |
| `summary_per_minute.csv` | See counts **per minute**, and how many seconds of data each minute has (Ouster's first minute is incomplete). |
| `events.csv` | Look at **every single event** (one row each). Open it in LibreOffice / Excel. |
| `run_info.json` | Check **what was run**: files, settings, data coverage, totals. |

### The most useful columns in `events.csv`

| Column | Meaning |
|---|---|
| `event_id` | Name of the event, e.g. `ouster-0035` |
| `severity`, `near_miss` | serious / conflict / interaction; `True` = counts as near miss |
| `detected_by` | `TTC`, `PET` or `TTC+PET`: which measure found it |
| `pair_type` | Who was involved, e.g. `Cyclist - Bus` |
| `worst_time` | Clock time of the most dangerous moment (e.g. `07:43:13.2`) |
| `track_vru`, `track_vehicle` | Track IDs of the two road users (NSE: `Class:id`, e.g. `Car:11921`) |
| `ttc_min_s`, `pet_s` | The measured TTC and PET in seconds (empty = that measure did not trigger) |
| `first_at_point` | For PET: who passed the crossing point first (`VRU` or `vehicle`) |
| `speed_vru_ms`, `speed_vehicle_ms` | Speeds in m/s (× 3.6 = km/h) |
| `angle_deg` | Angle between their directions: 0 = same direction, 90 = crossing, 180 = head-on |
| `x`, `y` | Location in the zone frame (Ouster world frame, metres) |
| `overlap_now` | `True` = the boxes already overlapped. TTC 0, **often a data error**: check it on video |
| `track_vru_duration_s` | How long the VRU track lasted. Very short tracks (< 1 s) are suspicious |

**Tip:** In LibreOffice / Excel, filter `near_miss = True` and sort by `ttc_min_s` to see the worst events first.

---

## 4. Check an event on video

`events.csv` gives you the time to look up:

- **Overlay videos** (bird's-eye view + cameras, they start at 07:34:00): go to the video position
  `worst_s_from_window_start` seconds. Example: `120.7` → **2:00.7** in the video.
- **Original camera videos:** use `camera_clock_AngleView1` or `camera_clock_AngleView2`. That is the time shown
  in the camera image (the camera clocks are wrong by −54 s / −79 s; the tool already corrects for it). Accuracy ±2 s.

Write down what you see. That is how you decide later which events are real and which filters are needed.

---

## 5. Prove that the tool works

```bash
$PY validate_synthetic.py
```

This creates **12 made-up traffic scenes with known answers** and runs them through exactly the same analysis:
- 6 dangerous scenes it **must find**: e.g. a car braking hard in front of a pedestrian.
- 6 harmless scenes it **must ignore**: e.g. a car passing at a safe distance, or a near miss outside the zone.

Each scene runs twice (Ouster-style and NSE-style data). The last line should say:
```
======== validation: 24 of 24 scene checks PASS
```

To show it to someone, open:
- `outputs/synthetic_validation/scene_gallery.png`: one picture per scene with expected vs detected and PASS/FAIL.
- `outputs/synthetic_validation/validation_report.md`: the same as a table, including the physics behind each answer.

**Run it again after every change to the code or settings.** If something says FAIL, the change broke the
detection (or changed what it should detect, e.g. a new threshold).

---

## 6. Change the settings

All settings are plain text files in `nearMisses/configs/`. Edit them with any text editor, save, and run again.
Lines starting with `#` are comments.

### Thresholds: `configs/analysis.toml`, section `[thresholds]`
```toml
ttc_max_s = 1.5          # near miss if TTC <= 1.5 s
pet_near_miss_s = 1.5    # near miss if PET <= 1.5 s
pet_max_s = 5.0          # PET 1.5-5 s = interaction
serious_s = 1.0          # below 1 s = serious
```

### Which road users count: `configs/analysis.toml`, section `[roles]`
```toml
vru = ["Pedestrian", "Cyclist"]
vehicle = ["Car", "car with trailer", "Van", "Bus", "Truck", "truck with trailer", "trailer"]
separate = ["Motorcycle"]      # counted, but reported as its own group
```
Use the class names exactly as the sensor writes them (capital letters matter). Classes not listed are ignored.

### The zone: `configs/analysis.toml`, section `[zone]`
```toml
polygon = [[-7.1, 8.4], [13.8, 27.7], [27.0, 12.0], [5.0, -7.7]]   # corners in metres (Ouster world frame)
buffer_m = 10.0                                                   # road users this close to the zone are kept
```
To use a different area, replace the corners (any number of corners, in order around the shape). The easiest way
to read corner coordinates is from an overlay video frame: the grid lines are 10 m apart. The zone corners and
`x`, `y` in the results are in the **Ouster world frame** for every sensor.

### Another time window (without editing files)
```bash
$PY run_near_miss.py --sensor nse --start 2026-10-29T07:40:00+01:00 --end 2026-10-29T07:42:00+01:00
```
The time must include the UTC offset (`+01:00` in winter). If the data does not cover the whole window, the tool
does **not** shift it. It reports the missing seconds instead (like Ouster's first 29 s).

### Keep results of different runs apart
```bash
$PY run_near_miss.py --sensor ouster --out ../outputs/ouster_test_pet2s
```

---

## 7. Use new data from these sensors

1. Copy the config of the same sensor, e.g. `configs/ouster.toml` → `configs/ouster_31oct.toml`.
2. Change in the copy:
   - `name`: short name, also used for the output folder (e.g. `"ouster_31oct"`)
   - `files`: where the JSON files are. `*` is a wildcard. Files inside a zip: `"path/archive.zip::*.json"`
   - `window_start`, `window_end`: the time window
3. Leave `track_key` and `[transform]` as they are for the same sensor at the same intersection.
4. Run:
```bash
$PY run_near_miss.py --config ../configs/ouster_31oct.toml
```

**A completely new sensor** needs two more things in its config:
- `track_key`: `"track_id"` if its IDs are unique, `"class_and_track_id"` if it numbers IDs per class (like NSE).
- `[transform]`: how to turn its coordinates into the Ouster world frame (`rotation_deg`, `shift`). If its data is
  already in that frame, use `0.0` and `[0.0, 0.0]`. Without a correct transform the zone lands in the wrong place.
  Check `map.png`: the grey traffic should follow the roads inside the red zone.

---

## 8. If something goes wrong

| Message / problem | What to do |
|---|---|
| `ModuleNotFoundError: No module named 'numpy'` | You used the system Python. Use `$PY` (section 2). |
| `FileNotFoundError: no files match ...` | The `files` path in the config is wrong, or the SSD with the raw data is not mounted. |
| `time '...' needs a UTC offset` | Write times like `2026-10-29T07:34:00+01:00`. |
| `config is missing 'files'` (or another key) | A required line is missing in the sensor config; compare with `configs/ouster.toml`. |
| `0 events` and a map with grey traffic far from the red zone | Wrong `[transform]` for this sensor (section 7). |
| `validate_synthetic.py` shows FAIL | Read the `FAILED:` list at the end: it names the scene and the check. Undo your last change or update the expected answer if the change was on purpose. |

---

## 9. Where everything is

```
nearMisses/
  GUIDE.md                      this guide
  README.md                     technical description (method, columns, results)
  nearMissZone_coordinates.md   where the zone comes from
  configs/                      settings (section 6)
  code/run_near_miss.py         the analysis (section 2)
  code/validate_synthetic.py    the proof (section 5)
  code/nearmiss_lib.py          the calculations (no need to touch it to use the tool)
  outputs/                      results
```
Raw sensor data is only read, never changed: `/home/arman/Projects/Data29OctVRU/ssdData/`.
