# Professor's review: questions and prepared answers

Prepared 2026-11-23 for the presentation. Answers are drafts based on the project files (deck, summaries, `agent.md`, `analysisByArman/tables/`). Nothing in the deck was changed.

---

## 1. Ensure a fair comparison of both systems (Slides 3, 5, 9)

**Question:** Distinguish between sensor performance, perception software performance and data export quality. For example, Ouster's 685 gaps in exported object data do not necessarily indicate missing LiDAR measurements. Consider differences in sensor position (intentionally, almost the same), observation area and software configuration. Could these factors influence your current conclusions?

**Answer: yes, they could.**

| Layer | What it is | Where it shows up |
|---|---|---|
| Sensor (hardware) | The LiDAR measuring the scene | Range, area covered (cannot be measured directly) |
| Perception software | Turns scans into boxes, classes, IDs | Duplicate boxes, ID switches, label mistakes, jumps, heading flips |
| Data export | How the object list was written out | Ouster's 685 gaps, 107 repeated timestamps, 29 s late start |

- **Data quality (NSE wins, 20 points):** mostly measures the export layer. Ouster's gaps come from the processing and export step; only 14 raw scans were lost. Say "NSE's delivered data is more complete", not "NSE's sensor is better".
- **Range and area (Ouster wins):** depends on mounting and configuration; may be a setting, not a hardware limit (vendor question: is NSE's 34 m a setting or a limit?).
- **Detection, tracking, position, classification:** measure perception software, which settings could change.
- **Observation area:** NSE covers about half the area. We compared each system's own area, not the common area. Common-area comparison is the most important fix.

**What to say:** "Our scoring mixes three layers. Our conclusions are about the delivered object lists in this setup, not the LiDAR hardware. Next: compare the common area, check sensor positions and software settings, and score the export problem separately."

**To check before speaking:** the professor says the sensor positions are "intentionally, almost the same"; the deck says they are mounted at different places. Not verified how far apart. Check the position transform in `analysisByArman` or ask the team.

---

## 2. Investigate flickering, tracking stability and duplicated detections (Slides 6-8)

**Question:** Could detection flickering and track fragmentation explain some differences in ID switches, track lengths and position smoothness? Could NSE appear to produce smoother trajectories because objects disappear and reappear under new IDs? Please examine representative examples using the camera recordings, including NSE's suspected duplicate detections.

**Answer: both effects are plausible; our analysis cannot rule them out.**

Flickering and fragmentation can explain differences:
- NSE only outputs a track after about 1 s (10 snapshots). Flickering detections never become tracks, so NSE's short-track share (7.7 %) and median length (5.2 s) look better by design.
- NSE gives a new ID when the class changes (185 IDs). That cuts tracks, and each piece looks smooth.
- Ouster's export gaps (685 gaps, 107 repeated timestamps) could inflate its jump and ID-switch counts. Not checked whether our jump metric accounts for the gaps.

Could NSE look smoother because objects reappear under new IDs? Plausibly:
- Smoothness is measured within a track. If NSE ends a track at a jump and starts a new ID, the jump is not counted. NSE: 63 jumps over 1 m vs Ouster 2,824; over 3 m: 0 vs 232.
- Against a large effect: NSE's apparent ID switches are lower (22.9 % vs 32.2 %); the earlier stitching analysis shows no fragmentation difference (1.345 vs 1.352).
- For some effect: NSE has more IDs per object (1.65 vs 1.48).
- Not tested how much of the smoothness gap comes from this.

Camera evidence we have:
- N25, 07:38:32: two cyclists; Ouster one box each, NSE three boxes (two stacked on one cyclist, both Motorcycle). NSE's double boxes confirmed in 2 of 2 checkable cases. The most common type (Cyclist + Pedestrian) could not be checked (sun glare).
- N24: Truck/Bus duplicate box. N23: pole and sign reported as pedestrians (9.2 % of NSE pedestrian observations).
- Bus scene (07:43:17-22): both lose the hidden cyclists, return under new IDs: occlusion, not a miss.
- Caveat: NSE review rows are marked "Automated data lookup; to confirm"; human confirmation missing.
- Gap: the video review did not look at flicker or tracks that disappear and reappear.

**What to say:** "That is possible and not ruled out. NSE's smoothness is measured within a track, so tracks cut by class changes or reappearing under a new ID can look smoother. Next step: sample NSE tracks that end and are replaced within 2 s and 3 m, watch them on camera, and recompute smoothness on stitched tracks for both sensors."

---

## 4. Connect your evaluation to practical applications at K305 (Slides 2, 11)

**Question:** The weighted scoring (45:55) does not necessarily reflect the magnitude of the differences. Consider traffic counting, trajectory and waiting-time analysis, and predictive safety (turning vehicles vs cyclists). Which metrics matter most for each? Which system would you currently recommend, and what additional validation is necessary? Relate this to the project topic "Pedestrians & Cyclists at the Intersection - When and Where": how do detection accuracy, tracking continuity and position reliability affect determining when and where pedestrians and cyclists are present, how they move, and where conflicts occur? (Predictive safety is a potential application, not a requirement to build a collision-prediction algorithm.)

**Metrics that matter most**

| Application | Needs | Key metrics |
|---|---|---|
| Traffic counting (when, how many) | One box and one ID per road user, correct class | Duplicates (NSE 27 % of tracks vs Ouster 0.6 %), IDs per object (VRU: NSE ~3.05 vs Ouster ~1.94, cross-sensor analysis), class mistakes, coverage of crossings and waiting areas |
| Trajectories and waiting time (where, how long) | Continuous tracks, steady positions, complete data | Track continuity, jitter of stopped objects (NSE 2.2 cm vs Ouster 6.1 cm), data gaps (Ouster 685), range and area |
| Predictive safety (turning vehicle vs cyclist) | Correct class, reliable position, speed, heading, no missing frames, early detection | Heading flips (NSE 7.66 % vs Ouster 0.51 %), jumps, frame gaps, range, cyclist/pedestrian/motorcycle labels |

**How the findings affect "when and where"**
- Detection accuracy decides when and how many (duplicates and fixed objects as pedestrians inflate counts).
- Tracking continuity decides how they move through the intersection (a split ID breaks a journey, so crossing and waiting times are wrong).
- Position reliability decides where (smooth positions give clean paths; flipping headings give wrong directions, which matters most for conflicts).

**Current recommendation (draft, not a team decision)**
- Counting: Ouster (NSE overcounts more; both overcount).
- Trajectories and waiting time: no clear choice. NSE: complete, steady data but smaller area and duplicates. Ouster: larger area but gaps and shorter tracks.
- Predictive safety: cautious lean to Ouster for pedestrians and cyclists (fewer heading flips, longer range). NSE's complete 10 Hz data and steadiness are real strengths. Weakest of the three; evidence thin.
- Overall: "no clear winner" holds. Better to answer "it depends on the application" with a table than with one score.

**Validation needed**
- Hand-labelled ground truth for a sample (counts at a crossing line, waiting times, cyclist/pedestrian classes).
- Common-area comparison; check coverage of crossings and waiting areas.
- Weights tuned per application.
- Longer and more varied windows, including turning events near cyclists.
- Separate export problems from sensor problems (Ouster's gaps and late start).
- Human confirmation of NSE's duplicates.

**Safe wording on predictive safety:** "We are not building a prediction algorithm. Our results show what the data would need before it could be used: correct class, reliable heading, no gaps and enough range. Today neither system is ready without validation."

To check: quote the project topic title exactly as it appears in the roadmap.

---

## Main recommendation (priorities for next steps)

**Professor's message:** prioritize investigations over more general performance statistics. Establish which differences are actual perception errors, which come from processing or configuration, and how they affect K305 applications. Priorities: (1) fair comparison (data processing/export, sensor configuration); (2) detection flickering, ID changes and track fragmentation; (3) validate a few representative cases against camera-based ground truth, especially pedestrians and cyclists; (4) refine conclusions for practical K305 applications. A complete new benchmark is not expected.

| Priority | Already have | Missing |
|---|---|---|
| 1. Fair comparison | Ouster gaps traced to export (14 raw scans lost); range flagged as mounting/setup question; vendor question on NSE's 34 m | Per-layer split (sensor, software, export); sensor positions and settings checked; common-area comparison |
| 2. Flicker, ID changes, fragmentation | Stitching check (1.345 vs 1.352); IDs per object two ways; short tracks; 185 class-change IDs (NSE) | Whether NSE's smoothness comes from cut tracks; whether Ouster's gaps inflate its jumps and ID switches; video examples of flicker |
| 3. Camera validation | 44 logged scenes: duplicates (N25), bus occlusion (E16/N16), ambulance (E07/N07), pole and sign (N23) | Human confirmation of NSE rows; ground truth for pedestrians and cyclists; the glare cases |
| 4. Applications at K305 | Per-criterion results; application table above | Application-specific weights and validation |

**What to say:** "We agree. Our deck is an exploratory comparison. The most valuable next step is to separate real perception errors from processing and configuration effects, and to check a few cases on camera. We start with a fair comparison and with flicker and fragmentation."

**Small realistic plan**
1. Fairness: write down each sensor's position, area and settings; recompute key metrics on the common area only.
2. Fragmentation: sample NSE tracks that end and are replaced within 2 s and 3 m, and Ouster tracks across its gaps; check on video; recompute jumps with stitched tracks.
3. Validation: hand-label about 5 to 10 pedestrian and cyclist cases from the camera; get a human to confirm the NSE rows.
4. Conclusions: rewrite the verdict per application, with confidence levels.

**Honest limit:** the next investigations will probably change some verdicts, especially data quality and tracking. The current deck is a first look, not a final ranking.
