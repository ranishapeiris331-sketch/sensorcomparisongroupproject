# DS3a LiDAR sensor comparison: Ouster BlueCity vs NewSense Engineering (K305)

> Since 2026-12-01 this project lives in `sensorComparison/` inside the repo; paths below are relative to this folder.
> The repo root also has `nearMisses/` (the near-miss project).

Group project comparing two LiDAR perception systems on the same window, **2026-10-29 07:34:00–07:44:00**.
The plan and rules are in `ouster_arman_leuke/shared_protocol/DS3a_LiDAR_Comparison_Team_Roadmap.pdf`.

**Each team works in its own folder inside `sensorComparison/`** so work does not get mixed:

| Folder | Team | Task | Status |
|---|---|---|---|
| `ouster_arman_leuke/` | Arman + Leuke | Analyse Ouster BlueCity | done; video review done (Arman, 2026-11-19) |
| `K305_NewSense_Submission_Package/` | Safeer + Hammad | Analyse NewSense (NSE) | reports done; camera validation outstanding |
| *(add your folder, e.g. `comparison_dang/`)* | Dang | Comparison matrix, dashboard | not started |

Shared metric definitions (proposal, please confirm before computing):
`ouster_arman_leuke/shared_protocol/metric_definitions.md`.
Do not commit raw sensor data or large videos.

## Ouster BlueCity (`ouster_arman_leuke/`)
Start with `ouster_arman_leuke/README.md`. The main results are in `ouster_team/analysis_notes.md` (template
sections 1–10), `ouster_team/metrics.csv` and `ouster_team/evidence_log.csv` (E01–E16, video-reviewed).
The Ouster column for the comparison matrix is `ouster_team/comparison_matrix_ouster_column.csv`.

## NewSense (`K305_NewSense_Submission_Package/`)
Start with `K305_NewSense_Submission_Package/README_FIRST.txt`.

| Subfolder | Contents |
|---|---|
| `01_Final_Deliverables/` | **Findings report** (`K305_NewSense_Findings_Report.pdf`, DOCX master) and presentation (PPTX); "full work to date" versions |
| `02_Detailed_Methodology/` | Detailed roadmap/methodology report and presentation; earlier "stakeholder comprehensive" versions (older, kept for traceability) |
| `03_Analysis_Source/` | `analysisByArman.zip`: notebook `sensor_comparison_0734_0744.ipynb`, `sensorlib.py`, exported tables and figures |
| `04_Cloud_Data_and_Notebooks/` | Cloud analysis bundle, dashboard notebooks, evaluation template (XLSX), animation scripts |
| `05_Visuals_and_Reference/` | Standalone heatmaps and coverage / fragmentation charts |

Key NewSense facts from the findings report: 6,000 frames over 599.9 s at 10.0 Hz (full window, no repeated
frames), 201,879 detections, 1,777 track IDs. Stronger than Ouster on temporal completeness and position noise.
Weaker on cross-sensor identity consistency (2.26 IDs per object vs 1.61) and on separating cyclists from
pedestrians (38 % cyclist agreement). Coverage 1,964 m² and 34 m range (95th pct).

**Still open (from `README_FIRST.txt`):** manual camera counts and the accuracy calculation, a quantified
occlusion analysis, ID-retention checks on followed objects, and timestamped camera examples. The report's
scorecard is an unweighted count; do not read it as an overall winner.

## Notes for the comparison (Dang)
- **Ouster numbers differ between the two folders** because they use different definitions. Examples: tracks
  < 1 s are 45.4 % in `ouster_arman_leuke/` and 28.5 % in the NewSense report; median track lifetime is 1.3 s vs
  6.1 s; covered area is 4,868 m² vs 4,208 m². Before putting a value in the matrix, check that both sensors use
  the same definition, interval, unit and denominator (roadmap rule). Agree on one source per metric.
- Coverage differs: Ouster 570.8 s (starts 07:34:29.2), NewSense 599.9 s. Normalise raw totals per covered
  minute or per frame.
- Camera clocks are offset from LiDAR time (AngleView1 −54 s, AngleView2 −79 s; see Ouster evidence E15). Apply
  these offsets to any camera-based count or check.
