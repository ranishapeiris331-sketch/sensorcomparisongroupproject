# Near-miss analysis zone (K305): coordinates

Written 2026-11-30. This is the area to look at for the near-miss analysis: only data inside it is used.

## Where the zone comes from
- Source image: `areaOfcompariosnOnSensor.png` (in `groupProject/Extras/`). It is a frame of the **NSE overlay video**
  (`sensorcomparisongroupproject/sensorComparison/nse_team/code/render_overlay_nse.py`). The video draws everything in the
  **Ouster world frame** (metres, 10 m grid). The red triangle is the NSE sensor and the **red rectangle is the zone**.
- Pixels were turned into metres using the grid: lines are 90 px apart in the screenshot, so 1 px ≈ 0.11 m.
  Check: the triangle comes out at (−18.16, 4.55) m, which is exactly the NSE sensor position `T_NO`.
- The rectangle was drawn by hand, so the corners are accurate to about **±0.5 m**. The zone is about 29 × 20 m.
- `areaOfComparison.jpeg` (red circle) is a photo of a lecture slide. The slide says its images are AI-generated
  examples, so it only shows the *kind* of conflict to look for (right-turning car vs pedestrian/cyclist).
  It gives **no coordinates**. The rectangle above is the zone definition.

## Zone corners

| Corner | Ouster world frame (x, y) m | NSE own frame (x, y) m |
|---|---|---|
| left   | (−7.1, 8.4)  | (−10.3, −5.5)  |
| top    | (13.8, 27.7) | (−28.0, −27.8) |
| right  | (27.0, 12.0) | (−43.5, −14.3) |
| bottom | (5.0, −7.7)  | (−24.8, 8.6)   |

Corners are in drawing order (they form a closed polygon). The NSE column is the Ouster polygon moved into the NSE
frame with the inverse of the transform below. Both give exactly the same selection.

## Coordinate frames
- **Ouster:** world frame, metres, z up, sensor at (−18.00, 3.50).
- **NSE:** its own frame, sensor at the origin (0, 0).
- **NSE → Ouster:** `p_ouster = R_NO · p_nse + T_NO` (from `render_overlay_nse.py`)
  - rotation θ = atan2(0.15343068, −0.98815941) ≈ 171.2°
  - `T_NO` = (−18.1603253, 4.5520411) m
- **Clock:** NSE time = Ouster time − 0.08 s.

## How to filter
Keep a detection if its box centre (`bounding_box.position.x / y`) is inside the polygon.
Recommended: one polygon (Ouster frame), and move NSE points into the Ouster frame first.

```python
import numpy as np
from matplotlib.path import Path

ZONE = Path([(-7.1, 8.4), (13.8, 27.7), (27.0, 12.0), (5.0, -7.7)])   # Ouster world frame

TH = np.arctan2(0.15343068, -0.98815941)
R_NO = np.array([[np.cos(TH), -np.sin(TH)], [np.sin(TH), np.cos(TH)]])
T_NO = np.array([-18.1603253, 4.5520411])

# Ouster detections: already in the Ouster frame
ouster_in = ouster_det[ZONE.contains_points(ouster_det[["x", "y"]].to_numpy(float))]

# NSE detections: transform to the Ouster frame, then the same polygon
xy = nse_det[["x", "y"]].to_numpy(float) @ R_NO.T + T_NO
nse_in = nse_det[ZONE.contains_points(xy)]
```

## Check on the real data (window 2026-10-29 07:34:00–07:44:00)

| Sensor | Detections in zone | Tracks in zone |
|---|---|---|
| Ouster | 17,895 of 275,163 | 565 |
| NSE | 18,567 of 201,879 | 481 (NSE tracks keyed by class + track_id) |

## Things to keep in mind
1. **NSE range:** zone corners are 12–46 m from the sensors, but NSE's 95th-percentile range is 34 m. The far part of
   the zone may be weak for NSE. Either cut the zone at ~34 m from the sensor or report near and far parts separately.
2. **Don't cut trajectories at the edge:** TTC / PET need the approach path. Select a near-miss by where its
   conflict point (or minimum distance) lies inside the zone, but take the trajectories from a larger area
   (zone + 5–10 m).
3. **Known NSE false objects:** Pedestrian 15280 and 101947 are a pole and a sign (review N23). They are outside
   this zone, but exclude them if the zone is widened.
4. **NSE track IDs are per class:** key NSE tracks by (class_name, track_id).
