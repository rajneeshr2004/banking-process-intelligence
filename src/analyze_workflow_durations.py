from pathlib import Path
import json
import time
import pandas as pd
import numpy as np

# ============================================================
# BPI CHALLENGE 2017 - WORKFLOW DURATION ANALYSIS (REVISED)
# ============================================================
# This version reports duration metrics using clearly defined,
# comparable populations. In particular:
# - Queue and active metrics use CLOSED tasks that recorded a start.
# - Suspension metrics use CLOSED tasks that recorded a suspension.
# - Elapsed time is reported separately for all closed tasks,
#   closed tasks with a start, and closed tasks without a start.
# - For suspended tasks, elapsed and suspension metrics use the
#   exact same suspended-task population.
#
# The task instances themselves are inferred upstream. This script
# validates and analyses the supplied task/segment tables; it does
# not change the reconstruction heuristic.

TASK_FILE = Path("data/processed/workflow_task_instances.csv")
SEGMENT_FILE = Path("data/processed/workflow_active_segments.csv")
AUDIT_FILE = Path("reports/workflow_instance_audit.json")
OUTPUT_DIR = Path("reports")
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OUTPUT_ACTIVITY = OUTPUT_DIR / "workflow_duration_by_activity.csv"
OUTPUT_TERMINAL = OUTPUT_DIR / "workflow_duration_by_terminal.csv"
OUTPUT_RESOURCE = OUTPUT_DIR / "resource_activity_workload.csv"
OUTPUT_SUMMARY = OUTPUT_DIR / "workflow_duration_summary.json"

START_TIME = time.perf_counter()
TOLERANCE_MINUTES = 0.001

print("=" * 72)
print("BPI CHALLENGE 2017 - REVISED WORKFLOW DURATION ANALYSIS")
print("=" * 72)

for path in [TASK_FILE, SEGMENT_FILE]:
    if not path.exists():
        raise FileNotFoundError(f"Required input file missing: {path.resolve()}")

print("\nLoading workflow task and active-segment data...")
tasks = pd.read_csv(TASK_FILE, low_memory=False)
segments = pd.read_csv(SEGMENT_FILE, low_memory=False)
print(f"Task instances loaded: {len(tasks):,}")
print(f"Active segments loaded: {len(segments):,}")

# ------------------------------------------------------------
# Required columns
# ------------------------------------------------------------
required_task_columns = [
    "task_instance_id", "case_id", "activity", "terminal_transition",
    "is_closed", "start_count", "suspend_count", "resume_count",
    "active_segment_count", "queue_wait_minutes",
    "schedule_to_terminal_elapsed_minutes", "recorded_active_minutes",
    "completed_interruption_minutes", "suspended_until_terminal_minutes",
    "event_count"
]
required_segment_columns = [
    "task_instance_id", "activity", "resource", "recorded_active_minutes"
]

missing_tasks = sorted(set(required_task_columns) - set(tasks.columns))
missing_segments = sorted(set(required_segment_columns) - set(segments.columns))
if missing_tasks:
    raise ValueError(f"Missing required task columns: {missing_tasks}")
if missing_segments:
    raise ValueError(f"Missing required segment columns: {missing_segments}")

# ------------------------------------------------------------
# Type conversion
# ------------------------------------------------------------
closed_map = {"true": True, "false": False}
tasks["is_closed"] = (
    tasks["is_closed"].astype(str).str.strip().str.lower().map(closed_map)
)
if tasks["is_closed"].isna().any():
    raise ValueError("Some is_closed values could not be interpreted as True/False.")

numeric_task_columns = [
    "start_count", "suspend_count", "resume_count", "active_segment_count",
    "queue_wait_minutes", "schedule_to_terminal_elapsed_minutes",
    "recorded_active_minutes", "completed_interruption_minutes",
    "suspended_until_terminal_minutes", "event_count"
]
for column in numeric_task_columns:
    tasks[column] = pd.to_numeric(tasks[column], errors="coerce")

segments["recorded_active_minutes"] = pd.to_numeric(
    segments["recorded_active_minutes"], errors="coerce"
)
segments["resource"] = (
    segments["resource"].fillna("").astype(str).replace("", "UNKNOWN")
)

tasks["total_recorded_suspension_minutes"] = (
    tasks["completed_interruption_minutes"].fillna(0)
    + tasks["suspended_until_terminal_minutes"].fillna(0)
)

# ------------------------------------------------------------
# Core integrity and duration checks
# ------------------------------------------------------------
print("\nRunning data integrity and duration checks...")

if tasks["task_instance_id"].duplicated().any():
    raise ValueError("Duplicate task_instance_id values detected.")

if segments["task_instance_id"].isna().any():
    raise ValueError("Missing task_instance_id found in active segments.")

if not set(segments["task_instance_id"]).issubset(set(tasks["task_instance_id"])):
    raise ValueError("Active segments contain task IDs absent from task table.")

if tasks["active_segment_count"].sum() != len(segments):
    raise ValueError("Task-to-segment count reconciliation failed.")

if (segments["recorded_active_minutes"].dropna() < 0).any():
    raise ValueError("Negative active-segment duration found.")

if (tasks["queue_wait_minutes"].dropna() < 0).any():
    raise ValueError("Negative queue waiting duration found.")

if (tasks["schedule_to_terminal_elapsed_minutes"].dropna() < 0).any():
    raise ValueError("Negative task elapsed duration found.")

if (tasks["total_recorded_suspension_minutes"] < -TOLERANCE_MINUTES).any():
    raise ValueError("Negative total recorded suspension duration found.")

# Reconcile active task-level totals against underlying segment totals.
segment_active_by_task = (
    segments.groupby("task_instance_id")["recorded_active_minutes"].sum()
)
task_active_check = tasks.set_index("task_instance_id").join(
    segment_active_by_task.rename("segment_active_minutes")
)
task_active_check["segment_active_minutes"] = (
    task_active_check["segment_active_minutes"].fillna(0)
)
active_diff = (
    task_active_check["recorded_active_minutes"].fillna(0)
    - task_active_check["segment_active_minutes"]
).abs()
max_active_reconciliation_difference = float(active_diff.max())

if max_active_reconciliation_difference > TOLERANCE_MINUTES:
    raise ValueError(
        "Task active durations do not reconcile with active segment totals. "
        f"Maximum difference: {max_active_reconciliation_difference:.6f} minutes."
    )

closed = tasks.loc[tasks["is_closed"]].copy()
unclosed = tasks.loc[~tasks["is_closed"]].copy()
closed_started = closed.loc[closed["start_count"] > 0].copy()
closed_not_started = closed.loc[closed["start_count"] == 0].copy()
closed_suspended = closed.loc[closed["suspend_count"] > 0].copy()

# A closed task with a recorded start should decompose into:
# schedule-to-start queue + recorded active + recorded suspension.
closed_started["duration_component_residual_minutes"] = (
    closed_started["schedule_to_terminal_elapsed_minutes"]
    - closed_started["queue_wait_minutes"]
    - closed_started["recorded_active_minutes"]
    - closed_started["total_recorded_suspension_minutes"]
)
max_decomposition_residual = float(
    closed_started["duration_component_residual_minutes"].abs().max()
)
if max_decomposition_residual > TOLERANCE_MINUTES:
    raise ValueError(
        "Elapsed-time decomposition failed for closed started tasks. "
        f"Maximum residual: {max_decomposition_residual:.6f} minutes."
    )

# No closed task should have suspension exceeding its elapsed time.
suspension_over_elapsed = (
    closed["total_recorded_suspension_minutes"]
    > closed["schedule_to_terminal_elapsed_minutes"] + TOLERANCE_MINUTES
)
if suspension_over_elapsed.any():
    raise ValueError(
        f"{int(suspension_over_elapsed.sum())} closed tasks have suspension "
        "duration greater than elapsed duration."
    )

print("All integrity checks passed.")
print(
    "Maximum active-duration reconciliation difference: "
    f"{max_active_reconciliation_difference:.6f} minutes"
)
print(
    "Maximum elapsed-component residual (closed + started): "
    f"{max_decomposition_residual:.6f} minutes"
)

# Optional reconciliation with the reconstruction audit JSON.
reconstruction_audit = None
if AUDIT_FILE.exists():
    with AUDIT_FILE.open("r", encoding="utf-8") as handle:
        reconstruction_audit = json.load(handle)

    if "workflow_event_rows" in reconstruction_audit:
        if int(tasks["event_count"].sum()) != int(
            reconstruction_audit["workflow_event_rows"]
        ):
            raise ValueError("Workflow event count does not match reconstruction audit.")

    if "unique_workflow_task_instances" in reconstruction_audit:
        if len(tasks) != int(
            reconstruction_audit["unique_workflow_task_instances"]
        ):
            raise ValueError("Task count does not match reconstruction audit.")

    if "active_segments_written" in reconstruction_audit:
        if len(segments) != int(
            reconstruction_audit["active_segments_written"]
        ):
            raise ValueError("Active segment count does not match reconstruction audit.")

# ------------------------------------------------------------
# Safe statistical helpers
# ------------------------------------------------------------
def numeric_values(series):
    return pd.to_numeric(series, errors="coerce").dropna()

def stat_count(series):
    return int(numeric_values(series).count())

def stat_median(series):
    values = numeric_values(series)
    return round(float(values.median()), 4) if len(values) else None

def stat_mean(series):
    values = numeric_values(series)
    return round(float(values.mean()), 4) if len(values) else None

def stat_p90(series):
    values = numeric_values(series)
    return round(float(values.quantile(0.90)), 4) if len(values) else None

def stat_p95(series):
    values = numeric_values(series)
    return round(float(values.quantile(0.95)), 4) if len(values) else None

def stat_p99(series):
    values = numeric_values(series)
    return round(float(values.quantile(0.99)), 4) if len(values) else None

def stat_sum_hours(series):
    values = numeric_values(series)
    return round(float(values.sum()) / 60.0, 4)

def add_duration_stats(record, prefix, series, include_sum=False):
    record[f"{prefix}_count"] = stat_count(series)
    record[f"{prefix}_median_minutes"] = stat_median(series)
    record[f"{prefix}_mean_minutes"] = stat_mean(series)
    record[f"{prefix}_p90_minutes"] = stat_p90(series)
    record[f"{prefix}_p95_minutes"] = stat_p95(series)
    record[f"{prefix}_p99_minutes"] = stat_p99(series)
    if include_sum:
        record[f"{prefix}_total_hours"] = stat_sum_hours(series)

# ------------------------------------------------------------
# Activity-level report
# ------------------------------------------------------------
print("\nBuilding activity-level duration report...")
activity_records = []

for activity, group in tasks.groupby("activity", dropna=False):
    group_closed = group.loc[group["is_closed"]]
    group_closed_started = group_closed.loc[group_closed["start_count"] > 0]
    group_closed_not_started = group_closed.loc[group_closed["start_count"] == 0]
    group_suspended = group_closed.loc[group_closed["suspend_count"] > 0]

    record = {
        "activity": activity,
        "total_inferred_task_instances": len(group),
        "closed_task_instances": len(group_closed),
        "unclosed_task_instances": len(group) - len(group_closed),
        "closed_started_task_instances": len(group_closed_started),
        "closed_not_started_task_instances": len(group_closed_not_started),
        "withdrawn_before_start": int(
            (
                (group["terminal_transition"] == "withdraw")
                & (group["start_count"] == 0)
            ).sum()
        ),
        "tasks_with_recorded_suspension": len(group_suspended),
        "tasks_with_multiple_suspends": int((group["suspend_count"] > 1).sum()),
        "tasks_with_multiple_resumes": int((group["resume_count"] > 1).sum()),
    }

    # All closed tasks: includes tasks withdrawn before starting.
    add_duration_stats(
        record, "elapsed_all_closed",
        group_closed["schedule_to_terminal_elapsed_minutes"]
    )

    # Like-for-like completed tasks with a recorded start.
    add_duration_stats(
        record, "queue_closed_started",
        group_closed_started["queue_wait_minutes"]
    )
    add_duration_stats(
        record, "active_closed_started",
        group_closed_started["recorded_active_minutes"],
        include_sum=True
    )
    add_duration_stats(
        record, "elapsed_closed_started",
        group_closed_started["schedule_to_terminal_elapsed_minutes"]
    )

    # Tasks that closed without ever starting (in this dataset, withdrawals).
    add_duration_stats(
        record, "elapsed_closed_not_started",
        group_closed_not_started["schedule_to_terminal_elapsed_minutes"]
    )

    # Same exact population for elapsed and suspension comparisons.
    add_duration_stats(
        record, "elapsed_suspension_cohort",
        group_suspended["schedule_to_terminal_elapsed_minutes"]
    )
    add_duration_stats(
        record, "suspension_cohort",
        group_suspended["total_recorded_suspension_minutes"],
        include_sum=True
    )

    activity_records.append(record)

activity_summary = pd.DataFrame(activity_records).sort_values(
    "total_inferred_task_instances", ascending=False
)

# ------------------------------------------------------------
# Terminal-transition report
# ------------------------------------------------------------
print("Building terminal-transition duration report...")
terminal_records = []

for (activity, terminal), group in closed.groupby(
    ["activity", "terminal_transition"], dropna=False
):
    started_group = group.loc[group["start_count"] > 0]
    not_started_group = group.loc[group["start_count"] == 0]
    suspended_group = group.loc[group["suspend_count"] > 0]

    record = {
        "activity": activity,
        "terminal_transition": terminal,
        "closed_task_instances": len(group),
        "closed_started_task_instances": len(started_group),
        "closed_not_started_task_instances": len(not_started_group),
        "tasks_with_recorded_suspension": len(suspended_group),
    }

    add_duration_stats(
        record, "elapsed_all_closed",
        group["schedule_to_terminal_elapsed_minutes"]
    )
    add_duration_stats(
        record, "elapsed_closed_started",
        started_group["schedule_to_terminal_elapsed_minutes"]
    )
    add_duration_stats(
        record, "queue_closed_started",
        started_group["queue_wait_minutes"]
    )
    add_duration_stats(
        record, "active_closed_started",
        started_group["recorded_active_minutes"],
        include_sum=True
    )
    add_duration_stats(
        record, "elapsed_suspension_cohort",
        suspended_group["schedule_to_terminal_elapsed_minutes"]
    )
    add_duration_stats(
        record, "suspension_cohort",
        suspended_group["total_recorded_suspension_minutes"],
        include_sum=True
    )

    terminal_records.append(record)

terminal_summary = pd.DataFrame(terminal_records).sort_values(
    ["activity", "terminal_transition"]
)

# ------------------------------------------------------------
# Resource-level recorded active workload
# ------------------------------------------------------------
print("Building resource-level recorded workload report...")
resource_summary = (
    segments.groupby(["activity", "resource"], dropna=False)
    .agg(
        active_segments=("task_instance_id", "size"),
        unique_task_instances=("task_instance_id", "nunique"),
        total_recorded_active_minutes=("recorded_active_minutes", "sum"),
        median_segment_minutes=("recorded_active_minutes", "median"),
        p90_segment_minutes=(
            "recorded_active_minutes",
            lambda values: values.quantile(0.90)
        ),
    )
    .reset_index()
)
resource_summary["total_recorded_active_hours"] = (
    resource_summary["total_recorded_active_minutes"] / 60.0
)
for column in [
    "total_recorded_active_minutes", "median_segment_minutes",
    "p90_segment_minutes", "total_recorded_active_hours"
]:
    resource_summary[column] = resource_summary[column].round(4)
resource_summary = resource_summary.sort_values(
    "total_recorded_active_minutes", ascending=False
)

# ------------------------------------------------------------
# Overall JSON summary with population labels
# ------------------------------------------------------------
print("Building overall duration summary...")

overall_summary = {
    "dataset": "BPI Challenge 2017",
    "task_population_counts": {
        "all_inferred_tasks": int(len(tasks)),
        "closed_tasks": int(len(closed)),
        "unclosed_tasks": int(len(unclosed)),
        "closed_tasks_with_start": int(len(closed_started)),
        "closed_tasks_without_start": int(len(closed_not_started)),
        "closed_tasks_with_recorded_suspension": int(len(closed_suspended)),
        "all_tasks_with_start_including_unclosed": int((tasks["start_count"] > 0).sum()),
        "closed_without_start_terminal_transitions": {
            str(key): int(value)
            for key, value in closed_not_started["terminal_transition"]
            .value_counts(dropna=False).items()
        },
    },
    "closed_started_task_queue_wait": {
        "count": stat_count(closed_started["queue_wait_minutes"]),
        "median_minutes": stat_median(closed_started["queue_wait_minutes"]),
        "mean_minutes": stat_mean(closed_started["queue_wait_minutes"]),
        "p90_minutes": stat_p90(closed_started["queue_wait_minutes"]),
        "p95_minutes": stat_p95(closed_started["queue_wait_minutes"]),
        "p99_minutes": stat_p99(closed_started["queue_wait_minutes"]),
    },
    "closed_started_task_recorded_active_time": {
        "count": stat_count(closed_started["recorded_active_minutes"]),
        "median_minutes": stat_median(closed_started["recorded_active_minutes"]),
        "mean_minutes": stat_mean(closed_started["recorded_active_minutes"]),
        "p90_minutes": stat_p90(closed_started["recorded_active_minutes"]),
        "total_hours": stat_sum_hours(closed_started["recorded_active_minutes"]),
    },
    "closed_task_elapsed_time_all_closed": {
        "count": stat_count(closed["schedule_to_terminal_elapsed_minutes"]),
        "median_minutes": stat_median(closed["schedule_to_terminal_elapsed_minutes"]),
        "mean_minutes": stat_mean(closed["schedule_to_terminal_elapsed_minutes"]),
        "p90_minutes": stat_p90(closed["schedule_to_terminal_elapsed_minutes"]),
    },
    "closed_started_task_elapsed_time": {
        "count": stat_count(closed_started["schedule_to_terminal_elapsed_minutes"]),
        "median_minutes": stat_median(closed_started["schedule_to_terminal_elapsed_minutes"]),
        "mean_minutes": stat_mean(closed_started["schedule_to_terminal_elapsed_minutes"]),
        "p90_minutes": stat_p90(closed_started["schedule_to_terminal_elapsed_minutes"]),
    },
    "closed_not_started_task_elapsed_time": {
        "count": stat_count(closed_not_started["schedule_to_terminal_elapsed_minutes"]),
        "median_minutes": stat_median(closed_not_started["schedule_to_terminal_elapsed_minutes"]),
        "mean_minutes": stat_mean(closed_not_started["schedule_to_terminal_elapsed_minutes"]),
        "p90_minutes": stat_p90(closed_not_started["schedule_to_terminal_elapsed_minutes"]),
    },
    "closed_task_suspension_all_closed_tasks_including_zero": {
        "count": stat_count(closed["total_recorded_suspension_minutes"]),
        "median_minutes": stat_median(closed["total_recorded_suspension_minutes"]),
        "mean_minutes": stat_mean(closed["total_recorded_suspension_minutes"]),
        "p90_minutes": stat_p90(closed["total_recorded_suspension_minutes"]),
        "total_hours": stat_sum_hours(closed["total_recorded_suspension_minutes"]),
    },
    "closed_task_suspension_among_suspended_tasks_only": {
        "count": stat_count(closed_suspended["total_recorded_suspension_minutes"]),
        "median_minutes": stat_median(closed_suspended["total_recorded_suspension_minutes"]),
        "mean_minutes": stat_mean(closed_suspended["total_recorded_suspension_minutes"]),
        "p90_minutes": stat_p90(closed_suspended["total_recorded_suspension_minutes"]),
        "total_hours": stat_sum_hours(closed_suspended["total_recorded_suspension_minutes"]),
    },
    "elapsed_time_among_same_suspended_task_population": {
        "count": stat_count(closed_suspended["schedule_to_terminal_elapsed_minutes"]),
        "median_minutes": stat_median(closed_suspended["schedule_to_terminal_elapsed_minutes"]),
        "mean_minutes": stat_mean(closed_suspended["schedule_to_terminal_elapsed_minutes"]),
        "p90_minutes": stat_p90(closed_suspended["schedule_to_terminal_elapsed_minutes"]),
    },
    "data_quality_checks": {
        "task_to_segment_active_duration_reconciliation_passed": True,
        "maximum_active_duration_reconciliation_difference_minutes":
            round(max_active_reconciliation_difference, 6),
        "elapsed_decomposition_for_closed_started_tasks_passed": True,
        "maximum_elapsed_decomposition_residual_minutes":
            round(max_decomposition_residual, 6),
        "closed_tasks_with_suspension_exceeding_elapsed": 0,
        "negative_active_segments": 0,
        "negative_queue_durations": 0,
        "negative_elapsed_durations": 0,
        "reconstruction_audit_file_found": reconstruction_audit is not None,
    },
    "metric_definitions": {
        "queue_wait": "Schedule timestamp to first recorded start; reported among closed tasks with a start.",
        "recorded_active_time": "Sum of recorded start/resume-to-suspend/terminal active segments; not guaranteed productive employee time.",
        "task_elapsed_time": "Schedule timestamp to terminal timestamp for closed tasks.",
        "recorded_suspension_time": "Completed suspend-to-resume intervals plus suspend-to-terminal intervals where observed.",
        "suspension_cohort": "Closed tasks with at least one recorded suspend event; elapsed and suspension metrics use this same population.",
        "resource_workload": "Recorded active segment time grouped by activity and resource; not resource utilisation.",
    },
    "methodological_limitations": [
        "Task instances are inferred upstream using application, activity and chronological lifecycle order; this analysis does not validate every reconstruction decision.",
        "Inferred task instances are not source-system task IDs.",
        "Recorded active intervals are not guaranteed productive employee time.",
        "Queue wait is measured from schedule to first recorded start.",
        "Elapsed time includes active, queue and recorded suspension intervals for closed started tasks, subject to timestamp rounding.",
        "Tasks closed without a start are kept separate because they have no observed queue or active interval.",
        "Open task intervals are censored and excluded from closed-task elapsed summaries.",
        "Resource workload does not establish resource utilisation without a resource availability denominator.",
        "Workflow task durations are not full loan application turnaround time.",
    ],
}

# ------------------------------------------------------------
# Save outputs
# ------------------------------------------------------------
print("\nSaving revised analytical reports...")
activity_summary.to_csv(OUTPUT_ACTIVITY, index=False, encoding="utf-8-sig")
terminal_summary.to_csv(OUTPUT_TERMINAL, index=False, encoding="utf-8-sig")
resource_summary.to_csv(OUTPUT_RESOURCE, index=False, encoding="utf-8-sig")
with OUTPUT_SUMMARY.open("w", encoding="utf-8") as handle:
    json.dump(overall_summary, handle, indent=4, ensure_ascii=False)

# ------------------------------------------------------------
# Final console summary
# ------------------------------------------------------------
print("\n" + "=" * 72)
print("REVISED WORKFLOW DURATION ANALYSIS RESULTS")
print("=" * 72)
print(f"All inferred tasks: {len(tasks):,}")
print(f"Closed tasks: {len(closed):,}")
print(f"Unclosed tasks: {len(unclosed):,}")
print(f"Closed tasks with a start: {len(closed_started):,}")
print(f"Closed tasks without a start: {len(closed_not_started):,}")
print(f"Closed tasks with at least one suspension: {len(closed_suspended):,}")

print("\nCOMPARABLE CLOSED-STARTED TASK METRICS")
print(
    "Median queue wait:",
    f"{stat_median(closed_started['queue_wait_minutes'])} minutes"
)
print(
    "Median recorded active time:",
    f"{stat_median(closed_started['recorded_active_minutes'])} minutes"
)
print(
    "Median elapsed time:",
    f"{stat_median(closed_started['schedule_to_terminal_elapsed_minutes'])} minutes"
)

print("\nSUSPENDED-TASK COHORT")
print(
    "Tasks with recorded suspension:",
    f"{len(closed_suspended):,}"
)
print(
    "Median elapsed time among suspended tasks:",
    f"{stat_median(closed_suspended['schedule_to_terminal_elapsed_minutes'])} minutes"
)
print(
    "Median recorded suspension among the same tasks:",
    f"{stat_median(closed_suspended['total_recorded_suspension_minutes'])} minutes"
)

print("\nGENERATED REPORTS")
for output in [OUTPUT_ACTIVITY, OUTPUT_TERMINAL, OUTPUT_RESOURCE, OUTPUT_SUMMARY]:
    print(output.resolve())

print(f"\nExecution time: {time.perf_counter() - START_TIME:.2f} seconds")
print("REVISED WORKFLOW DURATION ANALYSIS COMPLETED SUCCESSFULLY.")
print("=" * 72)
