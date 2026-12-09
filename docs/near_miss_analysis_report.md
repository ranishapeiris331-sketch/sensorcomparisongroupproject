# Near-Miss Analysis Report: K305

Updated 2026-12-09

**Main finding:** with clean data, our method finds near misses correctly. On 12 test scenes with known answers it passed all 24 checks (12 scenes in each of the two sensor formats). On the real data of 2026-10-29, 07:34–07:44, it found 12 near misses with Ouster and 11 with NSE (5 pedestrian–car and 6 motorcycle–car). The real data contains sensor errors, so about half of these events show warning signs and still need to be confirmed on video. We filter the data in several steps already and keep adding filters.

## Goal and setup

The question: **can LiDAR object lists be used to find near misses automatically?** A near miss here is a dangerous moment between a vulnerable road user (pedestrian or cyclist) and a motor vehicle (car, van, bus or truck) that ends without a collision.

| Item | Value |
| --- | --- |
| Location | Intersection K305, a marked zone of about 29 × 20 m |
| Time window | 2026-10-29, 07:34:00–07:44:00 (600 s) |
| Sensors | Ouster BlueCity and NewSense Engineering (NSE), each analysed on its own, never combined |
| Data | Object lists at 10 frames per second: position, size, heading, speed, class and track ID per road user |
| Data available | Ouster 570.8 s (first 29.2 s missing), NSE 600 s |

## Method

We use the two standard surrogate safety measures, with the default thresholds of the FHWA SSAM tool:

| Measure | Meaning | Near miss if |
| --- | --- | --- |
| TTC (Time-to-Collision) | Seconds until the two boxes would touch if both kept their current speed and direction | ≤ 1.5 s |
| PET (Post-Encroachment Time) | Seconds between the first and the second road user passing the point where their paths cross | ≤ 1.5 s |

Severity: **serious** if the lowest value is under 1 s, **conflict** if it is 1–1.5 s. A PET of 1.5–5 s is logged as an **interaction** (close, but not a near miss).

How events are found, for each sensor separately:

1. Load the frames in the window and give each track one class (its most common label).
2. Keep pedestrians, cyclists and motor vehicles within 10 m of the zone, so approaches are not cut off.
3. **TTC:** for every road user–vehicle pair in every frame, move both boxes forward in 0.05 s steps and find when they first touch.
4. **PET:** where two paths cross inside the zone, take the time between the two passing that point.
5. Count an event only if its conflict point is inside the zone, and merge hits of the same pair close in time into one event.

## Proof: on clean data the method finds every near miss

With clean data the method found every near miss and raised no false alarm: **24 of 24 checks passed**. To test it we made 12 scenes whose correct answer follows from simple physics, for example a car braking from 8 m/s at 8 m/s² that stops 1 m before a pedestrian has a lowest TTC of exactly 0.50 s. Six scenes must be found and six must not.

The scenes were written in the real JSON format of both sensors and run through the **unchanged** analysis code. To make the test realistic, the Ouster-style data drops every 9th frame and starts each track as “Unknown”; the NSE-style data uses NSE's own coordinates and per-class track IDs.

| Scene | What happens | Correct answer | Found (Ouster style / NSE style) | Result |
| --- | --- | --- | --- | --- |
| S01 | Car brakes hard, stops 1 m before a pedestrian | Serious, TTC 0.50 s | TTC 0.55 s / 0.50 s | Pass |
| S02 | Bus brakes, stops 2.25 m before a cyclist | Conflict, TTC 1.06 s | TTC 1.10 s / 1.10 s | Pass |
| S03 | Cyclist crosses 1.2 s in front of a van | Conflict, PET 1.20 s | PET 1.20 s / 1.20 s | Pass |
| S04 | Pedestrian crosses 3.0 s after a truck | Interaction, PET 3.00 s | PET 3.00 s / 3.00 s | Pass |
| S05 | Car arrives 0.3 s after a pedestrian (boxes touch) | Serious, TTC 0.00 s, PET 0.30 s | Same / same | Pass |
| S06 | Motorcycle crosses 1.2 s in front of a car | Conflict, PET 1.20 s | PET 1.20 s / 1.20 s | Pass |
| S07 | Car passes a pedestrian 2.5 m apart (safe) | Nothing | Nothing / nothing | Pass |
| S08 | Same as S01, but 3 m outside the zone | Nothing | Nothing / nothing | Pass |
| S09 | Two pedestrians walk into each other | Nothing (not a vehicle) | Nothing / nothing | Pass |
| S10 | Car and bus cross 1.0 s apart | Nothing (no road user) | Nothing / nothing | Pass |
| S11 | Tram crosses 1.2 s after a pedestrian | Nothing (tram not included) | Nothing / nothing | Pass |
| S12 | Pedestrian crosses 7 s after a car | Nothing (PET over 5 s) | Nothing / nothing | Pass |

![The 12 test scenes: road users at the key moment, the zone edge in red, and the conflict point each sensor style detected](images/scene_gallery.png)

Each panel shows one scene with the expected and the detected answer in the green box; × and ○ mark where the Ouster-style and NSE-style runs found the conflict.

All values match within the ±0.1 s tolerance; TTC is computed in 0.05 s steps. S01 in Ouster style gives 0.55 s because the frame at the exact lowest point is one of the dropped frames. As a counter-check, tightening the limits (TTC 0.4 s, PET 2 s) makes the test correctly report failures for S01, S02 and S04, so the test is not built to always pass.

The test can be repeated at any time: `validate_synthetic.py` in `nearMisses/code/` (about 5 s, exit code 0 = all pass).

## Results on the real data

Ouster found 12 near misses and NSE 11 in the same 10 minutes. The counts are not a ranking of the sensors: the two label road users differently (NSE labels most cyclists as “Motorcycle”, so they are reported as their own group) and Ouster misses the first 29 s.

|  | Ouster | NSE |
| --- | --- | --- |
| Near misses, all | 12 | 11 |
| Serious (< 1 s) | 2 | 8 |
| Conflict (1–1.5 s) | 10 | 3 |
| By pair type | Pedestrian–Car 6, Cyclist–Car 5, Cyclist–Bus 1 | Pedestrian–Car 5, Motorcycle–Car 6 |
| Interactions (PET 1.5–5 s) | 28 | 26 |
| All events | 40 | 37 |

Almost all near misses were found by TTC (Ouster 11 of 12, NSE 10 of 11). One Ouster event, the cyclist–bus scene at 07:43:13, is the same scene the team already reviewed on video in the sensor comparison.

Full lists are in `nearMisses/outputs/<sensor>/events.csv`, with a map and timeline per sensor.

## Data quality and filtering

The method is only as good as its input, and the real object lists are not clean. The sensor comparison found these errors in the same data:

- **Duplicate boxes:** one road user shown twice, under two track IDs.
- **Ghost and broken tracks:** short tracks that appear for under a second, or one road user that gets a new ID partway through.
- **Wrong classes:** NSE labels most cyclists as “Motorcycle”; Ouster tracks often start as “Unknown”.
- **Noisy positions and speeds**, and static objects detected as pedestrians.

Each of these can create a near miss that did not happen, or hide one that did. In this run, **5 of 12 Ouster and 6 of 11 NSE near misses** show at least one warning sign:

| Warning sign | Ouster | NSE |
| --- | --- | --- |
| A track shorter than 1 s is involved | 5 | 1 |
| The boxes already overlap at the first frame | 1 | 4 |
| The vehicle is almost standing (< 1 m/s) | 0 | 5 |

(One event can show more than one sign.)

### Filters already applied

- Repeated frames are removed (only the first copy of a timestamp is kept).
- Each track gets one class, its most common label, so a class that flickers from frame to frame does not split it; tracks that are never classified are dropped.
- Only pedestrian/cyclist–vehicle pairs are analysed; other classes, such as trams, are ignored.
- Road users far from the zone are dropped, and an event counts only if its conflict point is inside the zone.
- Repeated hits of the same pair are merged into one event, so one encounter is not counted many times.

### Filters being added next

The columns these filters need are already in the results, so each one can be switched on and its effect checked:

- remove events where the boxes overlap at the first frame (often a duplicate box);
- a minimum track duration, against ghost tracks;
- a minimum vehicle speed and closing speed, against parked or waiting cars;
- remove the known NSE duplicate boxes and static false pedestrians.

Every near miss is also being checked by a person on video in the review dashboard. The confirmed events will show which filters remove real errors without removing real near misses.

## Conclusion and next steps

Near misses can be found automatically from LiDAR object lists: on clean data the method found every near miss and raised no false alarm. On the real data it finds candidate near misses for both sensors, but sensor errors mean the exact counts are not reliable yet. The accuracy of the result now depends on the quality of the data, not on the method.

Next steps:

1. Review every near miss on video in the dashboard and record whether it is real.
2. Add the filters listed above one at a time and check each against the video decisions.
3. Re-run both sensors with the filters and report the cleaned counts.
4. Before putting the two sensors side by side, limit the zone to the range both sensors cover (NSE reaches about 34 m).
