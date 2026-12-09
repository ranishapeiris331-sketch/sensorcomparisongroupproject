# Project documents

Copies of the project documents (as of 2026-12-09). The same documents are in the
[GitLab wiki](https://lv-gitlab.intern.th-ab.de/s240792/sensorcomparisongroupproject/-/wikis/home).
When one changes, update both.

| File | What it is for |
|---|---|
| [code_guide.md](code_guide.md) | How the code works: repository layout, logic of both projects, how to run, rules for changing it |
| [team_contributions.md](team_contributions.md) | What we did from the start to now, and each member's contribution |
| [dashboard_user_guide.md](dashboard_user_guide.md) | How to start the near-miss dashboard and review events |
| [near_miss_analysis_report.md](near_miss_analysis_report.md) | Method, proof on clean data (24 / 24 checks), results on real data, data quality and filters |
| [presentation/K305_team_presentation.pptx](presentation/K305_team_presentation.pptx) | Team presentation draft, 29 slides with speaker notes, about 95 minutes |

`images/` holds the pictures used in the documents.

The presentation is built by `presentation/build_team_deck.py`. To rebuild it after a change:

```bash
/home/arman/Projects/Data29OctVRU/.venv/bin/python docs/presentation/build_team_deck.py
```
