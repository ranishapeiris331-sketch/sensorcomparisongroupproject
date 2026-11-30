# NewSense Analysis Notes

## 1. Scope

- Scope is restricted to NewSense Engineering (NSE).
- The reviewed recording covers 2026-10-29, 07:34:00–07:44:00.
- Raw sensor data is read-only and must not be modified.
- Detection counts are observations, not counts of unique physical objects.
- No claims about detection accuracy or ground-truth performance are made.
- Confidence (`score`) and velocity (`velocity.x/y`) are present in the NSE JSON object lists (0 % missing, checked 2026-11-20 on the three window files). Only the earlier CSV export used for the first report had these columns empty.
- Coordinates are in **metres**, z up, in NSE's own local frame (different from the Ouster frame). Evidence: box sizes (median Car 4.23 × 1.73 × 1.51 m, Pedestrian 0.75 × 0.62 × 1.74 m, Bus 11.9 m long), plausible reported speeds (moving pedestrians median 1.24 m/s, cars 5.32 m/s), and a rigid rotation + shift without scaling that maps moving NSE objects onto the Ouster metre frame with a median distance of 0.18 m (`OVERLAY_README.md`, `tables/nse_vs_ouster_clock_lag.csv`).
- NSE → Ouster frame: rotation about 171°, shift (−18.16, 4.55) m (`code/render_overlay_nse.py`). Use it before any spatial comparison with Ouster.

## 2. Existing Data Analysis

- Five apparent cyclist-to-van track transitions were previously identified. These must not be interpreted as confirmed class changes or ID reuse: NSE uses class-specific track IDs. Track identity must be considered using the combination `(class, track_id)`.
- The earlier 26 position-jump candidates came from the CSV export grouped by `track_id` alone, which joins different objects that share a numeric ID. They are superseded; position checks will be recomputed with the shared definitions, keyed by `(class, track_id)`.
- Camera evidence includes vehicle overlap and partial bus occlusion.
- Pedestrian occlusion and confirmed ID switches remain unverified unless supported by the specific reviewed evidence.
- The rendered validation video uses a NewSense bird's-eye-view panel, not camera-projected boxes.

### 2.1 Shared-definition metrics (step C, 2026-11-20)

Computed by `code/run_nse_analysis.py` (same pipeline and definitions as the Ouster analysis, using
`ouster_arman_leuke/ouster_team/code/objectlist_lib.py`), straight from the object-list zip. Track key =
`(class, track_id)`. Outputs: `metrics.csv` (Ouster format, join on `metric_id`), `data_dictionary.csv`,
`comparison_matrix_nse_column.csv`, `tables/`, `figures_and_clips/fig01–fig09`. The older `metrics.csv` and
`data_dictionary.csv` (CSV export, not on the shared definitions) were replaced. Metrics are computed in NSE's own frame;
fig05 and fig09 are drawn in the Ouster frame so they can be shown next to the Ouster figures.

- Coverage 600.0 s by the shared definition (last − first + 0.1 s; last − first alone is 599.9 s), 10 Hz, 6,000 frames,
  0 gaps, 0 repeated timestamps, 0 null/invalid values.
- 1,782 tracks (5 raw IDs are used by two classes). Short tracks < 1 s: 137 (7.7 %), < 3 s: 34.3 %. **130 of the 137
  have exactly 10–11 observations**, and only 7 tracks have fewer than 10 (all at the window edges): NSE seems to
  output a track only once it has about 10 frames, so the 1 s threshold sits right on NSE's floor. Report < 3 s too.
- Apparent ID switches 408 (22.9 %, 1.30 IDs per object), strict 143; continuity 1.0; 0 interruptions (NSE never
  resumes an ID after ≥ 3 missing frames; a gap becomes a new ID).
- Class changes within a track: N/A (0 by construction). Descriptive only: 185 handover candidates between different
  class groups (mostly Pedestrian ↔ Cyclist/Motorcycle), i.e. class changes that show up as a new ID.
- Suspected duplicates (< 0.3 m, ≥ 5 frames): 328 pairs, 27.0 % of tracks, 69.9 % of frames (Ouster: 12 pairs, 0.6 %
  of tracks). Mostly two boxes of different classes on one spot (Cyclist+Pedestrian 197, Cyclist+Motorcycle 52,
  Motorcycle+Pedestrian 39), about 0.15 m apart. Video check of one pair per type (Arman, N25–N28): the two
  checkable pairs are one road user with two boxes (N25: two cyclists in the camera, three NSE boxes, two of them on
  one cyclist, both cyclists labelled Motorcycle; N26: a Car box on a van that has a car next to it). The
  Cyclist+Pedestrian (N27, sun glare) and Pedestrian+Pedestrian (N28, blurry) pairs could not be checked. The N24
  Truck/Bus duplicate only appears at the 0.5 m sensitivity threshold.
- Position: residual median 0.04 m, jumps > 1 m 0.03 % of steps, steps > 3 m 0, stopped-car jitter 2 cm; but heading
  flips > 150° in 7.7 % of moving steps (81 % of them about 180°, mostly Pedestrian/Cyclist/Motorcycle boxes).
- Range p95 34.1 m, regularly covered area 2,464 m² (Ouster 73.2 m, 4,868 m²).

## 3. Video Validation

### 3.1 Method

The NSE overlay video was reviewed alongside its camera views for selected scenes. Visual observations in this section are attributed to Hammad's review on 2026-11-20, except the N16 second review, N23 and N24, which are Arman's review on 2026-11-20. Data-derived observations are distinguished from visual observations in the evidence log.

The review covered:
- N01 — visual synchronisation
- N03 — waiting VRU group
- N16 — bus scene
- N08 — cyclist moving through a crowd
- N14 — normal traffic
- N07 — ambulance and range
- N20 — Van 9718
- N21 — long-range vehicle tracking and classification
- N23 — static pedestrian tracks (Arman)
- N24 — Truck/Bus duplicate box (Arman)

The review is qualitative. It does not establish ground truth, detection accuracy, or one-to-one correspondence between all camera-visible road users and sensor tracks.

### 3.2 Synchronisation

The supplied timing information is:
- Overlay video position = LiDAR timestamp minus 07:34:00.
- AngleView1 camera clock = LiDAR time minus approximately 54 seconds (±2 seconds).
- AngleView2 camera clock = LiDAR time minus approximately 79 seconds (±2 seconds).
- NSE clock = Ouster clock minus 0.08 seconds.

The overlay already applies the camera synchronisation. Burned-in camera clocks must therefore not be compared directly with LiDAR timestamps without applying the offsets.

For N01, the reviewer confirmed that the observed movements were synchronised across the camera views and LiDAR overlay. This is a visual confirmation for the reviewed recording, not an independent measurement of clock accuracy.

### 3.3 Scene Findings

#### N01 — Synchronisation

The reviewer confirmed consistent movement across the camera views and LiDAR overlay. No obvious visual synchronisation discrepancy was reported during the reviewed segment.

#### N03 — Waiting VRU Group (07:36:20)

The reviewer counted 14 cyclists and 17 pedestrians in the upper camera view. Cyclists were labelled as Cyclist. Most IDs appeared stable while the group was waiting, although slight flickering was observed. One or two people briefly changed to Car with an associated ID change. Some pedestrian boxes rendered inconsistently.

These are qualitative observations from the reviewed view. The visual counts are not unique-object ground truth, and the review does not establish the identity or cause of every flickering track.

#### N16 — Bus Scene (07:43:12–07:43:32)

The reviewer confirmed that the three waiting people were correctly classified as Pedestrian and that the Motorcycle classification was correct.

During the interval around 07:43:19–07:43:30, only the people's heads were visible around the bus. Their bodies were substantially occluded. The disappearance of their boxes during this interval is therefore consistent with visual occlusion; it is not sufficient evidence of a detection failure.

**Second review (Arman, 2026-11-20).** All three waiting people are cyclists, which differs from the first review's class assessment above. During the bus passage they are fully hidden; nothing of them is visible in AngleView1. Data: before the bus, NSE has Pedestrian 108926, 108934, 109032 and Motorcycle 8513 (at about the same position as 108934) at the spot, with no Cyclist label. NSE has no box there from 07:43:19.8 to 07:43:30.1 (10.3 s), then only new Pedestrian IDs (109157, 109165, 109170). Conclusion: lost during full occlusion, not a miss; class error and ID loss remain. Ouster behaves similarly (E16: 8.5 s gap, 2 of 3 cyclists labelled Pedestrian, only new Pedestrian IDs afterwards).

#### N08 — Cyclist Through Crowd (07:41:48–07:41:56)

The reviewer observed a cyclist initially visible in the overlay. After a crowd moved into the area, the cyclist disappeared from view. The intermittent visibility may be related to crowd occlusion. The review does not establish whether the track was lost, temporarily occluded, or reacquired under another ID.

#### N14 — Normal Traffic (07:38:00)

The reviewer confirmed that the visible road users were represented in the reviewed frame. No obvious missing detections were identified in this scene. This is a qualitative frame-level observation, not a general conclusion about detection completeness.

#### N07 — Ambulance and Range (07:42:30–07:43:58)

The ambulance was confirmed visible in the upper camera view. The data lookup found no corresponding NSE object at the reported location (-37,-29)m, which is beyond the stated NSE coverage. This should be treated as a coverage limitation rather than a confirmed detection failure.

#### N20 — Van 9718 (07:37:16)

The reviewer identified Van 9718 as a VW Caddy and confirmed that the Van classification was appropriate. This example supports interpreting NSE track IDs together with their class, rather than treating the numeric ID alone as a globally unique object identifier.

#### N21 — Long-Range Tracking and Classification

The reviewer observed a vehicle being tracked during movement at longer range, with its track ID and bounding-box shape maintained. The reviewer also observed the vehicle's class changing from Truck to Bus as it moved farther away.

This is a qualitative observation. No exact range or timestamp was recorded for the class change, so it should not be used as a quantified range threshold.

**Note (Arman, 2026-11-20).** The data contains no NSE track that changes from Truck to Bus with the same ID, and no Truck track followed by a Bus track at the same place. The only Truck/Bus overlap found is the duplicate in N24 (about 8 m from the sensor, not long range). Because the timestamp was not recorded, N21 stays unresolved and is not used in the comparison.

#### N23 — Static Pedestrian Tracks (07:34:00–07:43:59)

Two NSE Pedestrian tracks never move: Pedestrian 15280 (whole window, 6,000 observations, position spread ≤ 0.05 m, about 7 m from the NSE sensor) and Pedestrian 101947 (07:34:00.0–07:40:02.9, 3,630 observations, spread 0.00 m, about 3 m from the sensor). Arman's review: the camera shows a pole and a sign at these spots, so these are static objects detected as pedestrians (false detections). Together they make up 9,630 of 104,699 NSE pedestrian observations (9.2 %) and set NSE's maximum track duration (599.9 s). Ouster has no comparable static track (its longest track is 145 s).

#### N24 — Truck/Bus Duplicate Box (07:37:22.2–07:37:23.6)

NSE Truck 2171 and Bus 556 are two boxes on one vehicle for 1.4 s (centres 0.1–0.7 m apart over 15 shared frames, both about 9 m long, about 8 m from the NSE sensor). Arman's review: the camera shows one big truck, so the Truck label is right and Bus 556 is a duplicate box.

### 3.4 Comparison with Ouster Evidence

Comparisons below are limited to scenes or criteria with a meaningful correspondence. Similar timestamps or scene descriptions do not prove that the same physical objects were tracked by both systems.

- **N01 / Ouster E15 — Synchronisation:** Both records concern camera-to-LiDAR synchronisation. NSE's reviewed movements appeared consistent across views. Ouster E15 documents the stated camera offsets and its own visual verification. These are supporting observations, not an independent clock-calibration test of NSE.
- **N03 / Ouster E03 — Dense VRU group:** Both concern a group of pedestrians and cyclists. NSE review found mostly stable IDs with some flickering and brief class changes. Ouster E03 describes a group moving together and notes that individual people were not matched one-to-one. The reported counts and tracks must not be treated as directly equivalent.
- **N16 / Ouster E16 — Bus occlusion:** Same scene, same three cyclists (second review by Arman for both sensors, 2026-11-20). Both sensors lose them while the bus fully hides them (NSE 10.3 s, Ouster 8.5 s), so neither is counted as a miss. Classification differs: Ouster labels 1 of the 3 as Cyclist before the bus, NSE none (Pedestrian and Motorcycle). Both come back only as new Pedestrian IDs. The first NSE review judged the three as pedestrians; the reviewers disagree on that point.
- **N08 / Ouster E08 — Cyclist visibility:** Both involve a cyclist track becoming unavailable during a crowded or obstructed scene. NSE's reviewed cyclist disappeared after a crowd moved into the area. Ouster E08 describes a cyclist whose line of sight was blocked by a car. The occluders and circumstances differ, so these are not equivalent track-loss cases.
- **N14 / Ouster E14 — Normal traffic:** Both records concern the 07:38:00 normal-traffic scene. The NSE reviewer reported no obvious missing road users in the reviewed frame. Ouster E14 reports no contradiction between its stream and the synchronised camera views, while noting that individual objects were not matched. Neither review establishes object-by-object detection completeness.
- **N07 / Ouster E07 — Ambulance and range:** Same vehicle. Ouster tracks the ambulance as track 51118 (87.7 s, confirmed as the ambulance van in AngleView1 by Arman), with Car/Truck label flicker. NSE has no object there because the spot (−37, −29) m is outside NSE coverage. This is a range difference, not an NSE miss.
- **N20 — Van 9718:** This is an NSE-specific class/track-ID observation. No directly corresponding Ouster row has been established.
- **N21 — Long-range Truck-to-Bus change:** This is an NSE-specific qualitative observation. Ouster's larger reported range is relevant as general coverage context, but it does not establish how Ouster classified the same vehicle.

### 3.5 Coverage and Interpretation

The reported NSE 95th-percentile range is approximately 34 m, compared with approximately 73 m for Ouster. This indicates a difference in observed range coverage in the analysed data. It does not, by itself, establish comparative detection accuracy.

Objects visible beyond NSE's coverage should not automatically be recorded as NSE detection failures. Coverage, occlusion, classification, track continuity, and detection behaviour must be treated as separate criteria.

### 3.6 Unresolved Questions and Limitations

- Coordinates are metres in NSE's own frame (see §1); spatial comparison with Ouster needs the NSE → Ouster transform.
- Position checks with the shared definitions are still pending (the earlier 26 candidates are superseded, see §2).
- Visual review cannot establish ground-truth object counts or detection accuracy.
- Intermittent boxes and track disappearance may be caused by occlusion, rendering, tracking behaviour, or other factors; causes must not be asserted without further evidence.
- The Truck-to-Bus class change in N21 has no recorded exact timestamp or measured range.
- Direct object-by-object correspondence between NSE and Ouster has not been established for the reviewed scenes.

## 4. Evidence and Review Attribution

The detailed evidence records are maintained in `nse_team/evidence_log.csv`.

- Visual observations are attributed to `Hammad (video review 2026-11-20)`.
- Data-only lookups must be attributed to `Claude (data lookup)`.
- Where a record combines visual review and a data lookup, both sources are identified.
- Legacy evidence entries have been retained during conversion to the eight-column evidence-log format.
- The overlay video is evidence for review and must not be committed if it is large or gitignored.
