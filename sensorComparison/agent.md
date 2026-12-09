# agent.md: project status and context for AI agents (sensor comparison project)

**Location (since 2026-12-01):** this project lives in `sensorComparison/` inside the repo; all paths below are
relative to `sensorComparison/`. The repo root also holds `nearMisses/` (a separate, newer project). The move was
checked: all scripts find their files from their own location, and rerunning the Ouster and NSE pipelines, the
matrix, the scorecard and the deck reproduced every output unchanged.

Read this first. Last updated **2026-12-09** by Arman (with Claude). Folder-specific context:
`ouster_arman_leuke/agent.md` (Ouster details, video sync history, pitfalls) and `nse_team/OVERLAY_README.md`.

## Repo status (2026-12-09)
- **This project (sensor comparison) is finished.** Deck, two summary PDFs and future-improvement notes are
  committed (last change `774a70e`, 2026-11-23). Nothing here is being changed at the moment.
- **Active work: `../nearMisses/`** (started 2026-12-01). Start with `nearMisses/README.md` (method, results) and
  `nearMisses/GUIDE.md` (step by step). Short status:
  - Version 1 done (`b792df3`): TTC ≤ 1.5 s / PET ≤ 1.5 s (FHWA SSAM defaults), one sensor per run, only inside the
    marked zone (`nearMisses/nearMissZone_coordinates.md`), **no plausibility filters yet**. Run:
    `nearMisses/code/run_near_miss.py --sensor ouster|nse`. Results 07:34–07:44: Ouster 12 VRU near misses,
    NSE 5 (+ 6 Motorcycle–Car, reported separately); interactions 28 / 26. Do not compare these counts as
    "which sensor sees more" yet (no filters, NSE labels most cyclists Motorcycle, Ouster misses the first 29 s).
  - Synthetic validation (`8328199`): `validate_synthetic.py`, 12 scenes × 2 styles, **24 / 24 pass**.
  - **Verification dashboard** `nearMisses/app/dashboard.py` (Streamlit, by Hammad, `73e9e51`; fixed by Arman
    `b1097e7`, `9eadeb3`): shows the events from `nearMisses/outputs/{nse,ouster}/events.csv`, plays the overlay
    video at `worst_s_from_window_start`, and stores a human decision per event in `nearMisses/app/data/reviews.db`
    (SQLite, git-ignored). Run: `cd nearMisses/app && /home/arman/Projects/Data29OctVRU/.venv/bin/streamlit run
    dashboard.py` (streamlit 1.67 is in the venv). It plays the overlay videos from `nearMisses/videos/`. The videos
    are git-ignored, so each machine needs its own links (Arman's are made, 2026-12-09). From the repo root:
    ```bash
    mkdir -p nearMisses/videos && cd nearMisses/videos
    ln -s ../../sensorComparison/nse_team/figures_and_clips/newsense_overlay_0734-0744.mp4 .
    ln -s ../../sensorComparison/ouster_arman_leuke/ouster_team/figures_and_clips/ouster_overlay_0734-0744.mp4 .
    ```
    The overlay videos themselves come from FAUbox if they are not in `figures_and_clips/` yet.
  - **Next:** review the events on video in the dashboard, then add plausibility filters (ideas in
    `nearMisses/README.md`: `overlap_now`, minimum track duration, minimum vehicle / closing speed, NSE duplicate
    boxes and N23 static pedestrians, cut at NSE range when results are put side by side).

## Project documents (written 2026-12-09)
Five documents cover both projects. Repo copies are in `../docs/` (index `docs/README.md`; the deck as
`docs/presentation/K305_team_presentation.pptx`, built by `docs/presentation/build_team_deck.py`). The four written
ones are also in the GitLab wiki
(https://lv-gitlab.intern.th-ab.de/s240792/sensorcomparisongroupproject/-/wikis/home). The originals are Claude
docs/artifacts owned by Arman (private unless shared); the wiki copies are the team's version. When code or results
change, update the `docs/` copy and the wiki page as well (the wiki is its own git repo: `sensorcomparisongroupproject.wiki.git`).

| Document | Wiki page | Original (Claude) | Content |
|---|---|---|---|
| Code guide | `Code-Guide` | https://claude.ai/artifact/3itaqAazECP1phimUPNJFV | How the code works: layout, logic of both projects, how to run, rules, glossary |
| Team contributions | `Team-Contributions` | https://claude.ai/artifact/U3UgKUNWCfPq1s7UKh6cAK | Phases from the start to 2026-12-09 and each member's role (Lead / Contributed matrix) |
| Dashboard user guide | `Dashboard-User-Guide` | https://claude.ai/artifact/Q2RGkT2L5Hs4eFXdYFE7aF | Start the dashboard, review an event, decisions, problems and fixes |
| Near-miss analysis report | `Near-Miss-Analysis-Report` | https://claude.ai/artifact/XY3Lh21wNHYqBbGMDAKWke | Method, proof on clean data (24 / 24), real results, warning signs, filters |
| Team presentation (draft) | `Team-Presentation` (outline + link) | https://claude.ai/artifact/8yHm2e7tDWouN16cJtq3DU | 29 slides, ~95 min: overview by Arman (20 min), then Arman, Hammad, Safeer, Leuke, Dang (15 min each) |

Notes for whoever edits them:
- **Roles in the contributions document and the deck were set by Arman for the team document** (Arman: analysis code
  and logic; Hammad: testing and validation; Leuke: tests, analysis-to-dashboard link, documents; Dang and Safeer:
  dashboard). They differ from what the commit history records (e.g. the dashboard commit `73e9e51` is Hammad's).
  Keep the git history and the evidence-log signatures as they are; do not "correct" either one to match the other.
- **Near-miss report and deck message:** the method is proven on clean data (synthetic 24 / 24); the real data is not
  clean, so the current counts are higher than reality. Warning signs among the near misses (computed 2026-12-09 from
  `events.csv`, not stored in the repo): Ouster 5 of 12, NSE 6 of 11 have a track < 1 s, `overlap_now`, or a vehicle
  < 1 m/s. The report lists the filters that already exist (repeated frames, one class per track, VRU–vehicle pairs
  only, zone + buffer, event merging) and the plausibility filters as "next"; version 1 has no plausibility filters,
  so never write that they are applied until they are.
- Deck still has the placeholder "[Presentation date]" on the cover.

## Project in one paragraph
DS3a group project: compare two LiDAR perception systems at intersection K305, **Ouster BlueCity** and
**NewSense Engineering (NSE)**, on the fixed window **2026-10-29 07:34:00–07:44:00** (600 s, CET = UTC+01:00).
Original plan: `DS3a_LiDAR_Comparison_Team_Roadmap.pdf`. Team: Arman + Leuke (Ouster), Safeer + Hammad (NSE),
Dang (comparison). **Arman is now doing most of the remaining work alone.**

## Change of plan (2026-11-19/20)
Instead of the roadmap's interactive dashboard and full final report, the team delivers a **compact presentation
(about 9 slides)** comparing both sensors. The dashboard and full report are postponed.

## Current stage

| Step | What | Status |
|---|---|---|
| 1 | Scoring rules fixed (weights, short-track threshold, decision rule) | **Done** (`aea8926`, corrected `c652ed4`) |
| 4 | Human video review of both sensors | **Done.** Ouster E01–E16 (Arman); NSE N01–N24 (Hammad, second review Arman, `a6aa424`); NSE duplicate check N25–N28 (Arman) |
| C | Run the shared analysis pipeline on NSE (same definitions as Ouster) → NSE metrics, matrix column, figures | **Done** 2026-11-20 (`ca5309d`, `nse_team/code/run_nse_analysis.py`); findings in `nse_team/analysis_notes.md` §2.1 |
| D | Combined matrix + scoring (fixed weights and equal weights) in `combined_results/` | **Done** 2026-11-20: **no clear overall winner** (fixed NSE 55 / Ouster 45, equal 50 / 50); see "Step D result" |
| E | Paired screenshots for slide 7 | **Done** 2026-11-20: E03/N03, E16/N16 (before + during), E07/N07, and **N25 instead of E08/N08** (no difference between sensors there); full frames + matching zoom crops; captions in `combined_results/video_evidence_selection.md` |
| F | Deck + summary for the professor | **Done** 2026-11-20: `presentation/Ouster_vs_NSE_LiDAR_comparison.pptx` (11 slides, built by `presentation/build_deck.py`, `279f375`); read-me-first summary PDF (`5a1dd6f`) and 2-page quick summary PDF (`7fa9f2d`) in `presentation/` |
| G | Notes after the presentation | **Done** 2026-11-23 (`774a70e`): `presentation/futureImptovements/tracking_verdict.md` (should Tracking stay a tie?) and `professor_questions_and_answers.md` (professor's review questions with prepared answers and next-step priorities). Deck not changed |

Planned deck (first plan; the final deck has 11 slides): 1 question and definition of "better"; 2 data and setup; 3 comparison matrix; 4 data quality;
5 range trade-off; 6 tracking and classification; 7 video evidence (paired scenes); 8 scorecard and recommendation;
9 limitations and next steps.

## Step D result (verdicts confirmed by Arman, 2026-11-20)
`combined_results/comparison_matrix.csv` (56 rows; `comparable` = yes / caveat / no / context / video) and
`combined_results/scorecard.csv`, both rebuilt by the scripts in `combined_results/code/`.

| Criterion (weight) | Verdict | Confidence |
|---|---|---|
| Tracking (30) | tie | medium |
| Detection (20) | Ouster | high |
| Data quality (20) | NSE | high |
| Position (15) | NSE | high |
| Classification (10) | tie | low |
| Robustness (5) | Ouster | medium |

- Fixed weights NSE 55 / Ouster 45; equal weights 50 / 50 → **"No clear overall winner in this sample"**:
  NSE delivers cleaner data and more consistent positions; Ouster has fewer multiple-ID problems and twice the range.
- **Tracking = tie** (first draft said NSE) because of the team's main concern that NSE gives one object multiple
  IDs. NSE has fewer short tracks, but **IDs per object (ID switches + < 0.3 m duplicate boxes, linked into objects)
  is NSE 1.65 vs Ouster 1.48** (classified tracks only 1.38). With NSE's 185 class-change IDs as well, NSE is 1.89
  (Ouster has no equivalent). This combined measure is descriptive (two fixed measures combined, added after the team
  raised the concern), and duplicates are also scored under Detection.
- Under the first draft (Tracking = NSE) NSE would have won both weight sets; say this openly if asked.

## Hard rules
- Raw data is **read-only**: `/home/arman/Projects/Data29OctVRU/ssdData/`. Never copy raw folders into the repo.
- Use exactly the 07:34–07:44 window; report coverage instead of shifting it.
- **No accuracy claims** (no ground truth): no precision/recall, no position error.
- Compare only values with the **same definition, interval, unit and denominator**.
  Definitions: `ouster_arman_leuke/shared_protocol/metric_definitions.md` (fixed 2026-11-20).
- Never write what a video shows unless a person said so. Rows get a person's name only if that person reviewed them.
- Ask the user before committing or pushing. Never commit the full overlay videos (git-ignored) or raw data.
- Python env: `/home/arman/Projects/Data29OctVRU/.venv/bin/python` (system `python3` has no numpy).

## Scoring rules (fixed, see the end of `metric_definitions.md`)
- Weights (written 2026-11-19, before results were combined): tracking 30, detection 20, data quality 20,
  position 15, classification 10, robustness 5 (range and covered area count inside robustness).
- Per criterion: win = full weight, tie = half each, not comparable = excluded and the rest rescaled; one-sentence
  reason and a confidence (high / medium / low) per criterion.
- Sensitivity: also score with equal weights. Same winner under both → "Sensor X is better supported by the
  available evidence for this 10-minute sample"; otherwise "no clear overall winner" + per-criterion trade-off.
- Short tracks: **classified tracks only**, < 1 s primary, < 3 s sensitivity.
- Range gets its own trade-off slide. Common-area analysis, VRU-zone coverage and VRU weights are "next steps" only.

## Where things are

```
agent.md                              <- this file
README.md                             <- repo overview (its NSE section is outdated: it names a
                                         K305_NewSense_Submission_Package/ folder that is not in the repo)
DS3a_LiDAR_Comparison_Team_Roadmap.pdf
ouster_arman_leuke/
  agent.md                            <- Ouster context
  shared_protocol/metric_definitions.md   <- shared definitions + scoring rules (fixed)
  ouster_team/                        <- Ouster deliverables: metrics.csv, evidence_log.csv (E01–E16),
                                         analysis_notes.md, comparison_matrix_ouster_column.csv, tables/, figures
  ouster_team/code/objectlist_lib.py  <- sensor-agnostic loader + metric functions (use for NSE in step C)
  ouster_team/code/run_ouster_analysis.py  <- Ouster pipeline (adapt for NSE in step C)
nse_team/                             <- OFFICIAL NSE deliverables
  evidence_log.csv                    <- N01–N28 (human-reviewed rows are signed; N25–N28 = duplicate check)
  analysis_notes.md                   <- NSE notes incl. video validation §3
  metrics.csv, data_dictionary.csv    <- shared definitions (step C), same format/metric_ids as Ouster
  comparison_matrix_nse_column.csv, tables/, figures_and_clips/fig01–fig09  <- step C outputs
  code/run_nse_analysis.py            <- NSE pipeline (reads the object-list zip directly; ~35 s)
  code/render_overlay_nse.py          <- NSE overlay video / snap / zoom / clip (NSE → Ouster transform R_NO, T_NO)
  figures_and_clips/screenshots_overlay/  <- NSE snapshots (matching Ouster ones in ouster_team/.../screenshots/)
  nse_review_final-20261120T002951Z-1-001/  <- Leuke's AI-drafted NSE review: use ONLY its clips and range
                                         analysis; its claims are not reliable (see pitfalls)
final_report/NSE_Final_Analysis_Report.md  <- older NSE-only report (contains the outdated facts listed below)
combined_results/                     <- step D: comparison_matrix.csv, scorecard.csv, code/ (build scripts)
combined_results/video_evidence_selection.md  <- step E: chosen screenshot pairs, captions, data checks
presentation/                         <- step F: build_deck.py (python-pptx, run from sensorComparison/)
  Ouster_vs_NSE_LiDAR_comparison.pptx <- the deck (11 slides)
  Ouster vs NSE LiDAR comparison read-me-first summary.pdf, ... quick summary.pdf
  futureImptovements/                 <- step G: tracking_verdict.md, professor_questions_and_answers.md
```
## Data facts already established (do not re-derive)
- **Both sensors use the same JSON object-list schema** (`frames[] → objects[] → track_id, class_name, score,
  bounding_box{position, yaw, scale}, velocity`). NSE files: three 5-min JSONs inside
  `ssdData/K305_data_28_Oct_29_Oct/K305/objectlist/k305_object_list_2026-10-29_aggregation_5min.zip`.
- **NSE has velocity and score** (0 % missing in the JSON). Only the old NSE CSV export had them empty. Any document
  saying "NSE velocity/confidence 100 % empty" is outdated.
- **NSE coordinates are metres** in NSE's own frame. NSE → Ouster: rotation ≈ 171°, shift (−18.16, 4.55) m.
- **NSE numbers track IDs per class** → key NSE tracks by `(class_name, track_id)` (1,782 tracks, not 1,777).
  Consequence: an NSE track cannot change class, so "class changes within a track" is **not comparable**.
- Coverage (last − first + 0.1 s): Ouster 570.8 s (starts 07:34:29.2, 8.8 Hz, 685 one-frame gaps, 107 repeated
  timestamps); NSE 600.0 s (10 Hz, 6,000 frames, 0 gaps, 0 repeats; 599.9 s is last − first without the + 0.1 s).
- Range (95th percentile): Ouster 73.2 m, NSE 34.1 m. Compare p95 with p95, never NSE max with Ouster p95.
- Clocks: NSE = Ouster − 0.08 s. Cameras: AngleView1 = LiDAR − 54 s, AngleView2 = LiDAR − 79 s (±2 s).
  Video position in both overlay videos = LiDAR time − 07:34:00.
- **NSE numbers with the shared definitions** (step C, 2026-11-20; they match the earlier quick check exactly):
  short tracks < 1 s 7.7 % (137 / 1,782; Ouster classified 36.5 %), < 3 s 34.3 %; apparent ID switches 408
  (22.9 %, 1.30 IDs per object; Ouster 1,130, 32.2 %, 1.48); strict 143; continuity 1.0; 0 interruptions.
- New in step C (NSE vs Ouster, same definitions):
  - **NSE ~10-frame track floor:** 130 of the 137 NSE tracks < 1 s have exactly 10–11 observations; only 7 tracks
    have < 10. The < 1 s threshold sits on NSE's floor → always show < 3 s next to it.
  - **Duplicates:** NSE 328 pairs < 0.3 m (27.0 % of tracks, 69.9 % of frames) vs Ouster 12 (0.6 %). Mostly two
    classes on one spot (Cyclist+Pedestrian, Cyclist+Motorcycle). Video check (Arman, N25–N28): 2 of 2 checkable pairs confirmed as one road user
    with two boxes (N25 cyclist, N26 van); the Cyclist+Pedestrian and Pedestrian+Pedestrian pairs were not checkable.
  - **Position:** NSE smoother (jumps > 1 m 0.03 % vs 1.04 %; stopped jitter 2 vs 6 cm; residual 0.04 vs 0.06 m), but
    heading flips 7.7 % vs 0.5 % of moving steps (mostly ~180° on VRU boxes).
  - Covered area NSE 2,464 m² vs Ouster 4,868 m²; detections per frame 33.6 vs 54.8.
  - 185 cross-group handover candidates (descriptive only: NSE class changes appear as new IDs).

## Key video findings (for slides)
- **Bus scene (E16 / N16, 07:43:15–31):** 3 cyclists fully hidden by a bus. Both sensors lose them (Ouster 8.5 s,
  NSE 10.3 s) → occlusion, **not a miss**, for both. Classification: Ouster labels 1 of 3 as Cyclist, NSE none
  (Pedestrian / Motorcycle). Both come back only as new Pedestrian IDs. Hammad's first review judged them
  pedestrians; Arman's second review: cyclists (disagreement recorded).
- **Ambulance (E07 / N07, 07:42:30–07:43:58):** Ouster tracks it (51118, 87.7 s, Car/Truck flicker). **NSE also tracks it
  (Van 9911, 78.6 s, within 0.1 m while it stands at (−18, −12) m)** but starts about 4.5 s later and ends about 4.6 s earlier, both
  times while the van is beyond NSE's range → range difference, not an NSE miss. (Corrected 2026-11-20; earlier text said "NSE has nothing".)
- **Dense VRU group (E03 / N03, 07:35:25–07:36:45):** real group, both sensors track it; NSE mostly stable IDs with
  some flicker and brief Car labels with ID changes. Reviewer head counts differ (18–20 vs 31): do not compare counts.
- **E08 / N08 (07:41:51):** Ouster Cyclist 44883 ends behind a car; at the same spot NSE Cyclist 10649 ends (07:41:50.3) and
  new NSE Cyclist IDs 11051 / 11058 start → both sensors renew IDs in the crowd; not a difference between them (dropped from slide 7).
- **N25 on slide 7 (07:38:32.5):** two cyclists; Ouster one Cyclist box each (41593, 41633); NSE three boxes (Motorcycle 7995;
  Motorcycle 7998 + Cyclist 10464 stacked on one cyclist).
- **N23:** NSE Pedestrian 15280 and 101947 are a **pole and a sign** (static false detections, 9.2 % of NSE pedestrian
  observations, set NSE's max track duration 599.9 s). Ouster has no such static track (max 145 s).
- **N24:** NSE Truck 2171 + Bus 556 = duplicate box on one truck for 1.4 s (07:37:22).
- **N21** (Truck → Bus with same ID) is not supported by the data: unresolved, not used.
- **NSE duplicate boxes (N25–N28, Arman):** N25 (07:38:29–35): two cyclists in the camera, three NSE boxes; Motorcycle
  7998 + Cyclist 10464 sit on one cyclist, and both cyclists are labelled Motorcycle. N26 (07:39:38–07:40:04): Car
  12162 is drawn on Van 9801 (a car stands next to the van in the camera). N27 (Cyclist+Pedestrian, sun glare) and
  N28 (Pedestrian+Pedestrian, blurry) could not be checked. Screenshots: `newsense_*_dup*.png`.

## Pitfalls (do not repeat)
- Do **not** use "0.11 % NSE short tracks vs 45.4 % Ouster" (different definitions: < 5 observations vs < 1 s, and
  Ouster's 45.4 % includes tentative Unknown tracks). Use 7.7 % vs 36.5 % (classified, < 1 s).
- Do **not** claim "NSE has 0 class switches, so better classification" (true by construction, see per-class IDs).
- Do **not** claim "virtually zero NSE fragmentation" (408 apparent ID switches).
- Do **not** show NSE's lower ID-switch rate (22.9 vs 32.2 %) alone: it leaves out NSE's duplicate boxes and
  class-change IDs. Show IDs per object with duplicates (NSE 1.65 vs Ouster 1.48) next to it.
- Exclude or flag N23's static pedestrians when interpreting NSE pedestrian counts and track durations.
- Do **not** say "NSE never sees the ambulance" (it is Van 9911 for 78.6 s; only the approach and exit are beyond NSE range).
- Do not count objects beyond NSE's range as NSE misses; do not count full occlusion as a miss for either sensor.
- Do not present NSE's 7.7 % short tracks as pure tracker quality: NSE practically never outputs tracks under ~10 frames.
- NSE duplicates: say "confirmed in 2 of 2 checkable examples (N25, N26)", not "all 328 pairs confirmed"; the most
  common type (Cyclist+Pedestrian) could not be checked on video (N27).

## Open tasks
Steps 1–G are done. Optional follow-ups, only if the comparison is picked up again (priorities in
`presentation/futureImptovements/professor_questions_and_answers.md`):
- Reconsider the Tracking verdict (`futureImptovements/tracking_verdict.md`); if it changes, rebuild scorecard and deck.
- Common-area comparison, VRU-zone coverage, VRU-specific weights.
- Update the old `final_report/NSE_Final_Analysis_Report.md` (still has the outdated facts listed under pitfalls).
- Human confirmation of the NSE review drop in `nse_review_final-.../` (all rows say "Automated data lookup; to confirm").

## Git notes
- Repo: `git@lv-gitlab.intern.th-ab.de:s240792/sensorcomparisongroupproject.git`, branch `main`.
- About 330 MB of NSE review clips (mp4/gif) were committed in `03fc7fb` (`.git` ≈ 600 MB). Do not rewrite history
  (shared repo); just do not add more large media. Full overlay videos are on FAUbox (links in the READMEs).
- Hammad's commits show the email `YOUR_GITLAB_EMAIL` (his git config is not set; still true for `73e9e51`, 2026-12-01).
