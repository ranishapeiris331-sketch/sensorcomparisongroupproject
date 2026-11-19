#!/usr/bin/env python3
"""
Stable top-down animation for the K305 LiDAR object-list JSON.

Run from Week1:
  python data_video.py

This is a visualization of detected object lists, not camera footage.
"""
import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from matplotlib.patches import Polygon

DEFAULT_INPUT = Path(r"E:\k305_object_list_2026-10-14_aggregation_5min\k305_object_list_2026-10-14_00-00_to_00-04.json")
CLASS_COLORS = {
    "Car": "#4e79a7",
    "Truck": "#f28e2b",
    "Van": "#e15759",
    "Bus": "#b07aa1",
    "Pedestrian": "#59a14f",
    "Cyclist": "#edc948",
    "Motorcycle": "#76b7b2",
}
OTHER_COLOR = "#bab0ab"


def load_frames(path):
    with path.open("r", encoding="utf-8") as f:
        data = json.load(f)
    frames = data.get("frames") if isinstance(data, dict) else data
    if not isinstance(frames, list):
        raise ValueError("JSON must contain a list in the 'frames' field.")
    return data, frames


def parse_object(obj):
    box = obj.get("bounding_box") or {}
    pos = box.get("position") or {}
    scale = box.get("scale") or {}
    vel = obj.get("velocity") or {}
    try:
        x, y = float(pos["x"]), float(pos["y"])
    except (KeyError, TypeError, ValueError):
        return None
    if not (math.isfinite(x) and math.isfinite(y)):
        return None
    # Ignore default/unassigned ID 0 for trails and identity-based persistence.
    raw_id = obj.get("track_id")
    track_id = None if raw_id in (None, 0, "0") else str(raw_id)
    return {
        "x": x, "y": y,
        "class": str(obj.get("class_name", "Unknown")),
        "id": track_id,
        "label_id": str(raw_id) if raw_id is not None else "?",
        "yaw": float(box.get("yaw", 0.0) or 0.0),
        "length": max(0.25, float(scale.get("x", 1.5) or 1.5)),
        "width": max(0.25, float(scale.get("y", 0.8) or 0.8)),
        "vx": float(vel.get("x", 0.0) or 0.0),
        "vy": float(vel.get("y", 0.0) or 0.0),
    }


def main():
    ap = argparse.ArgumentParser(description="Animate K305 LiDAR object lists.")
    ap.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    ap.add_argument("--step", type=int, default=1, help="Display every Nth source frame (default 1).")
    ap.add_argument("--fps", type=float, default=12.0, help="Playback frames per second.")
    ap.add_argument("--trail", type=int, default=18, help="Trail length in displayed frames.")
    ap.add_argument("--max-frames", type=int, default=0, help="Optional cap; 0 means use all frames.")
    ap.add_argument("--min-objects", type=int, default=0, help="Skip frames with fewer than this many valid objects.")
    ap.add_argument("--all-classes", action="store_true", help="Show all classes, not only common road users.")
    args = ap.parse_args()

    if args.step < 1 or args.trail < 0 or args.fps <= 0:
        ap.error("--step must be >= 1, --trail >= 0, and --fps > 0")
    if not args.input.exists():
        raise FileNotFoundError(f"JSON file not found: {args.input}")

    metadata, raw_frames = load_frames(args.input)
    parsed = []
    class_totals = Counter()
    for idx, frame in enumerate(raw_frames):
        objs = [p for raw in frame.get("objects", []) if (p := parse_object(raw)) is not None]
        if not args.all_classes:
            objs = [o for o in objs if o["class"] in CLASS_COLORS]
        class_totals.update(o["class"] for o in objs)
        parsed.append({
            "source_index": idx,
            "time": frame.get("timestamp_local") or frame.get("frame_timestamp", {}).get("seconds", idx),
            "objects": objs,
        })

    # Preserve the complete frame timeline; do not filter low-count frames by default.
    frames = parsed[::args.step]
    if args.max_frames > 0:
        frames = frames[:args.max_frames]
    if not frames:
        raise ValueError("No frames available after applying --step / --max-frames.")

    # Fixed limits calculated once from all valid positions, with robust percentile bounds.
    all_x = [o["x"] for f in frames for o in f["objects"]]
    all_y = [o["y"] for f in frames for o in f["objects"]]
    if not all_x:
        raise ValueError("No valid object coordinates found in the selected frames.")
    def limits(values):
        values = sorted(values)
        lo = values[max(0, int(0.01 * (len(values) - 1)))]
        hi = values[min(len(values) - 1, int(0.99 * (len(values) - 1)))]
        if hi - lo < 10:
            lo, hi = min(values), max(values)
        pad = max(3.0, (hi - lo) * 0.08)
        return lo - pad, hi + pad
    xlim, ylim = limits(all_x), limits(all_y)

    # Histories are keyed only by nonzero track IDs to avoid false trails for default ID 0.
    histories = defaultdict(list)
    history_frame = -1
    fig, ax = plt.subplots(figsize=(14, 8), constrained_layout=True)
    fig.patch.set_facecolor("#101820")
    ax.set_facecolor("#17232d")
    for spine in ax.spines.values():
        spine.set_color("#60717d")
    ax.tick_params(colors="#dbe5eb", labelsize=9)
    ax.xaxis.label.set_color("#dbe5eb")
    ax.yaxis.label.set_color("#dbe5eb")
    ax.grid(True, color="#52616b", alpha=0.35, linewidth=0.6)
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("X position (dataset coordinates)")
    ax.set_ylabel("Y position (dataset coordinates)")
    title = ax.set_title("K305 LiDAR intersection — detected-object reconstruction",
                         color="white", fontsize=14, fontweight="bold", pad=14)
    time_text = ax.text(0.015, 0.975, "", transform=ax.transAxes, va="top",
                        color="white", fontsize=10,
                        bbox=dict(boxstyle="round,pad=0.35", fc="#101820", ec="#60717d", alpha=0.92))
    count_text = ax.text(0.985, 0.975, "", transform=ax.transAxes, va="top", ha="right",
                         color="white", fontsize=10,
                         bbox=dict(boxstyle="round,pad=0.35", fc="#101820", ec="#60717d", alpha=0.92))
    note = ax.text(0.015, 0.02, "Detected-object positions only • not camera footage • ID 0 excluded from identity trails",
                   transform=ax.transAxes, va="bottom", color="#c4d0d8", fontsize=8)

    trails = []
    patches = []
    labels = []
    points = ax.scatter([], [], s=22, c=[], zorder=4, edgecolors="white", linewidths=0.35)

    # Legend includes classes actually present in the selected timeline.
    present = [c for c in CLASS_COLORS if class_totals[c] > 0]
    handles = []
    from matplotlib.lines import Line2D
    for cls in present:
        handles.append(Line2D([0], [0], marker="s", linestyle="None", markersize=8,
                              markerfacecolor=CLASS_COLORS[cls], markeredgecolor="white", label=cls))
    if handles:
        leg = ax.legend(handles=handles, loc="upper left", bbox_to_anchor=(0, 0.91),
                        ncol=1, framealpha=0.88, facecolor="#101820", edgecolor="#60717d",
                        labelcolor="white", fontsize=9)
        leg.set_zorder(10)

    def update(frame_i):
        nonlocal trails, patches, labels
        for artist in trails + patches + labels:
            try:
                artist.remove()
            except ValueError:
                pass
        trails, patches, labels = [], [], []
        frame = frames[frame_i]
        objects = frame["objects"]
        # Update identity history with the actual sequence; keep a short sliding trail.
        for o in objects:
            if o["id"] is not None:
                h = histories[o["id"]]
                if not h or h[-1][0] != frame_i:
                    h.append((frame_i, o["x"], o["y"], o["class"]))
                histories[o["id"]] = [p for p in h if frame_i - p[0] <= args.trail]

        xs, ys, colors = [], [], []
        for o in objects:
            xs.append(o["x"]); ys.append(o["y"])
            colors.append(CLASS_COLORS.get(o["class"], OTHER_COLOR))
            # Bounding box dimensions in the top-down XY plane, rotated by yaw.
            L, W, yaw = o["length"], o["width"], o["yaw"]
            corners = [(-L/2, -W/2), (L/2, -W/2), (L/2, W/2), (-L/2, W/2)]
            poly = []
            for cx, cy in corners:
                poly.append((o["x"] + cx*math.cos(yaw) - cy*math.sin(yaw),
                             o["y"] + cx*math.sin(yaw) + cy*math.cos(yaw)))
            patch = Polygon(poly, closed=True, facecolor=CLASS_COLORS.get(o["class"], OTHER_COLOR),
                            edgecolor="white", linewidth=0.6, alpha=0.85, zorder=3)
            ax.add_patch(patch); patches.append(patch)
            label = f'{o["class"]} #{o["label_id"]}'
            # Labels stay adjacent to their current object; small font avoids a crowded view.
            txt = ax.annotate(label, (o["x"], o["y"]), xytext=(4, 5), textcoords="offset points",
                              fontsize=7, color="white", weight="bold", zorder=5,
                              bbox=dict(boxstyle="round,pad=0.16", fc="#101820", ec="none", alpha=0.75))
            labels.append(txt)

        # Trails only for stable nonzero IDs.
        for tid, hist in list(histories.items()):
            recent = [(x, y) for fi, x, y, cls in hist if frame_i - fi <= args.trail]
            if len(recent) >= 2:
                line, = ax.plot([p[0] for p in recent], [p[1] for p in recent],
                                color=CLASS_COLORS.get(hist[-1][3], OTHER_COLOR),
                                linewidth=1.5, alpha=0.65, zorder=2)
                trails.append(line)

        points.set_offsets(list(zip(xs, ys)) if xs else [[float("nan"), float("nan")]])
        points.set_color(colors if colors else [OTHER_COLOR])
        time_text.set_text(f'Time: {frame["time"]}\nSource frame: {frame["source_index"] + 1}/{len(raw_frames)}')
        counts = Counter(o["class"] for o in objects)
        count_text.set_text(f'Objects: {len(objects)}  |  ' + "  ".join(f"{k}: {v}" for k, v in counts.items()))
        return [points, time_text, count_text, *trails, *patches, *labels]

    interval = max(1, int(1000 / args.fps))
    ani = FuncAnimation(fig, update, frames=len(frames), interval=interval, blit=False,
                        repeat=True, cache_frame_data=False)
    # Keep animation alive and show actual dataset summary in console.
    print(f"Loaded {len(raw_frames)} source frames; displaying {len(frames)} frames.")
    print(f"Class observations: {dict(class_totals)}")
    print(f"Unique nonzero track IDs in selected frames: {len({o['id'] for f in frames for o in f['objects'] if o['id'] is not None})}")
    print("Close the plot window to stop. Use --step 2 for faster playback if needed.")
    plt.show()


if __name__ == "__main__":
    main()
