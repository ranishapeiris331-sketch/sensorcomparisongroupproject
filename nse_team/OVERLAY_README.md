# NewSense camera + LiDAR overlay video (made by Arman, 2026-11-19)

Same 3-panel video as the Ouster one (`ouster_arman_leuke/ouster_team/figures_and_clips/ouster_overlay_0734-0744.mp4`),
so both sensors can be checked against the cameras by eye, frame by frame:
left = Miovision AngleView1 / AngleView2, right = bird's-eye view of the **raw NewSense point cloud** with the
per-scan boxes, track IDs and 3-s trails. 07:34:00–07:44:00, 10 fps, 1680x960.

- Video: `figures_and_clips/newsense_overlay_0734-0744.mp4` (367 MB, git-ignored by `*_overlay_0734-0744.mp4`), **download: [FAUbox link](https://faubox.rrze.uni-erlangen.de/getlink/fiBkaJBiTYpqjJoV817vy9/newsense_overlay_0734-0744.mp4)**; regenerate with `render_overlay_nse.py video`.
  This is a different file from the earlier `NewSense_Camera_Validation_0734_0744.mp4`, which used the camera clocks as they were burned in.
- Screenshots: `figures_and_clips/screenshots_overlay/newsense_<time>.png`
- Frame log: `tables/nse_render_frame_log.csv` (scan file and camera clock per output frame)
- Code: `code/render_overlay_nse.py` (`video` | `snap <times>` | `clip <from> <to> <name>`), Python env
  `/home/arman/Projects/Data29OctVRU/.venv/bin/python`. Reads the raw zips directly (read-only).

## Frame
The BEV is drawn in the **Ouster world frame** (NewSense → Ouster: rotation ≈ 171°, shift (−18.16, 4.55) m),
with the same extent and 10 m grid as the Ouster video, so the two BEVs line up. NewSense PCDs have no
intensity, so points are shaded by height.

## Sync
- **NewSense clock vs Ouster clock:** moving objects of both sensors were matched in the common frame over
  time lags. There is one sharp minimum at **NSE = Ouster − 0.08 s** (median distance 0.18 m, > 2 m at ±0.5 s),
  `tables/nse_vs_ouster_clock_lag.csv`. The two LiDAR clocks agree to within one scan; the −0.08 s is applied.
- **Cameras:** therefore the same offsets as for Ouster (evidence E15): **AngleView1 = LiDAR − 54 s,
  AngleView2 = LiDAR − 79 s** (±2 s). Never compare a burned-in camera clock directly with LiDAR time.
- Visual check: `screenshots_overlay/newsense_073520_0.png` (sync reference point, compare with Ouster
  `ouster_073520_0.png`) and `newsense_073620_0.png` (the VRU group crossing in View 1 while the NSE group moves off).
- A whole-image camera-motion vs LiDAR-activity cross-correlation was tried and is **not reliable** here (it
  does not even recover the Ouster offsets confirmed by eye, probably because the traffic-signal cycle makes
  the signal periodic). Do not use it as a sync check.
