# Streamlit dashboard for checking the detected near-miss events by hand.
# It shows the events of both sensors, plays the overlay video at the event time,
# and saves each reviewer's decision in a small SQLite database (app/data/reviews.db).
# Run:  streamlit run nearMisses/app/dashboard.py
#
from contextlib import closing
from pathlib import Path
import sqlite3
import pandas as pd
import streamlit as st

# Paths: the review database, the event tables and the overlay videos
ROOT = Path(__file__).resolve().parents[2]
DB_PATH = ROOT / "nearMisses/app/data/reviews.db"

DATASETS = {
    "NewSense": ROOT / "nearMisses/outputs/nse/events.csv",
    "Ouster": ROOT / "nearMisses/outputs/ouster/events.csv",
}

VIDEOS = {
    "NewSense": ROOT / "nearMisses/videos/newsense_overlay_0734-0744.mp4",
    "Ouster": ROOT / "nearMisses/videos/ouster_overlay_0734-0744.mp4",
}

# The choices a reviewer can pick for an event
DECISIONS = [
    "Genuine near miss",
    "Not a genuine near miss",
    "Not visible from camera",
    "Insufficient evidence",
]

st.set_page_config(
    page_title="LiDAR Event Verification",
    page_icon="🚦",
    layout="wide",
)

# --------------------------------------------------
# Database
# --------------------------------------------------

# Open the database (create the reviews table the first time)
def connect_db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(DB_PATH)
    connection.execute("""
        CREATE TABLE IF NOT EXISTS reviews (
            event_id TEXT NOT NULL,
            sensor TEXT NOT NULL,
            decision TEXT NOT NULL,
            reviewer TEXT NOT NULL,
            notes TEXT,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
            PRIMARY KEY (event_id, sensor)
        )
    """)
    connection.commit()
    return connection


# Read all saved reviews as a table
def get_reviews():
    # closing() closes the connection; sqlite3's own context manager only commits.
    with closing(connect_db()) as connection:
        return pd.read_sql_query("SELECT * FROM reviews", connection)


# Save a review; if this event already has one, replace it
def save_review(event_id, sensor, decision, reviewer, notes):
    with closing(connect_db()) as connection:
        connection.execute("""
            INSERT INTO reviews
                (event_id, sensor, decision, reviewer, notes, updated_at)
            VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(event_id, sensor)
            DO UPDATE SET
                decision = excluded.decision,
                reviewer = excluded.reviewer,
                notes = excluded.notes,
                updated_at = CURRENT_TIMESTAMP
        """, (event_id, sensor, decision, reviewer, notes))
        connection.commit()


# --------------------------------------------------
# Load event data
# --------------------------------------------------

# Read the event CSV of each sensor into one table (cached, so it is read only once)
@st.cache_data
def load_data():
    frames = []

    for sensor, path in DATASETS.items():
        if not path.exists():
            raise FileNotFoundError(f"Missing event CSV: {path}")

        df = pd.read_csv(path)
        df["dashboard_sensor"] = sensor

        # Turn the near_miss column into real True/False values
        df["near_miss"] = (
            df["near_miss"].astype(str).str.strip().str.lower()
            .map({"true": True, "false": False})
        )

        frames.append(df)

    return pd.concat(frames, ignore_index=True)


# Load everything; show an error and stop if something is missing
try:
    data = load_data()
    reviews = get_reviews()
except Exception as error:
    st.error(f"Could not initialize dashboard: {error}")
    st.stop()

# Merge review status without changing source CSVs
if reviews.empty:
    data["review_decision"] = "Not reviewed"
    data["reviewer"] = ""
    data["review_notes"] = ""
else:
    review_columns = reviews[
        ["event_id", "sensor", "decision", "reviewer", "notes"]
    ].rename(columns={
        "sensor": "dashboard_sensor",
        "decision": "review_decision",
        "notes": "review_notes",
    })

    data = data.merge(
        review_columns,
        on=["event_id", "dashboard_sensor"],
        how="left",
    )

    data["review_decision"] = data["review_decision"].fillna("Not reviewed")
    data["reviewer"] = data["reviewer"].fillna("")
    data["review_notes"] = data["review_notes"].fillna("")

# --------------------------------------------------
# Header
# --------------------------------------------------

st.title("LiDAR Near-Miss Verification")
st.caption("Ouster BlueCity vs NewSense Engineering")

st.warning(
    "Detection results are algorithmic candidates, not confirmed near misses. "
    "Human video verification is required before drawing conclusions."
)

# --------------------------------------------------
# Overview
# --------------------------------------------------

st.header("1. Overview")

# Count events and reviews for the top of the page
total = len(data)
near_misses = int(data["near_miss"].sum())
interactions = int((~data["near_miss"]).sum())
reviewed = int((data["review_decision"] != "Not reviewed").sum())
pending = total - reviewed

c1, c2, c3, c4 = st.columns(4)
c1.metric("Detected events", total)
c2.metric("Detected near misses", near_misses)
c3.metric("Interactions", interactions)
c4.metric("Reviewed events", f"{reviewed}/{total}")

st.progress(reviewed / total if total else 0)

# Events per sensor
summary = (
    data.groupby("dashboard_sensor")
    .agg(
        Total_events=("event_id", "count"),
        Detected_near_misses=("near_miss", "sum"),
    )
    .reset_index()
)
summary["Interactions"] = (
    summary["Total_events"] - summary["Detected_near_misses"]
)
summary = summary.rename(columns={"dashboard_sensor": "Sensor"})

st.dataframe(summary, width="stretch", hide_index=True)

# Review decision summary
st.subheader("Review progress")

# Count only reviews that match an event in the loaded CSVs, so saved reviews of
# events that are no longer in the data (e.g. after a re-run) are not counted.
if reviewed == 0:
    st.info("No events have been manually reviewed yet.")
else:
    decision_counts = (
        data.loc[data["review_decision"] != "Not reviewed", "review_decision"]
        .value_counts()
        .rename_axis("Decision")
        .reset_index(name="Events")
    )
    st.dataframe(decision_counts, width="stretch", hide_index=True)

# Reviews that belong to events no longer in the data
stale_reviews = len(reviews) - reviewed
if stale_reviews > 0:
    st.caption(
        f"{stale_reviews} saved review(s) refer to events that are not in the "
        "current event data; they are kept in Review Records but not counted here."
    )

# --------------------------------------------------
# Filters
# --------------------------------------------------

# Sidebar filters
st.sidebar.header("Event Filters")

sensors = st.sidebar.multiselect(
    "Sensor",
    list(DATASETS),
    default=list(DATASETS),
)

event_types = st.sidebar.multiselect(
    "Detected event type",
    ["Near miss", "Interaction"],
    default=["Near miss", "Interaction"],
)

severities = sorted(data["severity"].dropna().astype(str).unique())
selected_severities = st.sidebar.multiselect(
    "Severity", severities, default=severities
)

classes = sorted(
    set(data["class_vru"].dropna().astype(str))
    | set(data["class_vehicle"].dropna().astype(str))
)
selected_classes = st.sidebar.multiselect(
    "Participant classes", classes, default=classes
)

review_statuses = ["Not reviewed"] + DECISIONS
selected_statuses = st.sidebar.multiselect(
    "Verification status",
    review_statuses,
    default=review_statuses,
)

# Apply the filters
filtered = data[
    data["dashboard_sensor"].isin(sensors)
    & data["severity"].astype(str).isin(selected_severities)
    & data["review_decision"].isin(selected_statuses)
].copy()

# Event type filter: near miss = True, interaction = False
types = []
if "Near miss" in event_types:
    types.append(True)
if "Interaction" in event_types:
    types.append(False)

filtered = filtered[filtered["near_miss"].isin(types)]

# Keep events where the VRU or the vehicle has one of the chosen classes
if selected_classes:
    filtered = filtered[
        filtered["class_vru"].astype(str).isin(selected_classes)
        | filtered["class_vehicle"].astype(str).isin(selected_classes)
    ]
else:
    filtered = filtered.iloc[0:0]

# --------------------------------------------------
# Event explorer
# --------------------------------------------------

st.divider()
st.header("2. Event Explorer")
st.caption(f"{len(filtered)} events match the current filters.")

# Main columns shown in the event table
table_columns = [
    "event_id",
    "dashboard_sensor",
    "severity",
    "near_miss",
    "pair_type",
    "worst_time",
    "ttc_min_s",
    "pet_s",
    "overlap_now",
    "review_decision",
]

st.dataframe(
    filtered[table_columns],
    width="stretch",
    hide_index=True,
)

# --------------------------------------------------
# Event details and review
# --------------------------------------------------

st.divider()
st.header("3. Event Verification")

if filtered.empty:
    st.info("No events match the selected filters.")
    st.stop()

# Let the user pick one event from the filtered list
event_options = {
    f"{row.event_id} | {row.dashboard_sensor} | {row.pair_type}":
        (row.event_id, row.dashboard_sensor)
    for row in filtered.itertuples()
}

selected_label = st.selectbox("Select event", list(event_options))
event_id, sensor = event_options[selected_label]

# The full row of the chosen event
event = data[
    (data["event_id"].astype(str) == str(event_id))
    & (data["dashboard_sensor"] == sensor)
].iloc[0]

st.subheader(f"{event_id} | {sensor}")

# Event type, severity and the two road users
a, b, c = st.columns(3)
a.metric(
    "Detected event type",
    "Near miss" if event["near_miss"] else "Interaction",
)
b.metric("Severity", str(event["severity"]))
c.metric("Participant pair", str(event["pair_type"]))

# --------------------------------------------------
# Measurements
# --------------------------------------------------

st.subheader("Event measurements")

# TTC, PET, distances and times of the event
measurement_fields = [
    "worst_time",
    "start_time",
    "end_time",
    "ttc_min_s",
    "pet_s",
    "min_centre_dist_m",
    "rel_speed_ms",
    "angle_deg",
    "overlap_now",
    "worst_s_from_window_start",
]

measurements = pd.DataFrame({
    "Measurement": measurement_fields,
    "Value": [str(event.get(field)) for field in measurement_fields],
})

st.dataframe(measurements, width="stretch", hide_index=True)

st.subheader("Participants and tracks")

# Track info of the VRU and the vehicle
participant_fields = [
    "class_vru",
    "track_vru",
    "track_vru_duration_s",
    "track_vru_n_obs",
    "class_vehicle",
    "track_vehicle",
    "track_vehicle_duration_s",
    "track_vehicle_n_obs",
]

participants = pd.DataFrame({
    "Field": participant_fields,
    "Value": [str(event.get(field)) for field in participant_fields],
})

st.dataframe(participants, width="stretch", hide_index=True)

# --------------------------------------------------
# Video verification
# --------------------------------------------------

st.subheader("Video evidence")

# Camera clock times, to find the event in the original camera videos
st.write(
    f"AngleView1 camera time: {event.get('camera_clock_AngleView1')}"
)
st.write(
    f"AngleView2 camera time: {event.get('camera_clock_AngleView2')}"
)

video_path = VIDEOS[sensor]

# Start the overlay video at the event time (rounded down to a whole second)
if video_path.exists():
    offset = event.get("worst_s_from_window_start")

    if pd.notna(offset):
        st.caption(
            f"Overlay position: {float(offset):.2f} seconds "
            f"from the beginning of the recording."
        )

        st.video(str(video_path), start_time=max(0, int(float(offset))))
    else:
        st.warning("No valid overlay timestamp is available for this event.")
else:
    st.info(
        f"The synchronized {sensor} overlay is not on the server yet. "
        f"Expected location: {video_path.relative_to(ROOT)}"
    )

# --------------------------------------------------
# Manual review form
# --------------------------------------------------

st.subheader("Manual verification decision")

# A message set before st.rerun() is lost with the old page, so it is kept in
# session state and shown once on the next run.
saved_message = st.session_state.pop("review_saved_message", None)
if saved_message:
    st.success(saved_message)

# Values already saved for this event (if any)
current_decision = event["review_decision"]
current_reviewer = event["reviewer"]
current_notes = event["review_notes"]

# Review form: decision, reviewer name and notes
with st.form("event_review_form"):
    decision_options = ["Select a decision..."] + DECISIONS

    decision_index = (
        decision_options.index(current_decision)
        if current_decision in decision_options else 0
    )

    decision = st.selectbox(
        "Review result",
        decision_options,
        index=decision_index,
    )

    reviewer = st.text_input(
        "Reviewer name",
        value=current_reviewer,
    )

    notes = st.text_area(
        "Review notes",
        value=current_notes,
        placeholder="Describe what is visible, uncertainty, occlusion, or other evidence...",
        height=120,
    )

    submitted = st.form_submit_button(
        "Save verification",
        type="primary",
    )

    # Check the form, then save and reload the page
    if submitted:
        if decision == "Select a decision...":
            st.error("Please select a verification decision.")
        elif not reviewer.strip():
            st.error("Please enter the reviewer name.")
        else:
            save_review(
                str(event_id),
                sensor,
                decision,
                reviewer.strip(),
                notes.strip(),
            )
            st.session_state["review_saved_message"] = (
                f"Review saved for {event_id} | {sensor}."
            )
            st.rerun()

# --------------------------------------------------
# Review records
# --------------------------------------------------

st.divider()
st.header("4. Review Records")

# Table of all saved reviews, with a CSV download
updated_reviews = get_reviews()

if updated_reviews.empty:
    st.info("No saved review records yet.")
else:
    st.dataframe(
        updated_reviews.sort_values("updated_at", ascending=False),
        width="stretch",
        hide_index=True,
    )

    csv = updated_reviews.to_csv(index=False).encode("utf-8")
    st.download_button(
        "Export review records as CSV",
        data=csv,
        file_name="near_miss_review_records.csv",
        mime="text/csv",
    )

st.divider()
st.caption(
    "Near-Miss Research Dashboard | Baseline event data | "
    "Human verification required"
)
