# Step E: paired screenshots for the video-evidence slide (slide 7)

Selected 2026-11-20 (Claude, from the rendered frames and the object lists; scene choice and the N25 swap agreed with
Arman). Each pair uses the **same LiDAR time** in both renders. In the full frames the camera panels are identical,
so only the BEV differs. The zoom pairs use the same crop (Ouster world frame) for both sensors.
Paths are relative to `sensorComparison/`:
O = `ouster_arman_leuke/ouster_team/figures_and_clips/screenshots/`, N = `nse_team/figures_and_clips/screenshots_overlay/`.

Captions may only state what a person reported on video (signed evidence-log rows) plus data facts.

## Selected scenes

| # | Scene | Time | For the slide (zoom pair) | Camera context (full frames) |
|---|---|---|---|---|
| 1 | E03/N03 dense VRU group | 07:36:20.0 | O `zoom_E03pair_073620_0.png`, N `newsense_zoom_E03pair_073620_0.png` | O `ouster_073620_0.png`, N `newsense_073620_0.png` |
| 2a | E16/N16 bus, before | 07:43:17.0 | O `zoom_E16pair_074317_0.png`, N `newsense_zoom_E16pair_074317_0.png` | O `ouster_074317_0.png`, N `newsense_074317_0.png` |
| 2b | E16/N16 bus, during | 07:43:22.0 | O `zoom_E16pair_074322_0.png`, N `newsense_zoom_E16pair_074322_0.png` | O `ouster_074322_0.png`, N `newsense_074322_0.png` |
| 3 | E07/N07 ambulance | 07:42:34.0 | full frames only (the empty NSE range is the point) | O `ouster_074234_0.png`, N `newsense_074234_0.png` |
| 4 | N25 NSE duplicate box (replaces E08/N08) | 07:38:32.5 | O `zoom_N25pair_073832_5.png`, N `newsense_zoom_N25pair_073832_5.png` | O `ouster_073832_5.png`, N `newsense_073832_5.png` |

Zoom crops: E03 x 0..30, y −20..10 m; E16 x −2..22, y −12..12 m; N25 x 1..21, y −6..14 m.
Made with `render_overlay.py zoom` (Ouster) and the new matching `render_overlay_nse.py zoom` (NSE).

## Draft captions

1. **Dense VRU group (07:36:20).** A real group, confirmed on video (Arman E03, Hammad N03); both sensors track it.
   Ouster's boxes reach further north-east. That part of the group is about 43 m from the NSE sensor, beyond NSE's range
   (p95 34 m), so the box counts are not a detection comparison. Reviewer head counts differ: do not compare counts.
2. **Bus occlusion (07:43:17 → 07:43:22).** Three waiting cyclists (Arman's second review). Before the bus, Ouster has
   Cyclist 51909 and Pedestrian 51829, 51926; NSE has Pedestrian 108926, 108934, 109032 and Motorcycle 8513 (on 108934),
   no Cyclist. While the bus is between the LiDAR and the group (bus boxes Ouster 51494, NSE 599 lie across the line of
   sight), neither sensor has a box there (Ouster 8.5 s, NSE 10.3 s) → occlusion, not a miss, for both. Afterwards both
   give only new Pedestrian IDs.
   Arman (2026-11-20): the cyclists right of the bus in AngleView1 are the waiting cyclists; they get hidden by the bus
   as it passes. At 07:43:22 they are still visible in the camera panel, so caption the occlusion from the LiDAR's line
   of sight (box geometry), not as "hidden in the camera".
3. **Ambulance (07:42:34): range.** Ouster 51118 (labelled Truck in this frame; Car/Truck flicker overall) at
   (−37, −28) m, 38 m from the NSE sensor; NSE has nothing there yet. NSE picks it up 4.5 s later as Van 9911 and tracks
   it for 78.6 s while it stands. **Do not say NSE never sees it.**
4. **NSE duplicate box (07:38:32.5).** The camera shows two cyclists (Arman, N25). Ouster has one Cyclist box on each
   (41593, 41633). NSE has three: Motorcycle 7995 on one cyclist, and Motorcycle 7998 + Cyclist 10464 stacked on the
   other (0.12–0.15 m apart). Both cyclists are also labelled Motorcycle. This is a video-confirmed example of the
   duplicate boxes behind NSE's 1.65 IDs per object (Ouster 1.48). Say "2 of 2 checkable pairs confirmed", not "all 328".
   The third box in the crop (Ouster Cyclist 41769 / NSE Pedestrian 106493) was not reviewed: no caption for it.

## Data checks behind the captions (object lists, Claude 2026-11-20)

**Ambulance (E07/N07): NSE does track it once it is within range.**
- Ouster 51118: 07:42:30.6–07:43:58.3 (87.7 s), from (−63.5, −51.1) m (81 m) in to (−18.0, −12.4) m, where it
  stands from about 07:42:39 to 07:43:45, then leaves to (43, −59) m.
- NSE Van 9911: 07:42:35.1–07:43:53.7 (78.6 s), starts at (−30.0, −22.6) m (Ouster 51118: (−30.6, −23.4) m at
  07:42:35.0) and stays within 0.1–0.2 m of 51118 for the whole stop.
- NSE starts about 4.5 s later and ends about 4.6 s earlier, both times while the van is beyond NSE's range. NSE's
  label is a stable "Van", but an NSE track cannot change class, so this cannot be scored as better classification.
- N07's "no NSE object at (−37, −29) m" is correct for that location only (the approach).

**Bus (E16/N16): frame choice.** 07:43:17 instead of 07:43:15, because N16's Motorcycle 8513 starts at 07:43:15.3 and
Pedestrian 109032 at 07:43:16.4. The orange Motorcycle 8507 in the 07:43:15 frame is a different, moving object
(61.7 m path).

**Why E08/N08 was dropped (kept as backup).** Ouster Cyclist 44883 ends at 07:41:51.43, (−3.2, −12.6) m. At the same
spot NSE Cyclist 10649 (124 s) ends at 07:41:50.3, and new NSE Cyclist IDs 11051 (07:41:50.6) and 11058 (07:41:51.5,
at Ouster's end point) start and ride on north-east. Both sensors renew IDs in the crowd, so this is not a difference
between them; which NSE track is the same person is not established. Screenshots: O `ouster_074151_4.png`,
`zoom_E08_074151_4.png`; N `newsense_074151_4.png`.
