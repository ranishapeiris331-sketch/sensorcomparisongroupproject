# Shared metric definitions

Drafted by Arman + Leuke (Ouster team) on 2026-11-19. **Status 2026-11-20: fixed for the compact
presentation (decided by Arman, see "Decision rule" at the end). Team: raise any objection before the
combined matrix is filled in.** These are the definitions used in
`ouster_team/`. The NSE values must be computed with the same definitions,
so that Dang only compares values with the same definition. The code is sensor-agnostic:
`ouster_team/code/objectlist_lib.py` loads any object list with the shared JSON schema
(the NSE 5-min JSONs use the same schema). You only need to point it at your files.

## Window and units
- Window: **2026-10-29 07:34:00.000 ≤ t < 07:44:00.000 local (CET, UTC+01:00)** = epoch
  1793255640 to 1793256240 s. Use the frame timestamp (`frame_timestamp.seconds/nanosec`).
- Time in seconds, distances in metres (only after confirming units), counts as integers.
- **Coverage** = last − first delivered frame inside the window + 0.1 s (one nominal frame).
- **Rates use covered time as the denominator** (e.g. detections per minute = detections /
  (coverage_s / 60)). Also report **per delivered frame**, which does not depend on frame rate.

## Frame handling
- **Repeated timestamp**: the same `frame_timestamp` appears twice. Keep the **first copy**, and
  report the count.
- **Gap**: consecutive unique frames > 1.5 × nominal interval (150 ms at 10 Hz) apart.
  Time lost = Σ(gap − 0.1 s).

## Detection
- **Detection** = one object in one kept frame.
- **Suspected duplicate**: two different IDs whose centres are **< 0.3 m apart in ≥ 5 frames**.
  Two separate road users practically cannot be this close. A 0.5 m variant is reported as
  sensitivity only, because people walking side by side can be about 0.5 m apart.
- Misses cannot be counted without ground truth. Report reviewed examples from the video only.

## Classification
- Keep **original labels** in all raw outputs. A display grouping is used only for charts:
  Pedestrian | Cyclist (+Motorcycle) | Car (+Van, car with trailer, VEHICLE) |
  Large vehicle (Truck, Bus, tram, trailer, truck with trailer, LARGE_VEHICLE) |
  Unknown (+Filler).
- **Track main class** = most frequent *known* label of the track (Unknown only if never classified).
  Ties are broken alphabetically (pandas `mode()`); 12 Ouster tracks tie, 10 of them Pedestrian/Cyclist.
- **Class change** = consecutive observations of one ID with different labels. Report all changes,
  and separately **known→known** changes (exclude Unknown/Filler on either side, because Ouster
  starts every track as Unknown).
- No accuracy, precision or recall, because there are no labels.

## Tracking
- **Track duration** = last − first observation of an ID in the window. Tracks touching the
  first/last frame are flagged as censored.
- **Short track (agreed threshold): duration < 1.0 s.** Also report < 3 s as sensitivity.
  **The cross-sensor comparison uses classified tracks only** (tracks with at least one known label).
  Ouster emits tentative Unknown tracks (494, 99.4 % shorter than 1 s) that NSE has no equivalent of.
  All-track values are reported as secondary.
- **Continuity** = observations / delivered frames between the track's first and last observation.
- **Interruption** (disappear/reappear, *recovered*): the same ID is absent for ≥ 3 delivered frames,
  then returns.
- **Apparent ID switch / fragmentation candidate**: a track ends (not at the window end), and a different
  ID starts (not at the window start) **≤ 2 s later and ≤ 3 m from the old track's position
  extrapolated with its last velocity**. The classes must be compatible (same group, or one Unknown),
  with one-to-one greedy matching. This is an **upper bound**: in dense groups a different person
  can start nearby. A sensitivity grid (1/2/3 s × 1.5/3/5 m) is reported.
- **IDs per stitched object** = IDs / (IDs − ID-switch candidates).

## Position
- **Step** = consecutive observations of one ID with dt ≤ 0.25 s.
- **Residual** = |displacement − mean reported velocity × dt|. A **position jump** = residual > 1 m.
  Also report steps > 3 m.
- **Implied-speed outlier**: step / dt above 4 m/s (pedestrian), 12 m/s (cyclist) or 25 m/s (vehicle/unknown).
- **Heading flip**: yaw change > 150° in one step while moving (> 1 m/s).
- **Stopped jitter**: std of position for Cars with speed < 0.2 m/s for ≥ 3 s.
- No absolute position error, because there are no reference positions.

## Robustness
- **Regularly covered area**: 2 m cells with ≥ 20 detections, closed and hole-filled.
- **Track-end type** (first rule that matches): *scene edge* (≤ 4 m from the covered-area boundary) >
  *ID switch* > *occluded* (sensor→object line of sight crosses another vehicle box, no margin; if several
  boxes cross, the one covering most of the line is named) >
  *overlap* (another object within 1 m) > *interior, unexplained*.
- **Density**: 10-s bins, split into terciles of mean objects per frame. Report interruptions and ID
  switches per 1000 observations in each tercile.

## Video
- **LiDAR time is the reference.** The Miovision burned-in clocks are offset by content:
  **AngleView1 clock = LiDAR − 54 s, AngleView2 clock = LiDAR − 79 s** (found by Arman by watching; reference:
  Ouster 07:35:20 = View1 clock 07:34:26 = View2 clock 07:34:01; consistent with an earlier motion cross-correlation,
  about 54 s / 80 s; see Ouster E15). An earlier −69 s / −44 s version was wrong and has been replaced.
  The NSE team should check whether NSE timestamps match the Ouster clock before reusing these offsets.
- Use the full 1-hour camera files (the trimmed files start too late after the shift). Tick phase measured by
  `calibrate_video_clock.py`: file position 0 = 07:00:01.67 (View 1) / 07:00:01.56 (View 2).
- Without camera calibration, show the overlay **side by side** with a bird's-eye view, not projected.

## NSE-specific handling (so both sensors use the same definitions)
- **Track key = (class, track_id).** NSE numbers its track IDs separately for each class (e.g. Cyclist
  9515–11292 and Van 9630–9980 overlap), so `track_id` alone joins different objects. Consequence:
  an NSE track cannot change class, so "class changes within a track" is **not comparable** (N/A for NSE).
- **NSE velocity and score are available** in the JSON object lists (`velocity.x/y` and `score`, 0 % missing,
  checked 2026-11-20 on the three window files). Only the earlier NSE CSV export had these columns empty.
  So all position measures, including the residual-based position jump (> 1 m), and the ID-switch
  extrapolation use the reported velocity for both sensors, exactly as defined above.
  (Correction: an earlier version of this section said NSE had no velocity; that was wrong.)

## Decision rule (fixed 2026-11-20, before the combined matrix was built)
The weights below were proposed on 2026-11-19 (unchanged since) and fixed as final by Arman on 2026-11-20,
before the two sensors' values were put side by side.

| Criterion | Weight |
|---|---|
| Tracking | 30 % |
| Detection | 20 % |
| Data quality | 20 % |
| Position | 15 % |
| Classification | 10 % |
| Robustness (includes covered area and range) | 5 % |

**Scoring per criterion:** the sensor that is better on that criterion's comparable matrix rows and
evidence-log rows gets the full weight; a tie or inconclusive result gives half to each; a criterion with no
comparable values is excluded and the remaining weights are rescaled to 100 %. Each criterion gets one
sentence of reasoning and a confidence: *high* (computed with identical definitions), *medium* (computed,
but with a documented difference, e.g. NSE without velocity), *low* (video examples only).

**Range:** covered area and detection range stay inside Robustness (as in section 8 of the metrics) and
get no extra weight. The range difference is shown separately in the presentation as a trade-off.

**Sensitivity check:** the score is also computed with equal weights (1/6 each).
- Same winner under both weight sets → "Sensor X is better supported by the available evidence for this
  10-minute sample."
- Different winner, or a tie → "No clear overall winner in this sample", followed by the per-criterion
  trade-off.

The conclusion is never a universal claim that one sensor is always better.

**Out of scope for the presentation (next steps):** comparison restricted to the area both sensors cover,
coverage check of the VRU zones (crossings, waiting areas), use-case-specific (VRU) weights.

## Source of values for the comparison matrix (decided by Arman, 2026-11-19)
Use the **per-team analysis** for every matrix value: Ouster values from `ouster_team/`, NSE values from the
NSE team's own handover files (`nse_team/metrics.csv` etc.), both computed with the definitions above.
The cross-sensor notebook in `K305_NewSense_Submission_Package/03_Analysis_Source/analysisByArman.zip`
(IDs per object judged by the other sensor, cross-sensor class agreement) is supporting evidence only;
do not mix its numbers into the per-sensor rows.
