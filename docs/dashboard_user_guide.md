# Near-Miss Dashboard: User Guide

Updated 2026-12-09

The dashboard shows every near-miss event the code found, plays the video at that moment, and lets you record whether it was real. The code finds candidates only; a person has to confirm each one on video.

## Start the dashboard

**One-time setup:** link the two overlay videos into `nearMisses/videos/`. Run this once from the repo folder:

```bash
mkdir -p nearMisses/videos && cd nearMisses/videos
ln -s ../../sensorComparison/nse_team/figures_and_clips/newsense_overlay_0734-0744.mp4 .
ln -s ../../sensorComparison/ouster_arman_leuke/ouster_team/figures_and_clips/ouster_overlay_0734-0744.mp4 .
```

If the videos are not in `figures_and_clips/`, download them from FAUbox first.

**Every time:** start it and open the address it prints (usually http://localhost:8501) in your browser.

```bash
cd nearMisses/app
/home/arman/Projects/Data29OctVRU/.venv/bin/streamlit run dashboard.py
```

Press Ctrl+C in the terminal to stop it.

## Review an event

1. In the left sidebar, narrow the list if you want, for example set **Verification status** to *Not reviewed* only.
2. Scroll to **3. Event Verification** and pick an event in **Select event**.
3. Watch the video. It starts at the moment of the event (the lowest TTC, or when the second road user passed the crossing point). Rewind a few seconds to see the approach.
4. In **Review result**, pick a decision, type your name in **Reviewer name**, and write what you saw in **Review notes**.
5. Click **Save verification**. A green “Review saved” message confirms it.

Saving again for the same event replaces the earlier decision, so you can correct a mistake at any time.

## What you see

The page has four parts, top to bottom, plus the filters on the left.

| Part | What it shows |
| --- | --- |
| Sidebar: Event Filters | Narrow the events by sensor, type (near miss or interaction), severity, road-user class and review status |
| 1. Overview | Total events, near misses, interactions, how many are reviewed, and a count per sensor and per decision |
| 2. Event Explorer | A table of all events that match the filters |
| 3. Event Verification | One event: its numbers, the two road users, the camera times, the video and the review form |
| 4. Review Records | Every saved decision; **Export review records as CSV** downloads them |

**Words in the event details:**

| Term | Meaning |
| --- | --- |
| Near miss | TTC or PET of 1.5 s or less |
| Interaction | PET between 1.5 and 5 s: close, but not a near miss |
| Severity | *serious* = under 1 s, *conflict* = up to 1.5 s, *interaction* = 1.5–5 s |
| TTC (`ttc_min_s`) | Seconds until the two would touch if both kept their speed and direction |
| PET (`pet_s`) | Seconds between the first and the second road user passing the same point |
| `overlap_now` | The two boxes already overlap; often a data error, check it carefully |
| `min_centre_dist_m` | Smallest distance between the two centres, in metres |
| `angle_deg` | 0 = same direction, 180 = head-on |
| Camera time | Where to find the moment in the original camera videos (accurate to about 2 s) |

**The four decisions:**

| Decision | Use it when |
| --- | --- |
| Genuine near miss | The video shows a real close call between the two road users |
| Not a genuine near miss | The video shows no danger, or a road user that does not exist (a ghost or duplicate box) |
| Not visible from camera | The spot is hidden or outside the camera view |
| Insufficient evidence | You can see it but cannot decide |

## Problems and fixes

| Problem | Fix |
| --- | --- |
| “The overlay is not on the server yet” | The video link is missing: do the one-time setup above |
| “Could not initialize dashboard: Missing event CSV” | Run the near-miss analysis first: `run_near_miss.py --sensor ouster` and `--sensor nse` in `nearMisses/code/` |
| New results do not show after a re-run | Restart the dashboard (Ctrl+C, then start it again) |
| “Please select a verification decision” or “enter the reviewer name” | Both fields are required before saving |
| Teammates cannot see my reviews | Reviews are saved only on your computer (`nearMisses/app/data/reviews.db`); use **Export review records as CSV** to share them |
