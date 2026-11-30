# K305 LiDAR group project (DS3a)

Intersection K305, data of 2026-10-29. This repo holds two projects:

| Folder | Project | Start here |
|---|---|---|
| `sensorComparison/` | Ouster BlueCity vs NewSense Engineering (NSE) sensor comparison, window 07:34–07:44 (finished: deck, scorecard, team analyses) | `sensorComparison/agent.md`, `sensorComparison/README.md` |
| `nearMisses/` | Near-miss analysis in a marked zone, done separately for both sensors (new, started 2026-12-01) | `nearMisses/nearMissZone_coordinates.md` |

Moved on 2026-12-01: everything that was at the repo root before is now in `sensorComparison/`, with the same
structure inside. Scripts find their files from their own location, so they run unchanged.

Shared rules for both projects:
- Raw data is read-only: `/home/arman/Projects/Data29OctVRU/ssdData/`. Never copy raw data or full overlay videos into git.
- Python env: `/home/arman/Projects/Data29OctVRU/.venv/bin/python` (system `python3` has no numpy).
- The NSE → Ouster transform and both overlay renderers are in `sensorComparison/nse_team/code/render_overlay_nse.py`
  and `sensorComparison/ouster_arman_leuke/ouster_team/code/`; the shared object-list loader is
  `sensorComparison/ouster_arman_leuke/ouster_team/code/objectlist_lib.py`.
