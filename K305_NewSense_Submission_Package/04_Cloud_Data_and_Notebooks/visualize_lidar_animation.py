"""
Animate LiDAR object-list JSON data as a top-down traffic scene.

Default input:
E:\\k305_object_list_2026-10-14_aggregation_5min\\k305_object_list_2026-10-14_00-00_to_00-04.json

Run from the project root:
    .\\.venv\\Scripts\\python.exe .\\visualize_lidar_animation.py

Optional:
    .\\.venv\\Scripts\\python.exe .\\visualize_lidar_animation.py --input "E:\\path\\to\\file.json"
    .\\.venv\\Scripts\\python.exe .\\visualize_lidar_animation.py --step 5 --trail 20

This is a reconstructed top-down view of LiDAR object positions, not camera footage.
"""

import argparse
import json
import math
from collections import defaultdict, deque
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation
from matplotlib.patches import Polygon
from matplotlib.widgets import Button


DEFAULT_INPUT = Path(
    r"E:\k305_object_list_2026-10-14_aggregation_5min"
    r"\k305_object_list_2026-10-14_00-00_to_00-04.json"
)

CLASS_COLORS = {
    "Pedestrian": "#e63946",
    "Cyclist": "#2a9d8f",
    "Car": "#457b9d",
    "Bus": "#f4a261",
    "Truck": "#9b5de5",
    "Van": "#f6bd60",
    "Motorcycle": "#e76f51",
}


def extract_frames(payload):
    """Support common JSON layouts without assuming a single root key."""
    if isinstance(payload, list):
        frames = payload
    elif isinstance(payload, dict):
        frames = None
        for key in ("frames", "data", "messages", "object_list", "results"):
            if isinstance(payload.get(key), list):
                frames = payload[key]
                break
        if frames is None and "objects" in payload:
            frames = [payload]
        if frames is None:
            # If there is a single wrapper level, find a list of frame-like dicts.
            frames = next(
                (
                    value for value in payload.values()
                    if isinstance(value, list)
                    and value
                    and isinstance(value[0], dict)
                    and ("objects" in value[0] or "frame_timestamp" in value[0])
                ),
                None,
            )
        if frames is None:
            raise ValueError(
                "Could not find a list of frames in the JSON. "
                f"Top-level keys: {list(payload.keys())[:30]}"
            )
    else:
        raise ValueError(f"Unsupported JSON root type: {type(payload).__name__}")

    # Some datasets wrap the frame list in a single object.
    if len(frames) == 1 and isinstance(frames[0], dict):
        nested = frames[0].get("frames")
        if isinstance(nested, list):
            frames = nested

    valid = [frame for frame in frames if isinstance(frame, dict) and isinstance(frame.get("objects"), list)]
    if not valid:
        raise ValueError(
            "JSON was read, but no frames with an 'objects' list were found. "
            "Please share the first 1-2 lines of the JSON file (not the full file)."
        )
    return valid


def read_timestamp(frame, fallback_index):
    local = frame.get("timestamp_local")
    if local:
        return str(local)
    stamp = frame.get("frame_timestamp", {})
    if isinstance(stamp, dict):
        sec = stamp.get("seconds")
        ns = stamp.get("nanosec", 0)
        if sec is not None:
            return f"{sec}.{int(ns):09d}"
    return f"frame {fallback_index}"


def get_position(obj):
    box = obj.get("bounding_box") or obj.get("bbox") or {}
    pos = box.get("position") or obj.get("position") or {}
    scale = box.get("scale") or obj.get("scale") or {}
    velocity = obj.get("velocity") or {}
    try:
        x = float(pos["x"])
        y = float(pos["y"])
    except (KeyError, TypeError, ValueError):
        return None

    def number(value, default):
        try:
            return float(value)
        except (TypeError, ValueError):
            return default

    return {
        "x": x,
        "y": y,
        "yaw": number(box.get("yaw", obj.get("yaw", 0.0)), 0.0),
        "length": max(0.25, number(scale.get("x", 1.0), 1.0)),
        "width": max(0.25, number(scale.get("y", 1.0), 1.0)),
        "vx": number(velocity.get("x", 0.0), 0.0),
        "vy": number(velocity.get("y", 0.0), 0.0),
    }


def rectangle_corners(x, y, length, width, yaw):
    """Build a rotated footprint polygon in the dataset's x/y coordinate plane."""
    local = [
        (-length / 2, -width / 2),
        ( length / 2, -width / 2),
        ( length / 2,  width / 2),
        (-length / 2,  width / 2),
    ]
    c, s = math.cos(yaw), math.sin(yaw)
    return [
        (x + px * c - py * s, y + px * s + py * c)
        for px, py in local
    ]


def main():
    parser = argparse.ArgumentParser(description="Animate LiDAR traffic-object tracks.")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT, help="Input JSON file.")
    parser.add_argument("--step", type=int, default=5, help="Show every Nth frame (default: 5).")
    parser.add_argument("--trail", type=int, default=25, help="Number of previous displayed positions to show.")
    parser.add_argument("--max-frames", type=int, default=600, help="Maximum displayed frames (default: 600).")
    parser.add_argument("--all-classes", action="store_true", help="Show all detected object classes.")
    args = parser.parse_args()

    if not args.input.exists():
        raise FileNotFoundError(f"Input JSON not found: {args.input}")

    print(f"Loading {args.input} ...")
    with args.input.open("r", encoding="utf-8-sig") as file:
        payload = json.load(file)

    frames = extract_frames(payload)
    step = max(1, args.step)
    frames = frames[::step]
    if args.max_frames > 0:
        frames = frames[:args.max_frames]
    if not frames:
        raise ValueError("No frames selected for playback.")

    # Determine a stable plot extent from sampled object coordinates.
    all_points = []
    class_counts = defaultdict(int)
    ids_seen = set()
    for frame in frames:
        for obj in frame["objects"]:
            info = get_position(obj)
            if info is None:
                continue
            class_name = str(obj.get("class_name", obj.get("class", "Unknown")))
            if not args.all_classes and class_name not in CLASS_COLORS:
                continue
            all_points.append((info["x"], info["y"]))
            class_counts[class_name] += 1
            ids_seen.add((class_name, obj.get("track_id", "?")))

    if not all_points:
        raise ValueError("No usable object positions found in the selected frames.")

    xs = [p[0] for p in all_points]
    ys = [p[1] for p in all_points]
    x_pad = max(8.0, (max(xs) - min(xs)) * 0.08)
    y_pad = max(8.0, (max(ys) - min(ys)) * 0.08)
    x_limits = (min(xs) - x_pad, max(xs) + x_pad)
    y_limits = (min(ys) - y_pad, max(ys) + y_pad)

    fig, ax = plt.subplots(figsize=(13, 8))
    plt.subplots_adjust(bottom=0.16, right=0.82)
    fig.patch.set_facecolor("#101820")
    ax.set_facecolor("#18232d")
    ax.set_xlim(*x_limits)
    ax.set_ylim(*y_limits)
    ax.set_aspect("equal", adjustable="box")
    ax.set_xlabel("X position (dataset coordinates, metres assumed)", color="white")
    ax.set_ylabel("Y position (dataset coordinates, metres assumed)", color="white")
    ax.tick_params(colors="white")
    ax.grid(True, color="#52616b", alpha=0.35)
    ax.set_title("K305 LiDAR object tracking — top-down reconstruction", color="white", fontsize=14, pad=14)
    for spine in ax.spines.values():
        spine.set_color("#82909b")

    legend_handles = []
    for class_name, color in CLASS_COLORS.items():
        if args.all_classes or class_counts.get(class_name, 0):
            legend_handles.append(
                plt.Line2D([0], [0], marker="s", linestyle="", markersize=8,
                           markerfacecolor=color, markeredgecolor="white", label=class_name)
            )
    legend = ax.legend(handles=legend_handles, loc="upper left", bbox_to_anchor=(1.01, 1.0),
                       frameon=True, facecolor="#18232d", edgecolor="#52616b")
    for text_item in legend.get_texts():
        text_item.set_color("white")

    status = fig.text(0.02, 0.055, "", color="white", fontsize=10)
    instructions = fig.text(
        0.02, 0.02,
        "Space: pause/resume   |   Close window to stop   |   Each displayed step skips source frames",
        color="#c9d6df", fontsize=9,
    )

    history = defaultdict(lambda: deque(maxlen=max(1, args.trail)))
    patches = []
    labels = []
    trails = []
    paused = {"value": False}
    current_index = {"value": 0}

    def clear_artists():
        for artist in patches + labels + trails:
            try:
                artist.remove()
            except ValueError:
                pass
        patches.clear()
        labels.clear()
        trails.clear()

    def draw_frame(index):
        clear_artists()
        frame = frames[index]
        current_index["value"] = index
        visible = 0
        class_now = defaultdict(int)

        for obj in frame["objects"]:
            class_name = str(obj.get("class_name", obj.get("class", "Unknown")))
            if not args.all_classes and class_name not in CLASS_COLORS:
                continue
            info = get_position(obj)
            if info is None:
                continue

            track_id = obj.get("track_id", "?")
            # Track ID 0 may be a valid ID in the source, but it may also mean
            # "unassigned" in some tracking systems. Display it exactly as supplied.
            key = (class_name, str(track_id))
            history[key].append((info["x"], info["y"]))
            color = CLASS_COLORS.get(class_name, "#cccccc")
            corners = rectangle_corners(
                info["x"], info["y"], info["length"], info["width"], info["yaw"]
            )
            patch = Polygon(corners, closed=True, facecolor=color, edgecolor="white",
                            linewidth=0.8, alpha=0.8)
            ax.add_patch(patch)
            patches.append(patch)

            speed = math.hypot(info["vx"], info["vy"])
            label = ax.text(
                info["x"], info["y"] + info["width"] / 2 + 0.25,
                f"{class_name} #{track_id}",
                color="white", fontsize=7, weight="bold",
                ha="center", va="bottom",
                bbox=dict(boxstyle="round,pad=0.15", facecolor="#101820",
                          edgecolor=color, alpha=0.9),
            )
            labels.append(label)

            points = list(history[key])
            if len(points) > 1:
                line, = ax.plot([p[0] for p in points], [p[1] for p in points],
                                color=color, linewidth=1.5, alpha=0.65)
                trails.append(line)

            visible += 1
            class_now[class_name] += 1

        timestamp = read_timestamp(frame, index * step)
        summary = ", ".join(f"{name}: {count}" for name, count in sorted(class_now.items()))
        status.set_text(
            f"Frame {index + 1}/{len(frames)}  |  {timestamp}  |  Visible objects: {visible}"
            + (f"  |  {summary}" if summary else "")
        )
        fig.canvas.draw_idle()

    def on_key(event):
        if event.key == " ":
            paused["value"] = not paused["value"]

    fig.canvas.mpl_connect("key_press_event", on_key)

    def update(_):
        if paused["value"]:
            return patches + labels + trails + [status]
        idx = current_index["value"] + 1
        if idx >= len(frames):
            idx = 0
            history.clear()
        draw_frame(idx)
        return patches + labels + trails + [status]

    draw_frame(0)
    animation = FuncAnimation(fig, update, interval=100, blit=False, cache_frame_data=False)
    # Keep a live reference to avoid garbage collection stopping the animation.
    fig._lidar_animation = animation
    print(f"Frames available in playback: {len(frames)}")
    print(f"Object classes in selected frames: {dict(sorted(class_counts.items()))}")
    print("Opening animation window. Press Space to pause/resume.")
    plt.show()


if __name__ == "__main__":
    main()
