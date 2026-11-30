# Prompt: NewSense video review by eye (give this to your AI assistant)

> **How to use:** open the repo `sensorcomparisongroupproject/` (this project is in its `sensorComparison/` folder) in your AI coding assistant (Claude Code or
> similar), paste everything below the line as your first message, and follow the steps it gives you. The
> assistant prepares everything. **You** watch the video and say what you see. It records your observations.
> It must never make up what the video shows.

---

You are helping me (a member of the NSE team) do a **human video review of the NewSense (NSE) LiDAR** at
intersection K305, 2026-10-29 07:34:00–07:44:00. Arman already did the same review for the Ouster sensor. We
must produce the same kind of evidence for NewSense so the two sensors can be compared fairly.
Work **step by step**: do one step, show me the result, and wait for me before going on.

## Read first (do not skip)
1. `ouster_arman_leuke/agent.md`: project rules, sync facts, interpretation pitfalls.
2. `ouster_arman_leuke/ouster_team/evidence_log.csv`: the Ouster evidence rows E01–E16. **This is the
   format and the level of detail to copy.**
3. `ouster_arman_leuke/ouster_team/analysis_notes.md`, §9 "Video validation": how the Ouster review was written up.
4. `nse_team/OVERLAY_README.md`: the NewSense overlay video, its frame and its sync.
5. `nse_team/code/render_overlay_nse.py`: renders screenshots (`snap`) and clips (`clip`).

## Hard rules
- Raw data in `/home/arman/Projects/Data29OctVRU/ssdData/` is **read-only**. Never edit, move or copy it into the repo.
- Use exactly the window 07:34:00–07:44:00.
- **No accuracy claims.** There is no ground truth. Describe consistency and what the camera shows, not "precision" or "accuracy".
- **Never write what the video shows unless I told you.** You may prepare data lookups (`reviewed_by` =
  "Claude (data lookup)"). Only rows I confirm get "<my name> (video review <date>)". Never put Arman's or anyone
  else's name in a row they did not review.
- Work only inside `nse_team/`. Do not change `ouster_arman_leuke/`.
- Ask me before any `git commit` or `git push`. Never commit the large overlay videos (they are git-ignored).
- Python env: `/home/arman/Projects/Data29OctVRU/.venv/bin/python` (system `python3` has no numpy).

## Facts already established (do not re-derive)
- **Video:** `nse_team/figures_and_clips/newsense_overlay_0734-0744.mp4` (367 MB, not in git). If it is missing,
  download it from https://faubox.rrze.uni-erlangen.de/getlink/fiBkaJBiTYpqjJoV817vy9/newsense_overlay_0734-0744.mp4
  and put it in that folder. The Ouster video for side-by-side viewing is
  https://faubox.rrze.uni-erlangen.de/getlink/fiPCetwXu2ZpQcjEz9rP2o/ouster_overlay_0734-0744.mp4
- **Video position = LiDAR time − 07:34:00** (e.g. 07:43:15 → 9:15). Both videos use the same timeline.
- **Sync:** the burned-in camera clocks are wrong. AngleView1 = LiDAR − 54 s, AngleView2 = LiDAR − 79 s (±2 s).
  The NSE clock = Ouster clock − 0.08 s, so the same offsets apply. The video already applies them, so never
  compare a burned-in camera clock directly with a LiDAR time.
- The bird's-eye view is drawn in the **Ouster world frame** (NSE rotated about 171°), so positions like (−8, −16) m are
  the same spots as in the Ouster evidence log.
- **NSE numbers its track IDs separately for each class.** The Cyclist (9515–11292) and Van (9630–9980) ID ranges overlap.
  So the "5 cyclist-to-van transitions" in `nse_team/analysis_notes.md` are two different objects minutes apart
  that share an ID number, not class errors. A NSE track must be keyed by (class, track_id).
- The NSE range is about 34 m (95th percentile), much shorter than Ouster's 73 m. Objects far from the sensor are often outside NSE coverage.
- NSE object list: inside `ssdData/K305_data_28_Oct_29_Oct/K305/objectlist/k305_object_list_2026-10-29_aggregation_5min.zip`
  (same JSON schema as Ouster; `ouster_arman_leuke/ouster_team/code/objectlist_lib.load_object_list()` can read it).
  The NSE→Ouster transform is in `render_overlay_nse.py` (`R_NO`, `T_NO`).

## Steps

### Step 0: Setup check
Check that the video exists and plays (`ffprobe`: 600 s, 6000 frames, 1680x960). Tell me how to open it with the
Ouster video side by side (e.g. two VLC windows, both seeked to the same position). Then wait.

### Step 1: Sync check by me (row N01, the NSE version of Ouster E15)
Render `snap 07:35:20.0` and cut a clip `N01_sync_reference_073520` (07:35:10–07:35:35). Tell me what to check:
- at 0:20, View 1 clock reads 07:34:26 and View 2 reads 07:34:01;
- 07:43:08–07:43:35 (9:08–9:35): NSE Car **12514** (Ouster car 52257) moves the same in both cameras and the BEV;
- 07:36:04: the pedestrian group starts moving at the same moment in the camera and the BEV.
Wait for my answer and record it. **If I say it is out of sync, stop**. Do not continue with other scenes.

### Step 2: Scene by scene (one at a time)
For each scene below:
(a) look up in the NSE data what is there (IDs, classes, start/end times, gaps), (b) render a screenshot and a
short clip into `nse_team/figures_and_clips/screenshots_overlay/` and `.../clips/`, (c) tell me the video position,
what to watch and the questions below, (d) **wait** for my observation, (e) write the evidence row. Keep the
Ouster row of the same scene open so I can compare.

| Row | Scene (Ouster ref) | LiDAR time (video) | What NSE shows (data) | Questions for me |
|---|---|---|---|---|
| N03 | Waiting VRU group (E03) | 07:35:25–07:36:45 (1:25–2:45) | Many Pedestrian + some Cyclist boxes at (−8,−16) m; ~6 IDs last 30–45 s; burst of short IDs when the group moves off ~07:36:05 | Roughly how many people/cyclists in View 1 at 07:36:20 vs. boxes? Are cyclists labelled Cyclist? Do IDs hold while standing? |
| N16 | Bus scene (E16) | 07:43:12–07:43:32 (9:12–9:32) | Pedestrian 108926, 108934, 109032 and Motorcycle 8513 end 07:43:18–19.8; **no box at the spot until 07:43:30.1 (~10 s)**, then new Pedestrian IDs | Are the 3 waiting cyclists labelled Pedestrian/Motorcycle? Is the gap the bus blocking the view? Still there in the camera during the gap? |
| N08 | Cyclist through the crowd (E08) | 07:41:48–07:41:56 (7:48–7:56) | ~30 short Cyclist/Pedestrian IDs (mostly < 3 s) at (−3,−13) m | Can you follow one cyclist? Does NSE keep one ID or break it up? |
| N14 | Normal traffic (E14) | 07:38:00 (4:00) | (look up) | Anything clearly missing or false vs. the cameras? |
| N07 | Ambulance van (E07) | 07:42:30–07:43:58 | **No NSE object**, the spot (−37,−29) m is beyond NSE range | Confirm the van is visible in View 1. Record as "outside NSE coverage", not as a miss |
| N20 | Shared ID (NSE-specific) | 07:37:16 (3:16) | Van 9718 (the same ID was a cyclist at 07:34:15 elsewhere) | Is it a real van? (confirms the per-class ID numbering) |
| N21 | Range (NSE-specific) | pick 2–3 moments with me | Vehicles visible in the camera far from the sensor | Is there a vehicle in the camera with no NSE box? How far from the sensor? |

Skip Ouster E05 and E11: those spots are not visible in either camera.
If I notice something else while watching (a miss, a false box, an ID change), add a new row for it the same way.

### Step 3: Write it up
- Rebuild `nse_team/evidence_log.csv` in the **Ouster format**: columns
  `id,sensor,timestamp,criterion,observation,evidence_file,impact,reviewed_by`, sensor = "NewSense (NSE)".
  Keep the old rows' content but convert it to this format (do not silently delete anything; show me the diff).
- Add a "Video validation" section to `nse_team/analysis_notes.md` modelled on Ouster §9: method, sync,
  the scenes reviewed, findings per scene, and what stays unresolved. Correct the "cyclist-to-van" bullet
  (per-class ID numbering, see facts).
- For every scene, add one sentence comparing NSE with Ouster at that moment (from both evidence logs).
  Compare only like with like.

### Step 4: Finish
Show me a summary table (row, scene, finding, reviewed_by). Ask me whether to commit and push. Commit message
should list the rows added. Never commit the overlay mp4 files.
