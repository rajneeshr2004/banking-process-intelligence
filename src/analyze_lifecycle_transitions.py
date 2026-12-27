from pathlib import Path
import pandas as pd
import json
import time

# ------------------------------------------------------------
# CONFIGURATION
# ------------------------------------------------------------

INPUT_FILE = Path(
    "data/processed/workflow_event_task_mapping.csv"
)

OUTPUT_DIR = Path("reports")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

# Output reports
OUTPUT_ACTIVITY = OUTPUT_DIR / "workflow_transition_by_activity.csv"
OUTPUT_OVERALL = OUTPUT_DIR / "workflow_transition_overall.csv"
OUTPUT_ANOMALIES = OUTPUT_DIR / "workflow_transition_anomalies.csv"
OUTPUT_SUMMARY = OUTPUT_DIR / "workflow_transition_summary.json"

start_time = time.perf_counter()

# ------------------------------------------------------------
# LOAD DATA
# ------------------------------------------------------------

print("=" * 75)
print("WORKFLOW LIFECYCLE TRANSITION ANALYSIS")
print("=" * 75)

if not INPUT_FILE.exists():
    raise FileNotFoundError(f"Missing input: {INPUT_FILE}")

d = pd.read_csv(INPUT_FILE, low_memory=False)

required = [
    "source_event_id",
    "case_id",
    "activity",
    "task_instance_id",
    "event_sequence_position",
    "timestamp_utc",
    "lifecycle_transition",
    "resource"
]

missing = set(required) - set(d.columns)

if missing:
    raise ValueError(f"Missing columns: {sorted(missing)}")

print(f"Workflow events loaded: {len(d):,}")

d["timestamp_utc"] = pd.to_datetime(
    d["timestamp_utc"],
    format="ISO8601",
    utc=True
)

d["event_sequence_position"] = pd.to_numeric(
    d["event_sequence_position"],
    errors="raise"
)

d["lifecycle_transition"] = (
    d["lifecycle_transition"]
    .astype(str)
    .str.strip()
    .str.lower()
)

d = d.sort_values(
    ["task_instance_id", "event_sequence_position"]
).copy()

# ------------------------------------------------------------
# BUILD CONSECUTIVE EVENT PAIRS
# ------------------------------------------------------------

print("\nBuilding consecutive event transitions...")

g = d.groupby("task_instance_id", sort=False)

d["next_transition"] = (
    g["lifecycle_transition"].shift(-1)
)

d["next_timestamp"] = (
    g["timestamp_utc"].shift(-1)
)

d["next_resource"] = (
    g["resource"].shift(-1)
)

d["gap_minutes"] = (
    d["next_timestamp"] - d["timestamp_utc"]
).dt.total_seconds() / 60

pairs = d[
    d["next_transition"].notna()
].copy()

if (pairs["gap_minutes"] < 0).any():
    raise ValueError("Negative transition duration found.")

pairs["transition_pair"] = (
    pairs["lifecycle_transition"]
    + " -> "
    + pairs["next_transition"]
)

print(f"Consecutive transitions: {len(pairs):,}")

# ------------------------------------------------------------
# CLASSIFY TRANSITIONS
# ------------------------------------------------------------

terminal_states = {
    "complete",
    "ate_abort",
    "abort",
    "withdraw"
}

anomaly_pairs = {
    "suspend -> suspend",
    "resume -> start",
    "start -> start"
}


def classify_transition(row):

    previous = row["lifecycle_transition"]
    following = row["next_transition"]

    pair = row["transition_pair"]

    if pair == "schedule -> start":
        return "QUEUE_WAIT"

    if pair == "suspend -> resume":
        return "SUSPENSION_TO_RESUME"

    if previous in {"start", "resume"} and following in (
        terminal_states | {"suspend"}
    ):
        return "RECORDED_ACTIVE_INTERVAL"

    if previous == "suspend" and following in terminal_states:
        return "SUSPENDED_UNTIL_TERMINAL"

    if previous == "schedule" and following in terminal_states:
        return "TERMINATION_WITHOUT_START"

    if pair in anomaly_pairs:
        return "UNUSUAL_LIFECYCLE_EVENT"

    return "OTHER_TRANSITION"


pairs["transition_class"] = pairs.apply(
    classify_transition,
    axis=1
)

# ------------------------------------------------------------
# SUMMARY FUNCTION
# ------------------------------------------------------------

def summarize(data, group_columns):

    result = (
        data.groupby(
            group_columns,
            dropna=False
        )
        .agg(
            transition_count=(
                "gap_minutes", "size"
            ),

            unique_tasks=(
                "task_instance_id", "nunique"
            ),

            median_gap_minutes=(
                "gap_minutes", "median"
            ),

            mean_gap_minutes=(
                "gap_minutes", "mean"
            ),

            p90_gap_minutes=(
                "gap_minutes",
                lambda x: x.quantile(0.90)
            ),

            total_gap_hours=(
                "gap_minutes",
                lambda x: x.sum() / 60
            )
        )
        .reset_index()
    )

    numeric = [
        "median_gap_minutes",
        "mean_gap_minutes",
        "p90_gap_minutes",
        "total_gap_hours"
    ]

    result[numeric] = result[numeric].round(4)

    return result


# ------------------------------------------------------------
# REPORT 1: ACTIVITY + TRANSITION
# ------------------------------------------------------------

print("\nCalculating activity-level transition metrics...")

activity_summary = summarize(
    pairs,
    [
        "activity",
        "transition_pair",
        "transition_class"
    ]
)

activity_summary = activity_summary.sort_values(
    ["activity", "transition_count"],
    ascending=[True, False]
)

# ------------------------------------------------------------
# REPORT 2: OVERALL TRANSITION METRICS
# ------------------------------------------------------------

print("Calculating overall transition metrics...")

overall_summary = summarize(
    pairs,
    [
        "transition_pair",
        "transition_class"
    ]
)

overall_summary = overall_summary.sort_values(
    "transition_count",
    ascending=False
)

# ------------------------------------------------------------
# REPORT 3: LIFECYCLE ANOMALIES
# ------------------------------------------------------------

print("Extracting unusual lifecycle transitions...")

anomalies = pairs[
    pairs["transition_pair"].isin(anomaly_pairs)
].copy()

anomaly_columns = [
    "source_event_id",
    "case_id",
    "activity",
    "task_instance_id",
    "event_sequence_position",
    "timestamp_utc",
    "lifecycle_transition",
    "next_transition",
    "next_timestamp",
    "gap_minutes",
    "transition_pair",
    "resource",
    "next_resource"
]

anomalies = anomalies[anomaly_columns]

# ------------------------------------------------------------
# SAVE REPORTS
# ------------------------------------------------------------

print("\nSaving reports...")

activity_summary.to_csv(
    OUTPUT_ACTIVITY,
    index=False,
    encoding="utf-8-sig"
)

overall_summary.to_csv(
    OUTPUT_OVERALL,
    index=False,
    encoding="utf-8-sig"
)

anomalies.to_csv(
    OUTPUT_ANOMALIES,
    index=False,
    encoding="utf-8-sig"
)

# ------------------------------------------------------------
# JSON SUMMARY
# ------------------------------------------------------------

summary = {
    "dataset": "BPI Challenge 2017",

    "workflow_event_rows": int(len(d)),

    "inferred_task_instances": int(
        d["task_instance_id"].nunique()
    ),

    "consecutive_transitions": int(len(pairs)),

    "negative_transition_durations": 0,

    "anomalous_transition_counts": {
        pair: int(
            (pairs["transition_pair"] == pair).sum()
        )
        for pair in sorted(anomaly_pairs)
    },

    "methodological_limitations": [
        "Task instances are inferred, not source-system task IDs.",
        "Consecutive event durations are not necessarily productive employee time.",
        "Suspension time does not identify the reason for interruption.",
        "Repeated lifecycle transitions are retained for audit purposes.",
        "Activity-level intervals are different from full application turnaround time."
    ]
}

with OUTPUT_SUMMARY.open(
    "w",
    encoding="utf-8"
) as f:

    json.dump(
        summary,
        f,
        indent=4
    )

# ------------------------------------------------------------
# FINAL RESULTS
# ------------------------------------------------------------

print("\n" + "=" * 75)
print("LIFECYCLE TRANSITION ANALYSIS RESULTS")
print("=" * 75)

print("\nOVERALL TRANSITIONS")

print(
    overall_summary.head(15).to_string(index=False)
)

print("\nUNUSUAL TRANSITIONS")

print(
    anomalies.groupby(
        ["activity", "transition_pair"]
    ).size().to_string()
)

print("\nGENERATED REPORTS")

for path in [
    OUTPUT_ACTIVITY,
    OUTPUT_OVERALL,
    OUTPUT_ANOMALIES,
    OUTPUT_SUMMARY
]:
    print(path.resolve())

print(
    f"\nExecution time: "
    f"{time.perf_counter() - start_time:.2f} seconds"
)

print("\nANALYSIS COMPLETED SUCCESSFULLY.")
print("=" * 75)