# NewSense Engineering — K305 LiDAR Analysis Report

**Analysis period:** 29 October 2026, 07:34:00–07:44:00  
**Sensor:** NewSense Engineering  
**Scope:** NewSense only  
**Team:** Hammad Ahmad and Safeer Ahmad

## 1. Executive Summary

This report analyses NewSense LiDAR detections during the ten-minute K305 intersection observation period. The dataset contains 201,879 detection records across 6,000 frames and 1,777 unique tracking IDs.

The dataset provides continuous timestamped detections and populated position, orientation and object-dimension fields. However, confidence and velocity fields are entirely empty. Five tracking IDs exhibit cyclist-to-van class changes after substantial time gaps. Twenty-six potential position discontinuities were identified. These require cautious interpretation and are not confirmed sensor errors.

## 2. Scope and Method

The analysis uses the NewSense detection CSV and the corresponding NewSense source JSON archive. Camera footage was used as visual context. No Ouster measurements or comparisons are included.

The analysis covers data quality, object detection, classification, temporal consistency, tracking, position stability, occlusion, difficult scenes, video validation and overall performance.

## 3. Data Quality

| Check | Result |
|---|---:|
| Total detection records | 201,879 |
| Unique frames | 6,000 |
| Observation duration | 599.90 seconds |
| Missing essential fields (track ID, class, position, timestamp) | 0 |
| Missing confidence values | 201,879 (100%) |
| Missing velocity X values | 201,879 (100%) |
| Missing velocity Y values | 201,879 (100%) |
| Invalid numeric values in checked fields | 0 |
| Duplicate detection keys | 0 |

All checked position, orientation and dimension values are populated and numerically valid. Confidence-based assessment and supplied-velocity analysis are unavailable.

## 4. Object Detection

NewSense produced 201,879 detection observations over 6,000 unique frames.

The observation period covers approximately ten minutes. The average detection rate is approximately 20,188 detections per minute. The per-minute distribution is available in `results/newsense_only/newsense_minute_counts.csv`.

## 5. Object Classification

| Class | Detection observations | Percentage |
|---|---:|---:|
| Pedestrian | 104,699 | 51.86% |
| Car | 50,110 | 24.82% |
| Cyclist | 30,495 | 15.11% |
| Motorcycle | 8,860 | 4.39% |
| Van | 4,830 | 2.39% |
| Truck | 1,631 | 0.81% |
| Bus | 1,254 | 0.62% |
| **Total** | **201,879** | **100%** |

These figures represent detection observations, not unique physical road users.

Five tracking IDs have multiple class labels. Each changes from cyclist to van:

| Track ID | Cyclist observations | Van observations | Gap between class periods |
|---|---:|---:|---:|
| 9718 | 40 | 39 | 177.30 s |
| 9735 | 24 | 28 | 191.70 s |
| 9782 | 72 | 53 | 262.50 s |
| 9801 | 10 | 740 | 283.90 s |
| 9841 | 111 | 19 | 341.60 s |

These patterns indicate potential ID reuse or class-assignment inconsistencies. They are not confirmed physical-object classification errors without visual identity verification.

## 6. Detection Consistency and Tracking

| Metric | Result |
|---|---:|
| Unique tracking IDs | 1,777 |
| Average track duration | 11.97 s |
| Median track duration | 5.2 s |
| Minimum track duration | 0 s |
| Maximum track duration | 599.90 s |
| Tracks shorter than 1 second | 136 |
| Tracks shorter than 3 seconds | 607 |
| Tracks shorter than 5 seconds | 868 |
| Single-observation tracks | 1 |

Timestamp intervals across unique frames average approximately 0.1 seconds. The maximum observed interval is approximately 0.1024 seconds; no frame gaps greater than 0.2 seconds were identified.

Short tracks may represent brief road-user visibility, entry or exit from the detection area, occlusion or tracking fragmentation. Duration alone does not establish tracking failure.

## 7. ID Switches and Position Stability

Five IDs exhibit cyclist-to-van class transitions after gaps of 177.30–341.60 seconds. These are reported as potential tracking-ID reuse or fragmentation anomalies. A confirmed ID switch requires visual verification of the same physical object receiving a different ID.

Twenty-six position-jump candidates were identified using consecutive observations:

| Metric | Result |
|---|---:|
| Candidate events | 26 |
| Minimum implied displacement rate | 15.13 coordinate units/s |
| Maximum implied displacement rate | 21.36 coordinate units/s |
| Mean implied displacement rate | 16.78 coordinate units/s |

The CSV contains position and time differences, but coordinate units have not been independently confirmed. Consequently, these values must not be presented as verified physical speeds. The supplied velocity and confidence fields are empty. The 26 events are candidates for review, not confirmed errors.

## 8. Occlusion and Difficult Situations

Camera evidence around 07:34:29–07:34:34 shows a busy intersection with overlapping vehicles. A large green bus partially obscures nearby vehicles in one camera view.

Tracking observations in the 07:34:29–07:34:39 interval show sustained observations for several vehicle IDs, including bus ID 539. This provides evidence of temporal continuity for some detections in a crowded scene.

However, the available still images and detection records do not conclusively establish correct object identity through every occlusion. Pedestrian occlusion and cyclist continuity through occlusion remain unverified.

## 9. Video Validation

Three timestamps were selected for camera validation:

| Timestamp | Detection observations in selected frame |
|---|---:|
| 07:34:31.809 | 59 |
| 07:36:11.709 | 47 |
| 07:41:04.209 | 51 |

The corresponding camera screenshots are stored in `report/newsense_only/validation/`.

A ten-minute validation video was rendered:

`results/newsense_only/NewSense_Camera_Validation_0734_0744.mp4`

It displays two camera views alongside a NewSense bird's-eye-view LiDAR detection visualisation. The LiDAR panel is a bird's-eye view; it is not a camera-projected bounding-box overlay.

The selected timestamps provide examples for visual review. Detection counts alone do not prove that every detected object corresponds to a visible physical object.

## 10. Overall Performance, Strengths and Weaknesses

### Observed strengths
- 201,879 detection observations across 6,000 frames.
- No duplicate detection keys found.
- No invalid numeric values in the checked fields.
- Essential position, class, timestamp and tracking fields are populated.
- Frame timestamps are regularly spaced at approximately 0.1-second intervals.
- Some vehicle tracks maintain sustained observations in a crowded scene.

### Observed limitations
- Confidence values are missing from all records.
- Velocity X and Y values are missing from all records.
- 868 tracks last less than five seconds.
- Five tracking IDs show cyclist-to-van class transitions after long gaps.
- Twenty-six potential position discontinuities require further visual assessment.
- Coordinate units and axis orientation are not confirmed by the available metadata.
- Correct identity continuity through occlusion and confirmed ID-switch counts remain undetermined.

### Conclusion

The NewSense dataset provides a substantial and structurally consistent set of LiDAR detection observations for the selected ten-minute period. Its populated spatial fields and regular timestamps support detection, classification and tracking-duration analysis.

A complete assessment of detection confidence, supplied velocity, physical position accuracy and confirmed ID-switch performance is limited by missing fields and unavailable coordinate-system documentation. The identified class transitions and position discontinuities should therefore be treated as potential anomalies rather than definitive sensor failures.

This report evaluates NewSense independently and makes no comparison with another sensor.
