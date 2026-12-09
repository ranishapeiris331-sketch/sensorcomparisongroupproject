# K305 LiDAR group project (DS3a)

Intersection K305, data of 2026-10-29. This repo holds two projects:

| Folder | Project | Start here |
|---|---|---|
| `sensorComparison/` | Ouster BlueCity vs NewSense Engineering (NSE) sensor comparison, window 07:34–07:44 (finished: deck, scorecard, team analyses) | `sensorComparison/agent.md`, `sensorComparison/README.md` |
| `nearMisses/` | Near-miss analysis in a marked zone, done separately for both sensors, with a review dashboard (started 2026-12-01, in progress) | `nearMisses/README.md`, `nearMisses/GUIDE.md` |

## Documents (wiki)

The project documents are in [`docs/`](docs/README.md) and in the [GitLab wiki](https://lv-gitlab.intern.th-ab.de/s240792/sensorcomparisongroupproject/-/wikis/home) (as of 2026-12-09):

| Document | What it is for |
|---|---|
| [Code Guide](https://lv-gitlab.intern.th-ab.de/s240792/sensorcomparisongroupproject/-/wikis/Code-Guide) | How the code works: repository layout, logic of both projects, how to run, rules for changing it |
| [Team Contributions](https://lv-gitlab.intern.th-ab.de/s240792/sensorcomparisongroupproject/-/wikis/Team-Contributions) | What we did from the start to now, and each member's contribution |
| [Dashboard User Guide](https://lv-gitlab.intern.th-ab.de/s240792/sensorcomparisongroupproject/-/wikis/Dashboard-User-Guide) | How to start the near-miss dashboard and review events |
| [Near-Miss Analysis Report](https://lv-gitlab.intern.th-ab.de/s240792/sensorcomparisongroupproject/-/wikis/Near-Miss-Analysis-Report) | Method, proof on clean data (24 / 24 checks), results on real data, data quality and filters |
| [Team Presentation](https://lv-gitlab.intern.th-ab.de/s240792/sensorcomparisongroupproject/-/wikis/Team-Presentation) | Outline of the 95-minute team presentation draft; the PowerPoint file is `docs/presentation/K305_team_presentation.pptx` |

Moved on 2026-12-01: everything that was at the repo root before is now in `sensorComparison/`, with the same
structure inside. Scripts find their files from their own location, so they run unchanged.

Shared rules for both projects:
- Raw data is read-only: `/home/arman/Projects/Data29OctVRU/ssdData/`. Never copy raw data or full overlay videos into git.
- Python env: `/home/arman/Projects/Data29OctVRU/.venv/bin/python` (system `python3` has no numpy).
- The NSE → Ouster transform and both overlay renderers are in `sensorComparison/nse_team/code/render_overlay_nse.py`
  and `sensorComparison/ouster_arman_leuke/ouster_team/code/`; the shared object-list loader is
  `sensorComparison/ouster_arman_leuke/ouster_team/code/objectlist_lib.py`.
