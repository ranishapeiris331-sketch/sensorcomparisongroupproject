# NewSense Analysis Notes

## 1. Scope

- Scope is restricted to NewSense Engineering (NSE).
- The reviewed recording covers 2026-10-29, 07:34:00–07:44:00.
- Raw sensor data is read-only and must not be modified.
- Detection counts are observations, not counts of unique physical objects.
- No claims about detection accuracy or ground-truth performance are made.
- Confidence and velocity fields are 100% empty.
- Coordinate units and axis orientation are not independently confirmed.
- Do not interpret implied coordinate displacement rates as physical speeds until units are verified.

## 2. Existing Data Analysis

- Five apparent cyclist-to-van track transitions were previously identified. These must not be interpreted as confirmed class changes or ID reuse: NSE uses class-specific track IDs. Track identity must be considered using the combination `(class, track_id)`.
- Twenty-six position-jump candidates are not confirmed sensor errors.
- Camera evidence includes vehicle overlap and partial bus occlusion.
- Pedestrian occlusion and confirmed ID switches remain unverified unless supported by the specific reviewed evidence.
- The rendered validation video uses a NewSense bird's-eye-view panel, not camera-projected boxes.

## 3. Video Validation

### 3.1 Method

The NSE overlay video was reviewed alongside its camera views for selected scenes. Visual observations in this section are attributed to Hammad's review on 2026-11-20. Data-derived observations are distinguished from visual observations in the evidence log.

The review covered:
- N01 — visual synchronisation
- N03 — waiting VRU group
- N16 — bus scene
- N08 — cyclist moving through a crowd
- N14 — normal traffic
- N07 — ambulance and range
- N20 — Van 9718
- N21 — long-range vehicle tracking and classification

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

### 3.4 Comparison with Ouster Evidence

Comparisons below are limited to scenes or criteria with a meaningful correspondence. Similar timestamps or scene descriptions do not prove that the same physical objects were tracked by both systems.

- **N01 / Ouster E15 — Synchronisation:** Both records concern camera-to-LiDAR synchronisation. NSE's reviewed movements appeared consistent across views. Ouster E15 documents the stated camera offsets and its own visual verification. These are supporting observations, not an independent clock-calibration test of NSE.
- **N03 / Ouster E03 — Dense VRU group:** Both concern a group of pedestrians and cyclists. NSE review found mostly stable IDs with some flickering and brief class changes. Ouster E03 describes a group moving together and notes that individual people were not matched one-to-one. The reported counts and tracks must not be treated as directly equivalent.
- **N16 / Ouster E16 — Bus occlusion:** Both concern a bus obstructing people. In the NSE review, the three waiting people were classified as pedestrians and were substantially obscured. Ouster E16 describes three cyclist tracks and two pedestrian tracks, with cyclist boxes absent during bus occlusion. The classifications and track counts differ; no one-to-one object correspondence is established.
- **N08 / Ouster E08 — Cyclist visibility:** Both involve a cyclist track becoming unavailable during a crowded or obstructed scene. NSE's reviewed cyclist disappeared after a crowd moved into the area. Ouster E08 describes a cyclist whose line of sight was blocked by a car. The occluders and circumstances differ, so these are not equivalent track-loss cases.
- **N14 / Ouster E14 — Normal traffic:** Both records concern the 07:38:00 normal-traffic scene. The NSE reviewer reported no obvious missing road users in the reviewed frame. Ouster E14 reports no contradiction between its stream and the synchronised camera views, while noting that individual objects were not matched. Neither review establishes object-by-object detection completeness.
- **N07 — Ambulance and range:** No directly corresponding Ouster evidence row has been established for this specific NSE coverage observation. Ouster's larger reported coverage should not be used to imply that it observed the same ambulance.
- **N20 — Van 9718:** This is an NSE-specific class/track-ID observation. No directly corresponding Ouster row has been established.
- **N21 — Long-range Truck-to-Bus change:** This is an NSE-specific qualitative observation. Ouster's larger reported range is relevant as general coverage context, but it does not establish how Ouster classified the same vehicle.

### 3.5 Coverage and Interpretation

The reported NSE 95th-percentile range is approximately 34 m, compared with approximately 73 m for Ouster. This indicates a difference in observed range coverage in the analysed data. It does not, by itself, establish comparative detection accuracy.

Objects visible beyond NSE's coverage should not automatically be recorded as NSE detection failures. Coverage, occlusion, classification, track continuity, and detection behaviour must be treated as separate criteria.

### 3.6 Unresolved Questions and Limitations

- Coordinate units and axis orientation remain unconfirmed.
- Confidence and velocity fields remain empty.
- Position-jump candidates have not been confirmed as sensor errors.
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
