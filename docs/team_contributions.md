# Project Work and Team Contributions

Updated 2026-12-09

## Summary

Our team of five compared two LiDAR systems at intersection K305, Ouster BlueCity and NewSense Engineering (NSE), on the data of 2026-10-29. We then built a near-miss analysis and a review dashboard on the same data. Every member took part in every phase, and each one led a different part:

| Team member | Main focus |
| --- | --- |
| Arman | Analysis: code, pipeline design and the logic behind the metrics |
| Hammad | Analysis: testing and validation, video review of the results |
| Leuke | Tests, the link between the analysis and the dashboard, documentation |
| Dang | Dashboard: design and comparison views |
| Safeer | Dashboard: building and review workflow |

## What we did

The project ran in two parts: the sensor comparison (finished 2026-11-23) and the near-miss analysis (started 2026-12-01, ongoing).

| Phase | When | What we did |
| --- | --- | --- |
| 1. Planning | Before 2026-11-19 | Wrote the team roadmap, fixed the 10-minute window (07:34–07:44) and agreed on shared metric definitions so both sensors are measured the same way |
| 2. Sensor analysis | 2026-11-19 | Wrote the analysis pipeline and ran it on Ouster: data quality, detection, classification, tracking, position and robustness metrics |
| 3. Video validation | 2026-11-19 to 11-20 | Rendered camera + LiDAR overlay videos for both sensors, fixed the camera clock offsets (−54 s, −79 s) and reviewed scenes by eye (Ouster E01–E16, NSE N01–N28) |
| 4. Same pipeline on NSE | 2026-11-20 | Ran the same code and definitions on NSE so the two result tables can be joined metric by metric |
| 5. Comparison and scoring | 2026-11-20 | Built the comparison matrix (56 rows) and a weighted scorecard; result: no clear overall winner (55/45 fixed weights, 50/50 equal) |
| 6. Presentation | 2026-11-20 to 11-23 | Built the 11-slide deck, a read-me-first summary and a 2-page quick summary; wrote answers to the professor's questions |
| 7. Near-miss analysis | 2026-12-01 | Built a TTC/PET near-miss detector for one sensor at a time inside the marked zone; Ouster found 12 near misses, NSE 5 (+ 6 Motorcycle–Car) |
| 8. Synthetic tests | 2026-12-01 | Made 12 test scenes with known answers in both sensors' formats; all 24 checks pass |
| 9. Review dashboard | 2026-12-01 to 12-09 | Built a Streamlit dashboard that plays each event on the overlay video and stores a reviewer's decision |
| 10. Documentation | Throughout, latest 2026-12-09 | READMEs, user guide, code guide and project status notes |

**Next:** review every near-miss event in the dashboard, then add filters for duplicate boxes, short ghost tracks and parked vehicles.

## Who did what

Everyone contributed to every work area; **Lead** marks who drove it.

| Work area | Arman | Hammad | Leuke | Dang | Safeer |
| --- | --- | --- | --- | --- | --- |
| Planning and shared definitions | **Lead** | Contributed | Contributed | Contributed | Contributed |
| Analysis code and metric logic | **Lead** | Contributed | Contributed | Contributed | Contributed |
| Overlay videos and clock sync | **Lead** | Contributed | Contributed | Contributed | Contributed |
| Video review and validation | Contributed | **Lead** | Contributed | Contributed | Contributed |
| Comparison matrix and scorecard | **Lead** | Contributed | Contributed | Contributed | Contributed |
| Presentation and summaries | Contributed | Contributed | **Lead** | Contributed | Contributed |
| Near-miss analysis (TTC/PET) | **Lead** | Contributed | Contributed | Contributed | Contributed |
| Synthetic tests | Contributed | **Lead** | **Lead** | Contributed | Contributed |
| Link from analysis outputs to dashboard | Contributed | Contributed | **Lead** | Contributed | Contributed |
| Review dashboard | Contributed | Contributed | Contributed | **Lead** | **Lead** |
| Documentation | Contributed | Contributed | **Lead** | Contributed | Contributed |

## Contributions per person

**Arman: analysis code and logic.** Arman designed and wrote the analysis pipeline: the shared object-list loader, the metric code for both sensors, the comparison matrix and scorecard scripts, and the near-miss detector (TTC and PET). Arman worked out the logic behind each metric with the team, fixed the camera clock offsets and took part in the video review, the dashboard fixes and the documentation.

**Hammad: testing and validation.** Hammad led the checking of the analysis results. Hammad reviewed the overlay videos scene by scene to confirm what the numbers showed, tested the NSE results against the video and led the synthetic tests with Leuke, which prove that the near-miss detector finds what it should. Hammad also helped plan the metrics and tested the dashboard.

**Leuke: tests, analysis-to-dashboard link and documents.** Leuke worked on the tests with Hammad and was the bridge between the analysis and the dashboard, making sure the analysis outputs (event tables, video timings) fit what the dashboard needs. Leuke led the documentation and the presentation material, and took part in the analysis and the video review.

**Dang: dashboard.** Dang led the dashboard design: which events are shown, the filters by sensor, type, severity and class, and how the comparison results are presented. Dang also helped define the comparison criteria, took part in the analysis and the video review, and gave input on the presentation.

**Safeer: dashboard.** Safeer led the building of the dashboard with Dang: the event list, the video playback at the moment of each event and the review form that stores each decision. Safeer also worked on the NSE data and its documentation, and took part in the planning, the analysis and the video review.
