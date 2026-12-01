"""Near-miss analysis (VRU vs motor vehicle) inside the marked zone, for ONE sensor at a time.

Run (Python env: /home/arman/Projects/Data29OctVRU/.venv/bin/python):
    python run_near_miss.py --sensor ouster
    python run_near_miss.py --sensor nse
    python run_near_miss.py --config ../configs/my_new_data.toml --start 2026-10-29T08:00:00+01:00 --end ...

Writes to ../outputs/<sensor name>/:
    events.csv               one row per event (near misses AND milder PET "interactions"; see column near_miss)
    summary_by_pair.csv      counts per pair type and severity
    summary_per_minute.csv   counts per minute, with the seconds of data in each minute
    run_info.json            config, files, data coverage, totals
    map.png, timeline.png    where and when
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import nearmiss_lib as nm  # noqa: E402

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parent

# chart style: categorical slots 1-3 of the reference palette (validated for scatter, all pairs)
VRU_COLORS = {"Pedestrian": "#257de0", "Cyclist": "#f47230", "Motorcycle": "#00b894"}
OTHER_COLOR = "#666666"
TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#bdbdbd", "axes.labelcolor": TEXT2,
                     "xtick.color": TEXT2, "ytick.color": TEXT2, "axes.titlecolor": TEXT,
                     "axes.spines.top": False, "axes.spines.right": False})


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sensor", help="name of a config in ../configs (e.g. ouster, nse)")
    ap.add_argument("--config", help="path to a sensor config (instead of --sensor)")
    ap.add_argument("--analysis", default=str(PROJECT / "configs" / "analysis.toml"))
    ap.add_argument("--start", help="override window_start (ISO time with offset)")
    ap.add_argument("--end", help="override window_end")
    ap.add_argument("--out", help="output folder (default ../outputs/<name>)")
    a = ap.parse_args()
    if not (a.sensor or a.config):
        ap.error("give --sensor or --config")
    cfg_path = Path(a.config) if a.config else PROJECT / "configs" / f"{a.sensor}.toml"
    cfg = nm.load_config(cfg_path, a.analysis)
    if a.start:
        cfg["window_start"] = a.start
    if a.end:
        cfg["window_end"] = a.end
    out = Path(a.out) if a.out else PROJECT / "outputs" / cfg["name"]
    out.mkdir(parents=True, exist_ok=True)
    run(cfg, out, cfg_path)


def run(cfg: dict, out: Path, cfg_path: Path):
    t_start = time.time()
    th = cfg["thresholds"]
    t0, t1 = nm.parse_time_ns(cfg["window_start"]), nm.parse_time_ns(cfg["window_end"])
    zone = nm.Zone(cfg["zone"]["polygon"], cfg["zone"]["buffer_m"])
    tf = nm.Transform(cfg["transform"]["rotation_deg"], cfg["transform"]["shift"])

    files = nm.expand_files(cfg["files"])
    print(f"[{cfg['name']}] loading {len(files)} file(s)")
    raw, frame_ns = nm.load_object_list(files, t0, t1)
    cov = nm.coverage(frame_ns, t0, t1)
    det = nm.prepare(raw, cfg, zone, tf)
    print(f"[{cfg['name']}] {len(raw):,} observations in window; {len(det):,} VRU/vehicle observations "
          f"in zone + {zone.buffer_m:g} m ({det.track.nunique()} tracks)")

    rows = nm.ttc_rows(det, th)
    te = nm.ttc_events(rows, th)
    pe = nm.pet_events(det, zone, th)
    ev = nm.combine(det, te, pe, zone, tf, th, cfg)
    print(f"[{cfg['name']}] TTC frames {len(rows):,}, TTC events {len(te):,} (before zone check), "
          f"PET crossings {len(pe):,} -> {len(ev):,} events")

    ev.to_csv(out / "events.csv", index=False, float_format="%.3f")
    by_pair = summary_by_pair(ev)
    by_pair.to_csv(out / "summary_by_pair.csv", index=False)
    per_min = summary_per_minute(ev, frame_ns, t0, t1, cfg)
    per_min.to_csv(out / "summary_per_minute.csv", index=False)
    plot_map(ev, det, zone, tf, cfg, out / "map.png")
    plot_timeline(ev, cov, t0, t1, cfg, out / "timeline.png")

    nm_mask = ev.near_miss if len(ev) else pd.Series(dtype=bool)
    info = {
        "sensor": cfg.get("label", cfg["name"]), "config": str(cfg_path),
        "window": [cfg["window_start"], cfg["window_end"]], "files": files,
        "coverage": {k: v for k, v in cov.items() if k != "gaps_over_1s"} |
                    {"gaps_over_1s": [[nm.fmt_time(a_, nm.window_tz(cfg)), nm.fmt_time(b_, nm.window_tz(cfg))]
                                      for a_, b_ in cov.get("gaps_over_1s", [])]},
        "zone": cfg["zone"], "thresholds": th, "roles": cfg["roles"],
        "totals": {
            "events": int(len(ev)),
            "near_misses_vru": int((nm_mask & (ev.group == "VRU vs vehicle")).sum()) if len(ev) else 0,
            "near_misses_separate": int((nm_mask & (ev.group != "VRU vs vehicle")).sum()) if len(ev) else 0,
            "interactions": int((~nm_mask).sum()) if len(ev) else 0,
        },
        "runtime_s": round(time.time() - t_start, 1),
        "note": "Version 1: no plausibility filters. Duplicate boxes, ghost tracks and noisy velocities "
                "all produce events.",
    }
    (out / "run_info.json").write_text(json.dumps(info, indent=2, default=str))
    print_summary(info, by_pair, out)


# =============================================================================== tables


def summary_by_pair(ev: pd.DataFrame) -> pd.DataFrame:
    cols = ["serious", "conflict", "interaction"]
    if ev.empty:
        return pd.DataFrame(columns=["group", "pair_type", *cols, "near_misses", "all_events"])
    t = ev.pivot_table(index=["group", "pair_type"], columns="severity", values="event_id", aggfunc="count",
                       fill_value=0).reindex(columns=cols, fill_value=0).reset_index()
    t["near_misses"] = t.serious + t.conflict
    t["all_events"] = t.near_misses + t.interaction
    t["_vru_first"] = t.group != "VRU vs vehicle"
    t = t.sort_values(["_vru_first", "group", "near_misses"], ascending=[True, True, False]).drop(columns="_vru_first")
    tot = t.groupby("group", sort=False)[[*cols, "near_misses", "all_events"]].sum().reset_index()
    tot["pair_type"] = "ALL"
    return pd.concat([t, tot], ignore_index=True)[["group", "pair_type", *cols, "near_misses", "all_events"]]


def summary_per_minute(ev, frame_ns, t0, t1, cfg) -> pd.DataFrame:
    tz = nm.window_tz(cfg)
    edges = np.arange(t0, t1 + 1, 60 * 10**9)
    dt = np.diff(frame_ns) / 1e9
    nominal = float(np.median(dt)) if len(dt) else 0.1
    out = []
    for a, b in zip(edges[:-1], edges[1:]):
        f = frame_ns[(frame_ns >= a) & (frame_ns < b)]
        e = ev[(ev.worst_ns >= a) & (ev.worst_ns < b)] if len(ev) else ev
        covered = min(60.0, len(f) * nominal)
        n_vru = int((e.near_miss & (e.group == "VRU vs vehicle")).sum()) if len(e) else 0
        out.append({"minute": nm.fmt_time(a, tz)[:5], "frames": len(f), "data_seconds": round(covered, 1),
                    "near_misses_vru": n_vru,
                    "near_misses_separate": int((e.near_miss & (e.group != "VRU vs vehicle")).sum()) if len(e) else 0,
                    "interactions": int((~e.near_miss).sum()) if len(e) else 0,
                    "near_misses_vru_per_data_minute": round(n_vru / covered * 60, 2) if covered else None})
    return pd.DataFrame(out)


def print_summary(info, by_pair, out):
    c, t = info["coverage"], info["totals"]
    print(f"\n=== {info['sensor']}: near-miss summary ===")
    print(f"window {info['window'][0]} .. {info['window'][1]}; data covers {c['covered_s']} of {c['window_s']} s "
          f"(missing at start {c['missing_at_start_s']} s, end {c['missing_at_end_s']} s, "
          f"{len(c['gaps_over_1s'])} gaps > 1 s)")
    print(f"near misses VRU vs vehicle: {t['near_misses_vru']}   |   separate (motorcycle): "
          f"{t['near_misses_separate']}   |   milder PET interactions: {t['interactions']}")
    if len(by_pair):
        print(by_pair.to_string(index=False))
    print(f"outputs: {out}")


# =============================================================================== charts


def _vru_color(cls):
    return VRU_COLORS.get(cls, OTHER_COLOR)


def plot_map(ev, det, zone, tf, cfg, path):
    fig, ax = plt.subplots(figsize=(8.5, 8))
    # context: where VRUs and vehicles were (light grey)
    bg = det.iloc[:: max(1, len(det) // 60000)]
    ax.scatter(bg.x, bg.y, s=1, c="#d9d9d9", linewidths=0, zorder=1, rasterized=True)
    poly = np.vstack([zone.polygon, zone.polygon[:1]])
    ax.plot(poly[:, 0], poly[:, 1], color="#c62828", lw=2, zorder=2, label="zone")
    sx, sy = tf.points([cfg["transform"]["sensor_position"][0]], [cfg["transform"]["sensor_position"][1]])
    ax.scatter(sx, sy, marker="^", s=90, c=TEXT, zorder=3, label="sensor")
    for cls in [c for c in VRU_COLORS if len(ev) and c in set(ev.class_vru)] + \
               sorted(set(ev.class_vru) - set(VRU_COLORS) if len(ev) else []):
        e = ev[ev.class_vru == cls]
        col = _vru_color(cls)
        n, i = e[e.near_miss], e[~e.near_miss]
        ax.scatter(i.x, i.y, s=26, facecolors="none", edgecolors=col, linewidths=1.2, zorder=4,
                   label=f"{cls}: interaction (PET 1.5-5 s), n={len(i)}")
        ax.scatter(n.x, n.y, s=40, c=col, edgecolors="white", linewidths=1, zorder=5,
                   label=f"{cls}: near miss, n={len(n)}")
    pad = zone.buffer_m
    ax.set_xlim(min(zone.polygon[:, 0].min() - pad, sx[0] - 3), max(zone.polygon[:, 0].max() + pad, sx[0] + 3))
    ax.set_ylim(min(zone.polygon[:, 1].min() - pad, sy[0] - 3), max(zone.polygon[:, 1].max() + pad, sy[0] + 3))
    ax.set_aspect("equal")
    ax.grid(color=GRID, lw=0.6)
    ax.set_xlabel("x (m, zone frame = Ouster world frame)")
    ax.set_ylabel("y (m)")
    n_nm = int(ev.near_miss.sum()) if len(ev) else 0
    ax.set_title(f"{cfg.get('label', cfg['name'])}: where the events happened\n"
                 f"{n_nm} near misses (TTC or PET <= 1.5 s), {len(ev) - n_nm} interactions; "
                 f"colour = VRU class, grey = all tracked VRUs/vehicles", fontsize=10, loc="left")
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), frameon=False, fontsize=8.5)
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def plot_timeline(ev, cov, t0, t1, cfg, path):
    tz = nm.window_tz(cfg)
    types = (ev.groupby("pair_type").size().sort_values().index.tolist() if len(ev) else [])
    fig, ax = plt.subplots(figsize=(11, 0.45 * max(len(types), 3) + 1.6))
    mins = lambda ns: (np.asarray(ns, float) - t0) / 60e9  # noqa: E731
    # periods without data
    nodata = []
    if cov.get("frames"):
        nodata.append((t0, cov["first_frame_ns"]))
        nodata += cov["gaps_over_1s"]
        nodata.append((cov["last_frame_ns"], t1))
    for k, (a, b) in enumerate(nodata):
        if b - a > 1e9:
            ax.axvspan(mins(a), mins(b), color="#eeeeee", hatch="///", ec="#cccccc", lw=0, zorder=0,
                       label="no data" if k == 0 or "no data" not in ax.get_legend_handles_labels()[1] else None)
    ypos = {t: i for i, t in enumerate(types)}
    for t in types:
        e = ev[ev.pair_type == t]
        col = _vru_color(e.class_vru.iloc[0])
        n, i = e[e.near_miss], e[~e.near_miss]
        ax.scatter(mins(i.worst_ns), [ypos[t]] * len(i), s=26, facecolors="none", edgecolors=col, lw=1.1, zorder=2)
        ax.scatter(mins(n.worst_ns), [ypos[t]] * len(n), s=34, c=col, edgecolors="white", lw=0.8, zorder=3)
    ax.set_yticks(range(len(types)))
    ax.set_yticklabels([f"{t}  ({int(ev[(ev.pair_type == t)].near_miss.sum())})" for t in types])
    total_min = (t1 - t0) / 60e9
    step = 1 if total_min <= 20 else max(1, int(total_min // 10))
    ticks = np.arange(0, total_min + 1e-9, step)
    ax.set_xticks(ticks)
    ax.set_xticklabels([nm.fmt_time(t0 + m * 60e9, tz)[:5] for m in ticks])
    ax.set_xlim(0, total_min)
    ax.set_ylim(-0.7, max(len(types), 1) - 0.3)
    ax.grid(axis="x", color=GRID, lw=0.6)
    ax.set_xlabel("local time")
    ax.scatter([], [], s=34, c=TEXT2, label="near miss (filled)")
    ax.scatter([], [], s=26, facecolors="none", edgecolors=TEXT2, label="interaction (hollow)")
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), frameon=False, fontsize=8.5)
    ax.set_title(f"{cfg.get('label', cfg['name'])}: when the events happened "
                 f"(row label = number of near misses; colour = VRU class)", fontsize=10, loc="left")
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    main()
