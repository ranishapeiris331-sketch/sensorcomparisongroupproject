# DS3a LiDAR comparison: Ouster BlueCity vs NewSense Engineering (K305)

Shared folder, following the team roadmap (`shared_protocol/DS3a_LiDAR_Comparison_Team_Roadmap.pdf`).
Fixed window: **2026-10-29 07:34:00–07:44:00** (600 s). Raw data stays in `ssdData/` and is read-only.

> AI agents: read `agent.md` first. **Open: human review of the Ouster evidence log by Arman or Leuke** (see agent.md).

This folder contains **only the Ouster pair's work (Arman + Leuke)**. The other teams keep their work in
their own top-level folders of this repo (see the root `README.md`).

| Sub-folder | Content | Status |
|---|---|---|
| `shared_protocol/` | roadmap PDF + metric definitions **proposed** by the Ouster pair | NSE pair please confirm |
| `ouster_team/` | Ouster analysis (sections 1–10, metrics, dictionary, evidence log, figures, code) | done; **human review pending (Arman or Leuke)** |

## Ouster team deliverables
- `ouster_team/analysis_notes.md`: the 10 template sections and the conclusion
- `ouster_team/metrics.csv`: every metric with its definition (sensor, section, metric_id, value, unit)
- `ouster_team/data_dictionary.csv`
- `ouster_team/evidence_log.csv`: timestamped examples E01–E15 (roadmap fields + id)
- `ouster_team/figures_and_clips/`: fig01–fig09, screenshots, clips, and the full overlay
  `ouster_overlay_0734-0744.mp4` (552 MB, re-rendered 2026-11-19 with the corrected camera sync −54 s / −79 s, **not in git**, download: [FAUbox link](https://faubox.rrze.uni-erlangen.de/getlink/fiPCetwXu2ZpQcjEz9rP2o/ouster_overlay_0734-0744.mp4); regenerate with `render_overlay.py video`)
- `ouster_team/tables/`: detailed CSVs (gaps, repeats, per-minute, tracks, class changes, interruptions,
  ID-switch candidates, duplicates, position outliers, track ends, robustness, render log)
- `ouster_team/comparison_matrix_ouster_column.csv`: the Ouster column for Dang's matrix

## Reproduce
```bash
PY=/home/arman/Projects/Data29OctVRU/.venv/bin/python   # pandas, numpy, scipy, matplotlib, opencv-python-headless
cd ouster_arman_leuke/ouster_team/code
$PY run_ouster_analysis.py              # metrics, tables, figures (~1 min)
$PY render_overlay.py video             # full 10-min overlay (~5 min, 10 processes)
$PY render_overlay.py snap 07:35:30.0   # screenshot(s)
$PY render_overlay.py zoom 07:43:20.0 22 -28 18 E06   # bird's-eye close-up: time, x, y, half-size (m), tag
$PY render_overlay.py clip 07:43:12 07:43:27 name     # cut a clip from the full overlay
$PY calibrate_video_clock.py            # camera clock phase; camera offsets vs LiDAR are documented inside
```
> Camera clocks are offset from LiDAR time: **AngleView1 −54 s, AngleView2 −79 s** (found by Arman by watching;
> reference: Ouster 07:35:20 = View1 clock 07:34:26 = View2 clock 07:34:01; applied in `render_overlay.py`,
> evidence E15). Earlier versions of the video (burned-in clocks, then −69 s / −44 s) were out of sync and have been replaced. Never compare a burned-in camera clock directly with LiDAR timestamps.
