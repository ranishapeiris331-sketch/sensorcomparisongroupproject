# Shared metric definitions (proposal from the Ouster pair, for both teams to agree)

Drafted by Arman + Leuke (Ouster team) on 2026-11-19. These are the definitions used in
`ouster_team/`. **NSE team (Safeer + Hammad): please confirm or change them before you compute,**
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

## Decision rule (to agree *before* comparing)
Proposed criterion weights: tracking 30 %, detection 20 %, data quality 20 %, position 15 %,
classification 10 %, robustness 5 %. Agree on them before results are compared.
The conclusion must read "better supported by the available evidence for this 10-minute sample".

## Source of values for the comparison matrix (decided by Arman, 2026-11-19)
Use the **per-team analysis** for every matrix value: Ouster values from `ouster_team/`, NSE values from the
NSE team's own handover files (`nse_team/metrics.csv` etc.), both computed with the definitions above.
The cross-sensor notebook in `K305_NewSense_Submission_Package/03_Analysis_Source/analysisByArman.zip`
(IDs per object judged by the other sensor, cross-sensor class agreement) is supporting evidence only;
do not mix its numbers into the per-sensor rows.
