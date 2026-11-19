import gzip
import json
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path

import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation, PillowWriter
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle


# --------------------------------------------------
# Configuration
# --------------------------------------------------
DATA_FILE = Path(
    r"E:\Object_list_THA\object_list+occupations.log.2026-10-29_06-45-00.000.gz"
)
OUTPUT_DIR = Path("output") / "new_dataset_analysis"
OUTPUT_FILE = OUTPUT_DIR / "peak_traffic_animation.gif"

START_UTC = datetime(2026, 10, 29, 6, 40, 30, tzinfo=timezone.utc)
END_UTC = datetime(2026, 10, 29, 6, 41, 30, tzinfo=timezone.utc)

FRAME_STEP = 2
TRAIL_LENGTH = 6
FPS = 7

CLASS_COLORS = {
    "VEHICLE": "royalblue",
    "PERSON": "darkorange",
    "BICYCLE": "limegreen",
    "LARGE_VEHICLE": "purple",
    "UNKNOWN": "grey",
}

CLASS_LABELS = {
    "VEHICLE": "Vehicle",
    "PERSON": "Pedestrian/person",
    "BICYCLE": "Bicycle",
    "LARGE_VEHICLE": "Large vehicle",
    "UNKNOWN": "Unknown",
}

# Used only when the dataset does not provide usable dimensions.
# These are visual estimates, not measured object sizes.
FALLBACK_DIMENSIONS = {
    "VEHICLE": (4.2, 1.8),
    "PERSON": (0.7, 0.7),
    "BICYCLE": (1.8, 0.7),
    "LARGE_VEHICLE": (9.0, 2.5),
    "UNKNOWN": (1.0, 1.0),
}

MIN_BOX_SIZE = 0.25
MAX_BOX_SIZE = 25.0


def get_number(mapping, keys):
    """Return the first usable numeric value from a dictionary."""
    if not isinstance(mapping, dict):
        return None

    for key in keys:
        try:
            value = float(mapping[key])
            if value == value and abs(value) != float("inf"):
                return value
        except (KeyError, TypeError, ValueError):
            continue

    return None


def get_dimensions(obj, classification):
    """Get object dimensions, falling back to estimates when missing."""
    dimensions = obj.get("dimensions") or {}

    width = get_number(dimensions, ("x", "length"))
    height = get_number(dimensions, ("y", "width"))

    fallback_width, fallback_height = FALLBACK_DIMENSIONS.get(
        classification, FALLBACK_DIMENSIONS["UNKNOWN"]
    )

    if width is None or width <= 0:
        width = fallback_width
    if height is None or height <= 0:
        height = fallback_height

    width = min(max(width, MIN_BOX_SIZE), MAX_BOX_SIZE)
    height = min(max(height, MIN_BOX_SIZE), MAX_BOX_SIZE)
    return width, height


# --------------------------------------------------
# Read the selected time window
# --------------------------------------------------
if not DATA_FILE.exists():
    raise FileNotFoundError(f"Dataset not found: {DATA_FILE}")

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

start_us = int(START_UTC.timestamp() * 1_000_000)
end_us = int(END_UTC.timestamp() * 1_000_000)

frames = []
total_records = 0

print("Reading the selected dataset file...")

with gzip.open(DATA_FILE, "rt", encoding="utf-8") as file:
    for line in file:
        if not line.strip():
            continue

        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue

        total_records += 1
        timestamp = record.get("timestamp")

        try:
            timestamp = int(timestamp)
        except (TypeError, ValueError):
            continue

        if not start_us <= timestamp <= end_us:
            continue

        timestamp_dt = datetime.fromtimestamp(
            timestamp / 1_000_000,
            tz=timezone.utc,
        )

        current_objects = []

        for obj in record.get("objects", []):
            if not isinstance(obj, dict):
                continue

            position = obj.get("position") or {}

            try:
                x = float(position["x"])
                y = float(position["y"])
            except (KeyError, TypeError, ValueError):
                continue

            classification = str(
                obj.get("classification") or "UNKNOWN"
            ).upper()

            if classification not in CLASS_COLORS:
                classification = "UNKNOWN"

            object_id = str(obj.get("uuid") or obj.get("id") or "unknown")
            width, height = get_dimensions(obj, classification)

            current_objects.append({
                "id": object_id,
                "x": x,
                "y": y,
                "width": width,
                "height": height,
                "classification": classification,
            })

        frames.append({
            "timestamp": timestamp_dt,
            "objects": current_objects,
        })

print(f"Records inspected: {total_records:,}")
print(f"Frames in selected window: {len(frames):,}")

if not frames:
    raise RuntimeError("No frames found in the selected time window.")

frames.sort(key=lambda frame: frame["timestamp"])
frames = frames[::FRAME_STEP]

if len(frames) < 2:
    raise RuntimeError("Not enough frames to create an animation.")

# --------------------------------------------------
# Establish fixed plot limits
# --------------------------------------------------
all_x = [
    obj["x"]
    for frame in frames
    for obj in frame["objects"]
]
all_y = [
    obj["y"]
    for frame in frames
    for obj in frame["objects"]
]

if not all_x:
    raise RuntimeError("No objects with valid coordinates were found.")

margin = 5
x_limits = (min(all_x) - margin, max(all_x) + margin)
y_limits = (min(all_y) - margin, max(all_y) + margin)

# --------------------------------------------------
# Create the animation
# --------------------------------------------------
plt.rcParams["font.size"] = 9

fig, ax = plt.subplots(figsize=(14, 10))
fig.subplots_adjust(right=0.82, top=0.90, bottom=0.10)

ax.set_xlim(*x_limits)
ax.set_ylim(*y_limits)
ax.set_aspect("equal", adjustable="box")
ax.set_xlabel("X position (dataset coordinates)")
ax.set_ylabel("Y position (dataset coordinates)")
ax.set_title("Intersection Traffic — Pedestrians and Cyclists", pad=16)
ax.grid(True, alpha=0.2)

class_order = [
    "VEHICLE",
    "PERSON",
    "BICYCLE",
    "LARGE_VEHICLE",
    "UNKNOWN",
]

legend_handles = [
    Line2D(
        [0], [0],
        color=CLASS_COLORS[name],
        linewidth=2,
        label=CLASS_LABELS[name],
    )
    for name in class_order
]
ax.legend(
    handles=legend_handles,
    title="Object classification",
    loc="upper left",
    bbox_to_anchor=(1.01, 1.0),
    borderaxespad=0,
)

timestamp_text = ax.text(
    0.02, 0.98, "",
    transform=ax.transAxes,
    va="top",
    ha="left",
    bbox={"boxstyle": "round,pad=0.4", "facecolor": "white", "alpha": 0.9},
)
count_text = ax.text(
    0.02, 0.87, "",
    transform=ax.transAxes,
    va="top",
    ha="left",
    bbox={"boxstyle": "round,pad=0.4", "facecolor": "white", "alpha": 0.9},
)

# Create a reusable artist for each object ID.
boxes = {}
labels = {}
trails = defaultdict(lambda: deque(maxlen=TRAIL_LENGTH))
trail_lines = {}

# Draw boxes around people and bicycles; other categories remain markers.
for frame in frames:
    for obj in frame["objects"]:
        object_id = obj["id"]
        if object_id in boxes:
            continue

        classification = obj["classification"]
        color = CLASS_COLORS[classification]

        if classification in ("PERSON", "BICYCLE"):
            box = Rectangle(
                (obj["x"] - obj["width"] / 2,
                 obj["y"] - obj["height"] / 2),
                obj["width"],
                obj["height"],
                fill=False,
                edgecolor=color,
                linewidth=1.5,
                zorder=3,
            )
            ax.add_patch(box)
            boxes[object_id] = box

            label = ax.text(
                obj["x"],
                obj["y"] + obj["height"] / 2,
                "",
                fontsize=5.5,
                color=color,
                ha="center",
                va="bottom",
                bbox={
                    "boxstyle": "round,pad=0.15",
                    "facecolor": "white",
                    "edgecolor": color,
                    "linewidth": 0.5,
                    "alpha": 0.92,
                },
                zorder=5,
                clip_on=True,
            )
            labels[object_id] = label
        else:
            boxes[object_id] = None
            labels[object_id] = None

        if TRAIL_LENGTH > 1:
            line, = ax.plot(
                [], [],
                color=color,
                linewidth=0.8,
                alpha=0.35,
                zorder=1,
            )
            trail_lines[object_id] = line

# Create the other class markers once, then update their positions.
scatter_plots = {}
for classification in ("VEHICLE", "LARGE_VEHICLE", "UNKNOWN"):
    scatter_plots[classification] = ax.scatter(
        [], [],
        s=32 if classification != "UNKNOWN" else 18,
        c=CLASS_COLORS[classification],
        alpha=0.85,
        edgecolors="white",
        linewidths=0.35,
        zorder=2,
    )


def update(frame_index):
    frame = frames[frame_index]
    objects = frame["objects"]

    visible_ids = set()
    counts = defaultdict(int)
    grouped = defaultdict(lambda: ([], []))

    for obj in objects:
        object_id = obj["id"]
        classification = obj["classification"]
        color = CLASS_COLORS[classification]

        visible_ids.add(object_id)
        counts[classification] += 1

        grouped[classification][0].append(obj["x"])
        grouped[classification][1].append(obj["y"])

        trails[object_id].append((obj["x"], obj["y"]))

        box = boxes[object_id]
        label = labels[object_id]

        if box is not None:
            box.set_xy((
                obj["x"] - obj["width"] / 2,
                obj["y"] - obj["height"] / 2,
            ))
            box.set_width(obj["width"])
            box.set_height(obj["height"])

            label.set_position((
                obj["x"],
                obj["y"] + obj["height"] / 2,
            ))
            label.set_text(
                f"{CLASS_LABELS[classification]} | ID {object_id[:8]}"
            )

        if object_id in trail_lines:
            history = list(trails[object_id])
            trail_lines[object_id].set_data(
                [point[0] for point in history],
                [point[1] for point in history],
            )
            trail_lines[object_id].set_color(color)
            trail_lines[object_id].set_visible(len(history) >= 2)

    # Hide absent objects so old labels do not remain on screen.
    for object_id, box in boxes.items():
        visible = object_id in visible_ids
        if box is not None:
            box.set_visible(visible)
            labels[object_id].set_visible(visible)
        if object_id in trail_lines and not visible:
            trail_lines[object_id].set_visible(False)

    for classification, scatter in scatter_plots.items():
        xs, ys = grouped[classification]
        points = list(zip(xs, ys)) if xs else []
        scatter.set_offsets(
            points if points else [[float("nan"), float("nan")]]
        )

    timestamp_text.set_text(
        "Time: " + frame["timestamp"].strftime("%H:%M:%S UTC")
    )
    count_text.set_text(
        f"Objects in frame: {len(objects)}\n"
        f"Vehicles: {counts['VEHICLE']}\n"
        f"Pedestrians: {counts['PERSON']}\n"
        f"Bicycles: {counts['BICYCLE']}\n"
        f"Large vehicles: {counts['LARGE_VEHICLE']}\n"
        f"Unknown: {counts['UNKNOWN']}"
    )

    return [
        timestamp_text,
        count_text,
        *labels.values(),
        *[box for box in boxes.values() if box is not None],
        *trail_lines.values(),
        *scatter_plots.values(),
    ]


animation = FuncAnimation(
    fig,
    update,
    frames=len(frames),
    interval=1000 / FPS,
    blit=False,
    repeat=False,
    cache_frame_data=False,
)

print(f"Animation frames after sampling: {len(frames):,}")
print("Rendering updated GIF. Please wait...")

animation.save(
    OUTPUT_FILE,
    writer=PillowWriter(fps=FPS),
    dpi=80,
)

plt.close(fig)

print("\nAnimation created successfully.")
print(f"Output: {OUTPUT_FILE.resolve()}")
print(f"Size: {OUTPUT_FILE.stat().st_size / (1024 * 1024):.2f} MB")
