# DS3a LiDAR sensor comparison: Ouster BlueCity vs NewSense Engineering (K305)

Group project comparing two LiDAR perception systems on the same window, **2026-10-29 07:34:00–07:44:00**.
The plan and rules are in `ouster_arman_leuke/shared_protocol/DS3a_LiDAR_Comparison_Team_Roadmap.pdf`.

**Each team works in its own top-level folder** so work does not get mixed:

| Folder | Team | Task |
|---|---|---|
| `ouster_arman_leuke/` | Arman + Leuke | Analyse Ouster BlueCity (done; human review pending) |
| *(add your folder, e.g. `nse_safeer_hammad/`)* | Safeer + Hammad | Analyse NSE |
| *(add your folder, e.g. `comparison_dang/`)* | Dang | Comparison matrix, dashboard |

Shared metric definitions (proposal, please confirm before computing):
`ouster_arman_leuke/shared_protocol/metric_definitions.md`.
Do not commit raw sensor data or large videos.



K305 LiDAR Sensor Analysis — NewSense Engineering Submission Package
Prepared: 19 November 2026

START HERE
1. 01_Final_Deliverables contains the latest NewSense findings report (PDF/DOCX) and presentation (PPTX), plus the consolidated full-work-to-date versions.
2. 02_Detailed_Methodology contains the detailed roadmap/methodology report and presentation. It also includes the earlier stakeholder-comprehensive versions for reference; prefer the newer detailed methodology and NewSense findings documents where versions overlap.
3. 03_Analysis_Source contains analysisByArman.zip: the processed sensor comparison analysis, notebook, Python source, tables, figures and cached analysis data.
4. 04_Cloud_Data_and_Notebooks contains the cloud analysis bundle (including source JSON data and cloud prompt), notebooks, evaluation template and supporting scripts.
5. 05_Visuals_and_Reference contains standalone charts and heatmaps.

IMPORTANT STATUS / LIMITATIONS
- The package includes the analysis and reporting completed to date; it does not imply every roadmap validation task is finished.
- Manual camera ground-truth counting and the resulting accuracy calculation remain outstanding unless separately completed after this package was assembled.
- Dedicated quantified occlusion analysis, followed-object ID-retention checks, and the required timestamped camera examples remain outstanding in the analysis status available at packaging time.
- Cross-sensor matching and derived quality metrics are proxies, not independent ground truth. The scorecard is an unweighted metric count and should not be interpreted as a definitive overall winner.
- NewSense and Ouster time coverage is not identical; direct comparisons should use their common time overlap as documented in the reports.

RECOMMENDED SUBMISSION
Use K305_NewSense_Findings_Report.pdf as the concise findings report and K305_NewSense_Findings_Presentation.pptx for presenting. Use K305_Roadmap_Methodology_Detailed_Report.pdf when reviewers need the detailed methodology. Keep the DOCX files as editable masters.

Package contents are grouped by purpose. Earlier stakeholder-comprehensive files are retained for traceability and should not be mistaken for newer revisions.
