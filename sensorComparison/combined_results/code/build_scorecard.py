"""
Step D: Build the scorecard comparing Ouster and NSE.

Purpose:
    Calculate the overall scores for Ouster and NSE using fixed category
    weights, and perform a sensitivity check using equal weights.

Why this file exists:
    The comparison matrix contains individual metric results. This script
    combines those results into an overall score using the agreed decision
    rules from:
    ouster_arman_leuke/shared_protocol/metric_definitions.md

Scoring rules:
    - Win: the sensor receives the full category weight.
    - Tie: both sensors receive half of the category weight.
    - Excluded: the category is not scored, and the remaining weights
      are rescaled to maintain a total weight of 100.

Verdicts:
    The category verdicts were confirmed by Arman on 2026-11-20
    (option B: Tracking = tie, following the team's concern that NSE can
    assign multiple IDs to one physical object).

Inputs:
    - Fixed category weights and verdicts defined in CRITERIA.
    - Evidence and results documented in:
      combined_results/comparison_matrix.csv

Output:
    - combined_results/scorecard.csv

The output contains:
    - Fixed category weights.
    - Equal category weights.
    - Ouster and NSE scores under both weighting methods.
    - Category verdicts, confidence levels and explanations.
    - Overall winner and conclusion.

Run:
/home/arman/Projects/Data29OctVRU/.venv/bin/python combined_results/code/build_scorecard.py
"""

from pathlib import Path

import pandas as pd

# Resolve the project root and the location of the generated scorecard.
ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "combined_results" / "scorecard.csv"


# Each entry contains:
# criterion, fixed weight, verdict (Ouster | NSE | tie | excluded),
# confidence, and the evidence-based reason for the verdict.
CRITERIA = [
    ("Tracking", 30, "tie", "medium",
     "NSE has fewer short tracks (< 1 s 7.7 vs 36.5 %, < 3 s 34.3 vs 55.7 %; NSE outputs tracks only after ~10 frames) "
     "and longer median tracks (5.2 vs 2.1 s), but NSE gives one object more IDs once duplicate boxes are included "
     "(1.65 vs 1.48 IDs per object), and its lower ID-switch rate (22.9 vs 32.2 %) leaves out class changes, which "
     "start a new NSE ID (with them 1.49 vs 1.48)."),
    ("Detection", 20, "Ouster", "high",
     "Suspected duplicates (< 0.3 m) involve 27.0 % of NSE tracks vs 0.6 % of Ouster tracks (same definition); "
     "confirmed as one road user with two boxes in 2 of 2 checkable NSE pairs (N25, N26), and NSE reports a pole and a "
     "sign as pedestrians (N23); misses cannot be measured without ground truth."),
    ("Data quality", 20, "NSE", "high",
     "NSE delivers the full 600 s at 10 Hz with 0 gaps and 0 repeated timestamps; Ouster covers 570.8 s at 8.8 Hz "
     "with 685 gaps and 107 repeated timestamps."),
    ("Position", 15, "NSE", "high",
     "NSE positions are more consistent on 7 of 8 comparable rows (jumps > 1 m 0.03 vs 1.04 % of steps, stopped-car "
     "jitter 2 vs 6 cm, residual p99 0.48 vs 1.44 m); Ouster has fewer heading flips (0.5 vs 7.7 %); consistency, "
     "not accuracy."),
    ("Classification", 10, "tie", "low",
     "Within-track class changes are not comparable (NSE IDs are per class); video examples cut both ways (Ouster "
     "Car/Truck flicker E07; NSE cyclists labelled Motorcycle N25, pole as Pedestrian N23) and the reviewers disagree "
     "on the bus scene (N16)."),
    ("Robustness", 5, "Ouster", "medium",
     "Ouster reaches twice as far (range p95 73.2 vs 34.1 m; covered area 4,868 vs 2,464 m2) and can keep an ID "
     "through occlusion (E06); NSE has lower ID-switch rates per density level, but the density bins are "
     "sensor-specific."),
]


def points(verdict, weight):
    """
    Convert a category verdict into points for both sensors.

    Scoring rules:
        - Ouster wins: Ouster receives the full weight.
        - NSE wins: NSE receives the full weight.
        - Tie: both sensors receive half the weight.

    Args:
        verdict: Category result ("Ouster", "NSE", or "tie").
        weight: Available category weight after any rescaling.

    Returns:
        A tuple containing (Ouster points, NSE points).
    """
    return {
        "Ouster": (weight, 0.0),
        "NSE": (0.0, weight),
        "tie": (weight / 2, weight / 2)
    }[verdict]


# Convert the predefined category information into a DataFrame.
df = pd.DataFrame(
    CRITERIA,
    columns=["criterion", "weight_fixed", "verdict", "confidence", "reason"]
)

# Only categories not marked as excluded contribute to the final score.
scored = df.verdict != "excluded"

# Calculate the equal-weight scenario: every category initially receives
# the same weight, regardless of its importance in the fixed-weight model.
df["weight_equal"] = 100 / len(CRITERIA)

# Calculate scores twice:
# 1. fixed: uses the agreed category weights.
# 2. equal: gives every category the same initial weight.
for ws in ["fixed", "equal"]:

    # Excluded categories receive zero weight.
    # The remaining weights are rescaled so their sum remains 100.
    w = df[f"weight_{ws}"].where(scored, 0)
    w = 100 * w / w.sum()  # rescale if a criterion is excluded

    # Convert each category verdict into points for both sensors.
    # Excluded categories contribute zero points.
    pts = [
        points(v, x) if s else (0.0, 0.0)
        for v, x, s in zip(df.verdict, w, scored)
    ]

    df[f"ouster_{ws}"] = [p[0] for p in pts]
    df[f"nse_{ws}"] = [p[1] for p in pts]


# Sum the category scores to obtain the overall result for each scenario.
tot = {
    c: df[c].sum()
    for c in ["ouster_fixed", "nse_fixed", "ouster_equal", "nse_equal"]
}


def winner(o, n):
    """
    Determine the overall winner by comparing the two sensor scores.

    Args:
        o: Total Ouster score.
        n: Total NSE score.

    Returns:
        "tie" if the scores are effectively equal, otherwise the name
        of the sensor with the higher score.

    Note:
        A small tolerance avoids floating-point precision differences
        being incorrectly interpreted as a winning score.
    """
    return "tie" if abs(o - n) < 1e-9 else ("Ouster" if o > n else "NSE")


# Determine the winner independently for fixed and equal weighting.
w_fixed, w_equal = winner(
    tot["ouster_fixed"],
    tot["nse_fixed"]
), winner(
    tot["ouster_equal"],
    tot["nse_equal"]
)

# Generate the conclusion.
# A clear winner is reported only when both weighting methods agree
# on the same non-tied sensor.
if w_fixed == w_equal and w_fixed != "tie":
    conclusion = f"{w_fixed} is better supported by the available evidence for this 10-minute sample."
else:
    conclusion = (
        "No clear overall winner in this sample: NSE delivers cleaner data and more consistent positions; "
        "Ouster has fewer multiple-ID problems (duplicate boxes) and twice the range."
    )

# Create a final TOTAL row containing the overall verdict and summed scores.
total = pd.DataFrame([
    dict(
        criterion="TOTAL",
        weight_fixed=100,
        verdict=f"fixed: {w_fixed}; equal: {w_equal}",
        confidence="-",
        reason=conclusion,
        weight_equal=100,
        **tot
    )
])

# Append the TOTAL row to the individual category results.
out = pd.concat([df, total], ignore_index=True)

# Round score and weight columns to one decimal place for readability.
num_cols = [
    "weight_equal",
    "ouster_fixed",
    "nse_fixed",
    "ouster_equal",
    "nse_equal"
]
out[num_cols] = out[num_cols].round(1)

# Arrange columns in the required output order.
out = out[
    [
        "criterion",
        "weight_fixed",
        "weight_equal",
        "verdict",
        "confidence",
        "ouster_fixed",
        "nse_fixed",
        "ouster_equal",
        "nse_equal",
        "reason"
    ]
]

# Save the final scorecard as a CSV file.
out.to_csv(OUT, index=False)

# Print the scorecard without the long explanation column,
# followed by the overall conclusion.
print(out.drop(columns="reason").to_string(index=False))
print(conclusion)